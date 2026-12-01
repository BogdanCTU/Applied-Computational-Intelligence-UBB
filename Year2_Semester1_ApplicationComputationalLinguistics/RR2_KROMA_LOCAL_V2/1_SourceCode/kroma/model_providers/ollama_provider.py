"""Local Ollama chat provider and strict <=4B parameter verification."""

from dataclasses import asdict, dataclass
import os
from typing import Any, Dict, List, Optional, Tuple

import requests

from kroma.config.constants import (
    DEFAULT_CONTEXT_LENGTH,
    DEFAULT_OLLAMA_TIMEOUT,
    DEFAULT_OLLAMA_URL,
    MAX_LOCAL_LLM_PARAMETERS,
    RANDOM_SEED,
)
from kroma.model_providers.providers import ChatProvider


class OllamaError(RuntimeError):
    """Base error for local Ollama operations."""


class OllamaConnectionError(OllamaError, ConnectionError):
    """Raised when the local Ollama service cannot be reached."""


class OllamaTransientError(OllamaError):
    """Raised on transient HTTP 5xx / timeout errors from Ollama."""


class ModelEligibilityError(OllamaError, ValueError):
    """Raised when a model violates the strict 4B parameter ceiling or is invalid."""


@dataclass
class OllamaModelInfo:
    name: str
    parameter_count: Optional[int]
    parameter_label: str
    architecture: Optional[str]
    quantization_level: Optional[str]
    format: Optional[str]
    context_length: Optional[int]
    size_bytes: Optional[int]
    capabilities: List[str]
    eligible: bool
    rejection_reason: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def resolve_ollama_url(base_url: Optional[str] = None) -> str:
    url = base_url or os.environ.get("OLLAMA_HOST") or os.environ.get("OLLAMA_URL") or DEFAULT_OLLAMA_URL
    if not url.startswith(("http://", "https://")):
        url = f"http://{url}"
    return url.rstrip("/")


def _extract_parameter_count(show_payload: Dict[str, Any]) -> Optional[int]:
    """Extract verified integer parameter count from Ollama /api/show metadata.

    Never relies on the model name or details.parameter_size string tag.
    """
    model_info = show_payload.get("model_info") or {}
    if not isinstance(model_info, dict):
        return None

    direct = model_info.get("general.parameter_count")
    if isinstance(direct, int) and not isinstance(direct, bool) and direct > 0:
        return direct

    for key, val in model_info.items():
        if key.endswith(".parameter_count") and isinstance(val, int) and not isinstance(val, bool) and val > 0:
            return val
    return None


def _extract_context_length(show_payload: Dict[str, Any]) -> Optional[int]:
    model_info = show_payload.get("model_info") or {}
    if isinstance(model_info, dict):
        for key, val in model_info.items():
            if key.endswith(".context_length") and isinstance(val, int) and val > 0:
                return val
    details = show_payload.get("details") or {}
    ctx = details.get("context_length")
    return ctx if isinstance(ctx, int) and ctx > 0 else None


def check_ollama_health(base_url: Optional[str] = None, timeout: int = 5) -> Dict[str, Any]:
    """Verify connectivity to the local Ollama HTTP server."""
    url = resolve_ollama_url(base_url)
    try:
        tags_resp = requests.get(f"{url}/api/tags", timeout=timeout)
        tags_resp.raise_for_status()
        tags_data = tags_resp.json()
    except requests.RequestException as exc:
        return {
            "ok": False,
            "url": url,
            "version": None,
            "model_count": 0,
            "error": f"Cannot reach Ollama at {url}: {exc}",
        }

    version = None
    try:
        ver_resp = requests.get(f"{url}/api/version", timeout=timeout)
        if ver_resp.ok:
            version = ver_resp.json().get("version")
    except requests.RequestException:
        pass

    models = tags_data.get("models") or []
    return {
        "ok": True,
        "url": url,
        "version": version,
        "model_count": len(models),
        "error": None,
    }


def inspect_ollama_model(
    model_name: str,
    base_url: Optional[str] = None,
    timeout: int = 10,
    max_parameters: int = MAX_LOCAL_LLM_PARAMETERS,
) -> OllamaModelInfo:
    """Query /api/show and verify parameter count and chat capability."""
    url = resolve_ollama_url(base_url)
    try:
        resp = requests.post(
            f"{url}/api/show",
            json={"name": model_name},
            timeout=timeout,
        )
    except requests.RequestException as exc:
        raise OllamaConnectionError(f"Failed to inspect Ollama model '{model_name}' at {url}: {exc}") from exc

    if resp.status_code == 404:
        raise ModelEligibilityError(f"Ollama model '{model_name}' is not installed at {url}.")
    if resp.status_code >= 500:
        raise OllamaTransientError(f"Ollama server error ({resp.status_code}) inspecting '{model_name}'.")
    resp.raise_for_status()

    payload = resp.json()
    details = payload.get("details") or {}
    model_info = payload.get("model_info") or {}
    capabilities = list(payload.get("capabilities") or [])

    param_count = _extract_parameter_count(payload)
    arch = model_info.get("general.architecture") or details.get("family") or None
    quant = details.get("quantization_level") or None
    fmt = details.get("format") or None
    ctx_len = _extract_context_length(payload)

    is_embedding_only = "embedding" in capabilities and "completion" not in capabilities
    eligible = True
    reason: Optional[str] = None

    if is_embedding_only:
        eligible = False
        reason = "Embedding-only model (does not support chat completion)."
    elif param_count is None:
        eligible = False
        reason = "Parameter count cannot be verified from Ollama /api/show metadata."
    elif param_count > max_parameters:
        eligible = False
        reason = (
            f"Model has {param_count:,} parameters, exceeding the strict "
            f"{max_parameters:,} (4B) limit."
        )

    param_label = f"{param_count / 1e9:.2f}B ({param_count:,})" if param_count else "unverified"
    return OllamaModelInfo(
        name=model_name,
        parameter_count=param_count,
        parameter_label=param_label,
        architecture=arch,
        quantization_level=quant,
        format=fmt,
        context_length=ctx_len,
        size_bytes=None,
        capabilities=capabilities,
        eligible=eligible,
        rejection_reason=reason,
    )


