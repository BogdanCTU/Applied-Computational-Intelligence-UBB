"""Embedding adapters — registers the `ollama` local embedding backend."""

from ...core.providers import register_embedding_backend

from .cache import CachedEmbeddingModel
from .ollama_embeddings import OllamaEmbeddingProvider

register_embedding_backend("ollama", OllamaEmbeddingProvider)

__all__ = [
    "CachedEmbeddingModel",
    "OllamaEmbeddingProvider",
]
