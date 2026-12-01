"""Persistent versioned disk caches for textual and structural embeddings."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np


CACHE_FORMAT_VERSION = "kroma_restored_v1"


def _slugify(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("_")


class CachedEmbeddingModel:
    """Wraps a `BaseEmbeddingModel` with a versioned deterministic disk cache."""

    def __init__(
        self,
        inner_model: Any,
        model_name: str,
        cache_dir: str | Path = "3_Temporal/kroma_restored/cache/embeddings",
        cache_version: str = CACHE_FORMAT_VERSION,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.inner = inner_model
        self.model_name = model_name
        self.cache_version = cache_version
        self.metadata = dict(metadata or {})
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        slug = _slugify(model_name)
        self._vec_path = self.cache_dir / f"{slug}.npy"
        self._idx_path = self.cache_dir / f"{slug}.index.json"
        self._meta_path = self.cache_dir / f"{slug}.meta.json"
        self._index: Dict[str, int] = {}
        self._matrix: Optional[np.ndarray] = None
        self.cache_hits = 0
        self.cache_misses = 0
        self._load()

    def _expected_meta(self) -> Dict[str, Any]:
        return {
            "cache_version": self.cache_version,
            "model_name": self.model_name,
            "metadata": self.metadata,
        }

    def _load(self) -> None:
        if not (self._idx_path.exists() and self._vec_path.exists()):
            return
        # Version/config isolation: only reuse cache if meta matches or meta not required when legacy explicit
        if self._meta_path.exists():
            try:
                saved_meta = json.loads(self._meta_path.read_text(encoding="utf-8"))
                if saved_meta.get("cache_version") != self.cache_version or saved_meta.get("model_name") != self.model_name:
                    return
                if self.metadata and saved_meta.get("metadata") != self.metadata:
                    return
            except Exception:
                return
        elif self.cache_version != "legacy":
            # Prevent unversioned historical caches from silently serving incompatible vectors
            return

        try:
            self._index = json.loads(self._idx_path.read_text(encoding="utf-8"))
            self._matrix = np.load(self._vec_path)
        except Exception:
            self._index = {}
            self._matrix = None

    def _save(self) -> None:
        if self._matrix is None:
            return
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        np.save(self._vec_path, self._matrix.astype(np.float32))
        self._idx_path.write_text(json.dumps(self._index), encoding="utf-8")
        self._meta_path.write_text(json.dumps(self._expected_meta(), indent=2, sort_keys=True), encoding="utf-8")

    def encode(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        missing_texts: List[str] = []
        seen_missing = set()
        for t in texts:
            if t not in self._index and t not in seen_missing:
                missing_texts.append(t)
                seen_missing.add(t)

        self.cache_hits += len(texts) - len(missing_texts)
        self.cache_misses += len(missing_texts)

        if missing_texts:
            new_vecs = np.asarray(self.inner.encode(missing_texts), dtype=np.float32)
            start_row = 0 if self._matrix is None else int(self._matrix.shape[0])
            for offset, text in enumerate(missing_texts):
                self._index[text] = start_row + offset
            if self._matrix is None:
                self._matrix = new_vecs
            else:
                self._matrix = np.vstack([self._matrix, new_vecs])
            self._save()

        rows = [self._index[t] for t in texts]
        assert self._matrix is not None
        return self._matrix[rows].tolist()


def compute_graph_cache_key(
    adj_dict: Dict[Any, Any],
    n2v_kwargs: Dict[str, Any],
    cache_version: str = CACHE_FORMAT_VERSION,
) -> str:
    """Compute a deterministic SHA-256 identity for Node2Vec structural embeddings."""
    edges = sorted((str(u), str(v)) for u, vs in adj_dict.items() for v in vs)
    payload = {
        "cache_version": cache_version,
        "edge_count": len(edges),
        "edges": edges,
        "n2v_kwargs": {k: n2v_kwargs[k] for k in sorted(n2v_kwargs)},
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


class CachedStructuralEmbeddings:
    """Disk cache for Node2Vec structural vectors keyed by graph + hyperparameter SHA-256."""

    def __init__(
        self,
        cache_dir: str | Path = "3_Temporal/kroma_restored/cache/node2vec",
        cache_version: str = CACHE_FORMAT_VERSION,
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.cache_version = cache_version

    def load(self, key: str, node_keys: List[Any], dimensions: int) -> Optional[np.ndarray]:
        vec_path = self.cache_dir / f"{key}.npy"
        idx_path = self.cache_dir / f"{key}.index.json"
        if not (vec_path.exists() and idx_path.exists()):
            return None
        try:
            index = json.loads(idx_path.read_text(encoding="utf-8"))
            matrix = np.load(vec_path)
            if matrix.ndim != 2 or matrix.shape[1] != dimensions:
                return None
            out = np.zeros((len(node_keys), dimensions), dtype=np.float32)
            for i, nk in enumerate(node_keys):
                row_idx = index.get(str(nk))
                if row_idx is not None and 0 <= row_idx < matrix.shape[0]:
                    out[i] = matrix[row_idx]
            return out
        except Exception:
            return None

    def save(self, key: str, node_vectors: Dict[str, np.ndarray], dimensions: int) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        ordered = sorted(node_vectors.keys())
        index = {k: i for i, k in enumerate(ordered)}
        matrix = (
            np.vstack([node_vectors[k] for k in ordered]).astype(np.float32)
            if ordered
            else np.zeros((0, dimensions), dtype=np.float32)
        )
        np.save(self.cache_dir / f"{key}.npy", matrix)
        (self.cache_dir / f"{key}.index.json").write_text(json.dumps(index), encoding="utf-8")
