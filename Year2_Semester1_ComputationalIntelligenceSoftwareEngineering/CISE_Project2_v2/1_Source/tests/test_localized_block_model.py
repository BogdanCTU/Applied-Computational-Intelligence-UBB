"""Unit tests for the localized block-level MIL C# bug detection model."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from application.inference import BugDetectionInferenceEngine, clear_inference_cache
from models.localized_block_model import (
    BLOCK_FEATURE_NAMES,
    MIL_FEATURE_NAMES,
    LocalizedBlockBugClassifier,
    extract_block_ast_features,
    split_csharp_into_blocks,
)
from models.trainer import train_and_select_models
from utilities.io_utils import save_dataframe


def test_split_csharp_into_blocks_short_method_fallback():
    short_code = (
        "public int GetLen(string s)\n"
        "{\n"
        "    return s.Length;\n"
        "}"
    )
    blocks = split_csharp_into_blocks(short_code)
    assert len(blocks) == 1
    assert blocks[0].block_type == "full_snippet"
    assert blocks[0].start_line == 1
    assert blocks[0].end_line == 4


def test_split_csharp_into_blocks_complex_method_and_class():
    class_code = (
        "public class OrderProcessor\n"
        "{\n"
        "    public string ReadOrder(string path)\n"
        "    {\n"
        "        if (string.IsNullOrEmpty(path))\n"
        "        {\n"
        "            return string.Empty;\n"
        "        }\n"
        "        try\n"
        "        {\n"
        "            var reader = new StreamReader(path);\n"
        "            var text = reader.ReadToEnd();\n"
        "            return text.Trim();\n"
        "        }\n"
        "        catch (Exception)\n"
        "        {\n"
        "            return string.Empty;\n"
        "        }\n"
        "    }\n"
        "}"
    )
    blocks = split_csharp_into_blocks(class_code, max_blocks=16)
    assert len(blocks) >= 2
    assert len(blocks) <= 16
    assert all(b.start_line >= 1 and b.end_line >= b.start_line for b in blocks)
    assert any(b.block_type in {"if_statement", "try_statement", "catch_clause", "stmt_window"} for b in blocks)

    feats = extract_block_ast_features(blocks[0].code, parent_lines=len(class_code.splitlines()))
    assert feats.shape == (len(BLOCK_FEATURE_NAMES),)
    assert np.all(np.isfinite(feats))


def test_localized_block_mil_fit_explain_save_load_and_inference(sample_csharp_df, tmp_path: Path):
    codes = sample_csharp_df["code"].astype(str).tolist()
    labels = sample_csharp_df["label"].astype(int).tolist()
    repos = sample_csharp_df["repository"].astype(str).tolist()

    clf = LocalizedBlockBugClassifier(seed=42, max_blocks=8, n_oof_splits=3)
    clf.fit(codes, labels, train_repos=repos)

    probs = clf.predict_proba(codes)
    pure_probs = clf.predict_pure_mil_proba(codes)
    assert probs.shape == (len(codes),)
    assert pure_probs.shape == (len(codes),)
    assert np.all((probs >= 0.0) & (probs <= 1.0))
    assert np.all((pure_probs >= 0.0) & (pure_probs <= 1.0))
    assert len(MIL_FEATURE_NAMES) == 14

    top_blocks = clf.explain_blocks(codes[0], top_k=2)
    assert len(top_blocks) >= 1
    assert {"block_type", "start_line", "end_line", "risk_score", "code_preview"}.issubset(top_blocks[0].keys())
    assert 0.0 <= top_blocks[0]["risk_score"] <= 1.0

    save_dir = tmp_path / "localized_block_mil"
    clf.save(save_dir, threshold=0.52)
    loaded = LocalizedBlockBugClassifier.load(save_dir)
    loaded_probs = loaded.predict_proba(codes)
    assert np.allclose(probs, loaded_probs, atol=1e-6)

    clear_inference_cache()
    engine = BugDetectionInferenceEngine(model_dir=save_dir, device="cpu")
    res = engine.predict(codes[1])
    assert res["classification"] in {"Clean", "Bugged"}
    assert 0.0 <= res["bugged_probability"] <= 1.0
    assert res["feature_profile"] == "combined_context"


def test_trainer_supports_localized_block_mil(sample_csharp_df, tmp_path: Path):
    splits_dir = tmp_path / "splits"
    save_dataframe(sample_csharp_df.iloc[:12].reset_index(drop=True), splits_dir / "train")
    save_dataframe(sample_csharp_df.iloc[12:].reset_index(drop=True), splits_dir / "val")

    comp = train_and_select_models(
        model_keys=["localized_block_mil"],
        splits_dir=splits_dir,
        models_dir=tmp_path / "models",
        best_model_dir=tmp_path / "models" / "best_model",
        reports_dir=tmp_path / "reports",
        update_best_model=True,
    )
    assert comp["best_model"] == "localized_block_mil"
    assert (tmp_path / "models" / "best_model" / "inference_config.json").exists()
    assert (tmp_path / "models" / "best_model" / "model.joblib").exists()


def test_real_world_demo_artifacts_and_pipeline(sample_csharp_df, tmp_path: Path):
    import json
    from application.config import DATASET_DIR
    from dataset.preprocessors.csharp_parser import is_likely_csharp, parse_csharp

    demo_dir = DATASET_DIR / "real_world_demo"
    prov_path = demo_dir / "provenance.json"
    bug_path = demo_dir / "sample_bugged.cs"
    fix_path = demo_dir / "sample_fixed.cs"
    assert prov_path.exists()
    assert bug_path.exists()
    assert fix_path.exists()

    prov = json.loads(prov_path.read_text(encoding="utf-8"))
    for key in (
        "repository_name",
        "repository_url",
        "license",
        "parent_commit_sha",
        "fixed_commit_sha",
        "commit_url",
        "original_file_path",
        "entity_name",
        "sample_type",
        "ground_truth_status",
        "ground_truth_evidence",
    ):
        assert prov.get(key), f"Missing provenance key: {key}"

    bug_code = bug_path.read_text(encoding="utf-8")
    fix_code = fix_path.read_text(encoding="utf-8")
    assert bug_code != fix_code
    assert is_likely_csharp(bug_code)
    assert is_likely_csharp(fix_code)
    assert parse_csharp(bug_code).syntax_valid is True
    assert parse_csharp(fix_code).syntax_valid is True

    # Verify both samples flow through the production inference engine cleanly
    clf = LocalizedBlockBugClassifier(seed=42, max_blocks=8, n_oof_splits=3)
    clf.fit(
        sample_csharp_df["code"].astype(str).tolist(),
        sample_csharp_df["label"].astype(int).tolist(),
        train_repos=sample_csharp_df["repository"].astype(str).tolist(),
    )
    save_dir = tmp_path / "demo_model"
    clf.save(save_dir, threshold=0.50)

    clear_inference_cache()
    engine = BugDetectionInferenceEngine(model_dir=save_dir, device="cpu")
    res_b = engine.predict(bug_code)
    res_f = engine.predict(fix_code)
    assert res_b["classification"] in {"Clean", "Bugged"}
    assert res_f["classification"] in {"Clean", "Bugged"}
    assert res_b["sample_type_detected"] == "Method"
    assert res_f["sample_type_detected"] == "Method"

