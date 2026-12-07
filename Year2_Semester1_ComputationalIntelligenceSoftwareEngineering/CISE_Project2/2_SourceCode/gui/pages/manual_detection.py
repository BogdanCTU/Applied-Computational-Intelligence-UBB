"""Manual Detection page: analyze standalone methods, full classes, .cs files, .csproj, or .sln."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from bug_detector.ml import BugDetectorPredictor
from gui.components import get_app_context, render_source_excerpt

_MODE_LABELS = {
    "Standalone Method": "standalone_method",
    "Full Class": "full_class",
    "Source File (.cs)": "source_file",
    "Project (.csproj)": "csproj",
    "Solution (.sln)": "sln",
}


def render() -> None:
    st.header("Manual Detection")
    cfg, repo = get_app_context()
    active = repo.get_active_model()

    if not active:
        st.error("No active trained model is registered. Train or activate a model first.")
        return

    st.caption(
        f"Active model: {active['model_version']} | Analyzer: {cfg.inference.analyzer_version} | "
        f"Binary Threshold: {cfg.thresholds.decision_threshold:.4f} (BUG if P(BUG) >= threshold else CLEAN; 100% coverage)"
    )

    selected_label = st.radio("Input Mode", list(_MODE_LABELS.keys()), horizontal=True)
    mode_code = _MODE_LABELS[selected_label]
    source_jobs: list[tuple[str, str, str, str]] = []  # (name, src, input_mode, analysis_mode)
    path_jobs: list[tuple[Path, str, str, bool]] = []   # (path, input_mode, analysis_mode, include_tests)

    if mode_code in {"standalone_method", "full_class"}:
        default_name = "StandaloneMethod.cs" if mode_code == "standalone_method" else "ClassSnippet.cs"
        placeholder = (
            "Paste a standalone C# method without a class wrapper..."
            if mode_code == "standalone_method"
            else "Paste a complete C# class, struct, or record..."
        )
        fname = st.text_input("Display Name", value=default_name)
        src = st.text_area("C# Source Code", height=250, placeholder=placeholder)
        if st.button("Analyze Code", type="primary"):
            if not src.strip():
                st.warning("Provide non-empty C# code.")
            else:
                source_jobs.append((fname.strip() or default_name, src, "paste", mode_code))

    elif mode_code == "source_file":
        src_tab, up_tab = st.tabs(["Upload .cs File(s)", "Paste .cs File"])
        with up_tab:
            uploaded = st.file_uploader("Upload one or more .cs files", type=["cs"], accept_multiple_files=True)
            if st.button("Analyze Uploaded .cs Files", type="primary"):
                if not uploaded:
                    st.warning("Upload at least one .cs file.")
                else:
                    for uf in uploaded:
                        text = uf.getvalue().decode("utf-8", errors="replace")
                        source_jobs.append((uf.name, text, "upload", "source_file"))
        with src_tab:
            fname = st.text_input("File Name", value="Input.cs")
            src = st.text_area("Full C# File Content", height=240, placeholder="Paste full C# source file...")
            if st.button("Analyze Pasted File", type="primary"):
                if not src.strip():
                    st.warning("Provide non-empty C# source.")
                else:
                    source_jobs.append((fname.strip() or "Input.cs", src, "paste", "source_file"))

    else:
        target_label = ".csproj" if mode_code == "csproj" else ".sln"
        target_path_str = st.text_input(
            f"Local Path to {target_label}",
            value="",
            placeholder=f"/path/to/MyProject{target_label}",
        )
        include_tests = st.checkbox("Include Test Projects / Test Files", value=False)
        if st.button(f"Analyze {target_label}", type="primary"):
            if not target_path_str.strip():
                st.warning(f"Provide a local path to a {target_label} file.")
            else:
                path_jobs.append((Path(target_path_str.strip()), "upload", mode_code, include_tests))

    if source_jobs or path_jobs:
        predictor = BugDetectorPredictor(config=cfg)
        outputs: list[dict[str, Any]] = []
        for fname, src_text, imode, amode in source_jobs:
            res = predictor.predict_source(
                source_code=src_text,
                file_name=fname,
                input_mode=imode,
                analysis_mode=amode,
                persist_run=True,
            )
            res["_raw_source"] = src_text
            outputs.append(res)
        for p_obj, imode, amode, inc_t in path_jobs:
            res = predictor.predict_path(
                target_path=p_obj,
                analysis_mode=amode,
                input_mode=imode,
                persist_run=True,
                include_tests=inc_t,
            )
            outputs.append(res)
        st.session_state["last_detection_outputs"] = outputs

    outputs = st.session_state.get("last_detection_outputs") or []
    if not outputs:
        return

    export_payload = [{k: v for k, v in o.items() if k != "_raw_source"} for o in outputs]
    st.download_button(
        "Export JSON Results",
        data=json.dumps(export_payload, indent=2),
        file_name="bug_detection_results_v7.json",
        mime="application/json",
    )

    for out in outputs:
        st.divider()
        ctx = out.get("analysis_context") or {}
        st.subheader(f"Target: {out['file_name']} (Run {out['run_id']})")
        st.caption(
            f"Mode: `{out.get('analysis_mode')}` | Semantic Level: `{ctx.get('semantic_level', 'syntax_only')}` | "
            f"MSBuild: `{ctx.get('msbuild_loaded', False)}` | NetAnalyzers: `{ctx.get('net_analyzers_available', False)}` | "
            f"Unresolved Ratio: `{ctx.get('unresolved_symbol_ratio', 1.0)}` | Analyzer: `{out.get('analyzer_version', 'roslyn-v7.0.0')}`"
        )

        status = out["analysis_status"]
        if status == "ANALYSIS_ERROR":
            st.error(f"ANALYSIS_ERROR: {out.get('error_message')}")
            if out.get("syntax_errors"):
                st.dataframe(pd.DataFrame(out["syntax_errors"]), width="stretch", hide_index=True)
            if out.get("_raw_source"):
                render_source_excerpt(out["_raw_source"])
            continue
        if status == "NO_METHODS":
            st.warning(out.get("error_message") or "No supported C# methods found.")
            continue

        # Class-level summary & findings
        classes = out.get("classes") or []
        class_findings = [
            {
                "Class": c["class_name"],
                "Rule": cf["rule_id"],
                "Category": cf["category"],
                "Severity": cf["severity"],
                "Line": cf["line"],
                "Message": cf["message"],
                "Evidence": cf.get("evidence", ""),
            }
            for c in classes
            for cf in (c.get("class_findings") or [])
        ]
        if class_findings:
            st.markdown("**Class-Level Findings**")
            st.dataframe(pd.DataFrame(class_findings), width="stretch", hide_index=True)

        methods = out["methods"]
        table_df = pd.DataFrame(
            [
                {
                    "Rank": m["suspicious_rank"],
                    "File": Path(str((m.get("source_location") or {}).get("file_path", m["file_name"]))).name,
                    "Class": m["class_name"],
                    "Member": f"{m['method_name']} ({m.get('member_kind', 'method')})",
                    "Lines": f"{m['start_line']}-{m['end_line']}",
                    "Prediction": m.get("prediction", m["classification"]),
                    "Category": m.get("defect_category") or "-",
                    "Probability": m.get("bug_probability", m["probability"]),
                    "Threshold": m.get("decision_threshold", m["threshold_center"]),
                    "Confidence": m.get("confidence"),
                    "Model": m["model_version"],
                }
                for m in methods
            ]
        )
        st.dataframe(table_df, width="stretch", hide_index=True)
        st.download_button(
            f"Export CSV ({Path(str(out['file_name'])).name})",
            data=table_df.to_csv(index=False),
            file_name=f"{Path(str(out['file_name'])).name}_predictions.csv",
            mime="text/csv",
            key=f"csv_{out['run_id']}",
        )

        labels = [
            f"[{m.get('prediction', m['classification'])}] {m['class_name']}.{m['method_name']} "
            f"(L{m['start_line']}-{m['end_line']}, cat={m.get('defect_category') or '-'}, "
            f"p={m.get('bug_probability', m['probability'])}, conf={m.get('confidence')})"
            for m in methods
        ]
        sel_idx = st.selectbox(
            f"Inspect Member ({Path(str(out['file_name'])).name})",
            range(len(methods)),
            format_func=lambda i: labels[i],
            key=f"sel_{out['run_id']}",
        )
        sel = methods[sel_idx]
        loc = sel.get("source_location") or {}
        src_for_display = out.get("_raw_source", "")
        if not src_for_display and loc.get("file_path") and Path(str(loc["file_path"])).exists():
            src_for_display = Path(str(loc["file_path"])).read_text(encoding="utf-8", errors="replace")

        col_code, col_ev = st.columns([3, 2])
        with col_code:
            st.caption(
                f"Signature: `{sel['method_signature']}` | File: `{loc.get('file_path', sel['file_name'])}` "
                f"Lines {sel['start_line']}-{sel['end_line']}"
            )
            render_source_excerpt(src_for_display, sel["start_line"], sel["end_line"])
        with col_ev:
            st.markdown(
                f"**Prediction:** `{sel.get('prediction', sel['classification'])}` | "
                f"**Category:** `{sel.get('defect_category') or 'None'}` | "
                f"**Probability:** `{sel.get('bug_probability', sel['probability'])}` | "
                f"**Confidence:** `{sel.get('confidence')}`"
            )
            st.caption(
                f"Threshold: `{sel.get('decision_threshold', sel['threshold_center'])}` | "
                f"Bin Empirical Rate: `{sel.get('empirical_bin_precision')}` | "
                f"Mode: `{sel.get('analysis_mode')}`"
            )
            if sel.get("clean_disclaimer"):
                st.info(sel["clean_disclaimer"])

            ev_obj = sel.get("evidence") or {}
            det_list = ev_obj.get("deterministic_findings") or []
            cand_list = ev_obj.get("candidate_pattern_findings") or []
            if det_list:
                st.markdown("**Validated Deterministic Findings**")
                st.dataframe(pd.DataFrame(det_list), width="stretch", hide_index=True)
            elif cand_list:
                st.markdown("**Advisory Roslyn/NetAnalyzers Signals**")
                st.dataframe(pd.DataFrame(cand_list), width="stretch", hide_index=True)

            sem_sigs = ev_obj.get("semantic_signals") or {}
            if sem_sigs:
                st.markdown("**Non-Zero Semantic Signals**")
                st.dataframe(
                    pd.DataFrame([{"Signal": k, "Value": v} for k, v in sem_sigs.items()]),
                    width="stretch",
                    hide_index=True,
                )

            local_ev = sel.get("local_evidence") or {}
            top_feats = local_ev.get("top_feature_contributions") or []
            if top_feats:
                st.markdown("**Top Local Feature Contributions**")
                st.dataframe(pd.DataFrame(top_feats), width="stretch", hide_index=True)


if __name__ == "__main__":
    render()
