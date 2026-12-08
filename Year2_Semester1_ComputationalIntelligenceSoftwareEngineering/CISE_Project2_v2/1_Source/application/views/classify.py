"""View A — Classify: Primary professor demonstration and live C# bug classification."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import streamlit as st

from application.demo_samples import load_demo_samples
from application.inference import ModelLoadError
from application.ui_state import get_registered_models_cached, load_cached_inference_engine
from models.experiment_manager import resolve_portable_path


CLASSIFICATION_DISCLAIMER = (
    "Classification is a probabilistic result and does not guarantee that the code is bug-free."
)


def render_classify_view(models_list: List[Dict[str, Any]] | None = None) -> None:
    st.header("Classify C# Source Code")

    available = [
        m
        for m in (models_list if models_list is not None else get_registered_models_cached())
        if m.get("artifact_status") == "Available"
    ]
    if not available:
        st.error(
            "No trained local model artifacts found. Train a model in the Training view or via CLI first."
        )
        return

    model_ids = [m["model_id"] for m in available]
    default_id = st.session_state.get("selected_model_id")
    if default_id not in model_ids:
        best_candidates = [m["model_id"] for m in available if m.get("is_best")]
        default_id = best_candidates[0] if best_candidates else model_ids[0]
        st.session_state["selected_model_id"] = default_id

    def _format_model_label(mid: str) -> str:
        item = next(m for m in available if m["model_id"] == mid)
        best_tag = " [Default Best]" if item.get("is_best") else ""
        return (
            f"{mid} ({item.get('architecture', '')} | {item.get('dataset_version', '')}"
            f" | th={item.get('selected_threshold', 0.5):.3f}){best_tag}"
        )

    chosen_model_id = st.selectbox(
        "Model",
        options=model_ids,
        index=model_ids.index(default_id),
        format_func=_format_model_label,
        key="classify_model_select",
    )
    st.session_state["selected_model_id"] = chosen_model_id
    chosen_meta = next(m for m in available if m["model_id"] == chosen_model_id)
    chosen_dir = resolve_portable_path(chosen_meta["artifact_path"])

    # Demo Mode panel
    demo_mode = st.checkbox(
        "Demonstration Mode (Verified Local C# Samples)",
        value=bool(st.session_state.get("demo_mode", False)),
        key="demo_mode_checkbox",
    )
    st.session_state["demo_mode"] = demo_mode

    if demo_mode:
        demo_samples = load_demo_samples()
        if not demo_samples:
            st.warning("No verified demonstration samples found in 2_Dataset/demo_samples.json.")
        else:
            sample_names = [s["sample_name"] for s in demo_samples]
            chosen_sample_name = st.selectbox(
                "Select Verified Demonstration Sample",
                options=sample_names,
                key="demo_sample_select",
            )
            sample_obj = next(s for s in demo_samples if s["sample_name"] == chosen_sample_name)
            st.caption(
                f"Expected: {sample_obj['expected_classification']} | "
                f"Status: {sample_obj['verification_status']} | "
                f"Origin: {sample_obj['origin']}"
            )
            st.text(f"Notes: {sample_obj['explanation']}")
            if st.button("Load Demo Sample into Editor", key="load_demo_btn"):
                st.session_state["code_input"] = sample_obj["source_code"]
                st.session_state["last_prediction"] = None

    # Optional .cs file upload
    uploaded_file = st.file_uploader(
        "Upload C# File (.cs)",
        type=["cs", "txt"],
        key="classify_file_uploader",
    )
    if uploaded_file is not None:
        uploaded_text = uploaded_file.read().decode("utf-8", errors="replace")
        if uploaded_text != st.session_state.get("_last_uploaded_text"):
            st.session_state["_last_uploaded_text"] = uploaded_text
            st.session_state["code_input"] = uploaded_text

    col_editor, col_result = st.columns([3, 2])

    with col_editor:
        code_text = st.text_area(
            "C# Source Code (Method or Complete Class)",
            height=340,
            key="code_input",
            placeholder="Paste a C# method or complete class here...",
        )
        b_col1, b_col2, _ = st.columns([1, 1, 3])
        classify_clicked = b_col1.button("Classify", type="primary", key="classify_btn")
        clear_clicked = b_col2.button("Clear Input", key="clear_btn")

        if clear_clicked:
            st.session_state["last_prediction"] = None
            st.session_state["_last_uploaded_text"] = None
            # Update via rerun after clearing
            del st.session_state["code_input"]
            st.session_state["code_input"] = ""
            st.rerun()

    with col_result:
        st.subheader("Prediction")
        try:
            engine = load_cached_inference_engine(str(chosen_dir), device="auto")
        except ModelLoadError as exc:
            st.error(f"Failed to load selected model: {exc}")
            return

        if classify_clicked:
            try:
                st.session_state["last_prediction"] = engine.predict(code_text)
            except Exception as exc:
                st.session_state["last_prediction"] = None
                st.error(f"Classification failed: {exc}")

        pred = st.session_state.get("last_prediction")
        if pred:
            if pred["classification"] == "Bugged":
                st.error("Classification: Bugged")
            else:
                st.success("Classification: Clean")

            m1, m2 = st.columns(2)
            m1.metric("Bugged Probability", f"{pred['bugged_probability']:.2%}")
            m2.metric("Clean Probability", f"{pred['clean_probability']:.2%}")

            m3, m4 = st.columns(2)
            m3.metric("Confidence", f"{pred['confidence']:.2%}")
            m4.metric("Inference Duration", f"{pred['inference_time_ms']:.2f} ms")

            st.text(
                f"Selected Threshold: {pred['threshold']:.4f}\n"
                f"Model: {chosen_model_id}\n"
                f"Detected Construct: {pred.get('sample_type_detected', 'Unknown')}\n"
                f"Syntax Valid: {pred.get('syntax_valid', True)}"
            )
            if pred.get("truncated"):
                st.warning("Input exceeded model sequence window and was aggregated/truncated.")
        else:
            st.info("Submit C# code and click Classify to obtain a prediction.")

        st.divider()
        st.caption(CLASSIFICATION_DISCLAIMER)
