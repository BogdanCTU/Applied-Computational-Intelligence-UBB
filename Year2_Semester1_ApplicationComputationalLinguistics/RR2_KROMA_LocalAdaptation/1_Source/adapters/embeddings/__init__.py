"""Embedding adapters — registers the `ollama` embedding backend with KROMA."""

from kroma.inference.factory import register_embedding_backend

from .cache import CachedEmbeddingModel
from .ollama_embeddings import OllamaEmbeddingProvider

register_embedding_backend("ollama", OllamaEmbeddingProvider)

__all__ = [
    "CachedEmbeddingModel",
    "OllamaEmbeddingProvider",
]
