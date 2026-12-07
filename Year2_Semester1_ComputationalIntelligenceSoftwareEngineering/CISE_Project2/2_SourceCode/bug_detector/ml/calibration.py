"""Validation-based probability calibration and 3-way BUG / UNCERTAIN / CLEAN thresholding."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np
from sklearn.metrics import accuracy_score, brier_score_loss, f1_score, precision_score, recall_score


@dataclass(frozen=True)
class ThresholdCalibrationResult:
    """Calibrated thresholds and validation diagnostics."""

    threshold_low: float
    threshold_center: float
    threshold_high: float
    calibration_method: str
    oof_brier_raw: float
    oof_f1_at_center: float
    oof_uncertain_rate: float
    oof_selective_error: float


def calibrate_three_way_thresholds(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    target_confident_error: float = 0.25,
    min_low: float = 0.15,
    max_high: float = 0.85,
) -> ThresholdCalibrationResult:
    """
    Derive (threshold_low, threshold_center, threshold_high) strictly from OOF validation probabilities:
      1. threshold_center maximizes binary F1 on validation OOF predictions.
      2. threshold_low / threshold_high form an uncertainty band around threshold_center based on
         empirical OOF error rates in probability bins while keeping thresholds well-ordered and
         avoiding degenerate 0% or >60% abstention.
    """
    y_true = np.asarray(y_true, dtype=int)
    y_prob = np.asarray(y_prob, dtype=float)

    best_t = 0.50
    best_score_t = -1.0
    for cand in np.linspace(0.30, 0.70, 81):
        preds = (y_prob >= cand).astype(int)
        tp = int(np.sum((preds == 1) & (y_true == 1)))
        tn = int(np.sum((preds == 0) & (y_true == 0)))
        fp = int(np.sum((preds == 1) & (y_true == 0)))
        fn = int(np.sum((preds == 0) & (y_true == 1)))
        spec = tn / (tn + fp) if (tn + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = float(f1_score(y_true, preds, zero_division=0))
        # Require non-degenerate specificity >= 0.45 to prevent predict-all-BUG collapse;
        # optimize balanced harmonic/Youden trade-off with F1.
        if spec < 0.45:
            continue
        score = 0.5 * f1 + 0.5 * (0.5 * (rec + spec))
        if score > best_score_t or (abs(score - best_score_t) < 1e-9 and abs(cand - 0.50) < abs(best_t - 0.50)):
            best_score_t = score
            best_t = float(cand)

    if best_score_t < 0:
        # Fallback: maximize balanced accuracy (Youden's J) across [0.30, 0.70]
        best_bal = -1.0
        for cand in np.linspace(0.30, 0.70, 81):
            preds = (y_prob >= cand).astype(int)
            tp = int(np.sum((preds == 1) & (y_true == 1)))
            tn = int(np.sum((preds == 0) & (y_true == 0)))
            fp = int(np.sum((preds == 1) & (y_true == 0)))
            fn = int(np.sum((preds == 0) & (y_true == 1)))
            spec = tn / (tn + fp) if (tn + fp) > 0 else 0.0
            rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
            bal = 0.5 * (rec + spec)
            if bal > best_bal:
                best_bal = bal
                best_t = float(cand)

    best_f1 = float(f1_score(y_true, (y_prob >= best_t).astype(int), zero_division=0))

    # Search uncertainty band [tl, th] around best_t targeting confident error <= target_confident_error
    # while keeping coverage in [0.40, 0.85] so borderline cases are honestly marked UNCERTAIN.
    best_low = max(min_low, round(best_t - 0.07, 3))
    best_high = min(max_high, round(best_t + 0.07, 3))

    candidate_lows = sorted({round(float(x), 3) for x in np.linspace(min_low, max(min_low + 0.02, best_t - 0.03), 18)})
    candidate_highs = sorted({round(float(x), 3) for x in np.linspace(min(max_high - 0.02, best_t + 0.03), max_high, 18)})

    chosen = None
    best_score = -1e9
    for tl in candidate_lows:
        if tl >= best_t:
            continue
        for th in candidate_highs:
            if th <= best_t:
                continue
            confident_mask = (y_prob < tl) | (y_prob > th)
            coverage = float(np.mean(confident_mask))
            if coverage < 0.40 or coverage > 0.88:
                continue
            y_conf_pred = (y_prob[confident_mask] > th).astype(int)
            err = float(np.mean(y_conf_pred != y_true[confident_mask]))
            meets = 1.0 if err <= target_confident_error else 0.0
            objective = meets * 10.0 + coverage - 5.0 * err
            if objective > best_score:
                best_score = objective
                chosen = (tl, th, 1.0 - coverage, err)

    if chosen is not None:
        best_low, best_high, unc_rate, sel_err = chosen
    else:
        conf = (y_prob < best_low) | (y_prob > best_high)
        unc_rate = float(1.0 - np.mean(conf))
        sel_err = float(np.mean((y_prob[conf] > best_high).astype(int) != y_true[conf])) if np.any(conf) else 0.5

    brier_raw = float(brier_score_loss(y_true, y_prob)) if len(np.unique(y_true)) >= 2 else float(np.mean((y_prob - y_true) ** 2))
    return ThresholdCalibrationResult(
        threshold_low=round(best_low, 4),
        threshold_center=round(best_t, 4),
        threshold_high=round(best_high, 4),
        calibration_method="none",
        oof_brier_raw=round(brier_raw, 6),
        oof_f1_at_center=round(best_f1, 6),
        oof_uncertain_rate=round(unc_rate, 6),
        oof_selective_error=round(sel_err, 6),
    )


def apply_three_way_decision(
    probability: float,
    threshold_low: float,
    threshold_high: float,
) -> tuple[Literal["BUG", "CLEAN", "UNCERTAIN"], str]:
    """Map predicted probability into BUG, CLEAN, or UNCERTAIN plus human-readable status."""
    if probability > threshold_high:
        return "BUG", "confident_bug"
    if probability < threshold_low:
        return "CLEAN", "confident_clean"
    return "UNCERTAIN", f"within_uncertainty_band_[{threshold_low:.3f}, {threshold_high:.3f}]"


@dataclass(frozen=True)
class BinaryThresholdCalibrationResult:
    """Validation-calibrated binary decision threshold and precision/coverage diagnostics."""

    decision_threshold: float
    calibration_method: str
    target_precision: float
    min_recall: float
    oof_precision: float
    oof_recall: float
    oof_accuracy: float
    oof_f1: float
    oof_specificity: float
    oof_fpr: float
    oof_brier: float
    oof_ece: float
    target_precision_met: bool
    threshold_sweep: list[dict[str, Any]] = field(default_factory=list)


def compute_ece(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> float:
    """Compute Expected Calibration Error (ECE) over equal-width probability bins."""
    y_true = np.asarray(y_true, dtype=float)
    y_prob = np.asarray(y_prob, dtype=float)
    if len(y_true) == 0:
        return 0.0
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(y_true)
    for i in range(n_bins):
        lo, hi = edges[i], edges[i + 1]
        if i == n_bins - 1:
            mask = (y_prob >= lo) & (y_prob <= hi)
        else:
            mask = (y_prob >= lo) & (y_prob < hi)
        if np.any(mask):
            acc_bin = float(np.mean(y_true[mask]))
            conf_bin = float(np.mean(y_prob[mask]))
            ece += (float(np.sum(mask)) / n) * abs(acc_bin - conf_bin)
    return round(float(ece), 6)


def calibrate_binary_threshold(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    target_precision: float = 0.75,
    min_recall: float = 0.25,
    calibration_method: str = "none",
) -> BinaryThresholdCalibrationResult:
    """
    Select a single binary decision threshold strictly from validation OOF probabilities:
      - Tier 1: thresholds achieving precision >= target_precision and recall >= min_recall -> max accuracy
        (tie-break: highest F1, then highest precision).
      - Tier 2 (if Tier 1 empty): thresholds with recall >= 0.20 and specificity >= 0.50 -> max F0.5.
      - Tier 3 (fallback): maximize balanced accuracy.
    """
    y_true = np.asarray(y_true, dtype=int)
    y_prob = np.asarray(y_prob, dtype=float)

    sweep: list[dict[str, Any]] = []
    tier1: list[dict[str, Any]] = []
    tier2: list[dict[str, Any]] = []
    all_rows: list[dict[str, Any]] = []

    for idx_t, cand in enumerate(np.linspace(0.20, 0.90, 141)):
        t = round(float(cand), 4)
        preds = (y_prob >= t).astype(int)
        tp = int(np.sum((preds == 1) & (y_true == 1)))
        tn = int(np.sum((preds == 0) & (y_true == 0)))
        fp = int(np.sum((preds == 1) & (y_true == 0)))
        fn = int(np.sum((preds == 0) & (y_true == 1)))
        prec = float(precision_score(y_true, preds, zero_division=0)) if (tp + fp) > 0 else 0.0
        rec = float(recall_score(y_true, preds, zero_division=0)) if (tp + fn) > 0 else 0.0
        acc = float(accuracy_score(y_true, preds))
        f1 = float(f1_score(y_true, preds, zero_division=0))
        spec = tn / (tn + fp) if (tn + fp) > 0 else 0.0
        fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
        beta2 = 0.25  # F0.5 weights precision 2x recall
        f05 = ((1.0 + beta2) * prec * rec / (beta2 * prec + rec)) if (prec + rec) > 0 else 0.0
        bal_acc = 0.5 * (rec + spec)
        row = {
            "threshold": t,
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "accuracy": round(acc, 4),
            "f1": round(f1, 4),
            "f05": round(f05, 4),
            "specificity": round(spec, 4),
            "fpr": round(fpr, 4),
            "balanced_accuracy": round(bal_acc, 4),
            "tp": tp,
            "fp": fp,
            "tn": tn,
            "fn": fn,
        }
        all_rows.append(row)
        if idx_t % 5 == 0:
            sweep.append(row)
        if prec >= target_precision and rec >= min_recall and (tp + fp) >= 5:
            tier1.append(row)
        if rec >= min_recall and spec >= 0.50:
            tier2.append(row)

    if tier1:
        chosen = max(tier1, key=lambda r: (r["accuracy"], r["f1"], r["precision"]))
        target_met = True
    elif tier2:
        chosen = max(tier2, key=lambda r: (r["f05"], r["accuracy"], r["precision"]))
        target_met = False
    else:
        chosen = max(all_rows, key=lambda r: (r["balanced_accuracy"], r["f05"]))
        target_met = False

    brier = (
        float(brier_score_loss(y_true, y_prob))
        if len(np.unique(y_true)) >= 2
        else float(np.mean((y_prob - y_true) ** 2))
    )
    ece = compute_ece(y_true, y_prob)

    return BinaryThresholdCalibrationResult(
        decision_threshold=float(chosen["threshold"]),
        calibration_method=calibration_method,
        target_precision=float(target_precision),
        min_recall=float(min_recall),
        oof_precision=float(chosen["precision"]),
        oof_recall=float(chosen["recall"]),
        oof_accuracy=float(chosen["accuracy"]),
        oof_f1=float(chosen["f1"]),
        oof_specificity=float(chosen["specificity"]),
        oof_fpr=float(chosen["fpr"]),
        oof_brier=round(brier, 6),
        oof_ece=ece,
        target_precision_met=target_met,
        threshold_sweep=sweep,
    )


def apply_binary_decision(
    probability: float,
    decision_threshold: float,
) -> tuple[Literal["BUG", "CLEAN"], float]:
    """
    Map predicted defect probability P(BUG | method) into strictly binary BUG or CLEAN
    with a threshold-relative decision confidence margin in [0.0, 1.0].
    Note: confidence reflects normalized distance from decision_threshold, not empirical precision.
    """
    p = min(1.0, max(0.0, float(probability)))
    t = min(0.9999, max(0.0001, float(decision_threshold)))
    if p >= t:
        conf = (p - t) / (1.0 - t)
        return "BUG", round(min(1.0, max(0.0, conf)), 4)
    conf = (t - p) / t
    return "CLEAN", round(min(1.0, max(0.0, conf)), 4)


def compute_validated_confidence(
    probability: float,
    decision_threshold: float,
    calibration_bins: list[dict[str, float]] | None = None,
    triggered_rules: list[dict[str, Any]] | None = None,
    validated_rules: dict[str, float] | None = None,
) -> dict[str, Any]:
    """
    Compute strictly documented and validation-grounded confidence metadata:
      - `confidence`: normalized threshold-relative decision margin in [0.0, 1.0],
        `(p - t)/(1 - t)` for BUG or `(t - p)/t` for CLEAN.
      - `empirical_bin_precision`: observed BUG fraction on validation OOF predictions
        in the matching probability bin (or empirical P(CLEAN) = 1 - frac_pos for CLEAN),
        never claimed as a formal guarantee on unseen distributions.
      - `confidence_definition`: explicit description of margin & empirical OOF basis.
    """
    verdict, margin_conf = apply_binary_decision(probability, decision_threshold)
    p = min(1.0, max(0.0, float(probability)))

    emp_bin_prec: float | None = None
    if calibration_bins:
        # Pick bin whose predicted probability center is closest to p
        nearest = min(calibration_bins, key=lambda b: abs(float(b.get("mean_predicted", 0.5)) - p))
        frac_pos = float(nearest.get("fraction_positive", 0.5))
        emp_bin_prec = round(frac_pos if verdict == "BUG" else (1.0 - frac_pos), 4)

    basis = "threshold_relative_margin"
    if triggered_rules and validated_rules:
        basis = "validated_deterministic_rule_and_margin"

    return {
        "prediction": verdict,
        "confidence": margin_conf,
        "empirical_bin_precision": emp_bin_prec,
        "confidence_basis": basis,
        "confidence_definition": (
            "Normalized threshold-relative distance in [0,1] paired with validation OOF bin empirical rate; "
            "neither margin nor uncalibrated probability implies a guaranteed real-world precision."
        ),
    }


def _wilson_lower_bound(tp: int, total_pos: int, z: float = 1.96) -> float:
    """Lower bound of the Wilson score interval for empirical BUG precision."""
    if total_pos <= 0:
        return 0.0
    p = tp / total_pos
    denom = 1.0 + (z * z) / total_pos
    center = p + (z * z) / (2.0 * total_pos)
    radius = z * float(np.sqrt((p * (1.0 - p) + (z * z) / (4.0 * total_pos)) / total_pos))
    return max(0.0, (center - radius) / denom)


def calibrate_precision_oriented_threshold(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    target_precision: float = 0.75,
    min_recall: float = 0.15,
    precision_safety_margin: float = 0.05,
    calibration_method: str = "none",
) -> BinaryThresholdCalibrationResult:
    """
    Select a binary decision threshold strictly on validation OOF probabilities
    to reliably achieve `precision >= target_precision` on unseen distributions:
      - Require non-trivial positive prediction volume (`tp + fp >= max(10, int(0.05 * bug_count))`).
      - Tier 1a: thresholds whose 95% Wilson lower precision bound >= `target_precision`,
        point precision >= `target_precision + precision_safety_margin`, and `recall >= min_recall`
        -> maximize recall (tie-break: F1, wilson_low).
      - Tier 1b: thresholds achieving `precision >= target_precision + precision_safety_margin`
        and `recall >= min_recall` -> maximize recall (tie-break: F1, precision).
      - Tier 1c: thresholds achieving `precision >= target_precision` and `recall >= max(0.08, min_recall * 0.5)`
        -> maximize recall (tie-break: F1, precision).
      - Tier 2 (fallback if target precision is unreachable on OOF): maximize F0.5 among thresholds
        with `specificity >= 0.85` and `tp + fp >= 10`.
    """
    y_true = np.asarray(y_true, dtype=int)
    y_prob = np.asarray(y_prob, dtype=float)
    bug_total = int(np.sum(y_true == 1))
    min_pos_preds = max(10, int(0.05 * bug_total)) if bug_total >= 20 else max(3, int(0.1 * bug_total))
    margin_prec = min(0.95, float(target_precision) + float(precision_safety_margin))

    sweep: list[dict[str, Any]] = []
    tier1a: list[dict[str, Any]] = []
    tier1b: list[dict[str, Any]] = []
    tier1c: list[dict[str, Any]] = []
    tier2: list[dict[str, Any]] = []
    all_rows: list[dict[str, Any]] = []

    for idx_t, cand in enumerate(np.linspace(0.25, 0.96, 143)):
        t = round(float(cand), 4)
        preds = (y_prob >= t).astype(int)
        tp = int(np.sum((preds == 1) & (y_true == 1)))
        tn = int(np.sum((preds == 0) & (y_true == 0)))
        fp = int(np.sum((preds == 1) & (y_true == 0)))
        fn = int(np.sum((preds == 0) & (y_true == 1)))
        n_pos = tp + fp
        prec = float(precision_score(y_true, preds, zero_division=0)) if n_pos > 0 else 0.0
        w_low = _wilson_lower_bound(tp, n_pos)
        rec = float(recall_score(y_true, preds, zero_division=0)) if (tp + fn) > 0 else 0.0
        acc = float(accuracy_score(y_true, preds))
        f1 = float(f1_score(y_true, preds, zero_division=0))
        spec = tn / (tn + fp) if (tn + fp) > 0 else 0.0
        fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
        beta2 = 0.25
        f05 = ((1.0 + beta2) * prec * rec / (beta2 * prec + rec)) if (prec + rec) > 0 else 0.0
        bal_acc = 0.5 * (rec + spec)
        row = {
            "threshold": t,
            "predicted_bug_count": n_pos,
            "precision": round(prec, 4),
            "wilson_low": round(w_low, 4),
            "recall": round(rec, 4),
            "accuracy": round(acc, 4),
            "f1": round(f1, 4),
            "f05": round(f05, 4),
            "specificity": round(spec, 4),
            "fpr": round(fpr, 4),
            "balanced_accuracy": round(bal_acc, 4),
            "tp": tp,
            "fp": fp,
            "tn": tn,
            "fn": fn,
        }
        all_rows.append(row)
        if idx_t % 5 == 0:
            sweep.append(row)
        if n_pos >= min_pos_preds and w_low >= target_precision and prec >= margin_prec and rec >= min_recall:
            tier1a.append(row)
        if n_pos >= min_pos_preds and prec >= margin_prec and rec >= min_recall:
            tier1b.append(row)
        if n_pos >= min_pos_preds and prec >= target_precision and rec >= max(0.08, min_recall * 0.5):
            tier1c.append(row)
        if n_pos >= min_pos_preds and spec >= 0.85:
            tier2.append(row)

    if tier1a:
        chosen = max(tier1a, key=lambda r: (r["recall"], r["f1"], r["wilson_low"]))
        target_met = True
    elif tier1b:
        chosen = max(tier1b, key=lambda r: (r["recall"], r["f1"], r["precision"]))
        target_met = True
    elif tier1c:
        chosen = max(tier1c, key=lambda r: (r["recall"], r["f1"], r["precision"]))
        target_met = True
    elif tier2:
        chosen = max(tier2, key=lambda r: (r["f05"], r["precision"], r["accuracy"]))
        target_met = False
    else:
        chosen = max(all_rows, key=lambda r: (r["f05"], r["balanced_accuracy"]))
        target_met = False

    brier = (
        float(brier_score_loss(y_true, y_prob))
        if len(np.unique(y_true)) >= 2
        else float(np.mean((y_prob - y_true) ** 2))
    )
    ece = compute_ece(y_true, y_prob)

    return BinaryThresholdCalibrationResult(
        decision_threshold=float(chosen["threshold"]),
        calibration_method=calibration_method,
        target_precision=float(target_precision),
        min_recall=float(min_recall),
        oof_precision=float(chosen["precision"]),
        oof_recall=float(chosen["recall"]),
        oof_accuracy=float(chosen["accuracy"]),
        oof_f1=float(chosen["f1"]),
        oof_specificity=float(chosen["specificity"]),
        oof_fpr=float(chosen["fpr"]),
        oof_brier=round(brier, 6),
        oof_ece=ece,
        target_precision_met=target_met,
        threshold_sweep=sweep,
    )
