"""Repository-family canonicalization, baseline benchmark isolation, and provenance helpers."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Set, Tuple

from application.config import BENCHMARKS_DIR


_FORK_SUFFIX_RE = re.compile(r"(?:[._-](?:fork|mirror|backup|copy|old|legacy|archive|git))+$", re.IGNORECASE)


def now_utc_iso() -> str:
    """Return an ISO-8601 UTC timestamp string."""
    return datetime.now(timezone.utc).isoformat()


def normalize_repository_name(repository: str) -> str:
    """Return lowercased repository identifier with optional .git suffix removed."""
    raw = (repository or "").strip()
    if raw.lower().endswith(".git"):
        raw = raw[:-4]
    return raw.strip().lower()


def canonicalize_repo_family(repository: str, fork_parent: str = "") -> str:
    """Derive a stable repository-family key grouping forks, mirrors, and renamed clones."""
    target = normalize_repository_name(fork_parent) if (fork_parent or "").strip() else normalize_repository_name(repository)
    if not target:
        return ""
    if target.startswith("https://github.com/"):
        target = target[len("https://github.com/") :].strip("/")
    elif target.startswith("http://github.com/"):
        target = target[len("http://github.com/") :].strip("/")

    tail = target.split("/")[-1].strip()
    tail = _FORK_SUFFIX_RE.sub("", tail)
    if len(tail) >= 4:
        return tail
    return target


def build_repository_url(repository: str, source: str = "") -> str:
    """Build a canonical repository URL when missing."""
    raw = (repository or "").strip()
    if not raw:
        return ""
    if raw.startswith("http://") or raw.startswith("https://"):
        return raw
    if "/" in raw and not raw.startswith("inferredbugs::"):
        return f"https://github.com/{raw}"
    if source.lower() == "inferredbugs":
        return "https://github.com/microsoft/InferredBugs"
    return ""


def load_baseline_benchmark_exclusions(
    summary_path: Path = BENCHMARKS_DIR / "baseline_benchmark_summary.json",
) -> Dict[str, Set[str]]:
    """Load repository, repo-family, and hash sets from the preserved 280-sample baseline benchmark."""
    empty: Dict[str, Set[str]] = {
        "repositories": set(),
        "repo_families": set(),
        "exact_hashes": set(),
        "normalized_hashes": set(),
    }
    if not summary_path.exists():
        return empty
    try:
        data: Dict[str, Any] = json.loads(summary_path.read_text(encoding="utf-8"))
    except Exception:
        return empty

    repos = {normalize_repository_name(r) for r in data.get("excluded_repositories_lower", []) if r}
    families = {canonicalize_repo_family(r) for r in repos if r}
    families.update(
        canonicalize_repo_family(t) for t in data.get("excluded_repo_tails_lower", []) if t
    )
    return {
        "repositories": repos,
        "repo_families": {f for f in families if f},
        "exact_hashes": set(data.get("excluded_exact_hashes", [])),
        "normalized_hashes": set(data.get("excluded_normalized_hashes", [])),
    }
