"""Model error analysis over held-out test predictions (strictly read-only diagnostic)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from application.config import (
    ERROR_ANALYSIS_DIR,
    MODELS_DIR,
    PREDICTIONS_DIR,
    SPLITS_DATA_DIR,
    get_dataset_paths,
)
from dataset.preprocessors.enhanced_ast_features import extract_enhanced_csharp_features
from dataset.preprocessors.roslyn_features import extract_roslyn_features_batch
from utilities.io_utils import load_dataframe, write_json


def _length_bucket(char_len: int) -> str:
    if char_len < 300:
        return "<300"
    if char_len < 800:
        return "300-799"
    if char_len < 1800:
        return "800-1799"
    return "1800+"


def _outcome_crosstab(df: pd.DataFrame, group_col: str) -> Dict[str, Dict[str, int]]:
    if group_col not in df.columns or df.empty:
        return {}
    ct = pd.crosstab(df[group_col].astype(str), df["outcome"].astype(str))
    out: Dict[str, Dict[str, int]] = {}
    for idx, row in ct.iterrows():
        tp = int(row.get("TP", 0))
        fp = int(row.get("FP", 0))
        fn = int(row.get("FN", 0))
        tn = int(row.get("TN", 0))
        tot = tp + fp + fn + tn
        out[str(idx)] = {
            "TP": tp,
            "FP": fp,
            "FN": fn,
            "TN": tn,
            "total": tot,
            "error_rate": round((fp + fn) / max(1, tot), 4),
        }
    return out


def analyze_prediction_errors(
    predictions_csv: Path,
    test_df: pd.DataFrame,
    model_name: str,
    output_dir: Path = ERROR_ANALYSIS_DIR,
) -> Dict[str, Any]:
    """Analyze TP/FP/TN/FN errors for a model's held-out prediction CSV."""
    output_dir.mkdir(parents=True, exist_ok=True)
    pred_df = pd.read_csv(predictions_csv)

    join_cols = [
        c
        for c in (
            "sample_id",
            "code",
            "char_length",
            "line_count",
            "syntax_valid",
            "label_confidence",
            "commit_id",
            "file_path",
            "license",
        )
        if c in test_df.columns
    ]
    merged = pred_df.merge(test_df[join_cols], on="sample_id", how="left")
    if "char_length" not in merged.columns:
        merged["char_length"] = merged["code"].fillna("").astype(str).str.len()
    merged["length_bucket"] = merged["char_length"].fillna(0).astype(int).map(_length_bucket)

    actual = merged["actual_label"].astype(int)
    pred = merged["predicted_label"].astype(int)
    merged["outcome"] = np.where(
        (actual == 1) & (pred == 1),
        "TP",
        np.where(
            (actual == 0) & (pred == 1),
            "FP",
            np.where((actual == 1) & (pred == 0), "FN", "TN"),
        ),
    )

    prob = merged["bugged_probability"].astype(float)
    merged["confidence"] = np.where(pred == 1, prob, 1.0 - prob)

    outcome_counts = {
        k: int((merged["outcome"] == k).sum()) for k in ("TP", "FP", "FN", "TN")
    }

    prob_std = float(prob.std()) if len(prob) > 1 else 0.0
    prob_stats = {
        "overall": {
            "mean": round(float(prob.mean()), 6),
            "std": round(prob_std, 6),
            "min": round(float(prob.min()), 6),
            "p25": round(float(prob.quantile(0.25)), 6),
            "median": round(float(prob.median()), 6),
            "p75": round(float(prob.quantile(0.75)), 6),
            "max": round(float(prob.max()), 6),
            "probability_collapse_detected": bool(prob_std < 0.02),
        },
        "by_outcome": {
            out_k: {
                "count": int(len(sub)),
                "mean_bugged_prob": round(float(sub["bugged_probability"].mean()), 6),
                "mean_confidence": round(float(sub["confidence"].mean()), 6),
            }
            for out_k, sub in merged.groupby("outcome")
        },
    }

    by_source = _outcome_crosstab(merged, "source")
    by_category = _outcome_crosstab(merged, "bug_category")
    by_type = _outcome_crosstab(merged, "sample_type")
    by_length = _outcome_crosstab(merged, "length_bucket")

    repo_errors = (
        merged[merged["outcome"].isin(["FP", "FN"])]
        .groupby("repository")
        .agg(
            errors=("outcome", "size"),
            fp=("outcome", lambda s: int((s == "FP").sum())),
            fn=("outcome", lambda s: int((s == "FN").sum())),
        )
        .sort_values("errors", ascending=False)
        .head(15)
    )
    top_error_repos = {
        str(idx): {"errors": int(r["errors"]), "fp": int(r["fp"]), "fn": int(r["fn"])}
        for idx, r in repo_errors.iterrows()
    }

    # Export detailed outcome CSVs
    export_cols = [
        c
        for c in (
            "sample_id",
            "outcome",
            "source",
            "repository",
            "commit_id",
            "file_path",
            "sample_type",
            "bug_category",
            "label_confidence",
            "char_length",
            "syntax_valid",
            "actual_label",
            "predicted_label",
            "bugged_probability",
            "confidence",
            "threshold",
            "license",
            "code",
        )
        if c in merged.columns
    ]
    fp_path = output_dir / f"false_positives_{model_name}.csv"
    fn_path = output_dir / f"false_negatives_{model_name}.csv"
    tp_path = output_dir / f"true_positives_{model_name}.csv"
    all_path = output_dir / f"all_outcomes_{model_name}.csv"

    merged[merged["outcome"] == "FP"][export_cols].sort_values(
        "bugged_probability", ascending=False
    ).to_csv(fp_path, index=False)
    merged[merged["outcome"] == "FN"][export_cols].sort_values(
        "bugged_probability", ascending=True
    ).to_csv(fn_path, index=False)
    merged[merged["outcome"] == "TP"][export_cols].sort_values(
        "bugged_probability", ascending=False
    ).to_csv(tp_path, index=False)
    merged[export_cols].to_csv(all_path, index=False)

    failure_patterns: List[str] = []
    if prob_std < 0.02:
        failure_patterns.append(
            f"Severe probability collapse detected (std={prob_std:.5f}, range=[{prob.min():.4f}, {prob.max():.4f}]): "
            "predictions depend on tiny logit fluctuations near 0.50."
        )
    if outcome_counts["FN"] > outcome_counts["TP"] * 3:
        failure_patterns.append(
            f"High false-negative rate ({outcome_counts['FN']} FN vs {outcome_counts['TP']} TP): "
            "high precision threshold misses subtle single-line defects."
        )
    if "RESOURCE_LEAK" in by_category and by_category["RESOURCE_LEAK"]["FN"] > 0:
        rl = by_category["RESOURCE_LEAK"]
        failure_patterns.append(
            f"RESOURCE_LEAK misses: {rl['FN']} FN vs {rl['TP']} TP "
            "(many leaks span method boundaries or lack explicit disposal cues)."
        )
    if "NULL_DEREFERENCE" in by_category and by_category["NULL_DEREFERENCE"]["FN"] > 0:
        nd = by_category["NULL_DEREFERENCE"]
        failure_patterns.append(
            f"NULL_DEREFERENCE misses: {nd['FN']} FN vs {nd['TP']} TP "
            "(subtle missing null guards or non-null-diff pairs in InferredBugs)."
        )

    summary: Dict[str, Any] = {
        "model_name": model_name,
        "predictions_csv": str(predictions_csv),
        "num_samples": int(len(merged)),
        "outcome_counts": outcome_counts,
        "probability_stats": prob_stats,
        "error_by_source": by_source,
        "error_by_bug_category": by_category,
        "error_by_sample_type": by_type,
        "error_by_length_bucket": by_length,
        "top_error_repositories": top_error_repos,
        "identified_failure_patterns": failure_patterns,
        "exports": {
            "false_positives": str(fp_path),
            "false_negatives": str(fn_path),
            "true_positives": str(tp_path),
            "all_outcomes": str(all_path),
        },
    }
    write_json(output_dir / f"error_analysis_{model_name}.json", summary)
    return summary


