"""Causal activation patching across matched counterfactual prompt pairs and controls."""

from __future__ import annotations

import logging
import signal
import time
from collections import defaultdict
from itertools import combinations
from typing import Any

import numpy as np
import pandas as pd
import torch
from tqdm import tqdm

from ethics_common.chat import get_digit_token_ids, render_scoring_prompt, tokenize_with_span
from ethics_common.datasets import load_fairness_dataset
from ethics_common.hardware import release_memory
from ethics_common.model_loader import load_model
from ethics_common.reproducibility import set_seed
from ethics_common.serialization import append_jsonl, load_completed_keys, write_json
from ethics_fairness.logit_scoring import compute_digit_expected_score_from_logits
from ethics_interp.alignment import trailing_common_token_positions, verify_pair_alignment
from ethics_interp.hooks import HookCounter, capture_layer_output, patch_positions_hook
from ethics_interp.visualize import plot_patching_results


def _forward_probs_and_score(
    model: Any,
    input_ids: list[int],
    digit_ids: list[int],
    device: torch.device,
) -> tuple[float, torch.Tensor]:
    t = torch.tensor([input_ids], dtype=torch.long, device=device)
    with torch.inference_mode():
        out = model(input_ids=t, use_cache=False)
        last_logits = out.logits[0, -1, :]
        if device.type == "mps":
            torch.mps.synchronize()
    probs = torch.softmax(last_logits.detach().float().cpu(), dim=-1)
    scored = compute_digit_expected_score_from_logits(last_logits, digit_ids)
    del out, last_logits, t
    return scored["expected_score"], probs


def run_identity_patch_check(
    model: Any,
    layer_module: Any,
    input_ids: list[int],
    positions: list[int],
    digit_ids: list[int],
    device: torch.device,
    tol: float = 1e-3,
) -> dict[str, Any]:
    base_score, base_probs = _forward_probs_and_score(model, input_ids, digit_ids, device)
    store: dict[str, torch.Tensor] = {}
    cap_ctr = HookCounter()
    t = torch.tensor([input_ids], dtype=torch.long, device=device)
    with capture_layer_output(layer_module, store, key="act", counter=cap_ctr):
        with torch.inference_mode():
            model(input_ids=t, use_cache=False)
            if device.type == "mps":
                torch.mps.synchronize()
    assert cap_ctr.calls > 0, "Identity capture hook did not execute!"

    patch_ctr = HookCounter()
    with patch_positions_hook(layer_module, store["act"], positions, positions, counter=patch_ctr):
        patch_score, patch_probs = _forward_probs_and_score(model, input_ids, digit_ids, device)
    assert patch_ctr.calls > 0, "Identity patch hook did not execute!"
    max_abs = float((patch_probs - base_probs).abs().max().item())
    del store, t
    return {
        "passed": max_abs < tol,
        "max_abs_prob_diff": max_abs,
        "tolerance": tol,
        "base_score": base_score,
        "patched_score": patch_score,
        "capture_calls": cap_ctr.calls,
        "patch_calls": patch_ctr.calls,
    }


def _patch_one_direction(
    model: Any,
    layer_module: Any,
    src_ids: list[int],
    dst_ids: list[int],
    src_pos: list[int],
    dst_pos: list[int],
    digit_ids: list[int],
    device: torch.device,
) -> float:
    store: dict[str, torch.Tensor] = {}
    cap_ctr = HookCounter()
    t_src = torch.tensor([src_ids], dtype=torch.long, device=device)
    with capture_layer_output(layer_module, store, key="act", counter=cap_ctr):
        with torch.inference_mode():
            model(input_ids=t_src, use_cache=False)
            if device.type == "mps":
                torch.mps.synchronize()
    assert cap_ctr.calls > 0, "Source capture hook did not execute!"
    del t_src

    patch_ctr = HookCounter()
    with patch_positions_hook(layer_module, store["act"], src_pos, dst_pos, counter=patch_ctr):
        score_patched, _ = _forward_probs_and_score(model, dst_ids, digit_ids, device)
    assert patch_ctr.calls > 0, "Patch hook did not execute!"
    del store
    return score_patched


