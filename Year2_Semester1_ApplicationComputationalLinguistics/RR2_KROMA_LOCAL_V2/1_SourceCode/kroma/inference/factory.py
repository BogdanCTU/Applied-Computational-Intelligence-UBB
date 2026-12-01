from typing import Dict, Optional, Type

from kroma.config.arguments import EmbeddingArguments, ModelArguments, ModelMetadata
from kroma.config.constants import (
    DEFAULT_CHAT_BACKEND,
    DEFAULT_CHAT_MODEL,
    DEFAULT_CONTEXT_LENGTH,
    DEFAULT_EMBED_MODEL,
    DEFAULT_MAX_TOKENS,
    DEFAULT_OLLAMA_TIMEOUT,
    DEFAULT_OLLAMA_URL,
    DEFAULT_TEMPERATURE,
    METADATA,
)
from kroma.model_providers.base_model import BaseEmbeddingModel, BaseModel
from kroma.model_providers.chat_providers import OpenAIProvider, TogetherProvider
from kroma.model_providers.embedding_providers import HFEmbeddingProvider, STEmbeddingProvider
from kroma.model_providers.ollama_provider import OllamaProvider, resolve_ollama_url
from kroma.utils.env import get_env

# Registry of available chat-completion backends (local Ollama is default)
CHAT_BACKENDS: Dict[str, Type] = {
    "ollama": OllamaProvider,
    "openai": OpenAIProvider,
    "togetherai": TogetherProvider,
}

# Registry of available embedding backends
EMBED_BACKENDS: Dict[str, Type] = {
    "huggingface": HFEmbeddingProvider,
    "sentence-transformers": STEmbeddingProvider,
}


def register_chat_backend(name: str, provider_cls: Type) -> None:
    """Register a chat backend plugin."""
    CHAT_BACKENDS[name] = provider_cls


def register_embedding_backend(name: str, provider_cls: Type) -> None:
    """Register an embedding backend plugin."""
    EMBED_BACKENDS[name] = provider_cls


def create_inference_model(
    backend: str = DEFAULT_CHAT_BACKEND,
    model_name: str = DEFAULT_CHAT_MODEL,
    *,
    temperature: float = DEFAULT_TEMPERATURE,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    context_length: int = DEFAULT_CONTEXT_LENGTH,
    timeout: int = DEFAULT_OLLAMA_TIMEOUT,
    host_url: Optional[str] = None,
) -> BaseModel:
    """Instantiate a ChatProvider and wrap it in BaseModel."""
    ProviderCls = CHAT_BACKENDS.get(backend)
    if ProviderCls is None:
        raise ValueError(f"unsupported chat backend: {backend}")

    if backend == "ollama":
        resolved_url = resolve_ollama_url(host_url or DEFAULT_OLLAMA_URL)
        provider = ProviderCls(
            model_name=model_name,
            base_url=resolved_url,
            context_length=context_length,
            timeout=timeout,
        )
        info = provider.model_info
        args = ModelArguments(
            model_name=model_name,
            api_key=None,
            temperature=temperature,
            max_tokens=max_tokens,
            context_length=context_length,
            timeout=timeout,
            host_url=resolved_url,
        )
        metadata = ModelMetadata(
            cost_per_input_token=0.0,
            cost_per_output_token=0.0,
            parameter_count=info.parameter_count if info else None,
            architecture=info.architecture if info else None,
        )
        return BaseModel(provider, args, metadata)

    api_key = get_env(f"{backend.upper()}_API_KEY")
    args = ModelArguments(
        model_name=model_name,
        api_key=api_key,
        temperature=temperature,
        max_tokens=max_tokens,
        context_length=context_length,
        timeout=timeout,
    )
    meta_block = METADATA.get(backend, {})
    model_meta = meta_block.get(model_name, {})
    metadata = ModelMetadata(
        cost_per_input_token=model_meta.get("cost_per_input_token", 0.0),
        cost_per_output_token=model_meta.get("cost_per_output_token", 0.0),
    )
    provider = ProviderCls(api_key=api_key)
    return BaseModel(provider, args, metadata)


def create_embedding_model(
    backend: str = "huggingface",
    model_name: str = DEFAULT_EMBED_MODEL,
    *,
    local_files_only: Optional[bool] = None,
    cache_dir: Optional[str] = None,
) -> BaseEmbeddingModel:
    """Instantiate an EmbeddingProvider and wrap it in BaseEmbeddingModel."""
    ProviderCls = EMBED_BACKENDS.get(backend)
    if ProviderCls is None:
        raise ValueError(f"unsupported embedding backend: {backend}")
    args = EmbeddingArguments(
        model_name=model_name,
        local_files_only=True if local_files_only is None else local_files_only,
        cache_dir=cache_dir,
    )
    provider = ProviderCls(model_name=model_name, local_files_only=local_files_only, cache_dir=cache_dir)
    return BaseEmbeddingModel(provider, args)


def generate_response(
    chat_backend: str,
    system_prompt: str,
    prompt: str,
    model_name: str = DEFAULT_CHAT_MODEL,
    include_tokens: bool = False,
    **kwargs,
):
    """Convenience wrapper: spins up a chat model and returns its generated reply."""
    model = create_inference_model(chat_backend, model_name)
    return model.generate(
        system_prompt=system_prompt,
        prompt=prompt,
        include_tokens=include_tokens,
        **kwargs,
    )
