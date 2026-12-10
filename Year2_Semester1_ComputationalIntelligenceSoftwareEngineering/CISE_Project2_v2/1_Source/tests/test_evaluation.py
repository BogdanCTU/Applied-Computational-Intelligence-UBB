"""Unit tests for evaluation metrics, zero-division safety, and threshold selection."""

from __future__ import annotations

import numpy as np

from models.evaluator import (
    compute_classification_metrics,
    compute_repo_cluster_bootstrap_ci,
    select_threshold_on_validation,
)


def test_compute_metrics_and_zero_division_guard():
    y_true = np.array([0, 0, 1, 1])
    y_probs = np.array([0.1, 0.2, 0.4, 0.45])

    # Threshold 0.90 yields zero Bugged predictions -> TP+FP = 0 must return 0.0 cleanly
    m_zero = compute_classification_metrics(y_true, y_probs, threshold=0.90, target_precision=0.80)
    assert m_zero["num_predicted_bugged"] == 0
    assert m_zero["precision_bugged"] == 0.0
    assert m_zero["recall_bugged"] == 0.0
    assert m_zero["f1_bugged"] == 0.0
    assert m_zero["precision_target_achieved"] is False

    # Normal threshold
    y_probs_good = np.array([0.1, 0.85, 0.90, 0.95])
    m_good = compute_classification_metrics(y_true, y_probs_good, threshold=0.80, target_precision=0.80)
    # TP=2, FP=1, FN=0, TN=1 -> precision_bugged = 2/3, recall_bugged = 1.0
    assert m_good["confusion_matrix"] == [[1, 1], [0, 2]]
    assert abs(m_good["precision_bugged"] - 0.6667) < 1e-3
    assert m_good["recall_bugged"] == 1.0


def test_threshold_selection_respects_precision_and_min_predictions():
    # Construct validation probabilities where threshold ~0.70 achieves >=0.80 precision with >=4 predictions
    y_val = np.array([0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1])
    y_probs = np.array([0.1, 0.2, 0.3, 0.4, 0.5, 0.72, 0.55, 0.75, 0.80, 0.85, 0.90, 0.95])

    res = select_threshold_on_validation(
        y_val,
        y_probs,
        target_precision=0.80,
        min_bugged_predictions=3,
    )
    assert res["target_met_on_validation"] is True
    assert res["validation_metrics"]["precision_bugged"] >= 0.80
    assert res["validation_metrics"]["num_predicted_bugged"] >= 3


def test_threshold_selection_reports_when_target_unattainable():
    y_val = np.array([0, 0, 0, 0, 1, 1, 1, 1])
    # Clean samples have higher scores than Bugged samples
    y_probs = np.array([0.9, 0.8, 0.7, 0.6, 0.1, 0.2, 0.3, 0.4])

    res = select_threshold_on_validation(
        y_val,
        y_probs,
        target_precision=0.80,
        min_bugged_predictions=2,
    )
    assert res["target_met_on_validation"] is False
    assert res["validation_metrics"]["precision_bugged"] < 0.80


def test_threshold_selection_accuracy_mode_and_anti_trivial_guard():
    y_val = np.array([0] * 10 + [1] * 10)
    y_probs = np.array(
        [0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.72]
        + [0.48, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95]
    )
    res = select_threshold_on_validation(
        y_val,
        y_probs,
        target_accuracy=0.80,
        min_class_recall=0.70,
    )
    assert res["target_met_on_validation"] is True
    assert res["class_recall_safeguard_met"] is True
    vm = res["validation_metrics"]
    assert vm["accuracy"] >= 0.80
    assert vm["min_class_recall"] >= 0.70
    assert vm["num_predicted_clean"] > 0
    assert vm["num_predicted_bugged"] > 0


def test_repo_cluster_bootstrap_ci_bounds():
    y_true = np.array([0, 1, 0, 1, 0, 1, 0, 1, 0, 1])
    y_probs = np.array([0.2, 0.8, 0.3, 0.7, 0.6, 0.4, 0.1, 0.9, 0.2, 0.8])
    repos = np.array(["r1", "r1", "r2", "r2", "r3", "r3", "r4", "r4", "r5", "r5"])
    cis = compute_repo_cluster_bootstrap_ci(
        y_true, y_probs, repos, threshold=0.5, n_bootstrap=100, seed=42
    )
    for key in ("accuracy", "balanced_accuracy", "macro_f1"):
        low, high = cis[key]
        assert 0.0 <= low <= high <= 1.0
