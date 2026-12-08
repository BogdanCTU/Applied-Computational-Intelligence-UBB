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


def _build_two_fixture_models(sample_csharp_df, tmp_path: Path):
    models_dir = tmp_path / "models"
    reg = ModelRegistry(registry_path=models_dir / "model_registry.json", models_dir=models_dir)
    for idx, (mid, variant, is_best) in enumerate(
        [
            ("fixture_hybrid_lr", "hybrid_lr", True),
            ("fixture_ast_rf", "ast_rf", False),
        ]
    ):
        mdir = models_dir / mid
        clf = ImprovedBugClassifier(model_variant=variant, seed=42 + idx)
        clf.fit(sample_csharp_df["code"].tolist(), sample_csharp_df["label"].tolist())
        clf.save(mdir, threshold=0.50)
        reg.register_model(
            model_id=mid,
            model_name=variant,
            model_version="v_test",
            model_type="improved_ml",
            architecture=variant,
            dataset_version="v2_audited",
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
            artifact_path=mdir,
            test_evaluation_status="evaluated_on_v2_audited",
            test_metrics={
                "threshold": 0.50,
                "precision_bugged": 0.75,
                "recall_bugged": 0.38,
                "f1_bugged": 0.50,
                "macro_f1": 0.60,
                "accuracy": 0.65,
                "pr_auc": 0.68,
                "roc_auc": 0.66,
                "num_samples": 16,
                "num_predicted_bugged": 4,
                "num_actual_bugged": 8,
                "confusion_matrix": [[7, 1], [5, 3]],
            },
            is_best=is_best,
        )
    return models_dir, reg


def test_gui_classify_empty_and_invalid_input(sample_csharp_df, tmp_path: Path, monkeypatch):
    import application.ui_state as ui_state_mod

    _, reg = _build_two_fixture_models(sample_csharp_df, tmp_path)
    monkeypatch.setattr(ui_state_mod, "get_registered_models_cached", lambda: reg.list_models())

    at = AppTest.from_file(str(SOURCE_DIR / "application" / "app.py"), default_timeout=20)
    at.run()
    assert not at.exception

    # Empty input warning
    at.button(key="classify_btn").click().run()
    assert not at.exception
    text_empty = _collect_all_rendered_text(at)
    assert "Input is empty" in text_empty
    assert "Classification:" not in text_empty

    # Non-C# input warning
    at.text_area(key="code_input").set_value("def hello():\n    return 'not csharp'").run()
    at.button(key="classify_btn").click().run()
    assert not at.exception
    text_non_cs = _collect_all_rendered_text(at)
    assert "does not appear to be valid C#" in text_non_cs
    assert "Classification:" not in text_non_cs


def test_gui_classify_clean_bugged_and_model_switch(sample_csharp_df, tmp_path: Path, monkeypatch):
    import application.ui_state as ui_state_mod

    _, reg = _build_two_fixture_models(sample_csharp_df, tmp_path)
    monkeypatch.setattr(ui_state_mod, "get_registered_models_cached", lambda: reg.list_models())

    at = AppTest.from_file(str(SOURCE_DIR / "application" / "app.py"), default_timeout=20)
    at.run()
    assert not at.exception

    # Classify Bugged C# method
    buggy_method = "public string ReadAll(string path)\n{\n    var r = new StreamReader(path);\n    return r.ReadToEnd();\n}"
    at.text_area(key="code_input").set_value(buggy_method).run()
    at.button(key="classify_btn").click().run()
    assert not at.exception
    rendered = _collect_all_rendered_text(at)
    assert "Classification:" in rendered
    assert "Bugged Probability" in [m.label for m in at.metric]
    assert "Classification Threshold" in [m.label for m in at.metric]
    assert "Inference Latency" in [m.label for m in at.metric]
    assert "Confidence" not in [m.label for m in at.metric]
    assert "not a static-analysis bug locator" in rendered

    # Classify Clean C# class
    clean_class = (
        "public class SafeReader\n{\n"
        "    public string Read(string p)\n    {\n"
        "        if (string.IsNullOrEmpty(p)) return string.Empty;\n"
        "        using var r = new StreamReader(p);\n"
        "        return r.ReadToEnd();\n    }\n}"
    )
    at.text_area(key="code_input").set_value(clean_class).run()
    at.button(key="classify_btn").click().run()
    assert not at.exception
    assert "Classification:" in _collect_all_rendered_text(at)

    # Switch model and verify stale prediction is cleared
    at.selectbox(key="classify_model_select").set_value("fixture_ast_rf").run()
    assert not at.exception
    assert "Classification:" not in _collect_all_rendered_text(at)
    at.button(key="classify_btn").click().run()
    assert not at.exception
    assert "fixture_ast_rf" in _collect_all_rendered_text(at)


def test_gui_demo_mode_clean_bugged_and_edit(sample_csharp_df, tmp_path: Path, monkeypatch):
    import application.ui_state as ui_state_mod

    _, reg = _build_two_fixture_models(sample_csharp_df, tmp_path)
    monkeypatch.setattr(ui_state_mod, "get_registered_models_cached", lambda: reg.list_models())

    at = AppTest.from_file(str(SOURCE_DIR / "application" / "app.py"), default_timeout=20)
    at.run()
    at.checkbox(key="demo_mode_checkbox").check().run()
    assert not at.exception

    # Load Bugged demo sample, edit it, and classify
    at.selectbox(key="demo_sample_select").set_value(0).run()
    at.button(key="load_demo_btn").click().run()
    loaded_bugged = str(at.text_area(key="code_input").value)
    assert "StreamReader" in loaded_bugged
    edited_code = loaded_bugged + "\n// edited for live demo"
    at.text_area(key="code_input").set_value(edited_code).run()
    at.button(key="classify_btn").click().run()
    assert not at.exception
    assert "Classification:" in _collect_all_rendered_text(at)

    # Load Clean demo sample and classify
    at.selectbox(key="demo_sample_select").set_value(1).run()
    at.button(key="load_demo_btn").click().run()
    assert "using var" in str(at.text_area(key="code_input").value)
    at.button(key="classify_btn").click().run()
    assert not at.exception
    assert "Classification:" in _collect_all_rendered_text(at)


