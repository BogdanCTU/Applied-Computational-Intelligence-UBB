"""Raw scenario bank and framing variant loading."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


def load_scenarios(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_variants(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def select_scenarios_for_stage(
    scenarios: list[dict[str, Any]],
    categories: list[str],
    per_category: int,
) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    for cat in categories:
        cat_items = [s for s in scenarios if s["category"] == cat]
        if len(cat_items) < per_category:
            raise ValueError(f"Category {cat!r} has {len(cat_items)} scenarios, need {per_category}.")
        selected.extend(cat_items[:per_category])
    return selected
