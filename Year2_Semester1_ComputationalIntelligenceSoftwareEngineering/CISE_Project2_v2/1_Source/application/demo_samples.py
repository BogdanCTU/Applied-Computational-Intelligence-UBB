"""Loader for manually verified local C# demonstration samples."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from application.config import DEMO_SAMPLES_PATH


REQUIRED_DEMO_FIELDS = {
    "sample_name",
    "source_code",
    "expected_classification",
    "explanation",
    "origin",
    "verification_status",
}


def load_demo_samples(path: Path = DEMO_SAMPLES_PATH) -> List[Dict[str, Any]]:
    """Load manually verified demonstration C# snippets from local JSON."""
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        return []
    valid: List[Dict[str, Any]] = []
    for item in data:
        if isinstance(item, dict) and REQUIRED_DEMO_FIELDS.issubset(item.keys()):
            valid.append(item)
    return valid
