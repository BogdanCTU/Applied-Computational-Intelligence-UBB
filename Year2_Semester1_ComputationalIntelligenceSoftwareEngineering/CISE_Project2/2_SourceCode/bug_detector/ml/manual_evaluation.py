"""Manual Academic Evaluation workflow for professor verification of BUG classifications."""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from math import sqrt
from pathlib import Path
from typing import Any

import numpy as np

from bug_detector.config.settings import AppConfig, load_config
from bug_detector.db import BugDetectorRepository, DatabaseManager
from bug_detector.explainability.local_evidence import compute_tree_path_contributions
from bug_detector.ml.calibration import apply_binary_decision

VALID_EVAL_VERDICTS = frozenset({"PENDING", "CORRECT", "INCORRECT", "UNCLEAR"})


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def wilson_confidence_interval(successes: int, total: int, z: float = 1.96) -> dict[str, float] | None:
    """Compute exact 95% Wilson score confidence interval for binomial proportions (safe for small N)."""
    if total <= 0:
        return None
    p = successes / total
    denom = 1.0 + (z * z) / total
    center = (p + (z * z) / (2.0 * total)) / denom
    half = (z * sqrt((p * (1.0 - p) + (z * z) / (4.0 * total)) / total)) / denom
    return {
        "low": round(max(0.0, center - half), 4),
        "high": round(min(1.0, center + half), 4),
    }


def _build_numbered_code(source_code: str, start_line: int = 1) -> str:
    lines = (source_code or "").splitlines()
    return "\n".join(f"{start_line + idx:4d} | {line}" for idx, line in enumerate(lines))


