"""Manual Evaluation page: inspect predicted BUG/CLEAN methods, mark verdicts, and compute verified precision."""

from __future__ import annotations

import csv
import io
import json
from typing import Any

import pandas as pd
import streamlit as st

from bug_detector.ml.manual_evaluation import compute_manual_evaluation_metrics
from gui.components import get_app_context, render_source_excerpt, safe_json_loads


def render() -> None:
    st.header("Manual Academic Evaluation")
    cfg, repo = get_app_context()
    packs = repo.list_manual_evaluation_packs()

    if not packs:
        st.info("No manual evaluation packs persisted yet. Run `run-v8-experiments` or `export-manual-eval` first.")
        return

    pack_ids = [p["eval_pack_id"] for p in packs]
    sel_pack = st.selectbox("Evaluation Pack", pack_ids)

    all_items = repo.query_manual_evaluations(sel_pack)
    metrics = compute_manual_evaluation_metrics(all_items, target_precision=cfg.thresholds.target_precision)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Items", metrics["total_items"])
    c2.metric("Predicted BUGs", metrics["predicted_bug_total"])
    c3.metric("Reviewed BUGs", metrics["manually_verified_bug_predictions"])
    prec_val = metrics["manually_verified_bug_precision"]
    ci = metrics["precision_wilson_95_ci"]
    prec_str = f"{prec_val * 100:.2f}%" if prec_val is not None else "Pending"
    delta_str = f"95% CI [{ci['low']*100:.1f}%, {ci['high']*100:.1f}%]" if ci else metrics["target_precision_status"]
    c4.metric("Verified BUG Precision", prec_str, delta=delta_str)

    f1, f2 = st.columns(2)
    pred_filter = f1.selectbox("Predicted Label", ["BUG", "CLEAN", "ALL"])
    verdict_filter = f2.selectbox("Evaluator Verdict", ["ALL", "PENDING", "CORRECT", "INCORRECT", "UNCLEAR"])
    items = repo.query_manual_evaluations(sel_pack, predicted_label=pred_filter, evaluator_verdict=verdict_filter)

    if items:
        df = pd.DataFrame(
            [
                {
                    "ID": it["eval_id"],
                    "Repository": it.get("repository_id") or "",
                    "Method": f"{it['class_name']}.{it['method_name']}",
                    "Lines": f"{it['start_line']}-{it['end_line']}",
                    "Predicted": it["predicted_label"],
                    "P(BUG)": it.get("bug_probability"),
                    "Confidence": it.get("confidence"),
                    "Verdict": it["evaluator_verdict"],
                    "Evaluator": it.get("evaluator_name") or "",
                }
                for it in items
            ]
        )
        st.dataframe(df, width="stretch", hide_index=True)

        sel_idx = st.selectbox(
            "Inspect Sample",
            range(len(items)),
            format_func=lambda i: (
                f"#{items[i]['eval_id']} [{items[i]['predicted_label']}] "
                f"p={items[i].get('bug_probability')} | {items[i]['class_name']}.{items[i]['method_name']} "
                f"({items[i]['evaluator_verdict']})"
            ),
        )
        sel = items[sel_idx]
        prov = safe_json_loads(sel.get("provenance_json"), {})
        ev = safe_json_loads(sel.get("evidence_json"), {})

        col_code, col_info = st.columns([3, 2])
        with col_code:
            st.caption(
                f"Repo: `{sel.get('repository_id')}` | File: `{sel['file_path']}` "
                f"Lines {sel['start_line']}-{sel['end_line']}"
            )
            render_source_excerpt(sel["source_code"], int(sel.get("start_line") or 1), int(sel.get("end_line") or 1))
        with col_info:
            st.markdown(
                f"**Predicted:** `{sel['predicted_label']}` | "
                f"**P(BUG):** `{sel.get('bug_probability')}` | "
                f"**Confidence:** `{sel.get('confidence')}` | "
                f"**Threshold:** `{sel.get('decision_threshold')}`"
            )
            st.caption(
                f"Source: `{prov.get('label_source')}` | Confidence Tier: `{prov.get('label_confidence')}` | "
                f"Ref: `{prov.get('bug_fix_reference') or 'N/A'}`"
            )
            if ev.get("dataset_evidence_summary"):
                st.markdown("**Dataset Provenance Evidence**")
                st.json(ev["dataset_evidence_summary"])
            top_feats = (ev.get("ml_local_evidence") or {}).get("top_feature_contributions") or []
            if top_feats:
                st.markdown("**Top Local ML Feature Contributions**")
                st.dataframe(pd.DataFrame(top_feats), width="stretch", hide_index=True)
            ros_list = ev.get("advisory_roslyn_findings") or []
            if ros_list:
                st.markdown("**Advisory Roslyn Signals**")
                st.dataframe(pd.DataFrame(ros_list), width="stretch", hide_index=True)

            with st.form(f"verdict_form_{sel['eval_id']}"):
                cur_v = sel["evaluator_verdict"]
                v_opts = ["PENDING", "CORRECT", "INCORRECT", "UNCLEAR"]
                new_v = st.selectbox("Evaluator Verdict", v_opts, index=v_opts.index(cur_v) if cur_v in v_opts else 0)
                eval_name = st.text_input("Evaluator Name", value=sel.get("evaluator_name") or "")
                eval_notes = st.text_area("Notes", value=sel.get("evaluator_notes") or "", height=80)
                if st.form_submit_button("Save Verdict", type="primary"):
                    repo.update_manual_evaluation_verdict(
                        eval_id=int(sel["eval_id"]),
                        evaluator_verdict=new_v,
                        evaluator_name=eval_name.strip() or None,
                        evaluator_notes=eval_notes.strip() or None,
                    )
                    st.success("Verdict saved to SQLite.")
                    st.rerun()

    st.divider()
    exp_buf = io.StringIO()
    if all_items:
        csv_cols = [
            "eval_id", "eval_pack_id", "model_version", "split_name", "sample_id",
            "repository_id", "file_path", "class_name", "method_name",
            "start_line", "end_line", "predicted_label", "bug_probability",
            "confidence", "decision_threshold", "source_code",
            "evaluator_verdict", "evaluator_name", "evaluator_notes",
        ]
        writer = csv.DictWriter(exp_buf, fieldnames=csv_cols)
        writer.writeheader()
        for it in all_items:
            writer.writerow({k: it.get(k, "") for k in csv_cols})
    col_d1, col_d2 = st.columns(2)
    col_d1.download_button(
        "Export Evaluation Results (CSV)",
        data=exp_buf.getvalue(),
        file_name=f"{sel_pack}_reviewed.csv",
        mime="text/csv",
    )
    col_d2.download_button(
        "Export Summary Metrics (JSON)",
        data=json.dumps({"metrics": metrics, "items": all_items}, indent=2),
        file_name=f"{sel_pack}_reviewed.json",
        mime="application/json",
    )


if __name__ == "__main__":
    render()
