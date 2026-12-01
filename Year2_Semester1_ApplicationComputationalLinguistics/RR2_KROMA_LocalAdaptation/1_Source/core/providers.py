"""Local inference and embedding provider registry, wrappers, and factory helpers."""

from __future__ import annotations

import inspect
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple, Type

import torch
from transformers import AutoModel, AutoTokenizer


class ChatProvider(ABC):
    """Abstract base interface for local chat backends."""

    requires_api_key: bool = False

    @abstractmethod
    def create_completion(self, **kwargs: Any) -> Any:
        """Execute a chat completion request."""

    @abstractmethod
    def parse_response(self, response: Any, include_tokens: bool) -> Tuple[str, Optional[int], Optional[int]]:
        """Extract assistant reply text and optional token counts."""


class EmbeddingProvider(ABC):
    """Abstract base interface for text embedding backends."""

    @abstractmethod
    def embed(self, texts: List[str]) -> List[List[float]]:
        """Encode a list of strings into dense float vectors."""


class HuggingFaceEmbeddingProvider(EmbeddingProvider):
    """HuggingFace encoder extracting normalized CLS token representations."""

    def __init__(self, model_name: str = "allenai/scibert_scivocab_uncased", batch_size: int = 64) -> None:
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.batch_size = max(1, int(batch_size))
        self.tokenizer = AutoTokenizer.from_pretrained(model_name)
        self.model = AutoModel.from_pretrained(model_name).to(self.device)
        self.model.eval()

    def embed(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        all_embeddings: List[List[float]] = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start : start + self.batch_size]
            enc = self.tokenizer(
                batch,
                padding=True,
                truncation=True,
                max_length=512,
                return_tensors="pt",
            ).to(self.device)
            with torch.no_grad():
                last_hidden = self.model(**enc).last_hidden_state
            batch_embs = last_hidden[:, 0, :].cpu().numpy()
            all_embeddings.extend(batch_embs.tolist())
        return all_embeddings


CHAT_BACKENDS: Dict[str, Type[ChatProvider]] = {}
EMBEDDING_BACKENDS: Dict[str, Type[EmbeddingProvider]] = {
    "huggingface": HuggingFaceEmbeddingProvider,
}


def register_chat_backend(name: str, provider_cls: Type[ChatProvider]) -> None:
    """Register a chat completion provider backend by name."""
    CHAT_BACKENDS[name] = provider_cls


def register_embedding_backend(name: str, provider_cls: Type[EmbeddingProvider]) -> None:
    """Register a text embedding provider backend by name."""
    EMBEDDING_BACKENDS[name] = provider_cls


@dataclass
class ModelArgs:
    """Configuration passed to `LocalChatModel`."""

    model_name: str
    api_key: Optional[str] = None
    host_url: Optional[str] = None
    temperature: float = 0.0
    max_tokens: int = 512
    num_ctx: Optional[int] = 8192
    timeout: int = 180
    max_retries: int = 3
    extra_options: Dict[str, Any] = field(default_factory=dict)


@dataclass
class EmbeddingArgs:
    """Configuration passed to `LocalEmbeddingModel`."""

    model_name: str
    host_url: Optional[str] = None
    timeout: int = 60


class LocalChatModel:
    """Wraps a `ChatProvider` with unified `.generate(...)` semantics."""

    def __init__(self, provider: ChatProvider, args: ModelArgs) -> None:
        self.provider = provider
        self.args = args

    def generate(
        self,
        system_prompt: str,
        prompt: str,
        include_tokens: bool = False,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        response_format: Any = None,
        truncate: bool = False,
    ) -> Any:
        del truncate  # Local Ollama num_ctx handles window sizing explicitly.
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ]
        temp = temperature if temperature is not None else self.args.temperature
        mtok = max_tokens if max_tokens is not None else self.args.max_tokens
        raw = self.provider.create_completion(
            model=self.args.model_name,
            messages=messages,
            temperature=temp,
            max_tokens=mtok,
            response_format=response_format,
        )
        msg, in_tok, out_tok = self.provider.parse_response(raw, include_tokens)
        return (msg, in_tok, out_tok) if include_tokens else msg


class LocalEmbeddingModel:
    """Wraps an `EmbeddingProvider` exposing `.encode(texts)`."""

    def __init__(self, provider: EmbeddingProvider, args: EmbeddingArgs) -> None:
        self.provider = provider
        self.args = args

    def encode(self, texts: List[str]) -> List[List[float]]:
        return self.provider.embed(texts)


def _init_provider(provider_cls: Type[Any], candidate_kwargs: Dict[str, Any]) -> Any:
    sig = inspect.signature(provider_cls.__init__)
    params = sig.parameters
    if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
        return provider_cls(**candidate_kwargs)
    accepted = {k: v for k, v in candidate_kwargs.items() if k in params}
    return provider_cls(**accepted)


def create_inference_model(
    backend: str,
    model_name: str = "qwen2.5:3b",
    *,
    host_url: Optional[str] = None,
    temperature: float = 0.0,
    max_tokens: int = 512,
    num_ctx: Optional[int] = 8192,
    timeout: int = 180,
    max_retries: int = 3,
    extra_options: Optional[Dict[str, Any]] = None,
) -> LocalChatModel:
    """Instantiate a registered local chat backend and wrap it in `LocalChatModel`."""
    provider_cls = CHAT_BACKENDS.get(backend)
    if provider_cls is None:
        raise ValueError(f"Unsupported chat backend: {backend}")

    args = ModelArgs(
        model_name=model_name,
        api_key=None,
        host_url=host_url,
        temperature=temperature,
        max_tokens=max_tokens,
        num_ctx=num_ctx,
        timeout=timeout,
        max_retries=max_retries,
        extra_options=dict(extra_options or {}),
    )
    provider_kwargs: Dict[str, Any] = {
        "endpoint": host_url,
        "host_url": host_url,
        "num_ctx": num_ctx,
        "timeout": timeout,
        "max_retries": max_retries,
        "extra_options": extra_options or {},
    }
    provider = _init_provider(provider_cls, {k: v for k, v in provider_kwargs.items() if v is not None})
    return LocalChatModel(provider, args)


def create_embedding_model(
    backend: str,
    model_name: str = "allenai/scibert_scivocab_uncased",
    *,
    host_url: Optional[str] = None,
    timeout: int = 60,
) -> LocalEmbeddingModel:
    """Instantiate a registered embedding backend and wrap it in `LocalEmbeddingModel`."""
    provider_cls = EMBEDDING_BACKENDS.get(backend)
    if provider_cls is None:
        raise ValueError(f"Unsupported embedding backend: {backend}")

    args = EmbeddingArgs(model_name=model_name, host_url=host_url, timeout=timeout)
    provider_kwargs: Dict[str, Any] = {
        "model_name": model_name,
        "endpoint": host_url,
        "host_url": host_url,
        "timeout": timeout,
    }
    provider = _init_provider(provider_cls, {k: v for k, v in provider_kwargs.items() if v is not None})
    return LocalEmbeddingModel(provider, args)
