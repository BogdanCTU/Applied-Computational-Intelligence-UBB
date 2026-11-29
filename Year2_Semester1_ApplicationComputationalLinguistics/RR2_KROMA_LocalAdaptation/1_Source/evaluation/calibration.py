"""Out-of-sample confidence threshold calibration with strict test isolation."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from kroma.metrics.scoring import calculate_metrics

from ..application.data_splits import DataLeakageError


@dataclass
class CalibrationResult:
    """Record of threshold selection performed strictly on calibration data."""

    selected_threshold: float
    selection_metric: str
    calibration_pair_count: int
    calibration_positives: int
    calibration_negatives: int
    calibration_precision: float
    calibration_recall: float
    calibration_f1: float
    candidate_thresholds_evaluated: List[float]
    protocol: str
    statistical_warning: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def calibrate_confidence_threshold(
    calibration_predictions: Sequence[Dict[str, Any]],
    calibration_labels: Dict[Tuple[str, str], int],
    *,
    test_pair_ids: Optional[Set[Tuple[str, str]]] = None,
    train_pair_ids: Optional[Set[Tuple[str, str]]] = None,
    candidate_thresholds: Optional[Sequence[float]] = None,
    fallback_threshold: float = 8.5,
) -> CalibrationResult:
    """Select an acceptance threshold strictly from calibration predictions & labels.

    Raises `DataLeakageError` if any calibration pair overlaps `test_pair_ids` or
    `train_pair_ids`.
    """
    cal_ids = {(str(r["source"]), str(r["target"])) for r in calibration_predictions}
    if test_pair_ids and (cal_ids & test_pair_ids):
        overlap = sorted(cal_ids & test_pair_ids)
        raise DataLeakageError(
            f"Calibration set overlaps test set on {len(overlap)} pairs (e.g. {overlap[0]})."
        )
    if train_pair_ids and (cal_ids & train_pair_ids):
        overlap = sorted(cal_ids & train_pair_ids)
        raise DataLeakageError(
            f"Calibration set overlaps train/demo set on {len(overlap)} pairs (e.g. {overlap[0]})."
        )

    thresholds = sorted(float(t) for t in (candidate_thresholds or [5.0, 6.0, 7.0, 7.5, 8.0, 8.5, 9.0, 9.5]))
    if not calibration_predictions:
        return CalibrationResult(
            selected_threshold=float(fallback_threshold),
            selection_metric="f1",
            calibration_pair_count=0,
            calibration_positives=0,
            calibration_negatives=0,
            calibration_precision=0.0,
            calibration_recall=0.0,
            calibration_f1=0.0,
            candidate_thresholds_evaluated=thresholds,
            protocol="fixed_reference_no_calibration_split",
            statistical_warning="No calibration pairs available; using configured reference threshold.",
        )

    y_true = [int(calibration_labels[(str(r["source"]), str(r["target"]))]) for r in calibration_predictions]
    n_pos = sum(1 for y in y_true if y == 1)
    n_neg = len(y_true) - n_pos

    best_thresh = float(fallback_threshold)
    best_score = -1.0
    best_p = 0.0
    best_r = 0.0

    # Iterate descending so ties prefer the more conservative (higher) threshold
    for tau in sorted(thresholds, reverse=True):
        y_pred = []
        for row in calibration_predictions:
            raw_ans = int(row.get("raw_prediction", 0))
            conf = row.get("confidence")
            valid = bool(row.get("valid", True))
            if valid and raw_ans == 1 and conf is not None and float(conf) >= tau:
                y_pred.append(1)
            else:
                y_pred.append(0)
        p, r, f1 = calculate_metrics(y_true, y_pred, positive_label=1)
        if f1 > best_score:
            best_score = f1
            best_thresh = float(tau)
            best_p = p
            best_r = r

    warning = ""
    if len(calibration_predictions) < 30:
        warning = (
            f"Calibration set has only {len(calibration_predictions)} pairs "
            f"({n_pos} positive, {n_neg} negative); selected threshold {best_thresh} "
            "is statistically underpowered and must not be claimed as universally optimal."
        )

    return CalibrationResult(
        selected_threshold=best_thresh,
        selection_metric="f1",
        calibration_pair_count=len(calibration_predictions),
        calibration_positives=n_pos,
        calibration_negatives=n_neg,
        calibration_precision=round(best_p, 6),
        calibration_recall=round(best_r, 6),
        calibration_f1=round(max(0.0, best_score), 6),
        candidate_thresholds_evaluated=thresholds,
        protocol="held_out_calibration_split",
        statistical_warning=warning,
    )
