"""Hybrid Roslyn deterministic rule validation + ML decision policy and dense-estimator wrapper."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Literal

import numpy as np
from scipy import sparse
from sklearn.base import BaseEstimator, ClassifierMixin

from bug_detector.ml.calibration import apply_binary_decision


class DenseCompatibleClassifier(BaseEstimator, ClassifierMixin):
    """Wraps a dense-only sklearn classifier (e.g., HistGradientBoosting) so sparse matrices work uniformly."""

    def __init__(self, estimator: Any) -> None:
        self.estimator = estimator

    def fit(self, X: Any, y: np.ndarray) -> "DenseCompatibleClassifier":
        X_arr = X.toarray() if sparse.issparse(X) else np.asarray(X)
        self.estimator.fit(X_arr, y)
        self.classes_ = getattr(self.estimator, "classes_", np.array([0, 1]))
        return self

    def predict_proba(self, X: Any) -> np.ndarray:
        X_arr = X.toarray() if sparse.issparse(X) else np.asarray(X)
        return self.estimator.predict_proba(X_arr)

    def predict(self, X: Any) -> np.ndarray:
        X_arr = X.toarray() if sparse.issparse(X) else np.asarray(X)
        return self.estimator.predict(X_arr)


def validate_deterministic_rules_on_oof(records: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """
    Measure TP, FP, fire count, and empirical precision for every Roslyn deterministic rule
    strictly on development/validation records.
    """
    counts: dict[str, dict[str, int]] = defaultdict(lambda: {"tp": 0, "fp": 0, "fires": 0})
    for rec in records:
        findings = rec.get("deterministic_findings") or []
        if not findings:
            continue
        fired_rules = {str(f.get("rule_id")) for f in findings if f.get("rule_id")}
        y = int(rec["label"])
        for rid in fired_rules:
            counts[rid]["fires"] += 1
            if y == 1:
                counts[rid]["tp"] += 1
            else:
                counts[rid]["fp"] += 1

    summary: dict[str, dict[str, Any]] = {}
    for rid, c in sorted(counts.items()):
        fires = c["fires"]
        prec = c["tp"] / fires if fires > 0 else 0.0
        summary[rid] = {
            "rule_id": rid,
            "fires": fires,
            "tp": c["tp"],
            "fp": c["fp"],
            "empirical_precision": round(prec, 4),
        }
    return summary


def select_validated_rules(
    rule_stats: dict[str, dict[str, Any]],
    min_precision: float = 0.80,
    min_fires: int = 5,
) -> dict[str, float]:
    """Keep ONLY deterministic rules that achieve >= min_precision with >= min_fires on validation data."""
    selected: dict[str, float] = {}
    for rid, info in sorted(rule_stats.items()):
        if int(info.get("fires", 0)) >= min_fires and float(info.get("empirical_precision", 0.0)) >= min_precision:
            selected[rid] = float(info["empirical_precision"])
    return selected


def apply_hybrid_policy(
    ml_prob: float,
    findings: list[dict[str, Any]],
    validated_rules: dict[str, float],
    ml_threshold: float,
) -> tuple[Literal["BUG", "CLEAN"], float, float, list[dict[str, Any]]]:
    """
    Combine ML probability with validation-approved Roslyn deterministic rules without double-counting:
      - Filter `findings` to only rules present in `validated_rules`.
      - If at least one validated rule fired, effective probability is max(ml_prob, max_rule_val_precision)
        and decision is BUG; otherwise standard binary decision at ml_threshold.
    Returns (prediction, effective_probability, confidence, triggered_validated_findings).
    """
    triggered = [f for f in (findings or []) if f.get("rule_id") in validated_rules]
    if triggered:
        rule_prec = max(float(validated_rules[str(f["rule_id"])]) for f in triggered)
        eff_prob = max(float(ml_prob), rule_prec)
        # Ensure effective probability is at least ml_threshold when a validated rule triggers
        eff_prob = max(eff_prob, float(ml_threshold))
        _, conf = apply_binary_decision(eff_prob, ml_threshold)
        return "BUG", round(eff_prob, 4), conf, triggered

    verdict, conf = apply_binary_decision(ml_prob, ml_threshold)
    return verdict, round(float(ml_prob), 4), conf, []
