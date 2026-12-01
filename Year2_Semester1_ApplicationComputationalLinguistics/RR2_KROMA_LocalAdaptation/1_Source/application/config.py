"""Configuration loader supporting restored KROMA defaults and legacy YAML/JSON configs."""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml


@dataclass
class LLMConfig:
    provider: str = "ollama"
    endpoint: str = "http://localhost:11434"
    model: str = "qwen2.5:3b"
    temperature: float = 0.3
    num_ctx: int = 8192
    timeout: int = 180
    max_retries: int = 3
    max_output_tokens: int = 512
    max_parameters: Optional[int] = 4_000_000_000
    format_json: bool = False
    think: bool = False
    seed: Optional[int] = 42


@dataclass
class EmbeddingConfig:
    provider: str = "huggingface"
    model: str = "allenai/scibert_scivocab_uncased"
    endpoint: str = "http://localhost:11434"
    cache_dir: str = "3_Temporal/kroma_restored/cache/embeddings"
    struct_cache_dir: Optional[str] = "3_Temporal/kroma_restored/cache/node2vec"
    combine_method: str = "concat"
    alpha: float = 0.5
    text_input_mode: str = "upstream_label"  # "upstream_label" | "ground_set"
    node2vec_dimensions: int = 128
    node2vec_walk_length: int = 30
    node2vec_num_walks: int = 200
    node2vec_p: float = 1.0
    node2vec_q: float = 1.0
    node2vec_window: int = 10
    node2vec_min_count: int = 1
    node2vec_epochs: int = 3
    node2vec_workers: int = 1


@dataclass
class DatasetConfig:
    name: str = "deterministic_bio_mini"
    dataset_type: str = "bio-mini"
    benchmark_protocol: str = "kroma_original"  # "kroma_original" | "legacy_local_adaptation"
    alignment_csv: str = "2_Dataset/OAEI/deterministic_bio_mini/small.csv"
    source_ontology_csv: Optional[str] = "2_Dataset/OAEI/deterministic_bio_mini/source_ontology.csv"
    target_ontology_csv: Optional[str] = "2_Dataset/OAEI/deterministic_bio_mini/target_ontology.csv"
    reference_alignments_csv: Optional[str] = None
    dictionaries: Dict[str, str] = field(
        default_factory=lambda: {
            "bio_src": "2_Dataset/dictionaries/bio_src_dict.jsonl",
            "bio_tgt": "2_Dataset/dictionaries/bio_tgt_dict.jsonl",
        }
    )
    query_options: List[str] = field(default_factory=lambda: ["bio_src", "bio_tgt", "ontology"])
    sample_sz: int = 1000
    top_k: int = 25
    filter_candidates_by_topk: bool = False


@dataclass
class ExperimentConfig:
    mode: str = "KROMA_restored_local"
    dataset: DatasetConfig = field(default_factory=DatasetConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    embeddings: EmbeddingConfig = field(default_factory=EmbeddingConfig)
    debate_agents: List[LLMConfig] = field(default_factory=list)
    debate_rounds: int = 3
    debate_dropout: float = 0.5
    enable_knowledge_retrieval: bool = True
    enable_external_retrieval: bool = True
    retrieval_cache_dir: str = "3_Temporal/kroma_restored/cache/retrieval"
    enable_refinement: bool = True
    defer_rank_inversion: bool = True
    enable_active_learning: bool = True
    prompt_variant: str = "kroma_original"  # "kroma_original" | "standard" | "concise_structured"
    schema_mode: str = "xml_tags"  # "xml_tags" | "json" | "auto"
    reasoning: bool = False
    confidence_threshold: float = 8.5
    allow_non_primary_threshold: bool = False
    offline_refine_every: int = 5
    n_shot_demo: int = 5
    demonstrations_csv: Optional[str] = None
    train_ratio: float = 0.0
    calibration_ratio: float = 0.0
    test_ratio: float = 1.0
    eval_size: str = "full"  # "xsmall" (0.2), "small" (0.4), "medium" (0.6), "large" (0.8), "full" (1.0)
    calibration_protocol: str = "fixed_reference"
    debate_tie_policy: str = "abstain"
    rag_top_k: int = 3
    max_concurrency: int = 1
    seed: int = 42
    reproduction_classification: str = "kroma_restored_local_llm"
    temporal_root: str = "3_Temporal/kroma_restored"
    build_root: str = "4_Build/kroma_restored"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _merge_dataclass(cls, raw: Optional[Dict[str, Any]]):
    if not raw:
        return cls()
    valid_keys = {f.name for f in cls.__dataclass_fields__.values()}
    filtered = {k: v for k, v in raw.items() if k in valid_keys}
    return cls(**filtered)


def load_experiment_config(path: str | Path) -> ExperimentConfig:
    """Load an `ExperimentConfig` from YAML or JSON."""
    cfg_path = Path(path)
    if not cfg_path.exists():
        raise FileNotFoundError(f"Experiment config not found: {cfg_path}")

    text = cfg_path.read_text(encoding="utf-8")
    if cfg_path.suffix.lower() in (".yaml", ".yml"):
        raw = yaml.safe_load(text) or {}
    else:
        raw = json.loads(text)

    llm_raw = dict(raw.get("llm") or {})
    emb_raw = dict(raw.get("embeddings") or {})
    ds_raw = dict(raw.get("dataset") or {})

    # Preserve legacy YAML behavior when explicit legacy configs omit new restored flags
    is_legacy_yaml = (
        str(raw.get("reproduction_classification", "")).startswith("adapted_local")
        or str(raw.get("calibration_protocol", "")) == "held_out_calibration_split"
        or str(raw.get("schema_mode", "")) == "json"
        or str(raw.get("prompt_variant", "")) in ("standard", "concise_structured")
    )
    if is_legacy_yaml:
        ds_raw.setdefault("benchmark_protocol", "legacy_local_adaptation")
        emb_raw.setdefault("text_input_mode", "ground_set")
        emb_raw.setdefault("struct_cache_dir", None)
        if "format_json" not in llm_raw and raw.get("schema_mode") == "json":
            llm_raw["format_json"] = True

    llm_cfg = _merge_dataclass(LLMConfig, llm_raw)
    emb_cfg = _merge_dataclass(EmbeddingConfig, emb_raw)
    ds_cfg = _merge_dataclass(DatasetConfig, ds_raw)

    debate_agents = [_merge_dataclass(LLMConfig, item) for item in (raw.get("debate_agents") or [])]

    top_fields = {
        k: v
        for k, v in raw.items()
        if k not in ("llm", "embeddings", "dataset", "debate_agents")
        and k in ExperimentConfig.__dataclass_fields__
    }
    if is_legacy_yaml:
        top_fields.setdefault("enable_external_retrieval", False)
        top_fields.setdefault("allow_non_primary_threshold", True)

    return ExperimentConfig(
        dataset=ds_cfg,
        llm=llm_cfg,
        embeddings=emb_cfg,
        debate_agents=debate_agents,
        **top_fields,
    )
