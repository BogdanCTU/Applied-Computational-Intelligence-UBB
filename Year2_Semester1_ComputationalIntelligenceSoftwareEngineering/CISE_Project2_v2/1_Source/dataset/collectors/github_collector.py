"""Collector for Source C: Open-source C# GitHub repositories (REST API, zero Git CLI)."""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from application.config import RAW_GITHUB_DIR, DatasetConfig
from dataset.collectors.base import BaseCollector
from dataset.preprocessors.csharp_parser import (
    clean_raw_code,
    extract_changed_entities,
    has_meaningful_code_change,
    is_likely_csharp,
)
from dataset.schema import DatasetRecord


_DEFAULT_CURATED_CSHARP_REPOS: List[Tuple[str, str]] = [
    ("DapperLib/Dapper", "Apache-2.0"),
    ("Humanizr/Humanizer", "MIT"),
    ("serilog/serilog", "Apache-2.0"),
    ("AutoMapper/AutoMapper", "MIT"),
    ("JamesNK/Newtonsoft.Json", "MIT"),
    ("fluentassertions/fluentassertions", "Apache-2.0"),
    ("HangfireIO/Hangfire", "LGPL-3.0"),
    ("nodatime/nodatime", "Apache-2.0"),
]

_POSITIVE_COMMIT_RE = re.compile(
    r"\b(fix(es|ed|ing)?|resolve[sd]?)\b.*\b"
    r"(null|nre|nullreference|crash|bug|exception|leak|race|deadlock|overflow|"
    r"bounds|dispose|memory|error|hang|corruption|issue\s*#\d+)\b",
    re.IGNORECASE,
)

_NEGATIVE_COMMIT_RE = re.compile(
    r"\b(merge|revert|refactor|format|style|lint|whitespace|typo|docs?|readme|"
    r"chore|bump|dependency|ci|workflow|release|version|cleanup|test\s+only|unit\s+test)\b",
    re.IGNORECASE,
)

_EXCLUDED_CS_PATH_RE = re.compile(
    r"(test|tests|spec|specs|benchmark|sample|example|designer\.cs$|\.g\.cs$|assemblyinfo\.cs$)",
    re.IGNORECASE,
)


