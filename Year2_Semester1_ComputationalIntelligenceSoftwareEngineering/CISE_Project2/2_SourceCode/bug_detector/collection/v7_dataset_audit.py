"""Forensic dataset audit of v6.0.0 corpus and repo isolation check for v7.0.0."""

from __future__ import annotations

import json
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from bug_detector.collection.filters import (
    classify_diff_defect_category_v7,
    is_inferredbugs_diff_verified_v7,
    is_test_or_generated_method,
    is_ui_or_cosmetic_commit,
    strip_comments_and_attributes_body,
)
from bug_detector.config.settings import AppConfig, load_config
from bug_detector.logging_utils import get_logger

logger = get_logger(__name__)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def run_forensic_dataset_audit_v6(config: AppConfig | None = None) -> dict[str, Any]:
    """
    Reproducibly audit the entire v6.0.0 dataset (`4,707` methods across `351` repos)
    and write `3_TestResults/v7/forensic_dataset_audit_v6.json`.
    """
    cfg = config or load_config()
    if not cfg.db_path.exists():
        raise FileNotFoundError(f"Database not found: {cfg.db_path}")

    conn = sqlite3.connect(str(cfg.db_path))
    conn.row_factory = sqlite3.Row
    try:
        rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT s.sample_id, s.repository_id, s.commit_sha, s.file_path,
                       s.class_name, s.method_name, s.label, s.label_source,
                       s.verification_status, s.bug_type, s.pair_id, s.source_hash,
                       s.structural_hash, s.split_partition,
                       b.raw_source, c.commit_message
                FROM dataset_samples s
                JOIN source_blobs b ON b.source_hash = s.source_hash
                LEFT JOIN commits c ON c.repository_id = s.repository_id AND c.commit_sha = s.commit_sha
                WHERE s.dataset_version = 'v6.0.0'
                ORDER BY s.sample_id
                """
            ).fetchall()
        ]
        rw6_repos = {
            str(r[0])
            for r in conn.execute(
                "SELECT DISTINCT repository_id FROM dataset_samples WHERE dataset_version = 'real_world_eval_v6.0.0'"
            ).fetchall()
        }
    finally:
        conn.close()

    by_pair: dict[str, dict[int, dict[str, Any]]] = {}
    source_counts = Counter()
    bug_type_counts = Counter()
    bug_type_repos: dict[str, set[str]] = {}
    test_contaminated = Counter()
    hash_to_labels: dict[str, set[int]] = {}
    repo_splits: dict[str, set[str]] = {}

    for r in rows:
        lbl = int(r["label"])
        ls = str(r["label_source"])
        bt = str(r["bug_type"])
        repo = str(r["repository_id"])
        source_counts[ls] += 1
        if lbl == 1:
            bug_type_counts[bt] += 1
            bug_type_repos.setdefault(bt, set()).add(repo)
        if is_test_or_generated_method(str(r["file_path"]), str(r["raw_source"])):
            test_contaminated[ls] += 1
        hash_to_labels.setdefault(str(r["source_hash"]), set()).add(lbl)
        repo_splits.setdefault(repo, set()).add(str(r["split_partition"]))
        if r.get("pair_id"):
            by_pair.setdefault(str(r["pair_id"]), {})[lbl] = r

    conflicting_hashes = [h for h, s in hash_to_labels.items() if len(s) > 1]
    split_leaking_repos = [rp for rp, parts in repo_splits.items() if len(parts) > 1]
    orphaned_pairs = sum(1 for d in by_pair.values() if len(d) != 2)

    gh_reclass = Counter()
    gh_reasons = Counter()
    gh_null_mislabeled_if_only = 0
    gh_null_true = 0
    ui_cosmetic_count = 0
    ib_recheck = Counter()
    identical_stripped_pairs = 0

    for pid, pair in by_pair.items():
        if 1 not in pair or 0 not in pair:
            continue
        bug, fix = pair[1], pair[0]
        if strip_comments_and_attributes_body(bug["raw_source"]) == strip_comments_and_attributes_body(fix["raw_source"]):
            identical_stripped_pairs += 1
        if bug["label_source"] == "github_bugfix_commit":
            cmsg = str(fix.get("commit_message") or bug.get("commit_message") or "")
            if is_ui_or_cosmetic_commit(cmsg):
                ui_cosmetic_count += 1
            cat, ok_v7, reason = classify_diff_defect_category_v7(cmsg, bug["raw_source"], fix["raw_source"])
            gh_reclass[cat if ok_v7 else f"EXCLUDED:{reason}"] += 1
            gh_reasons[reason] += 1
            if bug["bug_type"] == "NULL_DEREFERENCE":
                if ok_v7 and cat == "NULL_DEREFERENCE":
                    gh_null_true += 1
                else:
                    gh_null_mislabeled_if_only += 1
        elif bug["label_source"] == "inferredbugs_infersharp":
            ok_ib, ib_reason = is_inferredbugs_diff_verified_v7(bug["bug_type"], bug["raw_source"], fix["raw_source"])
            ib_recheck[ib_reason if not ok_ib else f"VERIFIED:{bug['bug_type']}"] += 1

    # Check permanent exclusion list for v6 real-world eval repos
    manifest_v6 = cfg.project_root / "1_Database" / "Datasets" / "v6" / "real_world_eval_repos_manifest.json"
    if manifest_v6.exists():
        rw6_manifest_repos = set(json.loads(manifest_v6.read_text(encoding="utf-8")).get("locked_repositories", []))
        rw6_repos |= rw6_manifest_repos

    v6_repos = {str(r["repository_id"]) for r in rows}
    v6_vs_rw6_overlap = sorted(v6_repos & rw6_repos)

    specialist_readiness = {
        bt: {
            "v6_positive_count": int(cnt),
            "v6_repo_count": len(bug_type_repos.get(bt, set())),
            "meets_gate_40pos_15repos": bool(cnt >= 40 and len(bug_type_repos.get(bt, set())) >= 15),
        }
        for bt, cnt in sorted(bug_type_counts.items(), key=lambda kv: -kv[1])
    }

    report: dict[str, Any] = {
        "audit_version": "v7.0.0_audit_of_v6.0.0",
        "generated_at": _utc_now(),
        "v6_summary": {
            "total_samples": len(rows),
            "bug_count": sum(1 for r in rows if int(r["label"]) == 1),
            "clean_count": sum(1 for r in rows if int(r["label"]) == 0),
            "repository_count": len(v6_repos),
            "complete_pairs": sum(1 for d in by_pair.values() if len(d) == 2),
            "orphaned_pairs": orphaned_pairs,
            "conflicting_source_hashes": len(conflicting_hashes),
            "split_leaking_repos": len(split_leaking_repos),
            "identical_stripped_pairs": identical_stripped_pairs,
            "v6_vs_rw6_repo_overlap": len(v6_vs_rw6_overlap),
            "test_contaminated_counts": dict(test_contaminated),
            "label_source_distribution": dict(source_counts),
        },
        "v6_label_noise_findings": {
            "github_null_dereference_true_null_diff": gh_null_true,
            "github_null_dereference_mislabeled_via_if_regex": gh_null_mislabeled_if_only,
            "github_ui_or_cosmetic_commits": ui_cosmetic_count,
            "github_v7_strict_reclassification": dict(gh_reclass),
            "github_v7_verification_reasons": dict(gh_reasons),
            "inferredbugs_v7_strict_recheck": dict(ib_recheck),
        },
        "v6_defect_category_specialist_readiness": specialist_readiness,
        "permanently_excluded_rw6_repos_count": len(rw6_repos),
        "permanently_excluded_rw6_repos": sorted(rw6_repos),
    }

    out_path = cfg.project_root / "3_TestResults" / "v7" / "forensic_dataset_audit_v6.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    logger.info("Saved forensic v6 audit report -> %s", out_path)
    return report