def list_ollama_models(
    base_url: Optional[str] = None,
    timeout: int = 10,
    max_parameters: int = MAX_LOCAL_LLM_PARAMETERS,
) -> Tuple[List[OllamaModelInfo], List[OllamaModelInfo]]:
    """Return (eligible_models, rejected_models) from the local Ollama server."""
    url = resolve_ollama_url(base_url)
    try:
        resp = requests.get(f"{url}/api/tags", timeout=timeout)
        resp.raise_for_status()
        tags = resp.json().get("models") or []
    except requests.RequestException as exc:
        raise OllamaConnectionError(f"Cannot list Ollama models at {url}: {exc}") from exc

    eligible: List[OllamaModelInfo] = []
    rejected: List[OllamaModelInfo] = []
    for entry in tags:
        name = entry.get("name") or entry.get("model")
        if not name:
            continue
        info = inspect_ollama_model(name, base_url=url, timeout=timeout, max_parameters=max_parameters)
        info.size_bytes = entry.get("size")
        if info.eligible:
            eligible.append(info)
        else:
            rejected.append(info)
    return eligible, rejected


def verify_eligible_model(
    model_name: str,
    base_url: Optional[str] = None,
    max_parameters: int = MAX_LOCAL_LLM_PARAMETERS,
) -> OllamaModelInfo:
    """Verify an Ollama model exists, supports completion, and has <= 4B parameters."""
    info = inspect_ollama_model(model_name, base_url=base_url, max_parameters=max_parameters)
    if not info.eligible:
        raise ModelEligibilityError(f"Model '{model_name}' rejected: {info.rejection_reason}")
    return info


class OllamaProvider(ChatProvider):
    """ChatProvider implementation for local Ollama (/api/chat)."""

    def __init__(
        self,
        model_name: str,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        context_length: int = DEFAULT_CONTEXT_LENGTH,
        timeout: int = DEFAULT_OLLAMA_TIMEOUT,
        seed: int = RANDOM_SEED,
        max_parameters: int = MAX_LOCAL_LLM_PARAMETERS,
        verify_on_init: bool = True,
    ):
        self.base_url = resolve_ollama_url(base_url)
        self.model_name = model_name
        self.context_length = context_length
        self.timeout = timeout
        self.seed = seed
        self.max_parameters = max_parameters
        self.model_info: Optional[OllamaModelInfo] = None
        if verify_on_init:
            self.model_info = verify_eligible_model(
                model_name,
                base_url=self.base_url,
                max_parameters=self.max_parameters,
            )

    def create_completion(
        self,
        model: str,
        messages: List[Dict[str, str]],
        temperature: float,
        max_tokens: int,
        response_format: Any = None,
    ) -> Dict[str, Any]:
        """Send a chat completion request to local Ollama without forcing JSON."""
        target_model = model or self.model_name
        if self.model_info is None or self.model_info.name != target_model:
            self.model_info = verify_eligible_model(
                target_model,
                base_url=self.base_url,
                max_parameters=self.max_parameters,
            )

        payload: Dict[str, Any] = {
            "model": target_model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": float(temperature),
                "num_predict": int(max_tokens),
                "num_ctx": int(self.context_length),
                "seed": int(self.seed),
            },
        }
        # Only honor explicit response_format if a caller specifically passes one;
        # default KROMA prompts use XML tags (<answer>, <confidence>) and pass None.
        if response_format is not None and isinstance(response_format, str):
            payload["format"] = response_format

        try:
            resp = requests.post(
                f"{self.base_url}/api/chat",
                json=payload,
                timeout=self.timeout,
            )
        except requests.Timeout as exc:
            raise OllamaTransientError(f"Ollama request timed out after {self.timeout}s.") from exc
        except requests.ConnectionError as exc:
            raise OllamaConnectionError(f"Lost connection to Ollama at {self.base_url}: {exc}") from exc
        except requests.RequestException as exc:
            raise OllamaError(f"Ollama request failed: {exc}") from exc

        if resp.status_code >= 500 or resp.status_code == 429:
            raise OllamaTransientError(f"Ollama returned HTTP {resp.status_code}: {resp.text[:300]}")
        if not resp.ok:
            raise OllamaError(f"Ollama returned HTTP {resp.status_code}: {resp.text[:500]}")

        return resp.json()

    def parse_response(
        self,
        response: Any,
        include_tokens: bool,
    ) -> Tuple[str, Optional[int], Optional[int]]:
        """Extract assistant content and token counts from Ollama /api/chat JSON."""
        if not isinstance(response, dict):
            raise OllamaError(f"Unexpected Ollama response type: {type(response).__name__}")
        message = response.get("message") or {}
        content = message.get("content") or ""
        thinking = message.get("thinking") or ""
        if thinking and "<think>" not in content:
            text = f"<think>\n{thinking}\n</think>\n{content}".strip()
        else:
            text = content

        if not include_tokens:
            return text, None, None

        prompt_tokens = response.get("prompt_eval_count")
        completion_tokens = response.get("eval_count")
        in_tok = int(prompt_tokens) if isinstance(prompt_tokens, int) else 0
        out_tok = int(completion_tokens) if isinstance(completion_tokens, int) else 0
        return text, in_tok, out_tok
