"""Unit tests for dataset quality auditing and model error analysis."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from dataset.dataset_builder import run_preprocess_and_build, run_split
from dataset.validators.auditor import run_dataset_audit, verify_inferredbugs_pair_evidence
from models.error_analyzer import analyze_prediction_errors
from utilities.io_utils import write_jsonl


def test_verify_inferredbugs_pair_evidence():
    # Verified resource leak fix (adds using)
    ok_rl, reason_rl = verify_inferredbugs_pair_evidence(
        "public string Read(string p)\n{\n    var r = new StreamReader(p);\n    var s = r.ReadToEnd();\n    return s;\n}",
        "public string Read(string p)\n{\n    using var r = new StreamReader(p);\n    var s = r.ReadToEnd();\n    return s;\n}",
        "RESOURCE_LEAK",
        "inferredbugs",
    )
    assert ok_rl is True
    assert reason_rl == "verified_defect_fix_diff"

    # Unverified InferredBugs change (unrelated property/logging change)
    bad_nd, reason_nd = verify_inferredbugs_pair_evidence(
        "public int Calc(int a) { return a + 1; }",
        "public int Calc(int a) { return a + 2; }",
        "NULL_DEREFERENCE",
        "inferredbugs",
    )
    assert bad_nd is False
    assert reason_nd == "no_null_safety_change_in_diff"

    # Security source passes verification
    ok_sec, _ = verify_inferredbugs_pair_evidence("a", "b", "SECURITY_CWE-89", "crossvul")
    assert ok_sec is True


def test_run_dataset_audit_and_audited_version(sample_csharp_records, tmp_path: Path, monkeypatch):
    raw_dir = tmp_path / "raw"
    proc_dir = tmp_path / "processed"
    splits_dir = tmp_path / "splits"
    reports_dir = tmp_path / "reports"
    meta_path = tmp_path / "dataset_metadata.json"
    versions_dir = tmp_path / "versions"

    write_jsonl(raw_dir / "inferredbugs" / "records.jsonl", sample_csharp_records)
    run_preprocess_and_build(
        sources=["inferredbugs"],
        raw_dir=raw_dir,
        processed_dir=proc_dir,
        reports_dir=reports_dir,
        metadata_path=meta_path,
    )
    run_split(processed_dir=proc_dir, splits_dir=splits_dir, metadata_path=meta_path)

    import dataset.validators.auditor as auditor_mod

    monkeypatch.setattr(auditor_mod, "DATASET_VERSIONS_DIR", versions_dir)
    monkeypatch.setattr(
        auditor_mod,
        "get_dataset_paths",
        lambda ver="v1_original": {
            "processed_dir": proc_dir,
            "splits_dir": splits_dir,
            "metadata_path": meta_path,
        },
    )

    audit_out = tmp_path / "audit_out"
    report = run_dataset_audit(
        dataset_version="v1_original",
        output_dir=audit_out,
        create_audited_version=True,
        audited_version_name="v2_audited",
        seed=42,
    )
    assert (audit_out / "dataset_audit.json").exists()
    assert (audit_out / "dataset_audit.md").exists()
    assert (audit_out / "suspicious_unverified_inferredbugs_pairs.csv").exists()
    assert report["v2_audited_dataset"] is not None
    assert report["v2_audited_dataset"]["leakage_checks_passed"] is True


def test_error_analyzer_outcomes_and_collapse_detection(sample_csharp_df, tmp_path: Path):
    test_df = sample_csharp_df.iloc[:4].copy().reset_index(drop=True)
    # Construct predictions with collapsed probabilities (std < 0.02)
    pred_df = pd.DataFrame(
        {
            "sample_id": test_df["sample_id"],
            "source": test_df["source"],
            "repository": test_df["repository"],
            "sample_type": test_df["sample_type"],
            "bug_category": test_df["bug_category"],
            "actual_label": test_df["label"],
            "predicted_label": [1, 1, 0, 0],  # TP, FP, FN, TN
            "predicted_class": ["Bugged", "Bugged", "Clean", "Clean"],
            "bugged_probability": [0.491, 0.490, 0.485, 0.484],
            "clean_probability": [0.509, 0.510, 0.515, 0.516],
            "threshold": [0.488] * 4,
            "model_name": ["test_model"] * 4,
        }
    )
    pred_csv = tmp_path / "test_predictions_test_model.csv"
    pred_df.to_csv(pred_csv, index=False)

    err_dir = tmp_path / "err_out"
    summary = analyze_prediction_errors(
        predictions_csv=pred_csv,
        test_df=test_df,
        model_name="test_model",
        output_dir=err_dir,
    )
    assert summary["outcome_counts"] == {"TP": 1, "FP": 1, "FN": 1, "TN": 1}
    assert summary["probability_stats"]["overall"]["probability_collapse_detected"] is True
    assert (err_dir / "false_positives_test_model.csv").exists()
    assert (err_dir / "false_negatives_test_model.csv").exists()