def generate_manual_evaluation_pack(
    bundle: dict[str, Any],
    records: list[dict[str, Any]],
    split_name: str,
    out_dir: Path,
    pack_id: str | None = None,
    max_clean_sample: int = 25,
    random_state: int = 42,
    config: AppConfig | None = None,
    persist_to_db: bool = True,
) -> dict[str, Any]:
    """
    Generate a reproducible manual evaluation pack containing ALL predicted BUG methods
    (sorted by confidence/probability) plus a controlled sample of predicted CLEAN methods,
    complete with C# code, provenance, evidence, and export files (CSV, JSON, Markdown).
    """
    cfg = config or load_config()
    out_dir.mkdir(parents=True, exist_ok=True)
    eval_pack_id = pack_id or f"{bundle['model_version']}_{split_name}"
    thr = float(bundle.get("decision_threshold", bundle.get("threshold_center", 0.5)))

    pipe = bundle["feature_pipeline"]
    est = bundle["estimator"]
    X_mat, _ = pipe.transform(records)
    probs = est.predict_proba(X_mat)[:, 1]
    feature_names = pipe.get_feature_names()
    group_map = pipe.get_feature_group_map()

    bug_entries: list[dict[str, Any]] = []
    clean_entries: list[dict[str, Any]] = []

    for idx, (rec, prob_val) in enumerate(zip(records, probs)):
        p = float(prob_val)
        verdict, conf = apply_binary_decision(p, thr)
        local_ev = compute_tree_path_contributions(
            estimator=est,
            X_row=X_mat[idx],
            feature_names=feature_names,
            group_map=group_map,
            top_k=cfg.inference.top_local_evidence_count,
        )
        ev_payload = {
            "ml_local_evidence": local_ev,
            "advisory_roslyn_findings": rec.get("deterministic_findings") or [],
            "dataset_evidence_summary": rec.get("evidence_summary") or {},
        }
        prov_payload = {
            "sample_id": rec.get("sample_id"),
            "repository_id": rec.get("repository_id"),
            "repository_url": rec.get("repository_url"),
            "commit_sha": rec.get("commit_sha"),
            "parent_commit_sha": rec.get("parent_commit_sha"),
            "file_path": rec.get("file_path"),
            "class_name": rec.get("class_name"),
            "method_name": rec.get("method_name"),
            "method_signature": rec.get("method_signature"),
            "label_source": rec.get("label_source"),
            "label_confidence": rec.get("label_confidence", "standard"),
            "verification_status": rec.get("verification_status"),
            "bug_type": rec.get("bug_type"),
            "bug_fix_reference": rec.get("bug_fix_reference"),
            "commit_message": rec.get("commit_message"),
        }
        entry = {
            "eval_pack_id": eval_pack_id,
            "sample_id": rec.get("sample_id"),
            "run_id": None,
            "model_version": bundle["model_version"],
            "split_name": split_name,
            "repository_id": rec.get("repository_id") or "",
            "file_path": rec.get("file_path") or "",
            "class_name": rec.get("class_name") or "",
            "method_name": rec.get("method_name") or "",
            "start_line": int(rec.get("start_line") or 1),
            "end_line": int(rec.get("end_line") or 1),
            "source_code": rec.get("source_code") or "",
            "predicted_label": verdict,
            "bug_probability": round(p, 4),
            "confidence": round(conf, 4),
            "decision_threshold": round(thr, 4),
            "provenance": prov_payload,
            "evidence": ev_payload,
            "ground_truth_label": int(rec["label"]) if "label" in rec and rec["label"] is not None else None,
            "evaluator_verdict": "PENDING",
            "evaluator_name": "",
            "evaluator_notes": "",
        }
        if verdict == "BUG":
            bug_entries.append(entry)
        else:
            clean_entries.append(entry)

    bug_entries.sort(key=lambda e: float(e["bug_probability"]), reverse=True)
    if max_clean_sample > 0 and len(clean_entries) > max_clean_sample:
        rng = np.random.default_rng(random_state)
        chosen_idx = sorted(rng.choice(len(clean_entries), size=max_clean_sample, replace=False).tolist())
        clean_entries = [clean_entries[i] for i in chosen_idx]

    selected_items = bug_entries + clean_entries
    for seq, item in enumerate(selected_items, start=1):
        item["review_index"] = seq

    if persist_to_db:
        repo = BugDetectorRepository(DatabaseManager(cfg.db_path))
        repo.save_manual_evaluation_pack(eval_pack_id, selected_items)
        # Re-read with assigned eval_ids
        persisted = repo.query_manual_evaluations(eval_pack_id)
        by_sid = {(p.get("sample_id"), p["method_name"], p["start_line"]): p["eval_id"] for p in persisted}
        for item in selected_items:
            item["eval_id"] = by_sid.get((item.get("sample_id"), item["method_name"], item["start_line"]))

    csv_path = out_dir / "academic_manual_evaluation_pack.csv"
    json_path = out_dir / "academic_manual_evaluation_pack.json"
    md_path = out_dir / "academic_manual_evaluation_guide.md"

    csv_fields = [
        "review_index", "eval_id", "eval_pack_id", "model_version", "split_name",
        "sample_id", "repository_id", "file_path", "class_name", "method_name",
        "start_line", "end_line", "predicted_label", "bug_probability", "confidence",
        "decision_threshold", "label_source", "label_confidence", "bug_type",
        "bug_fix_reference", "top_ml_evidence", "advisory_roslyn_findings",
        "source_code", "evaluator_verdict", "evaluator_name", "evaluator_notes",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=csv_fields)
        writer.writeheader()
        for item in selected_items:
            prov = item["provenance"]
            ev = item["evidence"]
            top_feats = [
                f"{t['feature']}={t['feature_value']} ({t['contribution']:+.4f})"
                for t in (ev["ml_local_evidence"].get("top_feature_contributions") or [])[:5]
            ]
            ros_rules = [
                f"{f.get('rule_id')}@L{f.get('line')}: {f.get('message')}"
                for f in (ev.get("advisory_roslyn_findings") or [])
            ]
            writer.writerow(
                {
                    "review_index": item["review_index"],
                    "eval_id": item.get("eval_id", ""),
                    "eval_pack_id": eval_pack_id,
                    "model_version": item["model_version"],
                    "split_name": split_name,
                    "sample_id": item.get("sample_id") or "",
                    "repository_id": item["repository_id"],
                    "file_path": item["file_path"],
                    "class_name": item["class_name"],
                    "method_name": item["method_name"],
                    "start_line": item["start_line"],
                    "end_line": item["end_line"],
                    "predicted_label": item["predicted_label"],
                    "bug_probability": item["bug_probability"],
                    "confidence": item["confidence"],
                    "decision_threshold": item["decision_threshold"],
                    "label_source": prov.get("label_source") or "",
                    "label_confidence": prov.get("label_confidence") or "",
                    "bug_type": prov.get("bug_type") or "",
                    "bug_fix_reference": prov.get("bug_fix_reference") or "",
                    "top_ml_evidence": "; ".join(top_feats),
                    "advisory_roslyn_findings": "; ".join(ros_rules),
                    "source_code": item["source_code"],
                    "evaluator_verdict": "PENDING",
                    "evaluator_name": "",
                    "evaluator_notes": "",
                }
            )

    json_payload = {
        "eval_pack_id": eval_pack_id,
        "generated_at": _utc_now(),
        "model_version": bundle["model_version"],
        "split_name": split_name,
        "decision_threshold": round(thr, 4),
        "total_items": len(selected_items),
        "predicted_bug_count": len(bug_entries),
        "sampled_clean_count": len(clean_entries),
        "instructions": (
            "Inspect each C# method and mark evaluator_verdict as CORRECT (confirmed defect matches predicted BUG, or no defect for CLEAN), "
            "INCORRECT (false positive on predicted BUG, or missed defect on predicted CLEAN), or UNCLEAR. "
            "Do not modify predicted_label or source_code. Then run `python -m bug_detector score-manual-eval --input <file>`."
        ),
        "items": selected_items,
    }
    json_path.write_text(json.dumps(json_payload, indent=2), encoding="utf-8")

    md_lines = [
        f"# Academic Manual Evaluation Pack — `{eval_pack_id}`",
        "",
        f"- **Model Version:** `{bundle['model_version']}` (`{bundle.get('algorithm')}`)",
        f"- **Evaluation Partition:** `{split_name}` (completely unseen by training and threshold tuning)",
        f"- **Decision Threshold:** `{thr:.4f}` (`BUG` if `P(BUG) >= {thr:.4f}` else `CLEAN`)",
        f"- **Predicted `BUG` Methods Included (All):** `{len(bug_entries)}`",
        f"- **Sampled Predicted `CLEAN` Methods Included:** `{len(clean_entries)}`",
        "",
        "## Instructions for Professor / Manual Evaluator",
        "",
        "1. Review each method below (either in this guide, in `academic_manual_evaluation_pack.csv`, or interactively in the Streamlit **Manual Evaluation** page).",
        "2. Record `CORRECT`, `INCORRECT`, or `UNCLEAR` in `evaluator_verdict`.",
        "3. Score the reviewed file with:",
        "   ```bash",
        "   PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector score-manual-eval --input 3_TestResults/v8/academic_manual_evaluation_pack.csv",
        "   ```",
        "",
        "---",
        "",
        "## Predicted `BUG` Methods for Verification",
        "",
    ]
    for item in bug_entries:
        prov = item["provenance"]
        ev = item["evidence"]
        top_feats = ev["ml_local_evidence"].get("top_feature_contributions") or []
        ros = ev.get("advisory_roslyn_findings") or []
        md_lines.extend(
            [
                f"### #{item['review_index']} — `{item['class_name']}.{item['method_name']}` (`{item['repository_id']}`)",
                "",
                f"- **Predicted:** `BUG` | **P(BUG):** `{item['bug_probability']:.4f}` | **Confidence Margin:** `{item['confidence']:.4f}`",
                f"- **Provenance:** `{item['file_path']}` (L{item['start_line']}-{item['end_line']}) | Source: `{prov.get('label_source')}` | Ref: `{prov.get('bug_fix_reference') or 'N/A'}`",
                f"- **Dataset Evidence:** `{json.dumps(ev.get('dataset_evidence_summary') or {})}`",
                f"- **Top ML Features:** " + (", ".join(f"`{t['feature']}={t['feature_value']}` ({t['contribution']:+.4f})" for t in top_feats[:5]) or "None"),
                f"- **Advisory Roslyn Signals:** " + (", ".join(f"`{r.get('rule_id')}`@L{r.get('line')}" for r in ros) or "None"),
                "- **Evaluator Verdict:** `[ ] CORRECT`  `[ ] INCORRECT`  `[ ] UNCLEAR`  | **Notes:** _______________",
                "",
                "```csharp",
                _build_numbered_code(item["source_code"], item["start_line"]),
                "```",
                "",
            ]
        )

    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    return {
        "eval_pack_id": eval_pack_id,
        "total_items": len(selected_items),
        "predicted_bug_count": len(bug_entries),
        "sampled_clean_count": len(clean_entries),
        "csv_path": str(csv_path),
        "json_path": str(json_path),
        "markdown_path": str(md_path),
    }


