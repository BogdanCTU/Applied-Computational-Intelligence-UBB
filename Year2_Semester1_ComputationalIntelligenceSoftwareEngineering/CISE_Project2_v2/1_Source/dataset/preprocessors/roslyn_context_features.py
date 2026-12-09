"""Project- and enclosing-file-aware Roslyn semantic & call/ownership feature extractor."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin

from application.config import TEMP_DIR
from dataset.preprocessors.csharp_parser import clean_raw_code
from dataset.preprocessors.roslyn_features import (
    ROSLYN_DLL_PATH,
    ROSLYN_FEATURE_NAMES,
    is_roslyn_available,
)
from utilities.io_utils import read_json, sha256_text, write_json


ROSLYN_CONTEXT_CACHE_PATH: Path = TEMP_DIR / "roslyn_context_feature_cache.json"
_ROSLYN_CTX_MEM_CACHE: Dict[str, Tuple[float, Dict[str, Dict[str, Optional[float]]]]] = {}

ROSLYN_CONTEXT_ALWAYS_FEATURES: List[str] = [
    "ctx_has_enclosing_file",
    "ctx_has_project_context",
    "ctx_target_located",
    "ctx_project_files_count",
    "ctx_resolved_refs_count",
    "ctx_unresolved_package_refs_count",
    "ctx_symbol_resolution_rate",
    "ctx_unresolved_symbol_errors",
]

ROSLYN_CONTEXT_DEPENDENT_FEATURES: List[str] = [
    "ctx_internal_callees_count",
    "ctx_external_callees_count",
    "ctx_unresolved_callees_count",
    "ctx_callers_in_scope_count",
    "ctx_callee_returns_disposable_count",
    "ctx_callee_returns_nullable_count",
    "ctx_callee_throws_count",
    "ctx_callee_disposes_arg_count",
    "ctx_caller_passes_null_count",
    "ctx_enclosing_class_implements_disposable",
    "ctx_enclosing_class_field_count",
    "ctx_target_field_reads",
    "ctx_target_field_writes",
    "ctx_disposable_in_undisposed_field",
    "ctx_nullable_field_unguarded_deref",
    "ctx_context_idisposable_unmanaged",
    "ctx_target_null_diags",
]

ROSLYN_CONTEXT_FEATURE_NAMES: List[str] = (
    ROSLYN_CONTEXT_ALWAYS_FEATURES + ROSLYN_CONTEXT_DEPENDENT_FEATURES
)

ROSLYN_ALL_CONTEXT_FEATURE_NAMES: List[str] = (
    ROSLYN_FEATURE_NAMES + ROSLYN_CONTEXT_FEATURE_NAMES
)


def _empty_context_features() -> Dict[str, Optional[float]]:
    out: Dict[str, Optional[float]] = {name: 0.0 for name in ROSLYN_FEATURE_NAMES}
    for name in ROSLYN_CONTEXT_ALWAYS_FEATURES:
        out[name] = 0.0
    # Missing context MUST stay None/NaN rather than being silently zeroed
    for name in ROSLYN_CONTEXT_DEPENDENT_FEATURES:
        out[name] = None
    return out


def _normalize_context_feature_dict(raw_feats: Mapping[str, Any]) -> Dict[str, Optional[float]]:
    out = _empty_context_features()
    for name in ROSLYN_FEATURE_NAMES + ROSLYN_CONTEXT_ALWAYS_FEATURES:
        val = raw_feats.get(name, 0.0)
        try:
            out[name] = 0.0 if val is None else float(val)
        except Exception:
            out[name] = 0.0
    for name in ROSLYN_CONTEXT_DEPENDENT_FEATURES:
        val = raw_feats.get(name)
        if val is None:
            out[name] = None
        else:
            try:
                fval = float(val)
                out[name] = None if np.isnan(fval) else fval
            except Exception:
                out[name] = None
    return out


def _build_cache_key(code: str, ctx: Mapping[str, Any]) -> str:
    enc = clean_raw_code(str(ctx.get("enclosing_file") or ""))
    proj = str(ctx.get("project_path") or "").strip()
    target_fp = str(ctx.get("target_file_path") or "").strip()
    extra = ctx.get("context_files") or []
    extra_hash = sha256_text(json.dumps(extra, sort_keys=True)) if extra else "no_extra"
    payload = "|".join(
        [
            sha256_text(code),
            sha256_text(enc) if enc else "no_enc",
            proj or "no_proj",
            target_fp or "no_tf",
            extra_hash,
        ]
    )
    return sha256_text(payload)


def extract_roslyn_context_features_with_stats(
    codes: Sequence[str],
    contexts: Optional[Sequence[Optional[Mapping[str, Any]]]] = None,
    dll_path: Path = ROSLYN_DLL_PATH,
    cache_path: Path = ROSLYN_CONTEXT_CACHE_PATH,
    use_cache: bool = True,
) -> Tuple[List[Dict[str, Optional[float]]], Dict[str, Any]]:
    """Run context-aware Roslyn analyzer and return features + timing/cache statistics."""
    t0 = time.perf_counter()
    if not codes:
        return [], {
            "total": 0,
            "cache_hits": 0,
            "cache_misses": 0,
            "with_context": 0,
            "target_located_count": 0,
            "duration_ms": 0.0,
            "roslyn_available": is_roslyn_available(dll_path),
        }

    ctx_list: List[Mapping[str, Any]] = [
        (contexts[i] or {}) if (contexts is not None and i < len(contexts)) else {}
        for i in range(len(codes))
    ]
    cleaned_codes = [clean_raw_code(str(c) if c is not None else "") for c in codes]
    keys = [_build_cache_key(c, ctx) for c, ctx in zip(cleaned_codes, ctx_list)]

    cache: Dict[str, Dict[str, Optional[float]]] = {}
    if use_cache and cache_path.exists():
        try:
            ckey = str(cache_path.resolve())
            mtime = cache_path.stat().st_mtime
            cached_mem = _ROSLYN_CTX_MEM_CACHE.get(ckey)
            if cached_mem is not None and cached_mem[0] == mtime:
                cache = cached_mem[1]
            else:
                loaded = read_json(cache_path)
                if isinstance(loaded, dict):
                    cache = loaded
                    _ROSLYN_CTX_MEM_CACHE[ckey] = (mtime, cache)
        except Exception:
            cache = {}

    missing_indices: List[int] = []
    seen_missing_keys: Dict[str, int] = {}
    cache_hits = 0
    for idx, (c, k) in enumerate(zip(cleaned_codes, keys)):
        if not c and not ctx_list[idx].get("project_path"):
            continue
        if k in cache:
            cache_hits += 1
        elif k not in seen_missing_keys:
            seen_missing_keys[k] = idx
            missing_indices.append(idx)

    if missing_indices and is_roslyn_available(dll_path):
        ndjson_lines = []
        for idx in missing_indices:
            ctx = ctx_list[idx]
            payload_item: Dict[str, Any] = {
                "id": keys[idx],
                "code": cleaned_codes[idx],
                "mode": "context",
            }
            if ctx.get("enclosing_file"):
                payload_item["enclosing_file"] = str(ctx["enclosing_file"])
            if ctx.get("target_file_path"):
                payload_item["target_file_path"] = str(ctx["target_file_path"])
            if ctx.get("project_path"):
                payload_item["project_path"] = str(ctx["project_path"])
            if ctx.get("context_files"):
                payload_item["context_files"] = ctx["context_files"]
            ndjson_lines.append(json.dumps(payload_item, ensure_ascii=False))

        stdin_payload = "\n".join(ndjson_lines) + "\n"
        try:
            proc = subprocess.run(
                ["dotnet", str(dll_path)],
                input=stdin_payload,
                text=True,
                capture_output=True,
                timeout=max(45, min(600, 20 + len(missing_indices) // 6)),
                check=False,
            )
            if proc.returncode == 0 and proc.stdout:
                updated = False
                for line in proc.stdout.splitlines():
                    s = line.strip()
                    if not s:
                        continue
                    try:
                        obj = json.loads(s)
                        item_key = str(obj.get("id") or "")
                        raw_feats = obj.get("features") or {}
                        if item_key:
                            cache[item_key] = _normalize_context_feature_dict(raw_feats)
                            updated = True
                    except Exception:
                        continue
                if use_cache and updated:
                    cache_path.parent.mkdir(parents=True, exist_ok=True)
                    write_json(cache_path, cache)
                    try:
                        _ROSLYN_CTX_MEM_CACHE[str(cache_path.resolve())] = (cache_path.stat().st_mtime, cache)
                    except Exception:
                        pass
        except Exception:
            pass

    results: List[Dict[str, Optional[float]]] = []
    target_located_count = 0
    with_context = 0
    for c, ctx, k in zip(cleaned_codes, ctx_list, keys):
        if ctx.get("enclosing_file") or ctx.get("project_path") or ctx.get("context_files"):
            with_context += 1
        if not c and not ctx.get("project_path"):
            results.append(_empty_context_features())
        elif k in cache:
            feats = _normalize_context_feature_dict(cache[k])
            if (feats.get("ctx_target_located") or 0.0) >= 1.0:
                target_located_count += 1
            results.append(feats)
        else:
            results.append(_empty_context_features())

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    stats = {
        "total": len(codes),
        "cache_hits": cache_hits,
        "cache_misses": len(missing_indices),
        "with_context": with_context,
        "target_located_count": target_located_count,
        "duration_ms": round(elapsed_ms, 2),
        "roslyn_available": is_roslyn_available(dll_path),
    }
    return results, stats


def extract_roslyn_context_features_batch(
    codes: Sequence[str],
    contexts: Optional[Sequence[Optional[Mapping[str, Any]]]] = None,
    dll_path: Path = ROSLYN_DLL_PATH,
    cache_path: Path = ROSLYN_CONTEXT_CACHE_PATH,
    use_cache: bool = True,
) -> List[Dict[str, Optional[float]]]:
    """Batch-extract 47 base+context Roslyn features, leaving missing context as None."""
    feats, _ = extract_roslyn_context_features_with_stats(
        codes=codes,
        contexts=contexts,
        dll_path=dll_path,
        cache_path=cache_path,
        use_cache=use_cache,
    )
    return feats


def inspect_csharp_project(
    project_path: Path | str,
    target_file: Optional[str] = None,
    target_method: Optional[str] = None,
    dll_path: Path = ROSLYN_DLL_PATH,
) -> Dict[str, Any]:
    """Inspect a .csproj, .sln, or C# directory via RoslynAnalyzer CLI --project mode."""
    p = Path(project_path)
    if not p.exists():
        raise FileNotFoundError(f"C# project/solution path not found: {p}")
    if not is_roslyn_available(dll_path):
        raise RuntimeError(
            f".NET 9 RoslynAnalyzer is unavailable at '{dll_path}'. "
            "Build 1_Source/dataset/preprocessors/roslyn_analyzer/RoslynAnalyzer.csproj first."
        )
    cmd = ["dotnet", str(dll_path), "--project", str(p)]
    if target_file:
        cmd.extend(["--target-file", target_file])
    if target_method:
        cmd.extend(["--target-method", target_method])

    proc = subprocess.run(cmd, text=True, capture_output=True, timeout=60, check=False)
    if proc.returncode != 0:
        raise RuntimeError(
            f"RoslynAnalyzer failed (exit {proc.returncode}): {proc.stderr.strip()}"
        )
    return json.loads(proc.stdout)


