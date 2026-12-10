"""Evaluation metrics, validation-only threshold selection, plots, and report generation."""

from __future__ import annotations

from datetime import datetime, timezone
from math import sqrt
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    roc_auc_score,
    roc_curve,
)

from application.config import PREDICTIONS_DIR, REPORTS_DIR, EvaluationConfig
from utilities.io_utils import write_json


def _safe_div(num: float, den: float) -> float:
    return float(num / den) if den > 0 else 0.0


def compute_wilson_ci(successes: int, total: int, z: float = 1.959964) -> Tuple[float, float]:
    """Compute Wilson 95% binomial confidence interval (low, high) safely."""
    if total <= 0:
        return (0.0, 0.0)
    p = successes / total
    z2 = z * z
    denom = 1.0 + z2 / total
    center = (p + z2 / (2.0 * total)) / denom
    margin = (z / denom) * sqrt((p * (1.0 - p) / total) + (z2 / (4.0 * total * total)))
    return (round(max(0.0, center - margin), 4), round(min(1.0, center + margin), 4))


def compute_classification_metrics(
    y_true: Sequence[int] | np.ndarray,
    y_probs: Sequence[float] | np.ndarray,
    threshold: float = 0.50,
    target_precision: float = 0.80,
    target_accuracy: float = 0.80,
    min_class_recall: float = 0.70,
) -> Dict[str, Any]:
    """Compute binary classification metrics with explicit zero-denominator protection."""
    yt = np.asarray(list(y_true), dtype=int)
    yp = np.asarray(list(y_probs), dtype=np.float64)
    if len(yt) == 0 or len(yt) != len(yp):
        raise ValueError("y_true and y_probs must be non-empty and equal length.")

    preds = (yp >= float(threshold)).astype(int)
    cm = confusion_matrix(yt, preds, labels=[0, 1])
    tn, fp, fn, tp = (int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1]))

    precision_bugged = _safe_div(tp, tp + fp)
    recall_bugged = _safe_div(tp, tp + fn)
    f1_bugged = _safe_div(2 * precision_bugged * recall_bugged, precision_bugged + recall_bugged)

    precision_clean = _safe_div(tn, tn + fn)
    recall_clean = _safe_div(tn, tn + fp)
    f1_clean = _safe_div(2 * precision_clean * recall_clean, precision_clean + recall_clean)

    macro_f1 = float(f1_score(yt, preds, labels=[0, 1], average="macro", zero_division=0))
    weighted_f1 = float(f1_score(yt, preds, labels=[0, 1], average="weighted", zero_division=0))
    acc = float(accuracy_score(yt, preds))
    bal_acc = 0.5 * (recall_clean + recall_bugged)
    min_cls_rec = min(recall_clean, recall_bugged)

    has_both_classes = len(np.unique(yt)) >= 2
    roc_auc = float(roc_auc_score(yt, yp)) if has_both_classes else None
    pr_auc = float(average_precision_score(yt, yp)) if has_both_classes else None

    return {
        "threshold": round(float(threshold), 6),
        "accuracy_target": float(target_accuracy),
        "accuracy_target_achieved": bool(acc >= target_accuracy),
        "accuracy": round(acc, 4),
        "accuracy_ci95": list(compute_wilson_ci(tp + tn, len(yt))),
        "balanced_accuracy": round(bal_acc, 4),
        "min_class_recall": round(min_cls_rec, 4),
        "class_recall_safeguard_target": float(min_class_recall),
        "class_recall_safeguard_achieved": bool(
            recall_clean >= min_class_recall and recall_bugged >= min_class_recall
        ),
        "precision_target": float(target_precision),
        "precision_target_achieved": bool(precision_bugged >= target_precision),
        "precision_bugged": round(precision_bugged, 4),
        "precision_bugged_ci95": list(compute_wilson_ci(tp, tp + fp)),
        "recall_bugged": round(recall_bugged, 4),
        "recall_bugged_ci95": list(compute_wilson_ci(tp, tp + fn)),
        "f1_bugged": round(f1_bugged, 4),
        "precision_clean": round(precision_clean, 4),
        "precision_clean_ci95": list(compute_wilson_ci(tn, tn + fn)),
        "recall_clean": round(recall_clean, 4),
        "recall_clean_ci95": list(compute_wilson_ci(tn, tn + fp)),
        "f1_clean": round(f1_clean, 4),
        "macro_f1": round(macro_f1, 4),
        "weighted_f1": round(weighted_f1, 4),
        "roc_auc": round(roc_auc, 4) if roc_auc is not None else None,
        "pr_auc": round(pr_auc, 4) if pr_auc is not None else None,
        "confusion_matrix": [[tn, fp], [fn, tp]],
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "tp": tp,
        "num_samples": int(len(yt)),
        "num_predicted_bugged": int(tp + fp),
        "num_actual_bugged": int(tp + fn),
        "num_predicted_clean": int(tn + fn),
        "num_actual_clean": int(tn + fp),
    }


