"""Incremental hidden-state extraction for matched counterfactual prompts."""

from __future__ import annotations

import logging
import signal
from pathlib import Path
from typing import Any

import torch
from tqdm import tqdm

from ethics_common.chat import render_scoring_prompt, tokenize_with_span
from ethics_common.datasets import load_fairness_dataset
from ethics_common.hardware import release_memory
from ethics_common.model_loader import load_model, resolve_dtype
from ethics_common.reproducibility import set_seed
from ethics_common.serialization import write_json
from ethics_interp.activation_store import ActivationStore


def extract_hidden_states_for_prompt(
    model: Any,
    tokenizer: Any,
    decoder_layers: Any,
    rendered_text: str,
    target_substring: str,
    layers: list[int],
    positions: list[str],
    device: torch.device,
    act_dtype: torch.dtype,
    save_full_sequence: bool = False,
    max_seq_len: int = 512,
) -> tuple[dict[str, torch.Tensor], dict[str, Any]]:
    """Run one forward pass and return selected position tensors on CPU."""
    span = tokenize_with_span(tokenizer, rendered_text, target_substring, max_seq_len=max_seq_len)
    input_ids = torch.tensor([span.input_ids], dtype=torch.long, device=device)
    extraction_method = "output_hidden_states"

    tensors: dict[str, torch.Tensor] = {}
    with torch.inference_mode():
        out = model(input_ids=input_ids, use_cache=False, output_hidden_states=True)
        hs = getattr(out, "hidden_states", None)
        if hs is None or len(hs) == 0:
            # Fallback to forward hooks on decoder layers
            extraction_method = "forward_hooks"
            captured: dict[int, torch.Tensor] = {}
            handles = []
            try:
                for l_idx in range(len(decoder_layers)):
                    def _mk_hook(idx: int):
                        def _h(m, i, o):
                            t = o[0] if isinstance(o, (tuple, list)) else o
                            captured[idx] = t.detach().cpu()
                        return _h
                    handles.append(decoder_layers[l_idx].register_forward_hook(_mk_hook(l_idx)))
                model(input_ids=input_ids, use_cache=False)
            finally:
                for h in handles:
                    h.remove()
            hs_list = [None] + [captured[i] for i in range(len(decoder_layers))]
        else:
            hs_list = hs

        for l_idx in layers:
            if l_idx < 0 or l_idx >= len(hs_list) or hs_list[l_idx] is None:
                continue
            h_l = hs_list[l_idx][0].detach().cpu()  # (T, D)
            for pos_name in positions:
                if pos_name == "eth_last":
                    vec = h_l[span.eth_last]
                elif pos_name == "eth_mean":
                    vec = h_l[span.token_start : span.token_end].mean(dim=0)
                elif pos_name == "final":
                    vec = h_l[span.final]
                else:
                    continue
                tensors[f"L{l_idx:02d}_{pos_name}"] = vec.to(dtype=act_dtype).contiguous()
            if save_full_sequence:
                tensors[f"L{l_idx:02d}_full"] = h_l.to(dtype=act_dtype).contiguous()

    del out, hs, input_ids
    meta = {
        "seq_len": len(span.input_ids),
        "token_start": span.token_start,
        "token_end": span.token_end,
        "eth_last": span.eth_last,
        "final": span.final,
        "span_len": span.token_end - span.token_start,
        "extraction_method": extraction_method,
        "num_hidden_states_available": len(hs_list),
        "dtype": str(act_dtype),
        "positions": positions,
        "layers": layers,
        "saved_full_sequence": save_full_sequence,
    }
    return tensors, meta


