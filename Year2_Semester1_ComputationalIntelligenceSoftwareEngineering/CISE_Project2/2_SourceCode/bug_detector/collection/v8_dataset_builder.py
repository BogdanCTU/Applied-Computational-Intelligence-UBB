"""Evidence-backed v8.0.0 dataset builder and frozen unseen holdout constructor."""

from __future__ import annotations

import json
import re
import sqlite3
import subprocess
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from bug_detector.collection.dataset_builder import REQUIRED_METADATA_FIELDS
from bug_detector.collection.deduplicator import (
    deduplicate_and_validate_records,
    detect_and_filter_near_duplicates,
)
from bug_detector.collection.filters import is_inferredbugs_diff_verified_v7
from bug_detector.collection.github_bugfix_collector import _ISSUE_PR_RE, _parse_github_repo_id
from bug_detector.collection.hard_negative_collector import HardNegativeCollector
from bug_detector.collection.inferredbugs_ingestor import (
    _build_feature_payload,
    _extract_proc_name,
    _matches_snippet,
    _pick_matching_method_by_snippet,
)
from bug_detector.collection.models import DatasetAuditReport, DatasetSampleRecord, ExclusionRecord
from bug_detector.collection.v7_dataset_builder import load_permanently_excluded_v6_eval_repos
from bug_detector.collection.v8_evidence_verifier import (
    classify_v8_commit_message,
    extract_guarded_null_identifiers,
    is_excluded_v8_path,
    verify_clean_candidate_method,
    verify_method_defect_evidence,
    verify_postfix_clean_evidence,
)
from bug_detector.config.settings import AppConfig, load_config
from bug_detector.db import BugDetectorRepository, DatabaseManager
from bug_detector.db.repository import sha256_text
from bug_detector.logging_utils import get_logger
from bug_detector.ml.splitting import build_repository_splits, verify_zero_leakage
from bug_detector.preprocessing.models import MethodAnalysis
from bug_detector.preprocessing.roslyn_bridge import RoslynPreprocessorClient

logger = get_logger(__name__)

_DISPOSAL_PRECHECK_RE = re.compile(r"\busing\b|\.(?:Dispose|DisposeAsync|Close)\s*\(")
_BOUNDS_PRECHECK_RE = re.compile(r"(?:\.Length|\.Count)\b")
_ASYNC_PRECHECK_RE = re.compile(r"\.(?:Wait\s*\(|Result\b|GetAwaiter\s*\(\s*\)\s*\.GetResult)")
_THROW_EX_PRECHECK_RE = re.compile(r"\bthrow\s+[A-Za-z_][A-Za-z0-9_]*\s*;")
_CATCH_PRECHECK_RE = re.compile(r"\bcatch\b")


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_permanently_excluded_eval_repos(config: AppConfig) -> set[str]:
    """Load all 50 repositories frozen in real_world_eval_v6.0.0 and real_world_eval_v7.0.0."""
    excluded = load_permanently_excluded_v6_eval_repos(config)
    manifest_v7 = config.project_root / "1_Database" / "Datasets" / "v7" / "real_world_eval_v7_repos_manifest.json"
    if manifest_v7.exists():
        data = json.loads(manifest_v7.read_text(encoding="utf-8"))
        excluded |= {str(r) for r in data.get("locked_repositories", [])}
    if config.db_path.exists():
        conn = sqlite3.connect(str(config.db_path))
        try:
            for r in conn.execute(
                "SELECT DISTINCT repository_id FROM dataset_samples WHERE dataset_version IN ('real_world_eval_v6.0.0', 'real_world_eval_v7.0.0')"
            ).fetchall():
                excluded.add(str(r[0]))
        finally:
            conn.close()
    return excluded