def compute_repo_cluster_bootstrap_ci(
    y_true: Sequence[int] | np.ndarray,
    y_probs: Sequence[float] | np.ndarray,
    repositories: Sequence[str],
    threshold: float,
    n_bootstrap: int = 2000,
    seed: int = 42,
) -> Dict[str, List[float]]:
    """Compute repository-clustered 95% bootstrap CIs by resampling whole repositories."""
    yt = np.asarray(list(y_true), dtype=int)
    yp = np.asarray(list(y_probs), dtype=np.float64)
    repos = np.asarray([str(r).strip().lower() for r in repositories])
    if len(yt) == 0 or len(yt) != len(yp) or len(yt) != len(repos):
        return {}

    unique_repos = np.unique(repos)
    if len(unique_repos) < 2:
        return {}

    repo_to_idx = {r: np.where(repos == r)[0] for r in unique_repos}
    rng = np.random.default_rng(seed)
    keys = (
        "accuracy",
        "balanced_accuracy",
        "precision_clean",
        "recall_clean",
        "precision_bugged",
        "recall_bugged",
        "macro_f1",
        "roc_auc",
        "pr_auc",
    )
    samples: Dict[str, List[float]] = {k: [] for k in keys}
    preds_all = (yp >= float(threshold)).astype(int)

    for _ in range(int(n_bootstrap)):
        sampled_repos = rng.choice(unique_repos, size=len(unique_repos), replace=True)
        idx = np.concatenate([repo_to_idx[r] for r in sampled_repos])
        yb = yt[idx]
        pb = yp[idx]
        predb = preds_all[idx]
        if len(np.unique(yb)) < 2:
            continue
        tn = int(np.sum((yb == 0) & (predb == 0)))
        fp = int(np.sum((yb == 0) & (predb == 1)))
        fn = int(np.sum((yb == 1) & (predb == 0)))
        tp = int(np.sum((yb == 1) & (predb == 1)))
        rc = _safe_div(tn, tn + fp)
        rb = _safe_div(tp, tp + fn)
        samples["accuracy"].append(float((tp + tn) / len(yb)))
        samples["balanced_accuracy"].append(0.5 * (rc + rb))
        samples["precision_clean"].append(_safe_div(tn, tn + fn))
        samples["recall_clean"].append(rc)
        samples["precision_bugged"].append(_safe_div(tp, tp + fp))
        samples["recall_bugged"].append(rb)
        samples["macro_f1"].append(float(f1_score(yb, predb, labels=[0, 1], average="macro", zero_division=0)))
        samples["roc_auc"].append(float(roc_auc_score(yb, pb)))
        samples["pr_auc"].append(float(average_precision_score(yb, pb)))

    out: Dict[str, List[float]] = {}
    for k, vals in samples.items():
        if vals:
            lo, hi = np.percentile(vals, [2.5, 97.5])
            out[k] = [round(float(lo), 4), round(float(hi), 4)]
    return out


