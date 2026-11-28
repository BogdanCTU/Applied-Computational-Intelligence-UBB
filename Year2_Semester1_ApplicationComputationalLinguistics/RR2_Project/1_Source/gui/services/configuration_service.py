"""Configuration profile management, validation, and JSON preset import/export service."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from ...config import PROTECTED_DATABASES, VALID_PROFILES, AppConfig
from ..paths import ProjectPaths, resolve_project_paths


class ConfigurationService:
    """Manages replication configuration profiles and enforces safety/loopback constraints."""

    LOCAL_4B_PROFILES = (
        "local_4b_optimized",
        "local_4b_baseline",
        "local_4b_reasoning",
    )

    PROFILE_DESCRIPTIONS: Dict[str, str] = {
        "upstream_product_reference": (
            "Read-Only Reference Profile — Documents upstream Agent-OM product settings "
            "(gpt-4o-2024-05-13 + text-embedding-ada-002, 1536-dim). Cloud execution is disabled."
        ),
        "upstream_lite_parity": (
            "Upstream Agent-OM-Lite Parity — Local llama3:8b chat + llama3:8b 4096-dim embeddings, "
            "temp=0.0, seed=42, top_k=1, repeat_penalty=1.0, 28-space prompt, skip_empty_chunks=True."
        ),
        "local_adapted": (
            "Local Adapted Configuration — Local qwen3.5:9b (reasoning=False) + nomic-embed-text "
            "768-dim embeddings, deterministic orchestration, isolated DB agent_om_adapted."
        ),
        "experimental": (
            "Experimental / Ablation Profile — Customizable similarity threshold, top_k, rrf_k, "
            "predicate scope (head vs pvl_v1), and tool routing mode (deterministic vs llm_json)."
        ),
        "local_4b_baseline": (
            "Local <=4B Baseline — Verified <=4.0B parameter model (qwen2.5:3b) + nomic-embed-text "
            "(768-dim), parity 28-space prompt, strict <=4,000,000,000 parameter enforcement."
        ),
        "local_4b_optimized": (
            "Local <=4B Optimized — Verified <=4.0B parameter model (qwen2.5:3b) + nomic-embed-text "
            "(768-dim), clean non-indented validation prompt, strict <=4.0B parameter enforcement."
        ),
        "local_4b_reasoning": (
            "Local <=4B Reasoning — Verified <=4.0B reasoning model (deepseek-r1:1.5b) + nomic-embed-text "
            "(768-dim), strict <=4.0B parameter enforcement."
        ),
    }

    def __init__(self, paths: ProjectPaths | None = None):
        self.paths = paths or resolve_project_paths()

    def list_profiles(self) -> List[Dict[str, Any]]:
        return [
            {
                "name": p,
                "description": self.PROFILE_DESCRIPTIONS.get(p, ""),
                "reference_only": p == "upstream_product_reference",
            }
            for p in VALID_PROFILES
        ]

    def build_config(self, profile_name: str, **overrides: Any) -> AppConfig:
        return AppConfig.from_profile(profile_name, **overrides)

    @staticmethod
    def _model_matches(configured: str, installed: str) -> bool:
        c = str(configured or "").strip()
        i = str(installed or "").strip()
        if not c or not i:
            return False
        return c == i or f"{c}:latest" == i or c == f"{i}:latest"

    def build_default_local_4b_config(self, ollama_service: Any | None = None) -> AppConfig:
        """Select a verified <=4B local profile matching models currently installed on Ollama."""
        inv = ollama_service.discover_local_4b_agents() if ollama_service is not None else {}
        chat_model = inv.get("preferred_chat") or "qwen2.5:3b"
        emb_model = inv.get("preferred_embedding") or "nomic-embed-text"
        emb_dim = inv.get("preferred_embedding_dim") or 768
        profile = (
            "local_4b_reasoning"
            if str(chat_model).strip().startswith("deepseek-r1")
            else "local_4b_optimized"
        )
        return AppConfig.from_profile(
            profile,
            default_llm=chat_model,
            default_embedding_model=emb_model,
            embedding_dim=int(emb_dim),
            enforce_4b_limit=True,
            max_parameters=4_000_000_000,
        )

    def validate_live_local_4b(self, cfg: AppConfig, ollama_service: Any) -> Dict[str, Any]:
        """Validate `cfg` against static guardrails AND live local Ollama <=4B availability."""
        base = self.validate_for_execution(cfg)
        issues: List[str] = list(base["issues"])
        inv = ollama_service.discover_local_4b_agents()
        if not inv.get("reachable"):
            issues.append(
                "Local Ollama (127.0.0.1:11434) is unreachable. Start 'ollama serve' first."
            )
        else:
            chat_models = inv.get("chat_models") or []
            emb_models = inv.get("embedding_models") or []
            excluded_models = inv.get("excluded_models") or []

            if not any(self._model_matches(cfg.default_llm, m["name"]) for m in chat_models):
                avail = [m["name"] for m in chat_models]
                if any(self._model_matches(cfg.default_llm, m["name"]) for m in excluded_models):
                    issues.append(
                        f"Chat model '{cfg.default_llm}' exceeds the strict <=4B parameter limit. "
                        f"Select a compliant <=4B model: {avail}"
                    )
                else:
                    issues.append(
                        f"Chat model '{cfg.default_llm}' is not installed on local Ollama (or is not <=4B). "
                        f"Available <=4B chat models: {avail}"
                    )

            if not any(
                self._model_matches(cfg.default_embedding_model, m["name"]) for m in emb_models
            ):
                avail_emb = [m["name"] for m in emb_models]
                issues.append(
                    f"Embedding model '{cfg.default_embedding_model}' is not installed on local Ollama (or is not <=4B). "
                    f"Available <=4B embedding models: {avail_emb}"
                )

        return {
            "valid": len(issues) == 0,
            "issues": issues,
            "metadata": cfg.to_metadata_dict(),
            "inventory": inv,
        }

    def validate_for_execution(self, cfg: AppConfig) -> Dict[str, Any]:
        """Validate whether `cfg` can safely execute locally without touching protected DBs."""
        issues: List[str] = []
        if cfg.reference_only or cfg.profile_name == "upstream_product_reference":
            issues.append(
                "Profile 'upstream_product_reference' is read-only reference metadata; select an executable local profile."
            )
        else:
            try:
                cfg.ensure_executable()
            except Exception as exc:
                issues.append(str(exc))

        try:
            _ = cfg.vector_length
        except Exception as exc:
            issues.append(str(exc))

        if cfg.db_name in PROTECTED_DATABASES:
            issues.append(
                f"Target database '{cfg.db_name}' is protected to preserve historical results. "
                "Specify an isolated database (e.g. agent_om_parity, agent_om_adapted, agent_om_experimental)."
            )

        if not (0.0 <= cfg.similarity_threshold <= 1.0):
            issues.append("similarity_threshold must be between 0.0 and 1.0.")
        if cfg.top_k < 1:
            issues.append("top_k must be >= 1.")

        if cfg.enforce_4b_limit:
            try:
                from ...llm.model_registry import OUT_OF_LIMIT_REFERENCE_MODELS

                mkey = str(cfg.default_llm).strip()
                if mkey in OUT_OF_LIMIT_REFERENCE_MODELS:
                    issues.append(
                        f"Strict <=4.0B limit violation for '{mkey}': {OUT_OF_LIMIT_REFERENCE_MODELS[mkey]}"
                    )
            except Exception:
                pass

        return {"valid": len(issues) == 0, "issues": issues, "metadata": cfg.to_metadata_dict()}

    def save_preset(self, cfg: AppConfig, preset_path: str | Path) -> Path:
        out = Path(preset_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(cfg.to_metadata_dict(), indent=2), encoding="utf-8")
        return out

    def load_preset(self, preset_path: str | Path) -> AppConfig:
        data = json.loads(Path(preset_path).read_text(encoding="utf-8"))
        profile = str(data.pop("profile_name", "experimental"))
        # Remove computed vector_length key before passing overrides
        vec_len = data.pop("vector_length", None)
        if vec_len is not None and "embedding_dim" not in data:
            data["embedding_dim"] = int(vec_len)
        data.pop("reference_only", None)
        return AppConfig.from_profile(profile, **data)

