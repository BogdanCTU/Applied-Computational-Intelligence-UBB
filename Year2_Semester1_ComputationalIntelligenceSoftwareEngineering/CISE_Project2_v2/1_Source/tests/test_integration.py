"""Integration tests against the real built dataset, trained models, and Streamlit app."""

from __future__ import annotations

import pytest
from streamlit.testing.v1 import AppTest

from application.config import (
    AUDITED_DATASET_DIR,
    BEST_MODEL_DIR,
    EXPANDED_DATASET_DIR,
    METADATA_PATH,
    REPORTS_DIR,
    SOURCE_DIR,
    SPLITS_DATA_DIR,
)
from application.inference import BugDetectionInferenceEngine
from dataset.validators.splitter import verify_no_leakage
from models.experiment_manager import ModelRegistry
from utilities.io_utils import load_dataframe, read_json


pytestmark = pytest.mark.integration


def test_real_dataset_and_splits_integrity():
    assert METADATA_PATH.exists(), "Run build-dataset before integration tests."
    meta = read_json(METADATA_PATH)
    assert meta["split_metadata"]["leakage_checks_passed"] is True

    train_df = load_dataframe(SPLITS_DATA_DIR / "train")
    val_df = load_dataframe(SPLITS_DATA_DIR / "val")
    test_df = load_dataframe(SPLITS_DATA_DIR / "test")
    leak_res = verify_no_leakage(
        train_df,
        val_df,
        test_df,
        require_repo_disjoint=bool(meta["split_metadata"].get("repository_disjoint", True)),
    )
    assert leak_res["leakage_checks_passed"] is True

    aud_meta_path = AUDITED_DATASET_DIR / "dataset_metadata.json"
    if aud_meta_path.exists():
        aud_meta = read_json(aud_meta_path)
        assert aud_meta["split_metadata"]["leakage_checks_passed"] is True

    exp_meta_path = EXPANDED_DATASET_DIR / "dataset_metadata.json"
    if exp_meta_path.exists():
        exp_meta = read_json(exp_meta_path)
        assert exp_meta["split_metadata"]["leakage_checks_passed"] is True
        assert exp_meta["split_metadata"]["repository_disjoint"] is True
        exp_tr = load_dataframe(EXPANDED_DATASET_DIR / "splits" / "train")
        exp_va = load_dataframe(EXPANDED_DATASET_DIR / "splits" / "val")
        exp_te = load_dataframe(EXPANDED_DATASET_DIR / "splits" / "test")
        exp_leak = verify_no_leakage(exp_tr, exp_va, exp_te, require_repo_disjoint=True)
        assert exp_leak["leakage_checks_passed"] is True
        v2_te = load_dataframe(AUDITED_DATASET_DIR / "splits" / "test")
        v2_te_repos = set(v2_te["repository"].astype(str).str.lower())
        assert not (set(exp_tr["repository"].astype(str).str.lower()) & v2_te_repos)
        assert not (set(exp_va["repository"].astype(str).str.lower()) & v2_te_repos)


def test_real_best_model_offline_inference_and_reports():
    assert (BEST_MODEL_DIR / "inference_config.json").exists(), "Run train before integration tests."
    assert (REPORTS_DIR / "evaluation_report.json").exists(), "Run evaluate before integration tests."

    reg = ModelRegistry()
    models = reg.list_models()
    assert len(models) >= 4
    assert any(m.get("artifact_status") == "Available" for m in models)

    engine = BugDetectionInferenceEngine(model_dir=BEST_MODEL_DIR, device="auto")
    method_res = engine.predict(
        "public int GetUserNameLength(User user)\n{\n    return user.Name.Length;\n}"
    )
    assert method_res["classification"] in {"Clean", "Bugged"}
    assert 0.0 <= method_res["bugged_probability"] <= 1.0

    class_res = engine.predict(
        "public class SafeReader\n{\n"
        "    public string ReadText(string path)\n    {\n"
        "        if (string.IsNullOrEmpty(path)) return string.Empty;\n"
        "        using var reader = new StreamReader(path);\n"
        "        return reader.ReadToEnd();\n    }\n}"
    )
    assert class_res["classification"] in {"Clean", "Bugged"}
    assert class_res["sample_type_detected"] == "Class"


def test_streamlit_app_smoke():
    app_path = SOURCE_DIR / "application" / "app.py"
    at = AppTest.from_file(str(app_path), default_timeout=30)
    at.run()
    assert not at.exception
    at.text_area(key="code_input").set_value(
        "public int SafeLen(string s)\n{\n    if (s == null) return 0;\n    return s.Length;\n}"
    ).run()
    at.button(key="classify_btn").click().run()
    assert not at.exception

    for view_name in ("Models", "Dataset Inspection", "Evaluation", "Training"):
        at.radio(key="nav_radio").set_value(view_name).run()
        assert not at.exception
