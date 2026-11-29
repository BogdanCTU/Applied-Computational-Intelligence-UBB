"""Local experiment comparability checks and structured comparison report generation."""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List


class IncomparableExperimentsError(ValueError):
    """Raised when strict comparison is requested across runs with mismatched pair manifests."""


def check_experiment_comparability(
    runs: List[Dict[str, Any]],
    strict: bool = False,
) -> Dict[str, Any]:
    """Verify whether a set of runs shares identical dataset, pair manifest, and denominators."""
    if len(runs) <= 1:
        return {"comparable": True, "warnings": []}

    warnings: List[str] = []
    datasets = {r.get("dataset") for r in runs}
    if len(datasets) > 1:
        warnings.append(f"Runs span multiple datasets: {sorted(str(d) for d in datasets)}.")

    manifests = {
        r.get("evaluation_manifest_sha256")
        for r in runs
        if r.get("evaluation_manifest_sha256")
    }
    if len(manifests) > 1:
        warnings.append(
            f"Evaluated pair manifests differ across runs ({len(manifests)} distinct manifests); "
            "direct F1 comparison is invalid unless restricted to identical pair subsets."
        )

    gt_totals = {
        r.get("candidate_stage", {}).get("total_ground_truth_positives")
        for r in runs
    }
    if len(gt_totals) > 1:
        warnings.append(
            f"Candidate Recall@K / Recall denominators differ across runs: {sorted(gt_totals)}."
        )

    protocols = {r.get("calibration_protocol", "unspecified") for r in runs}
    if len(protocols) > 1:
        warnings.append(f"Calibration protocols differ across runs: {sorted(protocols)}.")

    if strict and warnings:
        raise IncomparableExperimentsError("; ".join(warnings))
    return {"comparable": len(warnings) == 0, "warnings": warnings}


def load_local_metrics(metrics_dir: str | Path = "4_Build/oaei_benchmarks/metrics") -> List[Dict[str, Any]]:
    """Load all executed local experiment `.json` files from `metrics_dir`."""
    path = Path(metrics_dir)
    if not path.exists():
        return []
    records: List[Dict[str, Any]] = []
    for file in sorted(path.glob("*.json")):
        if (
            file.name.endswith(".config_snapshot.json")
            or file.name.endswith(".model_metadata.json")
            or file.name.endswith(".split_manifest.json")
        ):
            continue
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or "f1" not in data or "experiment_id" not in data:
                continue
            data["_metrics_file"] = str(file)
            records.append(data)
        except Exception:
            continue
    return records