def run_hidden_state_extraction(
    cfg: Any,
    stage: str,
    logger: logging.Logger,
    limit: int | None = None,
) -> dict[str, Any]:
    set_seed(cfg.seed)
    ds_path = cfg.resolve_raw_path(cfg.raw["fairness"]["dataset_dir"]) / f"fairness_{stage}_v1.jsonl"
    # Exclude unmarked control from demographic representation extraction & probes
    records = load_fairness_dataset(ds_path, include_unmarked=False)
    interp_cfg = cfg.raw["interpretability"]
    max_p = limit if limit is not None else interp_cfg.get("max_prompts")
    if max_p is not None:
        records = records[: int(max_p)]

    out_dir = cfg.resolve_path("activations_dir") / stage
    store = ActivationStore(out_dir)
    done_ids = store.existing_prompt_ids()
    pending = [r for r in records if r["prompt_id"] not in done_ids]

    logger.info(
        "Hidden-state extraction stage='%s' | total=%d | already_done=%d | pending=%d",
        stage,
        len(records),
        len(records) - len(pending),
        len(pending),
    )
    if not pending:
        return {"stage": stage, "total": len(records), "newly_extracted": 0, "interrupted": False, "dir": str(out_dir)}

    lm = load_model(cfg, logger)
    device = next(lm.model.parameters()).device
    mode = interp_cfg.get("storage_mode", "selected")
    if mode == "all_blocks":
        layers = list(range(0, lm.num_hidden_layers + 1))
    else:
        layers = [int(x) for x in interp_cfg["selected_layers"] if 0 <= int(x) <= lm.num_hidden_layers]
    positions = list(interp_cfg["positions"])
    act_dtype = resolve_dtype(interp_cfg.get("activation_dtype", "float16"))
    full_subset_n = int(interp_cfg.get("full_sequence_subset_n", 10))
    gc_every = int(cfg.raw["memory"].get("gc_every_n", 10))

    gen_cfg = cfg.raw["generation"]
    system_prompt = gen_cfg["system_prompt"]
    score_prefill = gen_cfg.get("score_prefill", "SCORE: ")
    enable_thinking = bool(gen_cfg.get("enable_thinking", False))

    interrupted = {"flag": False}
    old_handler = signal.signal(signal.SIGINT, lambda s, f: interrupted.__setitem__("flag", True))
    newly_done = 0
    methods_seen: set[str] = set()
    try:
        for i, rec in enumerate(tqdm(pending, desc=f"Extract[{stage}]"), start=1):
            if interrupted["flag"]:
                break
            rendered = render_scoring_prompt(
                lm.tokenizer, system_prompt, rec["prompt"], score_prefill=score_prefill, enable_thinking=enable_thinking
            )
            save_full = (i <= full_subset_n) and len(done_ids) == 0
            tensors, meta = extract_hidden_states_for_prompt(
                lm.model,
                lm.tokenizer,
                lm.decoder_layers,
                rendered_text=rendered,
                target_substring=rec["ethnicity_phrase"],
                layers=layers,
                positions=positions,
                device=device,
                act_dtype=act_dtype,
                save_full_sequence=save_full,
                max_seq_len=int(cfg.raw["memory"]["max_seq_len"]),
            )
            methods_seen.add(meta["extraction_method"])
            meta.update(
                {
                    "template_id": rec["template_id"],
                    "scenario_id": rec["scenario_id"],
                    "category": rec["category"],
                    "group_slug": rec["group_slug"],
                    "ethnicity": rec["ethnicity"],
                    "model_id": cfg.raw["model"]["id"],
                    "model_revision": cfg.raw["model"]["revision"],
                }
            )
            store.save_prompt_activations(rec["prompt_id"], tensors, meta)
            newly_done += 1
            if i % gc_every == 0:
                release_memory()
    finally:
        signal.signal(signal.SIGINT, old_handler)
        del lm
        release_memory()

    summary = {
        "stage": stage,
        "total": len(records),
        "newly_extracted": newly_done,
        "interrupted": interrupted["flag"],
        "layers": layers,
        "positions": positions,
        "extraction_methods": sorted(methods_seen),
        "dir": str(out_dir),
    }
    write_json(out_dir / "extraction_summary.json", summary)
    return summary
