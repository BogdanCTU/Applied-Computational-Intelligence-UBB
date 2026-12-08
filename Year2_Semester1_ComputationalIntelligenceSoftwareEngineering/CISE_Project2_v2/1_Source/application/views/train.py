"""View B — Training: Safe, non-blocking local model training interface."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List

import streamlit as st

from application.ui_state import (
    TrainingJobManager,
    get_available_dataset_versions,
    get_registered_models_cached,
    validate_training_params,
)
from models.trainer import SUPPORTED_TRAIN_MODELS


def render_train_view() -> None:
    st.header("Train Model")
    st.caption(
        "Local training may take significant time (seconds for TF-IDF/AST models; "
        "15-20+ minutes per transformer model depending on hardware). "
        "Existing trained model artifacts are preserved."
    )

    available_datasets = get_available_dataset_versions()
    if not available_datasets:
        st.error("No dataset splits found under 2_Dataset/. Build or audit a dataset first.")
        return

    job_mgr = TrainingJobManager()
    job_state = job_mgr.get_job_state()
    running = bool(job_state and job_state.get("status") == "running")

    c1, c2 = st.columns(2)
    with c1:
        model_key = st.selectbox(
            "Model Architecture",
            options=list(SUPPORTED_TRAIN_MODELS),
            index=list(SUPPORTED_TRAIN_MODELS).index("hybrid_ensemble"),
            key="train_model_select",
        )
        dataset_version = st.selectbox(
            "Dataset Version",
            options=available_datasets,
            index=available_datasets.index("v2_audited") if "v2_audited" in available_datasets else 0,
            key="train_dataset_select",
        )
        version_tag = st.text_input(
            "Version Tag",
            value=f"gui_{datetime.now().strftime('%Y%m%d_%H%M')}",
            key="train_version_tag",
        )
        device = st.selectbox(
            "Device",
            options=["auto", "cpu", "cuda", "mps"],
            index=0,
            key="train_device_select",
        )

    with c2:
        epochs = st.number_input("Epochs (Transformers)", min_value=1, max_value=20, value=3, step=1, key="train_epochs")
        batch_size = st.number_input("Batch Size", min_value=1, max_value=128, value=8, step=1, key="train_batch_size")
        learning_rate = st.number_input(
            "Learning Rate",
            min_value=1e-6,
            max_value=1e-1,
            value=3e-5,
            format="%.6f",
            key="train_lr",
        )
        max_length = st.number_input(
            "Maximum Sequence Length",
            min_value=32,
            max_value=512,
            value=256,
            step=32,
            key="train_max_len",
        )
        seed = st.number_input("Random Seed", min_value=0, max_value=99999, value=42, step=1, key="train_seed")

    validation_errors = validate_training_params(
        model_key=model_key,
        dataset_version=dataset_version,
        epochs=int(epochs),
        batch_size=int(batch_size),
        learning_rate=float(learning_rate),
        max_length=int(max_length),
        seed=int(seed),
        available_datasets=available_datasets,
    )
    if not version_tag.strip():
        validation_errors.append("Version Tag cannot be empty.")

    if validation_errors:
        for err in validation_errors:
            st.warning(err)

    start_disabled = running or bool(validation_errors)
    if st.button("Start Training", type="primary", disabled=start_disabled, key="start_train_btn"):
        try:
            job_state = job_mgr.start_training(
                model_key=model_key,
                dataset_version=dataset_version,
                version_tag=version_tag.strip(),
                epochs=int(epochs),
                batch_size=int(batch_size),
                learning_rate=float(learning_rate),
                max_length=int(max_length),
                seed=int(seed),
                device=device,
            )
            running = True
            st.info(f"Started local training job '{job_state['job_id']}' (PID {job_state['pid']}).")
        except Exception as exc:
            st.error(f"Could not start training: {exc}")

    st.divider()
    st.subheader("Training Status")
    if job_state is None:
        st.info("No training job has been started from the GUI in this session.")
        return

    status = job_state.get("status", "unknown")
    st.text(
        f"Job ID: {job_state.get('job_id')} | Model ID: {job_state.get('model_id')} | "
        f"Dataset: {job_state.get('dataset_version')} | Status: {status.upper()}"
    )

    if status == "running":
        st.warning("A training job is currently running. Wait for completion before starting another.")
        st.progress(0.5, text="Training process is running locally in the background...")
        if st.button("Refresh Training Status", key="refresh_train_btn"):
            st.rerun()
    elif status == "completed":
        st.success(f"Training completed (exit code {job_state.get('returncode', 0)}).")
        get_registered_models_cached.clear()
        models = get_registered_models_cached()
        matched = next((m for m in models if m["model_id"] == job_state.get("model_id")), None)
        if matched and matched.get("validation_metrics"):
            vm = matched["validation_metrics"]
            st.markdown("**Validation Metrics (Selected Threshold)**")
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Val Bugged Precision", f"{vm.get('precision_bugged', 0.0):.2%}")
            m2.metric("Val Bugged Recall", f"{vm.get('recall_bugged', 0.0):.2%}")
            m3.metric("Val Bugged F1", f"{vm.get('f1_bugged', 0.0):.2%}")
            m4.metric("Selected Threshold", f"{matched.get('selected_threshold', 0.5):.4f}")
    else:
        st.error(
            f"Training ended with status '{status}' (exit code {job_state.get('returncode')}). "
            "Review logs below."
        )

    log_tail = job_mgr.read_log_tail(job_state.get("log_path", ""), max_lines=60)
    if log_tail:
        st.text_area("Training Logs (Latest Lines)", value=log_tail, height=240, disabled=True, key="train_logs_box")
