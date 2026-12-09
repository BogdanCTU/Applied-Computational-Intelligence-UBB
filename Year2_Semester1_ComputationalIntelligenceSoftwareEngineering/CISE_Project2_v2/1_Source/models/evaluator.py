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

    has_both_classes = len(np.unique(yt)) >= 2
    roc_auc = float(roc_auc_score(yt, yp)) if has_both_classes else None
    pr_auc = float(average_precision_score(yt, yp)) if has_both_classes else None

    return {
        "threshold": round(float(threshold), 6),
        "precision_target": float(target_precision),
        "precision_target_achieved": bool(precision_bugged >= target_precision),
        "accuracy": round(acc, 4),
        "precision_bugged": round(precision_bugged, 4),
        "precision_bugged_ci95": list(compute_wilson_ci(tp, tp + fp)),
        "recall_bugged": round(recall_bugged, 4),
        "recall_bugged_ci95": list(compute_wilson_ci(tp, tp + fn)),
        "f1_bugged": round(f1_bugged, 4),
        "precision_clean": round(precision_clean, 4),
        "recall_clean": round(recall_clean, 4),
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
    }


def select_threshold_on_validation(
    y_val: Sequence[int] | np.ndarray,
    y_val_probs: Sequence[float] | np.ndarray,
    target_precision: float = 0.80,
    min_bugged_predictions: Optional[int] = None,
    min_recall: Optional[float] = None,
    config: EvaluationConfig | None = None,
) -> Dict[str, Any]:
    """Select probability threshold strictly on validation data with precision & recall guards."""
    cfg = config or EvaluationConfig(target_precision=target_precision)
    yt = np.asarray(list(y_val), dtype=int)
    yp = np.asarray(list(y_val_probs), dtype=np.float64)
    actual_bugged = int((yt == 1).sum())
    eff_min_recall = float(min_recall if min_recall is not None else cfg.min_recall)

    if min_bugged_predictions is None:
        raw_min = max(
            cfg.min_bugged_predictions_floor,
            int(np.ceil(cfg.min_bugged_predictions_ratio * actual_bugged)),
        )
        # Cap for small synthetic/unit-test sets so constraint remains feasible
        min_preds = min(raw_min, max(1, actual_bugged))
    else:
        min_preds = max(1, int(min_bugged_predictions))

    grid = np.linspace(0.05, 0.98, 187)
    unique_probs = np.unique(np.clip(yp, 0.01, 0.99))
    candidates = np.unique(np.concatenate([grid, unique_probs]))

    valid_candidates: List[Dict[str, Any]] = []
    for th in candidates:
        metrics = compute_classification_metrics(
            yt, yp, threshold=float(th), target_precision=target_precision
        )
        if metrics["num_predicted_bugged"] >= min_preds:
            valid_candidates.append(metrics)

    if not valid_candidates:
        fallback_metrics = compute_classification_metrics(
            yt, yp, threshold=0.50, target_precision=target_precision
        )
        return {
            "selected_threshold": 0.50,
            "target_met_on_validation": False,
            "min_bugged_predictions_enforced": min_preds,
            "min_recall_enforced": eff_min_recall,
            "min_recall_satisfied": bool(fallback_metrics["recall_bugged"] >= eff_min_recall),
            "note": (
                "No threshold satisfied min_bugged_predictions constraint; "
                "defaulted to 0.50."
            ),
            "validation_metrics": fallback_metrics,
        }

    recall_candidates = [
        m for m in valid_candidates if m["recall_bugged"] >= eff_min_recall
    ]
    min_recall_satisfied = len(recall_candidates) > 0
    pool = recall_candidates if min_recall_satisfied else valid_candidates

    meeting_target = [
        m for m in pool if m["precision_bugged"] >= target_precision
    ]

    if meeting_target:
        chosen = max(
            meeting_target,
            key=lambda m: (
                m["recall_bugged"],
                m["f1_bugged"],
                m["precision_bugged"],
                -abs(m["threshold"] - 0.50),
            ),
        )
        return {
            "selected_threshold": float(chosen["threshold"]),
            "target_met_on_validation": True,
            "min_bugged_predictions_enforced": min_preds,
            "min_recall_enforced": eff_min_recall,
            "min_recall_satisfied": min_recall_satisfied,
            "note": (
                f"Selected threshold {chosen['threshold']:.4f} achieving "
                f"validation Bugged precision={chosen['precision_bugged']:.4f} "
                f"(>= {target_precision:.2f}) with recall={chosen['recall_bugged']:.4f}."
            ),
            "validation_metrics": chosen,
        }

    chosen = max(
        pool,
        key=lambda m: (
            m["precision_bugged"],
            m["f1_bugged"],
            m["recall_bugged"],
            -abs(m["threshold"] - 0.50),
        ),
    )
    recall_note = "" if min_recall_satisfied else f" (fell back below min_recall={eff_min_recall:.2f})"
    return {
        "selected_threshold": float(chosen["threshold"]),
        "target_met_on_validation": False,
        "min_bugged_predictions_enforced": min_preds,
        "min_recall_enforced": eff_min_recall,
        "min_recall_satisfied": min_recall_satisfied,
        "note": (
            f"No validation threshold met Bugged precision >= {target_precision:.2f} "
            f"with >= {min_preds} Bugged predictions and recall >= {eff_min_recall:.2f}{recall_note}. "
            f"Selected highest-precision valid threshold {chosen['threshold']:.4f} "
            f"(val precision={chosen['precision_bugged']:.4f}, val recall={chosen['recall_bugged']:.4f})."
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
        f"(th={metrics['threshold']:.3f}, Prec_Bug={metrics['precision_bugged']:.3f}, "
        f"Rec_Bug={metrics['recall_bugged']:.3f})"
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
    target_precision: float = 0.80,
) -> Path:
    """Create bar chart comparing Precision, Recall, F1 (Bugged) and Macro F1 across models."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, res in model_results.items():
        m = res["test_metrics"]
        for metric_key, label in (
            ("precision_bugged", "Bugged Precision"),
            ("recall_bugged", "Bugged Recall"),
            ("f1_bugged", "Bugged F1"),
            ("macro_f1", "Macro F1"),
        ):
            rows.append({"Model": name, "Metric": label, "Score": m[metric_key]})

    comp_df = pd.DataFrame(rows)
    fig, ax = plt.subplots(figsize=(9.0, 5.0))
    sns.barplot(data=comp_df, x="Model", y="Score", hue="Metric", ax=ax)
    ax.axhline(target_precision, color="#c62828", linestyle="--", linewidth=1.2, label="0.80 Target")
    ax.set_ylim(0.0, 1.05)
    ax.set_title("Held-Out Test Model Comparison")
    ax.legend(loc="upper right", ncol=2)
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
    if test_metrics["precision_target_achieved"]:
        return [
            f"Selected model '{best_name}' achieved {test_metrics['precision_bugged']:.2%} "
            f"Bugged precision on the held-out test set (>= 80.00% target).",
            f"Recall on Bugged samples at threshold {test_metrics['threshold']:.4f} is "
            f"{test_metrics['recall_bugged']:.2%} ({test_metrics['num_predicted_bugged']} predicted Bugged "
            f"vs {test_metrics['num_actual_bugged']} actual Bugged).",
            "For production deployment, calibrate threshold periodically on fresh domain repositories "
            "and pair statistical classification with deterministic static analyzers (e.g. Roslyn/Infer#).",
        ]

    recs = [
        f"Best model '{best_name}' reached {test_metrics['precision_bugged']:.2%} Bugged precision "
        f"on the held-out test set, short of the 80.00% target.",
        "Collect additional high-confidence C# method/class bug-fix pairs from more diverse repositories "
        "to reduce domain shift across unseen repositories.",
        "Apply stricter commit-diff localization (line/statement-level context) so Clean and Bugged versions "
        "in long classes do not share overwhelming identical boilerplate.",
        "Consider larger C#-pretrained encoder checkpoints or focal/hard-negative training on near-miss clean diffs.",
    ]
    return recs


def write_evaluation_reports(
    model_results: Dict[str, Dict[str, Any]],
    best_model_name: str,
    reports_dir: Path = REPORTS_DIR,
    target_precision: float = 0.80,
) -> Dict[str, Path]:
    """Generate JSON and readable Markdown evaluation reports."""
    reports_dir.mkdir(parents=True, exist_ok=True)
    best_test = model_results[best_model_name]["test_metrics"]
    recommendations = _build_recommendations(best_model_name, best_test)

    report_payload: Dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "best_model_selected_on_validation": best_model_name,
        "precision_target": target_precision,
        "best_model_test_precision_bugged": best_test["precision_bugged"],
        "precision_target_achieved_on_test": best_test["precision_target_achieved"],
        "models": model_results,
        "recommendations": recommendations,
    }

    json_path = reports_dir / "evaluation_report.json"
    write_json(json_path, report_payload)

    lines: List[str] = [
        "# Held-Out Test Evaluation Report",
        "",
        f"- **Best Model (Selected Strictly on Validation Data)**: `{best_model_name}`",
        f"- **Primary Objective**: `Bugged` Precision >= `{target_precision:.2f}`",
        f"- **Held-Out Test `Bugged` Precision**: `{best_test['precision_bugged']:.4f}` "
        f"(95% Wilson CI: `{best_test.get('precision_bugged_ci95', [0.0, 0.0])}`)",
        f"- **Target Achieved on Held-Out Test Set**: **{'YES' if best_test['precision_target_achieved'] else 'NO'}**",
        f"- **Held-Out Test Samples**: `{best_test['num_samples']}` "
        f"(Actual Bugged: `{best_test['num_actual_bugged']}`, Predicted Bugged: `{best_test['num_predicted_bugged']}`)",
        "",
        "## Model Comparison (Held-Out Test Set)",
        "",
        "| Model | Threshold | Accuracy | Prec (Bugged) | Rec (Bugged) | F1 (Bugged) | Prec (Clean) | Rec (Clean) | Macro F1 | Weighted F1 | ROC-AUC | PR-AUC | Pred Bugged |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]

    for name, res in model_results.items():
        m = res["test_metrics"]
        roc_s = f"{m['roc_auc']:.4f}" if m["roc_auc"] is not None else "N/A"
        pr_s = f"{m['pr_auc']:.4f}" if m["pr_auc"] is not None else "N/A"
        lines.append(
            f"| `{name}` | {m['threshold']:.4f} | {m['accuracy']:.4f} | {m['precision_bugged']:.4f} | "
            f"{m['recall_bugged']:.4f} | {m['f1_bugged']:.4f} | {m['precision_clean']:.4f} | "
            f"{m['recall_clean']:.4f} | {m['macro_f1']:.4f} | {m['weighted_f1']:.4f} | "
            f"{roc_s} | {pr_s} | {m['num_predicted_bugged']} |"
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
