"""Binary classification scoring helpers (Precision, Recall, F1)."""

from __future__ import annotations

from typing import Sequence, Tuple


def calculate_metrics(
    y_true: Sequence[int],
    y_pred: Sequence[int],
    positive_label: int = 1,
) -> Tuple[float, float, float]:
    """Compute `(precision, recall, f1)` for binary labels in one pass."""
    tp = fp = fn = 0
    for yt, yp in zip(y_true, y_pred):
        if yp == positive_label:
            if yt == positive_label:
                tp += 1
            else:
                fp += 1
        elif yt == positive_label:
            fn += 1

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2.0 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    return precision, recall, f1
