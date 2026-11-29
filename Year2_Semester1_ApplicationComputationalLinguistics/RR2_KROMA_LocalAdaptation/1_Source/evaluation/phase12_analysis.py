"""Phase 12 structured comparison, bootstrap CI, threshold sensitivity, and ablation analysis."""

from __future__ import annotations

import csv
import json
import math
import random
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .comparison import load_local_metrics
from .independent_verifier import _read_gt_map


# Verified paper-reported values from `full.pdf` Tables 3, 4, 5, and 7
PAPER_BASELINE_BY_TRACK: Dict[str, Dict[str, Any]] = {
    "mouse_human": {
        "llama_70b_f1": 0.9494,
        "llama_70b_p": 0.9078,
        "llama_70b_r": 0.9950,
        "qwen_1_5b_f1": 0.8360,
        "gpt4o_mini_f1": 0.9200,
        "no_ref_f1": 0.9125,
        "no_ret_f1": 0.8659,
    },
    "ncit_doid": {
        "llama_70b_f1": 0.9863,
        "llama_70b_p": 0.9759,
        "llama_70b_r": 0.9969,
        "qwen_1_5b_f1": 0.9740,
        "gpt4o_mini_f1": 0.9760,
        "no_ref_f1": 0.9501,
        "no_ret_f1": 0.9091,
    },
    "nell_dbpedia": {
        "llama_70b_f1": 0.9708,
        "llama_70b_p": 0.9432,
        "llama_70b_r": 1.0000,
        "qwen_1_5b_f1": 0.9500,
        "gpt4o_mini_f1": 0.9570,
        "no_ref_f1": 0.9426,
        "no_ret_f1": 0.9358,
    },
    "yago_wikidata": {
        "llama_70b_f1": 0.9554,
        "llama_70b_p": 0.9180,
        "llama_70b_r": 0.9960,
        "qwen_1_5b_f1": 0.9550,
        "gpt4o_mini_f1": 0.9540,
        "llama_3_2_3b_f1": 0.9333,
        "no_ref_f1": 0.9198,
        "no_ret_f1": 0.8974,
    },
    "envo_sweet": {
        "llama_70b_f1": 0.9200,
        "llama_70b_p": None,
        "llama_70b_r": None,
        "qwen_1_5b_f1": 0.7980,
        "gpt4o_mini_f1": 0.9318,
        "no_ref_f1": 0.9212,
        "no_ret_f1": 0.8489,
    },
    "mi_matonto": {
        "llama_70b_f1": 0.6125,
        "llama_70b_p": 0.4574,
        "llama_70b_r": 0.9269,
        "qwen_1_5b_f1": 0.6130,
        "gpt4o_mini_f1": 0.6090,
        "llama_3_2_3b_f1": 0.5905,
        "no_ref_f1": 0.5995,
        "no_ret_f1": 0.5500,
    },
}


