"""Reproducible Phase I forensic dataset audit for CISE v5.0.0."""

from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from bug_detector.collection.filters import (
    TEST_ASSERT_RE,
    TEST_ATTR_RE,
    compute_added_removed_lines,
    is_inferredbugs_diff_verified,
    is_non_production_path,
    strip_comments_and_attributes_body,
)
from bug_detector.config.settings import AppConfig, load_config


def run_forensic_dataset_audit(
    config: AppConfig | None = None,
    output_path: Path | None = None,
) -> dict[str, Any]:
    """
    Perform a reproducible forensic audit of the v5.0.0 dataset, SQLite store,
    raw Microsoft InferredBugs records, and v5.0.0 error analysis.
    """
    cfg = config or load_config()
    root = cfg.project_root
    v5_parquet = root / "1_Database" / "Datasets" / "v5" / "csharp_bug_detection_v5.0.0.parquet"
    v5_db = root / "1_Database" / "SQLite" / "bug_detector_v5.db"
    v5_err_path = root / "3_TestResults" / "v5" / "error_analysis.json"
    ib_root = cfg.external_dir / "InferredBugs" / "inferredbugs" / "csharp"

    df = pd.read_parquet(v5_parquet)
    conn = sqlite3.connect(str(v5_db))
    try:
        db_df = pd.read_sql_query(
            "SELECT sample_id, split_partition, extraction_mode FROM dataset_samples WHERE dataset_version = 'v5.0.0'",
            conn,
        )
    finally:
        conn.close()

    df = df.merge(db_df, on="sample_id", how="left", suffixes=("", "_db"))
    if "split_partition_db" in df.columns:
        df["split_partition"] = df["split_partition_db"].fillna(df["split_partition"])
        df = df.drop(columns=["split_partition_db"])

    # 1. Test / Mock / Demo / Sample / Generated contamination across all sources
    contamination_by_source: dict[str, dict[str, Any]] = {}
    for src, grp in df.groupby("label_source"):
        path_hits = grp["file_path"].fillna("").apply(is_non_production_path)
        attr_hits = grp["source_code"].fillna("").apply(lambda s: bool(TEST_ATTR_RE.search(s)))
        assert_hits = grp["source_code"].fillna("").apply(lambda s: bool(TEST_ASSERT_RE.search(s)))
        any_hits = path_hits | attr_hits
        contamination_by_source[str(src)] = {
            "total": int(len(grp)),
            "path_non_production_count": int(path_hits.sum()),
            "path_non_production_pct": round(float(100.0 * path_hits.mean()), 2),
            "test_attribute_count": int(attr_hits.sum()),
            "assertion_count": int(assert_hits.sum()),
            "any_test_or_nonprod_count": int(any_hits.sum()),
            "any_test_or_nonprod_pct": round(float(100.0 * any_hits.mean()), 2),
        }

    # 2. Pair completeness & orphan analysis
    paired = df[df["pair_id"].notna()]
    pair_stats = paired.groupby("pair_id")["label"].agg(["count", "nunique"])
    complete_pairs = int(((pair_stats["count"] == 2) & (pair_stats["nunique"] == 2)).sum())
    orphan_ids = set(pair_stats[pair_stats["count"] == 1].index)
    orphan_rows = paired[paired["pair_id"].isin(orphan_ids)]
    orphan_by_source = {str(k): int(v) for k, v in Counter(orphan_rows["label_source"]).items()}

    # 3. Leakage / hash / repo-name checks
    repo_by_short: dict[str, set[str]] = defaultdict(set)
    for rid in df["repository_id"].unique():
        repo_by_short[str(rid).split("/")[-1].lower()].add(str(rid))
    short_repo_collisions = {k: sorted(v) for k, v in repo_by_short.items() if len(v) > 1}

    sh_cross_split = int((df.groupby("structural_hash")["split_partition"].nunique() > 1).sum())
    sh_cross_label = int((df.groupby("structural_hash")["label"].nunique() > 1).sum())
    nh_cross_split = int((df.groupby("source_hash")["split_partition"].nunique() > 1).sum())
    nh_cross_label = int((df.groupby("source_hash")["label"].nunique() > 1).sum())

    # 4. Forensic audit of v5.0.0 InferredBugs complete pairs (1,166 pairs)
    ib = df[df["label_source"].isin(["inferredbugs_infersharp", "inferredbugs_post_fix"])]
    ib_b = ib[ib["label"] == 1].set_index("pair_id")
    ib_a = ib[ib["label"] == 0].set_index("pair_id")
    common_ib_pairs = sorted(set(ib_b.index) & set(ib_a.index))

    ib_pair_audit_counts: Counter[str] = Counter()
    ib_mismatch_before = 0
    ib_mismatch_after = 0
    ib_sig_changed = 0
    ib_body_identical = 0

    ws_norm = lambda s: re.sub(r"\s+", " ", s or "").strip()

    for pid in common_ib_pairs:
        b = ib_b.loc[pid]
        a = ib_a.loc[pid]
        rest = str(pid)[3:]
        repo_name, bug_id = rest.rsplit("_", 1)
        bdir = ib_root / repo_name / bug_id
        qualifier = ""
        if bdir.exists():
            bj = bdir / "bug.json"
            if bj.exists():
                qualifier = str(json.loads(bj.read_text(encoding="utf-8", errors="replace")).get("qualifier", ""))
            mb_txt = (bdir / "method_before.txt").read_text(encoding="utf-8", errors="replace").strip() if (bdir / "method_before.txt").exists() else ""
            ma_txt = (bdir / "method_after.txt").read_text(encoding="utf-8", errors="replace").strip() if (bdir / "method_after.txt").exists() else ""
            if mb_txt and ws_norm(mb_txt)[:80] not in ws_norm(b["source_code"]) and ws_norm(b["source_code"])[:80] not in ws_norm(mb_txt):
                ib_mismatch_before += 1
            if ma_txt and ws_norm(ma_txt)[:80] not in ws_norm(a["source_code"]) and ws_norm(a["source_code"])[:80] not in ws_norm(ma_txt):
                ib_mismatch_after += 1

        if b["method_signature"] != a["method_signature"]:
            ib_sig_changed += 1
        if strip_comments_and_attributes_body(b["source_code"]) == strip_comments_and_attributes_body(a["source_code"]):
            ib_body_identical += 1

        ok, reason = is_inferredbugs_diff_verified(str(b["bug_type"]), str(b["source_code"]), str(a["source_code"]), qualifier)
        ib_pair_audit_counts[f"{b['bug_type']}::{reason}"] += 1

    # 5. Raw InferredBugs 2,891 directory audit
    raw_ib_stats: Counter[str] = Counter()
    raw_ib_verified_by_type: Counter[str] = Counter()
    raw_ib_verified_repos: set[str] = set()
    if ib_root.exists():
        for rdir in sorted(ib_root.iterdir()):
            if not rdir.is_dir():
                continue
            for bdir in sorted(rdir.iterdir()):
                if not bdir.is_dir():
                    continue
                raw_ib_stats["total_raw_records"] += 1
                bj = bdir / "bug.json"
                mbp = bdir / "method_before.txt"
                map_ = bdir / "method_after.txt"
                if not (bj.exists() and mbp.exists() and map_.exists()):
                    raw_ib_stats["missing_files"] += 1
                    continue
                binfo = json.loads(bj.read_text(encoding="utf-8", errors="replace"))
                frel = str(binfo.get("file", ""))
                btype = str(binfo.get("bug_type", ""))
                qual = str(binfo.get("qualifier", ""))
                mb = mbp.read_text(encoding="utf-8", errors="replace").strip()
                ma = map_.read_text(encoding="utf-8", errors="replace").strip()
                if not mb or not ma or mb == ma:
                    raw_ib_stats["empty_or_identical"] += 1
                    continue
                if is_non_production_path(frel) or TEST_ATTR_RE.search(mb) or TEST_ATTR_RE.search(ma):
                    raw_ib_stats["test_or_nonprod_or_generated"] += 1
                    continue
                ok, reason = is_inferredbugs_diff_verified(btype, mb, ma, qual)
                if ok:
                    raw_ib_verified_by_type[btype] += 1
                    raw_ib_verified_repos.add(rdir.name)
                else:
                    raw_ib_stats[reason] += 1

    # 6. Concrete forensic examples from v5.0.0 top false positives
    concrete_fp_cases: list[dict[str, Any]] = []
    if v5_err_path.exists():
        err_data = json.loads(v5_err_path.read_text(encoding="utf-8"))
        for item in err_data.get("highest_confidence_false_positives", [])[:15]:
            sid = item["sample_id"]
            pid = sid.rsplit("_", 1)[0]
            rest = pid[3:]
            repo_name, bug_id = rest.rsplit("_", 1)
            bdir = ib_root / repo_name / bug_id
            bjson = json.loads((bdir / "bug.json").read_text(encoding="utf-8", errors="replace")) if (bdir / "bug.json").exists() else {}
            cjson = json.loads((bdir / "commit_info.json").read_text(encoding="utf-8", errors="replace")) if (bdir / "commit_info.json").exists() else {}
            row_b = df[df["sample_id"] == f"{pid}_bug"]
            row_a = df[df["sample_id"] == f"{pid}_fix"]
            findings: list[str] = []
            if is_non_production_path(item["file_path"]):
                findings.append("test_or_nonprod_file")
            if bjson.get("bug_type") == "DOTNET_RESOURCE_LEAK" and "Leaked resource return of type" in str(bjson.get("qualifier", "")):
                findings.append("ownership_transfer_return_fp")
            if bjson.get("bug_type") == "DOTNET_RESOURCE_LEAK" and "Leaked resource this." in str(bjson.get("qualifier", "")):
                findings.append("ownership_transfer_field_fp")
            if not len(row_b):
                findings.append("orphaned_half_pair_missing_bug")
            diff_preview: list[str] = []
            if len(row_b) and len(row_a):
                added, removed = compute_added_removed_lines(str(row_b.iloc[0]["source_code"]), str(row_a.iloc[0]["source_code"]))
                diff_preview = [f"- {l}" for l in removed[:4]] + [f"+ {l}" for l in added[:4]]
                ok, reason = is_inferredbugs_diff_verified(str(bjson.get("bug_type", "")), str(row_b.iloc[0]["source_code"]), str(row_a.iloc[0]["source_code"]), str(bjson.get("qualifier", "")))
                if not ok:
                    findings.append(reason)
                if bdir.exists() and (bdir / "method_after.txt").exists():
                    ma_raw = (bdir / "method_after.txt").read_text(encoding="utf-8", errors="replace").strip()
                    if ws_norm(ma_raw)[:80] not in ws_norm(str(row_a.iloc[0]["source_code"])):
                        findings.append("wrong_overload_extracted")
            concrete_fp_cases.append(
                {
                    "sample_id": sid,
                    "repository_id": item["repository_id"],
                    "file_path": item["file_path"],
                    "method_name": item["method_name"],
                    "v5_probability": item["probability"],
                    "inferred_bug_type": bjson.get("bug_type"),
                    "commit_message": str(cjson.get("message", "")).splitlines()[0][:140] if cjson.get("message") else "",
                    "qualifier": str(bjson.get("qualifier", ""))[:180],
                    "forensic_findings": findings,
                    "diff_preview": diff_preview,
                }
            )

    # 7. GitHub bugfix diff audit + feature confounding profile
    gh = df[df["label_source"].isin(["github_bugfix_commit", "github_post_fix"])]
    gh_b = gh[gh["label"] == 1].set_index("pair_id")
    gh_a = gh[gh["label"] == 0].set_index("pair_id")
    gh_common = sorted(set(gh_b.index) & set(gh_a.index))
    gh_body_id = sum(
        1
        for pid in gh_common
        if strip_comments_and_attributes_body(str(gh_b.loc[pid, "source_code"]))
        == strip_comments_and_attributes_body(str(gh_a.loc[pid, "source_code"]))
    )

    feats = [json.loads(x) for x in df["features_json"]]
    df["logical_loc"] = [f["structural_metrics"].get("struct_logical_loc", 0.0) for f in feats]
    df["cyclomatic_complexity"] = [f["structural_metrics"].get("struct_cyclomatic_complexity", 0.0) for f in feats]
    df["undisposed_resources"] = [f["dfg_metrics"].get("dfg_undisposed_resource_allocations", 0.0) for f in feats]
    df["checked_param_null"] = [f["dfg_metrics"].get("dfg_checked_param_null_count", 0.0) for f in feats]
    feature_confounding = (
        df.groupby("label_source")[["logical_loc", "cyclomatic_complexity", "undisposed_resources", "checked_param_null"]]
        .mean()
        .round(3)
        .to_dict(orient="index")
    )

    report = {
        "audited_dataset": "v5.0.0",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "v5_summary": {
            "total_samples": int(len(df)),
            "unique_repositories": int(df["repository_id"].nunique()),
            "bug_count": int((df["label"] == 1).sum()),
            "clean_count": int((df["label"] == 0).sum()),
            "complete_pairs": complete_pairs,
            "orphaned_half_pairs": len(orphan_ids),
            "orphans_by_source": orphan_by_source,
        },
        "contamination_by_source": contamination_by_source,
        "leakage_checks": {
            "cross_source_short_repo_name_collisions": len(short_repo_collisions),
            "normalized_source_hash_cross_split": nh_cross_split,
            "normalized_source_hash_cross_label": nh_cross_label,
            "structural_hash_cross_split": sh_cross_split,
            "structural_hash_cross_label": sh_cross_label,
        },
        "inferredbugs_v5_pair_audit": {
            "complete_pairs_audited": len(common_ib_pairs),
            "mismatch_vs_method_before_txt": ib_mismatch_before,
            "mismatch_vs_method_after_txt": ib_mismatch_after,
            "signature_changed_between_before_after": ib_sig_changed,
            "identical_body_after_comment_attr_strip": ib_body_identical,
            "diff_verification_breakdown": dict(sorted(ib_pair_audit_counts.items())),
        },
        "inferredbugs_raw_corpus_audit": {
            **dict(sorted(raw_ib_stats.items())),
            "strict_verified_pairs_total": int(sum(raw_ib_verified_by_type.values())),
            "strict_verified_repos": len(raw_ib_verified_repos),
            "strict_verified_by_bug_type": dict(raw_ib_verified_by_type),
        },
        "github_bugfix_v5_pair_audit": {
            "complete_pairs": len(gh_common),
            "identical_body_after_comment_attr_strip": gh_body_id,
        },
        "feature_confounding_by_source": feature_confounding,
        "concrete_top_false_positive_investigations": concrete_fp_cases,
    }

    out = output_path or (root / "3_TestResults" / "v6" / "forensic_dataset_audit_v5.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report
