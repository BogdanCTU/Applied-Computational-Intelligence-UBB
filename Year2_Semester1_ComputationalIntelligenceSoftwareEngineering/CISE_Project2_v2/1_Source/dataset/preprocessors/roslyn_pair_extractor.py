"""Batch Roslyn symbol-aligned before/after C# pair extractor with Tree-sitter fallback."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from dataset.preprocessors.csharp_parser import (
    clean_raw_code,
    extract_changed_entities,
    has_meaningful_code_change,
)
from dataset.preprocessors.roslyn_features import ROSLYN_DLL_PATH, is_roslyn_available


@dataclass
class ExtractedEntityPair:
    """Aligned before/after C# method or class pair with optional Roslyn deltas."""

    entity_name: str
    sample_type: str  # "Method" or "Class"
    before_code: str
    after_code: str
    token_diff_count: int = 0
    roslyn_null_diag_delta: float = 0.0
    roslyn_disposable_delta: float = 0.0
    roslyn_unassigned_delta: float = 0.0
    before_syntax_errors: float = 0.0
    after_syntax_errors: float = 0.0
    extractor_backend: str = "roslyn"


def _fallback_extract_pairs_treesitter(
    before_code: str,
    after_code: str,
    min_chars: int = 30,
    max_chars: int = 3500,
) -> Tuple[List[ExtractedEntityPair], List[Dict[str, str]]]:
    pairs: List[ExtractedEntityPair] = []
    for stype in ("Method", "Class"):
        entities = extract_changed_entities(before_code, after_code, entity_type=stype)
        for b_ent, a_ent in entities:
            bc = clean_raw_code(b_ent.code)
            ac = clean_raw_code(a_ent.code)
            if not (min_chars <= len(bc) <= max_chars and min_chars <= len(ac) <= max_chars):
                continue
            if not has_meaningful_code_change(bc, ac):
                continue
            qual_name = f"{b_ent.enclosing_class}.{b_ent.name}" if b_ent.enclosing_class else b_ent.name
            pairs.append(
                ExtractedEntityPair(
                    entity_name=qual_name,
                    sample_type=stype,
                    before_code=bc,
                    after_code=ac,
                    extractor_backend="tree_sitter_fallback",
                )
            )
    return pairs, []


def extract_aligned_pairs_batch(
    file_pairs: Sequence[Tuple[str, str, str]],
    dll_path: Path = ROSLYN_DLL_PATH,
    min_chars: int = 30,
    max_chars: int = 3500,
    batch_size: int = 80,
    timeout_seconds: int = 120,
) -> Dict[str, Dict[str, Any]]:
    """Extract symbol-aligned Method/Class pairs for a batch of (pair_key, before_file, after_file).

    Uses the local .NET 9 Roslyn compiler analyzer in ``extract_pairs`` mode, falling back
    automatically to Tree-sitter alignment when the .NET binary is unavailable.
    """
    results: Dict[str, Dict[str, Any]] = {}
    if not file_pairs:
        return results

    if not is_roslyn_available(dll_path):
        for key, before_code, after_code in file_pairs:
            pairs, rejected = _fallback_extract_pairs_treesitter(
                before_code, after_code, min_chars=min_chars, max_chars=max_chars
            )
            results[key] = {"pairs": pairs, "rejected": rejected}
        return results

    items = list(file_pairs)
    for start in range(0, len(items), batch_size):
        chunk = items[start : start + batch_size]
        ndjson_lines = [
            json.dumps(
                {
                    "id": key,
                    "mode": "extract_pairs",
                    "before_code": clean_raw_code(before_code),
                    "after_code": clean_raw_code(after_code),
                },
                ensure_ascii=False,
            )
            for key, before_code, after_code in chunk
        ]
        stdin_payload = "\n".join(ndjson_lines) + "\n"

        parsed_by_id: Dict[str, Dict[str, Any]] = {}
        try:
            proc = subprocess.run(
                ["dotnet", str(dll_path)],
                input=stdin_payload,
                text=True,
                capture_output=True,
                timeout=timeout_seconds,
                check=False,
            )
            if proc.returncode == 0:
                for line in proc.stdout.splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                        pid = str(obj.get("id") or "")
                        if pid:
                            parsed_by_id[pid] = obj
                    except Exception:
                        continue
        except Exception:
            parsed_by_id = {}

        for key, before_code, after_code in chunk:
            obj = parsed_by_id.get(key)
            if obj is None:
                pairs, rejected = _fallback_extract_pairs_treesitter(
                    before_code, after_code, min_chars=min_chars, max_chars=max_chars
                )
                results[key] = {"pairs": pairs, "rejected": rejected}
                continue

            raw_pairs = obj.get("pairs") or []
            raw_rej = obj.get("rejected") or []
            extracted: List[ExtractedEntityPair] = []
            for p in raw_pairs:
                bc = clean_raw_code(str(p.get("before_code") or ""))
                ac = clean_raw_code(str(p.get("after_code") or ""))
                if not (min_chars <= len(bc) <= max_chars and min_chars <= len(ac) <= max_chars):
                    continue
                if bc == ac:
                    continue
                extracted.append(
                    ExtractedEntityPair(
                        entity_name=str(p.get("entity_name") or ""),
                        sample_type=str(p.get("sample_type") or "Method"),
                        before_code=bc,
                        after_code=ac,
                        token_diff_count=int(p.get("token_diff_count") or 0),
                        roslyn_null_diag_delta=float(p.get("roslyn_null_diag_delta") or 0.0),
                        roslyn_disposable_delta=float(p.get("roslyn_disposable_delta") or 0.0),
                        roslyn_unassigned_delta=float(p.get("roslyn_unassigned_delta") or 0.0),
                        before_syntax_errors=float(p.get("before_syntax_errors") or 0.0),
                        after_syntax_errors=float(p.get("after_syntax_errors") or 0.0),
                        extractor_backend="roslyn",
                    )
                )
            results[key] = {"pairs": extracted, "rejected": list(raw_rej)}

    return results
