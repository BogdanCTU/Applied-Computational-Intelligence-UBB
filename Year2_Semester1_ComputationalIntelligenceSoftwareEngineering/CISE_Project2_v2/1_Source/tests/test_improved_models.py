"""Unit tests for AST features, improved ML classifiers, min_recall selection, and AST decomposition."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from application.config import TransformerConfig
from dataset.preprocessors.ast_features import CSharpASTFeatureTransformer, extract_csharp_ast_features
from models.codebert_classifier import TransformerBugClassifier
from models.evaluator import select_threshold_on_validation
from models.improved_models import IMPROVED_MODEL_VARIANTS, ImprovedBugClassifier


def test_ast_feature_extraction_distinguishes_managed_vs_unmanaged_resources():
    buggy = (
        "public string Read(string p)\n{\n"
        "    var sr = new StreamReader(p);\n"
        "    return sr.ReadToEnd();\n}"
    )
    clean = (
        "public string Read(string p)\n{\n"
        "    if (p == null) return string.Empty;\n"
        "    using var sr = new StreamReader(p);\n"
        "    return sr.ReadToEnd();\n}"
    )
    f_bug = extract_csharp_ast_features(buggy)
    f_clean = extract_csharp_ast_features(clean)
    assert f_bug["disposable_creations"] >= 1.0
    assert f_bug["unmanaged_disposable_creations"] >= 1.0
    assert f_clean["unmanaged_disposable_creations"] == 0.0
    assert f_clean["null_checks"] >= 1.0

    mat = CSharpASTFeatureTransformer().transform([buggy, clean])
    assert mat.shape[0] == 2
    assert mat.shape[1] >= 40


def test_improved_models_train_save_load(sample_csharp_df, tmp_path: Path):
    train_codes = sample_csharp_df["code"].tolist()[:12]
    train_labels = sample_csharp_df["label"].tolist()[:12]
    val_codes = sample_csharp_df["code"].tolist()[12:]
    val_labels = sample_csharp_df["label"].tolist()[12:]

    for variant in IMPROVED_MODEL_VARIANTS:
        clf = ImprovedBugClassifier(model_variant=variant, seed=42)
        clf.fit(train_codes, train_labels, val_codes=val_codes, val_labels=val_labels)
        probs = clf.predict_proba(val_codes)
        assert probs.shape == (len(val_codes),)
        assert np.all((probs >= 0.0) & (probs <= 1.0))

        save_dir = tmp_path / variant
        clf.save(save_dir, threshold=0.61)
        reloaded = ImprovedBugClassifier.load(save_dir)
        assert reloaded.threshold == 0.61
        assert np.allclose(probs, reloaded.predict_proba(val_codes))


def test_min_recall_constraint_in_threshold_selection():
    y_val = np.array([0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1])
    y_probs = np.array([0.1, 0.2, 0.3, 0.4, 0.5, 0.72, 0.55, 0.75, 0.80, 0.85, 0.90, 0.95])

    res = select_threshold_on_validation(
        y_val,
        y_probs,
        target_precision=0.80,
        min_bugged_predictions=2,
        min_recall=0.30,
    )
    assert res["min_recall_satisfied"] is True
    assert res["validation_metrics"]["recall_bugged"] >= 0.30
    assert res["validation_metrics"]["precision_bugged"] >= 0.80


def test_ast_decomposition_vs_direct_class_scoring(tiny_local_transformer_dir: Path):
    cfg = TransformerConfig(max_length=16, device="cpu", seed=42)
    clf = TransformerBugClassifier(
        pretrained_model_name=str(tiny_local_transformer_dir),
        model_name="tiny_decomp",
        config=cfg,
        local_files_only=True,
    )
    multi_method_class = (
        "public class BigService\n{\n"
        "    public int MethodOne(string text) { if (text == null) return 0; return text.Length; }\n"
        "    public int MethodTwo(string text) { return text.Length; }\n"
        "    public int MethodThree(string text) { var x = text; return x.Length; }\n"
        "}"
    )
    p_direct = clf.predict_proba([multi_method_class], use_sliding_window=False)
    p_decomp = clf.predict_proba([multi_method_class], use_sliding_window=True)
    assert p_direct.shape == (1,)
    assert p_decomp.shape == (1,)
    assert 0.0 <= p_direct[0] <= 1.0
    assert 0.0 <= p_decomp[0] <= 1.0