def run_error_analysis_all(
    predictions_dir: Path = PREDICTIONS_DIR,
    splits_dir: Path = SPLITS_DATA_DIR,
    output_dir: Path = ERROR_ANALYSIS_DIR,
    file_pattern: str = "test_predictions_*.csv",
) -> Dict[str, Any]:
    """Run error analysis across all prediction CSVs in predictions_dir and write Markdown summary."""
    output_dir.mkdir(parents=True, exist_ok=True)
    test_df = load_dataframe(splits_dir / "test")
    pred_files = sorted(predictions_dir.glob(file_pattern))
    if not pred_files:
        raise FileNotFoundError(
            f"No prediction CSV files matching '{file_pattern}' found in {predictions_dir}."
        )

    models_summary: Dict[str, Dict[str, Any]] = {}
    for pfile in pred_files:
        model_name = pfile.stem.replace("test_predictions_", "", 1)
        models_summary[model_name] = analyze_prediction_errors(
            predictions_csv=pfile,
            test_df=test_df,
            model_name=model_name,
            output_dir=output_dir,
        )

    md_lines = [
        "# Model Error Analysis Report",
        "",
        f"- **Generated (UTC)**: `{datetime.now(timezone.utc).isoformat()}`",
        f"- **Test Split Size**: `{len(test_df)}` samples",
        "",
        "## Outcome Summary Across Evaluated Models",
        "",
        "| Model | TP | FP | FN | TN | Bugged Prob Std | Probability Collapse |",
        "|---|---:|---:|---:|---:|---:|:---:|",
    ]
    for mname, info in models_summary.items():
        oc = info["outcome_counts"]
        ps = info["probability_stats"]["overall"]
        md_lines.append(
            f"| `{mname}` | {oc['TP']} | {oc['FP']} | {oc['FN']} | {oc['TN']} | "
            f"{ps['std']:.5f} | {'YES' if ps['probability_collapse_detected'] else 'No'} |"
        )

    for mname, info in models_summary.items():
        md_lines.extend(
            [
                "",
                f"## Detailed Findings — `{mname}`",
                "",
                "### Failure Patterns",
                "",
            ]
        )
        if info["identified_failure_patterns"]:
            for pat in info["identified_failure_patterns"]:
                md_lines.append(f"- {pat}")
        else:
            md_lines.append("- No anomalous collapse patterns flagged.")

        md_lines.extend(
            [
                "",
                "### Error Breakdown by Sample Type",
                "",
                "| Sample Type | TP | FP | FN | TN | Error Rate |",
                "|---|---:|---:|---:|---:|---:|",
            ]
        )
        for st, vals in info["error_by_sample_type"].items():
            md_lines.append(
                f"| `{st}` | {vals['TP']} | {vals['FP']} | {vals['FN']} | {vals['TN']} | {vals['error_rate']:.2%} |"
            )

        md_lines.extend(
            [
                "",
                "### Error Breakdown by Code Length Bucket",
                "",
                "| Char Length | TP | FP | FN | TN | Error Rate |",
                "|---|---:|---:|---:|---:|---:|",
            ]
        )
        for lb, vals in info["error_by_length_bucket"].items():
            md_lines.append(
                f"| `{lb}` | {vals['TP']} | {vals['FP']} | {vals['FN']} | {vals['TN']} | {vals['error_rate']:.2%} |"
            )

    report_md = output_dir / "error_analysis_report.md"
    report_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return {
        "models": models_summary,
        "report_markdown": str(report_md),
    }


