"""View A — Classify: Primary professor demonstration and live C# bug classification."""

from __future__ import annotations

from typing import Any, Dict, List

import streamlit as st

from application.config import SOURCE_DIR
from application.demo_samples import load_demo_samples
from application.ui_state import get_registered_models_cached, load_cached_inference_engine
from dataset.preprocessors.csharp_parser import is_likely_csharp
from models.experiment_manager import resolve_portable_path


CLASSIFICATION_DISCLAIMER = (
    "Classification is a probabilistic result (snippet-level Clean or Bugged estimate), "
    "not a static-analysis bug locator, and does not guarantee that the code is bug-free."
)


def _clear_input_callback() -> None:
    st.session_state["code_input"] = ""
    st.session_state["project_context_path"] = ""
    st.session_state["project_target_file"] = ""
    st.session_state["last_prediction"] = None
    st.session_state["last_prediction_model_id"] = None
    st.session_state["_last_uploaded_text"] = None


def _load_demo_callback(code: str) -> None:
    st.session_state["code_input"] = code
    st.session_state["last_prediction"] = None
    st.session_state["last_prediction_model_id"] = None


def _load_demo_project_callback() -> None:
    fixture_dir = SOURCE_DIR / "tests" / "fixtures" / "sample_csharp_project"
    sln_path = fixture_dir / "DemoApp.sln"
    order_service = fixture_dir / "ServiceApp" / "OrderService.cs"
    st.session_state["project_context_path"] = str(sln_path)
    st.session_state["project_target_file"] = "OrderService.cs"
    if not str(st.session_state.get("code_input", "")).strip() and order_service.exists():
        st.session_state["code_input"] = order_service.read_text(encoding="utf-8", errors="replace")
    st.session_state["last_prediction"] = None
    st.session_state["last_prediction_model_id"] = None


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
    if st.session_state.get("last_prediction_model_id") not in (None, chosen_model_id):
        st.session_state["last_prediction"] = None
        st.session_state["last_prediction_model_id"] = None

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
            sample_indices = list(range(len(demo_samples)))
            chosen_idx = st.selectbox(
                "Select Verified Demonstration Sample",
                options=sample_indices,
                format_func=lambda i: (
                    f"[{demo_samples[i]['expected_classification']}] "
                    f"{demo_samples[i]['sample_name']}"
                ),
                key="demo_sample_select",
            )
            sample_obj = demo_samples[int(chosen_idx)]
            st.caption(
                f"Reference label (not used by model): {sample_obj['expected_classification']} | "
                f"Status: {sample_obj['verification_status']} | "
                f"Origin: {sample_obj['origin']}"
            )
            st.text(f"Notes: {sample_obj['explanation']}")
            st.button(
                "Load Demo Sample into Editor",
                key="load_demo_btn",
                on_click=_load_demo_callback,
                args=(sample_obj["source_code"],),
            )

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
            st.session_state["last_prediction"] = None
            st.session_state["last_prediction_model_id"] = None

    with st.expander("Optional Project / Solution Context (.csproj, .sln, or folder)", expanded=False):
        project_path_str = st.text_input(
            "Local .csproj, .sln, or C# Project Directory",
            value=str(st.session_state.get("project_context_path", "")),
            key="project_context_path",
            placeholder="e.g., 1_Source/tests/fixtures/sample_csharp_project/DemoApp.sln",
        )
        target_file_str = st.text_input(
            "Optional Target .cs File Name (inside project)",
            value=str(st.session_state.get("project_target_file", "")),
            key="project_target_file",
            placeholder="e.g., OrderService.cs",
        )
        st.button(
            "Load Included DemoApp.sln Fixture",
            key="load_demo_project_btn",
            on_click=_load_demo_project_callback,
        )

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
        b_col2.button("Clear Input", key="clear_btn", on_click=_clear_input_callback)

    with col_result:
        st.subheader("Prediction")
        try:
            engine = load_cached_inference_engine(str(chosen_dir), device="auto")
        except Exception as exc:
            st.error(f"Failed to load selected model: {exc}")
            return

        if classify_clicked:
            if not code_text or not code_text.strip():
                st.session_state["last_prediction"] = None
                st.session_state["last_prediction_model_id"] = None
                st.warning(
                    "Input is empty. Paste a C# method or complete class before clicking Classify."
                )
            elif not is_likely_csharp(code_text):
                st.session_state["last_prediction"] = None
                st.session_state["last_prediction_model_id"] = None
                st.warning(
                    "Input does not appear to be valid C# method or class code. "
                    "Paste a C# method or complete class to classify."
                )
            else:
                try:
                    with st.spinner("Running local inference..."):
                        proj_arg = project_path_str.strip() or None
                        tf_arg = target_file_str.strip() or None
                        if proj_arg is not None or tf_arg is not None:
                            pred = engine.predict(
                                code_text,
                                project_path=proj_arg,
                                target_file_path=tf_arg,
                            )
                        else:
                            pred = engine.predict(code_text)
                    st.session_state["last_prediction"] = pred
                    st.session_state["last_prediction_model_id"] = chosen_model_id
                except Exception as exc:
                    st.session_state["last_prediction"] = None
                    st.session_state["last_prediction_model_id"] = None
                    st.error(f"Classification failed: {exc}")

        pred = st.session_state.get("last_prediction")
        if pred and st.session_state.get("last_prediction_model_id") == chosen_model_id:
            if pred["classification"] == "Bugged":
                st.error("Classification: Bugged")
            else:
                st.success("Classification: Clean")

            supports_prob = bool(pred.get("supports_probability", True))
            m1, m2 = st.columns(2)
            m1.metric(
                "Bugged Probability",
                f"{pred['bugged_probability']:.2%}" if supports_prob else "Not supported",
            )
            m2.metric(
                "Clean Probability",
                f"{pred['clean_probability']:.2%}" if supports_prob else "Not supported",
            )

            m3, m4 = st.columns(2)
            m3.metric("Classification Threshold", f"{pred['threshold']:.4f}")
            m4.metric("Inference Latency", f"{pred['inference_time_ms']:.2f} ms")

            calibration_note = (
                "Train-calibrated sigmoid score (not a guaranteed confidence bound)"
                if pred.get("probability_calibrated")
                else "Uncalibrated model score (not a guaranteed confidence score)"
            )
            profile_line = (
                f"Feature Profile: {pred.get('feature_profile')}\n"
                if pred.get("feature_profile")
                else ""
            )
            st.text(
                f"Model: {chosen_model_id}\n"
                f"{profile_line}"
                f"Detected Construct: {pred.get('sample_type_detected', 'Unknown')}\n"
                f"Syntax Valid: {pred.get('syntax_valid', True)}\n"
                f"Probability Calibration: {calibration_note}"
            )
            proj_ctx = pred.get("project_context") or {}
            if proj_ctx.get("requested"):
                sym_rate = proj_ctx.get("symbol_resolution_rate")
                sym_str = f"{float(sym_rate):.2%}" if sym_rate is not None else "n/a"
                st.text(
                    f"Project Context Status: {proj_ctx.get('status', 'unknown')} "
                    f"(used_by_model={proj_ctx.get('used_by_model', False)})\n"
                    f"Files Loaded: {proj_ctx.get('project_files_loaded', 0)} | "
                    f"Resolved Refs: {proj_ctx.get('resolved_refs_count', 0)} | "
                    f"Symbol Resolution: {sym_str} | "
                    f"Target Located: {proj_ctx.get('target_located', False)}"
                )
                for ctx_warn in proj_ctx.get("warnings") or []:
                    st.warning(str(ctx_warn))
            if not pred.get("syntax_valid", True):
                st.warning(
                    "Tree-Sitter detected C# syntax issues in this snippet. "
                    "Classification was computed, but results may be less reliable."
                )
            if pred.get("truncated"):
                st.warning("Input exceeded model sequence window and was aggregated/truncated.")
        else:
            st.info("Submit C# code and click Classify to obtain a prediction.")

        st.divider()
        st.caption(CLASSIFICATION_DISCLAIMER)
