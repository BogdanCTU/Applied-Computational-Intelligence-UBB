"""Run identifiers, SHA-256 checksums, and dataset/model provenance."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from typing import Any, Dict, Optional

from kroma.paths import database_dir, source_dir


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> Optional[str]:
    if not path.exists() or not path.is_file():
        return None
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_source_checksums() -> Dict[str, str]:
    """Compute SHA-256 hashes of core KROMA source modules for reproducibility."""
    root = source_dir() / "kroma"
    hashes: Dict[str, str] = {}
    for file_path in sorted(root.rglob("*.py")):
        rel = str(file_path.relative_to(source_dir()))
        digest = sha256_file(file_path)
        if digest:
            hashes[rel] = digest
    return hashes


def sanitize_token(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", str(value)).strip("-") or "default"


def build_run_signature(config_payload: Dict[str, Any]) -> str:
    """Short deterministic signature sensitive to model, dataset, and settings."""
    encoded = json.dumps(config_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return sha256_bytes(encoded)[:10]


def make_run_id(task_key: str, model_name: str, config_payload: Dict[str, Any]) -> str:
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    sig = build_run_signature(config_payload)
    safe_task = sanitize_token(task_key)
    safe_model = sanitize_token(model_name)
    return f"{ts}_{safe_task}_{safe_model}_{sig}"


def load_dataset_provenance(task_key: str) -> Dict[str, Any]:
    prov_path = database_dir() / "provenance.json"
    if not prov_path.exists():
        return {"status": "unrecorded"}
    try:
        data = json.loads(prov_path.read_text(encoding="utf-8"))
    except Exception:
        return {"status": "unreadable"}
    tracks = data.get("tracks", {})
    return tracks.get(task_key, {"status": "not_listed"})
