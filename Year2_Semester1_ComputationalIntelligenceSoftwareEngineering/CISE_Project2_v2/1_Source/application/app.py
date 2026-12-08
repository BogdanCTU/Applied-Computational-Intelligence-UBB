"""Minimalist cross-platform Streamlit application for C# bug detection."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

_SOURCE_ROOT = Path(__file__).resolve().parents[1]
if str(_SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(_SOURCE_ROOT))

from application.ui_state import get_registered_models_cached, init_session_state
from application.views.classify import render_classify_view
from application.views.dataset import render_dataset_view
from application.views.evaluate import render_evaluate_view
from application.views.models import render_models_view
from application.views.train import render_train_view


VIEWS = (
    "Classify",
    "Training",
    "Evaluation",
    "Dataset Inspection",
    "Models",
)


def main() -> None:
    st.set_page_config(
        page_title="C# Bug Detection Classifier",
        layout="wide",
    )
    init_session_state()

    st.title("C# Code Bug Detection Classifier")
    st.caption(
        "Local supervised binary classification of C# methods and complete classes (Clean vs Bugged)."
    )

    with st.sidebar:
        st.header("Navigation")
        current_view = st.session_state.get("active_view", "Classify")
        idx = VIEWS.index(current_view) if current_view in VIEWS else 0
        chosen_view = st.radio("View", options=VIEWS, index=idx, key="nav_radio")
        st.session_state["active_view"] = chosen_view

        st.divider()
        models = get_registered_models_cached()
        avail_count = sum(1 for m in models if m.get("artifact_status") == "Available")
        active_id = st.session_state.get("selected_model_id") or "Not selected"
        st.caption(f"Registered available models: {avail_count}")
        st.caption(f"Active Classify model: {active_id}")

    if chosen_view == "Classify":
        render_classify_view(models_list=models)
    elif chosen_view == "Training":
        render_train_view()
    elif chosen_view == "Evaluation":
        render_evaluate_view(models_list=models)
    elif chosen_view == "Dataset Inspection":
        render_dataset_view()
    elif chosen_view == "Models":
        render_models_view(models_list=models)


if __name__ == "__main__":
    main()
