"""Local Ollama model metadata inspection and <=4B parameter verification."""

from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import requests

DEFAULT_OLLAMA_ENDPOINT = "http://localhost:11434"
DEFAULT_MAX_PARAMETERS = 4_000_000_000  # 4B strict ceiling


class OllamaConnectionError(RuntimeError):
    """Raised when the local Ollama server cannot be reached."""


class ModelParameterLimitError(ValueError):
    """Raised when a model exceeds or cannot verify the parameter limit."""


@dataclass(frozen=True)
class OllamaModelMetadata:
    """Verified metadata returned by Ollama /api/show and /api/tags."""

    name: str
    parameter_count: Optional[int]
    parameter_size_label: str
    family: str
    quantization: str
    context_length: Optional[int]
    format: str
    digest: str = ""
    capabilities: tuple[str, ...] = ()
    endpoint: str = DEFAULT_OLLAMA_ENDPOINT
    verified_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["capabilities"] = list(self.capabilities)
        return data


def parse_parameter_count_label(label: str) -> Optional[int]:
    """Convert a parameter size label like '3.1B' or '500M' to integer count."""
    if not label:
        return None
    match = re.match(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*([KMBT]?)\s*$", str(label), re.IGNORECASE)
    if not match:
        return None
    value = float(match.group(1))
    suffix = match.group(2).upper()
    multipliers = {"": 1, "K": 1_000, "M": 1_000_000, "B": 1_000_000_000, "T": 1_000_000_000_000}
    return int(round(value * multipliers[suffix]))


def check_ollama_health(endpoint: str = DEFAULT_OLLAMA_ENDPOINT, timeout: int = 5) -> bool:
    """Return True if the Ollama server responds cleanly to GET /api/tags."""
    url = f"{endpoint.rstrip('/')}/api/tags"
    try:
        resp = requests.get(url, timeout=timeout)
        return resp.status_code == 200
    except requests.RequestException:
        return False


def fetch_ollama_version(endpoint: str = DEFAULT_OLLAMA_ENDPOINT, timeout: int = 5) -> Optional[str]:
    """Return the local Ollama version string via GET /api/version, or None if unavailable."""
    url = f"{endpoint.rstrip('/')}/api/version"
    try:
        resp = requests.get(url, timeout=timeout)
        if resp.status_code == 200:
            data = resp.json()
            return str(data.get("version")) if data.get("version") else None
    except Exception:
        pass
    return None


def fetch_ollama_model_metadata(
    model_name: str,
    endpoint: str = DEFAULT_OLLAMA_ENDPOINT,
    timeout: int = 15,
    session: Optional[requests.Session] = None,
) -> OllamaModelMetadata:
    """Query Ollama /api/show (and /api/tags for digest) to verify model metadata."""
    base = endpoint.rstrip("/")
    http = session or requests
    try:
        show_resp = http.post(f"{base}/api/show", json={"name": model_name}, timeout=timeout)
    except requests.RequestException as exc:
        raise OllamaConnectionError(f"Failed to connect to Ollama at {base}: {exc}") from exc

    if show_resp.status_code == 404:
        raise ValueError(f"Ollama model '{model_name}' is not installed locally at {base}.")
    if show_resp.status_code >= 400:
        raise OllamaConnectionError(
            f"Ollama /api/show failed for '{model_name}' ({show_resp.status_code}): {show_resp.text}"
        )

    payload = show_resp.json()
    details = payload.get("details") or {}
    model_info = payload.get("model_info") or {}

    param_count = model_info.get("general.parameter_count")
    if isinstance(param_count, str) and param_count.isdigit():
        param_count = int(param_count)
    elif isinstance(param_count, (int, float)):
        param_count = int(param_count)
    else:
        param_count = None

    param_label = str(details.get("parameter_size") or "")
    if param_count is None and param_label:
        param_count = parse_parameter_count_label(param_label)

    ctx_len = None
    for key, val in model_info.items():
        if key.endswith(".context_length") and isinstance(val, (int, float)):
            ctx_len = int(val)
            break

    digest = ""
    try:
        tags_resp = http.get(f"{base}/api/tags", timeout=timeout)
        if tags_resp.status_code == 200:
            for item in tags_resp.json().get("models", []):
                if item.get("name") == model_name or item.get("model") == model_name:
                    digest = str(item.get("digest") or "")
                    break
    except requests.RequestException:
        pass

    return OllamaModelMetadata(
        name=model_name,
        parameter_count=param_count,
        parameter_size_label=param_label or (f"{param_count / 1e9:.2f}B" if param_count else "unknown"),
        family=str(details.get("family") or model_info.get("general.architecture") or "unknown"),
        quantization=str(details.get("quantization_level") or "unknown"),
        context_length=ctx_len,
        format=str(details.get("format") or "unknown"),
        digest=digest,
        capabilities=tuple(payload.get("capabilities") or ()),
        endpoint=base,
        verified_at=datetime.now(timezone.utc).isoformat(),
    )


def verify_model_parameter_limit(
    metadata: OllamaModelMetadata,
    max_parameters: int = DEFAULT_MAX_PARAMETERS,
    require_known: bool = True,
) -> None:
    """Enforce that the local generative model does not exceed `max_parameters`."""
    if metadata.parameter_count is None:
        if require_known:
            raise ModelParameterLimitError(
                f"Cannot verify parameter count for Ollama model '{metadata.name}' "
                f"(parameter_size='{metadata.parameter_size_label}')."
            )
        return
    if metadata.parameter_count > max_parameters:
        raise ModelParameterLimitError(
            f"Model '{metadata.name}' has {metadata.parameter_count:,} parameters "
            f"({metadata.parameter_count / 1e9:.2f}B, tag label '{metadata.parameter_size_label}'), "
            f"which exceeds the strict limit of {max_parameters:,} ({max_parameters / 1e9:.2f}B)."
        )


def list_verified_local_models(
    endpoint: str = DEFAULT_OLLAMA_ENDPOINT,
    max_parameters: int = DEFAULT_MAX_PARAMETERS,
    timeout: int = 15,
) -> List[Dict[str, Any]]:
    """List all local Ollama models with parameter-count verification status."""
    base = endpoint.rstrip("/")
    try:
        resp = requests.get(f"{base}/api/tags", timeout=timeout)
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise OllamaConnectionError(f"Failed to query Ollama /api/tags at {base}: {exc}") from exc

    results: List[Dict[str, Any]] = []
    for item in resp.json().get("models", []):
        name = item.get("name") or item.get("model")
        if not name:
            continue
        meta = fetch_ollama_model_metadata(name, endpoint=base, timeout=timeout)
        is_embedding_only = (
            "embedding" in meta.capabilities
            and "completion" not in meta.capabilities
        ) or ("embed" in name.lower() and "completion" not in meta.capabilities)
        eligible = False
        reason = "embedding_only" if is_embedding_only else "ok"
        if not is_embedding_only:
            try:
                verify_model_parameter_limit(meta, max_parameters=max_parameters, require_known=True)
                eligible = True
            except ModelParameterLimitError as exc:
                reason = str(exc)
        entry = meta.to_dict()
        entry["is_embedding_only"] = is_embedding_only
        entry["eligible_under_4b"] = eligible
        entry["eligibility_note"] = reason
        results.append(entry)
    return results
