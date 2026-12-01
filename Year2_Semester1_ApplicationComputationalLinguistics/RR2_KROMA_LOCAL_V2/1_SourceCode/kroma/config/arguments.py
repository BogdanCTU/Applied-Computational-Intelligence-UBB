from dataclasses import dataclass
from typing import Optional

from kroma.config.constants import (
    DEFAULT_CONTEXT_LENGTH,
    DEFAULT_MAX_TOKENS,
    DEFAULT_OLLAMA_TIMEOUT,
    DEFAULT_OLLAMA_URL,
    DEFAULT_TEMPERATURE,
)


@dataclass
class APIStats:
    total_cost: float = 0
    instance_cost: float = 0
    tokens_sent: int = 0
    tokens_received: int = 0
    api_calls: int = 0


@dataclass
class ModelArguments:
    model_name: str
    api_key: Optional[str] = None
    temperature: float = DEFAULT_TEMPERATURE
    max_tokens: int = DEFAULT_MAX_TOKENS
    context_length: int = DEFAULT_CONTEXT_LENGTH
    timeout: int = DEFAULT_OLLAMA_TIMEOUT
    host_url: str = DEFAULT_OLLAMA_URL


@dataclass
class ModelMetadata:
    cost_per_input_token: float = 0.0
    cost_per_output_token: float = 0.0
    parameter_count: Optional[int] = None
    architecture: Optional[str] = None


@dataclass
class EmbeddingArguments:
    model_name: str
    host_url: Optional[str] = None
    local_files_only: bool = True
    cache_dir: Optional[str] = None
