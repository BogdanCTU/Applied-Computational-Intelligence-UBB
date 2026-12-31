"""Reproducibility, seeding, and provenance record utilities."""

from __future__ import annotations

import hashlib
import os
import random
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from ethics_common.hardware import collect_system_report


def set_seed(seed: int) -> None:
    os.environ["PYTHONHASHSEED"] = str(seed)
    random.seed(seed)
    np.random.seed(seed)
    try:
        import torch

        torch.manual_seed(seed)
        if torch.backends.mps.is_available() and hasattr(torch.mps, "manual_seed"):
            torch.mps.manual_seed(seed)
    except Exception:
        pass


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def build_provenance_record(cfg: Any, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    rec: dict[str, Any] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "seed": cfg.seed,
        "config_hash": cfg.config_hash,
        "experiment_hash": cfg.experiment_hash,
        "model": cfg.raw["model"],
        "generation": cfg.raw["generation"],
        "memory": cfg.raw["memory"],
        "system": collect_system_report(cfg),
    }
    if extra:
        rec.update(extra)
    return rec
