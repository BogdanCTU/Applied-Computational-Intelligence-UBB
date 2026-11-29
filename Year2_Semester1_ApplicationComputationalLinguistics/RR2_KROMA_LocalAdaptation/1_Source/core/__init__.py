"""Core domain primitives for local LLM ontology matching."""

from .embeddings import compute_combined_embeddings
from .loader import CsvAlignmentLoader
from .providers import (
    CHAT_BACKENDS,
    EMBEDDING_BACKENDS,
    ChatProvider,
    EmbeddingArgs,
    EmbeddingProvider,
    HuggingFaceEmbeddingProvider,
    LocalChatModel,
    LocalEmbeddingModel,
    ModelArgs,
    create_embedding_model,
    create_inference_model,
    register_chat_backend,
    register_embedding_backend,
)
from .refinement import compute_node_ranks, merge_graphs, offline_refine, online_refine
from .runtime import MetricsListener, timed
from .scoring import calculate_metrics
from .vector_store import VectorStore

__all__ = [
    "CHAT_BACKENDS",
    "EMBEDDING_BACKENDS",
    "ChatProvider",
    "CsvAlignmentLoader",
    "EmbeddingArgs",
    "EmbeddingProvider",
    "HuggingFaceEmbeddingProvider",
    "LocalChatModel",
    "LocalEmbeddingModel",
    "MetricsListener",
    "ModelArgs",
    "VectorStore",
    "calculate_metrics",
    "compute_combined_embeddings",
    "compute_node_ranks",
    "create_embedding_model",
    "create_inference_model",
    "merge_graphs",
    "offline_refine",
    "online_refine",
    "register_chat_backend",
    "register_embedding_backend",
    "timed",
]
