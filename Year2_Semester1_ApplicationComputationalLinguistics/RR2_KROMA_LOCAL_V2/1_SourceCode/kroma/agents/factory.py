from typing import Any, Dict, List, Optional

from kroma.config.constants import (
    DEFAULT_CONTEXT_LENGTH,
    DEFAULT_MAX_TOKENS,
    DEFAULT_OLLAMA_TIMEOUT,
    DEFAULT_TEMPERATURE,
)
from kroma.inference.factory import create_inference_model


def create_agents_from_config(
    configs: List[Dict[str, str]],
    *,
    temperature: float = DEFAULT_TEMPERATURE,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    context_length: int = DEFAULT_CONTEXT_LENGTH,
    timeout: int = DEFAULT_OLLAMA_TIMEOUT,
    host_url: Optional[str] = None,
) -> Dict[int, Any]:
    """Instantiate a mapping idx -> BaseModel from agent config entries."""
    agents: Dict[int, Any] = {}
    for idx, cfg in enumerate(configs):
        agents[idx] = create_inference_model(
            cfg.get("agent_type", "ollama"),
            cfg["agent_name"],
            temperature=temperature,
            max_tokens=max_tokens,
            context_length=context_length,
            timeout=timeout,
            host_url=host_url,
        )
    return agents


def create_agents(
    n_agents: int,
    backend: str,
    model_name: str,
    *,
    temperature: float = DEFAULT_TEMPERATURE,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    context_length: int = DEFAULT_CONTEXT_LENGTH,
    timeout: int = DEFAULT_OLLAMA_TIMEOUT,
    host_url: Optional[str] = None,
) -> Dict[int, Any]:
    """Create n_agents identical agents using the same backend + model."""
    return {
        i: create_inference_model(
            backend,
            model_name,
            temperature=temperature,
            max_tokens=max_tokens,
            context_length=context_length,
            timeout=timeout,
            host_url=host_url,
        )
        for i in range(n_agents)
    }