class GitHubBugFixCollector(BaseCollector):
    """Collects C# bug-fixing before/after pairs via GitHub public REST API without Git CLI."""

    source_name = "github"
    API_BASE = "https://api.github.com"
    RAW_BASE = "https://raw.githubusercontent.com"

    def __init__(
        self,
        raw_dir: Path = RAW_GITHUB_DIR,
        config: DatasetConfig | None = None,
    ) -> None:
        super().__init__(raw_dir=raw_dir, config=config)
        self.file_cache_dir = self.raw_dir / "cache"
        self.file_cache_dir.mkdir(parents=True, exist_ok=True)
        token = os.environ.get("GITHUB_TOKEN", "").strip()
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
        if not first_line or len(first_line) < 12:
            return False
        if _NEGATIVE_COMMIT_RE.search(first_line):
            return False
        return bool(_POSITIVE_COMMIT_RE.search(first_line))

    @staticmethod
    def is_valid_production_cs_path(file_path: str) -> bool:
        """Return True for non-test, non-generated C# source files."""
        fp = (file_path or "").strip()
        if not fp.lower().endswith(".cs"):
            return False
        return not bool(_EXCLUDED_CS_PATH_RE.search(fp))

    def _discover_repositories(self, max_repos: int) -> List[Tuple[str, str]]:
        """Discover permissive C# repositories, falling back to curated list if rate-limited."""
        repos: List[Tuple[str, str]] = []
        try:
            resp = self.request_with_retry(
                f"{self.API_BASE}/search/repositories",
                params={
                    "q": f"language:C# stars:>={self.config.github_min_stars} archived:false",
                    "sort": "stars",
                    "order": "desc",
                    "per_page": min(30, max_repos * 2),
                },
            )
            for item in resp.json().get("items", []):
                spdx = ((item.get("license") or {}).get("spdx_id") or "").strip()
                if spdx in {"MIT", "Apache-2.0", "BSD-3-Clause", "BSD-2-Clause"}:
                    repos.append((item["full_name"], spdx))
                if len(repos) >= max_repos:
                    break
        except Exception as exc:
            self.logger.warning(
                f"GitHub repository search unavailable ({exc}); using curated permissive C# repositories."
            )

        if not repos:
            return _DEFAULT_CURATED_CSHARP_REPOS[:max_repos]
        return repos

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

    def collect(
        self,
        limit: Optional[int] = None,
        force: bool = False,
        max_repos: Optional[int] = None,
        max_commits_per_repo: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Collect before/after C# bug-fix method and class pairs from GitHub REST API."""
        if self.records_path.exists() and not force and limit is None:
            cached = self.load_cached_records()
            if cached or self.stats_path.exists():
                stats = self.load_state() or {}
                stats["source"] = self.source_name
                stats["status"] = "cached"
                stats["total_records"] = len(cached)
                return stats

        repo_cap = max_repos or self.config.github_max_repos
        commit_cap = max_commits_per_repo or self.config.github_max_commits_per_repo

        existing_records = [] if force else self.load_cached_records()
        seen_ids = {r["sample_id"] for r in existing_records}
        state = {} if force else self.load_state()
        processed_commits = set(state.get("processed_commits", []))
        records = list(existing_records)

        commits_inspected = 0
        commits_matched_filter = 0
        rate_limited = False

        try:
            repos = self._discover_repositories(repo_cap)
            for repo_name, repo_license in repos:
                if limit is not None and len(records) >= limit:
                    break
                if rate_limited:
                    break

                try:
                    commits_resp = self.request_with_retry(
                        f"{self.API_BASE}/repos/{repo_name}/commits",
                        params={"per_page": min(100, commit_cap)},
                    )
                except Exception as exc:
                    self.logger.warning(f"Skipping repo {repo_name}: {exc}")
                    continue

                if not self._check_rate_limit_ok(commits_resp):
                    rate_limited = True
                    break

                for c_item in commits_resp.json()[:commit_cap]:
                    if limit is not None and len(records) >= limit:
                        break
                    sha = c_item.get("sha", "")
                    if not sha or sha in processed_commits:
                        continue
                    parents = c_item.get("parents") or []
                    if len(parents) != 1:
                        continue  # skip merge or root commits

                    msg = (c_item.get("commit") or {}).get("message", "")
                    commits_inspected += 1
                    if not self.is_candidate_bugfix_message(msg):
                        processed_commits.add(sha)
                        continue

                    try:
                        detail_resp = self.request_with_retry(
                            f"{self.API_BASE}/repos/{repo_name}/commits/{sha}"
                        )
                    except Exception as exc:
                        self.logger.warning(f"Failed commit detail {repo_name}@{sha[:8]}: {exc}")
                        continue

                    if not self._check_rate_limit_ok(detail_resp):
                        rate_limited = True
                        break

                    processed_commits.add(sha)
                    detail = detail_resp.json()
                    parent_sha = parents[0]["sha"]
                    files = detail.get("files") or []
                    cs_files = [
                        f
                        for f in files
                        if f.get("status") == "modified"
                        and self.is_valid_production_cs_path(f.get("filename", ""))
                    ]
                    if not (1 <= len(cs_files) <= 3):
                        continue
                    total_changes = sum(int(f.get("changes", 0)) for f in cs_files)
                    if total_changes == 0 or total_changes > 60:
                        continue

                    commits_matched_filter += 1
                    for f_obj in cs_files:
                        fpath = f_obj["filename"]
                        try:
                            before_code = self._fetch_raw_file_cached(repo_name, parent_sha, fpath)
                            after_code = self._fetch_raw_file_cached(repo_name, sha, fpath)
                        except Exception as exc:
                            self.logger.warning(f"Failed raw fetch {fpath}@{sha[:8]}: {exc}")
                            continue

                        if not (is_likely_csharp(before_code) and is_likely_csharp(after_code)):
                            continue

                        pair_id = f"github::{repo_name}::{sha[:12]}::{Path(fpath).name}"
                        changed_methods = extract_changed_entities(
                            before_code, after_code, entity_type="Method"
                        )
                        for m_idx, (b_m, a_m) in enumerate(changed_methods):
                            if limit is not None and len(records) >= limit:
                                break
                            sub_id = f"{pair_id}::m{m_idx}"
                            b_id = f"{sub_id}::bugged"
                            a_id = f"{sub_id}::clean"
                            if b_id in seen_ids:
                                continue
                            records.append(
                                DatasetRecord(
                                    sample_id=b_id,
                                    source=self.source_name,
                                    repository=repo_name,
                                    commit_id=sha,
                                    file_path=fpath,
                                    code=b_m.code,
                                    label=1,
                                    bug_category="GENERAL_BUG_FIX",
                                    sample_type="Method",
                                    parent_sample_id=pair_id,
                                    license=repo_license,
                                    label_confidence="medium",
                                    pair_id=pair_id,
                                    is_security_focused=False,
                                ).to_dict()
                            )
                            records.append(
                                DatasetRecord(
                                    sample_id=a_id,
                                    source=self.source_name,
                                    repository=repo_name,
                                    commit_id=sha,
                                    file_path=fpath,
                                    code=a_m.code,
                                    label=0,
                                    bug_category="NONE",
                                    sample_type="Method",
                                    parent_sample_id=b_id,
                                    license=repo_license,
                                    label_confidence="medium",
                                    pair_id=pair_id,
                                    is_security_focused=False,
                                ).to_dict()
                            )
                            seen_ids.update({b_id, a_id})

                        changed_classes = extract_changed_entities(
                            before_code, after_code, entity_type="Class"
                        )
                        for c_idx, (b_c, a_c) in enumerate(changed_classes):
                            if limit is not None and len(records) >= limit:
                                break
                            if (
                                len(b_c.code) > self.config.max_chars
                                or len(a_c.code) > self.config.max_chars
                                or not has_meaningful_code_change(b_c.code, a_c.code)
                            ):
                                continue
                            sub_id = f"{pair_id}::c{c_idx}"
                            b_id = f"{sub_id}::bugged"
                            a_id = f"{sub_id}::clean"
                            if b_id in seen_ids:
                                continue
                            records.append(
                                DatasetRecord(
                                    sample_id=b_id,
                                    source=self.source_name,
                                    repository=repo_name,
                                    commit_id=sha,
                                    file_path=fpath,
                                    code=b_c.code,
                                    label=1,
                                    bug_category="GENERAL_BUG_FIX",
                                    sample_type="Class",
                                    parent_sample_id=pair_id,
                                    license=repo_license,
                                    label_confidence="medium",
                                    pair_id=pair_id,
                                    is_security_focused=False,
                                ).to_dict()
                            )
                            records.append(
                                DatasetRecord(
                                    sample_id=a_id,
                                    source=self.source_name,
                                    repository=repo_name,
                                    commit_id=sha,
                                    file_path=fpath,
                                    code=a_c.code,
                                    label=0,
                                    bug_category="NONE",
                                    sample_type="Class",
                                    parent_sample_id=b_id,
                                    license=repo_license,
                                    label_confidence="medium",
                                    pair_id=pair_id,
                                    is_security_focused=False,
                                ).to_dict()
                            )
                            seen_ids.update({b_id, a_id})

                # Checkpoint after each repo
                self.save_state({"processed_commits": sorted(processed_commits)})

        except Exception as exc:
            self.logger.warning(f"GitHub collection interrupted: {exc}")

        stats = {
            "source": self.source_name,
            "status": "rate_limited_partial" if rate_limited else "completed",
            "commits_inspected": commits_inspected,
            "commits_matched_filter": commits_matched_filter,
            "total_records": len(records),
            "processed_commits": sorted(processed_commits),
        }
        self.save_results(records, stats)
        self.save_state(stats)
        self.logger.info(
            f"GitHub collection finished ({stats['status']}): "
            f"{len(records)} records from {commits_matched_filter} filtered commits."
        )
        return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Collect C# bug-fix pairs from GitHub REST API.")
    parser.add_argument("--limit", type=int, default=None, help="Maximum records to collect.")
    parser.add_argument("--force", action="store_true", help="Ignore cached records and state.")
    parser.add_argument("--max-repos", type=int, default=None, help="Maximum repositories to inspect.")
    parser.add_argument("--max-commits", type=int, default=None, help="Maximum commits per repository.")
    args = parser.parse_args()
    collector = GitHubBugFixCollector()
    result = collector.collect(
        limit=args.limit,
        force=args.force,
        max_repos=args.max_repos,
        max_commits_per_repo=args.max_commits,
    )
    print(json.dumps({k: v for k, v in result.items() if k != "processed_commits"}, indent=2))


if __name__ == "__main__":
    main()
