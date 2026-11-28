"""Persistent disk cache for local text embeddings."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np


def _slugify(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("_")


class CachedEmbeddingModel:
    """Wraps a `BaseEmbeddingModel` with a deterministic disk cache under `cache_dir`."""

    def __init__(
        self,
        inner_model: Any,
        model_name: str,
        cache_dir: str | Path = "3_Temporal/cache/embeddings",
    ) -> None:
        self.inner = inner_model
        self.model_name = model_name
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        slug = _slugify(model_name)
        self._vec_path = self.cache_dir / f"{slug}.npy"
        self._idx_path = self.cache_dir / f"{slug}.index.json"
        self._index: Dict[str, int] = {}
        self._matrix: Optional[np.ndarray] = None
        self.cache_hits = 0
        self.cache_misses = 0
        self._load()

    def _load(self) -> None:
        if self._idx_path.exists() and self._vec_path.exists():
            try:
                self._index = json.loads(self._idx_path.read_text(encoding="utf-8"))
                self._matrix = np.load(self._vec_path)
            except Exception:
                self._index = {}
                self._matrix = None

    def _save(self) -> None:
        if self._matrix is None:
            return
        np.save(self._vec_path, self._matrix.astype(np.float32))
        self._idx_path.write_text(json.dumps(self._index), encoding="utf-8")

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
