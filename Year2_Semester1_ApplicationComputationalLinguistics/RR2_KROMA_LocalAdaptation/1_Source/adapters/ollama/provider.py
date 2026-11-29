"""Local Ollama ChatProvider implementation compatible with KROMA's BaseModel."""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional, Tuple

import requests

from kroma.model_providers.providers import ChatProvider

from .metadata import (
    DEFAULT_MAX_PARAMETERS,
    DEFAULT_OLLAMA_ENDPOINT,
    OllamaConnectionError,
    OllamaModelMetadata,
    fetch_ollama_model_metadata,
    verify_model_parameter_limit,
)


class OllamaChatProvider(ChatProvider):
    """ChatProvider talking to a local Ollama server over `/api/chat`."""

    requires_api_key = False

    def __init__(
        self,
        endpoint: str = DEFAULT_OLLAMA_ENDPOINT,
        num_ctx: int = 8192,
        timeout: int = 180,
        max_retries: int = 3,
        max_output_tokens: int = 512,
        format_json: bool = True,
        think: bool = False,
        seed: Optional[int] = 42,
        verify_max_parameters: Optional[int] = DEFAULT_MAX_PARAMETERS,
        backoff_seconds: float = 0.5,
        session: Optional[requests.Session] = None,
        logger: Optional[logging.Logger] = None,
        extra_options: Optional[Dict[str, Any]] = None,
        **_: Any,
    ) -> None:
        self.endpoint = (endpoint or DEFAULT_OLLAMA_ENDPOINT).rstrip("/")
        self.num_ctx = int(num_ctx or 8192)
        self.timeout = int(timeout or 180)
        self.max_retries = max(1, int(max_retries or 3))
        self.max_output_tokens = int(max_output_tokens or 512)
        self.format_json = bool(format_json)
        self.think = bool(think)
        self.seed = seed
        self.verify_max_parameters = verify_max_parameters
        self.backoff_seconds = float(backoff_seconds)
        self.session = session or requests.Session()
        self.logger = logger or logging.getLogger("kroma.ollama")
        self.extra_options = dict(extra_options or {})
        self._verified_models: Dict[str, OllamaModelMetadata] = {}
        self.last_usage: Dict[str, Any] = {}

    def verify_model(self, model_name: str) -> OllamaModelMetadata:
        """Fetch and cache model metadata, enforcing <=4B limit if configured."""
        if model_name in self._verified_models:
            return self._verified_models[model_name]
        meta = fetch_ollama_model_metadata(
            model_name,
            endpoint=self.endpoint,
            timeout=min(self.timeout, 30),
            session=self.session,
        )
        if self.verify_max_parameters is not None:
            verify_model_parameter_limit(
                meta,
                max_parameters=self.verify_max_parameters,
                require_known=True,
            )
        self._verified_models[model_name] = meta
        return meta

    def create_completion(
        self,
        model: str,
        messages: List[Dict[str, str]],
        temperature: float = 0.0,
        max_tokens: Optional[int] = None,
        response_format: Any = None,
    ) -> Dict[str, Any]:
        """Send a chat completion request to Ollama `/api/chat` with retries."""
        if self.verify_max_parameters is not None:
            self.verify_model(model)

        num_predict = int(max_tokens) if max_tokens is not None else self.max_output_tokens
        if num_predict > self.max_output_tokens and self.max_output_tokens > 0:
            # Respect explicit upper bound from local Ollama config when BaseModel defaults to 4000
            num_predict = self.max_output_tokens

        options: Dict[str, Any] = {
            "temperature": float(temperature),
            "num_ctx": self.num_ctx,
            "num_predict": num_predict,
        }
        if self.seed is not None:
            options["seed"] = int(self.seed)
        options.update(self.extra_options)

        payload: Dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": False,
            "think": self.think,
            "options": options,
        }
        if response_format is not None:
            payload["format"] = response_format
        elif self.format_json:
            payload["format"] = "json"

        prompt_chars = sum(len(m.get("content", "")) for m in messages)
        url = f"{self.endpoint}/api/chat"
        delay = self.backoff_seconds
        last_exc: Optional[BaseException] = None

        for attempt in range(1, self.max_retries + 1):
            started = time.perf_counter()
            try:
                resp = self.session.post(url, json=payload, timeout=self.timeout)
                latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
                if resp.status_code in (429, 500, 502, 503, 504):
                    raise OllamaConnectionError(
                        f"Ollama transient HTTP {resp.status_code}: {resp.text[:300]}"
                    )
                if resp.status_code >= 400:
                    raise RuntimeError(
                        f"Ollama HTTP {resp.status_code} for model '{model}': {resp.text[:400]}"
                    )
                data = resp.json()
                data["_kroma_latency_ms"] = latency_ms
                self.logger.info(
                    "ollama_chat_ok model=%s attempt=%d status=%d prompt_chars=%d "
                    "prompt_tokens=%s eval_tokens=%s latency_ms=%.2f",
                    model,
                    attempt,
                    resp.status_code,
                    prompt_chars,
                    data.get("prompt_eval_count"),
                    data.get("eval_count"),
                    latency_ms,
                )
                return data
            except (requests.ConnectionError, requests.Timeout, OllamaConnectionError, ValueError) as exc:
                last_exc = exc
                latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
                self.logger.warning(
                    "ollama_chat_retry model=%s attempt=%d/%d latency_ms=%.2f error=%s",
                    model,
                    attempt,
                    self.max_retries,
                    latency_ms,
                    str(exc)[:200],
                )
                if attempt == self.max_retries:
                    break
                time.sleep(delay)
                delay *= 2.0

        raise OllamaConnectionError(
            f"Ollama request failed after {self.max_retries} attempts for model '{model}': {last_exc}"
        ) from last_exc

    def parse_response(
        self,
        response: Any,
        include_tokens: bool,
    ) -> Tuple[str, Optional[int], Optional[int]]:
        """Extract assistant content and token counts from Ollama `/api/chat` JSON."""
        msg_obj = response.get("message") or {}
        content = str(msg_obj.get("content") or "")
        if not content and msg_obj.get("thinking"):
            # Preserve empty content explicitly rather than turning thinking into an answer
            content = ""
        in_tok = response.get("prompt_eval_count")
        out_tok = response.get("eval_count")
        self.last_usage = {
            "prompt_eval_count": in_tok,
            "eval_count": out_tok,
            "latency_ms": response.get("_kroma_latency_ms"),
            "total_duration_ns": response.get("total_duration"),
        }
        if not include_tokens:
            return content, None, None
        return (
            content,
            int(in_tok) if in_tok is not None else 0,
            int(out_tok) if out_tok is not None else 0,
        )
