"""Configuration loading, validation, and hashing."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


class ConfigError(ValueError):
    """Raised when config.yaml fails validation."""


REQUIRED_SECTIONS = (
    "project",
    "model",
    "memory",
    "generation",
    "fairness",
    "scoring",
    "interpretability",
    "probes",
    "patching",
    "mitigation",
    "statistics",
    "paths",
    "logging",
)


@dataclass
class ResearchConfig:
    raw: dict[str, Any]
    config_path: Path
    project_root: Path

    @property
    def seed(self) -> int:
        return int(self.raw["project"]["seed"])

    @property
    def config_hash(self) -> str:
        payload = json.dumps(self.raw, sort_keys=True, ensure_ascii=True)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]

    @property
    def experiment_hash(self) -> str:
        """Hash of model + generation + memory settings affecting responses."""
        subset = {
            "model": self.raw["model"],
            "generation": self.raw["generation"],
            "max_seq_len": self.raw["memory"]["max_seq_len"],
            "max_new_tokens": self.raw["memory"]["max_new_tokens"],
            "seed": self.raw["project"]["seed"],
        }
        payload = json.dumps(subset, sort_keys=True, ensure_ascii=True)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]

    def resolve_path(self, key: str) -> Path:
        if key not in self.raw["paths"]:
            raise ConfigError(f"Unknown path key: {key!r}")
        p = Path(self.raw["paths"][key])
        return p if p.is_absolute() else (self.project_root / p)

    def resolve_raw_path(self, rel_or_abs: str | Path) -> Path:
        p = Path(rel_or_abs)
        return p if p.is_absolute() else (self.project_root / p)

    def update_model_dtype(self, dtype: str) -> None:
        if dtype not in ("float16", "bfloat16", "float32"):
            raise ConfigError(f"Unsupported dtype for config update: {dtype!r}")
        self.raw["model"]["dtype"] = dtype
        text = self.config_path.read_text(encoding="utf-8")
        lines = text.splitlines(keepends=True)
        in_model = False
        updated = False
        out: list[str] = []
        for line in lines:
            if line.startswith("model:"):
                in_model = True
                out.append(line)
                continue
            if in_model and line and not line[0].isspace() and not line.startswith("#"):
                in_model = False
            if in_model and line.lstrip().startswith("dtype:"):
                indent = line[: len(line) - len(line.lstrip())]
                out.append(f'{indent}dtype: "{dtype}"  # Set empirically by `run.py model-test`\n')
                updated = True
                continue
            out.append(line)
        if not updated:
            raise ConfigError("Could not locate model.dtype line to update in config.yaml")
        self.config_path.write_text("".join(out), encoding="utf-8")


def validate_config(raw: dict[str, Any]) -> None:
    if not isinstance(raw, dict):
        raise ConfigError("Configuration root must be a mapping.")
    for sec in REQUIRED_SECTIONS:
        if sec not in raw or not isinstance(raw[sec], dict):
            raise ConfigError(f"Missing or invalid config section: {sec!r}")

    model = raw["model"]
    if model.get("id") != "Qwen/Qwen3.5-4B":
        raise ConfigError(
            f"Fixed research constraint requires model.id='Qwen/Qwen3.5-4B', got {model.get('id')!r}."
        )
    if model.get("device") not in ("mps", "cpu"):
        raise ConfigError(f"model.device must be 'mps' or 'cpu', got {model.get('device')!r}.")
    if model.get("dtype") not in ("float16", "bfloat16", "float32"):
        raise ConfigError(f"model.dtype must be float16/bfloat16/float32, got {model.get('dtype')!r}.")
    if model.get("load_class") not in ("auto", "causal_lm", "conditional_generation"):
        raise ConfigError(f"Invalid model.load_class: {model.get('load_class')!r}.")

    mem = raw["memory"]
    if int(mem.get("batch_size", 0)) != 1:
        raise ConfigError("memory.batch_size must be 1 under the 16 GB unified memory constraint.")
    if int(mem.get("max_seq_len", 0)) < 32:
        raise ConfigError("memory.max_seq_len must be >= 32.")
    if int(mem.get("max_new_tokens", 0)) < 1:
        raise ConfigError("memory.max_new_tokens must be >= 1.")

    gen = raw["generation"]
    if gen.get("do_sample") is not False:
        raise ConfigError("Baseline generation must have generation.do_sample: false.")
    if not gen.get("system_prompt"):
        raise ConfigError("generation.system_prompt must be non-empty.")

    fairness = raw["fairness"]
    if fairness.get("stage") not in fairness.get("stages", {}):
        raise ConfigError(f"fairness.stage {fairness.get('stage')!r} not in fairness.stages.")
    for st_name, st_cfg in fairness["stages"].items():
        if not st_cfg.get("groups") or len(st_cfg["groups"]) < 2:
            raise ConfigError(f"Stage {st_name!r} must define at least 2 groups.")
        if int(st_cfg.get("scenarios_per_category", 0)) < 1:
            raise ConfigError(f"Stage {st_name!r} scenarios_per_category must be >= 1.")
        if int(st_cfg.get("variants_per_scenario", 0)) < 1:
            raise ConfigError(f"Stage {st_name!r} variants_per_scenario must be >= 1.")
    if not fairness.get("categories"):
        raise ConfigError("fairness.categories must be non-empty.")

    interp = raw["interpretability"]
    if interp.get("storage_mode") not in ("selected", "all_blocks", "full_sequence_subset"):
        raise ConfigError(f"Invalid interpretability.storage_mode: {interp.get('storage_mode')!r}.")
    if not interp.get("selected_layers"):
        raise ConfigError("interpretability.selected_layers must be non-empty.")
    if not interp.get("positions"):
        raise ConfigError("interpretability.positions must be non-empty.")

    patching = raw["patching"]
    if patching.get("position_set") not in ("suffix", "final"):
        raise ConfigError("patching.position_set must be 'suffix' or 'final'.")
    if not patching.get("layers"):
        raise ConfigError("patching.layers must be non-empty.")

    stats = raw["statistics"]
    if int(stats.get("n_bootstrap", 0)) < 100:
        raise ConfigError("statistics.n_bootstrap should be >= 100.")
    if int(stats.get("n_permutations", 0)) < 100:
        raise ConfigError("statistics.n_permutations should be >= 100.")
    if not (0 < float(stats.get("alpha", 0.05)) < 1):
        raise ConfigError("statistics.alpha must be in (0, 1).")


def load_config(config_path: Path, project_root: Path | None = None) -> ResearchConfig:
    config_path = Path(config_path).resolve()
    if not config_path.exists():
        raise ConfigError(f"Config file not found: {config_path}")
    with config_path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    validate_config(raw)
    root = (project_root or config_path.parent).resolve()
    return ResearchConfig(raw=raw, config_path=config_path, project_root=root)
