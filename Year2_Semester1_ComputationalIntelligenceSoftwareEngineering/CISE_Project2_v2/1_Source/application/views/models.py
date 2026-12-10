"""View E — Models: Read-only model registry viewer and active Classify model selector."""

from __future__ import annotations

from typing import Any, Dict, List

import pandas as pd
import streamlit as st

from application.ui_state import get_registered_models_cached


def render_models_view(models_list: List[Dict[str, Any]] | None = None) -> None:
    st.header("Registered Models")

    models = models_list if models_list is not None else get_registered_models_cached()
    if not models:
        st.warning("No models registered in 4_Build/models/model_registry.json yet.")
        return

    best_entry = next((m for m in models if m.get("is_best")), None)
    if best_entry:
        st.info(
            f"Default validation-selected model: {best_entry.get('model_id')} "
            f"({best_entry.get('architecture', '')})"
        )

    unavailable = [
        f"{m.get('model_id')} ({m.get('artifact_status', 'Unknown')})"
        for m in models
        if m.get("artifact_status") != "Available"
    ]
    if unavailable:
        st.warning(
            "Unavailable or incompatible model artifacts detected (excluded from classification): "
            + ", ".join(unavailable)
        )

    rows = []
    for m in models:
        vm = m.get("validation_metrics") or {}
        tm = m.get("test_metrics") or {}
        rows.append(
            {
                "Model ID": m.get("model_id", ""),
                "Architecture": m.get("architecture", ""),
                "Training Date": str(m.get("training_date", ""))[:19].replace("T", " "),
                "Val Accuracy": round(float(vm.get("accuracy", 0.0)), 4) if vm else None,
                "Test Accuracy": round(float(tm.get("accuracy", 0.0)), 4) if tm else None,
                "Test Balanced Acc": round(float(tm.get("balanced_accuracy", 0.0)), 4) if tm else None,
                "Test Clean Recall": round(float(tm.get("recall_clean", 0.0)), 4) if tm else None,
                "Test Bugged Recall": round(float(tm.get("recall_bugged", 0.0)), 4) if tm else None,
                "Test Macro F1": round(float(tm.get("macro_f1", 0.0)), 4) if tm else None,
                "Test ROC-AUC": round(float(tm.get("roc_auc", 0.0)), 4) if tm and tm.get("roc_auc") is not None else None,
                "Threshold": round(float(m.get("selected_threshold", 0.5)), 4),
                "Artifact Status": m.get("artifact_status", "Unknown"),
                "Default": "Yes" if m.get("is_best") else "No",
            }
        )

    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

    st.subheader("Select Active Model for Classify View")
    available_ids = [m["model_id"] for m in models if m.get("artifact_status") == "Available"]
    if not available_ids:
        st.error("No available local model artifacts found on disk.")
        return

    current_sel = st.session_state.get("selected_model_id")
    default_idx = available_ids.index(current_sel) if current_sel in available_ids else 0
    picked_id = st.selectbox(
        "Active Classify Model",
        options=available_ids,
        index=default_idx,
        key="models_view_select",
    )
    if st.button("Use Selected Model in Classify View", type="primary", key="set_active_model_btn"):
        st.session_state["selected_model_id"] = picked_id
        st.session_state["last_prediction"] = None
        st.session_state["last_prediction_model_id"] = None
        st.success(f"Active Classify model set to '{picked_id}'.")

    chosen_entry = next(m for m in models if m["model_id"] == picked_id)
    with st.expander("Selected Model Metadata"):
        st.json(chosen_entry)
