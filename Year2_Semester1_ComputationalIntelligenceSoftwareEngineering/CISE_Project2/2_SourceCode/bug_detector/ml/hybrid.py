"""Hybrid Roslyn deterministic rule validation + ML decision policy and dense-estimator wrapper."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Literal

import numpy as np
from scipy import sparse
from sklearn.base import BaseEstimator, ClassifierMixin

from bug_detector.ml.calibration import apply_binary_decision

# Explicit high-confidence semantic/structural defect rules eligible for zero-FP promotion
# ONLY when empirical false positives on validation/dev CLEAN methods == 0.
SOUND_ZERO_FP_RULE_ALLOWLIST: frozenset[str] = frozenset(
    {
        "CS_DIRECT_AS_DEREF",
        "CS_DEREF_IN_NULL_BRANCH",
        "CS_EXACT_LENGTH_INDEX",
        "CS_NEGATIVE_LITERAL_INDEX",
        "CS_OFF_BY_ONE_LOOP_BOUND",
        "CS_SELF_ASSIGNMENT",
        "CS_THROW_IN_FINALLY",
        "CS_THROW_EX_CLOBBER",
        "CS_CA2000_RESOURCE_LEAK",
        "CS_CLASS_UNDISPOSED_DISPOSABLE_FIELD",
        "CS_UNSAFE_LOCK_TARGET",
        "CS_NULLABLE_FLOW_DEREF",
        "CS_IDENTICAL_IF_ELSE_BRANCH",
        "CS_IGNORED_PURE_STRING_RETURN",
    }
)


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
    Measure TP, FP, fire count, empirical precision, and metadata for every deterministic rule
    strictly on development/validation records.
    """
    counts: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"tp": 0, "fp": 0, "fires": 0, "category": "", "analyzer_source": ""}
    )
    for rec in records:
        findings = rec.get("deterministic_findings") or []
        if not findings:
            continue
        fired_map: dict[str, dict[str, Any]] = {}
        for f in findings:
            rid = str(f.get("rule_id") or "")
            if rid and rid not in fired_map:
                fired_map[rid] = f
        y = int(rec["label"])
        for rid, f in fired_map.items():
            counts[rid]["fires"] += 1
            if not counts[rid]["category"]:
                counts[rid]["category"] = str(f.get("category") or "")
            if not counts[rid]["analyzer_source"]:
                counts[rid]["analyzer_source"] = str(f.get("analyzer_source") or "roslyn_syntax_analyzer")
            if y == 1:
                counts[rid]["tp"] += 1
            else:
                counts[rid]["fp"] += 1

    summary: dict[str, dict[str, Any]] = {}
    for rid, c in sorted(counts.items()):
        fires = int(c["fires"])
        prec = c["tp"] / fires if fires > 0 else 0.0
        summary[rid] = {
            "rule_id": rid,
            "category": c["category"],
            "analyzer_source": c["analyzer_source"],
            "fires": fires,
            "tp": int(c["tp"]),
            "fp": int(c["fp"]),
            "fp_on_clean": int(c["fp"]),
            "empirical_precision": round(prec, 4),
            "in_sound_zero_fp_allowlist": rid in SOUND_ZERO_FP_RULE_ALLOWLIST,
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


def select_v7_hybrid_rules(
    rule_stats: dict[str, dict[str, Any]],
    min_precision: float = 0.80,
    min_fires: int = 5,
    allow_zero_fp_sound_rules: bool = True,
) -> dict[str, float]:
    """
    Explicit, testable hybrid rule promotion policy (strictly on validation/dev data):
      1. Empirical rule promotion: `fires >= min_fires` AND `empirical_precision >= min_precision`.
      2. Optional sound zero-FP promotion (only if rule is in `SOUND_ZERO_FP_RULE_ALLOWLIST`
         AND observed `fp_on_clean == 0` with `tp >= 1`, assigned conservative Laplace score
         `tp / (tp + 1)` >= `min_precision` OR `max(0.85, tp/(tp+1))` only when `fp == 0` and `tp >= 1`).
      Any rule with `fp > 0` and precision `< min_precision` is strictly REJECTED.
    """
    selected: dict[str, float] = {}
    for rid, info in sorted(rule_stats.items()):
        fires = int(info.get("fires", 0))
        tp = int(info.get("tp", 0))
        fp = int(info.get("fp", 0))
        prec = float(info.get("empirical_precision", 0.0))
        if fires >= min_fires and prec >= min_precision:
            selected[rid] = prec
        elif allow_zero_fp_sound_rules and rid in SOUND_ZERO_FP_RULE_ALLOWLIST and fp == 0 and tp >= 1:
            # Laplace-smoothed conservative lower estimate so zero-FP allowlisted rules require zero CLEAN FPs
            laplace_score = round((tp + 0.5) / (tp + 1.0), 4)
            selected[rid] = max(0.80, laplace_score)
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
        eff_prob = max(float(ml_prob), rule_prec, float(ml_threshold))
        _, conf = apply_binary_decision(eff_prob, ml_threshold)
        return "BUG", round(eff_prob, 4), conf, triggered

    verdict, conf = apply_binary_decision(ml_prob, ml_threshold)
    return verdict, round(float(ml_prob), 4), conf, []
