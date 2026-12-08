"""I/O helpers for atomic JSON, JSONL, DataFrame persistence, and hashing."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List

import pandas as pd


def sha256_text(text: str) -> str:
    """Return hexadecimal SHA-256 hash of a UTF-8 string."""
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()


def write_json(path: Path, data: Any, indent: int = 2) -> None:
    """Atomically write JSON data to disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=str(path.parent),
        prefix=f".{path.name}.",
        suffix=".tmp",
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=indent, ensure_ascii=False, default=str)
            handle.write("\n")
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def read_json(path: Path) -> Any:
    """Read JSON data from disk."""
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def write_jsonl(path: Path, records: Iterable[Dict[str, Any]]) -> int:
    """Atomically write records to a JSON Lines file and return count written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=str(path.parent),
        prefix=f".{path.name}.",
        suffix=".tmp",
    )
    count = 0
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            for record in records:
                handle.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
                count += 1
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
    return count


def append_jsonl(path: Path, records: Iterable[Dict[str, Any]]) -> int:
    """Append records to a JSON Lines file and return count appended."""
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with open(path, "a", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
            count += 1
    return count


def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    """Read all records from a JSON Lines file."""
    return list(iter_jsonl(path))


def iter_jsonl(path: Path) -> Iterator[Dict[str, Any]]:
    """Stream records from a JSON Lines file."""
    if not path.exists():
        return
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            stripped = line.strip()
            if stripped:
                yield json.loads(stripped)


def save_dataframe(df: pd.DataFrame, base_path: Path) -> Dict[str, Path]:
    """Save a DataFrame as both Parquet and CSV using base_path without suffix."""
    base_path.parent.mkdir(parents=True, exist_ok=True)
    parquet_path = base_path.with_suffix(".parquet")
    csv_path = base_path.with_suffix(".csv")
    df.to_parquet(parquet_path, index=False)
    df.to_csv(csv_path, index=False)
    return {"parquet": parquet_path, "csv": csv_path}


def load_dataframe(base_or_file_path: Path) -> pd.DataFrame:
    """Load a DataFrame from a Parquet or CSV file (accepts stem or full path)."""
    if base_or_file_path.exists() and base_or_file_path.is_file():
        if base_or_file_path.suffix == ".parquet":
            return pd.read_parquet(base_or_file_path)
        return pd.read_csv(base_or_file_path)

    parquet_path = base_or_file_path.with_suffix(".parquet")
    if parquet_path.exists():
        return pd.read_parquet(parquet_path)

    csv_path = base_or_file_path.with_suffix(".csv")
    if csv_path.exists():
        return pd.read_csv(csv_path)

    raise FileNotFoundError(
        f"Dataset file not found at {base_or_file_path} (.parquet or .csv)."
    )