def compute_manual_evaluation_metrics(
    items: list[dict[str, Any]],
    target_precision: float = 0.75,
) -> dict[str, Any]:
    """Calculate manually verified BUG precision, Wilson 95% CI, and verification counts."""
    bug_items = [it for it in items if str(it.get("predicted_label")).upper() == "BUG"]
    clean_items = [it for it in items if str(it.get("predicted_label")).upper() == "CLEAN"]

    def _count_verdicts(sub: list[dict[str, Any]]) -> dict[str, int]:
        c = {"CORRECT": 0, "INCORRECT": 0, "UNCLEAR": 0, "PENDING": 0}
        for it in sub:
            v = str(it.get("evaluator_verdict") or "PENDING").strip().upper()
            if v not in c:
                v = "PENDING"
            c[v] += 1
        return c

    bug_v = _count_verdicts(bug_items)
    clean_v = _count_verdicts(clean_items)

    decided_bugs = bug_v["CORRECT"] + bug_v["INCORRECT"]
    decided_cleans = clean_v["CORRECT"] + clean_v["INCORRECT"]

    verified_bug_precision = round(bug_v["CORRECT"] / decided_bugs, 4) if decided_bugs > 0 else None
    ci95 = wilson_confidence_interval(bug_v["CORRECT"], decided_bugs) if decided_bugs > 0 else None

    if decided_bugs == 0:
        target_status = "PENDING_MANUAL_REVIEW"
    elif verified_bug_precision is not None and verified_bug_precision >= target_precision:
        target_status = "MET"
    else:
        target_status = "NOT_MET"

    decided_total = decided_bugs + decided_cleans
    overall_accuracy = (
        round((bug_v["CORRECT"] + clean_v["CORRECT"]) / decided_total, 4)
        if decided_total > 0
        else None
    )

    return {
        "total_items": len(items),
        "predicted_bug_total": len(bug_items),
        "predicted_clean_total": len(clean_items),
        "bug_verdicts": bug_v,
        "clean_verdicts": clean_v,
        "manually_verified_bug_predictions": decided_bugs,
        "confirmed_true_positives": bug_v["CORRECT"],
        "confirmed_false_positives": bug_v["INCORRECT"],
        "manually_verified_bug_precision": verified_bug_precision,
        "precision_wilson_95_ci": ci95,
        "manually_verified_clean_predictions": decided_cleans,
        "manually_verified_overall_accuracy": overall_accuracy,
        "target_precision": target_precision,
        "target_precision_status": target_status,
    }


