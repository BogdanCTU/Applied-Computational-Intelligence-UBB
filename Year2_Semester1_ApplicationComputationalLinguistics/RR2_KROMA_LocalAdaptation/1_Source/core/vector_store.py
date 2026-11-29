"""In-memory cosine similarity vector store for candidate retrieval."""

from __future__ import annotations

from typing import Any, List, Tuple

import numpy as np


class VectorStore:
    """Cosine-similarity index over entity embedding vectors."""

    def __init__(self) -> None:
        self.ids: List[Any] = []
        self._matrix: np.ndarray = np.zeros((0, 0), dtype="float32")

    def add(self, ext_ids: List[Any], embeddings: Any) -> None:
        embs = np.vstack(embeddings).astype("float32")
        if self._matrix.size == 0:
            self._matrix = embs
        else:
            self._matrix = np.vstack([self._matrix, embs])
        self.ids.extend(ext_ids)

    def query(self, query_emb: Any, top_k: int = 5) -> List[Tuple[Any, float]]:
        if self._matrix.size == 0 or top_k <= 0:
            return []
        q = np.array(query_emb, dtype="float32").reshape(1, -1)
        q_norm_val = np.linalg.norm(q, axis=1, keepdims=True)
        q_norm = q / np.where(q_norm_val == 0, 1.0, q_norm_val)
        m_norm_val = np.linalg.norm(self._matrix, axis=1, keepdims=True)
        m_norm = self._matrix / np.where(m_norm_val == 0, 1.0, m_norm_val)
        sims = (m_norm @ q_norm.T).reshape(-1)
        idxs = np.argsort(-sims)[:top_k]
        return [(self.ids[i], float(sims[i])) for i in idxs]

    def get_text(self, ext_id: Any) -> str:
        return str(ext_id)
