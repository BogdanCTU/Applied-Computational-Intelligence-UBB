"""Local Ollama embedding provider for alternative embedding experiments (Mode G)."""

from __future__ import annotations

from typing import List, Optional

import requests

from kroma.model_providers.providers import EmbeddingProvider


class OllamaEmbeddingProvider(EmbeddingProvider):
    """Calls local Ollama `/api/embed` endpoint."""

    def __init__(
        self,
        model_name: str = "nomic-embed-text",
        endpoint: str = "http://localhost:11434",
        timeout: int = 60,
        batch_size: int = 32,
        session: Optional[requests.Session] = None,
    ) -> None:
        self.model_name = model_name
        self.endpoint = (endpoint or "http://localhost:11434").rstrip("/")
        self.timeout = int(timeout or 60)
        self.batch_size = max(1, int(batch_size))
        self.session = session or requests.Session()

    def embed(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        url = f"{self.endpoint}/api/embed"
        all_vecs: List[List[float]] = []
        for idx in range(0, len(texts), self.batch_size):
            chunk = [t if t.strip() else " " for t in texts[idx : idx + self.batch_size]]
            resp = self.session.post(
                url,
                json={"model": self.model_name, "input": chunk, "truncate": True},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            if "embeddings" in data:
                all_vecs.extend(data["embeddings"])
            elif "embedding" in data:
                all_vecs.append(data["embedding"])
            else:
                raise ValueError(f"Unexpected Ollama /api/embed payload keys: {list(data.keys())}")
        return all_vecs