def _split_inputs_and_contexts(
    X: Sequence[Any],
) -> Tuple[List[str], Optional[List[Optional[Mapping[str, Any]]]]]:
    codes: List[str] = []
    contexts: List[Optional[Mapping[str, Any]]] = []
    has_any_dict = False
    for item in X:
        if isinstance(item, Mapping):
            has_any_dict = True
            codes.append(str(item.get("code") or ""))
            contexts.append(item)
        else:
            codes.append("" if item is None else str(item))
            contexts.append(None)
    return codes, (contexts if has_any_dict else None)


class RoslynContextFeatureTransformer(BaseEstimator, TransformerMixin):
    """Scikit-learn transformer returning 47 Roslyn features with NaN for missing context."""

    def __init__(
        self,
        dll_path: Path | None = None,
        cache_path: Path | None = None,
        use_cache: bool = True,
        include_base_roslyn: bool = True,
    ) -> None:
        self.dll_path = dll_path
        self.cache_path = cache_path
        self.use_cache = use_cache
        self.include_base_roslyn = include_base_roslyn

    def fit(self, X: Sequence[Any], y: object = None) -> "RoslynContextFeatureTransformer":
        return self

    def transform(self, X: Sequence[Any]) -> np.ndarray:
        codes, contexts = _split_inputs_and_contexts(X)
        eff_dll = Path(self.dll_path) if self.dll_path is not None else ROSLYN_DLL_PATH
        eff_cache = Path(self.cache_path) if self.cache_path is not None else ROSLYN_CONTEXT_CACHE_PATH
        batch = extract_roslyn_context_features_batch(
            codes=codes,
            contexts=contexts,
            dll_path=eff_dll,
            cache_path=eff_cache,
            use_cache=bool(self.use_cache),
        )
        col_names = (
            ROSLYN_ALL_CONTEXT_FEATURE_NAMES
            if self.include_base_roslyn
            else ROSLYN_CONTEXT_FEATURE_NAMES
        )
        rows = [
            [np.nan if item.get(name) is None else float(item[name]) for name in col_names]  # type: ignore[arg-type]
            for item in batch
        ]
        return np.asarray(rows, dtype=np.float64)

    def get_feature_names_out(self, input_features: object = None) -> np.ndarray:
        col_names = (
            ROSLYN_ALL_CONTEXT_FEATURE_NAMES
            if self.include_base_roslyn
            else ROSLYN_CONTEXT_FEATURE_NAMES
        )
        return np.asarray(col_names, dtype=object)


