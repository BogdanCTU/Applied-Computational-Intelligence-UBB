"""Unit tests for CLI argument handling and end-to-end offline workflow on synthetic fixtures."""

from __future__ import annotations

import json
from pathlib import Path

from application.cli import build_parser, main
from dataset.dataset_builder import run_preprocess_and_build, run_split
from utilities.io_utils import write_jsonl


def test_cli_help_and_error_handling(capsys, tmp_path: Path):
    parser = build_parser()
    args = parser.parse_args(["train", "--models", "baseline_lr", "--epochs", "2", "--seed", "7"])
    assert args.models == ["baseline_lr"]
    assert args.epochs == 2
    assert args.seed == 7

    # Predicting with missing file returns non-zero exit code with meaningful error
    rc = main(["predict", "--file", str(tmp_path / "missing.cs")])
    assert rc == 1
    captured = capsys.readouterr()
    assert "not found" in captured.err.lower()


def test_cli_end_to_end_synthetic_train_evaluate_predict(
    sample_csharp_records,
    tmp_path: Path,
    capsys,
):
    raw_dir = tmp_path / "raw"
    proc_dir = tmp_path / "processed"
    splits_dir = tmp_path / "splits"
    models_dir = tmp_path / "models"
    reports_dir = tmp_path / "reports"
    preds_dir = tmp_path / "predictions"
    meta_path = tmp_path / "dataset_metadata.json"

    write_jsonl(raw_dir / "inferredbugs" / "records.jsonl", sample_csharp_records)
    run_preprocess_and_build(
        sources=["inferredbugs"],
        raw_dir=raw_dir,
        processed_dir=proc_dir,
        reports_dir=reports_dir,
        metadata_path=meta_path,
    )
    run_split(
        processed_dir=proc_dir,
        splits_dir=splits_dir,
        metadata_path=meta_path,
    )

    rc_train = main(
        [
            "train",
            "--models",
            "baseline_lr",
            "baseline_svm",
            "--splits-dir",
            str(splits_dir),
            "--output-dir",
            str(models_dir),
            "--reports-dir",
            str(reports_dir),
            "--seed",
            "42",
        ]
    )
    assert rc_train == 0
    assert (models_dir / "best_model" / "inference_config.json").exists()

    rc_eval = main(
        [
            "evaluate",
            "--splits-dir",
            str(splits_dir),
            "--models-dir",
            str(models_dir),
            "--reports-dir",
            str(reports_dir),
            "--predictions-dir",
            str(preds_dir),
        ]
    )
    assert rc_eval == 0
    assert (reports_dir / "evaluation_report.json").exists()
    assert (reports_dir / "evaluation_report.md").exists()

    capsys.readouterr()
    rc_pred = main(
        [
            "predict",
            "--code",
            "public int Len(string s) { return s.Length; }",
            "--model-dir",
            str(models_dir / "best_model"),
        ]
    )
    assert rc_pred == 0
    out_json = json.loads(capsys.readouterr().out)
    assert out_json["classification"] in {"Clean", "Bugged"}
