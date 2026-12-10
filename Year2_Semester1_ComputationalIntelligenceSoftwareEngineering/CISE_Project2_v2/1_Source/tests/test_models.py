"""Unit tests for baseline models and tiny offline transformer training/save/load."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from application.config import BaselineConfig, TransformerConfig
from models.baseline import BaselineBugClassifier
from models.codebert_classifier import TransformerBugClassifier, encode_head_tail


def test_baseline_lr_and_svm_train_save_load(sample_csharp_df, tmp_path: Path):
    codes = sample_csharp_df["code"].tolist()
    labels = sample_csharp_df["label"].tolist()

    for variant in ("logistic_regression", "linear_svm"):
        clf = BaselineBugClassifier(model_variant=variant, config=BaselineConfig(seed=42))
        clf.fit(codes, labels)
        probs = clf.predict_proba(codes)
        assert probs.shape == (len(codes),)
        assert np.all((probs >= 0.0) & (probs <= 1.0))

        save_dir = tmp_path / variant
        clf.save(save_dir, threshold=0.65)
        loaded = BaselineBugClassifier.load(save_dir)
        assert loaded.threshold == 0.65
        loaded_probs = loaded.predict_proba(codes)
        assert np.allclose(probs, loaded_probs)


def test_tiny_transformer_truncation_fit_save_load(
    tiny_local_transformer_dir: Path,
    sample_csharp_df,
    tmp_path: Path,
):
    cfg = TransformerConfig(
        max_length=24,
        truncation_strategy="head_tail",
        head_ratio=0.70,
        epochs=1,
        batch_size=4,
        eval_batch_size=4,
        learning_rate=1e-4,
        seed=42,
        device="cpu",
    )
    clf = TransformerBugClassifier(
        pretrained_model_name=str(tiny_local_transformer_dir),
        model_name="tiny_test_transformer",
        config=cfg,
        local_files_only=True,
    )

    # Head+tail truncation test on long sequence
    long_code = " ".join(["public int text = 0 ;"] * 20)
    ids, mask, truncated = encode_head_tail(clf.tokenizer, long_code, max_length=24)
    assert len(ids) == 24
    assert len(mask) == 24
    assert truncated is True

    train_codes = sample_csharp_df["code"].tolist()[:12]
    train_labels = sample_csharp_df["label"].tolist()[:12]
    val_codes = sample_csharp_df["code"].tolist()[12:]
    val_labels = sample_csharp_df["label"].tolist()[12:]

    hist = clf.fit(train_codes, train_labels, val_codes, val_labels)
    assert hist["best_epoch"] == 1

    probs = clf.predict_proba(val_codes, use_sliding_window=True)
    assert probs.shape == (len(val_codes),)
    assert np.all((probs >= 0.0) & (probs <= 1.0))

    save_dir = tmp_path / "saved_tiny_transformer"
    clf.save(save_dir, threshold=0.72)

    reloaded = TransformerBugClassifier.load(save_dir, device="cpu")
    assert reloaded.threshold == 0.72
    reloaded_probs = reloaded.predict_proba(val_codes, use_sliding_window=True)
    assert np.allclose(probs, reloaded_probs, atol=1e-5)


def test_baseline_svm_repo_grouped_calibration_non_inverted():
    from sklearn.metrics import roc_auc_score

    codes = []
    labels = []
    groups = []
    for idx in range(6):
        repo = f"org/repo{idx}"
        codes.append(f"public void Read{idx}(string p) {{ var fs = new FileStream(p); var x = fs.ReadByte(); }}")
        labels.append(1)
        groups.append(repo)
        codes.append(f"public void Read{idx}(string p) {{ if (p == null) return; using var fs = new FileStream(p); var x = fs.ReadByte(); }}")
        labels.append(0)
        groups.append(repo)

    clf = BaselineBugClassifier(model_variant="linear_svm", config=BaselineConfig(seed=42))
    clf.fit(codes, labels, groups=groups)
    probs = clf.predict_proba(codes)
    assert roc_auc_score(labels, probs) > 0.50
