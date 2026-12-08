"""Minimal local Streamlit GUI for real-time C# bug classification."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import streamlit as st

_SOURCE_ROOT = Path(__file__).resolve().parents[1]
if str(_SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(_SOURCE_ROOT))

from application.config import BEST_MODEL_DIR, METADATA_PATH, MODELS_DIR, REPORTS_DIR
from application.inference import BugDetectionInferenceEngine, ModelLoadError


def _discover_available_models() -> List[Path]:
    if not MODELS_DIR.exists():
        return []
    dirs = [
        p
        for p in sorted(MODELS_DIR.iterdir())
        if p.is_dir() and (p / "inference_config.json").exists()
    ]
    # Put best_model first if present
    dirs.sort(key=lambda p: (0 if p.name == "best_model" else 1, p.name))
    return dirs


@st.cache_resource
def _load_engine(model_dir_str: str) -> BugDetectionInferenceEngine:
    return BugDetectionInferenceEngine(model_dir=Path(model_dir_str), device="auto")


def _load_json_if_exists(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def main() -> None:
    st.set_page_config(
        page_title="C# Bug Detection Classifier",
        layout="wide",
    )
    st.title("C# Source Code Bug Detection Classifier")
    st.caption(
        "Local supervised classification of C# methods and complete classes into Clean vs Bugged."
    )

    available_models = _discover_available_models()
    dataset_meta = _load_json_if_exists(METADATA_PATH)
    eval_report = _load_json_if_exists(REPORTS_DIR / "evaluation_report.json")

    with st.sidebar:
        st.header("Model Status")
        if not available_models:
            st.error("No trained local model found in 4_Build/models/.")
            st.info("Run: `.venv/bin/python -m application.cli train`")
            selected_model_dir = BEST_MODEL_DIR
            engine = None
        else:
            model_labels = {p.name: str(p) for p in available_models}
            chosen_name = st.selectbox(
                "Loaded Model",
                options=list(model_labels.keys()),
                index=0,
            )
            selected_model_dir = Path(model_labels[chosen_name])
            try:
                engine = _load_engine(str(selected_model_dir))
                st.success(f"Ready: `{engine.model_name}` ({engine.model_type})")
                st.write(f"Default threshold: `{engine.default_threshold:.4f}`")
            except ModelLoadError as exc:
                st.error(f"Model load failed: {exc}")
                engine = None

        use_custom_th = st.checkbox("Override classification threshold", value=False)
        threshold_val = (
            st.slider(
                "Bugged probability threshold",
                min_value=0.05,
                max_value=0.95,
                value=float(engine.default_threshold) if engine else 0.50,
                step=0.01,
            )
            if use_custom_th
            else None
        )

        st.divider()
        st.header("Dataset & Evaluation Info")
        ds_stats = dataset_meta.get("dataset_statistics", {})
        if ds_stats:
            st.write(f"Total samples: **{ds_stats.get('total_samples', 'N/A')}**")
            st.write(
                f"Clean: **{ds_stats.get('clean_samples', 'N/A')}** | "
                f"Bugged: **{ds_stats.get('bugged_samples', 'N/A')}**"
            )
            st.write(f"Repositories: **{ds_stats.get('unique_repositories', 'N/A')}**")
        else:
            st.write("Dataset metadata not built yet.")

        if eval_report:
            st.write(
                f"Best validated model: **{eval_report.get('best_model_selected_on_validation', 'N/A')}**"
            )
            test_prec = eval_report.get("best_model_test_precision_bugged")
            if test_prec is not None:
                st.write(f"Held-out test Bugged precision: **{test_prec:.2%}**")

    col_input, col_result = st.columns([3, 2])

    with col_input:
        st.subheader("C# Source Code Input")
        uploaded = st.file_uploader("Upload optional .cs file", type=["cs", "txt"])
        default_snippet = st.session_state.get("code_input", "")
        if uploaded is not None:
            default_snippet = uploaded.read().decode("utf-8", errors="replace")

        code_text = st.text_area(
            "Paste a C# method or complete C# class:",
            value=default_snippet,
            height=340,
            placeholder=(
                "public int GetLength(string? text)\n"
                "{\n"
                "    return text.Length;\n"
                "}"
            ),
        )
        classify_clicked = st.button("Classify", type="primary")

    with col_result:
        st.subheader("Classification Result")
        if classify_clicked:
            if engine is None:
                st.error("Cannot classify because no local trained model is loaded.")
            else:
                try:
                    res = engine.predict(code_text, threshold_override=threshold_val)
                    if res["classification"] == "Bugged":
                        st.error(f"Prediction: **Bugged** ({res['sample_type_detected']})")
                    else:
                        st.success(f"Prediction: **Clean** ({res['sample_type_detected']})")

                    m1, m2 = st.columns(2)
                    m1.metric("Bugged Probability", f"{res['bugged_probability']:.2%}")
                    m2.metric("Clean Probability", f"{res['clean_probability']:.2%}")

                    m3, m4 = st.columns(2)
                    m3.metric("Confidence", f"{res['confidence']:.2%}")
                    m4.metric("Inference Time", f"{res['inference_time_ms']:.2f} ms")

                    st.write(
                        f"Active threshold: `{res['threshold']:.4f}` | "
                        f"Model: `{res['model_name']}` | "
                        f"Syntax valid: `{res['syntax_valid']}`"
                    )
                    if res["truncated"]:
                        st.warning(
                            "Input exceeded model window budget and was truncated/windowed."
                        )
                    st.info(res["disclaimer"])
                except Exception as exc:
                    st.error(f"Classification error: {exc}")
        else:
            st.write("Enter C# code or upload a `.cs` file, then click **Classify**.")

    st.divider()
    st.subheader("Classification Limitations")
    st.markdown(
        "- This classifier performs **statistical pattern analysis** on source code text; "
        "a `Clean` prediction or high confidence score is **not** a formal proof of bug-free code.\n"
        "- The model analyzes the provided method or class in isolation without full project compilation, "
        "cross-file call graphs, or runtime state.\n"
        "- All inference runs strictly locally with zero external API calls."
    )


if __name__ == "__main__":
    main()