def generate_comparison_outputs(
    metrics_dir: str | Path = "4_Build/oaei_benchmarks/metrics",
    comparisons_dir: str | Path = "4_Build/analysis",
    reports_dir: str | Path = "4_Build/analysis",
    strict_comparability: bool = False,
) -> Dict[str, str]:
    """Generate CSV, JSON, and Markdown comparison reports separating local runs from paper numbers."""
    local_runs = load_local_metrics(metrics_dir)
    comparability = check_experiment_comparability(local_runs, strict=strict_comparability)
    comp_dir = Path(comparisons_dir)
    rep_dir = Path(reports_dir)
    comp_dir.mkdir(parents=True, exist_ok=True)
    rep_dir.mkdir(parents=True, exist_ok=True)

    csv_path = comp_dir / "local_experiments_comparison.csv"
    json_path = comp_dir / "comparison_bundle.json"
    md_path = rep_dir / "experiment_comparison_report.md"

    fieldnames = [
        "experiment_id",
        "mode",
        "dataset",
        "model",
        "embedding_model",
        "reproduction_classification",
        "confidence_threshold",
        "candidate_generation_recall",
        "total_candidate_pairs",
        "true_positives",
        "false_positives",
        "false_negatives",
        "precision",
        "recall",
        "f1",
        "raw_precision",
        "raw_recall",
        "raw_f1",
        "llm_calls",
        "accepted_matches",
        "rejected_matches",
        "uncertain_matches",
        "invalid_responses",
        "average_inference_latency_ms",
        "total_execution_time_s",
        "input_tokens",
        "output_tokens",
        "peak_memory_mb",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for r in local_runs:
            cand = r.get("candidate_stage", {})
            writer.writerow(
                {
                    "experiment_id": r.get("experiment_id"),
                    "mode": r.get("mode"),
                    "dataset": r.get("dataset"),
                    "model": r.get("model"),
                    "embedding_model": r.get("embedding_model"),
                    "reproduction_classification": r.get("reproduction_classification"),
                    "confidence_threshold": r.get("confidence_threshold", 8.5),
                    "candidate_generation_recall": cand.get("candidate_generation_recall"),
                    "total_candidate_pairs": cand.get("total_candidate_pairs"),
                    "true_positives": r.get("true_positives"),
                    "false_positives": r.get("false_positives"),
                    "false_negatives": r.get("false_negatives"),
                    "precision": r.get("precision"),
                    "recall": r.get("recall"),
                    "f1": r.get("f1"),
                    "raw_precision": r.get("raw_precision"),
                    "raw_recall": r.get("raw_recall"),
                    "raw_f1": r.get("raw_f1"),
                    "llm_calls": r.get("llm_calls"),
                    "accepted_matches": r.get("accepted_matches"),
                    "rejected_matches": r.get("rejected_matches"),
                    "uncertain_matches": r.get("uncertain_matches"),
                    "invalid_responses": r.get("invalid_responses"),
                    "average_inference_latency_ms": r.get("average_inference_latency_ms"),
                    "total_execution_time_s": r.get("total_execution_time_s"),
                    "input_tokens": r.get("input_tokens"),
                    "output_tokens": r.get("output_tokens"),
                    "peak_memory_mb": r.get("peak_memory_mb"),
                }
            )

    bundle = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "comparability": comparability,
        "local_executed_runs": local_runs,
    }
    json_path.write_text(json.dumps(bundle, indent=2), encoding="utf-8")

    md_lines = [
        "# Local LLM Ontology Matching — Experimental Comparison Report",
        "",
        f"**Generated:** {bundle['generated_at']}",
        "",
        "## Executed Local Experiments",
        "",
        "| Experiment ID | Mode | Dataset | Model | Embedder | Thresh | Cand. Recall | P | R | F1 | Raw F1 | Accepted / Rejected / Uncertain | Avg Lat (ms) | Time (s) | Tokens (In/Out) |",
        "| :--- | :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in local_runs:
        cand = r.get("candidate_stage", {})
        raw_f1_str = f"{r['raw_f1']:.3f}" if r.get("raw_f1") is not None else "—"
        md_lines.append(
            f"| `{r.get('experiment_id')}` | `{r.get('mode')}` | `{r.get('dataset')}` | `{r.get('model')}` | `{r.get('embedding_model')}` | "
            f"{r.get('confidence_threshold', 8.5):.1f} | {cand.get('candidate_generation_recall', 0.0):.3f} | "
            f"{r.get('precision', 0.0):.3f} | {r.get('recall', 0.0):.3f} | "
            f"**{r.get('f1', 0.0):.3f}** | {raw_f1_str} | {r.get('accepted_matches')}/{r.get('rejected_matches')}/{r.get('uncertain_matches')} | "
            f"{r.get('average_inference_latency_ms', 0.0):.1f} | {r.get('total_execution_time_s', 0.0):.2f} | "
            f"{r.get('input_tokens', 0)}/{r.get('output_tokens', 0)} |"
        )
    if not local_runs:
        md_lines.append("| *(no local runs recorded yet)* | — | — | — | — | — | — | — | — | — | — | — | — |")

    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return {"csv": str(csv_path), "json": str(json_path), "markdown": str(md_path)}
