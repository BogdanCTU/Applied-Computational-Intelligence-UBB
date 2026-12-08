"""Model error analysis over held-out test predictions (strictly read-only diagnostic)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd

from application.config import ERROR_ANALYSIS_DIR, PREDICTIONS_DIR, SPLITS_DATA_DIR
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