def _bootstrap_f1_ci(
    run: Dict[str, Any],
    n_resamples: int = 1000,
    seed: int = 42,
) -> Tuple[Optional[float], Optional[float], Optional[int]]:
    """Compute paired bootstrap 95% CI on test predictions without modifying artifacts."""
    metrics_file = run.get("_metrics_file")
    if not metrics_file:
        return None, None, None
    m_path = Path(metrics_file)
    exp_id = run["experiment_id"]
    snap_path = m_path.parent / f"{exp_id}.config_snapshot.json"
    split_path = m_path.parent / f"{exp_id}.split_manifest.json"
    pred_path = m_path.parent.parent / "predictions" / f"{exp_id}.jsonl"
    if not (snap_path.exists() and pred_path.exists()):
        return None, None, None

    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    align_csv = Path(snap["config"]["dataset"]["alignment_csv"])
    if not align_csv.exists():
        return None, None, None
    gt = _read_gt_map(align_csv)
    preds = [json.loads(l) for l in pred_path.read_text(encoding="utf-8").splitlines() if l.strip()]

    test_ids: Optional[set] = None
    if split_path.exists():
        sm = json.loads(split_path.read_text(encoding="utf-8"))
        test_ids = {tuple(x) for x in sm.get("test_pair_ids", [])}

    pairs: List[Tuple[int, int]] = []
    for r in preds:
        pid = (r["source"], r["target"])
        if test_ids is not None and pid not in test_ids:
            continue
        if pid in gt:
            pairs.append((int(r["pred_relation"]), int(gt[pid])))

    n = len(pairs)
    if n == 0:
        return None, None, 0

    rng = random.Random(seed)
    f1s: List[float] = []
    for _ in range(n_resamples):
        tp = fp = fn = 0
        for _ in range(n):
            p, y = pairs[rng.randrange(n)]
            if p == 1 and y == 1:
                tp += 1
            elif p == 1 and y == 0:
                fp += 1
            elif p == 0 and y == 1:
                fn += 1
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1s.append((2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0)
    f1s.sort()
    lo = f1s[int(0.025 * len(f1s))]
    hi = f1s[min(len(f1s) - 1, int(0.975 * len(f1s)))]
    return round(lo, 6), round(hi, 6), n


def _threshold_sweep(run: Dict[str, Any], thresholds: List[float]) -> List[Dict[str, Any]]:
    metrics_file = run.get("_metrics_file")
    if not metrics_file:
        return []
    m_path = Path(metrics_file)
    exp_id = run["experiment_id"]
    snap_path = m_path.parent / f"{exp_id}.config_snapshot.json"
    split_path = m_path.parent / f"{exp_id}.split_manifest.json"
    pred_path = m_path.parent.parent / "predictions" / f"{exp_id}.jsonl"
    if not (snap_path.exists() and pred_path.exists()):
        return []
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    align_csv = Path(snap["config"]["dataset"]["alignment_csv"])
    if not align_csv.exists():
        return []
    gt = _read_gt_map(align_csv)
    preds = [json.loads(l) for l in pred_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    test_ids = None
    if split_path.exists():
        sm = json.loads(split_path.read_text(encoding="utf-8"))
        test_ids = {tuple(x) for x in sm.get("test_pair_ids", [])}

    rows: List[Dict[str, Any]] = []
    for th in thresholds:
        tp = fp = fn = tn = acc = rej = unc = 0
        for r in preds:
            pid = (r["source"], r["target"])
            if test_ids is not None and pid not in test_ids:
                continue
            y = gt.get(pid, 0)
            st = r.get("status", "")
            raw = int(r.get("raw_prediction") or 0)
            conf_raw = r.get("confidence")
            conf = float(conf_raw) if conf_raw is not None else 0.0
            if st == "pruned_by_candidate_filter" or not bool(r.get("valid", True)):
                pred = 0
            elif conf >= th:
                if raw == 1:
                    pred = 1
                    acc += 1
                else:
                    pred = 0
                    rej += 1
            else:
                pred = 0
                unc += 1
            if pred == 1 and y == 1:
                tp += 1
            elif pred == 1 and y == 0:
                fp += 1
            elif pred == 0 and y == 1:
                fn += 1
            else:
                tn += 1
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        rows.append(
            {
                "experiment_id": exp_id,
                "dataset": run["dataset"],
                "mode": run["mode"],
                "model": run["model"],
                "threshold_evaluated": th,
                "active_run_threshold": run.get("confidence_threshold"),
                "tp": tp,
                "fp": fp,
                "fn": fn,
                "tn": tn,
                "precision": round(prec, 6),
                "recall": round(rec, 6),
                "f1": round(f1, 6),
                "accepted": acc,
                "rejected": rej,
                "uncertain": unc,
            }
        )
    return rows


def generate_phase12_outputs(
    *,
    phase5_dir: str | Path = "4_Build/metrics",
    phase10_dir: str | Path = "4_Build/phase10_mini_revalidation/metrics",
    phase10_cal_dir: str | Path = "4_Build/phase10_calibration_check/metrics",
    phase11_dir: str | Path = "4_Build/phase11_oaei_benchmarks/metrics",
    out_dir: str | Path = "4_Build/phase12_analysis",
) -> Dict[str, str]:
    """Generate all Phase 12 CSV, JSON, and Markdown analysis files strictly separating 4 categories."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    p5 = load_local_metrics(phase5_dir)
    p10 = load_local_metrics(phase10_dir)
    p10_cal = load_local_metrics(phase10_cal_dir)
    p11 = load_local_metrics(phase11_dir)

    tagged_runs: List[Tuple[str, Dict[str, Any]]] = (
        [("historical_invalid_diagnostic", r) for r in p5]
        + [("phase10_leakage_free_mini", r) for r in p10 + p10_cal]
        + [("phase11_oaei_benchmark", r) for r in p11]
    )

    per_track_rows: List[Dict[str, Any]] = []
    pr_bundle: Dict[str, Any] = {}
    threshold_rows: List[Dict[str, Any]] = []
    runtime_rows: List[Dict[str, Any]] = []

    for cat, r in tagged_runs:
        ds = r["dataset"]
        paper = PAPER_BASELINE_BY_TRACK.get(ds, {})
        ci_lo, ci_hi, test_n = _bootstrap_f1_ci(r) if cat != "historical_invalid_diagnostic" else (None, None, None)
        llama70_f1 = paper.get("llama_70b_f1")
        qwen15_f1 = paper.get("qwen_1_5b_f1")
        ret_70b = round((r["f1"] / llama70_f1) * 100.0, 2) if llama70_f1 else None
        ret_small = round((r["f1"] / qwen15_f1) * 100.0, 2) if qwen15_f1 else None

        cand = r.get("candidate_stage", {})
        row = {
            "result_category": cat,
            "experiment_id": r["experiment_id"],
            "dataset": ds,
            "mode": r["mode"],
            "model": r["model"],
            "embedding_model": r["embedding_model"],
            "calibration_protocol": r.get("calibration_protocol", "unspecified"),
            "confidence_threshold": r.get("confidence_threshold"),
            "test_pairs": test_n,
            "cand_recall": cand.get("candidate_generation_recall"),
            "cand_recall_in_split": cand.get("candidate_generation_recall_in_split"),
            "total_candidate_pairs": cand.get("total_candidate_pairs"),
            "tp": r.get("true_positives"),
            "fp": r.get("false_positives"),
            "fn": r.get("false_negatives"),
            "tn": r.get("true_negatives"),
            "precision": r.get("precision"),
            "recall": r.get("recall"),
            "f1": r.get("f1"),
            "raw_f1": r.get("raw_f1"),
            "average_precision": r.get("average_precision"),
            "f1_ci95_low": ci_lo,
            "f1_ci95_high": ci_hi,
            "paper_llama70b_f1": llama70_f1,
            "paper_qwen1_5b_f1": qwen15_f1,
            "retention_pct_vs_llama70b": ret_70b,
            "retention_pct_vs_paper_1_5b": ret_small,
            "llm_requests": r.get("llm_request_count", r.get("llm_calls")),
            "evaluated_pairs": r.get("evaluated_pair_count"),
            "pruned_pairs": r.get("pruned_pair_count"),
            "avg_llm_ms_per_request": r.get("average_llm_time_per_request_ms", r.get("average_inference_latency_ms")),
            "total_wall_s": r.get("total_execution_time_s"),
            "input_tokens": r.get("input_tokens"),
            "output_tokens": r.get("output_tokens"),
            "invalid_responses": r.get("invalid_responses"),
        }
        per_track_rows.append(row)

        if cat in ("phase10_leakage_free_mini", "phase11_oaei_benchmark"):
            pr_bundle[r["experiment_id"]] = {
                "category": cat,
                "dataset": ds,
                "mode": r["mode"],
                "model": r["model"],
                "average_precision": r.get("average_precision"),
                "curve": r.get("precision_recall_curve", []),
            }
            threshold_rows.extend(_threshold_sweep(r, [5.0, 6.0, 7.0, 7.5, 8.0, 8.5, 9.0, 9.5]))
            t = r.get("timings", {})
            eval_cnt = r.get("evaluated_pair_count") or 1
            runtime_rows.append(
                {
                    "result_category": cat,
                    "experiment_id": r["experiment_id"],
                    "dataset": ds,
                    "mode": r["mode"],
                    "model": r["model"],
                    "embedding_model": r["embedding_model"],
                    "evaluated_pairs": r.get("evaluated_pair_count"),
                    "llm_requests": r.get("llm_request_count", r.get("llm_calls")),
                    "avg_llm_ms_per_request": r.get("average_llm_time_per_request_ms"),
                    "avg_llm_ms_per_pair": r.get("average_llm_time_per_evaluated_pair_ms"),
                    "tokens_per_evaluated_pair": round((r.get("total_tokens", 0) or 0) / eval_cnt, 2),
                    "retrieval_s": t.get("retrieval"),
                    "embedding_s": t.get("embedding"),
                    "candidate_gen_s": t.get("candidate_generation"),
                    "refinement_s": t.get("refinement_time_s"),
                    "llm_inference_s": t.get("total_llm_inference_time_s"),
                    "total_wall_s": r.get("total_execution_time_s"),
                    "peak_memory_mb": r.get("peak_memory_mb"),
                }
            )

    # Write per_track_comparison.csv
    per_track_csv = out / "per_track_comparison.csv"
    if per_track_rows:
        with per_track_csv.open("w", newline="", encoding="utf-8") as h:
            w = csv.DictWriter(h, fieldnames=list(per_track_rows[0].keys()))
            w.writeheader()
            w.writerows(per_track_rows)

    # Aggregate summary for Phase 11 primary baseline across all 6 tracks
    p11_baselines = [r for r in p11 if r["mode"] == "B_local_kroma_oaei" and r["model"] == "qwen2.5:3b"]
    agg_rows: List[Dict[str, Any]] = []
    for subset_name, ds_filter in [
        ("all_6_oaei_tracks", {"mouse_human", "ncit_doid", "envo_sweet", "mi_matonto", "yago_wikidata", "nell_dbpedia"}),
        ("biomedical_and_bio_env_3_tracks", {"mouse_human", "ncit_doid", "envo_sweet"}),
        ("kg_and_mse_3_tracks", {"mi_matonto", "yago_wikidata", "nell_dbpedia"}),
    ]:
        sub = [r for r in p11_baselines if r["dataset"] in ds_filter]
        if not sub:
            continue
        tp_sum = sum(int(r["true_positives"]) for r in sub)
        fp_sum = sum(int(r["false_positives"]) for r in sub)
        fn_sum = sum(int(r["false_negatives"]) for r in sub)
        micro_p = tp_sum / (tp_sum + fp_sum) if (tp_sum + fp_sum) > 0 else 0.0
        micro_r = tp_sum / (tp_sum + fn_sum) if (tp_sum + fn_sum) > 0 else 0.0
        micro_f1 = (2 * micro_p * micro_r / (micro_p + micro_r)) if (micro_p + micro_r) > 0 else 0.0
        macro_p = sum(float(r["precision"]) for r in sub) / len(sub)
        macro_r = sum(float(r["recall"]) for r in sub) / len(sub)
        macro_f1 = sum(float(r["f1"]) for r in sub) / len(sub)
        macro_raw_f1 = sum(float(r.get("raw_f1") or 0.0) for r in sub) / len(sub)
        macro_ap = sum(float(r.get("average_precision") or 0.0) for r in sub) / len(sub)
        paper_70b_macro = sum(PAPER_BASELINE_BY_TRACK[r["dataset"]]["llama_70b_f1"] for r in sub) / len(sub)
        paper_15b_macro = sum(PAPER_BASELINE_BY_TRACK[r["dataset"]]["qwen_1_5b_f1"] for r in sub) / len(sub)
        agg_rows.append(
            {
                "subset": subset_name,
                "track_count": len(sub),
                "total_test_tp": tp_sum,
                "total_test_fp": fp_sum,
                "total_test_fn": fn_sum,
                "macro_precision": round(macro_p, 6),
                "macro_recall": round(macro_r, 6),
                "macro_f1": round(macro_f1, 6),
                "macro_raw_f1": round(macro_raw_f1, 6),
                "macro_average_precision": round(macro_ap, 6),
                "micro_precision": round(micro_p, 6),
                "micro_recall": round(micro_r, 6),
                "micro_f1": round(micro_f1, 6),
                "paper_llama70b_macro_f1": round(paper_70b_macro, 6),
                "paper_qwen1_5b_macro_f1": round(paper_15b_macro, 6),
                "macro_retention_pct_vs_llama70b": round((macro_f1 / paper_70b_macro) * 100.0, 2) if paper_70b_macro else None,
                "macro_retention_pct_vs_paper_1_5b": round((macro_f1 / paper_15b_macro) * 100.0, 2) if paper_15b_macro else None,
            }
        )

    agg_csv = out / "aggregate_summary.csv"
    if agg_rows:
        with agg_csv.open("w", newline="", encoding="utf-8") as h:
            w = csv.DictWriter(h, fieldnames=list(agg_rows[0].keys()))
            w.writeheader()
            w.writerows(agg_rows)

    # Ablation deltas vs corresponding track baseline
    by_key = {(cat, r["dataset"], r["mode"], r["model"], r["embedding_model"]): r for cat, r in tagged_runs}
    ablation_rows: List[Dict[str, Any]] = []
    # Phase 11 ablations
    for ds in sorted({r["dataset"] for r in p11}):
        base = by_key.get(("phase11_oaei_benchmark", ds, "B_local_kroma_oaei", "qwen2.5:3b", "huggingface:allenai/scibert_scivocab_uncased"))
        if not base:
            continue
        for ab_mode in ["C_no_retrieval_oaei", "D_no_refinement_oaei", "E_no_ret_no_ref_oaei", "F_alt_prompt_oaei"]:
            ab = by_key.get(("phase11_oaei_benchmark", ds, ab_mode, "qwen2.5:3b", "huggingface:allenai/scibert_scivocab_uncased"))
            if not ab:
                continue
            ablation_rows.append(
                {
                    "scope": "phase11_oaei",
                    "dataset": ds,
                    "baseline_mode": base["mode"],
                    "ablation_mode": ab_mode,
                    "base_f1": base["f1"],
                    "ablation_f1": ab["f1"],
                    "delta_f1": round(ab["f1"] - base["f1"], 6),
                    "base_raw_f1": base.get("raw_f1"),
                    "ablation_raw_f1": ab.get("raw_f1"),
                    "delta_raw_f1": round((ab.get("raw_f1") or 0) - (base.get("raw_f1") or 0), 6),
                    "base_ap": base.get("average_precision"),
                    "ablation_ap": ab.get("average_precision"),
                    "delta_ap": round((ab.get("average_precision") or 0) - (base.get("average_precision") or 0), 6),
                    "base_cand_recall": base["candidate_stage"].get("candidate_generation_recall"),
                    "ablation_cand_recall": ab["candidate_stage"].get("candidate_generation_recall"),
                    "delta_cand_recall": round(
                        (ab["candidate_stage"].get("candidate_generation_recall") or 0)
                        - (base["candidate_stage"].get("candidate_generation_recall") or 0),
                        6,
                    ),
                }
            )
    # Phase 10 mini ablations
    p10_base = by_key.get(("phase10_leakage_free_mini", "deterministic_bio_mini", "B_local_kroma_v2", "qwen2.5:3b", "huggingface:allenai/scibert_scivocab_uncased"))
    if p10_base:
        for ab_mode in ["C_local_no_retrieval_v2", "D_local_no_refinement_v2", "E_local_no_ret_no_ref_v2", "F_local_alt_prompt_v2"]:
            ab = by_key.get(("phase10_leakage_free_mini", "deterministic_bio_mini", ab_mode, "qwen2.5:3b", "huggingface:allenai/scibert_scivocab_uncased"))
            if ab:
                ablation_rows.append(
                    {
                        "scope": "phase10_mini",
                        "dataset": "deterministic_bio_mini",
                        "baseline_mode": p10_base["mode"],
                        "ablation_mode": ab_mode,
                        "base_f1": p10_base["f1"],
                        "ablation_f1": ab["f1"],
                        "delta_f1": round(ab["f1"] - p10_base["f1"], 6),
                        "base_raw_f1": p10_base.get("raw_f1"),
                        "ablation_raw_f1": ab.get("raw_f1"),
                        "delta_raw_f1": round((ab.get("raw_raw") if False else (ab.get("raw_f1") or 0)) - (p10_base.get("raw_f1") or 0), 6),
                        "base_ap": p10_base.get("average_precision"),
                        "ablation_ap": ab.get("average_precision"),
                        "delta_ap": round((ab.get("average_precision") or 0) - (p10_base.get("average_precision") or 0), 6),
                        "base_cand_recall": p10_base["candidate_stage"].get("candidate_generation_recall"),
                        "ablation_cand_recall": ab["candidate_stage"].get("candidate_generation_recall"),
                        "delta_cand_recall": round(
                            (ab["candidate_stage"].get("candidate_generation_recall") or 0)
                            - (p10_base["candidate_stage"].get("candidate_generation_recall") or 0),
                            6,
                        ),
                    }
                )

    ab_csv = out / "ablation_deltas.csv"
    if ablation_rows:
        with ab_csv.open("w", newline="", encoding="utf-8") as h:
            w = csv.DictWriter(h, fieldnames=list(ablation_rows[0].keys()))
            w.writeheader()
            w.writerows(ablation_rows)

    # Model & embedder comparison table
    model_rows = [
        r for r in per_track_rows if r["result_category"] in ("phase10_leakage_free_mini", "phase11_oaei_benchmark")
    ]
    model_csv = out / "model_comparison.csv"
    if model_rows:
        with model_csv.open("w", newline="", encoding="utf-8") as h:
            w = csv.DictWriter(h, fieldnames=list(model_rows[0].keys()))
            w.writeheader()
            w.writerows(model_rows)

    thresh_csv = out / "threshold_sensitivity.csv"
    if threshold_rows:
        with thresh_csv.open("w", newline="", encoding="utf-8") as h:
            w = csv.DictWriter(h, fieldnames=list(threshold_rows[0].keys()))
            w.writeheader()
            w.writerows(threshold_rows)

    rt_csv = out / "runtime_efficiency.csv"
    if runtime_rows:
        with rt_csv.open("w", newline="", encoding="utf-8") as h:
            w = csv.DictWriter(h, fieldnames=list(runtime_rows[0].keys()))
            w.writeheader()
            w.writerows(runtime_rows)

    pr_json = out / "pr_curve_data.json"
    pr_json.write_text(json.dumps(pr_bundle, indent=2), encoding="utf-8")

    full_json = out / "full_comparison.json"
    full_json.write_text(
        json.dumps(
            {
                "generated_at_utc": datetime.now(timezone.utc).isoformat(),
                "paper_reported": PAPER_BASELINE_BY_TRACK,
                "aggregate_summary": agg_rows,
                "per_track_comparison": per_track_rows,
                "ablation_deltas": ablation_rows,
                "runtime_efficiency": runtime_rows,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    # Render clean Markdown summary strictly separated by category
    md: List[str] = [
        "# Phase 12 — Quantitative Comparison Summary",
        "",
        f"**Generated:** {datetime.now(timezone.utc).isoformat()}",
        "",
        "## 1. Phase 11 OAEI Benchmarks (`phase11_oaei_benchmark`, `qwen2.5:3b` Primary Baseline vs `paper_reported`)",
        "",
        "| Track | Threshold (Held-Out) | Cand. Recall | P | R | **F1** | 95% Bootstrap CI | Raw F1 | AP | Paper Llama-70B F1 | Retention vs 70B |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for row in [x for x in per_track_rows if x["result_category"] == "phase11_oaei_benchmark" and x["mode"] == "B_local_kroma_oaei" and x["model"] == "qwen2.5:3b"]:
        ci = f"[{row['f1_ci95_low']:.3f}, {row['f1_ci95_high']:.3f}]" if row["f1_ci95_low"] is not None else "—"
        p70 = f"{row['paper_llama70b_f1']:.4f}" if row["paper_llama70b_f1"] else "—"
        ret = f"{row['retention_pct_vs_llama70b']:.1f}%" if row["retention_pct_vs_llama70b"] is not None else "—"
        md.append(
            f"| `{row['dataset']}` | {row['confidence_threshold']} | {row['cand_recall']:.3f} | "
            f"{row['precision']:.3f} | {row['recall']:.3f} | **{row['f1']:.3f}** | {ci} | "
            f"{row['raw_f1']:.3f} | {row['average_precision']:.3f} | {p70} | {ret} |"
        )

    md.extend(["", "## 2. Aggregate Summary (Phase 11 Primary Baseline)", ""])
    if agg_rows:
        md.append("| Subset | Tracks | Macro F1 | Micro F1 | Macro Raw F1 | Macro AP | Paper 70B Macro F1 | Retention vs 70B |")
        md.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
        for a in agg_rows:
            md.append(
                f"| `{a['subset']}` | {a['track_count']} | **{a['macro_f1']:.3f}** | {a['micro_f1']:.3f} | "
                f"{a['macro_raw_f1']:.3f} | {a['macro_average_precision']:.3f} | {a['paper_llama70b_macro_f1']:.4f} | {a['macro_retention_pct_vs_llama70b']:.1f}% |"
            )

    md.extend(["", "## 3. Phase 11 Ablations & Variant Comparisons", ""])
    if ablation_rows:
        md.append("| Scope | Dataset | Ablation Mode | Base F1 | Ablation F1 | Delta F1 | Base AP | Ablation AP | Delta AP | Delta Cand. Rec |")
        md.append("| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
        for ab in ablation_rows:
            md.append(
                f"| `{ab['scope']}` | `{ab['dataset']}` | `{ab['ablation_mode']}` | {ab['base_f1']:.3f} | "
                f"{ab['ablation_f1']:.3f} | {ab['delta_f1']:+.3f} | {ab['base_ap']:.3f} | {ab['ablation_ap']:.3f} | "
                f"{ab['delta_ap']:+.3f} | {ab['delta_cand_recall']:+.3f} |"
            )

    md_path = out / "comparison_report.md"
    md_path.write_text("\n".join(md) + "\n", encoding="utf-8")

    return {
        "per_track_comparison": str(per_track_csv),
        "aggregate_summary": str(agg_csv),
        "full_comparison": str(full_json),
        "comparison_report": str(md_path),
        "pr_curve_data": str(pr_json),
        "threshold_sensitivity": str(thresh_csv),
        "runtime_efficiency": str(rt_csv),
        "ablation_deltas": str(ab_csv),
        "model_comparison": str(model_csv),
    }


if __name__ == "__main__":
    print(json.dumps(generate_phase12_outputs(), indent=2))
