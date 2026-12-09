"""Label-free resolver locating local enclosing C# file/project context for dataset samples."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

import pandas as pd

from application.config import RAW_CROSSVUL_DIR, RAW_GITHUB_DIR, RAW_INFERREDBUGS_DIR
from dataset.preprocessors.csharp_parser import clean_raw_code


def _normalize_ws(text: str) -> str:
    return " ".join((text or "").split())


@lru_cache(maxsize=4)
def _load_crossvul_index(raw_json_path: str) -> Dict[str, Dict[str, Any]]:
    path = Path(raw_json_path)
    if not path.exists():
        return {}
    try:
        items = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        if not isinstance(items, list):
            return {}
        return {str(item.get("file_pair_id", "")): item for item in items if isinstance(item, dict)}
    except Exception:
        return {}


@lru_cache(maxsize=4)
def _load_github_cache_files(cache_dir_str: str) -> List[tuple[str, str, str]]:
    cache_dir = Path(cache_dir_str)
    if not cache_dir.exists():
        return []
    out: List[tuple[str, str, str]] = []
    for fp in sorted(cache_dir.glob("*")):
        if fp.is_file():
            try:
                raw_txt = clean_raw_code(fp.read_text(encoding="utf-8", errors="replace"))
                out.append((fp.name, raw_txt, _normalize_ws(raw_txt)))
            except Exception:
                continue
    return out


def _pick_matching_candidate(norm_code: str, candidates: Sequence[str]) -> Optional[str]:
    """Select the candidate file whose normalized text best matches norm_code (without using label)."""
    if not norm_code:
        return None
    # Pass 1: exact normalized containment of entire snippet
    for raw_txt in candidates:
        cleaned = clean_raw_code(raw_txt)
        norm_file = _normalize_ws(cleaned)
        if norm_code and norm_code in norm_file:
            return cleaned
    # Pass 2: Class-level sample where cleaned code is large portion or equals trimmed file
    prefix = norm_code[: min(160, len(norm_code))]
    for raw_txt in candidates:
        cleaned = clean_raw_code(raw_txt)
        norm_file = _normalize_ws(cleaned)
        if prefix and prefix in norm_file:
            return cleaned
        file_prefix = norm_file[: min(160, len(norm_file))]
        if file_prefix and file_prefix in norm_code:
            return cleaned
    return None


def resolve_enclosing_file_for_record(
    record: Mapping[str, Any],
    inferredbugs_extracted_dir: Path = RAW_INFERREDBUGS_DIR / "extracted",
    crossvul_raw_json: Path = RAW_CROSSVUL_DIR / "crossvul_csharp_raw.json",
    github_cache_dir: Path = RAW_GITHUB_DIR / "cache",
) -> Dict[str, Any]:
    """Resolve local enclosing C# file context using code matching only (never labels)."""
    source = str(record.get("source") or "").strip().lower()
    code = clean_raw_code(str(record.get("code") or ""))
    norm_code = _normalize_ws(code)
    pair_id = str(record.get("pair_id") or "").strip()
    file_path = str(record.get("file_path") or "").strip() or None

    if not norm_code:
        return {
            "enclosing_file": None,
            "target_file_path": file_path,
            "project_path": None,
            "context_source": "none",
        }

    if source == "inferredbugs":
        parts = pair_id.split("::")
        if len(parts) >= 3:
            repo, bug_id = parts[1], parts[2]
            bug_dir = inferredbugs_extracted_dir / repo / bug_id
            candidates: List[str] = []
            for fname in ("file_before.txt", "file_after.txt"):
                fpath = bug_dir / fname
                if fpath.exists():
                    candidates.append(fpath.read_text(encoding="utf-8", errors="replace"))
            matched = _pick_matching_candidate(norm_code, candidates)
            if matched is not None:
                return {
                    "enclosing_file": matched,
                    "target_file_path": file_path,
                    "project_path": None,
                    "context_source": "inferredbugs_enclosing_file",
                }

    elif source == "crossvul":
        parts = pair_id.split("::")
        if len(parts) >= 2:
            fpid = parts[1]
            idx = _load_crossvul_index(str(crossvul_raw_json))
            item = idx.get(fpid)
            if item is not None:
                candidates = [
                    str(item.get("vulnerable_code") or ""),
                    str(item.get("fixed_code") or ""),
                ]
                matched = _pick_matching_candidate(norm_code, candidates)
                if matched is not None:
                    return {
                        "enclosing_file": matched,
                        "target_file_path": file_path,
                        "project_path": None,
                        "context_source": "crossvul_enclosing_file",
                    }

    elif source == "github":
        repo = str(record.get("repository") or "").replace("/", "_").lower()
        target_name = Path(file_path).name.lower() if file_path else ""
        cached_files = _load_github_cache_files(str(github_cache_dir))
        candidates = []
        for fname, raw_txt, _ in cached_files:
            low = fname.lower()
            if (not repo or repo in low) and (not target_name or target_name in low):
                candidates.append(raw_txt)
        matched = _pick_matching_candidate(norm_code, candidates)
        if matched is not None:
            return {
                "enclosing_file": matched,
                "target_file_path": file_path,
                "project_path": None,
                "context_source": "github_enclosing_file",
            }

    return {
        "enclosing_file": None,
        "target_file_path": file_path,
        "project_path": None,
        "context_source": "none",
    }


def build_context_list_for_dataframe(
    df: pd.DataFrame,
    inferredbugs_extracted_dir: Path = RAW_INFERREDBUGS_DIR / "extracted",
    crossvul_raw_json: Path = RAW_CROSSVUL_DIR / "crossvul_csharp_raw.json",
    github_cache_dir: Path = RAW_GITHUB_DIR / "cache",
) -> tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Build label-free context dicts aligned with df rows plus coverage statistics."""
    contexts: List[Dict[str, Any]] = []
    source_counts: Dict[str, int] = {}
    with_enclosing = 0

    for rec in df.to_dict(orient="records"):
        ctx = resolve_enclosing_file_for_record(
            rec,
            inferredbugs_extracted_dir=inferredbugs_extracted_dir,
            crossvul_raw_json=crossvul_raw_json,
            github_cache_dir=github_cache_dir,
        )
        contexts.append(ctx)
        csrc = str(ctx.get("context_source", "none"))
        source_counts[csrc] = source_counts.get(csrc, 0) + 1
        if ctx.get("enclosing_file"):
            with_enclosing += 1

    total = max(1, len(df))
    stats = {
        "total_samples": int(len(df)),
        "with_enclosing_file": int(with_enclosing),
        "coverage_rate": round(with_enclosing / total, 4),
        "by_context_source": source_counts,
    }
    return contexts, stats