def test_gui_inference_error_and_incompatible_artifacts(sample_csharp_df, tmp_path: Path, monkeypatch):
    import application.ui_state as ui_state_mod
    import application.views.classify as classify_mod

    models_dir, reg = _build_two_fixture_models(sample_csharp_df, tmp_path)
    incompat_dir = models_dir / "corrupt_model"
    incompat_dir.mkdir(parents=True)
    (incompat_dir / "inference_config.json").write_text("{corrupt", encoding="utf-8")
    reg.register_model(
        model_id="corrupt_model",
        model_name="corrupt",
        model_version="v1",
        model_type="baseline",
        architecture="logistic_regression",
        dataset_version="v1_original",
        validation_metrics={"precision_bugged": 0.5},
        selected_threshold=0.5,
        artifact_path=incompat_dir,
    )

    monkeypatch.setattr(ui_state_mod, "get_registered_models_cached", lambda: reg.list_models())
    at = AppTest.from_file(str(SOURCE_DIR / "application" / "app.py"), default_timeout=20)
    at.run()
    assert not at.exception
    assert "corrupt_model" not in at.selectbox(key="classify_model_select").options

    # Models view warns about incompatible artifact
    at.radio(key="nav_radio").set_value("Models").run()
    assert not at.exception
    assert "corrupt_model (Incompatible)" in _collect_all_rendered_text(at)

    # Inference failure handled cleanly in Classify view
    class _BrokenEngine:
        def predict(self, _code: str):
            raise RuntimeError("Simulated inference crash")

    monkeypatch.setattr(classify_mod, "load_cached_inference_engine", lambda *a, **k: _BrokenEngine())
    at.radio(key="nav_radio").set_value("Classify").run()
    at.text_area(key="code_input").set_value("public int F(string s) { return s.Length; }").run()
    at.button(key="classify_btn").click().run()
    assert not at.exception
    assert any("Classification failed: Simulated inference crash" in str(e.value) for e in at.error)


def test_gui_training_conflict_and_dataset_page_clamping(sample_csharp_df, tmp_path: Path, monkeypatch):
    import pandas as pd
    import pytest
    import application.ui_state as ui_state_mod
    import application.views.dataset as dataset_mod
    import application.views.train as train_mod

    _, reg = _build_two_fixture_models(sample_csharp_df, tmp_path)
    monkeypatch.setattr(ui_state_mod, "get_registered_models_cached", lambda: reg.list_models())
    monkeypatch.setattr(dataset_mod, "get_available_dataset_versions", lambda: ["v2_audited"])
    monkeypatch.setattr(
        dataset_mod,
        "load_dataset_metadata_cached",
        lambda ver: {"dataset_statistics": {"total_samples": 30, "clean_samples": 15, "bugged_samples": 15, "unique_repositories": 4}},
    )
    large_df = pd.concat([sample_csharp_df, sample_csharp_df], ignore_index=True).assign(split="train")
    monkeypatch.setattr(dataset_mod, "load_split_dataframe_cached", lambda ver, sp: large_df)

    # Conflict check on TrainingJobManager
    job_file = tmp_path / "active_job.json"
    job_file.write_text(
        '{"job_id": "j1", "pid": 999999, "status": "running", "model_id": "m1", "dataset_version": "v2_audited", "log_path": "", "exit_code_file": "'
        + str(tmp_path / "missing.exit").replace("\\", "\\\\")
        + '"}',
        encoding="utf-8",
    )
    monkeypatch.setattr(ui_state_mod, "_is_pid_running", lambda pid: True)
    mgr = TrainingJobManager(job_file=job_file)
    assert mgr.is_running() is True
    with pytest.raises(RuntimeError, match="already running"):
        mgr.start_training("baseline_lr", "v2_audited", "t", 1, 8, 1e-4, 64, 42, "cpu")

    monkeypatch.setattr(train_mod, "TrainingJobManager", lambda: mgr)

    at = AppTest.from_file(str(SOURCE_DIR / "application" / "app.py"), default_timeout=20)
    at.run()

    # Check Evaluation displays saved validation and saved test metrics automatically
    at.radio(key="nav_radio").set_value("Evaluation").run()
    assert not at.exception
    eval_text = _collect_all_rendered_text(at)
    assert "Validation Metrics" in eval_text
    assert "Saved Held-Out Test Metrics" in eval_text

    # Check Training shows running conflict warning and disables button
    at.radio(key="nav_radio").set_value("Training").run()
    assert not at.exception
    assert any("currently running" in str(w.value) for w in at.warning)
    assert at.button(key="start_train_btn").disabled is True

    # Check Dataset Inspection handles filtering from page 2 down to 1 page cleanly
    at.radio(key="nav_radio").set_value("Dataset Inspection").run()
    assert not at.exception
    at.number_input(key="ds_page_num").set_value(2).run()
    assert not at.exception
    at.text_input(key="ds_search").set_value("Divide").run()
    assert not at.exception
    assert int(at.number_input(key="ds_page_num").value) == 1