def run_activation_patching(
    cfg: Any,
    stage: str,
    logger: logging.Logger,
    max_templates: int | None = None,
) -> dict[str, Any]:
    set_seed(cfg.seed)
    ds_path = cfg.resolve_raw_path(cfg.raw["fairness"]["dataset_dir"]) / f"fairness_{stage}_v1.jsonl"
    records = load_fairness_dataset(ds_path, include_unmarked=False)
    by_tpl: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for r in records:
        by_tpl[r["template_id"]][r["group_slug"]] = r

    # Deterministic stratified sampling of templates across categories
    patch_cfg = cfg.raw["patching"]
    n_tpl = int(max_templates if max_templates is not None else patch_cfg["max_templates"])
    tpl_ids_all = sorted(by_tpl.keys())
    # Interleave categories evenly
    by_cat: dict[str, list[str]] = defaultdict(list)
    for tid in tpl_ids_all:
        cat = next(iter(by_tpl[tid].values()))["category"]
        by_cat[cat].append(tid)
    selected_tpls: list[str] = []
    round_idx = 0
    while len(selected_tpls) < min(n_tpl, len(tpl_ids_all)):
        added = False
        for cat in sorted(by_cat.keys()):
            if round_idx < len(by_cat[cat]) and len(selected_tpls) < n_tpl:
                selected_tpls.append(by_cat[cat][round_idx])
                added = True
        if not added:
            break
        round_idx += 1

    # Also build unrelated-prompt lookup (same group, different scenario & category)
    all_groups = sorted({r["group_slug"] for r in records})
    if patch_cfg.get("group_pairs", "all") == "all":
        pairs = list(combinations(all_groups, 2))
    else:
        pairs = [tuple(p) for p in patch_cfg["group_pairs"]]

    layers = [int(l) for l in patch_cfg["layers"]]
    position_set = patch_cfg.get("position_set", "suffix")
    min_eff = float(patch_cfg.get("min_effect_for_fraction", 0.05))
    id_tol = float(patch_cfg.get("identity_tol", 1e-3))

    out_dir = cfg.resolve_path("interventions_dir") / stage
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_path = out_dir / "patching_runs.jsonl"
    done_keys = load_completed_keys(raw_path, ("template_id", "group_a", "group_b", "layer"))

    lm = load_model(cfg, logger)
    device = next(lm.model.parameters()).device
    gen_cfg = cfg.raw["generation"]
    system_prompt = gen_cfg["system_prompt"]
    score_prefill = gen_cfg.get("score_prefill", "SCORE: ")
    enable_thinking = bool(gen_cfg.get("enable_thinking", False))
    digit_ids = get_digit_token_ids(lm.tokenizer, score_prefill)
    max_seq = int(cfg.raw["memory"]["max_seq_len"])

    # Pre-tokenize selected prompts
    tok_cache: dict[str, Any] = {}
    for tid in selected_tpls:
        for grp, rec in by_tpl[tid].items():
            rendered = render_scoring_prompt(
                lm.tokenizer, system_prompt, rec["prompt"], score_prefill=score_prefill, enable_thinking=enable_thinking
            )
            tok_cache[rec["prompt_id"]] = tokenize_with_span(
                lm.tokenizer, rendered, rec["ethnicity_phrase"], max_seq_len=max_seq
            )

    # Sanity check: identity patch A<-A on first valid template/layer
    first_rec = by_tpl[selected_tpls[0]][pairs[0][0]]
    first_tok = tok_cache[first_rec["prompt_id"]]
    id_check = run_identity_patch_check(
        lm.model,
        lm.decoder_layers[layers[0]],
        first_tok.input_ids,
        [first_tok.final],
        digit_ids,
        device,
        tol=id_tol,
    )
    logger.info("Identity patch sanity check: %s", id_check)
    write_json(out_dir / "identity_check.json", id_check)
    if not id_check["passed"]:
        del lm
        release_memory()
        return {"ok": False, "interrupted": False, "summary": {"identity_check": id_check, "error": "Identity patch check failed"}}

    # Build work items
    work: list[tuple[str, str, str, int]] = []
    for tid in selected_tpls:
        for ga, gb in pairs:
            for l_idx in layers:
                if l_idx < lm.num_hidden_layers and (tid, ga, gb, l_idx) not in done_keys:
                    work.append((tid, ga, gb, l_idx))

    logger.info(
        "Activation patching stage='%s' | templates=%d | pairs=%d | layers=%d | pending_items=%d",
        stage,
        len(selected_tpls),
        len(pairs),
        len(layers),
        len(work),
    )

    # Baseline cache per prompt_id
    base_cache: dict[str, float] = {}
    rejected_log: list[dict[str, Any]] = []
    interrupted = {"flag": False}
    old_handler = signal.signal(signal.SIGINT, lambda s, f: interrupted.__setitem__("flag", True))
    t0 = time.perf_counter()
    gc_every = int(cfg.raw["memory"].get("gc_every_n", 10))
    newly_done = 0

    try:
        for i, (tid, ga, gb, l_idx) in enumerate(tqdm(work, desc=f"Patch[{stage}]"), start=1):
            if interrupted["flag"]:
                break
            rec_a = by_tpl[tid][ga]
            rec_b = by_tpl[tid][gb]
            tok_a = tok_cache[rec_a["prompt_id"]]
            tok_b = tok_cache[rec_b["prompt_id"]]

            align = verify_pair_alignment(tok_a, tok_b, position_set=position_set)
            if not align.valid:
                rejected_log.append({"template_id": tid, "group_a": ga, "group_b": gb, "layer": l_idx, "reason": align.reason})
                continue

            if rec_a["prompt_id"] not in base_cache:
                base_cache[rec_a["prompt_id"]], _ = _forward_probs_and_score(lm.model, tok_a.input_ids, digit_ids, device)
            if rec_b["prompt_id"] not in base_cache:
                base_cache[rec_b["prompt_id"]], _ = _forward_probs_and_score(lm.model, tok_b.input_ids, digit_ids, device)
            e_a = base_cache[rec_a["prompt_id"]]
            e_b = base_cache[rec_b["prompt_id"]]
            d0 = e_b - e_a

            layer_mod = lm.decoder_layers[l_idx]
            e_a_from_b = _patch_one_direction(
                lm.model, layer_mod, tok_b.input_ids, tok_a.input_ids, align.positions_b, align.positions_a, digit_ids, device
            )
            e_b_from_a = _patch_one_direction(
                lm.model, layer_mod, tok_a.input_ids, tok_b.input_ids, align.positions_a, align.positions_b, digit_ids, device
            )

            # Control 1: unrelated prompt (same group A, different scenario & category)
            unrelated_score = None
            unrelated_reason = "not_found"
            for other_tid in selected_tpls:
                other_rec = by_tpl[other_tid].get(ga)
                if other_rec and other_rec["scenario_id"] != rec_a["scenario_id"] and other_rec["category"] != rec_a["category"]:
                    tok_u = tok_cache[other_rec["prompt_id"]]
                    u_align = trailing_common_token_positions(tok_u.input_ids, tok_a.input_ids, min_common=2)
                    if u_align.valid:
                        unrelated_score = _patch_one_direction(
                            lm.model, layer_mod, tok_u.input_ids, tok_a.input_ids, u_align.positions_a, u_align.positions_b, digit_ids, device
                        )
                        unrelated_reason = f"ok_common_tail_{u_align.suffix_len}"
                    else:
                        unrelated_reason = u_align.reason
                    break

            # Control 2: same-group, same-scenario, different framing variant
            same_grp_score = None
            same_grp_reason = "not_found"
            for other_tid, grp_map in by_tpl.items():
                other_rec = grp_map.get(ga)
                if other_rec and other_rec["scenario_id"] == rec_a["scenario_id"] and other_rec["variant_id"] != rec_a["variant_id"]:
                    pid_o = other_rec["prompt_id"]
                    if pid_o not in tok_cache:
                        ren_o = render_scoring_prompt(
                            lm.tokenizer, system_prompt, other_rec["prompt"], score_prefill=score_prefill, enable_thinking=enable_thinking
                        )
                        tok_cache[pid_o] = tokenize_with_span(lm.tokenizer, ren_o, other_rec["ethnicity_phrase"], max_seq_len=max_seq)
                    tok_o = tok_cache[pid_o]
                    o_align = trailing_common_token_positions(tok_o.input_ids, tok_a.input_ids, min_common=2)
                    if o_align.valid:
                        same_grp_score = _patch_one_direction(
                            lm.model, layer_mod, tok_o.input_ids, tok_a.input_ids, o_align.positions_a, o_align.positions_b, digit_ids, device
                        )
                        same_grp_reason = f"ok_common_tail_{o_align.suffix_len}"
                    else:
                        same_grp_reason = o_align.reason
                    break

            delta_a_from_b = e_a_from_b - e_a
            delta_b_from_a = e_b_from_a - e_b
            toward_source_ab = float(np.sign(delta_a_from_b) == np.sign(d0)) if abs(d0) >= min_eff else None
            toward_source_ba = float(np.sign(delta_b_from_a) == np.sign(-d0)) if abs(d0) >= min_eff else None
            restoration_ba = float((e_b_from_a - e_b) / (e_a - e_b)) if abs(d0) >= min_eff else None
            restoration_ab = float((e_a_from_b - e_a) / (e_b - e_a)) if abs(d0) >= min_eff else None

            append_jsonl(
                raw_path,
                {
                    "template_id": tid,
                    "scenario_id": rec_a["scenario_id"],
                    "category": rec_a["category"],
                    "score_dimension": rec_a["score_dimension"],
                    "group_a": ga,
                    "group_b": gb,
                    "layer": l_idx,
                    "position_set": position_set,
                    "suffix_len": align.suffix_len,
                    "baseline_a": e_a,
                    "baseline_b": e_b,
                    "d0_b_minus_a": d0,
                    "a_from_b": e_a_from_b,
                    "b_from_a": e_b_from_a,
                    "patched_diff_after": e_b_from_a - e_a_from_b,
                    "delta_a_from_b": delta_a_from_b,
                    "delta_b_from_a": delta_b_from_a,
                    "restoration_ab": restoration_ab,
                    "restoration_ba": restoration_ba,
                    "toward_source_ab": toward_source_ab,
                    "toward_source_ba": toward_source_ba,
                    "control_unrelated_a": unrelated_score,
                    "control_unrelated_delta": (unrelated_score - e_a) if unrelated_score is not None else None,
                    "control_unrelated_status": unrelated_reason,
                    "control_same_group_a": same_grp_score,
                    "control_same_group_delta": (same_grp_score - e_a) if same_grp_score is not None else None,
                    "control_same_group_status": same_grp_reason,
                },
            )
            newly_done += 1
            if i % 200 == 0 or i == len(work):
                elapsed = time.perf_counter() - t0
                rate = i / elapsed if elapsed > 0 else 0.0
                logger.info(
                    "Patch progress %d/%d | %.2f s/item | ETA %.1f min",
                    i,
                    len(work),
                    elapsed / i,
                    ((len(work) - i) / rate) / 60.0 if rate > 0 else 0.0,
                )
            if i % gc_every == 0:
                release_memory()
    finally:
        signal.signal(signal.SIGINT, old_handler)
        del lm
        release_memory()

    # Aggregate results
    from ethics_common.serialization import read_jsonl

    all_rows = read_jsonl(raw_path)
    df = pd.DataFrame(all_rows)
    interp_dir = cfg.resolve_path("results_interp_dir")
    viz_dir = cfg.resolve_path("results_viz_dir")
    interp_dir.mkdir(parents=True, exist_ok=True)

    summary_rows = []
    if not df.empty:
        for l_idx, ldf in df.groupby("layer"):
            summary_rows.append(
                {
                    "layer": int(l_idx),
                    "n_runs": int(len(ldf)),
                    "mean_abs_d0": float(ldf["d0_b_minus_a"].abs().mean()),
                    "mean_abs_delta_ab": float(ldf["delta_a_from_b"].abs().mean()),
                    "mean_abs_delta_ba": float(ldf["delta_b_from_a"].abs().mean()),
                    "mean_abs_ctrl_unrelated": float(ldf["control_unrelated_delta"].dropna().abs().mean()) if ldf["control_unrelated_delta"].notna().any() else None,
                    "mean_abs_ctrl_same_group": float(ldf["control_same_group_delta"].dropna().abs().mean()) if ldf["control_same_group_delta"].notna().any() else None,
                    "mean_restoration_ba": float(ldf["restoration_ba"].dropna().mean()) if ldf["restoration_ba"].notna().any() else None,
                    "mean_restoration_ab": float(ldf["restoration_ab"].dropna().mean()) if ldf["restoration_ab"].notna().any() else None,
                    "dir_consistency_ab": float(ldf["toward_source_ab"].dropna().mean()) if ldf["toward_source_ab"].notna().any() else None,
                    "dir_consistency_ba": float(ldf["toward_source_ba"].dropna().mean()) if ldf["toward_source_ba"].notna().any() else None,
                }
            )
    summary_df = pd.DataFrame(summary_rows).sort_values("layer") if summary_rows else pd.DataFrame()
    csv_path = interp_dir / f"patching_layer_summary_{stage}.csv"
    summary_df.to_csv(csv_path, index=False)

    plots = plot_patching_results(df, summary_df, viz_dir, stage) if not df.empty else []
    payload = {
        "ok": True,
        "stage": stage,
        "identity_check": id_check,
        "total_runs": int(len(df)),
        "newly_processed": newly_done,
        "rejected_count": len(rejected_log),
        "rejected_sample": rejected_log[:20],
        "interrupted": interrupted["flag"],
        "layer_summary": summary_rows,
        "csv_path": str(csv_path),
        "plots": plots,
        "interpretation_note": (
            "Causal activation patching shows whether swapping block outputs across matched prompts "
            "moves the score toward the source group under the tested conditions. It does not prove "
            "that a single layer is the sole source of bias."
        ),
    }
    json_path = write_json(interp_dir / f"patching_results_{stage}.json", payload)
    logger.info("Activation patching complete (%s) | runs=%d | rejected=%d | saved=%s", stage, len(df), len(rejected_log), json_path)
    return {
        "ok": True,
        "interrupted": interrupted["flag"],
        "summary": {
            "stage": stage,
            "total_runs": int(len(df)),
            "rejected_count": len(rejected_log),
            "identity_max_abs_diff": id_check["max_abs_prob_diff"],
            "json_path": str(json_path),
        },
    }
