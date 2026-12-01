from typing import Any, List, Tuple

import numpy as np


class VectorStore:
    def __init__(self):
        # list of external IDs (e.g. concept codes)
        self.ids: List[Any] = []
        # will become a (N x D) array once data is added
        self._matrix: np.ndarray = np.zeros((0, 0), dtype="float32")

    def add(self, ext_ids: List[Any], embeddings: List[List[float]]) -> None:
        if len(ext_ids) == 0:
            return
        embs = np.vstack(embeddings).astype("float32")  # shape = (n, D)
        if self._matrix.size == 0:
            self._matrix = embs
        else:
            self._matrix = np.vstack([self._matrix, embs])
        self.ids.extend(ext_ids)

    def query(self, query_emb: List[float], top_k: int = 5) -> List[Tuple[Any, float]]:
        if self._matrix.size == 0:
            return []
        q = np.array(query_emb, dtype="float32").reshape(1, -1)  # (1, D)
        q_den = np.linalg.norm(q, axis=1, keepdims=True)
        q_norm = np.divide(q, q_den, out=np.zeros_like(q), where=q_den > 0)
        m_den = np.linalg.norm(self._matrix, axis=1, keepdims=True)
        m_norm = np.divide(self._matrix, m_den, out=np.zeros_like(self._matrix), where=m_den > 0)
        sims = (m_norm @ q_norm.T).reshape(-1)
        idxs = np.argsort(-sims)[:top_k]
        return [(self.ids[i], float(sims[i])) for i in idxs]

    def get_text(self, ext_id: Any) -> str:
        return str(ext_id)