class ContextAwareImputerScaler(BaseEstimator, TransformerMixin):
    """Standardizes finite values per column and maps missing context (NaN) cleanly to 0.0."""

    def __init__(self) -> None:
        self.mean_: Optional[np.ndarray] = None
        self.scale_: Optional[np.ndarray] = None

    def fit(self, X: np.ndarray, y: object = None) -> "ContextAwareImputerScaler":
        arr = np.asarray(X, dtype=np.float64)
        n_cols = arr.shape[1] if arr.ndim == 2 else 1
        if arr.ndim == 1:
            arr = arr.reshape(-1, 1)
        means = np.zeros(n_cols, dtype=np.float64)
        scales = np.ones(n_cols, dtype=np.float64)
        for j in range(n_cols):
            col = arr[:, j]
            finite = col[np.isfinite(col)]
            if finite.size > 0:
                m = float(np.mean(finite))
                s = float(np.std(finite))
                means[j] = m
                scales[j] = s if s > 1e-12 else 1.0
        self.mean_ = means
        self.scale_ = scales
        return self

    def transform(self, X: np.ndarray) -> np.ndarray:
        if self.mean_ is None or self.scale_ is None:
            raise RuntimeError("ContextAwareImputerScaler must be fitted before transform().")
        arr = np.asarray(X, dtype=np.float64)
        if arr.ndim == 1:
            arr = arr.reshape(-1, 1)
        out = np.zeros_like(arr, dtype=np.float64)
        finite_mask = np.isfinite(arr)
        standardized = (arr - self.mean_) / self.scale_
        out[finite_mask] = standardized[finite_mask]
        return out