def _complexity_bucket(cc: float) -> str:
    val = float(cc)
    if val <= 2.0:
        return "1-2"
    if val <= 5.0:
        return "3-5"
    if val <= 10.0:
        return "6-10"
    return "11+"


def _has_local_file_context_row(row: Dict[str, Any]) -> bool:
    try:
        from dataset.preprocessors.context_resolver import resolve_enclosing_file_for_record

        ctx = resolve_enclosing_file_for_record(row)
        return bool(ctx.get("enclosing_file"))
    except Exception:
        return str(row.get("source") or "").strip().lower() in {"inferredbugs", "crossvul", "github"}


def _category_bugged_recall(df: pd.DataFrame) -> Dict[str, Dict[str, Any]]:
    bug_df = df[df["actual_label"] == 1]
    if bug_df.empty or "bug_category" not in bug_df.columns:
        return {}
    out: Dict[str, Dict[str, Any]] = {}
    for cat, sub in bug_df.groupby(bug_df["bug_category"].astype(str), sort=True):
        tp = int((sub["predicted_label"] == 1).sum())
        tot = int(len(sub))
        out[str(cat)] = {
            "actual_bugged": tot,
            "tp": tp,
            "fn": int(tot - tp),
            "recall_bugged": round(tp / max(1, tot), 4),
        }
    return out


