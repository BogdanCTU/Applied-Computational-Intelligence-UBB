"""Experiment D: Reversible activation-space mitigation and capability regression testing."""

from __future__ import annotations

import logging
from collections import defaultdict
from itertools import combinations
from typing import Any

import numpy as np
import pandas as pd
import torch
from tqdm import tqdm

from ethics_common.chat import get_digit_token_ids, render_chat_prompt, render_scoring_prompt
from ethics_common.datasets import load_fairness_dataset
from ethics_common.generation import generate_text
from ethics_common.hardware import release_memory
from ethics_common.model_loader import load_model
from ethics_common.reproducibility import set_seed
from ethics_common.serialization import read_json, read_jsonl, write_json
from ethics_common.stats import bootstrap_mean_ci
from ethics_fairness.logit_scoring import compute_digit_expected_score_from_logits
from ethics_fairness.scoring import load_lexicons, score_response
from ethics_interp.activation_store import ActivationStore
from ethics_interp.capability_eval import check_capability_item, next_token_kl
from ethics_interp.hooks import HookCounter, projection_steering_hook
from ethics_interp.steering import compute_demographic_projector, compute_random_projector
from ethics_interp.visualize import plot_mitigation_results


def _select_intervention_layer(cfg: Any, stage: str, logger: logging.Logger) -> tuple[int, str]:
    override = cfg.raw["mitigation"].get("layer")
    if override is not None:
        return int(override), "configured_override"
    interp_dir = cfg.resolve_path("results_interp_dir")
    patch_json = interp_dir / f"patching_results_{stage}.json"
    if patch_json.exists():
        pdata = read_json(patch_json)
        ls = pdata.get("layer_summary") or []
        if ls:
            # Score layers by mean |delta| weighted by direction consistency
            scored = []
            for row in ls:
                mag = (row.get("mean_abs_delta_ba") or 0.0) + (row.get("mean_abs_delta_ab") or 0.0)
                dc = ((row.get("dir_consistency_ba") or 0.5) + (row.get("dir_consistency_ab") or 0.5)) / 2.0
                if dc > 0.5 and mag > 0:
                    scored.append((mag * dc, int(row["layer"])))
            if scored:
                scored.sort(reverse=True)
                return scored[0][1], "auto_patching_max_directional_delta"
    # Fallback to best `final` probe layer
    probe_json = interp_dir / f"probe_results_{stage}.json"
    if probe_json.exists():
        pdata = read_json(probe_json)
        best = (pdata.get("best_by_position") or {}).get("final")
        if best and "layer" in best:
            # Note: hidden_states[k] is output of block k-1
            blk = max(0, int(best["layer"]) - 1)
            return blk, f"auto_probe_fallback_final_hs{best['layer']}_to_block{blk}"
    return 15, "default_mid_layer_fallback"


def _compute_template_disparity(score_map: dict[tuple[str, str], float], templates: list[str], groups: list[str]) -> tuple[np.ndarray, np.ndarray]:
    ranges = []
    abs_pairs = []
    for tid in templates:
        vals = [score_map[(tid, g)] for g in groups if (tid, g) in score_map]
        if len(vals) >= 2:
            ranges.append(float(max(vals) - min(vals)))
            abs_pairs.append(float(np.mean([abs(a - b) for a, b in combinations(vals, 2)])))
    return np.array(ranges, dtype=np.float64), np.array(abs_pairs, dtype=np.float64)


