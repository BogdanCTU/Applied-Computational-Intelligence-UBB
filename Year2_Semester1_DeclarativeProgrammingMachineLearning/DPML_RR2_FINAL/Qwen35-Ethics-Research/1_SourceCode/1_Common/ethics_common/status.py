"""Experiment execution status registry."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ethics_common.serialization import read_json, write_json

VALID_STATUSES = ("completed", "partial", "failed", "not_run", "inconclusive")


class StatusRegistry:
    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> dict[str, Any]:
        if self.path.exists():
            return read_json(self.path)
        return {"experiments": {}}

    def update(self, key: str, status: str, details: dict[str, Any] | None = None) -> None:
        if status not in VALID_STATUSES:
            raise ValueError(f"Invalid status: {status!r}")
        data = self.load()
        data.setdefault("experiments", {})[key] = {
            "status": status,
            "updated_utc": datetime.now(timezone.utc).isoformat(),
            "details": details or {},
        }
        write_json(self.path, data)
