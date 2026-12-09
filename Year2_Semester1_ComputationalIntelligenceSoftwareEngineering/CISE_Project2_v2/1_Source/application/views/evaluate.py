"""View C — Evaluation: Held-out test evaluation using frozen validation thresholds."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import streamlit as st

from application.components.metrics_view import (
    render_confusion_matrix_table,
    render_metrics_summary,
    render_pr_roc_figures,
)
from application.config import REPORTS_DIR
from application.ui_state import (
    get_available_dataset_versions,
    get_registered_models_cached,
    load_cached_inference_engine,
    load_split_dataframe_cached,
)
from dataset.preprocessors.context_resolver import build_context_list_for_dataframe
from models.evaluator import compute_classification_metrics
from models.experiment_manager import ExperimentManager, ModelRegistry, resolve_portable_path
from models.improved_models import CONTEXT_FEATURE_PROFILES, ImprovedBugClassifier


def _resolve_saved_report_dir(model_id: str, dataset_version: str) -> Path:
    """Resolve the report directory containing saved artifacts for a model/dataset."""
    if "__v3_expanded__v4_" in model_id and dataset_version == "v3_expanded" and (REPORTS_DIR / "v4_context_v3_expanded").exists():
        return REPORTS_DIR / "v4_context_v3_expanded"
    if "__v3_expanded__v4_" in model_id and dataset_version == "v2_audited" and (REPORTS_DIR / "v4_context_v2_audited").exists():
        return REPORTS_DIR / "v4_context_v2_audited"
    if "__v2_audited__v4_" in model_id and dataset_version == "v2_audited" and (REPORTS_DIR / "v4_v2_audited_context_ablation").exists():
        return REPORTS_DIR / "v4_v2_audited_context_ablation"
    if dataset_version == "v3_expanded" and (REPORTS_DIR / "v3_expanded").exists():
        return REPORTS_DIR / "v3_expanded"
    if dataset_version == "v2_audited" and (REPORTS_DIR / "v2_audited").exists():
        return REPORTS_DIR / "v2_audited"
    if "__v1_original__v2_ast" in model_id and (REPORTS_DIR / "v1_original_v2_ast").exists():
        return REPORTS_DIR / "v1_original_v2_ast"
    return REPORTS_DIR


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
        chosen_dataset = st.selectbox(
            "Test Split Dataset Version",
            options=available_datasets,
            index=ds_idx,
            key="eval_ds_select",
        )

    frozen_th = float(chosen_meta.get("selected_threshold", 0.50))
    st.caption(
        f"Frozen validation threshold: {frozen_th:.4f} (threshold tuning on held-out test data is disabled)."
    )

    val_metrics = chosen_meta.get("validation_metrics") or {}
    if val_metrics:
        render_metrics_summary(
            val_metrics,
            title=f"Validation Metrics (Validation Split - {chosen_meta.get('dataset_version', 'unknown')})",
        )

    saved_test_metrics = chosen_meta.get("test_metrics") or {}
    if saved_test_metrics:
        st.divider()
        eval_status = chosen_meta.get("test_evaluation_status", "saved")
        render_metrics_summary(
            saved_test_metrics,
            title=f"Saved Held-Out Test Metrics ({eval_status})",
        )
        render_confusion_matrix_table(saved_test_metrics)

    saved_report_dir = _resolve_saved_report_dir(
        chosen_model_id,
        str(chosen_dataset),
    )
    cm_img = saved_report_dir / f"confusion_matrix_{chosen_model_id}.png"
    pr_img = saved_report_dir / "pr_curve_comparison.png"
    roc_img = saved_report_dir / "roc_curve_comparison.png"
    if any(p.exists() for p in (cm_img, pr_img, roc_img)):
        with st.expander("Saved Evaluation Charts"):
            if cm_img.exists():
                st.image(str(cm_img), caption=f"Confusion Matrix ({chosen_model_id})")
            ch1, ch2 = st.columns(2)
            if pr_img.exists():
                ch1.image(str(pr_img), caption="Precision-Recall Comparison")
            if roc_img.exists():
                ch2.image(str(roc_img), caption="ROC Curve Comparison")

    st.divider()
    if st.button("Run Held-Out Test Evaluation", type="primary", key="run_eval_btn"):
        try:
            with st.spinner("Evaluating model on held-out test split..."):
                test_df = load_split_dataframe_cached(chosen_dataset, "test")
                model_dir = resolve_portable_path(chosen_meta["artifact_path"])
                engine = load_cached_inference_engine(str(model_dir), device="auto")
                test_codes = test_df["code"].astype(str).tolist()
                y_test = test_df["label"].to_numpy(dtype=int)

                if (
                    isinstance(engine.model, ImprovedBugClassifier)
                    and engine.model.feature_profile in CONTEXT_FEATURE_PROFILES
                ):
                    test_contexts, _ = build_context_list_for_dataframe(test_df)
                    probs = engine.model.predict_proba(test_codes, contexts=test_contexts)
                else:
                    probs = engine.model.predict_proba(test_codes)
                test_metrics = compute_classification_metrics(
                    y_test,
                    probs,
                    threshold=frozen_th,
                    target_precision=0.80,
                )

                # Preserve existing saved held-out test records; only populate if missing
                if not chosen_meta.get("test_metrics"):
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
    eval_md = saved_report_dir / "evaluation_report.md"
    eval_json = saved_report_dir / "evaluation_report.json"
    if not eval_md.exists():
        eval_md = REPORTS_DIR / "evaluation_report.md"
    if not eval_json.exists():
        eval_json = REPORTS_DIR / "evaluation_report.json"

    report_candidates = [
        ("Evaluation Report (Markdown)", eval_md),
        ("Evaluation Report (JSON)", eval_json),
        ("Dataset Audit Report (Markdown)", REPORTS_DIR / "dataset_audit" / "dataset_audit.md"),
        ("Error Analysis Report (Markdown)", REPORTS_DIR / "error_analysis" / "error_analysis_report.md"),
    ]
    for idx, (label, path) in enumerate(report_candidates):
        if path.exists():
            st.download_button(
                label=f"Download {label}",
                data=path.read_text(encoding="utf-8", errors="replace"),
                file_name=path.name,
                key=f"dl_{idx}_{path.name}",
            )
