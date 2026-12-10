"""Unit tests for ExperimentManager, ModelRegistry, portable paths, and demo samples."""

from __future__ import annotations

from pathlib import Path

from application.demo_samples import load_demo_samples
from models.experiment_manager import (
    ExperimentManager,
    ModelRegistry,
    resolve_portable_path,
    to_portable_path,
)


def test_experiment_manager_immutable_storage(tmp_path: Path):
    exp_dir = tmp_path / "experiments"
    mgr = ExperimentManager(experiments_dir=exp_dir)
    rec1 = mgr.record_experiment(
        model_name="ast_hgb",
        model_version="canonical",
        model_type="improved_ml",
        architecture="ast_hgb",
        dataset_version="canonical",
        training_config={"seed": 42},
        seed=42,
        device="cpu",
        training_duration_seconds=1.5,
        validation_metrics={"precision_bugged": 0.81, "recall_bugged": 0.30},
        selected_threshold=0.60,
        artifact_path=tmp_path / "models" / "ast_hgb",
    )
    rec2 = mgr.record_experiment(
        model_name="ast_hgb",
        model_version="canonical",
        model_type="improved_ml",
        architecture="ast_hgb",
        dataset_version="canonical",
        training_config={"seed": 43},
        seed=43,
        device="cpu",
        training_duration_seconds=1.4,
        validation_metrics={"precision_bugged": 0.79, "recall_bugged": 0.25},
        selected_threshold=0.58,
        artifact_path=tmp_path / "models" / "ast_hgb_2",
    )
    assert rec1["experiment_id"] != rec2["experiment_id"]
    listed = mgr.list_experiments()
    assert len(listed) == 2

    updated = mgr.update_test_evaluation(rec1["experiment_id"], {"precision_bugged": 0.78}, "canonical")
    assert updated is not None
    assert updated["test_evaluation_status"] == "evaluated_on_canonical"


def test_model_registry_and_cross_platform_paths(tmp_path: Path):
    models_dir = tmp_path / "models"
    existing_dir = models_dir / "demo_model"
    existing_dir.mkdir(parents=True)
    (existing_dir / "inference_config.json").write_text('{"model_type": "improved_ml"}', encoding="utf-8")
    (existing_dir / "model.joblib").write_text("stub", encoding="utf-8")

    reg = ModelRegistry(registry_path=models_dir / "model_registry.json", models_dir=models_dir)
    reg.register_model(
        model_id="demo_model",
        model_name="ast_hgb",
        model_version="canonical",
        model_type="improved_ml",
        architecture="ast_hgb",
        dataset_version="canonical",
        validation_metrics={"precision_bugged": 0.80},
        selected_threshold=0.55,
        artifact_path=existing_dir,
        is_best=True,
    )
    reg.register_model(
        model_id="missing_model",
        model_name="codebert",
        model_version="canonical",
        model_type="transformer",
        architecture="microsoft/codebert-base",
        dataset_version="canonical",
        validation_metrics={"precision_bugged": 0.72},
        selected_threshold=0.50,
        artifact_path=models_dir / "does_not_exist",
        is_best=False,
    )
    items = reg.list_models()
    by_id = {m["model_id"]: m for m in items}
    assert by_id["demo_model"]["artifact_status"] == "Available"
    assert by_id["missing_model"]["artifact_status"] == "Missing"

    # Cross-platform relative path helper
    rel = to_portable_path(Path.cwd() / "4_Build" / "models" / "best_model")
    assert "\\" not in rel
    resolved = resolve_portable_path(rel)
    assert resolved.is_absolute()


def test_demo_samples_file_schema():
    samples = load_demo_samples()
    assert len(samples) >= 5
    classifications = {s["expected_classification"] for s in samples}
    assert classifications == {"Clean", "Bugged"}
    assert any("class " in s["source_code"].lower() for s in samples)


def test_model_registry_incompatible_artifact_status(tmp_path: Path):
    models_dir = tmp_path / "models"

    avail_dir = models_dir / "ok_baseline"
    avail_dir.mkdir(parents=True)
    (avail_dir / "inference_config.json").write_text('{"model_type": "baseline"}', encoding="utf-8")
    (avail_dir / "model.joblib").write_text("stub", encoding="utf-8")

    incompat_missing_payload = models_dir / "bad_payload"
    incompat_missing_payload.mkdir(parents=True)
    (incompat_missing_payload / "inference_config.json").write_text('{"model_type": "transformer"}', encoding="utf-8")

    incompat_bad_json = models_dir / "bad_json"
    incompat_bad_json.mkdir(parents=True)
    (incompat_bad_json / "inference_config.json").write_text("{corrupt", encoding="utf-8")

    reg = ModelRegistry(registry_path=models_dir / "model_registry.json", models_dir=models_dir)
    for mid, path in [
        ("ok_baseline", avail_dir),
        ("missing_model", models_dir / "missing_dir"),
        ("bad_payload", incompat_missing_payload),
        ("bad_json", incompat_bad_json),
    ]:
        reg.register_model(
            model_id=mid,
            model_name=mid,
            model_version="v_test",
            model_type="baseline",
            architecture="logistic_regression",
            dataset_version="canonical",
            validation_metrics={"precision_bugged": 0.5},
            selected_threshold=0.5,
            artifact_path=path,
        )

    by_id = {m["model_id"]: m for m in reg.list_models()}
    assert by_id["ok_baseline"]["artifact_status"] == "Available"
    assert by_id["missing_model"]["artifact_status"] == "Missing"
    assert by_id["bad_payload"]["artifact_status"] == "Incompatible"
    assert by_id["bad_json"]["artifact_status"] == "Incompatible"
