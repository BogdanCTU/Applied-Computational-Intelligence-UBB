import json
import os
from pathlib import Path
from typing import Any, Dict, List, Set, TextIO, Tuple

from kroma.paths import checkpoints_dir, predictions_dir, resolve_project_path


def load_config(filepath: str | Path) -> Any:
    """
    Load configuration from a JSON or JSONL file. Returns:
      - dict for .json
      - dict for single-line .jsonl
      - list of dicts for multi-line .jsonl
    """
    path = resolve_project_path(filepath)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return {}
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        records = [json.loads(line) for line in text.splitlines() if line.strip()]
        return records[0] if len(records) == 1 else records


def load_cache(filepath: str | Path, key_field: str = "concept_code") -> Dict[str, Dict[str, List[Any]]]:
    """
    Load a JSONL cache file, merging entries by the given key_field.
    Each entry should have lists under 'parents', 'children', 'synonyms', 'labels'.
    Returns a dict mapping key -> merged record with lists.
    """
    cache: Dict[str, Dict[str, Set[Any]]] = {}
    path = resolve_project_path(filepath)
    if not path.exists():
        raise FileNotFoundError(f"Cache file not found: {path}")

    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            record = json.loads(line)
            key = record.get(key_field)
            if key is None:
                continue
            if key not in cache:
                cache[key] = {field: set() for field in ["parents", "children", "synonyms", "labels"]}
            for field in ["parents", "children", "synonyms", "labels"]:
                values = record.get(field)
                if isinstance(values, list):
                    cache[key][field].update(values)
    return {k: {fld: list(vset) for fld, vset in fields.items()} for k, fields in cache.items()}


def get_predicted_pairs_and_file(
    task_name: str,
    method_name: str,
    agent_name: str = None,
    debate: bool = False,
    size: str = None,
    reasoning: bool = False,
    baseline: bool = False,
    active_learning: bool = False,
    compare_models: bool = False,
    bisim: bool = True,
    run_id: str = None,
    checkpoint_key: str = None,
) -> Tuple[Set[Tuple[str, str]], List[Dict], TextIO]:
    """Open checkpoint/prediction JSONL file under 4_TemporalCache/checkpoints/ or 5_Build/predictions/."""
    mode = "baseline" if baseline else "results"
    safe_agent = (agent_name or "ensemble").replace("/", "-").replace(":", "-")

    if checkpoint_key:
        ckpt_dir = checkpoints_dir() / mode / task_name
        ckpt_dir.mkdir(parents=True, exist_ok=True)
        filepath = ckpt_dir / f"{safe_agent}_{task_name}_{checkpoint_key}.jsonl"
    else:
        out_dir = predictions_dir() / mode / task_name
        out_dir.mkdir(parents=True, exist_ok=True)
        suffix = f"_{run_id}" if run_id else ""
        filepath = out_dir / f"{safe_agent}_{task_name}{suffix}.jsonl"

    filepath.touch(exist_ok=True)

    keys: Set[Tuple[str, str]] = set()
    predicted: List[Dict] = []
    for line in filepath.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
            key = (rec["source"], rec["target"])
            if key not in keys:
                keys.add(key)
                predicted.append(rec)
        except json.JSONDecodeError:
            continue

    handle = filepath.open("a+", encoding="utf-8")
    handle.seek(0, os.SEEK_END)
    return keys, predicted, handle