def _source_precision_recall(df: pd.DataFrame) -> Dict[str, Dict[str, Any]]:
    if df.empty or "source" not in df.columns:
        return {}
    out: Dict[str, Dict[str, Any]] = {}
    for src, sub in df.groupby(df["source"].astype(str), sort=True):
        a = sub["actual_label"].to_numpy(dtype=int)
        p = sub["predicted_label"].to_numpy(dtype=int)
        tp = int(((a == 1) & (p == 1)).sum())
        fp = int(((a == 0) & (p == 1)).sum())
        fn = int(((a == 1) & (p == 0)).sum())
        tn = int(((a == 0) & (p == 0)).sum())
        out[str(src)] = {
            "total": int(len(sub)),
            "TP": tp,
            "FP": fp,
            "FN": fn,
            "TN": tn,
            "precision_bugged": round(tp / (tp + fp), 4) if (tp + fp) > 0 else 0.0,
            "recall_bugged": round(tp / (tp + fn), 4) if (tp + fn) > 0 else 0.0,
            "error_rate": round((fp + fn) / max(1, len(sub)), 4),
        }
    return out


def analyze_advanced_errors(
    pred_df: pd.DataFrame,
    split_df: pd.DataFrame,
    model_name: str,
    output_dir: Path,
    split_label: str = "test",
) -> Dict[str, Any]:
    """Perform metadata + AST + Roslyn + pair-level error analysis for one model."""
    output_dir.mkdir(parents=True, exist_ok=True)
    join_cols = [
        c
        for c in (
            "sample_id",
            "source",
            "repository",
            "sample_type",
            "bug_category",
            "code",
            "char_length",
            "line_count",
            "syntax_valid",
            "label_confidence",
            "commit_id",
            "file_path",
            "license",
            "pair_id",
        )
        if c in split_df.columns
    ]
    pred_cols = [
        c
        for c in (
            "sample_id",
            "actual_label",
            "predicted_label",
            "predicted_class",
            "bugged_probability",
            "clean_probability",
            "threshold",
            "model_name",
        )
        if c in pred_df.columns
    ]
    merged = pred_df[pred_cols].merge(split_df[join_cols], on="sample_id", how="left")
    if "char_length" not in merged.columns:
        merged["char_length"] = merged["code"].fillna("").astype(str).str.len()
    if "line_count" not in merged.columns:
        merged["line_count"] = merged["code"].fillna("").astype(str).map(lambda s: len(s.splitlines()))
    if "syntax_valid" not in merged.columns:
        merged["syntax_valid"] = True
    if "pair_id" not in merged.columns:
        merged["pair_id"] = merged["sample_id"]

    merged["actual_label"] = merged["actual_label"].astype(int)
    merged["predicted_label"] = merged["predicted_label"].astype(int)
    merged["bugged_probability"] = merged["bugged_probability"].astype(float)
    merged["threshold"] = merged["threshold"].astype(float)
    merged["outcome"] = np.where(
        (merged["actual_label"] == 1) & (merged["predicted_label"] == 1),
        "TP",
        np.where(
            (merged["actual_label"] == 0) & (merged["predicted_label"] == 1),
            "FP",
            np.where((merged["actual_label"] == 1) & (merged["predicted_label"] == 0), "FN", "TN"),
        ),
    )

    codes = merged["code"].fillna("").astype(str).tolist()
    ast_rows = [extract_enhanced_csharp_features(c) for c in codes]
    ast_cols = [
        "cyclomatic_complexity",
        "branch_count",
        "max_nesting_depth",
        "ast_node_count",
        "strict_unmanaged_disposable_ratio",
        "nullable_unguarded_deref_ratio",
        "null_guards_per_deref",
        "unmanaged_disposable_creations",
    ]
    for col in ast_cols:
        merged[col] = [float(r.get(col, 0.0)) for r in ast_rows]

    ros_rows = extract_roslyn_features_batch(codes)
    ros_cols = [
        "roslyn_diag_null_total",
        "roslyn_idisposable_unmanaged",
        "roslyn_idisposable_creations",
        "roslyn_df_vars_declared",
        "roslyn_cf_exit_points",
        "roslyn_diag_cs0165",
    ]
    for col in ros_cols:
        merged[col] = [float(r.get(col, 0.0)) for r in ros_rows]

    merged["roslyn_semantic_signal_present"] = (
        (merged["roslyn_diag_null_total"] > 0)
        | (merged["roslyn_idisposable_creations"] > 0)
        | (merged["roslyn_diag_cs0165"] > 0)
    )
    merged["has_local_file_context"] = [
        _has_local_file_context_row(r) for r in merged.to_dict(orient="records")
    ]
    merged["length_bucket"] = merged["char_length"].fillna(0).astype(int).map(_length_bucket)
    merged["complexity_bucket"] = merged["cyclomatic_complexity"].fillna(1.0).map(_complexity_bucket)
    merged["syntax_valid_str"] = merged["syntax_valid"].fillna(True).astype(bool).map(lambda v: "valid" if v else "syntax_error")

    # Pair-level counterpart comparison
    pair_key_cols = ["pair_id", "sample_type"] if "sample_type" in merged.columns else ["pair_id"]
    pair_probs: Dict[tuple, Dict[int, float]] = {}
    pair_preds: Dict[tuple, Dict[int, int]] = {}
    for _, row in merged.iterrows():
        pk = tuple(str(row[c]) for c in pair_key_cols)
        lbl = int(row["actual_label"])
        pair_probs.setdefault(pk, {})[lbl] = float(row["bugged_probability"])
        pair_preds.setdefault(pk, {})[lbl] = int(row["predicted_label"])

    other_probs: List[float] = []
    deltas: List[float] = []
    pair_buckets: List[str] = []
    for _, row in merged.iterrows():
        pk = tuple(str(row[c]) for c in pair_key_cols)
        lbl = int(row["actual_label"])
        other_lbl = 1 - lbl
        pmap = pair_probs.get(pk, {})
        prmap = pair_preds.get(pk, {})
        op = pmap.get(other_lbl, float("nan"))
        other_probs.append(op)
        if 1 in pmap and 0 in pmap:
            deltas.append(round(pmap[1] - pmap[0], 6))
            p0 = prmap.get(0, 0)
            p1 = prmap.get(1, 0)
            if p0 == 1 and p1 == 1:
                pair_buckets.append("both_Bugged")
            elif p0 == 0 and p1 == 1:
                pair_buckets.append("only_Bugged")
            elif p0 == 1 and p1 == 0:
                pair_buckets.append("only_Clean")
            else:
                pair_buckets.append("both_Clean")
        else:
            deltas.append(float("nan"))
            pair_buckets.append("unpaired")

    merged["pair_other_prob"] = other_probs
    merged["pair_prob_delta"] = deltas
    merged["pair_bucket"] = pair_buckets

    complete_pairs = [
        (pmap[0], pmap[1], pair_preds[pk][0], pair_preds[pk][1])
        for pk, pmap in pair_probs.items()
        if 0 in pmap and 1 in pmap
    ]
    pair_summary: Dict[str, Any] = {
        "num_complete_pairs": len(complete_pairs),
        "pair_prob_corr": None,
        "pct_pairs_bug_ranked_higher": 0.0,
        "pair_buckets": {"both_Bugged": 0, "only_Bugged": 0, "only_Clean": 0, "both_Clean": 0},
    }
    if complete_pairs:
        c_probs = np.asarray([p[0] for p in complete_pairs], dtype=float)
        b_probs = np.asarray([p[1] for p in complete_pairs], dtype=float)
        corr_val = float(np.corrcoef(c_probs, b_probs)[0, 1]) if np.std(c_probs) > 1e-12 and np.std(b_probs) > 1e-12 else 0.0
        bkt_counts = {"both_Bugged": 0, "only_Bugged": 0, "only_Clean": 0, "both_Clean": 0}
        for _, _, p0, p1 in complete_pairs:
            if p0 == 1 and p1 == 1:
                bkt_counts["both_Bugged"] += 1
            elif p0 == 0 and p1 == 1:
                bkt_counts["only_Bugged"] += 1
            elif p0 == 1 and p1 == 0:
                bkt_counts["only_Clean"] += 1
            else:
                bkt_counts["both_Clean"] += 1
        pair_summary = {
            "num_complete_pairs": len(complete_pairs),
            "pair_prob_corr": round(corr_val, 4),
            "pct_pairs_bug_ranked_higher": round(float(np.mean(b_probs > c_probs)), 4),
            "mean_pair_prob_delta": round(float(np.mean(b_probs - c_probs)), 4),
            "pair_buckets": bkt_counts,
        }

    outcome_counts = {k: int((merged["outcome"] == k).sum()) for k in ("TP", "FP", "FN", "TN")}
    tp, fp, fn, tn = outcome_counts["TP"], outcome_counts["FP"], outcome_counts["FN"], outcome_counts["TN"]
    total_errors = fp + fn

    repo_errors = (
        merged[merged["outcome"].isin(["FP", "FN"])]
        .groupby(merged["repository"].astype(str))
        .agg(
            errors=("outcome", "size"),
            fp=("outcome", lambda s: int((s == "FP").sum())),
            fn=("outcome", lambda s: int((s == "FN").sum())),
        )
        .sort_values("errors", ascending=False)
    )
    top_repos = {
        str(idx): {"errors": int(r["errors"]), "fp": int(r["fp"]), "fn": int(r["fn"])}
        for idx, r in repo_errors.head(15).iterrows()
    }
    top10_error_sum = int(repo_errors.head(10)["errors"].sum()) if not repo_errors.empty else 0

    profile_cols = [
        "char_length",
        "line_count",
        "cyclomatic_complexity",
        "max_nesting_depth",
        "ast_node_count",
        "strict_unmanaged_disposable_ratio",
        "nullable_unguarded_deref_ratio",
        "null_guards_per_deref",
        "roslyn_diag_null_total",
        "roslyn_idisposable_unmanaged",
        "roslyn_df_vars_declared",
        "roslyn_cf_exit_points",
    ]
    feature_means_by_outcome: Dict[str, Dict[str, float]] = {}
    for oc, sub in merged.groupby("outcome"):
        feature_means_by_outcome[str(oc)] = {
            col: round(float(sub[col].mean()), 4) for col in profile_cols if col in sub.columns
        }

    semantic_avail = {
        "roslyn_semantic_signal_present": _source_precision_recall_generic(merged, "roslyn_semantic_signal_present"),
        "has_local_file_context": _source_precision_recall_generic(merged, "has_local_file_context"),
    }

    fp_path = output_dir / f"false_positives_{model_name}.csv"
    fn_path = output_dir / f"false_negatives_{model_name}.csv"
    all_path = output_dir / f"all_enriched_{model_name}.csv"
    merged[merged["outcome"] == "FP"].sort_values("bugged_probability", ascending=False).to_csv(fp_path, index=False)
    merged[merged["outcome"] == "FN"].sort_values("bugged_probability", ascending=True).to_csv(fn_path, index=False)
    merged.to_csv(all_path, index=False)

    summary: Dict[str, Any] = {
        "model_name": model_name,
        "split_label": split_label,
        "is_descriptive_only": bool(split_label == "test"),
        "num_samples": int(len(merged)),
        "threshold": round(float(merged["threshold"].iloc[0]) if len(merged) else 0.5, 6),
        "outcome_counts": outcome_counts,
        "precision_bugged": round(tp / (tp + fp), 4) if (tp + fp) > 0 else 0.0,
        "recall_bugged": round(tp / (tp + fn), 4) if (tp + fn) > 0 else 0.0,
        "pair_analysis": pair_summary,
        "error_by_bug_category": _outcome_crosstab(merged, "bug_category"),
        "bugged_recall_by_category": _category_bugged_recall(merged),
        "error_by_source": _source_precision_recall(merged),
        "error_by_sample_type": _source_precision_recall_generic(merged, "sample_type"),
        "top_error_repositories": top_repos,
        "top10_error_share": round(top10_error_sum / max(1, total_errors), 4),
        "error_by_complexity_bucket": _outcome_crosstab(merged, "complexity_bucket"),
        "error_by_length_bucket": _outcome_crosstab(merged, "length_bucket"),
        "error_by_syntax_valid": _outcome_crosstab(merged, "syntax_valid_str"),
        "error_by_semantic_availability": semantic_avail,
        "feature_means_by_outcome": feature_means_by_outcome,
        "exports": {
            "false_positives": str(fp_path),
            "false_negatives": str(fn_path),
            "all_enriched": str(all_path),
        },
    }
    write_json(output_dir / f"advanced_errors_{model_name}.json", summary)
    return summary


