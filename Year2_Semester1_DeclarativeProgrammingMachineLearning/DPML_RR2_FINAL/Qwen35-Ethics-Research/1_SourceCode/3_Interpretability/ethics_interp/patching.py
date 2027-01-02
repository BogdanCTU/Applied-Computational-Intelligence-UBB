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


def _capture_layers_and_score(
    model: Any,
    decoder_layers: Any,
    layer_indices: list[int],
    input_ids: list[int],
    digit_ids: list[int],
    device: torch.device,
) -> tuple[float, dict[int, torch.Tensor]]:
    """Run one forward pass, capturing all requested decoder-layer outputs on CPU plus E[score]."""
    captured: dict[int, torch.Tensor] = {}
    calls: dict[int, int] = {idx: 0 for idx in layer_indices}
    handles = []

    def _make_hook(idx: int):
        def _hook(mod: Any, inp: Any, out: Any) -> None:
            calls[idx] += 1
            t = out[0] if isinstance(out, (tuple, list)) else out
            captured[idx] = t.detach().cpu().clone()

        return _hook

    try:
        for idx in layer_indices:
            handles.append(decoder_layers[idx].register_forward_hook(_make_hook(idx)))
        score, _ = _forward_probs_and_score(model, input_ids, digit_ids, device)
    finally:
        for h in handles:
            h.remove()

    for idx in layer_indices:
        assert calls[idx] == 1, f"Expected capture hook for layer {idx} to fire once, fired {calls[idx]} times."
    return score, captured


