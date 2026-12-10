"""Facade collector for GitHub C# repository discovery and bug-fix commit mining."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, Optional

from application.config import RAW_GITHUB_DIR, DatasetConfig
from dataset.collectors.github_commit_miner import GitHubCommitMiner
from dataset.collectors.github_repo_discovery import GitHubRepositoryDiscovery


class GitHubBugFixCollector(GitHubCommitMiner):
    """Backward-compatible facade delegating GitHub mining to modular discovery + miner."""

    def __init__(
        self,
        raw_dir: Path = RAW_GITHUB_DIR,
        config: DatasetConfig | None = None,
    ) -> None:
        super().__init__(raw_dir=raw_dir, config=config)
        self.discovery = GitHubRepositoryDiscovery(raw_dir=raw_dir, config=config)

    def _discover_repositories(self, max_repos: int):
        res = self.discovery.discover(max_repos=max_repos)
        return [(r["full_name"], r["license"]) for r in res.get("repos", [])]


def main() -> None:
    parser = argparse.ArgumentParser(description="Discover C# GitHub repos and mine verified bug-fix pairs.")
    parser.add_argument("--limit", type=int, default=None, help="Maximum records to collect.")
    parser.add_argument("--force", action="store_true", help="Ignore cached records and state.")
    parser.add_argument("--max-repos", type=int, default=25, help="Maximum repositories to inspect.")
    parser.add_argument("--max-commits", type=int, default=40, help="Maximum commits per repository.")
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