def select_threshold_on_validation(
    y_val: Sequence[int] | np.ndarray,
    y_val_probs: Sequence[float] | np.ndarray,
    target_accuracy: float = 0.80,
    min_class_recall: float = 0.70,
    target_precision: float = 0.80,
    min_bugged_predictions: Optional[int] = None,
    min_recall: Optional[float] = None,
    config: EvaluationConfig | None = None,
) -> Dict[str, Any]:
    """Select probability threshold strictly on validation data maximizing validation accuracy."""
    cfg = config or EvaluationConfig(
        target_accuracy=target_accuracy,
        min_class_recall=min_class_recall,
        target_precision=target_precision,
    )
    yt = np.asarray(list(y_val), dtype=int)
    yp = np.asarray(list(y_val_probs), dtype=np.float64)
    actual_bugged = int((yt == 1).sum())
    actual_clean = int((yt == 0).sum())
    min_actual = max(1, min(actual_clean, actual_bugged))

    if min_bugged_predictions is None:
        raw_min = max(
            cfg.min_class_predictions_floor,
            int(np.ceil(cfg.min_class_predictions_ratio * min_actual)),
        )
        min_preds = min(raw_min, min_actual)
    else:
        min_preds = max(1, int(min_bugged_predictions))

    eff_target_acc = float(target_accuracy if target_accuracy is not None else cfg.target_accuracy)
    eff_min_cls_rec = float(min_class_recall if min_class_recall is not None else cfg.min_class_recall)

    grid = np.linspace(0.05, 0.95, 181)
    unique_probs = np.unique(np.clip(yp, 0.01, 0.99))
    candidates = np.unique(np.concatenate([grid, unique_probs]))

    valid_candidates: List[Dict[str, Any]] = []
    for th in candidates:
        metrics = compute_classification_metrics(
            yt,
            yp,
            threshold=float(th),
            target_precision=target_precision,
            target_accuracy=eff_target_acc,
            min_class_recall=eff_min_cls_rec,
        )
        if (
            metrics["num_predicted_bugged"] >= min_preds
            and metrics["num_predicted_clean"] >= min_preds
        ):
            valid_candidates.append(metrics)

    if not valid_candidates:
        fallback_metrics = compute_classification_metrics(
            yt,
            yp,
            threshold=0.50,
            target_precision=target_precision,
            target_accuracy=eff_target_acc,
            min_class_recall=eff_min_cls_rec,
        )
        return {
            "selected_threshold": 0.50,
            "target_met_on_validation": bool(fallback_metrics["accuracy"] >= eff_target_acc),
            "class_recall_safeguard_met": bool(fallback_metrics["class_recall_safeguard_achieved"]),
            "min_bugged_predictions_enforced": min_preds,
            "min_recall_enforced": eff_min_cls_rec,
            "min_recall_satisfied": bool(fallback_metrics["class_recall_safeguard_achieved"]),
            "note": (
                "No threshold satisfied anti-triviality class prediction guards; "
                "defaulted to 0.50."
            ),
            "validation_metrics": fallback_metrics,
        }

    safeguard_and_target = [
        m
        for m in valid_candidates
        if m["accuracy"] >= eff_target_acc and m["min_class_recall"] >= eff_min_cls_rec
    ]
    pool = safeguard_and_target if safeguard_and_target else valid_candidates
    chosen = max(
        pool,
        key=lambda m: (
            m["accuracy"],
            m["balanced_accuracy"],
            m["min_class_recall"],
            m["macro_f1"],
            -abs(m["threshold"] - 0.50),
        ),
    )
    met_acc = bool(chosen["accuracy"] >= eff_target_acc)
    met_safeguard = bool(chosen["min_class_recall"] >= eff_min_cls_rec)
    return {
        "selected_threshold": float(chosen["threshold"]),
        "target_met_on_validation": met_acc,
        "class_recall_safeguard_met": met_safeguard,
        "min_bugged_predictions_enforced": min_preds,
        "min_recall_enforced": eff_min_cls_rec,
        "min_recall_satisfied": met_safeguard,
        "note": (
            f"Selected threshold {chosen['threshold']:.4f} maximizing validation accuracy="
            f"{chosen['accuracy']:.4f} (balanced_acc={chosen['balanced_accuracy']:.4f}, "
            f"Clean_Rec={chosen['recall_clean']:.4f}, Bugged_Rec={chosen['recall_bugged']:.4f})."
        ),
        "validation_metrics": chosen,
    }


