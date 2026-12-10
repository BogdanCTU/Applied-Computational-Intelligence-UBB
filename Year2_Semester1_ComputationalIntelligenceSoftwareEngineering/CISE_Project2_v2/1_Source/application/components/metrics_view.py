"""Reusable minimalist UI components for metrics, confusion matrices, and curves."""

from __future__ import annotations

from typing import Any, Dict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_curve


def render_metrics_summary(metrics: Dict[str, Any], title: str) -> None:
    """Render accuracy-first classification metrics in clean Streamlit columns."""
    st.subheader(title)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Accuracy", f"{metrics.get('accuracy', 0.0):.2%}")
    c2.metric("Balanced Accuracy", f"{metrics.get('balanced_accuracy', 0.0):.2%}")
    c3.metric("Clean Recall", f"{metrics.get('recall_clean', 0.0):.2%}")
    c4.metric("Bugged Recall", f"{metrics.get('recall_bugged', 0.0):.2%}")

    c5, c6, c7, c8 = st.columns(4)
    c5.metric("Clean Precision / F1", f"{metrics.get('precision_clean', 0.0):.1%} / {metrics.get('f1_clean', 0.0):.1%}")
    c6.metric("Bugged Precision / F1", f"{metrics.get('precision_bugged', 0.0):.1%} / {metrics.get('f1_bugged', 0.0):.1%}")
    roc_val = metrics.get("roc_auc")
    pr_val = metrics.get("pr_auc")
    c7.metric("Macro F1", f"{metrics.get('macro_f1', 0.0):.2%}")
    c8.metric(
        "ROC-AUC / PR-AUC",
        f"{roc_val:.3f} / {pr_val:.3f}" if (roc_val is not None and pr_val is not None) else "N/A",
    )

    target_acc = metrics.get("accuracy_target", 0.80)
    achieved = bool(metrics.get("accuracy_target_achieved", metrics.get("accuracy", 0.0) >= target_acc))
    safeguard = bool(metrics.get("class_recall_safeguard_achieved", False))
    st.caption(
        f"Threshold: {metrics.get('threshold', 0.5):.4f} | "
        f"Samples: {metrics.get('num_samples', 0)} | "
        f"Accuracy target (>= {target_acc:.0%}): {'Achieved' if achieved else 'Not achieved'} | "
        f"Per-class recall >= 70%: {'Achieved' if safeguard else 'Not achieved'}"
    )


def render_confusion_matrix_table(metrics: Dict[str, Any]) -> None:
    """Render confusion matrix as a structured table."""
    cm = metrics.get("confusion_matrix", [[0, 0], [0, 0]])
    df_cm = pd.DataFrame(
        cm,
        index=["Actual Clean (0)", "Actual Bugged (1)"],
        columns=["Predicted Clean (0)", "Predicted Bugged (1)"],
    )
    st.markdown("**Confusion Matrix**")
    st.dataframe(df_cm, width="stretch")


def render_pr_roc_figures(y_true: np.ndarray, y_probs: np.ndarray, label: str) -> None:
    """Render precision-recall and ROC curves side by side."""
    col1, col2 = st.columns(2)

    with col1:
        prec, rec, _ = precision_recall_curve(y_true, y_probs)
        ap = average_precision_score(y_true, y_probs) if len(np.unique(y_true)) >= 2 else 0.0
        fig, ax = plt.subplots(figsize=(5.0, 3.8))
        ax.plot(rec, prec, linewidth=2, color="#1f4e79", label=f"PR-AUC = {ap:.3f}")
        ax.axhline(0.80, color="#8b0000", linestyle="--", linewidth=1.1, label="0.80 Target")
        ax.set_xlim(0.0, 1.0)
        ax.set_ylim(0.0, 1.05)
        ax.set_xlabel("Recall (Bugged)")
        ax.set_ylabel("Precision (Bugged)")
        ax.set_title(f"Precision-Recall Curve ({label})")
        ax.legend(loc="best")
        ax.grid(True, alpha=0.3)
        plt.tight_layout()
        st.pyplot(fig)
        plt.close(fig)

    with col2:
        if len(np.unique(y_true)) >= 2:
            fpr, tpr, _ = roc_curve(y_true, y_probs)
            fig, ax = plt.subplots(figsize=(5.0, 3.8))
            ax.plot(fpr, tpr, linewidth=2, color="#2e5c31", label=label)
            ax.plot([0, 1], [0, 1], linestyle="--", color="gray", linewidth=1)
            ax.set_xlim(0.0, 1.0)
            ax.set_ylim(0.0, 1.05)
            ax.set_xlabel("False Positive Rate")
            ax.set_ylabel("True Positive Rate")
            ax.set_title(f"ROC Curve ({label})")
            ax.legend(loc="best")
            ax.grid(True, alpha=0.3)
            plt.tight_layout()
            st.pyplot(fig)
            plt.close(fig)
        else:
            st.info("ROC curve requires both Clean and Bugged classes in the split.")
