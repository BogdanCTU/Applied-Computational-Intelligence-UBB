"""Dataset builder for forensically cleaned v7.0.0 corpus and locked unseen real_world_eval_v7.0.0 holdout."""

from __future__ import annotations

import json
import re
import sqlite3
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from bug_detector.collection.deduplicator import deduplicate_and_validate_records
from bug_detector.collection.github_bugfix_collector import GitHubBugFixCollector, _parse_github_repo_id
from bug_detector.collection.hard_negative_collector import HardNegativeCollector
from bug_detector.collection.inferredbugs_ingestor import InferredBugsIngestor
from bug_detector.collection.models import DatasetSampleRecord, ExclusionRecord
from bug_detector.collection.v6_dataset_builder import _export_and_persist_dataset
from bug_detector.config.settings import AppConfig, load_config
from bug_detector.db import BugDetectorRepository, DatabaseManager
from bug_detector.logging_utils import get_logger
from bug_detector.preprocessing.roslyn_bridge import RoslynPreprocessorClient

logger = get_logger(__name__)

_CANONICAL_BUG_TYPE_MAP: dict[str, str] = {
    "NULL_DEREFERENCE": "NULL_DEREFERENCE",
    "NULLPTR_DEREFERENCE": "NULL_DEREFERENCE",
    "RESOURCE_LEAK": "RESOURCE_LEAK",
    "DOTNET_RESOURCE_LEAK": "RESOURCE_LEAK",
    "BOUNDARY_OR_INDEX_ERROR": "BOUNDARY_OR_INDEX_ERROR",
    "ASYNC_CONCURRENCY_DEFECT": "ASYNC_CONCURRENCY_DEFECT",
    "CONCURRENCY_DEFECT": "ASYNC_CONCURRENCY_DEFECT",
    "THREAD_SAFETY_VIOLATION": "ASYNC_CONCURRENCY_DEFECT",
    "EXCEPTION_HANDLING": "EXCEPTION_HANDLING",
    "LOGIC_OR_CORRECTNESS_DEFECT": "LOGIC_OR_CORRECTNESS_DEFECT",
    "PULSE_UNINITIALIZED_VALUE": "LOGIC_OR_CORRECTNESS_DEFECT",
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_permanently_excluded_v6_eval_repos(config: AppConfig) -> set[str]:
    """Load all 25 repositories from real_world_eval_v6.0.0 so they NEVER enter v7."""
    excluded: set[str] = set()
    manifest_v6 = config.project_root / "1_Database" / "Datasets" / "v6" / "real_world_eval_repos_manifest.json"
    if manifest_v6.exists():
        data = json.loads(manifest_v6.read_text(encoding="utf-8"))
        excluded |= {str(r) for r in data.get("locked_repositories", [])}
    if config.db_path.exists():
        conn = sqlite3.connect(str(config.db_path))
        try:
            for r in conn.execute(
                "SELECT DISTINCT repository_id FROM dataset_samples WHERE dataset_version = 'real_world_eval_v6.0.0'"
            ).fetchall():
                excluded.add(str(r[0]))
        finally:
            conn.close()
    return excluded


def discover_and_freeze_v7_eval_repos(
    config: AppConfig,
    n_repos: int = 25,
    random_state: int = 70,
) -> list[str]:
    """
    Freeze `n_repos` unseen MSBuild-backed C# repositories disjoint from:
      - v5.0.0
      - v6.0.0
      - real_world_eval_v6.0.0 (permanently excluded)
    """
    v7_dir = config.project_root / "1_Database" / "Datasets" / "v7"
    v7_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = v7_dir / "real_world_eval_v7_repos_manifest.json"
    if manifest_path.exists():
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        return list(data["locked_repositories"])

    used_repos: set[str] = load_permanently_excluded_v6_eval_repos(config)
    if config.db_path.exists():
        conn = sqlite3.connect(str(config.db_path))
        try:
            for ver in ("v5.0.0", "v6.0.0", "real_world_eval_v6.0.0"):
                rows = conn.execute(
                    "SELECT DISTINCT repository_id FROM dataset_samples WHERE dataset_version = ?",
                    (ver,),
                ).fetchall()
                used_repos |= {str(r[0]) for r in rows}
        finally:
            conn.close()
    used_shorts = {r.split("/")[-1].lower() for r in used_repos}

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
                if repo_id in used_repos or short in used_shorts:
                    continue
                cs_files = list(repo_dir.rglob("*.cs"))
                csprojs = list(repo_dir.rglob("*.csproj"))
                slns = list(repo_dir.rglob("*.sln"))
                if len(cs_files) < 15 or len(csprojs) < 1:
                    continue
                cnt_proc = subprocess.run(
                    ["git", "-C", str(repo_dir), "rev-list", "--count", "HEAD"],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                n_commits = (
                    int(cnt_proc.stdout.strip())
                    if cnt_proc.returncode == 0 and cnt_proc.stdout.strip().isdigit()
                    else 0
                )
                if n_commits < 50:
                    continue
                test_files = [
                    p for p in cs_files if re.search(r"(?:test|spec)", str(p.relative_to(repo_dir)), re.I)
                ]
                candidates.append(
                    {
                        "repository_id": repo_id,
                        "cs_files": len(cs_files),
                        "test_files": len(test_files),
                        "csproj_files": len(csprojs),
                        "sln_files": len(slns),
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
        "permanently_excluded_v6_eval_repos_count": len(load_permanently_excluded_v6_eval_repos(config)),
        "eligible_unused_msbuild_csharp_repos": len(candidates),
        "locked_count": len(locked_ids),
        "locked_repositories": locked_ids,
        "repository_details": sorted(chosen, key=lambda c: c["repository_id"]),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    logger.info("Froze %d locked unseen MSBuild repos for v7 real-world eval -> %s", len(locked_ids), manifest_path)
    return locked_ids


def _canonicalize_bug_types(samples: list[DatasetSampleRecord]) -> None:
    for s in samples:
        if s.label == 1:
            raw_bt = (s.bug_type or "LOGIC_OR_CORRECTNESS_DEFECT").upper()
            canon = _CANONICAL_BUG_TYPE_MAP.get(raw_bt, "LOGIC_OR_CORRECTNESS_DEFECT")
            if raw_bt != canon and not (s.bug_fix_reference or "").endswith(f"[{raw_bt}]"):
                s.bug_fix_reference = f"{s.bug_fix_reference or ''} [{raw_bt}]".strip()
            s.bug_type = canon
        else:
            s.bug_type = "NONE"


class V7DatasetBuilder:
    """Builds strictly audited v7.0.0 corpus and locked unseen real_world_eval_v7.0.0."""

    def __init__(self, config: AppConfig | None = None) -> None:
        self.config = config or load_config()
        self.repo = BugDetectorRepository(DatabaseManager(self.config.db_path))

    def build_all(
        self,
        inferredbugs_max: int = 5000,
        github_max_repos: int = 135,
        clean_max_repos: int = 85,
        n_locked_eval_repos: int = 25,
    ) -> dict[str, Any]:
        """Build v7.0.0 and real_world_eval_v7.0.0 while preserving v5/v6 and excluding rw_eval_v6."""
        perm_excl_v6 = load_permanently_excluded_v6_eval_repos(self.config)
        perm_excl_v6_shorts = {r.split("/")[-1].lower() for r in perm_excl_v6}

        locked_eval_v7 = set(
            discover_and_freeze_v7_eval_repos(self.config, n_repos=n_locked_eval_repos, random_state=70)
        )
        locked_eval_v7_shorts = {r.split("/")[-1].lower() for r in locked_eval_v7}

        v7_dir = self.config.project_root / "1_Database" / "Datasets" / "v7"
        v7_dir.mkdir(parents=True, exist_ok=True)

        global_excl_ids = perm_excl_v6 | locked_eval_v7
        global_excl_shorts = perm_excl_v6_shorts | locked_eval_v7_shorts

        with RoslynPreprocessorClient(self.config) as client:
            client.ensure_built()

            # ===== PART A: Build v7.0.0 =====
            raw_v7: list[DatasetSampleRecord] = []
            excl_v7: list[ExclusionRecord] = []
            repos_v7: dict[str, dict[str, Any]] = {}

            ib_ingestor = InferredBugsIngestor(self.config)
            ib_samples, ib_excl, ib_repos = ib_ingestor.ingest(
                max_records=inferredbugs_max,
                dataset_version="v7.0.0",
                roslyn_client=client,
                strict_v7_validation=True,
            )
            ib_samples = [
                s
                for s in ib_samples
                if s.repository_id not in global_excl_ids
                and s.repository_id.split("/")[-1].lower() not in global_excl_shorts
            ]
            raw_v7.extend(ib_samples)
            excl_v7.extend(ib_excl)
            for r in ib_repos:
                if (
                    r["repository_id"] not in global_excl_ids
                    and r["repository_id"].split("/")[-1].lower() not in global_excl_shorts
                ):
                    repos_v7[r["repository_id"]] = r

            used_ids = set(repos_v7.keys()) | global_excl_ids
            used_shorts = {r.split("/")[-1].lower() for r in used_ids}

            gh_collector = GitHubBugFixCollector(self.config)
            gh_samples, gh_excl, gh_repos = gh_collector.collect_from_local_mirrors(
                max_repos=github_max_repos,
                max_commits_per_repo=400,
                max_pairs_per_repo=20,
                exclude_repo_ids=used_ids,
                exclude_short_names=used_shorts,
                strict_v7_validation=True,
                resume=False,
                dataset_version="v7.0.0",
                roslyn_client=client,
            )
            raw_v7.extend(gh_samples)
            excl_v7.extend(gh_excl)
            for r in gh_repos:
                repos_v7[r["repository_id"]] = r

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
                dataset_version="v7.0.0",
                roslyn_client=client,
            )
            raw_v7.extend(hn_samples)
            excl_v7.extend(hn_excl)
            for r in hn_repos:
                repos_v7[r["repository_id"]] = r

            valid_v7, dedup_excl_v7, dup_stats_v7 = deduplicate_and_validate_records(
                raw_v7, drop_orphaned_pairs=True
            )
            excl_v7.extend(dedup_excl_v7)
            _canonicalize_bug_types(valid_v7)
            for s in valid_v7:
                if not s.sample_id.startswith("v7.0.0__"):
                    s.sample_id = f"v7.0.0__{s.sample_id}"

            hn_repo_ids = sorted(
                {
                    s.repository_id
                    for s in valid_v7
                    if s.label_source in {"verified_hard_negative", "verified_ordinary_clean"}
                }
            )
            n_hn_test = (
                min(self.config.validation.hard_negative_test_repos, max(1, len(hn_repo_ids) // 3))
                if hn_repo_ids
                else 0
            )
            hn_test_repos = set(hn_repo_ids[:n_hn_test])
            for s in valid_v7:
                if s.repository_id in hn_test_repos:
                    s.split_partition = "hard_negative_test"

            audit_v7 = _export_and_persist_dataset(
                repo=self.repo,
                out_dir=v7_dir,
                file_prefix="csharp_bug_detection_v7.0.0",
                dataset_version="v7.0.0",
                description="Semantic-aware strictly audited v7.0.0 C# corpus (zero v6 rw-eval overlap, strict diff-verified defects)",
                valid_samples=valid_v7,
                all_exclusions=excl_v7,
                repos_by_id=repos_v7,
                dup_stats=dup_stats_v7,
                total_collected_raw=len(raw_v7) + len(excl_v7) - len(dedup_excl_v7),
            )

            # ===== PART B: Build locked real_world_eval_v7.0.0 strictly from locked_eval_v7 =====
            raw_rw7: list[DatasetSampleRecord] = []
            excl_rw7: list[ExclusionRecord] = []
            repos_rw7: dict[str, dict[str, Any]] = {}

            rw_gh_samples, rw_gh_excl, rw_gh_repos = gh_collector.collect_from_local_mirrors(
                max_repos=len(locked_eval_v7),
                max_commits_per_repo=500,
                max_pairs_per_repo=25,
                include_repo_ids=locked_eval_v7,
                strict_v7_validation=True,
                resume=False,
                dataset_version="real_world_eval_v7.0.0",
                roslyn_client=client,
            )
            raw_rw7.extend(rw_gh_samples)
            excl_rw7.extend(rw_gh_excl)
            for r in rw_gh_repos:
                repos_rw7[r["repository_id"]] = r

            rw_hn_samples, rw_hn_excl, rw_hn_repos = hn_collector.collect(
                max_repos=len(locked_eval_v7),
                max_per_repo=12,
                include_repo_ids=locked_eval_v7,
                include_ordinary_clean=True,
                ordinary_max_per_repo=12,
                strict_v6_validation=True,
                dataset_version="real_world_eval_v7.0.0",
                roslyn_client=client,
            )
            raw_rw7.extend(rw_hn_samples)
            excl_rw7.extend(rw_hn_excl)
            for r in rw_hn_repos:
                repos_rw7[r["repository_id"]] = r

            # Cross-filter hashes against ALL historical versions + v7.0.0
            seen_hashes = {s.source_hash for s in valid_v7}
            seen_structs = {s.structural_hash for s in valid_v7 if s.structural_hash}
            if self.config.db_path.exists():
                conn = sqlite3.connect(str(self.config.db_path))
                try:
                    for sh, sth in conn.execute(
                        "SELECT source_hash, structural_hash FROM dataset_samples WHERE dataset_version IN ('v5.0.0', 'v6.0.0', 'real_world_eval_v6.0.0')"
                    ).fetchall():
                        seen_hashes.add(str(sh))
                        if sth:
                            seen_structs.add(str(sth))
                finally:
                    conn.close()

            filtered_rw7: list[DatasetSampleRecord] = []
            for s in raw_rw7:
                if s.source_hash in seen_hashes or (s.structural_hash and s.structural_hash in seen_structs):
                    excl_rw7.append(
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
                filtered_rw7.append(s)

            valid_rw7, dedup_excl_rw7, dup_stats_rw7 = deduplicate_and_validate_records(
                filtered_rw7, drop_orphaned_pairs=True
            )
            excl_rw7.extend(dedup_excl_rw7)
            _canonicalize_bug_types(valid_rw7)
            for s in valid_rw7:
                s.split_partition = "real_world_eval_v7"
                if not s.sample_id.startswith("rwe7__"):
                    s.sample_id = f"rwe7__{s.sample_id}"

            # Hard zero-leakage assertions across v7.0.0, rw_eval_v6, rw_eval_v7
            v7_repos = {s.repository_id for s in valid_v7}
            rw7_repos = {s.repository_id for s in valid_rw7}
            assert not (v7_repos & perm_excl_v6), f"v7 leaked rw6 repos: {v7_repos & perm_excl_v6}"
            assert not (v7_repos & rw7_repos), f"v7 leaked rw7 repos: {v7_repos & rw7_repos}"
            assert not (rw7_repos & perm_excl_v6), f"rw7 leaked rw6 repos: {rw7_repos & perm_excl_v6}"
            assert not (
                {r.split("/")[-1].lower() for r in v7_repos}
                & {r.split("/")[-1].lower() for r in (rw7_repos | perm_excl_v6)}
            ), "Short repo name collision across v7 and eval holds!"
            assert not ({s.source_hash for s in valid_v7} & {s.source_hash for s in valid_rw7})

            audit_rw7 = _export_and_persist_dataset(
                repo=self.repo,
                out_dir=v7_dir,
                file_prefix="real_world_eval_v7.0.0",
                dataset_version="real_world_eval_v7.0.0",
                description="Locked unseen real-world C# evaluation dataset v7 across 25 isolated MSBuild repositories",
                valid_samples=valid_rw7,
                all_exclusions=excl_rw7,
                repos_by_id=repos_rw7,
                dup_stats=dup_stats_rw7,
                total_collected_raw=len(raw_rw7) + len(excl_rw7) - len(dedup_excl_rw7),
            )

        return {
            "v7_audit": audit_v7.model_dump(),
            "real_world_eval_v7_audit": audit_rw7.model_dump(),
        }
