"""Automated Streamlit AppTest suite for all 5 GUI views, Demo Mode, and error handling."""

from __future__ import annotations

import re
from pathlib import Path

from streamlit.testing.v1 import AppTest

from application.config import SOURCE_DIR
from application.ui_state import TrainingJobManager, validate_training_params
from models.experiment_manager import ModelRegistry
from models.improved_models import ImprovedBugClassifier
from utilities.io_utils import save_dataframe


_EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")


def _collect_all_rendered_text(at: AppTest) -> str:
    parts = []
    for elem_list in (at.title, at.header, at.subheader, at.markdown, at.caption, at.text, at.info, at.success, at.warning, at.error):
        for el in elem_list:
            parts.append(str(el.value))
    return "\n".join(parts)


def test_gui_all_views_with_fixture_artifacts(sample_csharp_df, tmp_path: Path, monkeypatch):
    # Prepare isolated fixture model, registry, and dataset splits
    models_dir = tmp_path / "models"
    model_dir = models_dir / "fixture_hybrid_lr"
    clf = ImprovedBugClassifier(model_variant="hybrid_lr", seed=42)
    clf.fit(sample_csharp_df["code"].tolist(), sample_csharp_df["label"].tolist())
    clf.save(model_dir, threshold=0.50)

    reg = ModelRegistry(registry_path=models_dir / "model_registry.json", models_dir=models_dir)
    reg.register_model(
        model_id="fixture_hybrid_lr",
        model_name="hybrid_lr",
        model_version="v_test",
        model_type="improved_ml",
        architecture="hybrid_lr",
        dataset_version="v1_original",
        validation_metrics={
            "threshold": 0.50,
            "precision_bugged": 0.85,
            "recall_bugged": 0.50,
            "f1_bugged": 0.63,
            "macro_f1": 0.70,
            "accuracy": 0.75,
            "num_samples": 16,
            "num_predicted_bugged": 5,
            "num_actual_bugged": 8,
            "confusion_matrix": [[7, 1], [4, 4]],
        },
        selected_threshold=0.50,
        artifact_path=model_dir,
        is_best=True,
    )

    splits_dir = tmp_path / "splits"
    save_dataframe(sample_csharp_df.iloc[:10].reset_index(drop=True), splits_dir / "train")
    save_dataframe(sample_csharp_df.iloc[10:12].reset_index(drop=True), splits_dir / "val")
    save_dataframe(sample_csharp_df.iloc[12:].reset_index(drop=True), splits_dir / "test")

    import application.ui_state as ui_state_mod
    import application.views.evaluate as eval_view_mod

    ui_state_mod.get_registered_models_cached.clear()
    ui_state_mod.get_available_dataset_versions.clear()
    ui_state_mod.load_dataset_metadata_cached.clear()
    ui_state_mod.load_split_dataframe_cached.clear()

    monkeypatch.setattr(ui_state_mod, "get_registered_models_cached", lambda: reg.list_models())
    monkeypatch.setattr(ui_state_mod, "get_available_dataset_versions", lambda: ["v1_original"])
    monkeypatch.setattr(
        ui_state_mod,
        "load_dataset_metadata_cached",
        lambda ver: {
            "dataset_statistics": {
                "total_samples": len(sample_csharp_df),
                "clean_samples": 8,
                "bugged_samples": 8,
                "unique_repositories": 8,
                "source_distribution": {"inferredbugs": 16},
                "sample_type_distribution": {"Method": 12, "Class": 4},
                "bug_category_distribution": {"NONE": 8, "RESOURCE_LEAK": 4, "NULL_DEREFERENCE": 4},
            },
            "split_metadata": {"split_strategy": "repository_grouped", "split_sizes": {"train": 10, "val": 2, "test": 4}},
        },
    )
    monkeypatch.setattr(
        ui_state_mod,
        "load_split_dataframe_cached",
        lambda ver, sp: sample_csharp_df.assign(split=sp) if sp == "all" else sample_csharp_df.iloc[:4].assign(split=sp),
    )
    monkeypatch.setattr(eval_view_mod, "get_available_dataset_versions", lambda: ["v1_original"])
    monkeypatch.setattr(
        eval_view_mod,
        "load_split_dataframe_cached",
        lambda ver, sp: sample_csharp_df.iloc[12:].reset_index(drop=True),
    )
    monkeypatch.setattr(eval_view_mod, "ModelRegistry", lambda: reg)

    app_path = SOURCE_DIR / "application" / "app.py"
    at = AppTest.from_file(str(app_path), default_timeout=30)
    at.run()
    assert not at.exception
    assert not _EMOJI_RE.search(_collect_all_rendered_text(at))

    # View A: Classify with Demo Mode + manual input + Clear
    at.checkbox(key="demo_mode_checkbox").check().run()
    assert not at.exception
    at.button(key="load_demo_btn").click().run()
    assert not at.exception
    at.button(key="classify_btn").click().run()
    assert not at.exception
    text_after_pred = _collect_all_rendered_text(at)
    assert "Classification:" in text_after_pred
    assert "Classification is a probabilistic result" in text_after_pred

    at.button(key="clear_btn").click().run()
    assert not at.exception

    # View B: Training (with mocked subprocess start)
    at.radio(key="nav_radio").set_value("Training").run()
    assert not at.exception
    assert not _EMOJI_RE.search(_collect_all_rendered_text(at))

    # View C: Evaluation
    at.radio(key="nav_radio").set_value("Evaluation").run()
    assert not at.exception
    at.button(key="run_eval_btn").click().run()
    assert not at.exception
    assert "Held-Out Test Metrics" in _collect_all_rendered_text(at)

    # View D: Dataset Inspection
    at.radio(key="nav_radio").set_value("Dataset Inspection").run()
    assert not at.exception
    at.text_input(key="ds_search").set_value("StreamReader").run()
    assert not at.exception

    # View E: Models
    at.radio(key="nav_radio").set_value("Models").run()
    assert not at.exception
    at.button(key="set_active_model_btn").click().run()
    assert not at.exception


def test_gui_missing_model_handling(tmp_path: Path, monkeypatch):
    import application.ui_state as ui_state_mod

    monkeypatch.setattr(ui_state_mod, "get_registered_models_cached", lambda: [])
    app_path = SOURCE_DIR / "application" / "app.py"
    at = AppTest.from_file(str(app_path), default_timeout=20)
    at.run()
    assert not at.exception
    assert any("No trained local model artifacts found" in str(e.value) for e in at.error)


def test_training_param_validation_and_job_status(tmp_path: Path):
    errs = validate_training_params(
        model_key="hybrid_lr",
        dataset_version="missing_ds",
        epochs=0,
        batch_size=0,
        learning_rate=5.0,
        max_length=10,
        seed=-1,
        available_datasets=["v1_original"],
    )
    assert len(errs) >= 5

    job_mgr = TrainingJobManager(job_file=tmp_path / "job.json")
    assert job_mgr.is_running() is False
    assert job_mgr.get_job_state() is None