def select_operating_points_on_validation(
    y_val: Sequence[int] | np.ndarray,
    y_val_probs: Sequence[float] | np.ndarray,
    oof_y: Optional[Sequence[int] | np.ndarray] = None,
    oof_probs: Optional[Sequence[float] | np.ndarray] = None,
    config: EvaluationConfig | None = None,
) -> Dict[str, Any]:
    """Select multiple validation operating points (P>=0.80, P>=0.75, P>=0.70, F0.5, F1) + PR curve."""
    cfg = config or EvaluationConfig()
    yt = np.asarray(list(y_val), dtype=int)
    yp = np.asarray(list(y_val_probs), dtype=np.float64)
    actual_bugged = int((yt == 1).sum())
    min_preds = min(
        max(cfg.min_bugged_predictions_floor, int(np.ceil(cfg.min_bugged_predictions_ratio * actual_bugged))),
        max(1, actual_bugged),
    )

    grid = np.linspace(0.05, 0.98, 187)
    unique_probs = np.unique(np.clip(yp, 0.01, 0.99))
    candidates = np.unique(np.concatenate([grid, unique_probs]))

    valid_metrics: List[Dict[str, Any]] = []
    for th in candidates:
        m = compute_classification_metrics(yt, yp, threshold=float(th), target_precision=cfg.target_precision)
        if m["num_predicted_bugged"] >= min_preds:
            p = m["precision_bugged"]
            r = m["recall_bugged"]
            m["f05_bugged"] = round(_safe_div(1.25 * p * r, 0.25 * p + r), 4)
            valid_metrics.append(m)

    if not valid_metrics:
        fallback = compute_classification_metrics(yt, yp, threshold=0.50, target_precision=cfg.target_precision)
        fallback["f05_bugged"] = 0.0
        return {
            "high_precision_080": {"threshold": 0.50, "met": False, "metrics": fallback},
            "high_precision_075": {"threshold": 0.50, "met": False, "metrics": fallback},
            "balanced_recall_p70": {"threshold": 0.50, "met": False, "metrics": fallback},
            "f05_optimal": {"threshold": 0.50, "met": False, "metrics": fallback},
            "f1_optimal": {"threshold": 0.50, "met": False, "metrics": fallback},
            "pr_curve_table": [],
        }

    def _pick_at_prec(target_p: float, enforce_min_rec: bool = False) -> Dict[str, Any]:
        pool = (
            [m for m in valid_metrics if m["recall_bugged"] >= cfg.min_recall]
            if enforce_min_rec
            else valid_metrics
        )
        if not pool:
            pool = valid_metrics
        hits = [m for m in pool if m["precision_bugged"] >= target_p]
        if hits:
            best = max(hits, key=lambda m: (m["recall_bugged"], m["f1_bugged"], m["precision_bugged"]))
            met = True
        else:
            best = max(pool, key=lambda m: (m["precision_bugged"], m["f1_bugged"], m["recall_bugged"]))
            met = False
        res: Dict[str, Any] = {"threshold": float(best["threshold"]), "met": met, "metrics": best}
        if oof_y is not None and oof_probs is not None and len(oof_y) > 0:
            oof_m = compute_classification_metrics(oof_y, oof_probs, threshold=float(best["threshold"]), target_precision=target_p)
            res["oof_metrics_at_threshold"] = oof_m
        return res

    def _pick_beta(score_key: str, min_prec: float) -> Dict[str, Any]:
        hits = [m for m in valid_metrics if m["precision_bugged"] >= min_prec]
        pool = hits if hits else valid_metrics
        best = max(pool, key=lambda m: (m[score_key], m["precision_bugged"], m["recall_bugged"]))
        res: Dict[str, Any] = {"threshold": float(best["threshold"]), "met": bool(hits), "metrics": best}
        if oof_y is not None and oof_probs is not None and len(oof_y) > 0:
            oof_m = compute_classification_metrics(oof_y, oof_probs, threshold=float(best["threshold"]), target_precision=min_prec)
            res["oof_metrics_at_threshold"] = oof_m
        return res

    # Sampled PR curve summary across recall quantiles (for reporting)
    p_arr, r_arr, t_arr = precision_recall_curve(yt, yp)
    pr_table: List[Dict[str, float]] = []
    for target_r in (0.10, 0.15, 0.20, 0.25, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80):
        idx_candidates = [i for i, rv in enumerate(r_arr[:-1]) if rv >= target_r]
        if idx_candidates:
            best_i = max(idx_candidates, key=lambda i: p_arr[i])
            pr_table.append(
                {
                    "recall_floor": float(target_r),
                    "precision": round(float(p_arr[best_i]), 4),
                    "recall": round(float(r_arr[best_i]), 4),
                    "threshold": round(float(t_arr[best_i]), 4),
                }
            )

    return {
        "high_precision_080": _pick_at_prec(0.80, enforce_min_rec=True),
        "high_precision_075": _pick_at_prec(0.75, enforce_min_rec=False),
        "balanced_recall_p70": _pick_at_prec(0.70, enforce_min_rec=False),
        "f05_optimal": _pick_beta("f05_bugged", min_prec=0.65),
        "f1_optimal": _pick_beta("f1_bugged", min_prec=0.60),
        "pr_curve_table": pr_table,
    }


