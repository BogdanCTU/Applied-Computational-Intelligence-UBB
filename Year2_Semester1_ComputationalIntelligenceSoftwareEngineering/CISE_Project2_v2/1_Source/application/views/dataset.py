"""View D — Dataset Inspection: Bounded paginated dataset browser and metadata viewer."""

from __future__ import annotations

from typing import Any, Dict

import pandas as pd
import streamlit as st

from application.ui_state import (
    get_available_dataset_versions,
    load_dataset_metadata_cached,
    load_split_dataframe_cached,
)


PAGE_SIZE = 20


def render_dataset_view() -> None:
    st.header("Dataset Inspection")

    available_datasets = get_available_dataset_versions()
    if not available_datasets:
        st.error("No built dataset found under 2_Dataset/.")
        return

    chosen_ds = st.selectbox(
        "Dataset Version",
        options=available_datasets,
        index=0,
        key="ds_inspect_version",
    )
    st.caption(f"Dataset version: {chosen_ds} | Bounded display ({PAGE_SIZE} rows per page)")
    meta = load_dataset_metadata_cached(chosen_ds)
    stats = meta.get("dataset_statistics", {})
    split_meta = meta.get("split_metadata", {})

    if stats:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Total Samples", stats.get("total_samples", 0))
        m2.metric("Clean (0)", stats.get("clean_samples", 0))
        m3.metric("Bugged (1)", stats.get("bugged_samples", 0))
        m4.metric("Repositories", stats.get("unique_repositories", 0))

        d_col1, d_col2, d_col3 = st.columns(3)
        with d_col1:
            st.markdown("**Source Distribution**")
            st.dataframe(
                pd.DataFrame(
                    list((stats.get("source_distribution") or {}).items()),
                    columns=["Source", "Count"],
                ),
                hide_index=True,
                width="stretch",
            )
        with d_col2:
            st.markdown("**Sample Type & Split Distribution**")
            st.dataframe(
                pd.DataFrame(
                    list((stats.get("sample_type_distribution") or {}).items()),
                    columns=["Sample Type", "Count"],
                ),
                hide_index=True,
                width="stretch",
            )
            if split_meta.get("split_sizes"):
                st.caption(
                    f"Splits ({split_meta.get('split_strategy', '')}): "
                    + ", ".join(f"{k}={v}" for k, v in split_meta["split_sizes"].items())
                )
        with d_col3:
            st.markdown("**Top Bug Categories**")
            cat_items = list((stats.get("bug_category_distribution") or {}).items())[:10]
            st.dataframe(
                pd.DataFrame(cat_items, columns=["Bug Category", "Count"]),
                hide_index=True,
                width="stretch",
            )

    st.divider()
    st.subheader("Browse and Filter Samples")

    f1, f2, f3, f4 = st.columns(4)
    split_filter = f1.selectbox("Split", options=["train", "val", "test", "all"], index=0, key="ds_split_filter")
    try:
        df = load_split_dataframe_cached(chosen_ds, split_filter)
    except Exception as exc:
        st.error(f"Could not load split '{split_filter}': {exc}")
        return

    label_filter = f2.selectbox("Label", options=["All", "Clean (0)", "Bugged (1)"], key="ds_label_filter")
    sources = ["All"] + sorted(df["source"].astype(str).unique().tolist())
    source_filter = f3.selectbox("Source", options=sources, key="ds_source_filter")
    stypes = ["All"] + sorted(df["sample_type"].astype(str).unique().tolist())
    type_filter = f4.selectbox("Sample Type", options=stypes, key="ds_type_filter")

    search_query = st.text_input("Search in code, repository, or bug_category", value="", key="ds_search")

    filtered = df
    if label_filter == "Clean (0)":
        filtered = filtered[filtered["label"] == 0]
    elif label_filter == "Bugged (1)":
        filtered = filtered[filtered["label"] == 1]

    if source_filter != "All":
        filtered = filtered[filtered["source"].astype(str) == source_filter]
    if type_filter != "All":
        filtered = filtered[filtered["sample_type"].astype(str) == type_filter]
    if search_query.strip():
        q = search_query.strip().lower()
        mask = (
            filtered["code"].astype(str).str.lower().str.contains(q, regex=False)
            | filtered["repository"].astype(str).str.lower().str.contains(q, regex=False)
            | filtered["bug_category"].astype(str).str.lower().str.contains(q, regex=False)
        )
        filtered = filtered[mask]

    filtered = filtered.reset_index(drop=True)
    total_filtered = len(filtered)
    st.caption(f"Matching samples: {total_filtered}")

    if total_filtered == 0:
        st.info("No samples match the selected filters.")
        return

    total_pages = max(1, (total_filtered + PAGE_SIZE - 1) // PAGE_SIZE)
    current_page = int(st.session_state.get("ds_page_num", 1))
    if current_page < 1 or current_page > total_pages:
        st.session_state["ds_page_num"] = min(max(1, current_page), total_pages)
    p_col1, p_col2 = st.columns([1, 3])
    page = p_col1.number_input(
        f"Page (1 - {total_pages})",
        min_value=1,
        max_value=total_pages,
        value=min(max(1, int(st.session_state.get("ds_page_num", 1))), total_pages),
        step=1,
        key="ds_page_num",
    )
    p_col2.download_button(
        label="Export Filtered Samples to CSV",
        data=filtered.to_csv(index=False),
        file_name=f"{chosen_ds}_{split_filter}_filtered.csv",
        mime="text/csv",
        key="ds_export_csv",
    )

    start_idx = (int(page) - 1) * PAGE_SIZE
    end_idx = min(total_filtered, start_idx + PAGE_SIZE)
    page_df = filtered.iloc[start_idx:end_idx]

    display_cols = [
        c
        for c in (
            "sample_id",
            "split",
            "label",
            "source",
            "sample_type",
            "bug_category",
            "label_confidence",
            "repository",
            "char_length",
        )
        if c in page_df.columns
    ]
    st.dataframe(page_df[display_cols], hide_index=True, width="stretch")

    chosen_sid = st.selectbox(
        "Inspect Sample Details (Current Page)",
        options=page_df["sample_id"].astype(str).tolist(),
        key="ds_sample_detail_select",
    )
    sample_row = page_df[page_df["sample_id"].astype(str) == chosen_sid].iloc[0]

    d1, d2 = st.columns([2, 1])
    with d1:
        st.code(str(sample_row["code"]), language="csharp")
    with d2:
        meta_view: Dict[str, Any] = {
            "sample_id": str(sample_row["sample_id"]),
            "label": "Bugged (1)" if int(sample_row["label"]) == 1 else "Clean (0)",
            "source": str(sample_row["source"]),
            "repository": str(sample_row["repository"]),
            "commit_id": str(sample_row.get("commit_id", "")),
            "file_path": str(sample_row.get("file_path", "")),
            "sample_type": str(sample_row["sample_type"]),
            "bug_category": str(sample_row["bug_category"]),
            "label_confidence": str(sample_row["label_confidence"]),
            "license": str(sample_row.get("license", "")),
            "syntax_valid": bool(sample_row.get("syntax_valid", True)),
            "char_length": int(sample_row.get("char_length", len(str(sample_row["code"])))),
        }
        st.json(meta_view)
