"""Ollama adapter package — registers the `ollama` chat backend with KROMA."""

from kroma.inference.factory import register_chat_backend

from .metadata import (
    DEFAULT_MAX_PARAMETERS,
    DEFAULT_OLLAMA_ENDPOINT,
    ModelParameterLimitError,
    OllamaConnectionError,
    OllamaModelMetadata,
    check_ollama_health,
    fetch_ollama_model_metadata,
    list_verified_local_models,
    verify_model_parameter_limit,
)
from .parser import ParsedDecision, parse_structured_response
from .provider import OllamaChatProvider

register_chat_backend("ollama", OllamaChatProvider)

__all__ = [
    "DEFAULT_MAX_PARAMETERS",
    "DEFAULT_OLLAMA_ENDPOINT",
    "ModelParameterLimitError",
    "OllamaChatProvider",
    "OllamaConnectionError",
    "OllamaModelMetadata",
    "ParsedDecision",
    "check_ollama_health",
    "fetch_ollama_model_metadata",
    "list_verified_local_models",
    "parse_structured_response",
    "verify_model_parameter_limit",
]
