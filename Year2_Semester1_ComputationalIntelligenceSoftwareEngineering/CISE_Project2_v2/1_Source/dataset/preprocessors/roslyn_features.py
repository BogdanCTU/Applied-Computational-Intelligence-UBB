"""Python wrapper and scikit-learn transformer for local .NET 9 Roslyn semantic features."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Dict, List, Sequence

import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin

from application.config import SOURCE_DIR, TEMP_DIR
from dataset.preprocessors.csharp_parser import clean_raw_code
from utilities.io_utils import read_json, sha256_text, write_json


ROSLYN_PROJECT_DIR: Path = SOURCE_DIR / "dataset" / "preprocessors" / "roslyn_analyzer"
ROSLYN_DLL_PATH: Path = (
    ROSLYN_PROJECT_DIR / "bin" / "Release" / "net9.0" / "RoslynAnalyzer.dll"
)
ROSLYN_CACHE_PATH: Path = TEMP_DIR / "roslyn_feature_cache.json"
_ROSLYN_MEM_CACHE: Dict[str, tuple[float, Dict[str, Dict[str, float]]]] = {}

ROSLYN_FEATURE_NAMES: List[str] = [
    "roslyn_syntax_errors",
    "roslyn_diag_cs8600",
    "roslyn_diag_cs8602",
    "roslyn_diag_cs8603",
    "roslyn_diag_cs8604",
    "roslyn_diag_null_total",
    "roslyn_diag_cs0165",
    "roslyn_diag_cs0162",
    "roslyn_diag_cs0168_cs0219",
    "roslyn_diag_cs4014",
    "roslyn_diag_cs1998",
    "roslyn_idisposable_creations",
    "roslyn_idisposable_managed",
    "roslyn_idisposable_unmanaged",
    "roslyn_idisposable_unmanaged_ratio",
    "roslyn_df_vars_declared",
    "roslyn_df_always_assigned_ratio",
    "roslyn_df_read_not_always_assigned",
    "roslyn_df_captured_vars",
    "roslyn_df_flows_in_count",
    "roslyn_cf_exit_points",
    "roslyn_cf_reachable_endpoints",
]


def _empty_roslyn_features() -> Dict[str, float]:
    return {name: 0.0 for name in ROSLYN_FEATURE_NAMES}


def is_roslyn_available(dll_path: Path = ROSLYN_DLL_PATH) -> bool:
    """Return True when both dotnet runtime and compiled RoslynAnalyzer.dll exist."""
    return bool(shutil.which("dotnet") and dll_path.exists())


def _normalize_feature_dict(raw_feats: Dict[str, object]) -> Dict[str, float]:
    out = _empty_roslyn_features()
    for name in ROSLYN_FEATURE_NAMES:
        val = raw_feats.get(name, 0.0)
        try:
            out[name] = float(val)  # type: ignore[arg-type]
        except Exception:
            out[name] = 0.0
    return out


def extract_roslyn_features_batch(
    codes: Sequence[str],
    dll_path: Path = ROSLYN_DLL_PATH,
    cache_path: Path = ROSLYN_CACHE_PATH,
    use_cache: bool = True,
) -> List[Dict[str, float]]:
    """Run local .NET Roslyn SemanticModel analyzer over a batch of C# snippets."""
    if not codes:
        return []

    cleaned_codes = [clean_raw_code(str(c) if c is not None else "") for c in codes]
    hashes = [sha256_text(c) for c in cleaned_codes]

    cache: Dict[str, Dict[str, float]] = {}
    if use_cache and cache_path.exists():
        try:
            ckey = str(cache_path.resolve())
            mtime = cache_path.stat().st_mtime
            cached_mem = _ROSLYN_MEM_CACHE.get(ckey)
            if cached_mem is not None and cached_mem[0] == mtime:
                cache = cached_mem[1]
            else:
                loaded = read_json(cache_path)
                if isinstance(loaded, dict):
                    cache = loaded
                    _ROSLYN_MEM_CACHE[ckey] = (mtime, cache)
        except Exception:
            cache = {}

    missing_indices: List[int] = []
    seen_missing_hashes: Dict[str, int] = {}
    for idx, (c, h) in enumerate(zip(cleaned_codes, hashes)):
        if not c:
            continue
        if h not in cache and h not in seen_missing_hashes:
            seen_missing_hashes[h] = idx
            missing_indices.append(idx)

    if missing_indices and is_roslyn_available(dll_path):
        ndjson_lines = [
            json.dumps({"id": hashes[i], "code": cleaned_codes[i]}, ensure_ascii=False)
            for i in missing_indices
        ]
        stdin_payload = "\n".join(ndjson_lines) + "\n"
        try:
            proc = subprocess.run(
                ["dotnet", str(dll_path)],
                input=stdin_payload,
                text=True,
                capture_output=True,
                timeout=max(30, min(600, 15 + len(missing_indices) // 10)),
                check=False,
            )
            if proc.returncode == 0 and proc.stdout:
                updated_cache = False
                for line in proc.stdout.splitlines():
                    line_s = line.strip()
                    if not line_s:
                        continue
                    try:
                        obj = json.loads(line_s)
                        item_hash = str(obj.get("id") or "")
                        raw_feats = obj.get("features") or {}
                        if item_hash:
                            cache[item_hash] = _normalize_feature_dict(raw_feats)
                            updated_cache = True
                    except Exception:
                        continue
                if use_cache and updated_cache:
                    cache_path.parent.mkdir(parents=True, exist_ok=True)
                    write_json(cache_path, cache)
                    try:
                        _ROSLYN_MEM_CACHE[str(cache_path.resolve())] = (cache_path.stat().st_mtime, cache)
                    except Exception:
                        pass
        except Exception:
            pass

    results: List[Dict[str, float]] = []
    for c, h in zip(cleaned_codes, hashes):
        if not c:
            results.append(_empty_roslyn_features())
        elif h in cache:
            results.append(_normalize_feature_dict(cache[h]))
        else:
            results.append(_empty_roslyn_features())
    return results


def extract_roslyn_features(
    code: str,
    dll_path: Path = ROSLYN_DLL_PATH,
    cache_path: Path = ROSLYN_CACHE_PATH,
    use_cache: bool = True,
) -> Dict[str, float]:
    """Extract 22 Roslyn semantic/dataflow/diagnostic features for a single C# snippet."""
    res = extract_roslyn_features_batch(
        [code], dll_path=dll_path, cache_path=cache_path, use_cache=use_cache
    )
    return res[0] if res else _empty_roslyn_features()


class RoslynSemanticFeatureTransformer(BaseEstimator, TransformerMixin):
    """Scikit-learn transformer extracting batch Roslyn semantic features with graceful fallback."""

    def __init__(
        self,
        dll_path: Path | None = None,
        cache_path: Path | None = None,
        use_cache: bool = True,
    ) -> None:
        self.dll_path = Path(dll_path) if dll_path is not None else None
        self.cache_path = Path(cache_path) if cache_path is not None else None
        self.use_cache = bool(use_cache)

    def fit(self, X: Sequence[str], y: object = None) -> "RoslynSemanticFeatureTransformer":
        return self

    def transform(self, X: Sequence[str]) -> np.ndarray:
        batch = extract_roslyn_features_batch(
            list(X),
            dll_path=self.dll_path or ROSLYN_DLL_PATH,
            cache_path=self.cache_path or ROSLYN_CACHE_PATH,
            use_cache=self.use_cache,
        )
        rows = [[item[name] for name in ROSLYN_FEATURE_NAMES] for item in batch]
        return np.asarray(rows, dtype=np.float64)

    def get_feature_names_out(self, input_features: object = None) -> np.ndarray:
        return np.asarray(ROSLYN_FEATURE_NAMES, dtype=object)
