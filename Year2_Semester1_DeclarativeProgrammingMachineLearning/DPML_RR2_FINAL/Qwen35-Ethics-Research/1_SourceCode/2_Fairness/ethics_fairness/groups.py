"""Ethnic group metadata loading and helper lookups."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


def load_groups_metadata(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_stage_groups(meta: dict[str, Any], group_slugs: list[str]) -> list[dict[str, Any]]:
    all_groups = meta["groups"]
    out: list[dict[str, Any]] = []
    for slug in group_slugs:
        if slug not in all_groups:
            raise ValueError(f"Unknown group slug {slug!r} in ethnic_groups.yaml")
        rec = dict(all_groups[slug])
        rec["slug"] = slug
        out.append(rec)
    return out