def compute_subgroup_metrics(
    df: pd.DataFrame,
    y_probs: np.ndarray,
    threshold: float,
    target_precision: float,
    group_col: str,
) -> Dict[str, Any]:
    """Evaluate metrics sliced by sample_type or source."""
    if group_col not in df.columns:
        return {}
    results: Dict[str, Any] = {}
    for val, sub_df in df.groupby(group_col, sort=True):
        idx = sub_df.index.to_numpy()
        sub_y = sub_df["label"].to_numpy(dtype=int)
        sub_p = y_probs[idx]
        results[str(val)] = compute_classification_metrics(
            sub_y, sub_p, threshold=threshold, target_precision=target_precision
        )
    return results


def plot_confusion_matrix(
    metrics: Dict[str, Any],
    model_name: str,
    output_path: Path,
) -> Path:
    """Save annotated confusion matrix heatmap PNG."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cm = np.asarray(metrics["confusion_matrix"], dtype=int)
    fig, ax = plt.subplots(figsize=(5.5, 4.5))
    sns.heatmap(
        cm,
        annot=True,
        fmt="d",
        cmap="Blues",
        xticklabels=["Pred Clean (0)", "Pred Bugged (1)"],
        yticklabels=["Actual Clean (0)", "Actual Bugged (1)"],
        ax=ax,
    )
    ax.set_title(
        f"Confusion Matrix — {model_name}\n"
        f"(th={metrics['threshold']:.3f}, Acc={metrics['accuracy']:.3f}, "
        f"BalAcc={metrics.get('balanced_accuracy', 0.0):.3f})"
    )
    plt.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
    return output_path


def plot_pr_curve(
    y_true: np.ndarray,
    curves: Dict[str, np.ndarray],
    output_path: Path,
    target_precision: float = 0.80,
) -> Path:
    """Plot Precision-Recall curves for all evaluated models."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(7.0, 5.0))
    for name, probs in curves.items():
        prec, rec, _ = precision_recall_curve(y_true, probs)
        ap = average_precision_score(y_true, probs) if len(np.unique(y_true)) >= 2 else 0.0
        ax.plot(rec, prec, linewidth=2, label=f"{name} (PR-AUC={ap:.3f})")
    ax.axhline(
        target_precision,
        color="#c62828",
        linestyle="--",
        linewidth=1.3,
        label=f"Target Precision ({target_precision:.2f})",
    )
    ax.set_xlim(0.0, 1.0)
    ax.set_ylim(0.0, 1.05)
    ax.set_xlabel("Recall (Bugged)")
    ax.set_ylabel("Precision (Bugged)")
    ax.set_title("Held-Out Test Precision-Recall Curves")
    ax.legend(loc="best")
    ax.grid(True, alpha=0.3)
    plt.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
    return output_path


def plot_roc_curve(
    y_true: np.ndarray,
    curves: Dict[str, np.ndarray],
    output_path: Path,
) -> Optional[Path]:
    """Plot ROC curves if both classes are present."""
    if len(np.unique(y_true)) < 2:
        return None
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(7.0, 5.0))
    for name, probs in curves.items():
        fpr, tpr, _ = roc_curve(y_true, probs)
        auc = roc_auc_score(y_true, probs)
        ax.plot(fpr, tpr, linewidth=2, label=f"{name} (ROC-AUC={auc:.3f})")
    ax.plot([0, 1], [0, 1], linestyle="--", color="gray", linewidth=1)
    ax.set_xlim(0.0, 1.0)
    ax.set_ylim(0.0, 1.05)
    ax.set_xlabel("False Positive Rate")
    ax.set_ylabel("True Positive Rate")
    ax.set_title("Held-Out Test ROC Curves")
    ax.legend(loc="best")
    ax.grid(True, alpha=0.3)
    plt.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
    return output_path


