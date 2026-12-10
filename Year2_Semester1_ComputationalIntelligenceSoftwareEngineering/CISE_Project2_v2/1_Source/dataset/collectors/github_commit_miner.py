"""Resumable GitHub bug-fix commit miner using Roslyn pair extraction and multi-level verification."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from application.config import MANUAL_REVIEW_DIR, RAW_GITHUB_DIR, TEMP_DIR, DatasetConfig
from dataset.collectors.base import BaseCollector
from dataset.collectors.commitpack_collector import classify_commit_defect_category
from dataset.collectors.github_repo_discovery import (
    GitHubRepositoryDiscovery,
    get_github_token_from_env,
)
from dataset.preprocessors.csharp_parser import clean_raw_code, is_likely_csharp, parse_csharp
from dataset.preprocessors.roslyn_pair_extractor import extract_aligned_pairs_batch
from dataset.schema import DatasetRecord
from dataset.validators.label_verifier import export_manual_review_records, verify_bugfix_pair
from dataset.validators.provenance import canonicalize_repo_family, now_utc_iso
from utilities.io_utils import read_jsonl, write_jsonl


_POSITIVE_COMMIT_RE = re.compile(
    r"\b(fix(?:es|ed|ing)?|resolve[sd]?|prevent(?:s|ed|ing)?|patch(?:es|ed)?|guard)\b",
    re.IGNORECASE,
)

_DEFECT_SIGNAL_RE = re.compile(
    r"\b(null|nre|nullreference\w*|argumentnull\w*|crash|bug|exception|leak|dispose\w*|race|deadlock|"
    r"overflow|underflow|outofrange\w*|indexoutofrange\w*|bounds|memory|error|hang|corruption|"
    r"concurrency|xss|sqli|cve-\d+|ghsa-|issue\s*#\d+)\b|#\d+",
    re.IGNORECASE,
)

_NEGATIVE_COMMIT_RE = re.compile(
    r"\b(merge|revert|refactor|reformat|format(?:ting)?|style|lint|whitespace|typo|docs?|readme|"
    r"chore|bump|dependency|dependencies|upgrade|ci|workflow|release|version|cleanup|test\s+only|unit\s+test)\b",
    re.IGNORECASE,
)

_EXCLUDED_CS_PATH_RE = re.compile(
    r"(?:^|/)(?:test|tests|unit[._-]?tests?|integration[._-]?tests?|spec|specs|"
    r"benchmark|benchmarks|sample|samples|example|examples)/|"
    r"(?:tests?|specs?|designer|assemblyinfo)\.cs$|\.g\.cs$|\.generated\.cs$",
    re.IGNORECASE,
)

_TEST_CS_PATH_RE = re.compile(r"(?:test|tests|spec|specs).*\.cs$", re.IGNORECASE)
_ISSUE_REF_RE = re.compile(r"(?:fix(?:es|ed)?|close[sd]?|resolve[sd]?)\s+#\d+|#\d+|CVE-\d{4}-\d{4,7}|GHSA-[a-z0-9-]+", re.IGNORECASE)


class GitHubCommitMiner(BaseCollector):
    """Mines verified before/after C# bug-fix pairs from discovered GitHub repositories."""

    source_name = "github"
    API_BASE = "https://api.github.com"
    RAW_BASE = "https://raw.githubusercontent.com"

    def __init__(
        self,
        raw_dir: Path = RAW_GITHUB_DIR,
        file_cache_dir: Path = TEMP_DIR / "github_file_cache",
        failed_log_path: Path = TEMP_DIR / "github_failed_records.jsonl",
        manual_review_path: Path = MANUAL_REVIEW_DIR / "uncertain_samples.csv",
        config: DatasetConfig | None = None,
    ) -> None:
        super().__init__(raw_dir=raw_dir, config=config)
        self.file_cache_dir = Path(file_cache_dir)
        self.file_cache_dir.mkdir(parents=True, exist_ok=True)
        self.failed_log_path = Path(failed_log_path)
        self.failed_log_path.parent.mkdir(parents=True, exist_ok=True)
        self.manual_review_path = Path(manual_review_path)
        token = get_github_token_from_env()
        self.authenticated = bool(token)
        if token:
            self.session.headers["Authorization"] = f"Bearer {token}"
        self.session.headers["Accept"] = "application/vnd.github+json"

    def _check_rate_limit_ok(self, response: Any) -> bool:
        remaining = response.headers.get("X-RateLimit-Remaining")
        if remaining is not None and remaining.isdigit() and int(remaining) <= 2:
            self.logger.warning(
                f"GitHub API rate limit nearly exhausted (remaining={remaining}); stopping gracefully."
            )
            return False
        return True

    @staticmethod
    def is_candidate_bugfix_message(message: str) -> bool:
        """Apply strict positive and negative heuristics to commit messages."""
        first_line = (message or "").splitlines()[0].strip() if message else ""
        if not first_line or len(first_line) < 12 or len(first_line) > 240:
            return False
        if _NEGATIVE_COMMIT_RE.search(first_line):
            return False
        return bool(_POSITIVE_COMMIT_RE.search(first_line) and _DEFECT_SIGNAL_RE.search(first_line))

    @staticmethod
    def is_valid_production_cs_path(file_path: str) -> bool:
        fp = (file_path or "").strip()
        if not fp.lower().endswith(".cs"):
            return False
        return not bool(_EXCLUDED_CS_PATH_RE.search(fp))

    @staticmethod
    def infer_bug_category(message: str) -> str:
        cat = classify_commit_defect_category(message)
        if cat:
            return cat
        low = (message or "").lower()
        if any(k in low for k in ("null", "nre", "nullreference")):
            return "NULL_DEREFERENCE"
        if any(k in low for k in ("leak", "dispose", "stream", "handle")):
            return "RESOURCE_LEAK"
        if any(k in low for k in ("race", "deadlock", "lock", "thread", "concurrent", "configureawait")):
            return "CONCURRENCY_DEFECT"
        if any(k in low for k in ("outofrange", "bounds", "overflow", "index", "length")):
            return "BOUNDARY_CHECK"
        if any(k in low for k in ("cve-", "xss", "sqli", "traversal", "security", "ghsa-")):
            return "SECURITY_FIX"
        if any(k in low for k in ("exception", "crash", "tryparse", "catch")):
            return "EXCEPTION_HANDLING"
        return "GENERAL_BUG_FIX"

    def _fetch_raw_file_cached(self, repo_full_name: str, commit_sha: str, file_path: str) -> str:
        safe_name = f"{repo_full_name.replace('/', '_')}__{commit_sha[:12]}__{Path(file_path).name}"
        cache_path = self.file_cache_dir / safe_name
        if cache_path.exists():
            return clean_raw_code(cache_path.read_text(encoding="utf-8", errors="replace"))
        url = f"{self.RAW_BASE}/{repo_full_name}/{commit_sha}/{file_path.lstrip('/')}"
        resp = self.request_with_retry(url)
        text = clean_raw_code(resp.text)
        cache_path.write_text(text, encoding="utf-8")
        return text

    def _append_failed(self, repo: str, sha: str, reason: str) -> None:
        existing = read_jsonl(self.failed_log_path) if self.failed_log_path.exists() else []
        existing.append({"repository": repo, "commit_id": sha, "reason": reason, "ts": now_utc_iso()})
        write_jsonl(self.failed_log_path, existing[-2000:])

    def collect(
        self,
        limit: Optional[int] = None,
        force: bool = False,
        max_repos: Optional[int] = None,
        max_commits_per_repo: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Discover C# repos if needed and mine verified before/after bug-fix pairs."""
        existing_records = [] if force else self.load_cached_records()
        state = {} if force else (self.load_state() or {})
        repo_cap = max_repos or self.config.github_max_repos
        commit_cap = max_commits_per_repo or self.config.github_max_commits_per_repo
        if (
            self.records_path.exists()
            and not force
            and limit is None
            and state.get("status") == "completed"
            and int(state.get("repos_inspected", 0)) >= repo_cap
        ):
            stats = dict(state)
            stats["source"] = self.source_name
            stats["status"] = "cached"
            stats["total_records"] = len(existing_records)
            return stats

        discovery = GitHubRepositoryDiscovery(raw_dir=self.raw_dir, config=self.config)
        disc_res = discovery.discover(max_repos=repo_cap, force=force)
        repos = disc_res.get("repos", [])[:repo_cap]

        seen_ids: Set[str] = {str(r["sample_id"]) for r in existing_records}
        processed_commits: Set[str] = set(state.get("processed_commits", []))
        records: List[Dict[str, Any]] = list(existing_records)
        manual_review_rows: List[Dict[str, Any]] = []

        commits_inspected = int(state.get("commits_inspected", 0))
        commits_matched_filter = int(state.get("commits_matched_filter", 0))
        rejected_counts: Dict[str, int] = dict(state.get("rejected_counts", {}))
        rate_limited = False

        try:
            for repo_item in repos:
                if limit is not None and len(records) >= limit:
                    break
                if rate_limited:
                    break
                repo_name = str(repo_item.get("full_name") or "")
                if not repo_name:
                    continue
                repo_license = str(repo_item.get("license") or "Unknown")
                repo_url = str(repo_item.get("html_url") or f"https://github.com/{repo_name}")
                repo_family = str(repo_item.get("repo_family") or canonicalize_repo_family(repo_name))
                default_branch = str(repo_item.get("default_branch") or "")

                try:
                    params: Dict[str, Any] = {"per_page": min(100, commit_cap)}
                    if default_branch:
                        params["sha"] = default_branch
                    commits_resp = self.request_with_retry(
                        f"{self.API_BASE}/repos/{repo_name}/commits",
                        params=params,
                    )
                except Exception as exc:
                    self._append_failed(repo_name, "", f"commits_list_error: {exc}")
                    continue

                if not self._check_rate_limit_ok(commits_resp):
                    rate_limited = True
                    break

                for c_item in (commits_resp.json() or [])[:commit_cap]:
                    if limit is not None and len(records) >= limit:
                        break
                    sha = str(c_item.get("sha") or "")
                    if not sha or sha in processed_commits:
                        continue
                    parents = c_item.get("parents") or []
                    if len(parents) != 1:
                        processed_commits.add(sha)
                        continue

                    msg = str((c_item.get("commit") or {}).get("message") or "")
                    commits_inspected += 1
                    if not self.is_candidate_bugfix_message(msg):
                        processed_commits.add(sha)
                        continue

                    try:
                        detail_resp = self.request_with_retry(
                            f"{self.API_BASE}/repos/{repo_name}/commits/{sha}"
                        )
                    except Exception as exc:
                        self._append_failed(repo_name, sha, f"commit_detail_error: {exc}")
                        if "403" in str(exc) or "429" in str(exc):
                            rate_limited = True
                            break
                        continue

                    if not self._check_rate_limit_ok(detail_resp):
                        rate_limited = True
                        break

                    processed_commits.add(sha)
                    detail = detail_resp.json() or {}
                    parent_sha = str(parents[0]["sha"])
                    files = detail.get("files") or []
                    has_regression_test = any(
                        _TEST_CS_PATH_RE.search(str(f.get("filename") or "")) for f in files
                    )
                    cs_files = [
                        f
                        for f in files
                        if f.get("status") == "modified"
                        and self.is_valid_production_cs_path(str(f.get("filename") or ""))
                    ]
                    if not (1 <= len(cs_files) <= 4):
                        rejected_counts["file_count_out_of_range"] = rejected_counts.get("file_count_out_of_range", 0) + 1
                        continue
                    total_changes = sum(int(f.get("changes", 0)) for f in cs_files)
                    if total_changes == 0 or total_changes > 100:
                        rejected_counts["commit_too_large"] = rejected_counts.get("commit_too_large", 0) + 1
                        continue

                    commits_matched_filter += 1
                    category = self.infer_bug_category(msg)
                    issue_refs = _ISSUE_REF_RE.findall(msg)
                    evidence_url = f"{repo_url}/commit/{sha}"

                    batch_inputs: List[Tuple[str, str, str]] = []
                    fpath_map: Dict[str, str] = {}
                    for f_obj in cs_files:
                        fpath = str(f_obj["filename"])
                        try:
                            before_code = self._fetch_raw_file_cached(repo_name, parent_sha, fpath)
                            after_code = self._fetch_raw_file_cached(repo_name, sha, fpath)
                        except Exception as exc:
                            self._append_failed(repo_name, sha, f"raw_fetch_error:{fpath}:{exc}")
                            continue
                        if not (is_likely_csharp(before_code) and is_likely_csharp(after_code)):
                            continue
                        fkey = f"{sha[:12]}::{fpath}"
                        batch_inputs.append((fkey, before_code, after_code))
                        fpath_map[fkey] = fpath

                    if not batch_inputs:
                        continue

                    extracted_map = extract_aligned_pairs_batch(
                        batch_inputs,
                        min_chars=self.config.min_chars,
                        max_chars=self.config.max_chars,
                    )
                    for fkey, ex_res in extracted_map.items():
                        fpath = fpath_map[fkey]
                        for rej in ex_res.get("rejected", []):
                            rkey = str(rej.get("reason") or "extractor_rejected")
                            rejected_counts[rkey] = rejected_counts.get(rkey, 0) + 1

                        kept_for_file = 0
                        for idx, ep in enumerate(ex_res.get("pairs", [])):
                            if kept_for_file >= 2:
                                break
                            if limit is not None and len(records) >= limit:
                                break
                            pb = parse_csharp(ep.before_code)
                            pa = parse_csharp(ep.after_code)
                            if (
                                pb.error_ratio > self.config.max_syntax_error_ratio
                                or pa.error_ratio > self.config.max_syntax_error_ratio
                            ):
                                rejected_counts["syntax_error_ratio"] = rejected_counts.get("syntax_error_ratio", 0) + 1
                                continue

                            ver = verify_bugfix_pair(
                                before_code=ep.before_code,
                                after_code=ep.after_code,
                                bug_category=category,
                                source=self.source_name,
                                commit_message=msg,
                                has_regression_test=has_regression_test,
                                linked_issue_refs=issue_refs,
                                roslyn_deltas={
                                    "roslyn_null_diag_delta": ep.roslyn_null_diag_delta,
                                    "roslyn_disposable_delta": ep.roslyn_disposable_delta,
                                    "roslyn_unassigned_delta": ep.roslyn_unassigned_delta,
                                },
                            )
                            pair_id = f"github::{repo_name}::{sha[:12]}::{Path(fpath).name}::{ep.sample_type[0].lower()}{idx}"
                            if ver.status == "manual_review":
                                manual_review_rows.append(
                                    {
                                        "pair_id": pair_id,
                                        "source": self.source_name,
                                        "repository": repo_name,
                                        "commit_id": sha,
                                        "file_path": fpath,
                                        "entity_name": ep.entity_name,
                                        "sample_type": ep.sample_type,
                                        "bug_category": category,
                                        "reason": ver.reason,
                                        "evidence_signals": ",".join(ver.evidence_signals),
                                        "evidence_url": evidence_url,
                                        "diff_preview": ver.diff_preview,
                                    }
                                )
                                rejected_counts["exported_manual_review"] = rejected_counts.get("exported_manual_review", 0) + 1
                                continue
                            if not ver.is_verified:
                                rejected_counts[ver.reason] = rejected_counts.get(ver.reason, 0) + 1
                                continue

                            b_id = f"{pair_id}::bugged"
                            a_id = f"{pair_id}::clean"
                            if b_id in seen_ids:
                                continue

                            ev_str = ",".join(ver.evidence_signals)
                            common_kw = dict(
                                source=self.source_name,
                                repository=repo_name,
                                commit_id=sha,
                                file_path=fpath,
                                sample_type=ep.sample_type,
                                license=repo_license,
                                label_confidence=ver.label_confidence,
                                pair_id=pair_id,
                                is_security_focused=("SECURITY" in category),
                                repository_url=repo_url,
                                repo_family=repo_family,
                                parent_commit_sha=parent_sha,
                                fixed_commit_sha=sha,
                                entity_name=ep.entity_name,
                                evidence_source="github_rest_commit",
                                evidence_url=evidence_url,
                                evidence_signals=ev_str,
                                verification_status="verified",
                            )
                            records.append(
                                DatasetRecord(
                                    sample_id=b_id,
                                    code=ep.before_code,
                                    label=1,
                                    bug_category=category,
                                    parent_sample_id=pair_id,
                                    syntax_valid=pb.syntax_valid,
                                    **common_kw,
                                ).to_dict()
                            )
                            records.append(
                                DatasetRecord(
                                    sample_id=a_id,
                                    code=ep.after_code,
                                    label=0,
                                    bug_category="NONE",
                                    parent_sample_id=b_id,
                                    syntax_valid=pa.syntax_valid,
                                    **common_kw,
                                ).to_dict()
                            )
                            seen_ids.update({b_id, a_id})
                            kept_for_file += 1

                # Checkpoint after every repository
                self.save_state(
                    {
                        "source": self.source_name,
                        "status": "in_progress",
                        "commits_inspected": commits_inspected,
                        "commits_matched_filter": commits_matched_filter,
                        "total_records": len(records),
                        "rejected_counts": rejected_counts,
                        "processed_commits": sorted(processed_commits),
                    }
                )
        except Exception as exc:
            self.logger.warning(f"GitHub mining interrupted: {exc}")

        if manual_review_rows:
            export_manual_review_records(manual_review_rows, output_path=self.manual_review_path)

        stats = {
            "source": self.source_name,
            "status": "rate_limited_partial" if rate_limited else "completed",
            "authenticated": self.authenticated,
            "repos_inspected": len(repos),
            "commits_inspected": commits_inspected,
            "commits_matched_filter": commits_matched_filter,
            "total_records": len(records),
            "unique_repositories": len({r["repository"] for r in records}),
            "manual_review_exported": len(manual_review_rows),
            "rejected_counts": rejected_counts,
            "processed_commits": sorted(processed_commits),
        }
        self.save_results(records, stats)
        self.save_state(stats)
        self.logger.info(
            f"GitHub mining finished ({stats['status']}): {len(records)} records across "
            f"{stats['unique_repositories']} repos ({len(manual_review_rows)} exported for manual review)."
        )
        return stats
