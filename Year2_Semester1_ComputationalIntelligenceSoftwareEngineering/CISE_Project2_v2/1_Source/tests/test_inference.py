"""Unit tests for local real-time inference API and error handling."""

from __future__ import annotations

from pathlib import Path

import pytest

from application.config import BaselineConfig, InferenceConfig
from application.inference import (
    BugDetectionInferenceEngine,
    ModelLoadError,
    classify_csharp_code,
    clear_inference_cache,
)
from models.baseline import BaselineBugClassifier


@pytest.fixture
def saved_baseline_dir(sample_csharp_df, tmp_path: Path) -> Path:
    clf = BaselineBugClassifier(model_variant="logistic_regression", config=BaselineConfig(seed=42))
    clf.fit(sample_csharp_df["code"].tolist(), sample_csharp_df["label"].tolist())
    out_dir = tmp_path / "baseline_model"
    clf.save(out_dir, threshold=0.55)
    return out_dir


def test_inference_schema_and_method_class_handling(saved_baseline_dir: Path):
    engine = BugDetectionInferenceEngine(model_dir=saved_baseline_dir, device="cpu")

    method_res = engine.predict("public int GetLen(string s)\n{\n    return s.Length;\n}")
    assert set(
        [
            "classification",
            "bugged_probability",
            "clean_probability",
            "confidence",
            "threshold",
            "model_name",
            "inference_time_ms",
        ]
    ).issubset(method_res.keys())
    assert method_res["classification"] in {"Clean", "Bugged"}
    assert abs((method_res["bugged_probability"] + method_res["clean_probability"]) - 1.0) < 1e-4
    assert method_res["sample_type_detected"] == "Method"
    assert method_res["inference_time_ms"] >= 0.0

    class_code = (
        "public class Service\n{\n"
        "    public void Run(string path)\n    {\n"
        "        using var s = new StreamReader(path);\n"
        "    }\n}"
    )
    class_res = engine.predict(class_code)
    assert class_res["sample_type_detected"] == "Class"


def test_inference_threshold_override_and_caching(saved_baseline_dir: Path):
    clear_inference_cache()
    code = "public int Divide(int a, int b) { return a / b; }"
    res_low = classify_csharp_code(code, model_dir=saved_baseline_dir, threshold_override=0.01)
    res_high = classify_csharp_code(code, model_dir=saved_baseline_dir, threshold_override=0.99)
    assert res_low["classification"] == "Bugged"
    assert res_high["classification"] == "Clean"


def test_inference_validation_and_error_cases(saved_baseline_dir: Path, tmp_path: Path):
    engine = BugDetectionInferenceEngine(
        model_dir=saved_baseline_dir,
        config=InferenceConfig(max_inference_chars=120),
    )

    with pytest.raises(ValueError):
        engine.predict("   \n\t  ")

    with pytest.raises(ValueError):
        engine.predict(12345)  # type: ignore[arg-type]

    with pytest.raises(ValueError):
        engine.predict("public void F() { int x = 1; }" * 20)

    with pytest.raises(ValueError):
        engine.predict("public void F() { int x = 1; }", threshold_override=1.5)

    with pytest.raises(ModelLoadError):
        BugDetectionInferenceEngine(model_dir=tmp_path / "does_not_exist")