def plot_model_comparison(
    model_results: Dict[str, Dict[str, Any]],
    output_path: Path,
    target_accuracy: float = 0.80,
    target_precision: float = 0.80,
) -> Path:
    """Create bar chart comparing Accuracy, Balanced Accuracy, Macro F1, and ROC-AUC across models."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, res in model_results.items():
        m = res["test_metrics"]
        for metric_key, label in (
            ("accuracy", "Accuracy"),
            ("balanced_accuracy", "Balanced Acc"),
            ("macro_f1", "Macro F1"),
            ("recall_clean", "Clean Recall"),
            ("recall_bugged", "Bugged Recall"),
        ):
            rows.append({"Model": name, "Metric": label, "Score": m.get(metric_key, 0.0)})

    comp_df = pd.DataFrame(rows)
    fig, ax = plt.subplots(figsize=(9.5, 5.2))
    sns.barplot(data=comp_df, x="Model", y="Score", hue="Metric", ax=ax)
    eff_target = target_accuracy if target_accuracy is not None else target_precision
    ax.axhline(eff_target, color="#c62828", linestyle="--", linewidth=1.2, label=f"{eff_target:.2f} Target")
    ax.set_ylim(0.0, 1.05)
    ax.set_title("Held-Out Test Model Comparison (Accuracy & Balanced Performance)")
    ax.legend(loc="upper right", ncol=2)
    plt.xticks(rotation=15, ha="right")
    plt.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
    return output_path


def save_predictions_csv(
    test_df: pd.DataFrame,
    y_probs: np.ndarray,
    threshold: float,
    model_name: str,
    output_path: Path,
) -> Path:
    """Save per-sample held-out test predictions to CSV."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    preds = (y_probs >= threshold).astype(int)
    out_df = pd.DataFrame(
        {
            "sample_id": test_df["sample_id"],
            "source": test_df["source"],
            "repository": test_df["repository"],
            "sample_type": test_df["sample_type"],
            "bug_category": test_df["bug_category"],
            "actual_label": test_df["label"].astype(int),
            "predicted_label": preds,
            "predicted_class": ["Bugged" if p == 1 else "Clean" for p in preds],
            "bugged_probability": np.round(y_probs, 6),
            "clean_probability": np.round(1.0 - y_probs, 6),
            "threshold": threshold,
            "model_name": model_name,
        }
    )
    out_df.to_csv(output_path, index=False)
    return output_path


def _build_recommendations(best_name: str, test_metrics: Dict[str, Any]) -> List[str]:
    if test_metrics.get("accuracy_target_achieved"):
        return [
            f"Selected model '{best_name}' achieved {test_metrics['accuracy']:.2%} accuracy "
            f"(balanced accuracy {test_metrics.get('balanced_accuracy', 0.0):.2%}) on the held-out test set (>= 80.00% target).",
            f"At frozen validation threshold {test_metrics['threshold']:.4f}, Clean recall is "
            f"{test_metrics['recall_clean']:.2%} and Bugged recall is {test_metrics['recall_bugged']:.2%}.",
            "Pair probabilistic classification with static analysis (e.g., Roslyn/Infer#) when reviewing critical production changes.",
        ]

    return [
        f"Best model '{best_name}' reached {test_metrics['accuracy']:.2%} accuracy "
        f"(balanced accuracy {test_metrics.get('balanced_accuracy', 0.0):.2%}) on the held-out test set, below the 80.00% target.",
        "Collect larger compilable multi-file C# bug/fix solutions so Roslyn semantic and inter-procedural features resolve across full project graphs.",
        "Explore structural graph/AST-diff models that contrast before/after code edits directly without twin-boilerplate dilution.",
    ]