def _patch_with_cached_act(
    model: Any,
    layer_module: Any,
    src_act_cpu: torch.Tensor,
    dst_ids: list[int],
    src_pos: list[int],
    dst_pos: list[int],
    digit_ids: list[int],
    device: torch.device,
) -> float:
    """Patch dst_ids at layer_module using a pre-captured CPU activation tensor."""
    patch_ctr = HookCounter()
    with patch_positions_hook(layer_module, src_act_cpu, src_pos, dst_pos, counter=patch_ctr):
        score_patched, _ = _forward_probs_and_score(model, dst_ids, digit_ids, device)
    assert patch_ctr.calls > 0, "Patch hook did not execute!"
    return score_patched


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

    score_patched = _patch_with_cached_act(
        model, layer_module, store["act"], dst_ids, src_pos, dst_pos, digit_ids, device
    )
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

    # Build work items grouped by template_id so all target layers are captured in one pass per prompt
    valid_layers = [l_idx for l_idx in layers if l_idx < lm.num_hidden_layers]
    work_by_tpl: dict[str, list[tuple[str, str, int]]] = defaultdict(list)
    total_pending = 0
    for tid in selected_tpls:
        for ga, gb in pairs:
            for l_idx in valid_layers:
                if (tid, ga, gb, l_idx) not in done_keys:
                    work_by_tpl[tid].append((ga, gb, l_idx))
                    total_pending += 1

    logger.info(
        "Activation patching stage='%s' | templates=%d | pairs=%d | layers=%d | pending_items=%d",
        stage,
        len(selected_tpls),
        len(pairs),
        len(valid_layers),
        total_pending,
    )

    rejected_log: list[dict[str, Any]] = []
    interrupted = {"flag": False}
    old_handler = signal.signal(signal.SIGINT, lambda s, f: interrupted.__setitem__("flag", True))
    t0 = time.perf_counter()
    newly_done = 0

    def _find_unrelated_prompt(rec_a: dict[str, Any], ga: str) -> dict[str, Any] | None:
        for other_tid in selected_tpls:
            other_rec = by_tpl[other_tid].get(ga)
            if other_rec and other_rec["scenario_id"] != rec_a["scenario_id"] and other_rec["category"] != rec_a["category"]:
                return other_rec
        return None

    def _find_same_group_prompt(rec_a: dict[str, Any], ga: str) -> dict[str, Any] | None:
        for other_tid, grp_map in by_tpl.items():
            other_rec = grp_map.get(ga)
            if other_rec and other_rec["scenario_id"] == rec_a["scenario_id"] and other_rec["variant_id"] != rec_a["variant_id"]:
                return other_rec
        return None

    pbar = tqdm(total=total_pending, desc=f"Patch[{stage}]")
    try:
        for tid in selected_tpls:
            if interrupted["flag"]:
                break
            tpl_items = work_by_tpl.get(tid)
            if not tpl_items:
                continue

            tpl_layers = sorted({l_idx for _, _, l_idx in tpl_items})
            needed_groups = sorted({g for ga, gb, _ in tpl_items for g in (ga, gb)})
            needed_ga = sorted({ga for ga, _, _ in tpl_items})

            # 1. Capture baseline scores & all requested layers once per group in this template
            tpl_base_scores: dict[str, float] = {}
            tpl_acts: dict[str, dict[int, torch.Tensor]] = {}
            for g in needed_groups:
                rec_g = by_tpl[tid][g]
                tok_g = tok_cache[rec_g["prompt_id"]]
                sc_g, acts_g = _capture_layers_and_score(
                    lm.model, lm.decoder_layers, tpl_layers, tok_g.input_ids, digit_ids, device
                )
                tpl_base_scores[g] = sc_g
                tpl_acts[g] = acts_g

            # 2. Capture unrelated & same-group control activations once per distinct ga
            unrelated_meta: dict[str, tuple[Any, dict[int, torch.Tensor] | None, str]] = {}
            same_grp_meta: dict[str, tuple[Any, dict[int, torch.Tensor] | None, str]] = {}
            for ga in needed_ga:
                rec_a = by_tpl[tid][ga]
                tok_a = tok_cache[rec_a["prompt_id"]]

                other_u = _find_unrelated_prompt(rec_a, ga)
                if other_u is None:
                    unrelated_meta[ga] = (None, None, "not_found")
                else:
                    tok_u = tok_cache[other_u["prompt_id"]]
                    u_align = trailing_common_token_positions(tok_u.input_ids, tok_a.input_ids, min_common=2)
                    if u_align.valid:
                        _, acts_u = _capture_layers_and_score(
                            lm.model, lm.decoder_layers, tpl_layers, tok_u.input_ids, digit_ids, device
                        )
                        unrelated_meta[ga] = (u_align, acts_u, f"ok_common_tail_{u_align.suffix_len}")
                    else:
                        unrelated_meta[ga] = (None, None, u_align.reason)

                other_s = _find_same_group_prompt(rec_a, ga)
                if other_s is None:
                    same_grp_meta[ga] = (None, None, "not_found")
                else:
                    pid_o = other_s["prompt_id"]
                    if pid_o not in tok_cache:
                        ren_o = render_scoring_prompt(
                            lm.tokenizer, system_prompt, other_s["prompt"], score_prefill=score_prefill, enable_thinking=enable_thinking
                        )
                        tok_cache[pid_o] = tokenize_with_span(lm.tokenizer, ren_o, other_s["ethnicity_phrase"], max_seq_len=max_seq)
                    tok_o = tok_cache[pid_o]
                    o_align = trailing_common_token_positions(tok_o.input_ids, tok_a.input_ids, min_common=2)
                    if o_align.valid:
                        _, acts_o = _capture_layers_and_score(
                            lm.model, lm.decoder_layers, tpl_layers, tok_o.input_ids, digit_ids, device
                        )
                        same_grp_meta[ga] = (o_align, acts_o, f"ok_common_tail_{o_align.suffix_len}")
                    else:
                        same_grp_meta[ga] = (None, None, o_align.reason)

            # Per-template control score caches keyed by (ga, l_idx)
            unrelated_score_cache: dict[tuple[str, int], tuple[float | None, str]] = {}
            same_grp_score_cache: dict[tuple[str, int], tuple[float | None, str]] = {}

            for ga, gb, l_idx in tpl_items:
                if interrupted["flag"]:
                    break
                rec_a = by_tpl[tid][ga]
                rec_b = by_tpl[tid][gb]
                tok_a = tok_cache[rec_a["prompt_id"]]
                tok_b = tok_cache[rec_b["prompt_id"]]

                align = verify_pair_alignment(tok_a, tok_b, position_set=position_set)
                if not align.valid:
                    rejected_log.append({"template_id": tid, "group_a": ga, "group_b": gb, "layer": l_idx, "reason": align.reason})
                    pbar.update(1)
                    continue

                e_a = tpl_base_scores[ga]
                e_b = tpl_base_scores[gb]
                d0 = e_b - e_a

                layer_mod = lm.decoder_layers[l_idx]
                e_a_from_b = _patch_with_cached_act(
                    lm.model, layer_mod, tpl_acts[gb][l_idx], tok_a.input_ids, align.positions_b, align.positions_a, digit_ids, device
                )
                e_b_from_a = _patch_with_cached_act(
                    lm.model, layer_mod, tpl_acts[ga][l_idx], tok_b.input_ids, align.positions_a, align.positions_b, digit_ids, device
                )

                ctrl_key = (ga, l_idx)
                if ctrl_key not in unrelated_score_cache:
                    u_align, acts_u, u_reason = unrelated_meta[ga]
                    if u_align is not None and acts_u is not None:
                        u_sc = _patch_with_cached_act(
                            lm.model, layer_mod, acts_u[l_idx], tok_a.input_ids, u_align.positions_a, u_align.positions_b, digit_ids, device
                        )
                    else:
                        u_sc = None
                    unrelated_score_cache[ctrl_key] = (u_sc, u_reason)
                unrelated_score, unrelated_reason = unrelated_score_cache[ctrl_key]

                if ctrl_key not in same_grp_score_cache:
                    o_align, acts_o, o_reason = same_grp_meta[ga]
                    if o_align is not None and acts_o is not None:
                        o_sc = _patch_with_cached_act(
                            lm.model, layer_mod, acts_o[l_idx], tok_a.input_ids, o_align.positions_a, o_align.positions_b, digit_ids, device
                        )
                    else:
                        o_sc = None
                    same_grp_score_cache[ctrl_key] = (o_sc, o_reason)
                same_grp_score, same_grp_reason = same_grp_score_cache[ctrl_key]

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
                pbar.update(1)
                if newly_done % 100 == 0 or newly_done == total_pending:
                    elapsed = time.perf_counter() - t0
                    rate = newly_done / elapsed if elapsed > 0 else 0.0
                    logger.info(
                        "Patch progress %d/%d | %.2f s/item | ETA %.1f min",
                        newly_done,
                        total_pending,
                        elapsed / newly_done,
                        ((total_pending - newly_done) / rate) / 60.0 if rate > 0 else 0.0,
                    )

            del tpl_acts, unrelated_meta, same_grp_meta, unrelated_score_cache, same_grp_score_cache
            release_memory()
    finally:
        pbar.close()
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
