"""Dataset builder for cleaned v6.0.0 corpus and locked unseen real-world evaluation set."""

from __future__ import annotations

import json
import re
import sqlite3
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from bug_detector.collection.dataset_builder import REQUIRED_METADATA_FIELDS
from bug_detector.collection.deduplicator import deduplicate_and_validate_records
from bug_detector.collection.github_bugfix_collector import GitHubBugFixCollector, _parse_github_repo_id
from bug_detector.collection.hard_negative_collector import HardNegativeCollector
from bug_detector.collection.inferredbugs_ingestor import InferredBugsIngestor
from bug_detector.collection.models import DatasetAuditReport, DatasetSampleRecord, ExclusionRecord
from bug_detector.config.settings import AppConfig, load_config
from bug_detector.db import BugDetectorRepository, DatabaseManager
from bug_detector.db.repository import sha256_text
from bug_detector.logging_utils import get_logger
from bug_detector.preprocessing.roslyn_bridge import RoslynPreprocessorClient

logger = get_logger(__name__)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def discover_and_freeze_real_world_eval_repos(
    config: AppConfig,
    n_repos: int = 25,
    random_state: int = 42,
) -> list[str]:
    """
    Freeze a deterministic set of `n_repos` C# repositories that are 100% disjoint from v5.0.0
    (by both full repository_id and lowercase short name) for isolated real-world evaluation.
    """
    v6_dir = config.project_root / "1_Database" / "Datasets" / "v6"
    v6_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = v6_dir / "real_world_eval_repos_manifest.json"
    if manifest_path.exists():
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        return list(data["locked_repositories"])

    v5_repos: set[str] = set()
    if config.db_path.exists():
        conn = sqlite3.connect(str(config.db_path))
        try:
            rows = conn.execute(
                "SELECT DISTINCT repository_id FROM dataset_samples WHERE dataset_version = 'v5.0.0'"
            ).fetchall()
            v5_repos = {str(r[0]) for r in rows}
        finally:
            conn.close()
    v5_shorts = {r.split("/")[-1].lower() for r in v5_repos}

    candidates: list[dict[str, Any]] = []
    repo_root = config.repositories_dir
    if repo_root.exists():
        for owner_dir in sorted(repo_root.iterdir()):
            if not owner_dir.is_dir():
                continue
            for repo_dir in sorted(owner_dir.iterdir()):
                if not (repo_dir / ".git").exists():
                    continue
                remote = subprocess.run(
                    ["git", "-C", str(repo_dir), "remote", "get-url", "origin"],
                    capture_output=True,
                    text=True,
                    check=False,
                ).stdout.strip()
                repo_id, _ = _parse_github_repo_id(remote, repo_dir)
                short = repo_id.split("/")[-1].lower()
                if repo_id in v5_repos or short in v5_shorts:
                    continue
                cs_files = list(repo_dir.rglob("*.cs"))
                if len(cs_files) < 10:
                    continue
                cnt_proc = subprocess.run(
                    ["git", "-C", str(repo_dir), "rev-list", "--count", "HEAD"],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                n_commits = int(cnt_proc.stdout.strip()) if cnt_proc.returncode == 0 and cnt_proc.stdout.strip().isdigit() else 0
                if n_commits < 50:
                    continue
                test_files = [p for p in cs_files if re.search(r"(?:test|spec)", str(p.relative_to(repo_dir)), re.I)]
                if len(test_files) < 3:
                    continue
                candidates.append(
                    {
                        "repository_id": repo_id,
                        "cs_files": len(cs_files),
                        "test_files": len(test_files),
                        "commits": n_commits,
                    }
                )

    candidates.sort(key=lambda c: c["repository_id"])
    rng = np.random.default_rng(random_state)
    indices = np.arange(len(candidates))
    rng.shuffle(indices)
    chosen = [candidates[int(i)] for i in indices[: min(n_repos, len(candidates))]]
    locked_ids = sorted(c["repository_id"] for c in chosen)

    manifest = {
        "created_at": _utc_now(),
        "random_state": random_state,
        "eligible_unused_csharp_repos": len(candidates),
        "locked_count": len(locked_ids),
        "locked_repositories": locked_ids,
        "repository_details": sorted(chosen, key=lambda c: c["repository_id"]),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    logger.info("Froze %d locked unseen real-world evaluation repos -> %s", len(locked_ids), manifest_path)
    return locked_ids


def _export_and_persist_dataset(
    repo: BugDetectorRepository,
    out_dir: Path,
    file_prefix: str,
    dataset_version: str,
    description: str,
    valid_samples: list[DatasetSampleRecord],
    all_exclusions: list[ExclusionRecord],
    repos_by_id: dict[str, dict[str, Any]],
    dup_stats: dict[str, int],
    total_collected_raw: int,
) -> DatasetAuditReport:
    out_dir.mkdir(parents=True, exist_ok=True)
    parquet_path = out_dir / f"{file_prefix}.parquet"
    csv_path = out_dir / f"{file_prefix}.csv"
    audit_path = out_dir / f"{file_prefix}_audit.json"

    rows = []
    missing_counts = {f: 0 for f in REQUIRED_METADATA_FIELDS}
    for s in valid_samples:
        row = {
            "sample_id": s.sample_id,
            "repository_id": s.repository_id,
            "repository_url": s.repository_url,
            "commit_sha": s.commit_sha,
            "parent_commit_sha": s.parent_commit_sha,
            "file_path": s.file_path,
            "class_name": s.class_name,
            "method_name": s.method_name,
            "method_signature": s.method_signature,
            "source_code": s.source_code,
            "normalized_source": s.normalized_source,
            "label": s.label,
            "label_source": s.label_source,
            "verification_status": s.verification_status,
            "bug_type": s.bug_type,
            "bug_fix_reference": s.bug_fix_reference,
            "source_hash": s.source_hash,
            "structural_hash": s.structural_hash,
            "pair_id": s.pair_id,
            "commit_timestamp": s.commit_timestamp,
            "collection_timestamp": s.collection_timestamp,
            "dataset_version": s.dataset_version,
            "extraction_mode": s.extraction_mode,
            "split_partition": s.split_partition,
            "features_json": json.dumps(s.features_payload),
        }
        for f in REQUIRED_METADATA_FIELDS:
            if row.get(f) in (None, "") and f not in {"parent_commit_sha", "bug_fix_reference"}:
                missing_counts[f] += 1
        rows.append(row)

    df = pd.DataFrame(rows)
    df.to_parquet(parquet_path, index=False)
    df.to_csv(csv_path, index=False)
    dataset_sha256 = sha256_text(csv_path.read_text(encoding="utf-8", errors="replace"))

    bug_count = sum(1 for s in valid_samples if s.label == 1)
    clean_count = sum(1 for s in valid_samples if s.label == 0)
    active_repo_ids = {s.repository_id for s in valid_samples}
    active_repos = [r for rid, r in repos_by_id.items() if rid in active_repo_ids]

    audit = DatasetAuditReport(
        dataset_version=dataset_version,
        generated_at=_utc_now(),
        total_records_collected=total_collected_raw,
        valid_records=len(valid_samples),
        invalid_records=len(all_exclusions),
        bug_count=bug_count,
        clean_count=clean_count,
        bug_ratio=round(bug_count / len(valid_samples), 4) if valid_samples else 0.0,
        repository_count=len(active_repo_ids),
        repositories_by_origin=dict(Counter(r.get("source_origin", "unknown") for r in active_repos)),
        label_source_distribution=dict(Counter(s.label_source for s in valid_samples)),
        defect_category_distribution=dict(Counter(s.bug_type for s in valid_samples)),
        verification_status_distribution=dict(Counter(s.verification_status for s in valid_samples)),
        duplicate_statistics=dup_stats,
        missing_metadata_counts=missing_counts,
        exclusion_statistics=dict(Counter(e.exclusion_reason for e in all_exclusions)),
        split_partition_distribution=dict(Counter(s.split_partition for s in valid_samples)),
        dataset_sha256=dataset_sha256,
    )
    audit_path.write_text(audit.model_dump_json(indent=2) + "\n", encoding="utf-8")

    repo.replace_dataset_contents(
        dataset_version=dataset_version,
        description=description,
        repositories=active_repos,
        samples=[s.model_dump() for s in valid_samples],
        exclusions=[e.model_dump() for e in all_exclusions],
        stats={
            "total_records_collected": audit.total_records_collected,
            "valid_records": audit.valid_records,
            "invalid_records": audit.invalid_records,
            "bug_count": audit.bug_count,
            "clean_count": audit.clean_count,
            "repository_count": audit.repository_count,
        },
        dataset_sha256=dataset_sha256,
        parquet_path=str(parquet_path),
        csv_path=str(csv_path),
        audit_report_path=str(audit_path),
    )
    return audit


class V6DatasetBuilder:
    """Builds forensically cleaned v6.0.0 corpus and locked real_world_eval_v6.0.0 holdout."""

    def __init__(self, config: AppConfig | None = None) -> None:
        self.config = config or load_config()
        self.repo = BugDetectorRepository(DatabaseManager(self.config.db_path))

    def build_all(
        self,
        inferredbugs_max: int = 5000,
        github_max_repos: int = 100,
        clean_max_repos: int = 70,
        n_locked_eval_repos: int = 25,
    ) -> dict[str, Any]:
        """Build v6.0.0 and real_world_eval_v6.0.0 with strict isolation from v5.0.0 and each other."""
        locked_eval_repos = set(
            discover_and_freeze_real_world_eval_repos(self.config, n_repos=n_locked_eval_repos, random_state=42)
        )
        locked_eval_shorts = {r.split("/")[-1].lower() for r in locked_eval_repos}
        v6_dir = self.config.project_root / "1_Database" / "Datasets" / "v6"

        with RoslynPreprocessorClient(self.config) as client:
            client.ensure_built()

            # ===== PART A: Build v6.0.0 (excluding all 25 locked real-world eval repos) =====
            raw_v6: list[DatasetSampleRecord] = []
            excl_v6: list[ExclusionRecord] = []
            repos_v6: dict[str, dict[str, Any]] = {}

            ib_ingestor = InferredBugsIngestor(self.config)
            ib_samples, ib_excl, ib_repos = ib_ingestor.ingest(
                max_records=inferredbugs_max,
                dataset_version="v6.0.0",
                roslyn_client=client,
                strict_v6_validation=True,
            )
            # Exclude any InferredBugs repo colliding with locked eval short names
            ib_samples = [s for s in ib_samples if s.repository_id.split("/")[-1].lower() not in locked_eval_shorts]
            raw_v6.extend(ib_samples)
            excl_v6.extend(ib_excl)
            for r in ib_repos:
                if r["repository_id"].split("/")[-1].lower() not in locked_eval_shorts:
                    repos_v6[r["repository_id"]] = r

            used_ids = set(repos_v6.keys()) | locked_eval_repos
            used_shorts = {r.split("/")[-1].lower() for r in used_ids}

            gh_collector = GitHubBugFixCollector(self.config)
            gh_samples, gh_excl, gh_repos = gh_collector.collect_from_local_mirrors(
                max_repos=github_max_repos,
                max_commits_per_repo=400,
                max_pairs_per_repo=20,
                exclude_repo_ids=used_ids,
                exclude_short_names=used_shorts,
                strict_v6_validation=True,
                resume=False,
                dataset_version="v6.0.0",
                roslyn_client=client,
            )
            raw_v6.extend(gh_samples)
            excl_v6.extend(gh_excl)
            for r in gh_repos:
                repos_v6[r["repository_id"]] = r

            used_ids |= {r["repository_id"] for r in gh_repos}
            used_shorts |= {r["repository_id"].split("/")[-1].lower() for r in gh_repos}

            hn_collector = HardNegativeCollector(self.config)
            hn_samples, hn_excl, hn_repos = hn_collector.collect(
                max_repos=clean_max_repos,
                max_per_repo=15,
                exclude_repo_ids=used_ids,
                exclude_short_names=used_shorts,
                include_ordinary_clean=True,
                ordinary_max_per_repo=15,
                strict_v6_validation=True,
                dataset_version="v6.0.0",
                roslyn_client=client,
            )
            raw_v6.extend(hn_samples)
            excl_v6.extend(hn_excl)
            for r in hn_repos:
                repos_v6[r["repository_id"]] = r

            valid_v6, dedup_excl_v6, dup_stats_v6 = deduplicate_and_validate_records(
                raw_v6, drop_orphaned_pairs=True
            )
            excl_v6.extend(dedup_excl_v6)
            for s in valid_v6:
                if not s.sample_id.startswith("v6.0.0__"):
                    s.sample_id = f"v6.0.0__{s.sample_id}"

            hn_repo_ids = sorted(
                {s.repository_id for s in valid_v6 if s.label_source in {"verified_hard_negative", "verified_ordinary_clean"}}
            )
            n_hn_test = min(self.config.validation.hard_negative_test_repos, max(1, len(hn_repo_ids) // 3)) if hn_repo_ids else 0
            hn_test_repos = set(hn_repo_ids[:n_hn_test])
            for s in valid_v6:
                if s.repository_id in hn_test_repos:
                    s.split_partition = "hard_negative_test"

            audit_v6 = _export_and_persist_dataset(
                repo=self.repo,
                out_dir=v6_dir,
                file_prefix="csharp_bug_detection_v6.0.0",
                dataset_version="v6.0.0",
                description="Forensically cleaned C# bug detection corpus (verified InferredBugs + GitHub bugfixes + hard/ordinary clean)",
                valid_samples=valid_v6,
                all_exclusions=excl_v6,
                repos_by_id=repos_v6,
                dup_stats=dup_stats_v6,
                total_collected_raw=len(raw_v6) + len(excl_v6) - len(dedup_excl_v6),
            )

            # ===== PART B: Build real_world_eval_v6.0.0 strictly from locked_eval_repos =====
            raw_rw: list[DatasetSampleRecord] = []
            excl_rw: list[ExclusionRecord] = []
            repos_rw: dict[str, dict[str, Any]] = {}

            rw_gh_samples, rw_gh_excl, rw_gh_repos = gh_collector.collect_from_local_mirrors(
                max_repos=len(locked_eval_repos),
                max_commits_per_repo=500,
                max_pairs_per_repo=20,
                include_repo_ids=locked_eval_repos,
                strict_v6_validation=True,
                resume=False,
                dataset_version="real_world_eval_v6.0.0",
                roslyn_client=client,
            )
            raw_rw.extend(rw_gh_samples)
            excl_rw.extend(rw_gh_excl)
            for r in rw_gh_repos:
                repos_rw[r["repository_id"]] = r

            rw_hn_samples, rw_hn_excl, rw_hn_repos = hn_collector.collect(
                max_repos=len(locked_eval_repos),
                max_per_repo=10,
                include_repo_ids=locked_eval_repos,
                include_ordinary_clean=True,
                ordinary_max_per_repo=10,
                strict_v6_validation=True,
                dataset_version="real_world_eval_v6.0.0",
                roslyn_client=client,
            )
            raw_rw.extend(rw_hn_samples)
            excl_rw.extend(rw_hn_excl)
            for r in rw_hn_repos:
                repos_rw[r["repository_id"]] = r

            # Cross-filter against ALL v5.0.0 and v6.0.0 source/structural hashes
            seen_hashes = {s.source_hash for s in valid_v6}
            seen_structs = {s.structural_hash for s in valid_v6 if s.structural_hash}
            if self.config.db_path.exists():
                conn = sqlite3.connect(str(self.config.db_path))
                try:
                    for sh, sth in conn.execute(
                        "SELECT source_hash, structural_hash FROM dataset_samples WHERE dataset_version = 'v5.0.0'"
                    ).fetchall():
                        seen_hashes.add(str(sh))
                        if sth:
                            seen_structs.add(str(sth))
                finally:
                    conn.close()

            filtered_rw: list[DatasetSampleRecord] = []
            for s in raw_rw:
                if s.source_hash in seen_hashes or (s.structural_hash and s.structural_hash in seen_structs):
                    excl_rw.append(
                        ExclusionRecord(
                            source_origin=s.source_origin,
                            repository_id=s.repository_id,
                            external_ref=s.sample_id,
                            file_path=s.file_path,
                            method_name=s.method_name,
                            exclusion_reason="cross_dataset_hash_overlap",
                        )
                    )
                    continue
                filtered_rw.append(s)

            valid_rw, dedup_excl_rw, dup_stats_rw = deduplicate_and_validate_records(
                filtered_rw, drop_orphaned_pairs=True
            )
            excl_rw.extend(dedup_excl_rw)
            for s in valid_rw:
                s.split_partition = "real_world_eval"
                if not s.sample_id.startswith("rwe__"):
                    s.sample_id = f"rwe__{s.sample_id}"

            # Hard zero-leakage assertion between v6.0.0 and real_world_eval_v6.0.0
            v6_repo_set = {s.repository_id for s in valid_v6}
            rw_repo_set = {s.repository_id for s in valid_rw}
            assert not (v6_repo_set & rw_repo_set), f"Repo overlap: {v6_repo_set & rw_repo_set}"
            assert not ({r.split('/')[-1].lower() for r in v6_repo_set} & {r.split('/')[-1].lower() for r in rw_repo_set})
            assert not ({s.source_hash for s in valid_v6} & {s.source_hash for s in valid_rw})

            audit_rw = _export_and_persist_dataset(
                repo=self.repo,
                out_dir=v6_dir,
                file_prefix="real_world_eval_v6.0.0",
                dataset_version="real_world_eval_v6.0.0",
                description="Locked unseen real-world C# evaluation dataset across 25 isolated repositories",
                valid_samples=valid_rw,
                all_exclusions=excl_rw,
                repos_by_id=repos_rw,
                dup_stats=dup_stats_rw,
                total_collected_raw=len(raw_rw) + len(excl_rw) - len(dedup_excl_rw),
            )

        return {
            "v6_audit": audit_v6.model_dump(),
            "real_world_eval_audit": audit_rw.model_dump(),
        }
