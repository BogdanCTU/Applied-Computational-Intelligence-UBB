"""Manual dataset label annotation export/import workflow (never fabricates human labels)."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from bug_detector.config.settings import AppConfig, load_config
from bug_detector.db import BugDetectorRepository, DatabaseManager

VALID_ANNOTATION_VERDICTS = frozenset(
    {"CONFIRMED_BUG", "CONFIRMED_CLEAN", "REJECTED_NOISE", "OUT_OF_SCOPE", "PENDING"}
)


def export_annotation_queue(
    dataset_version: str,
    output_dir: Path,
    limit: int = 100,
    config: AppConfig | None = None,
    split_partition: str | None = None,
) -> dict[str, Path]:
    """Export dataset samples with evidence & provenance for human label verification."""
    cfg = config or load_config()
    repo = BugDetectorRepository(DatabaseManager(cfg.db_path))
    clauses = ["s.dataset_version = ?"]
    params: list[Any] = [dataset_version]
    if split_partition:
        clauses.append("s.split_partition = ?")
        params.append(split_partition)

    with repo.db.connect() as conn:
        rows = conn.execute(
            f"""
            SELECT s.*, r.repository_url, b.raw_source
            FROM dataset_samples s
            JOIN repositories r ON r.repository_id = s.repository_id
            JOIN source_blobs b ON b.source_hash = s.source_hash
            WHERE {' AND '.join(clauses)}
            ORDER BY CASE WHEN s.label = 1 THEN 0 ELSE 1 END,
                     CASE WHEN s.manual_verification_status = 'pending' THEN 0 ELSE 1 END,
                     s.sample_id
            LIMIT ?
            """,
            [*params, int(limit)],
        ).fetchall()

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / f"{dataset_version}_annotation_queue.csv"
    json_path = out_dir / f"{dataset_version}_annotation_queue.json"

    items: list[dict[str, Any]] = []
    for r in rows:
        d = dict(r)
        ev_sum = {}
        try:
            ev_sum = json.loads(d.get("evidence_summary_json") or "{}")
        except Exception:
            ev_sum = {}
        items.append(
            {
                "sample_id": d["sample_id"],
                "dataset_version": d["dataset_version"],
                "split_partition": d["split_partition"],
                "repository_id": d["repository_id"],
                "repository_url": d["repository_url"],
                "commit_sha": d["commit_sha"],
                "file_path": d["file_path"],
                "class_name": d["class_name"],
                "method_name": d["method_name"],
                "proposed_label": "BUG" if int(d["label"]) == 1 else "CLEAN",
                "bug_type": d["bug_type"],
                "label_source": d["label_source"],
                "label_confidence": d.get("label_confidence", "standard"),
                "verification_status": d["verification_status"],
                "manual_verification_status": d.get("manual_verification_status", "pending"),
                "bug_fix_reference": d.get("bug_fix_reference") or "",
                "commit_message": d.get("commit_message") or "",
                "evidence_summary": ev_sum,
                "source_code": d["raw_source"],
                "manual_verdict": "PENDING",
                "reviewer_name": "",
                "notes": "",
            }
        )

    fieldnames = [
        "sample_id", "dataset_version", "split_partition", "repository_id",
        "commit_sha", "file_path", "class_name", "method_name",
        "proposed_label", "bug_type", "label_source", "label_confidence",
        "verification_status", "manual_verification_status", "bug_fix_reference",
        "commit_message", "evidence_summary", "source_code",
        "manual_verdict", "reviewer_name", "notes",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for it in items:
            row_csv = {k: it[k] for k in fieldnames}
            row_csv["evidence_summary"] = json.dumps(it["evidence_summary"], ensure_ascii=False)
            writer.writerow(row_csv)

    json_path.write_text(json.dumps(items, indent=2), encoding="utf-8")
    return {"csv": csv_path, "json": json_path}


def import_manual_annotations(
    input_path: Path,
    reviewer_name: str | None = None,
    config: AppConfig | None = None,
) -> dict[str, Any]:
    """Import human-reviewed annotation verdicts from CSV or JSON into SQLite."""
    cfg = config or load_config()
    repo = BugDetectorRepository(DatabaseManager(cfg.db_path))
    p = Path(input_path)
    if not p.exists():
        raise FileNotFoundError(f"Annotation file not found: {p}")

    if p.suffix.lower() == ".json":
        rows = json.loads(p.read_text(encoding="utf-8"))
    else:
        with p.open("r", encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))

    applied = 0
    skipped_pending = 0
    counts: dict[str, int] = {}
    for row in rows:
        verdict = str(row.get("manual_verdict") or "PENDING").strip().upper()
        if verdict not in VALID_ANNOTATION_VERDICTS:
            raise ValueError(f"Invalid manual_verdict '{verdict}' for sample {row.get('sample_id')}")
        counts[verdict] = counts.get(verdict, 0) + 1
        if verdict == "PENDING":
            skipped_pending += 1
            continue
        rev = (str(row.get("reviewer_name") or "").strip()) or (reviewer_name or "human_reviewer")
        repo.upsert_manual_annotation(
            sample_id=str(row["sample_id"]),
            dataset_version=str(row["dataset_version"]),
            reviewer_name=rev,
            verdict=verdict,
            notes=str(row.get("notes") or "").strip() or None,
        )
        applied += 1

    return {
        "total_rows": len(rows),
        "applied_human_verdicts": applied,
        "pending_rows": skipped_pending,
        "verdict_counts": counts,
    }