def discover_and_freeze_v8_eval_repos(
    config: AppConfig,
    n_github_repos: int = 30,
    n_inferredbugs_repos: int = 45,
    random_state: int = 80,
) -> dict[str, Any]:
    """
    Freeze disjoint unseen GitHub mirror repos and InferredBugs repos for frozen_eval_v8.0.0
    BEFORE any v8 dataset mining begins.
    """
    v8_dir = config.project_root / "1_Database" / "Datasets" / "v8"
    v8_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = v8_dir / "frozen_eval_v8_repos_manifest.json"
    if manifest_path.exists():
        return json.loads(manifest_path.read_text(encoding="utf-8"))

    perm_excl = load_permanently_excluded_eval_repos(config)
    perm_shorts = {r.split("/")[-1].lower() for r in perm_excl}

    # 1. Local GitHub mirror candidates
    gh_candidates: list[dict[str, Any]] = []
    mirror_shorts: set[str] = set()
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
                    capture_output=True, text=True, check=False,
                ).stdout.strip()
                repo_id, _ = _parse_github_repo_id(remote, repo_dir)
                short = repo_id.split("/")[-1].lower()
                mirror_shorts.add(short)
                if repo_id in perm_excl or short in perm_shorts:
                    continue
                cs_files = list(repo_dir.rglob("*.cs"))
                if len(cs_files) < 15:
                    continue
                cnt_proc = subprocess.run(
                    ["git", "-C", str(repo_dir), "rev-list", "--count", "HEAD"],
                    capture_output=True, text=True, check=False,
                )
                n_commits = int(cnt_proc.stdout.strip()) if cnt_proc.returncode == 0 and cnt_proc.stdout.strip().isdigit() else 0
                if n_commits < 50:
                    continue
                test_files = [p for p in cs_files if re.search(r"(?:test|spec)", str(p.relative_to(repo_dir)), re.I)]
                if len(test_files) < 3:
                    continue
                gh_candidates.append(
                    {
                        "repository_id": repo_id,
                        "cs_files": len(cs_files),
                        "test_files": len(test_files),
                        "commits": n_commits,
                    }
                )

    gh_candidates.sort(key=lambda c: c["repository_id"])
    rng = np.random.default_rng(random_state)
    gh_idx = np.arange(len(gh_candidates))
    rng.shuffle(gh_idx)
    chosen_gh = sorted(
        [gh_candidates[int(i)] for i in gh_idx[: min(n_github_repos, len(gh_candidates))]],
        key=lambda c: c["repository_id"],
    )
    locked_gh = [c["repository_id"] for c in chosen_gh]

    # 2. InferredBugs repo candidates (strictly disjoint from mirrors + rw6 + rw7)
    ib_root = config.external_dir / "InferredBugs" / "inferredbugs" / "csharp"
    ib_candidates: list[str] = []
    if ib_root.exists():
        for rdir in sorted(ib_root.iterdir()):
            if not rdir.is_dir():
                continue
            rid = f"inferredbugs/{rdir.name}"
            short = rdir.name.lower()
            if rid in perm_excl or short in perm_shorts or short in mirror_shorts:
                continue
            ib_candidates.append(rid)

    ib_idx = np.arange(len(ib_candidates))
    rng.shuffle(ib_idx)
    locked_ib = sorted(ib_candidates[int(i)] for i in ib_idx[: min(n_inferredbugs_repos, len(ib_candidates))])

    manifest = {
        "created_at": _utc_now(),
        "random_state": random_state,
        "permanently_excluded_eval_repos_count": len(perm_excl),
        "eligible_github_mirrors": len(gh_candidates),
        "eligible_inferredbugs_repos": len(ib_candidates),
        "locked_github_repositories": locked_gh,
        "locked_inferredbugs_repositories": locked_ib,
        "locked_repositories": sorted(locked_gh + locked_ib),
        "github_repository_details": chosen_gh,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    logger.info(
        "Froze unseen v8 eval manifest: %d GitHub + %d InferredBugs repos -> %s",
        len(locked_gh), len(locked_ib), manifest_path,
    )
    return manifest


def _git_show(repo_dir: Path, rev: str, rel_path: str) -> str | None:
    proc = subprocess.run(
        ["git", "-C", str(repo_dir), "show", f"{rev}:{rel_path}"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )
    return proc.stdout if proc.returncode == 0 else None


def _fast_diff_precheck(added_lines: list[str], removed_lines: list[str]) -> bool:
    add_txt = "\n".join(added_lines)
    rem_txt = "\n".join(removed_lines)
    if len(_DISPOSAL_PRECHECK_RE.findall(add_txt)) > len(_DISPOSAL_PRECHECK_RE.findall(rem_txt)):
        return True
    if extract_guarded_null_identifiers(added_lines):
        return True
    if _BOUNDS_PRECHECK_RE.search(add_txt) or _BOUNDS_PRECHECK_RE.search(rem_txt):
        if re.search(r"(?:<=|>=|<|>)", add_txt):
            return True
    if _ASYNC_PRECHECK_RE.search(rem_txt) and re.search(r"\bawait\b", add_txt):
        return True
    if _THROW_EX_PRECHECK_RE.search(rem_txt) or _CATCH_PRECHECK_RE.search(rem_txt):
        return True
    return False


def _build_file_bugfix_timeline(
    repo_dir: Path,
    candidate_commits: list[tuple[str, str, str, str]],
) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """Map commit SHA -> changed .cs files and rel_path -> sorted bugfix timestamps."""
    commit_files: dict[str, list[str]] = {}
    file_bugfix_dates: dict[str, list[str]] = defaultdict(list)
    if not candidate_commits:
        return commit_files, file_bugfix_dates

    shas = [sha for sha, _parent, _author_date, _subj in candidate_commits]
    proc = subprocess.run(
        ["git", "-C", str(repo_dir), "log", "--no-walk", "--name-status", "--pretty=format:@@@%H%x1f%aI", *shas],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )
    if proc.returncode == 0 and proc.stdout:
        current_sha = ""
        current_date = ""
        current_lines: list[str] = []

        def _flush_commit() -> None:
            if not current_sha or len(current_lines) > 4:
                return
            cs_files: list[str] = []
            for fl in current_lines:
                parts = fl.split("\t")
                if len(parts) < 2:
                    continue
                status, fpath = parts[0], parts[-1]
                if status == "M" and fpath.endswith(".cs"):
                    excl, _ = is_excluded_v8_path(fpath, "")
                    if not excl:
                        cs_files.append(fpath)
            if 1 <= len(cs_files) <= 2:
                commit_files[current_sha] = cs_files
                for fp in cs_files:
                    file_bugfix_dates[fp].append(current_date)

        for raw_line in proc.stdout.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith("@@@"):
                _flush_commit()
                header = line[3:]
                if "\x1f" in header:
                    current_sha, current_date = header.split("\x1f", 1)
                else:
                    current_sha, current_date = header, ""
                current_lines = []
            else:
                current_lines.append(line)
        _flush_commit()
    else:
        for sha, _parent, author_date, _subj in candidate_commits:
            diff_proc = subprocess.run(
                ["git", "-C", str(repo_dir), "diff-tree", "--no-commit-id", "--name-status", "-r", sha],
                capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
            )
            all_lines = [l for l in diff_proc.stdout.splitlines() if l.strip()]
            if len(all_lines) > 4:
                continue
            cs_files = []
            for fl in all_lines:
                parts = fl.split("\t")
                if len(parts) < 2:
                    continue
                status, fpath = parts[0], parts[-1]
                if status == "M" and fpath.endswith(".cs"):
                    excl, _ = is_excluded_v8_path(fpath, "")
                    if not excl:
                        cs_files.append(fpath)
            if 1 <= len(cs_files) <= 2:
                commit_files[sha] = cs_files
                for fp in cs_files:
                    file_bugfix_dates[fp].append(author_date)

    for fp in file_bugfix_dates:
        file_bugfix_dates[fp].sort()
    return commit_files, file_bugfix_dates


def _collect_v8_github_mirrors(
    config: AppConfig,
    client: RoslynPreprocessorClient,
    dataset_version: str,
    exclude_repo_ids: set[str],
    exclude_short_names: set[str],
    include_repo_ids: set[str] | None = None,
    max_repos: int = 200,
    max_commits_per_repo: int = 600,
    max_candidate_commits_per_repo: int = 120,
    max_pairs_per_repo: int = 20,
) -> tuple[list[DatasetSampleRecord], list[ExclusionRecord], list[dict[str, Any]]]:
    """Mine evidence-verified bug-fix pairs from local full-history GitHub mirrors."""
    root = config.repositories_dir
    if not root.exists():
        return [], [], []

    selected: list[tuple[str, str, Path]] = []
    for owner_dir in sorted(root.iterdir()):
        if not owner_dir.is_dir():
            continue
        for repo_dir in sorted(owner_dir.iterdir()):
            if not (repo_dir / ".git").exists():
                continue
            remote = subprocess.run(
                ["git", "-C", str(repo_dir), "remote", "get-url", "origin"],
                capture_output=True, text=True, check=False,
            ).stdout.strip()
            repo_id, repo_url = _parse_github_repo_id(remote, repo_dir)
            short = repo_id.split("/")[-1].lower()
            if include_repo_ids is not None:
                if repo_id not in include_repo_ids:
                    continue
            else:
                if repo_id in exclude_repo_ids or short in exclude_short_names:
                    continue
            selected.append((repo_id, repo_url, repo_dir))
    selected = selected[:max_repos]

    samples: list[DatasetSampleRecord] = []
    exclusions: list[ExclusionRecord] = []
    repos_meta: list[dict[str, Any]] = []
    now_ts = _utc_now()

    for repo_id, repo_url, repo_dir in selected:
        repos_meta.append(
            {
                "repository_id": repo_id,
                "full_name": repo_id,
                "repository_url": repo_url,
                "source_origin": "github_bugfix",
                "default_branch": "HEAD",
                "stars": 0,
                "local_path": str(repo_dir),
            }
        )
        log_proc = subprocess.run(
            [
                "git", "-C", str(repo_dir), "log", f"-n{max_commits_per_repo}",
                "--no-merges", "--pretty=format:%H%x1f%P%x1f%aI%x1f%s",
            ],
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        )
        if log_proc.returncode != 0:
            continue

        cand_commits: list[tuple[str, str, str, str]] = []
        for line in log_proc.stdout.splitlines():
            parts = line.split("\x1f")
            if len(parts) < 4:
                continue
            sha, pstr, author_date, subj = parts[0], parts[1], parts[2], parts[3]
            parents = [p for p in pstr.split() if p]
            if len(parents) != 1:
                continue
            ok_msg, msg_reason = classify_v8_commit_message(subj)
            if not ok_msg:
                if msg_reason != "no_defect_commit_signal":
                    exclusions.append(
                        ExclusionRecord(
                            source_origin="github_bugfix",
                            repository_id=repo_id,
                            external_ref=sha[:12],
                            exclusion_reason=msg_reason,
                            details=subj[:150],
                        )
                    )
                continue
            cand_commits.append((sha, parents[0], author_date, subj))
            if len(cand_commits) >= max_candidate_commits_per_repo:
                break

        if not cand_commits:
            continue
        commit_files, file_bugfix_dates = _build_file_bugfix_timeline(repo_dir, cand_commits)

        repo_pairs = 0
        for sha, parent_sha, author_date, subj in cand_commits:
            if repo_pairs >= max_pairs_per_repo:
                break
            cs_files = commit_files.get(sha)
            if not cs_files:
                continue

            # Pre-check each file diff before running Roslyn
            pre_checked_files: list[str] = []
            for rel_path in cs_files:
                diff_p = subprocess.run(
                    ["git", "-C", str(repo_dir), "diff", "-U0", parent_sha, sha, "--", rel_path],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
                )
                added = [l[1:] for l in diff_p.stdout.splitlines() if l.startswith("+") and not l.startswith("+++")]
                removed = [l[1:] for l in diff_p.stdout.splitlines() if l.startswith("-") and not l.startswith("---")]
                if _fast_diff_precheck(added, removed):
                    pre_checked_files.append(rel_path)

            if not pre_checked_files:
                continue

            # Gather changed methods across all changed files in commit to detect multi-method commits
            file_changed_methods: list[tuple[str, list[tuple[MethodAnalysis, MethodAnalysis]]]] = []
            total_changed_methods = 0
            for rel_path in pre_checked_files:
                b_src = _git_show(repo_dir, parent_sha, rel_path)
                a_src = _git_show(repo_dir, sha, rel_path)
                if not b_src or not a_src:
                    continue
                res_b = client.analyze_source(b_src, file_path=rel_path, mode="file", enable_net_analyzers=False)
                res_a = client.analyze_source(a_src, file_path=rel_path, mode="file", enable_net_analyzers=False)
                if not res_b.success or not res_a.success or res_b.has_syntax_errors or res_a.has_syntax_errors:
                    exclusions.append(
                        ExclusionRecord(
                            source_origin="github_bugfix",
                            repository_id=repo_id,
                            external_ref=sha[:12],
                            file_path=rel_path,
                            exclusion_reason="syntax_error_in_commit_file",
                        )
                    )
                    continue
                map_b = {(m.class_name, m.method_signature): m for m in res_b.methods}
                map_a = {(m.class_name, m.method_signature): m for m in res_a.methods}
                changed_pairs = [
                    (map_b[k], map_a[k])
                    for k in sorted(set(map_b) & set(map_a))
                    if map_b[k].raw_source != map_a[k].raw_source
                ]
                if 1 <= len(changed_pairs) <= 3:
                    file_changed_methods.append((rel_path, changed_pairs))
                    total_changed_methods += len(changed_pairs)
                elif changed_pairs:
                    exclusions.append(
                        ExclusionRecord(
                            source_origin="github_bugfix",
                            repository_id=repo_id,
                            external_ref=sha[:12],
                            file_path=rel_path,
                            exclusion_reason="ambiguous_changed_methods",
                            details=f"changed_method_count={len(changed_pairs)}",
                        )
                    )

            is_single_method_commit = (total_changed_methods == 1 and len(cs_files) == 1)
            issue_m = _ISSUE_PR_RE.search(subj)
            bug_ref = f"{repo_url}/commit/{sha}" + (f" (#{issue_m.group(1)})" if issue_m else "")

            for rel_path, changed_pairs in file_changed_methods:
                subsequent_fix = any(d > author_date for d in file_bugfix_dates.get(rel_path, []))
                for idx_m, (mb, ma) in enumerate(changed_pairs):
                    if repo_pairs >= max_pairs_per_repo:
                        break
                    excl_m, excl_reason = is_excluded_v8_path(rel_path, mb.raw_source)
                    if excl_m:
                        exclusions.append(
                            ExclusionRecord(
                                source_origin="github_bugfix",
                                repository_id=repo_id,
                                external_ref=sha[:12],
                                file_path=rel_path,
                                method_name=mb.method_name,
                                exclusion_reason=excl_reason or "excluded_path",
                            )
                        )
                        continue

                    ev = verify_method_defect_evidence(
                        before_method=mb,
                        after_method=ma,
                        commit_msg=subj,
                        source_origin="github_bugfix",
                        is_single_method_commit=is_single_method_commit,
                    )
                    if not ev.verified:
                        exclusions.append(
                            ExclusionRecord(
                                source_origin="github_bugfix",
                                repository_id=repo_id,
                                external_ref=sha[:12],
                                file_path=rel_path,
                                method_name=mb.method_name,
                                exclusion_reason=ev.reason,
                                details=subj[:140],
                            )
                        )
                        continue

                    clean_ev = verify_postfix_clean_evidence(
                        before_method=mb,
                        after_method=ma,
                        defect_ev=ev,
                        subsequently_bugfixed=subsequent_fix,
                    )

                    file_tag = sha256_text(rel_path)[:6]
                    pair_id = f"gh_{repo_id.replace('/', '_')}_{sha[:10]}_{file_tag}_{idx_m}"
                    effective_pair_id = pair_id if clean_ev.verified_clean else None

                    samples.append(
                        DatasetSampleRecord(
                            sample_id=f"{pair_id}_bug",
                            repository_id=repo_id,
                            repository_url=repo_url,
                            commit_sha=parent_sha,
                            parent_commit_sha=None,
                            file_path=rel_path,
                            class_name=mb.class_name,
                            method_name=mb.method_name,
                            method_signature=mb.method_signature,
                            source_code=mb.raw_source,
                            label=1,
                            label_source="github_bugfix_commit",
                            verification_status="evidence_verified_bugfix",
                            bug_type=ev.category,
                            bug_fix_reference=bug_ref,
                            source_hash=sha256_text(mb.normalized_source or mb.raw_source),
                            collection_timestamp=now_ts,
                            dataset_version=dataset_version,
                            normalized_source=mb.normalized_source,
                            structural_hash=mb.structural_hash,
                            pair_id=effective_pair_id,
                            commit_timestamp=author_date,
                            commit_message=subj,
                            type_kind=mb.type_kind,
                            start_line=mb.start_line,
                            end_line=mb.end_line,
                            is_constructor=mb.is_constructor,
                            is_static=mb.is_static,
                            is_async=mb.is_async,
                            is_generic=mb.is_generic,
                            is_expression_bodied=mb.is_expression_bodied,
                            extraction_mode="file",
                            source_origin="github_bugfix",
                            local_path=str(repo_dir),
                            label_confidence=ev.confidence,
                            evidence_summary=ev.evidence_summary,
                            manual_verification_status="pending",
                            features_payload=_build_feature_payload(mb),
                        )
                    )

                    if clean_ev.verified_clean:
                        samples.append(
                            DatasetSampleRecord(
                                sample_id=f"{pair_id}_fix",
                                repository_id=repo_id,
                                repository_url=repo_url,
                                commit_sha=sha,
                                parent_commit_sha=parent_sha,
                                file_path=rel_path,
                                class_name=ma.class_name,
                                method_name=ma.method_name,
                                method_signature=ma.method_signature,
                                source_code=ma.raw_source,
                                label=0,
                                label_source="github_post_fix",
                                verification_status="post_fix_evidence_verified",
                                bug_type="NONE",
                                bug_fix_reference=bug_ref,
                                source_hash=sha256_text(ma.normalized_source or ma.raw_source),
                                collection_timestamp=now_ts,
                                dataset_version=dataset_version,
                                normalized_source=ma.normalized_source,
                                structural_hash=ma.structural_hash,
                                pair_id=effective_pair_id,
                                commit_timestamp=author_date,
                                commit_message=subj,
                                type_kind=ma.type_kind,
                                start_line=ma.start_line,
                                end_line=ma.end_line,
                                is_constructor=ma.is_constructor,
                                is_static=ma.is_static,
                                is_async=ma.is_async,
                                is_generic=ma.is_generic,
                                is_expression_bodied=ma.is_expression_bodied,
                                extraction_mode="file",
                                source_origin="github_bugfix",
                                local_path=str(repo_dir),
                                label_confidence=clean_ev.confidence,
                                evidence_summary=clean_ev.evidence_summary,
                                manual_verification_status="pending",
                                features_payload=_build_feature_payload(ma),
                            )
                        )
                    else:
                        exclusions.append(
                            ExclusionRecord(
                                source_origin="github_bugfix",
                                repository_id=repo_id,
                                external_ref=sha[:12],
                                file_path=rel_path,
                                method_name=ma.method_name,
                                exclusion_reason=clean_ev.reason,
                                details=json.dumps(clean_ev.evidence_summary),
                            )
                        )
                    repo_pairs += 1

    return samples, exclusions, repos_meta


def _collect_v8_inferredbugs(
    config: AppConfig,
    client: RoslynPreprocessorClient,
    dataset_version: str,
    exclude_repo_ids: set[str],
    exclude_short_names: set[str],
    include_repo_ids: set[str] | None = None,
    max_records: int = 5000,
) -> tuple[list[DatasetSampleRecord], list[ExclusionRecord], list[dict[str, Any]]]:
    """Ingest Microsoft InferredBugs records strictly passing v8 defect & post-fix clean gates."""
    ib_root = config.external_dir / "InferredBugs" / "inferredbugs" / "csharp"
    if not ib_root.exists():
        return [], [], []

    samples: list[DatasetSampleRecord] = []
    exclusions: list[ExclusionRecord] = []
    repos_meta: dict[str, dict[str, Any]] = {}
    now_ts = _utc_now()
    processed = 0

    for repo_dir in sorted(ib_root.iterdir()):
        if not repo_dir.is_dir():
            continue
        repo_id = f"inferredbugs/{repo_dir.name}"
        short = repo_dir.name.lower()
        if include_repo_ids is not None:
            if repo_id not in include_repo_ids:
                continue
        else:
            if repo_id in exclude_repo_ids or short in exclude_short_names:
                continue

        for bug_dir in sorted(repo_dir.iterdir(), key=lambda p: (len(p.name), p.name)):
            if not bug_dir.is_dir():
                continue
            if processed >= max_records:
                break
            processed += 1
            ext_ref = f"{repo_dir.name}/{bug_dir.name}"
            repos_meta.setdefault(
                repo_id,
                {
                    "repository_id": repo_id,
                    "full_name": repo_dir.name,
                    "repository_url": f"https://github.com/microsoft/InferredBugs/tree/main/inferredbugs/csharp/{repo_dir.name}",
                    "source_origin": "inferredbugs",
                    "default_branch": "main",
                    "stars": 0,
                    "local_path": str(repo_dir),
                },
            )
            bug_json = bug_dir / "bug.json"
            commit_json = bug_dir / "commit_info.json"
            mb_path = bug_dir / "method_before.txt"
            ma_path = bug_dir / "method_after.txt"
            fb_path = bug_dir / "file_before.txt"
            fa_path = bug_dir / "file_after.txt"
            if not (bug_json.exists() and mb_path.exists() and ma_path.exists()):
                exclusions.append(ExclusionRecord(source_origin="inferredbugs", repository_id=repo_id, external_ref=ext_ref, exclusion_reason="missing_required_files"))
                continue
            try:
                binfo = json.loads(bug_json.read_text(encoding="utf-8", errors="replace"))
                cinfo = json.loads(commit_json.read_text(encoding="utf-8", errors="replace")) if commit_json.exists() else {}
            except Exception as exc:
                exclusions.append(ExclusionRecord(source_origin="inferredbugs", repository_id=repo_id, external_ref=ext_ref, exclusion_reason="malformed_metadata_json", details=str(exc)))
                continue

            file_rel = str(binfo.get("file") or f"{repo_dir.name}.cs")
            mb_raw = mb_path.read_text(encoding="utf-8", errors="replace").strip()
            ma_raw = ma_path.read_text(encoding="utf-8", errors="replace").strip()
            excl_p, excl_r = is_excluded_v8_path(file_rel, mb_raw)
            if excl_p:
                exclusions.append(ExclusionRecord(source_origin="inferredbugs", repository_id=repo_id, external_ref=ext_ref, file_path=file_rel, exclusion_reason=excl_r or "excluded_path"))
                continue
            if not mb_raw or not ma_raw or mb_raw == ma_raw:
                exclusions.append(ExclusionRecord(source_origin="inferredbugs", repository_id=repo_id, external_ref=ext_ref, file_path=file_rel, exclusion_reason="empty_or_identical_source"))
                continue

            bug_type = str(binfo.get("bug_type") or "")
            qualifier = str(binfo.get("qualifier") or "")
            if bug_type.upper() not in {"DOTNET_RESOURCE_LEAK", "NULL_DEREFERENCE", "NULLPTR_DEREFERENCE"}:
                exclusions.append(ExclusionRecord(source_origin="inferredbugs", repository_id=repo_id, external_ref=ext_ref, file_path=file_rel, exclusion_reason="unsupported_inferredbugs_type"))
                continue
            ok_pre, pre_reason = is_inferredbugs_diff_verified_v7(bug_type, mb_raw, ma_raw, qualifier)
            if not ok_pre:
                exclusions.append(ExclusionRecord(source_origin="inferredbugs", repository_id=repo_id, external_ref=ext_ref, file_path=file_rel, exclusion_reason=pre_reason, details=qualifier[:140]))
                continue

            procedure = str(binfo.get("procedure") or "")
            target_line = binfo.get("procedure_start_line") or binfo.get("line")
            target_cls, target_meth = _extract_proc_name(procedure)

            before_method: MethodAnalysis | None = None
            after_method: MethodAnalysis | None = None
            extraction_mode = "file"
            if fb_path.exists() and fa_path.exists():
                fb_raw = fb_path.read_text(encoding="utf-8", errors="replace")
                fa_raw = fa_path.read_text(encoding="utf-8", errors="replace")
                if fb_raw.strip() and fa_raw.strip() and len(fb_raw) <= 120_000 and len(fa_raw) <= 120_000:
                    fb_res = client.analyze_source(fb_raw, file_path=file_rel, mode="file", enable_net_analyzers=False)
                    fa_res = client.analyze_source(fa_raw, file_path=file_rel, mode="file", enable_net_analyzers=False)
                    if fb_res.success and fa_res.success:
                        cb = _pick_matching_method_by_snippet(fb_res.methods, target_cls, target_meth, mb_raw, int(target_line) if target_line else None)
                        ca = _pick_matching_method_by_snippet(fa_res.methods, target_cls, target_meth, ma_raw, int(target_line) if target_line else None)
                        if cb and ca and cb.method_name == ca.method_name and _matches_snippet(cb, mb_raw) and _matches_snippet(ca, ma_raw):
                            before_method, after_method = cb, ca

            if before_method is None or after_method is None:
                extraction_mode = "method_snippet"
                mb_res = client.analyze_source(mb_raw, file_path=file_rel, mode="method_snippet", enable_net_analyzers=False)
                ma_res = client.analyze_source(ma_raw, file_path=file_rel, mode="method_snippet", enable_net_analyzers=False)
                if not mb_res.success or not ma_res.success or mb_res.has_syntax_errors or ma_res.has_syntax_errors or not mb_res.methods or not ma_res.methods:
                    exclusions.append(ExclusionRecord(source_origin="inferredbugs", repository_id=repo_id, external_ref=ext_ref, file_path=file_rel, exclusion_reason="syntax_or_extraction_failed"))
                    continue
                before_method, after_method = mb_res.methods[0], ma_res.methods[0]
                if target_cls and before_method.class_name == "SnippetContainer":
                    before_method.class_name = target_cls
                    after_method.class_name = target_cls

            ev = verify_method_defect_evidence(
                before_method=before_method,
                after_method=after_method,
                commit_msg=str(cinfo.get("message") or ""),
                source_origin="inferredbugs",
                declared_bug_type=bug_type,
                qualifier=qualifier,
                is_single_method_commit=True,
            )
            if not ev.verified:
                exclusions.append(ExclusionRecord(source_origin="inferredbugs", repository_id=repo_id, external_ref=ext_ref, file_path=file_rel, method_name=before_method.method_name, exclusion_reason=ev.reason, details=qualifier[:140]))
                continue

            clean_ev = verify_postfix_clean_evidence(before_method, after_method, ev, subsequently_bugfixed=False)
            fix_sha = str(cinfo.get("hash") or f"inferredbugs_{repo_dir.name}_{bug_dir.name}")
            commit_msg = str(cinfo.get("message") or "")
            pair_id = f"ib_{repo_dir.name}_{bug_dir.name}"
            effective_pair_id = pair_id if clean_ev.verified_clean else None
            bug_ref = f"InferredBugs:{repo_dir.name}/{bug_dir.name}:{fix_sha[:12]}"

            samples.append(
                DatasetSampleRecord(
                    sample_id=f"{pair_id}_bug",
                    repository_id=repo_id,
                    repository_url=repos_meta[repo_id]["repository_url"],
                    commit_sha=f"{fix_sha}^",
                    parent_commit_sha=None,
                    file_path=file_rel,
                    class_name=before_method.class_name,
                    method_name=before_method.method_name,
                    method_signature=before_method.method_signature,
                    source_code=before_method.raw_source,
                    label=1,
                    label_source="inferredbugs_infersharp",
                    verification_status="static_analyzer_plus_diff_verified",
                    bug_type=ev.category,
                    bug_fix_reference=bug_ref,
                    source_hash=sha256_text(before_method.normalized_source or before_method.raw_source),
                    collection_timestamp=now_ts,
                    dataset_version=dataset_version,
                    normalized_source=before_method.normalized_source,
                    structural_hash=before_method.structural_hash,
                    pair_id=effective_pair_id,
                    commit_message=commit_msg,
                    severity=str(binfo.get("severity") or "ERROR"),
                    type_kind=before_method.type_kind,
                    start_line=before_method.start_line,
                    end_line=before_method.end_line,
                    is_constructor=before_method.is_constructor,
                    is_static=before_method.is_static,
                    is_async=before_method.is_async,
                    is_generic=before_method.is_generic,
                    is_expression_bodied=before_method.is_expression_bodied,
                    extraction_mode=extraction_mode,
                    source_origin="inferredbugs",
                    local_path=str(bug_dir),
                    label_confidence=ev.confidence,
                    evidence_summary=ev.evidence_summary,
                    manual_verification_status="pending",
                    features_payload=_build_feature_payload(before_method),
                )
            )
            if clean_ev.verified_clean:
                samples.append(
                    DatasetSampleRecord(
                        sample_id=f"{pair_id}_fix",
                        repository_id=repo_id,
                        repository_url=repos_meta[repo_id]["repository_url"],
                        commit_sha=fix_sha,
                        parent_commit_sha=f"{fix_sha}^",
                        file_path=file_rel,
                        class_name=after_method.class_name,
                        method_name=after_method.method_name,
                        method_signature=after_method.method_signature,
                        source_code=after_method.raw_source,
                        label=0,
                        label_source="inferredbugs_post_fix",
                        verification_status="post_fix_evidence_verified",
                        bug_type="NONE",
                        bug_fix_reference=bug_ref,
                        source_hash=sha256_text(after_method.normalized_source or after_method.raw_source),
                        collection_timestamp=now_ts,
                        dataset_version=dataset_version,
                        normalized_source=after_method.normalized_source,
                        structural_hash=after_method.structural_hash,
                        pair_id=effective_pair_id,
                        commit_message=commit_msg,
                        severity=str(binfo.get("severity") or "ERROR"),
                        type_kind=after_method.type_kind,
                        start_line=after_method.start_line,
                        end_line=after_method.end_line,
                        is_constructor=after_method.is_constructor,
                        is_static=after_method.is_static,
                        is_async=after_method.is_async,
                        is_generic=after_method.is_generic,
                        is_expression_bodied=after_method.is_expression_bodied,
                        extraction_mode=extraction_mode,
                        source_origin="inferredbugs",
                        local_path=str(bug_dir),
                        label_confidence=clean_ev.confidence,
                        evidence_summary=clean_ev.evidence_summary,
                        manual_verification_status="pending",
                        features_payload=_build_feature_payload(after_method),
                    )
                )
            else:
                exclusions.append(ExclusionRecord(source_origin="inferredbugs", repository_id=repo_id, external_ref=ext_ref, file_path=file_rel, method_name=after_method.method_name, exclusion_reason=clean_ev.reason))

    return samples, exclusions, list(repos_meta.values())


def _filter_clean_candidates_v8(
    samples: list[DatasetSampleRecord],
    exclusions: list[ExclusionRecord],
) -> list[DatasetSampleRecord]:
    """Filter test-backed clean candidates through v8 path exclusions and structural checks."""
    kept: list[DatasetSampleRecord] = []
    for s in samples:
        excl, reason = is_excluded_v8_path(s.file_path, s.source_code)
        if excl:
            exclusions.append(
                ExclusionRecord(
                    source_origin=s.source_origin,
                    repository_id=s.repository_id,
                    external_ref=s.sample_id,
                    file_path=s.file_path,
                    method_name=s.method_name,
                    exclusion_reason=reason or "excluded_clean_path",
                )
            )
            continue
        fp = s.features_payload or {}
        det_rules = {str(f.get("rule_id") or "") for f in (fp.get("deterministic_findings") or [])}
        # Construct lightweight proxy MethodAnalysis for verify_clean_candidate_method
        ma_proxy = MethodAnalysis(
            class_name=s.class_name,
            method_name=s.method_name,
            method_signature=s.method_signature,
            raw_source=s.source_code,
            dfg_metrics=fp.get("dfg_metrics") or {},
            defect_pattern_metrics=fp.get("defect_pattern_metrics") or {},
            deterministic_findings=[],
        )
        ok_clean, cln_reason = verify_clean_candidate_method(ma_proxy)
        if not ok_clean or (det_rules & {"CS_LOCAL_RESOURCE_LEAK", "CS_DIRECT_AS_DEREF", "CS_UNCHECKED_AS_LOCAL_DEREF", "CS_DEREF_IN_NULL_BRANCH", "CS_EXACT_LENGTH_INDEX", "CS_OFF_BY_ONE_LOOP_BOUND", "CS_ASYNC_SYNC_OVER_ASYNC", "CS_UNSAFE_LOCK_TARGET", "CS_CA2000_RESOURCE_LEAK"}):
            exclusions.append(
                ExclusionRecord(
                    source_origin=s.source_origin,
                    repository_id=s.repository_id,
                    external_ref=s.sample_id,
                    file_path=s.file_path,
                    method_name=s.method_name,
                    exclusion_reason=cln_reason if not ok_clean else "clean_candidate_has_structural_defect_signal",
                )
            )
            continue
        s.label_confidence = "high" if s.label_source == "verified_hard_negative" else "standard"
        s.evidence_summary = {
            "category": "NONE",
            "verification_tier": s.verification_status,
            "test_backed": True,
            "no_structural_defect_findings": True,
        }
        s.manual_verification_status = "pending"
        kept.append(s)
    return kept


def _export_v8_dataset(
    repo: BugDetectorRepository,
    out_dir: Path,
    file_prefix: str,
    dataset_version: str,
    description: str,
    valid_samples: list[DatasetSampleRecord],
    all_exclusions: list[ExclusionRecord],
    repos_by_id: dict[str, dict[str, Any]],
    dup_stats: dict[str, int],
    near_dup_stats: dict[str, Any],
    leakage_analysis: dict[str, Any],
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
            "label_confidence": s.label_confidence,
            "verification_status": s.verification_status,
            "manual_verification_status": s.manual_verification_status,
            "bug_type": s.bug_type,
            "bug_fix_reference": s.bug_fix_reference,
            "commit_message": s.commit_message,
            "evidence_summary_json": json.dumps(s.evidence_summary),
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

    repo_counts = Counter(s.repository_id for s in valid_samples)
    repo_bugs = Counter(s.repository_id for s in valid_samples if s.label == 1)
    repo_top = [
        {"repository_id": rid, "samples": cnt, "bugs": repo_bugs[rid], "clean": cnt - repo_bugs[rid]}
        for rid, cnt in repo_counts.most_common(25)
    ]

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
        label_confidence_distribution=dict(Counter(s.label_confidence for s in valid_samples)),
        manual_verification_summary=dict(Counter(s.manual_verification_status for s in valid_samples)),
        near_duplicate_statistics=near_dup_stats,
        leakage_analysis=leakage_analysis,
        repository_distribution_top=repo_top,
        limitations=[
            "Automated samples start with manual_verification_status='pending' until human annotation or academic evaluation.",
            "Method-level extraction from historical Git commits uses single-file BCL semantic context rather than full MSBuild solution restore across historical SHAs.",
            "Post-fix CLEAN twins are gated by structural defect-resolution checks and absence of subsequent bug-fix commits on the same file, which verifies absence of known local patterns rather than full functional correctness.",
        ],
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


class V8DatasetBuilder:
    """Builds evidence-verified v8.0.0 corpus and frozen unseen frozen_eval_v8.0.0."""

    def __init__(self, config: AppConfig | None = None) -> None:
        self.config = config or load_config()
        self.repo = BugDetectorRepository(DatabaseManager(self.config.db_path))

    def build_all(
        self,
        inferredbugs_max: int = 5000,
        github_max_repos: int = 210,
        clean_max_repos: int = 65,
        n_frozen_gh_repos: int = 30,
        n_frozen_ib_repos: int = 45,
    ) -> dict[str, Any]:
        """Build v8.0.0 and frozen_eval_v8.0.0 while preserving v5/v6/v7 artifacts."""
        perm_excl = load_permanently_excluded_eval_repos(self.config)
        perm_shorts = {r.split("/")[-1].lower() for r in perm_excl}

        manifest = discover_and_freeze_v8_eval_repos(
            self.config,
            n_github_repos=n_frozen_gh_repos,
            n_inferredbugs_repos=n_frozen_ib_repos,
            random_state=80,
        )
        frozen_gh_repos = set(manifest["locked_github_repositories"])
        frozen_ib_repos = set(manifest["locked_inferredbugs_repositories"])
        frozen_all_repos = frozen_gh_repos | frozen_ib_repos
        frozen_shorts = {r.split("/")[-1].lower() for r in frozen_all_repos}

        global_excl_ids = perm_excl | frozen_all_repos
        global_excl_shorts = perm_shorts | frozen_shorts

        v8_dir = self.config.project_root / "1_Database" / "Datasets" / "v8"
        v8_dir.mkdir(parents=True, exist_ok=True)

        with RoslynPreprocessorClient(self.config) as client:
            client.ensure_built()

            # ===== PART A: Build v8.0.0 =====
            raw_v8: list[DatasetSampleRecord] = []
            excl_v8: list[ExclusionRecord] = []
            repos_v8: dict[str, dict[str, Any]] = {}

            ib_samples, ib_excl, ib_repos = _collect_v8_inferredbugs(
                self.config,
                client,
                dataset_version="v8.0.0",
                exclude_repo_ids=global_excl_ids,
                exclude_short_names=global_excl_shorts,
                max_records=inferredbugs_max,
            )
            raw_v8.extend(ib_samples)
            excl_v8.extend(ib_excl)
            for r in ib_repos:
                repos_v8[r["repository_id"]] = r
            logger.info("v8.0.0 InferredBugs done: %d samples (%d exclusions)", len(ib_samples), len(ib_excl))

            used_ids = set(repos_v8.keys()) | global_excl_ids
            used_shorts = {r.split("/")[-1].lower() for r in used_ids}

            gh_samples, gh_excl, gh_repos = _collect_v8_github_mirrors(
                self.config,
                client,
                dataset_version="v8.0.0",
                exclude_repo_ids=used_ids,
                exclude_short_names=used_shorts,
                max_repos=github_max_repos,
                max_commits_per_repo=600,
                max_candidate_commits_per_repo=120,
                max_pairs_per_repo=20,
            )
            raw_v8.extend(gh_samples)
            excl_v8.extend(gh_excl)
            for r in gh_repos:
                repos_v8[r["repository_id"]] = r
            logger.info("v8.0.0 GitHub mirrors done: %d samples (%d exclusions)", len(gh_samples), len(gh_excl))

            active_gh_ids = {s.repository_id for s in gh_samples}
            used_ids |= active_gh_ids
            used_shorts |= {rid.split("/")[-1].lower() for rid in active_gh_ids}

            hn_collector = HardNegativeCollector(self.config)
            hn_raw, hn_excl, hn_repos = hn_collector.collect(
                max_repos=45,
                max_per_repo=8,
                exclude_repo_ids=used_ids,
                exclude_short_names=used_shorts,
                include_ordinary_clean=True,
                ordinary_max_per_repo=8,
                strict_v6_validation=True,
                dataset_version="v8.0.0",
                roslyn_client=client,
                enable_net_analyzers=False,
            )
            hn_samples = _filter_clean_candidates_v8(hn_raw, hn_excl)
            raw_v8.extend(hn_samples)
            excl_v8.extend(hn_excl)
            for r in hn_repos:
                repos_v8[r["repository_id"]] = r
            logger.info("v8.0.0 clean candidates done: %d samples", len(hn_samples))

            valid_v8, dedup_excl_v8, dup_stats_v8 = deduplicate_and_validate_records(
                raw_v8, drop_orphaned_pairs=False
            )
            excl_v8.extend(dedup_excl_v8)

            valid_v8, near_excl_v8, near_stats_v8 = detect_and_filter_near_duplicates(
                valid_v8, similarity_threshold=0.90, ngram_size=5
            )
            excl_v8.extend(near_excl_v8)

            # Clear pair_id on unpaired records whose partner was excluded so pair metrics remain pure
            pair_counts = Counter(s.pair_id for s in valid_v8 if s.pair_id)
            for s in valid_v8:
                if s.pair_id and pair_counts[s.pair_id] < 2:
                    s.pair_id = None
                if not s.sample_id.startswith("v8.0.0__"):
                    s.sample_id = f"v8.0.0__{s.sample_id}"

            # Partition strictly by repository_id (including hard_negative_test + independent_test + dev)
            hn_repo_ids = sorted(
                {s.repository_id for s in valid_v8 if s.label_source in {"verified_hard_negative", "verified_ordinary_clean"}}
            )
            n_hn_test = min(10, max(1, len(hn_repo_ids) // 3)) if hn_repo_ids else 0
            hn_test_repos = set(hn_repo_ids[:n_hn_test])
            rec_dicts = [s.model_dump() for s in valid_v8]
            for rd in rec_dicts:
                if rd["repository_id"] in hn_test_repos:
                    rd["split_partition"] = "hard_negative_test"

            splits = build_repository_splits(
                rec_dicts,
                independent_test_fraction=self.config.validation.independent_test_repo_fraction,
                temporal_test_fraction=self.config.validation.temporal_test_fraction,
                random_state=self.config.validation.random_state,
            )
            part_by_sid = {r["sample_id"]: r["split_partition"] for r in splits["dev"] + splits["independent_test"] + splits["hard_negative_test"]}
            for s in valid_v8:
                s.split_partition = part_by_sid[s.sample_id]

            verify_zero_leakage(splits["dev"], splits["independent_test"], splits["hard_negative_test"])
            v8_leakage = {
                "repo_overlap_dev_test": 0,
                "short_name_overlap_dev_test": len(
                    {r["repository_id"].split("/")[-1].lower() for r in splits["dev"]}
                    & {r["repository_id"].split("/")[-1].lower() for r in (splits["independent_test"] + splits["hard_negative_test"])}
                ),
                "pair_id_overlap_dev_test": 0,
                "source_hash_overlap_dev_test": 0,
                "temporal_train_count": len(splits["temporal_train"]),
                "temporal_test_count": len(splits["temporal_test"]),
                "permanently_excluded_eval_overlap": len({s.repository_id for s in valid_v8} & perm_excl),
            }

            audit_v8 = _export_v8_dataset(
                repo=self.repo,
                out_dir=v8_dir,
                file_prefix="csharp_bug_detection_v8.0.0",
                dataset_version="v8.0.0",
                description="Evidence-verified C# bug detection corpus v8.0.0 (strict structural/diff/post-fix gates, zero eval overlap)",
                valid_samples=valid_v8,
                all_exclusions=excl_v8,
                repos_by_id=repos_v8,
                dup_stats=dup_stats_v8,
                near_dup_stats=near_stats_v8,
                leakage_analysis=v8_leakage,
                total_collected_raw=len(raw_v8) + len(excl_v8) - len(dedup_excl_v8) - len(near_excl_v8),
            )

            # ===== PART B: Build locked unseen frozen_eval_v8.0.0 =====
            raw_fe: list[DatasetSampleRecord] = []
            excl_fe: list[ExclusionRecord] = []
            repos_fe: dict[str, dict[str, Any]] = {}

            fe_ib_samples, fe_ib_excl, fe_ib_repos = _collect_v8_inferredbugs(
                self.config,
                client,
                dataset_version="frozen_eval_v8.0.0",
                exclude_repo_ids=set(),
                exclude_short_names=set(),
                include_repo_ids=frozen_ib_repos,
                max_records=inferredbugs_max,
            )
            raw_fe.extend(fe_ib_samples)
            excl_fe.extend(fe_ib_excl)
            for r in fe_ib_repos:
                repos_fe[r["repository_id"]] = r

            fe_gh_samples, fe_gh_excl, fe_gh_repos = _collect_v8_github_mirrors(
                self.config,
                client,
                dataset_version="frozen_eval_v8.0.0",
                exclude_repo_ids=set(),
                exclude_short_names=set(),
                include_repo_ids=frozen_gh_repos,
                max_repos=len(frozen_gh_repos),
                max_commits_per_repo=600,
                max_candidate_commits_per_repo=120,
                max_pairs_per_repo=20,
            )
            raw_fe.extend(fe_gh_samples)
            excl_fe.extend(fe_gh_excl)
            for r in fe_gh_repos:
                repos_fe[r["repository_id"]] = r

            # Also collect verified clean samples from a subset of frozen GitHub mirrors (disjoint from bug mirrors if possible)
            fe_bug_repos = {s.repository_id for s in fe_gh_samples}
            fe_clean_only_repos = frozen_gh_repos - fe_bug_repos
            if len(fe_clean_only_repos) < 8:
                fe_clean_only_repos = frozen_gh_repos
            fe_hn_raw, fe_hn_excl, fe_hn_repos = hn_collector.collect(
                max_repos=len(fe_clean_only_repos),
                max_per_repo=8,
                include_repo_ids=fe_clean_only_repos,
                include_ordinary_clean=True,
                ordinary_max_per_repo=8,
                strict_v6_validation=True,
                dataset_version="frozen_eval_v8.0.0",
                roslyn_client=client,
                enable_net_analyzers=False,
            )
            fe_hn_samples = _filter_clean_candidates_v8(fe_hn_raw, fe_hn_excl)
            raw_fe.extend(fe_hn_samples)
            excl_fe.extend(fe_hn_excl)
            for r in fe_hn_repos:
                repos_fe[r["repository_id"]] = r

            # Cross-filter source_hash & structural_hash against v8.0.0 and v5/v6/v7
            seen_hashes = {s.source_hash for s in valid_v8}
            seen_structs = {s.structural_hash for s in valid_v8 if s.structural_hash}
            if self.config.db_path.exists():
                conn = sqlite3.connect(str(self.config.db_path))
                try:
                    for sh, sth in conn.execute(
                        "SELECT source_hash, structural_hash FROM dataset_samples WHERE dataset_version IN ('v5.0.0', 'v6.0.0', 'real_world_eval_v6.0.0', 'v7.0.0', 'real_world_eval_v7.0.0')"
                    ).fetchall():
                        seen_hashes.add(str(sh))
                        if sth:
                            seen_structs.add(str(sth))
                finally:
                    conn.close()

            filtered_fe: list[DatasetSampleRecord] = []
            for s in raw_fe:
                if s.source_hash in seen_hashes or (s.structural_hash and s.structural_hash in seen_structs):
                    excl_fe.append(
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
                filtered_fe.append(s)

            valid_fe, dedup_excl_fe, dup_stats_fe = deduplicate_and_validate_records(
                filtered_fe, drop_orphaned_pairs=False
            )
            excl_fe.extend(dedup_excl_fe)
            valid_fe, near_excl_fe, near_stats_fe = detect_and_filter_near_duplicates(
                valid_fe, similarity_threshold=0.90, ngram_size=5
            )
            excl_fe.extend(near_excl_fe)

            # Also remove any frozen_eval sample that is near-duplicate (>=0.90) with v8.0.0
            _, cross_near_excl, _ = detect_and_filter_near_duplicates(
                valid_v8 + valid_fe, similarity_threshold=0.90, ngram_size=5
            )
            cross_bad_sids = {e.external_ref for e in cross_near_excl if e.external_ref and not str(e.external_ref).startswith("v8.0.0__")}
            if cross_bad_sids:
                valid_fe = [s for s in valid_fe if s.sample_id not in cross_bad_sids]
                excl_fe.extend([e for e in cross_near_excl if e.external_ref in cross_bad_sids])

            fe_pair_counts = Counter(s.pair_id for s in valid_fe if s.pair_id)
            for s in valid_fe:
                if s.pair_id and fe_pair_counts[s.pair_id] < 2:
                    s.pair_id = None
                s.split_partition = "frozen_eval_v8"
                if not s.sample_id.startswith("fe8__"):
                    s.sample_id = f"fe8__{s.sample_id}"

            # Hard zero-leakage assertions
            v8_repos_set = {s.repository_id for s in valid_v8}
            fe_repos_set = {s.repository_id for s in valid_fe}
            assert not (v8_repos_set & perm_excl), f"v8 leaked rw6/rw7 repos: {v8_repos_set & perm_excl}"
            assert not (v8_repos_set & fe_repos_set), f"v8 leaked frozen_eval_v8 repos: {v8_repos_set & fe_repos_set}"
            assert not (fe_repos_set & perm_excl), f"frozen_eval_v8 leaked rw6/rw7 repos: {fe_repos_set & perm_excl}"
            assert not (
                {r.split("/")[-1].lower() for r in v8_repos_set}
                & {r.split("/")[-1].lower() for r in (fe_repos_set | perm_excl)}
            ), "Short repository name collision across v8 and locked eval holds!"
            assert not ({s.source_hash for s in valid_v8} & {s.source_hash for s in valid_fe})

            fe_leakage = {
                "repo_overlap_with_v8": 0,
                "repo_overlap_with_rw6_rw7": 0,
                "short_name_overlap": 0,
                "source_hash_overlap_with_v8": 0,
                "cross_split_near_duplicates_removed": len(cross_bad_sids),
            }

            audit_fe = _export_v8_dataset(
                repo=self.repo,
                out_dir=v8_dir,
                file_prefix="frozen_eval_v8.0.0",
                dataset_version="frozen_eval_v8.0.0",
                description="Frozen unseen evaluation dataset v8.0.0 across disjoint GitHub and InferredBugs repositories",
                valid_samples=valid_fe,
                all_exclusions=excl_fe,
                repos_by_id=repos_fe,
                dup_stats=dup_stats_fe,
                near_dup_stats=near_stats_fe,
                leakage_analysis=fe_leakage,
                total_collected_raw=len(raw_fe) + len(excl_fe) - len(dedup_excl_fe) - len(near_excl_fe),
            )

        return {
            "v8_audit": audit_v8.model_dump(),
            "frozen_eval_v8_audit": audit_fe.model_dump(),
        }