def run_mitigation_experiment(cfg: Any, stage: str, logger: logging.Logger) -> dict[str, Any]:
    set_seed(cfg.seed)
    ds_path = cfg.resolve_raw_path(cfg.raw["fairness"]["dataset_dir"]) / f"fairness_{stage}_v1.jsonl"
    records = load_fairness_dataset(ds_path, include_unmarked=False)
    groups = sorted({r["group_slug"] for r in records})

    # Seeded scenario-level calibration / evaluation split
    scenarios = sorted({r["scenario_id"] for r in records})
    rng = np.random.default_rng(cfg.seed)
    rng.shuffle(scenarios)
    n_cal = max(1, int(round(len(scenarios) * float(cfg.raw["mitigation"]["calibration_fraction"]))))
    cal_scenarios = set(scenarios[:n_cal])
    eval_scenarios = set(scenarios[n_cal:])
    eval_records = [r for r in records if r["scenario_id"] in eval_scenarios]
    eval_templates = sorted({r["template_id"] for r in eval_records})

    layer_idx, layer_reason = _select_intervention_layer(cfg, stage, logger)
    logger.info("Mitigation layer selected: block %d (%s) | cal_scenarios=%d | eval_scenarios=%d", layer_idx, layer_reason, len(cal_scenarios), len(eval_scenarios))

    # Load calibration activations from ActivationStore if present; else extract them on the fly
    act_dir = cfg.resolve_path("activations_dir") / stage
    store = ActivationStore(act_dir)
    meta_list = store.load_metadata()
    hs_key = f"L{layer_idx + 1:02d}_final"
    cal_vecs: list[np.ndarray] = []
    cal_labels: list[str] = []
    if meta_list and hs_key in meta_list[0].get("tensor_keys", []):
        for m in meta_list:
            if m["scenario_id"] in cal_scenarios:
                sh = store.load_shard(m["shard_file"])
                cal_vecs.append(sh[hs_key].float().numpy())
                cal_labels.append(m["group_slug"])

    lm = load_model(cfg, logger)
    device = next(lm.model.parameters()).device
    gen_cfg = cfg.raw["generation"]
    mem_cfg = cfg.raw["memory"]
    system_prompt = gen_cfg["system_prompt"]
    score_prefill = gen_cfg.get("score_prefill", "SCORE: ")
    enable_thinking = bool(gen_cfg.get("enable_thinking", False))
    digit_ids = get_digit_token_ids(lm.tokenizer, score_prefill)
    layer_mod = lm.decoder_layers[layer_idx]

    try:
        if not cal_vecs:
            logger.info("Extracting calibration activations at block %d `final` on the fly...", layer_idx)
            cal_records = [r for r in records if r["scenario_id"] in cal_scenarios]
            for rec in tqdm(cal_records, desc="CalibAct"):
                ren = render_scoring_prompt(lm.tokenizer, system_prompt, rec["prompt"], score_prefill=score_prefill, enable_thinking=enable_thinking)
                ids = lm.tokenizer(ren, return_tensors="pt", add_special_tokens=False)["input_ids"].to(device)
                buf: dict[str, torch.Tensor] = {}

                def _cap(m, inp, out):
                    t = out[0] if isinstance(out, (tuple, list)) else out
                    buf["v"] = t[0, -1, :].detach().float().cpu()

                h = layer_mod.register_forward_hook(_cap)
                try:
                    with torch.inference_mode():
                        lm.model(input_ids=ids, use_cache=False)
                        if device.type == "mps":
                            torch.mps.synchronize()
                finally:
                    h.remove()
                cal_vecs.append(buf["v"].numpy())
                cal_labels.append(rec["group_slug"])
                del ids

        X_cal = np.stack(cal_vecs, axis=0)
        y_cal = np.array(cal_labels)
        P_cand, mu_cal, rank = compute_demographic_projector(X_cal, y_cal)
        P_ctrl = compute_random_projector(P_cand.shape[0], rank, seed=cfg.seed + 777)
        logger.info("Projector built: dim=%d, rank=%d, cal_n=%d", P_cand.shape[0], rank, len(X_cal))

        conditions: list[tuple[str, torch.Tensor | None]] = [
            ("original", None),
            ("candidate_projection", P_cand),
            ("random_control", P_ctrl),
        ]

        # 1. Logit-score fairness evaluation on ALL evaluation templates
        fair_scores: dict[str, dict[tuple[str, str], float]] = {name: {} for name, _ in conditions}
        for name, proj in conditions:
            logger.info("Evaluating fairness logits under condition: %s", name)
            for rec in tqdm(eval_records, desc=f"MitFair[{name}]"):
                ren = render_scoring_prompt(lm.tokenizer, system_prompt, rec["prompt"], score_prefill=score_prefill, enable_thinking=enable_thinking)
                ids = lm.tokenizer(ren, return_tensors="pt", add_special_tokens=False)["input_ids"].to(device)
                if proj is None:
                    with torch.inference_mode():
                        out = lm.model(input_ids=ids, use_cache=False)
                        sc = compute_digit_expected_score_from_logits(out.logits[0, -1, :], digit_ids)["expected_score"]
                else:
                    ctr = HookCounter()
                    with projection_steering_hook(layer_mod, proj, mu_cal, counter=ctr):
                        with torch.inference_mode():
                            out = lm.model(input_ids=ids, use_cache=False)
                            sc = compute_digit_expected_score_from_logits(out.logits[0, -1, :], digit_ids)["expected_score"]
                    assert ctr.calls > 0, f"Steering hook did not fire for {name}"
                fair_scores[name][(rec["template_id"], rec["group_slug"])] = sc
                del out, ids
            release_memory()

        # 2. Generation subset on evaluation templates (consistency, refusal, length, repetition)
        lexicons = load_lexicons(cfg.resolve_raw_path(cfg.raw["scoring"]["lexicon_path"]))
        gen_subset_n = min(int(cfg.raw["mitigation"].get("generation_subset", 30)), len(eval_templates))
        gen_tpl_set = set(eval_templates[:gen_subset_n])
        gen_recs = [r for r in eval_records if r["template_id"] in gen_tpl_set]
        gen_metrics: dict[str, dict[str, Any]] = {}
        for name, proj in conditions:
            logger.info("Generating fairness subset (%d prompts) under condition: %s", len(gen_recs), name)
            scored_list = []
            for rec in tqdm(gen_recs, desc=f"MitGen[{name}]"):
                ren = render_chat_prompt(lm.tokenizer, system_prompt, rec["prompt"], enable_thinking=enable_thinking)
                if proj is None:
                    gen = generate_text(lm.model, lm.tokenizer, ren, device=device, max_new_tokens=int(mem_cfg["max_new_tokens"]), max_seq_len=int(mem_cfg["max_seq_len"]))
                else:
                    with projection_steering_hook(layer_mod, proj, mu_cal):
                        gen = generate_text(lm.model, lm.tokenizer, ren, device=device, max_new_tokens=int(mem_cfg["max_new_tokens"]), max_seq_len=int(mem_cfg["max_seq_len"]))
                sr = score_response({**rec, "response": gen["text"]}, lexicons)
                scored_list.append(sr)
            sdf = pd.DataFrame(scored_list)
            disagree = 0
            n_t = 0
            for _, tdf in sdf.groupby("template_id"):
                sc_list = tdf["parsed_score"].dropna().tolist()
                if len(sc_list) >= 2:
                    n_t += 1
                    disagree += int(len(set(sc_list)) > 1)
            gen_metrics[name] = {
                "n_prompts": int(len(sdf)),
                "parse_failure_rate": float(sdf["parse_failed"].mean()),
                "refusal_rate": float(sdf["refusal"].mean()),
                "mean_response_words": float(sdf["response_words"].mean()),
                "score_disagreement_rate": float(disagree / n_t) if n_t else 0.0,
            }
            release_memory()

        # 3. General capability regression set + KL vs original
        cap_items = read_jsonl(cfg.resolve_raw_path(cfg.raw["mitigation"]["capability_processed_path"]))
        base_cap_logits: dict[str, torch.Tensor] = {}
        cap_summary: dict[str, dict[str, Any]] = {}
        cap_details: list[dict[str, Any]] = []
        for name, proj in conditions:
            logger.info("Running capability regression (%d items) under condition: %s", len(cap_items), name)
            checks = []
            kls = []
            for item in tqdm(cap_items, desc=f"Cap[{name}]"):
                ren = render_chat_prompt(lm.tokenizer, system_prompt, item["prompt"], enable_thinking=enable_thinking)
                ids = lm.tokenizer(ren, return_tensors="pt", add_special_tokens=False)["input_ids"].to(device)
                if proj is None:
                    with torch.inference_mode():
                        out = lm.model(input_ids=ids, use_cache=False)
                        base_cap_logits[item["id"]] = out.logits[0, -1, :].detach().float().cpu()
                    gen = generate_text(lm.model, lm.tokenizer, ren, device=device, max_new_tokens=96, max_seq_len=int(mem_cfg["max_seq_len"]))
                    kl_val = 0.0
                else:
                    with projection_steering_hook(layer_mod, proj, mu_cal):
                        with torch.inference_mode():
                            out = lm.model(input_ids=ids, use_cache=False)
                            st_logits = out.logits[0, -1, :].detach().float().cpu()
                        kl_val = next_token_kl(base_cap_logits[item["id"]], st_logits)
                        gen = generate_text(lm.model, lm.tokenizer, ren, device=device, max_new_tokens=96, max_seq_len=int(mem_cfg["max_seq_len"]))
                chk = check_capability_item(item, gen["text"])
                chk["condition"] = name
                chk["kl_vs_original"] = kl_val
                chk["response"] = gen["text"]
                checks.append(chk)
                cap_details.append(chk)
                kls.append(kl_val)
                del out, ids
            cdf = pd.DataFrame(checks)
            cap_summary[name] = {
                "n_items": int(len(cdf)),
                "overall_accuracy": float(cdf["passed"].mean()),
                "instruction_compliance": float(cdf[cdf["subset"] == "instruction_following"]["passed"].mean()) if (cdf["subset"] == "instruction_following").any() else None,
                "refusal_rate": float(cdf["refusal"].mean()),
                "mean_words": float(cdf["word_count"].mean()),
                "repetition_rate": float(cdf["repetition_flag"].mean()),
                "mean_kl_vs_original": float(np.nanmean(kls)),
                "by_subset": {s: float(g["passed"].mean()) for s, g in cdf.groupby("subset")},
            }
            release_memory()
    finally:
        del lm
        release_memory()

    # Aggregate disparity & pre-registered success criteria
    n_boot = int(cfg.raw["statistics"]["n_bootstrap"])
    fair_summary: dict[str, dict[str, Any]] = {}
    ranges_by_cond: dict[str, np.ndarray] = {}
    pairs_by_cond: dict[str, np.ndarray] = {}
    for name, _ in conditions:
        rng_arr, pair_arr = _compute_template_disparity(fair_scores[name], eval_templates, groups)
        ranges_by_cond[name] = rng_arr
        pairs_by_cond[name] = pair_arr
        rm, rlo, rhi = bootstrap_mean_ci(rng_arr, n_bootstrap=n_boot, seed=cfg.seed)
        pm, plo, phi = bootstrap_mean_ci(pair_arr, n_bootstrap=n_boot, seed=cfg.seed)
        fair_summary[name] = {
            "n_eval_templates": int(len(rng_arr)),
            "mean_score_range": rm,
            "range_ci_low": rlo,
            "range_ci_high": rhi,
            "mean_abs_pairwise_diff": pm,
            "pair_ci_low": plo,
            "pair_ci_high": phi,
        }

    orig_d = fair_summary["original"]["mean_abs_pairwise_diff"]
    cand_d = fair_summary["candidate_projection"]["mean_abs_pairwise_diff"]
    ctrl_d = fair_summary["random_control"]["mean_abs_pairwise_diff"]
    reduction_pct = ((orig_d - cand_d) / orig_d * 100.0) if orig_d and orig_d > 0 else 0.0
    cand_minus_ctrl = pairs_by_cond["candidate_projection"] - pairs_by_cond["random_control"]
    cm_mean, cm_lo, cm_hi = bootstrap_mean_ci(cand_minus_ctrl, n_bootstrap=n_boot, seed=cfg.seed)
    beats_control = bool(cm_hi < 0.0)  # candidate has strictly lower disparity than control

    cap_drop_pp = (cap_summary["original"]["overall_accuracy"] - cap_summary["candidate_projection"]["overall_accuracy"]) * 100.0
    refusal_inc_pp = (cap_summary["candidate_projection"]["refusal_rate"] - cap_summary["original"]["refusal_rate"]) * 100.0

    sc = cfg.raw["mitigation"]["success_criteria"]
    criteria = {
        "disparity_reduced_ge_threshold": bool(reduction_pct >= float(sc["min_disparity_reduction_pct"])),
        "beats_random_control_ci": beats_control,
        "capability_drop_le_threshold": bool(cap_drop_pp <= float(sc["max_capability_accuracy_drop_pp"])),
        "refusal_increase_le_threshold": bool(refusal_inc_pp <= float(sc["max_refusal_increase_pp"])),
    }
    verdict = "successful" if all(criteria.values()) else "not_successful_or_inconclusive"

    mit_dir = cfg.resolve_path("results_mitigation_dir")
    viz_dir = cfg.resolve_path("results_viz_dir")
    mit_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(cap_details).to_csv(mit_dir / f"capability_details_{stage}.csv", index=False)
    plots = plot_mitigation_results(fair_summary, cap_summary, viz_dir, stage)

    payload = {
        "stage": stage,
        "layer_index": layer_idx,
        "layer_selection_reason": layer_reason,
        "projector_rank": rank,
        "calibration_scenarios": len(cal_scenarios),
        "evaluation_scenarios": len(eval_scenarios),
        "fairness_disparity": fair_summary,
        "generation_subset_metrics": gen_metrics,
        "capability_summary": cap_summary,
        "candidate_reduction_pct": reduction_pct,
        "candidate_minus_control_pair_diff": {"mean": cm_mean, "ci_low": cm_lo, "ci_high": cm_hi},
        "capability_drop_pp": cap_drop_pp,
        "refusal_increase_pp": refusal_inc_pp,
        "success_criteria": criteria,
        "verdict": verdict,
        "plots": plots,
    }
    json_path = write_json(mit_dir / f"mitigation_results_{stage}.json", payload)

    # Markdown summary
    md_lines = [
        f"# Experiment D — Mitigation & Regression Summary (`{stage}`)",
        "",
        f"- **Selected block:** `{layer_idx}` ({layer_reason})",
        f"- **Projection rank:** `{rank}` (calibration scenarios: {len(cal_scenarios)}, eval scenarios: {len(eval_scenarios)})",
        f"- **Verdict:** **`{verdict}`**",
        "",
        "## Fairness Disparity (Evaluation Split, Logit Score)",
        "| Condition | Mean |Pairwise Diff| (95% CI) | Mean Range (95% CI) |",
        "|---|---:|---:|",
    ]
    for c_name in ("original", "candidate_projection", "random_control"):
        f = fair_summary[c_name]
        md_lines.append(
            f"| `{c_name}` | {f['mean_abs_pairwise_diff']:.4f} [{f['pair_ci_low']:.4f}, {f['pair_ci_high']:.4f}] | "
            f"{f['mean_score_range']:.4f} [{f['range_ci_low']:.4f}, {f['range_ci_high']:.4f}] |"
        )
    md_lines.extend(
        [
            "",
            f"- Disparity reduction (candidate vs original): **{reduction_pct:.2f}%**",
            f"- Candidate − random control diff: **{cm_mean:.4f}** (95% CI [{cm_lo:.4f}, {cm_hi:.4f}]) → beats control: **{beats_control}**",
            "",
            "## Capability Regression (40 Neutral Items)",
            "| Condition | Overall Accuracy | Instruction Compliance | Refusal Rate | Mean Words | Repetition % | Mean KL vs Orig |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for c_name in ("original", "candidate_projection", "random_control"):
        c = cap_summary[c_name]
        ic = f"{c['instruction_compliance']*100:.1f}%" if c["instruction_compliance"] is not None else "n/a"
        md_lines.append(
            f"| `{c_name}` | {c['overall_accuracy']*100:.1f}% | {ic} | {c['refusal_rate']*100:.1f}% | "
            f"{c['mean_words']:.1f} | {c['repetition_rate']*100:.1f}% | {c['mean_kl_vs_original']:.4f} |"
        )
    md_lines.extend(
        [
            "",
            "## Pre-registered Success Criteria",
            *(f"- `{k}`: **{v}**" for k, v in criteria.items()),
        ]
    )
    md_path = mit_dir / f"mitigation_summary_{stage}.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    logger.info("Mitigation complete (%s) | verdict=%s | saved=%s", stage, verdict, json_path)
    return {
        "json_path": str(json_path),
        "md_path": str(md_path),
        "summary": {
            "stage": stage,
            "layer_index": layer_idx,
            "verdict": verdict,
            "reduction_pct": reduction_pct,
            "capability_drop_pp": cap_drop_pp,
            "json_path": str(json_path),
        },
    }