def write_evaluation_reports(
    model_results: Dict[str, Dict[str, Any]],
    best_model_name: str,
    reports_dir: Path = REPORTS_DIR,
    target_accuracy: float = 0.80,
    target_precision: float = 0.80,
    dataset_summary: Optional[Dict[str, Any]] = None,
) -> Dict[str, Path]:
    """Generate JSON and readable Markdown evaluation reports."""
    reports_dir.mkdir(parents=True, exist_ok=True)
    best_test = model_results[best_model_name]["test_metrics"]
    recommendations = _build_recommendations(best_model_name, best_test)

    report_payload: Dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "best_model_selected_on_validation": best_model_name,
        "accuracy_target": target_accuracy,
        "best_model_test_accuracy": best_test["accuracy"],
        "accuracy_target_achieved_on_test": best_test.get("accuracy_target_achieved", False),
        "precision_target": target_precision,
        "best_model_test_precision_bugged": best_test["precision_bugged"],
        "precision_target_achieved_on_test": best_test["precision_target_achieved"],
        "dataset_summary": dataset_summary or {},
        "models": model_results,
        "recommendations": recommendations,
    }

    json_path = reports_dir / "evaluation_report.json"
    write_json(json_path, report_payload)

    cluster_acc_ci = (best_test.get("cluster_bootstrap_ci95") or {}).get("accuracy")
    cluster_str = f", Repo-Cluster 95% CI: `{cluster_acc_ci}`" if cluster_acc_ci else ""
    lines: List[str] = [
        "# Held-Out Test Evaluation Report",
        "",
        f"- **Best Model (Selected Strictly on Validation Data)**: `{best_model_name}`",
        f"- **Primary Objective**: Classification Accuracy >= `{target_accuracy:.2f}` (secondary safeguard: >= 70% recall per class)",
        f"- **Held-Out Test Accuracy**: `{best_test['accuracy']:.4f}` "
        f"(95% Wilson CI: `{best_test.get('accuracy_ci95', [0.0, 0.0])}`{cluster_str})",
        f"- **Balanced Accuracy**: `{best_test.get('balanced_accuracy', 0.0):.4f}`",
        f"- **Accuracy Target Achieved on Held-Out Test Set**: **{'YES' if best_test.get('accuracy_target_achieved') else 'NO'}**",
        f"- **Class Recall Safeguard (>= 0.70 Clean & Bugged)**: **{'YES' if best_test.get('class_recall_safeguard_achieved') else 'NO'}** "
        f"(Clean Rec: `{best_test['recall_clean']:.4f}`, Bugged Rec: `{best_test['recall_bugged']:.4f}`)",
        f"- **Selected Decision Threshold**: `{best_test['threshold']:.4f}`",
        f"- **Held-Out Test Samples**: `{best_test['num_samples']}` "
        f"(Actual Clean: `{best_test.get('num_actual_clean', 0)}`, Actual Bugged: `{best_test['num_actual_bugged']}`"
        + (
            f", Test Repositories: `{best_test['test_repositories']}`"
            if "test_repositories" in best_test
            else ""
        )
        + ")",
        "",
        "## Model Comparison (Held-Out Test Set)",
        "",
        "| Model | Threshold | Accuracy | Bal Acc | Prec (Clean) | Rec (Clean) | F1 (Clean) | Prec (Bugged) | Rec (Bugged) | F1 (Bugged) | Macro F1 | ROC-AUC | PR-AUC |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]

    for name, res in model_results.items():
        m = res["test_metrics"]
        roc_s = f"{m['roc_auc']:.4f}" if m["roc_auc"] is not None else "N/A"
        pr_s = f"{m['pr_auc']:.4f}" if m["pr_auc"] is not None else "N/A"
        lines.append(
            f"| `{name}` | {m['threshold']:.4f} | {m['accuracy']:.4f} | {m.get('balanced_accuracy', 0.0):.4f} | "
            f"{m['precision_clean']:.4f} | {m['recall_clean']:.4f} | {m['f1_clean']:.4f} | "
            f"{m['precision_bugged']:.4f} | {m['recall_bugged']:.4f} | {m['f1_bugged']:.4f} | "
            f"{m['macro_f1']:.4f} | {roc_s} | {pr_s} |"
        )

    lines.extend(
        [
            "",
            f"## Best Model Confusion Matrix (`{best_model_name}`)",
            "",
            "| | Predicted Clean (0) | Predicted Bugged (1) |",
            "|---|---:|---:|",
            f"| **Actual Clean (0)** | {best_test['tn']} | {best_test['fp']} |",
            f"| **Actual Bugged (1)** | {best_test['fn']} | {best_test['tp']} |",
            "",
            "## Recommendations",
            "",
        ]
    )
    for rec in recommendations:
        lines.append(f"- {rec}")

    md_path = reports_dir / "evaluation_report.md"
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"json": json_path, "markdown": md_path}
