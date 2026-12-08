"""View C — Evaluation: Held-out test evaluation using frozen validation thresholds."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import streamlit as st

from application.components.metrics_view import (
    render_confusion_matrix_table,
    render_metrics_summary,
    render_pr_roc_figures,
)
from application.config import REPORTS_DIR, get_dataset_paths
from application.inference import BugDetectionInferenceEngine
from application.ui_state import (
    get_available_dataset_versions,
    get_registered_models_cached,
    load_split_dataframe_cached,
)
from models.evaluator import compute_classification_metrics
from models.experiment_manager import ExperimentManager, ModelRegistry, resolve_portable_path


def render_evaluate_view(models_list: List[Dict[str, Any]] | None = None) -> None:
    st.header("Evaluate Model")

    available_models = [
        m
        for m in (models_list if models_list is not None else get_registered_models_cached())
        if m.get("artifact_status") == "Available"
    ]
    available_datasets = get_available_dataset_versions()

    if not available_models:
        st.error("No trained local models available for evaluation.")
        return
    if not available_datasets:
        st.error("No dataset splits available under 2_Dataset/.")
        return

    c1, c2 = st.columns(2)
    with c1:
        model_ids = [m["model_id"] for m in available_models]
        chosen_model_id = st.selectbox("Trained Model", options=model_ids, key="eval_model_select")
        chosen_meta = next(m for m in available_models if m["model_id"] == chosen_model_id)
    with c2:
        default_ds = chosen_meta.get("dataset_version", available_datasets[0])
        ds_idx = available_datasets.index(default_ds) if default_ds in available_datasets else 0
        chosen_dataset = st.selectbox("Test Split Dataset Version", options=available_datasets, index=ds_idx, key="eval_ds_select")

    frozen_th = float(chosen_meta.get("selected_threshold", 0.50))
    st.caption(
        f"Frozen validation threshold: {frozen_th:.4f} (threshold tuning on test split is disabled)."
    )

    val_metrics = chosen_meta.get("validation_metrics") or {}
    if val_metrics:
        render_metrics_summary(val_metrics, title=f"Validation Metrics ({chosen_meta.get('dataset_version', 'unknown')})")

    if st.button("Run Held-Out Test Evaluation", type="primary", key="run_eval_btn"):
        try:
            test_df = load_split_dataframe_cached(chosen_dataset, "test")
            model_dir = resolve_portable_path(chosen_meta["artifact_path"])
            engine = BugDetectionInferenceEngine(model_dir=model_dir, device="auto")
            test_codes = test_df["code"].astype(str).tolist()
            y_test = test_df["label"].to_numpy(dtype=int)

            # Score using the underlying loaded model directly with frozen threshold
            probs = engine.model.predict_proba(test_codes)
            test_metrics = compute_classification_metrics(
                y_test,
                probs,
                threshold=frozen_th,
                target_precision=0.80,
            )

            # Persist test evaluation into registry/experiments if matching dataset
            reg = ModelRegistry()
            reg.update_test_evaluation(chosen_model_id, test_metrics, chosen_dataset)
            if chosen_meta.get("experiment_id"):
                ExperimentManager().update_test_evaluation(
                    chosen_meta["experiment_id"], test_metrics, chosen_dataset
                )

            st.session_state["last_eval_result"] = {
                "model_id": chosen_model_id,
                "dataset_version": chosen_dataset,
                "test_metrics": test_metrics,
                "y_test": y_test,
                "y_probs": probs,
            }
        except Exception as exc:
            st.error(f"Evaluation failed: {exc}")

    eval_res = st.session_state.get("last_eval_result")
    if eval_res and eval_res["model_id"] == chosen_model_id and eval_res["dataset_version"] == chosen_dataset:
        tm = eval_res["test_metrics"]
        st.divider()
        render_metrics_summary(tm, title=f"Held-Out Test Metrics ({chosen_dataset})")
        render_confusion_matrix_table(tm)
        render_pr_roc_figures(eval_res["y_test"], eval_res["y_probs"], label=chosen_model_id)

    st.divider()
    st.subheader("Generated Reports")
    report_candidates = [
        ("Evaluation Report (Markdown)", REPORTS_DIR / "evaluation_report.md"),
        ("Evaluation Report (JSON)", REPORTS_DIR / "evaluation_report.json"),
        ("Dataset Audit Report (Markdown)", REPORTS_DIR / "dataset_audit" / "dataset_audit.md"),
        ("Error Analysis Report (Markdown)", REPORTS_DIR / "error_analysis" / "error_analysis_report.md"),
    ]
    for label, path in report_candidates:
        if path.exists():
            st.download_button(
                label=f"Download {label}",
                data=path.read_text(encoding="utf-8", errors="replace"),
                file_name=path.name,
                key=f"dl_{path.name}",
            )
