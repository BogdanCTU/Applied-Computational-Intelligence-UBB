"""Resumable GitHub C# repository discovery with rate-limit handling and fork lineage tracking."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from application.config import RAW_GITHUB_DIR, TEMP_DIR, DatasetConfig
from dataset.collectors.base import BaseCollector
from dataset.validators.provenance import (
    canonicalize_repo_family,
    load_baseline_benchmark_exclusions,
    now_utc_iso,
)
from utilities.io_utils import read_json, read_jsonl, write_json, write_jsonl


PERMISSIVE_GITHUB_LICENSES = {
    "MIT",
    "Apache-2.0",
    "BSD-3-Clause",
    "BSD-2-Clause",
    "ISC",
    "MPL-2.0",
    "LGPL-3.0",
    "Unlicense",
}

_DEFAULT_CURATED_CSHARP_REPOS: List[Dict[str, Any]] = [
    {"full_name": "DapperLib/Dapper", "license": "Apache-2.0", "default_branch": "main", "stars": 17000},
    {"full_name": "Humanizr/Humanizer", "license": "MIT", "default_branch": "main", "stars": 9000},
    {"full_name": "serilog/serilog", "license": "Apache-2.0", "default_branch": "dev", "stars": 7000},
    {"full_name": "AutoMapper/AutoMapper", "license": "MIT", "default_branch": "master", "stars": 9800},
    {"full_name": "JamesNK/Newtonsoft.Json", "license": "MIT", "default_branch": "master", "stars": 11000},
    {"full_name": "fluentassertions/fluentassertions", "license": "Apache-2.0", "default_branch": "main", "stars": 3700},
    {"full_name": "HangfireIO/Hangfire", "license": "LGPL-3.0", "default_branch": "main", "stars": 9600},
    {"full_name": "nodatime/nodatime", "license": "Apache-2.0", "default_branch": "main", "stars": 2500},
]

_DEFAULT_SEARCH_PARTITIONS: Tuple[str, ...] = (
    "language:C# stars:>=5000 archived:false",
    "language:C# stars:1500..4999 archived:false",
    "language:C# stars:500..1499 archived:false",
    "language:C# stars:200..499 archived:false",
    "language:C# stars:75..199 archived:false",
)


def get_github_token_from_env() -> str:
    """Read optional GitHub API token from environment without hardcoding credentials."""
    return (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "").strip()


class GitHubRepositoryDiscovery(BaseCollector):
    """Discovers genuine, maintained, permissively licensed C# repositories via GitHub REST API."""

    source_name = "github_discovery"
    API_BASE = "https://api.github.com"

    def __init__(
        self,
        raw_dir: Path = RAW_GITHUB_DIR,
        discovery_state_path: Path = TEMP_DIR / "github_discovery_state.json",
        config: DatasetConfig | None = None,
    ) -> None:
        super().__init__(raw_dir=raw_dir, config=config)
        self.repos_path = self.raw_dir / "repos_discovered.jsonl"
        self.discovery_state_path = Path(discovery_state_path)
        self.discovery_state_path.parent.mkdir(parents=True, exist_ok=True)
        token = get_github_token_from_env()
        self.authenticated = bool(token)
        if token:
            self.session.headers["Authorization"] = f"Bearer {token}"
        self.session.headers["Accept"] = "application/vnd.github+json"

    def get_rate_limit_diagnostics(self) -> Dict[str, Any]:
        """Query GitHub /rate_limit endpoint and return diagnostic quotas."""
        try:
            resp = self.request_with_retry(f"{self.API_BASE}/rate_limit")
            resources = (resp.json() or {}).get("resources") or {}
            return {
                "authenticated": self.authenticated,
                "core": resources.get("core", {}),
                "search": resources.get("search", {}),
                "auth_hint": (
                    "Authenticated via GITHUB_TOKEN/GH_TOKEN."
                    if self.authenticated
                    else "Unauthenticated (60 core req/hr, 10 search req/min). Set GITHUB_TOKEN env var for 5,000 req/hr."
                ),
            }
        except Exception as exc:
            return {
                "authenticated": self.authenticated,
                "error": str(exc),
                "auth_hint": "Set GITHUB_TOKEN env var for authenticated GitHub API access.",
            }

    def _respect_rate_limit(self, response: Any, is_search: bool = False) -> Tuple[bool, str]:
        remaining_raw = response.headers.get("X-RateLimit-Remaining")
        reset_raw = response.headers.get("X-RateLimit-Reset")
        if remaining_raw is not None and remaining_raw.isdigit():
            rem = int(remaining_raw)
            floor = 1 if is_search else 3
            if rem <= floor:
                wait_msg = f"rate_limit_exhausted(remaining={rem}, reset={reset_raw})"
                return False, wait_msg
        return True, "ok"

    def load_discovered_repos(self) -> List[Dict[str, Any]]:
        if self.repos_path.exists():
            return read_jsonl(self.repos_path)
        return []

    def discover(
        self,
        max_repos: int = 200,
        partitions: Sequence[str] = _DEFAULT_SEARCH_PARTITIONS,
        per_page: int = 100,
        max_pages_per_partition: int = 5,
        force: bool = False,
        include_curated_fallback: bool = True,
    ) -> Dict[str, Any]:
        """Discover C# repositories incrementally with checkpointing and benchmark isolation."""
        if not self.authenticated:
            self.logger.info(
                "GITHUB_TOKEN / GH_TOKEN is not set. Running unauthenticated GitHub discovery "
                "(10 search req/min, 60 core req/hr). Export GITHUB_TOKEN for large-scale GitHub mining."
            )

        existing = [] if force else self.load_discovered_repos()
        if existing and len(existing) >= max_repos and not force:
            return {
                "status": "cached",
                "authenticated": self.authenticated,
                "total_repos": len(existing),
                "repos": existing[:max_repos],
            }

        state = {} if force else (read_json(self.discovery_state_path) if self.discovery_state_path.exists() else {})
        completed_queries = set(state.get("completed_queries", []))
        exclusions = load_baseline_benchmark_exclusions()

        repos_by_name: Dict[str, Dict[str, Any]] = {
            str(r["full_name"]).lower(): r for r in existing if r.get("full_name")
        }
        seen_families: set[str] = {
            str(r.get("repo_family") or canonicalize_repo_family(r["full_name"]))
            for r in existing
            if r.get("full_name")
        }

        rate_limited = False
        stop_reason = "completed"

        for query in partitions:
            if len(repos_by_name) >= max_repos or rate_limited:
                break
            if query in completed_queries:
                continue

            for page in range(1, max_pages_per_partition + 1):
                if len(repos_by_name) >= max_repos:
                    break
                try:
                    resp = self.request_with_retry(
                        f"{self.API_BASE}/search/repositories",
                        params={
                            "q": query,
                            "sort": "updated",
                            "order": "desc",
                            "per_page": min(100, per_page),
                            "page": page,
                        },
                    )
                except Exception as exc:
                    self.logger.warning(f"GitHub search stopped on query='{query}' page={page}: {exc}")
                    stop_reason = f"search_error: {exc}"
                    rate_limited = True
                    break

                items = (resp.json() or {}).get("items") or []
                if not items:
                    break

                for item in items:
                    full_name = str(item.get("full_name") or "").strip()
                    if not full_name:
                        continue
                    low = full_name.lower()
                    if item.get("archived") or item.get("disabled"):
                        continue
                    spdx = str(((item.get("license") or {}).get("spdx_id")) or "").strip()
                    if spdx not in PERMISSIVE_GITHUB_LICENSES:
                        continue
                    if item.get("fork") and not self.authenticated:
                        continue  # Avoid forks unless parent can be resolved cleanly

                    family = canonicalize_repo_family(full_name)
                    if (
                        low in exclusions["repositories"]
                        or family in exclusions["repo_families"]
                        or low in repos_by_name
                        or (family and family in seen_families)
                    ):
                        continue

                    repos_by_name[low] = {
                        "full_name": full_name,
                        "html_url": str(item.get("html_url") or f"https://github.com/{full_name}"),
                        "default_branch": str(item.get("default_branch") or "main"),
                        "language": str(item.get("language") or "C#"),
                        "license": spdx,
                        "stars": int(item.get("stargazers_count") or 0),
                        "size_kb": int(item.get("size") or 0),
                        "is_fork": bool(item.get("fork")),
                        "repo_family": family,
                        "pushed_at": str(item.get("pushed_at") or ""),
                        "discovered_at_utc": now_utc_iso(),
                    }
                    if family:
                        seen_families.add(family)
                    if len(repos_by_name) >= max_repos:
                        break

                ok_rl, rl_msg = self._respect_rate_limit(resp, is_search=True)
                if not ok_rl:
                    self.logger.warning(f"Stopping GitHub discovery cleanly: {rl_msg}")
                    stop_reason = rl_msg
                    rate_limited = True
                    break
                if len(items) < min(100, per_page):
                    break
                time.sleep(0.35 if self.authenticated else 1.2)

            if not rate_limited:
                completed_queries.add(query)
            write_jsonl(self.repos_path, list(repos_by_name.values()))
            write_json(
                self.discovery_state_path,
                {
                    "completed_queries": sorted(completed_queries),
                    "total_discovered": len(repos_by_name),
                    "updated_at_utc": now_utc_iso(),
                },
            )

        if not repos_by_name and include_curated_fallback:
            for item in _DEFAULT_CURATED_CSHARP_REPOS:
                full_name = item["full_name"]
                low = full_name.lower()
                family = canonicalize_repo_family(full_name)
                if low in exclusions["repositories"] or family in exclusions["repo_families"]:
                    continue
                repos_by_name[low] = {
                    **item,
                    "html_url": f"https://github.com/{full_name}",
                    "language": "C#",
                    "is_fork": False,
                    "repo_family": family,
                    "discovered_at_utc": now_utc_iso(),
                }
            write_jsonl(self.repos_path, list(repos_by_name.values()))
            stop_reason = "curated_fallback"

        repo_list = list(repos_by_name.values())
        return {
            "status": "rate_limited_partial" if rate_limited else stop_reason,
            "authenticated": self.authenticated,
            "total_repos": len(repo_list),
            "repos": repo_list[:max_repos],
        }

    def collect(self, limit: Optional[int] = None, force: bool = False) -> Dict[str, Any]:
        return self.discover(max_repos=limit or 200, force=force)