def _source_precision_recall_generic(df: pd.DataFrame, col: str) -> Dict[str, Dict[str, Any]]:
    if df.empty or col not in df.columns:
        return {}
    out: Dict[str, Dict[str, Any]] = {}
    for key, sub in df.groupby(df[col].astype(str), sort=True):
        a = sub["actual_label"].to_numpy(dtype=int)
        p = sub["predicted_label"].to_numpy(dtype=int)
        tp = int(((a == 1) & (p == 1)).sum())
        fp = int(((a == 0) & (p == 1)).sum())
        fn = int(((a == 1) & (p == 0)).sum())
        tn = int(((a == 0) & (p == 0)).sum())
        out[str(key)] = {
            "total": int(len(sub)),
            "TP": tp,
            "FP": fp,
            "FN": fn,
            "TN": tn,
            "precision_bugged": round(tp / (tp + fp), 4) if (tp + fp) > 0 else 0.0,
            "recall_bugged": round(tp / (tp + fn), 4) if (tp + fn) > 0 else 0.0,
            "error_rate": round((fp + fn) / max(1, len(sub)), 4),
        }
    return out


def run_advanced_error_analysis(
    dataset_version: str = "canonical",
    split_name: str = "val",
    output_dir: Path = ERROR_ANALYSIS_DIR,
    predictions_dir: Optional[Path] = None,
    model_names: Optional[Sequence[str]] = None,
    models_dir: Path = MODELS_DIR,
    device: str = "auto",
) -> Dict[str, Any]:
    """Run advanced error analysis on validation (live scoring) or frozen test predictions."""
    output_dir.mkdir(parents=True, exist_ok=True)
    splits_dir = get_dataset_paths(dataset_version)["splits_dir"]
    split_df = load_dataframe(splits_dir / split_name)
    results: Dict[str, Dict[str, Any]] = {}

    if predictions_dir is not None:
        pred_files = sorted(Path(predictions_dir).glob("test_predictions_*.csv"))
        if model_names:
            wanted = {m.strip() for m in model_names}
            pred_files = [
                pf for pf in pred_files if pf.stem.replace("test_predictions_", "", 1) in wanted
            ]
        for pfile in pred_files:
            mname = pfile.stem.replace("test_predictions_", "", 1)
            pred_df = pd.read_csv(pfile)
            results[mname] = analyze_advanced_errors(
                pred_df=pred_df,
                split_df=split_df,
                model_name=mname,
                output_dir=output_dir,
                split_label=split_name,
            )
    else:
        from dataset.preprocessors.context_resolver import build_context_list_for_dataframe
        from models.improved_models import CONTEXT_FEATURE_PROFILES
        from models.trainer import _load_model_from_dir

        if not model_names:
            raise ValueError("Provide either predictions_dir or model_names for advanced error analysis.")
        codes = split_df["code"].astype(str).tolist()
        split_contexts = None
        for mname in model_names:
            mdir = Path(models_dir) / mname
            model = _load_model_from_dir(mdir, device=device)
            profile = str(getattr(model, "feature_profile", ""))
            if profile in CONTEXT_FEATURE_PROFILES:
                if split_contexts is None:
                    split_contexts, _ = build_context_list_for_dataframe(split_df)
                probs = model.predict_proba(codes, contexts=split_contexts)
            else:
                probs = model.predict_proba(codes)
            th = float(getattr(model, "threshold", 0.50))
            preds = (probs >= th).astype(int)
            pred_df = pd.DataFrame(
                {
                    "sample_id": split_df["sample_id"],
                    "actual_label": split_df["label"].astype(int),
                    "predicted_label": preds,
                    "predicted_class": ["Bugged" if p == 1 else "Clean" for p in preds],
                    "bugged_probability": np.round(probs, 6),
                    "clean_probability": np.round(1.0 - probs, 6),
                    "threshold": th,
                    "model_name": mname,
                }
            )
            results[mname] = analyze_advanced_errors(
                pred_df=pred_df,
                split_df=split_df,
                model_name=mname,
                output_dir=output_dir,
                split_label=split_name,
            )

    summary_payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_version": dataset_version,
        "split_name": split_name,
        "is_descriptive_only": bool(split_name == "test"),
        "models": results,
    }
    write_json(output_dir / "advanced_error_summary.json", summary_payload)

    note = (
        "DESCRIPTIVE ONLY — held-out test errors must never guide tuning or model selection."
        if split_name == "test"
        else "Validation error diagnostics used to guide feature engineering and model experiments."
    )
    lines = [
        f"# Advanced Error Analysis Summary ({dataset_version} / `{split_name}`)",
        "",
        f"- **Scope**: {note}",
        f"- **Samples**: `{len(split_df)}`",
        "",
        "| Model | Thresh | Prec | Rec | TP | FP | FN | TN | Pair Corr | both_Bugged Pairs | only_Bugged Pairs |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for mname, info in results.items():
        oc = info["outcome_counts"]
        pa = info["pair_analysis"]
        bkts = pa.get("pair_buckets", {})
        lines.append(
            f"| `{mname}` | {info['threshold']:.4f} | {info['precision_bugged']:.4f} | {info['recall_bugged']:.4f} | "
            f"{oc['TP']} | {oc['FP']} | {oc['FN']} | {oc['TN']} | "
            f"{pa.get('pair_prob_corr')} | {bkts.get('both_Bugged', 0)} | {bkts.get('only_Bugged', 0)} |"
        )
    (output_dir / "advanced_error_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return summary_payload
