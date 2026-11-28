"""Local Ollama health, installed model inventory, and LlamaEmbeddingBridge check service."""

from __future__ import annotations

import json
import urllib.request
from typing import Any, Dict, List, Optional

from ...config import DEFAULT_EMBEDDING_DIMENSIONS, validate_loopback_url
from ...llm.model_registry import APPROVED_4B_CANDIDATES
from ...utils.llama_embed_bridge import resolve_llama_server_binary, resolve_ollama_gguf_blob


def _format_param_count(count: Optional[int]) -> str:
    """Format an exact parameter integer cleanly (e.g., 3.09B or 137M)."""
    if count is None or count <= 0:
        return "unknown"
    if count >= 1_000_000_000:
        return f"{count / 1_000_000_000:.2f}B"
    if count >= 1_000_000:
        return f"{round(count / 1_000_000)}M"
    return f"{count:,}"


class OllamaService:
    """Queries loopback Ollama (`127.0.0.1:11434`) and verifies local model availability."""

    REQUIRED_MODELS = ("qwen2.5:3b", "nomic-embed-text")

    def __init__(self, base_url: str = "http://127.0.0.1:11434"):
        self.base_url = validate_loopback_url(base_url)

    def _get_json(self, path: str, timeout: float = 3.0) -> Dict[str, Any]:
        req = urllib.request.Request(f"{self.base_url}{path}")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def check_health(self) -> Dict[str, Any]:
        """Inspect Ollama daemon version, available models, active VRAM models, and bridge readiness."""
        result: Dict[str, Any] = {
            "reachable": False,
            "base_url": self.base_url,
            "version": None,
            "models": [],
            "model_details": [],
            "active_runners": [],
            "llama3_bridge_ready": False,
            "llama3_bridge_detail": "",
        }
        try:
            ver_data = self._get_json("/api/version")
            tags_data = self._get_json("/api/tags")
            ps_data = self._get_json("/api/ps")

            models_raw = tags_data.get("models", []) or []
            names = [str(m.get("name", "")) for m in models_raw]
            details: List[Dict[str, Any]] = []

            reg = None
            try:
                from ...llm.model_registry import ModelRegistry
                from ...llm.ollama_client import OllamaClient

                reg = ModelRegistry(OllamaClient(base_url=self.base_url, timeout_s=3.0))
            except Exception:
                reg = None

            for m in models_raw:
                mname = str(m.get("name", ""))
                total_params = None
                is_4b_compliant = None
                supports_completion = None
                supports_embedding = None
                embedding_dim = (
                    DEFAULT_EMBEDDING_DIMENSIONS.get(mname)
                    or DEFAULT_EMBEDDING_DIMENSIONS.get(mname.split(":")[0])
                )
                if reg is not None:
                    try:
                        meta = reg.inspect_model(mname)
                        total_params = meta.total_parameter_count
                        is_4b_compliant = meta.is_strict_4b_compliant
                        supports_completion = meta.supports_completion
                        supports_embedding = meta.supports_embedding
                        if meta.embedding_length is not None:
                            embedding_dim = int(meta.embedding_length)
                    except Exception:
                        pass
                details.append(
                    {
                        "name": mname,
                        "size_gb": round(float(m.get("size", 0)) / (1024**3), 2),
                        "digest": str(m.get("digest", ""))[:16],
                        "family": str((m.get("details") or {}).get("family", "")),
                        "parameter_size": str((m.get("details") or {}).get("parameter_size", "")),
                        "quantization": str((m.get("details") or {}).get("quantization_level", "")),
                        "total_parameter_count": total_params,
                        "is_strict_4b_compliant": is_4b_compliant,
                        "supports_completion": supports_completion,
                        "supports_embedding": supports_embedding,
                        "embedding_dim": embedding_dim,
                    }
                )

            active = [
                {
                    "name": str(r.get("name", "")),
                    "size_vram_mib": round(float(r.get("size_vram", 0)) / (1024**2), 1),
                }
                for r in (ps_data.get("models", []) or [])
            ]

            result["reachable"] = True
            result["version"] = str(ver_data.get("version", "unknown"))
            result["models"] = names
            result["model_details"] = details
            result["active_runners"] = active
        except Exception as exc:
            result["error"] = str(exc)

        # Check LlamaEmbeddingBridge prerequisites on disk
        try:
            blob_path, _ = resolve_ollama_gguf_blob("llama3:8b")
            server_bin = resolve_llama_server_binary()
            result["llama3_bridge_ready"] = True
            result["llama3_bridge_detail"] = (
                f"Ready ({server_bin.name} + {blob_path.name[:22]}... -> 4096-dim)"
            )
        except Exception as exc:
            result["llama3_bridge_ready"] = False
            result["llama3_bridge_detail"] = f"Unavailable: {exc}"

        return result

    def discover_local_4b_agents(self) -> Dict[str, Any]:
        """Return installed local Ollama chat and embedding models verified <= 4,000,000,000 params."""
        health = self.check_health()
        details = health.get("model_details") or []

        def _chat_rank(entry: Dict[str, Any]) -> tuple[int, str]:
            name = str(entry.get("name", ""))
            for idx, cand in enumerate(APPROVED_4B_CANDIDATES):
                if name == cand or name == f"{cand}:latest" or name.split(":")[0] == cand:
                    return (idx, name)
            return (len(APPROVED_4B_CANDIDATES), name)

        chat_models: List[Dict[str, Any]] = []
        embedding_models: List[Dict[str, Any]] = []
        excluded_models: List[Dict[str, Any]] = []

        for m in details:
            name = str(m.get("name", ""))
            total_params = m.get("total_parameter_count")
            is_comp = m.get("is_strict_4b_compliant")
            if is_comp is False:
                excluded_models.append(dict(m))
                continue
            if is_comp is not True:
                continue

            if m.get("supports_embedding") is True:
                emb_dim = m.get("embedding_dim")
                dim_label = f", {emb_dim}d" if emb_dim else ""
                item = dict(m)
                item["display_label"] = f"{name} ({_format_param_count(total_params)}{dim_label})"
                embedding_models.append(item)
            elif m.get("supports_completion") is True:
                item = dict(m)
                item["display_label"] = f"{name} ({_format_param_count(total_params)})"
                chat_models.append(item)

        chat_models.sort(key=_chat_rank)
        embedding_models.sort(
            key=lambda e: (
                0 if str(e.get("name", "")).startswith("nomic-embed-text") else 1,
                str(e.get("name", "")),
            )
        )

        preferred_chat = chat_models[0]["name"] if chat_models else None
        preferred_emb = embedding_models[0]["name"] if embedding_models else None
        preferred_emb_dim = embedding_models[0].get("embedding_dim") if embedding_models else None

        return {
            "reachable": bool(health.get("reachable")),
            "version": health.get("version"),
            "chat_models": chat_models,
            "embedding_models": embedding_models,
            "excluded_models": excluded_models,
            "preferred_chat": preferred_chat,
            "preferred_embedding": preferred_emb,
            "preferred_embedding_dim": preferred_emb_dim,
        }

