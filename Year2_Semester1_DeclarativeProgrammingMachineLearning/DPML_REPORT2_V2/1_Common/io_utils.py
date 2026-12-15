"""JSONL helpers, file hashing, and test-set freeze verification."""

import hashlib
import json
from pathlib import Path
from typing import Any


def read_jsonl(path: str | Path) -> list[dict[str, Any]]:
    """Load all non-empty JSON lines from a file."""
    rows = []
    with Path(path).open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def write_jsonl(path: str | Path, rows: list[dict[str, Any]]) -> None:
    """Write a list of dicts to a JSONL file."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def append_jsonl(path: str | Path, row: dict[str, Any]) -> None:
    """Append one JSON object as a line to a JSONL file."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def sha256_file(path: str | Path) -> str:
    """Return the hex SHA256 digest of a file."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def freeze_tests(path: str | Path) -> Path:
    """Save the SHA256 digest of a test file beside it."""
    target = Path(path)
    hash_path = target.with_suffix(".sha256")
    digest = sha256_file(target)
    hash_path.write_text(f"{digest}  {target.name}\n", encoding="utf-8")
    return hash_path


def verify_frozen(path: str | Path) -> None:
    """Stop with a clear error if a frozen test file was modified."""
    target = Path(path)
    hash_path = target.with_suffix(".sha256")
    if not hash_path.exists():
        return
    expected = hash_path.read_text(encoding="utf-8").strip().split()[0]
    actual = sha256_file(target)
    if actual != expected:
        raise SystemExit(
            f"Frozen test set changed: {target} (expected {expected}, got {actual})"
        )