def score_manual_evaluation_file(
    reviewed_path: Path,
    config: AppConfig | None = None,
    persist: bool = True,
    target_precision: float = 0.75,
) -> dict[str, Any]:
    """Load professor-reviewed CSV or JSON results, persist verdicts if matching DB IDs, and report precision."""
    cfg = config or load_config()
    p = Path(reviewed_path)
    if not p.exists():
        raise FileNotFoundError(f"Manual evaluation file not found: {p}")

    if p.suffix.lower() == ".json":
        payload = json.loads(p.read_text(encoding="utf-8"))
        items = payload.get("items", payload) if isinstance(payload, dict) else list(payload)
    else:
        with p.open("r", encoding="utf-8", newline="") as fh:
            items = list(csv.DictReader(fh))

    for it in items:
        v = str(it.get("evaluator_verdict") or "PENDING").strip().upper()
        if v not in VALID_EVAL_VERDICTS:
            raise ValueError(f"Invalid evaluator_verdict '{v}' in {p}")
        it["evaluator_verdict"] = v

    if persist:
        repo = BugDetectorRepository(DatabaseManager(cfg.db_path))
        for it in items:
            eid = it.get("eval_id")
            if eid not in (None, ""):
                repo.update_manual_evaluation_verdict(
                    eval_id=int(eid),
                    evaluator_verdict=it["evaluator_verdict"],
                    evaluator_name=str(it.get("evaluator_name") or "").strip() or None,
                    evaluator_notes=str(it.get("evaluator_notes") or "").strip() or None,
                )

    summary = compute_manual_evaluation_metrics(items, target_precision=target_precision)
    summary["source_file"] = str(p)
    summary["scored_at"] = _utc_now()
    return summary
