"""Central configuration and path definitions for the C# bug detection project."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List


PROJECT_ROOT: Path = Path(__file__).resolve().parents[2]
SOURCE_DIR: Path = PROJECT_ROOT / "1_Source"
DATASET_DIR: Path = PROJECT_ROOT / "2_Dataset"
RAW_DATA_DIR: Path = DATASET_DIR / "raw"
PROCESSED_DATA_DIR: Path = DATASET_DIR / "processed"
SPLITS_DATA_DIR: Path = DATASET_DIR / "splits"
METADATA_PATH: Path = DATASET_DIR / "dataset_metadata.json"
DATASET_ARCHIVE_DIR: Path = DATASET_DIR / "archive"
DATASET_VERSIONS_DIR: Path = DATASET_DIR / "versions"
AUDITED_DATASET_DIR: Path = DATASET_ARCHIVE_DIR / "v2_audited"
EXPANDED_DATASET_DIR: Path = DATASET_ARCHIVE_DIR / "v3_expanded"
DEMO_SAMPLES_PATH: Path = DATASET_DIR / "demo_samples.json"

TEMPORAL_DIR: Path = PROJECT_ROOT / "3_Temporal"
LOGS_DIR: Path = TEMPORAL_DIR / "logs"
TEMP_DIR: Path = TEMPORAL_DIR / "temporary"

BUILD_DIR: Path = PROJECT_ROOT / "4_Build"
BUILD_ARCHIVE_DIR: Path = BUILD_DIR / "archive"
MODELS_DIR: Path = BUILD_DIR / "models"
BEST_MODEL_DIR: Path = MODELS_DIR / "best_model"
MODEL_REGISTRY_PATH: Path = MODELS_DIR / "model_registry.json"
EXPERIMENTS_DIR: Path = BUILD_DIR / "experiments"
REPORTS_DIR: Path = BUILD_DIR / "reports"
AUDIT_REPORTS_DIR: Path = REPORTS_DIR / "dataset_audit"
ERROR_ANALYSIS_DIR: Path = REPORTS_DIR / "error_analysis"
PREDICTIONS_DIR: Path = BUILD_DIR / "predictions"

DOCS_DIR: Path = PROJECT_ROOT / "5_Documentation"

# Subdirectories per raw dataset source
RAW_INFERREDBUGS_DIR: Path = RAW_DATA_DIR / "inferredbugs"
RAW_CVEFIXES_DIR: Path = RAW_DATA_DIR / "cvefixes"
RAW_GITHUB_DIR: Path = RAW_DATA_DIR / "github"
RAW_CROSSVUL_DIR: Path = RAW_DATA_DIR / "crossvul"
RAW_COMMITPACK_DIR: Path = RAW_DATA_DIR / "commitpack"


def ensure_project_directories() -> None:
    """Create standard project directories if they do not exist."""
    for directory in (
        RAW_INFERREDBUGS_DIR,
        RAW_CVEFIXES_DIR,
        RAW_GITHUB_DIR,
        RAW_CROSSVUL_DIR,
        PROCESSED_DATA_DIR,
        SPLITS_DATA_DIR,
        DATASET_VERSIONS_DIR,
        LOGS_DIR,
        TEMP_DIR,
        MODELS_DIR,
        EXPERIMENTS_DIR,
        REPORTS_DIR,
        AUDIT_REPORTS_DIR,
        ERROR_ANALYSIS_DIR,
        PREDICTIONS_DIR,
        DOCS_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)


DEFAULT_DATASET_VERSION: str = "canonical"
DEFAULT_MODEL_NAME: str = "hybrid_ensemble"
DEFAULT_FEATURE_PROFILE: str = "combined_context"


def get_dataset_paths(dataset_version: str | None = DEFAULT_DATASET_VERSION) -> Dict[str, Path]:
    """Resolve processed, splits, and metadata paths for the canonical dataset or an archive."""
    ver = (dataset_version or DEFAULT_DATASET_VERSION).strip()
    if ver in {"canonical", "default", "v1", "v1_original", "original", ""}:
        return {
            "version": Path("canonical"),
            "processed_dir": PROCESSED_DATA_DIR,
            "splits_dir": SPLITS_DATA_DIR,
            "metadata_path": METADATA_PATH,
        }
    archive_dir = DATASET_ARCHIVE_DIR / ver
    if archive_dir.exists():
        return {
            "version": Path(ver),
            "processed_dir": archive_dir / "processed",
            "splits_dir": archive_dir / "splits",
            "metadata_path": archive_dir / "dataset_metadata.json",
        }
    ver_dir = DATASET_VERSIONS_DIR / ver
    return {
        "version": Path(ver),
        "processed_dir": ver_dir / "processed",
        "splits_dir": ver_dir / "splits",
        "metadata_path": ver_dir / "dataset_metadata.json",
    }


def list_available_datasets() -> List[str]:
    """Return available dataset identifiers (canonical workflow by default)."""
    if (SPLITS_DATA_DIR / "train.parquet").exists() or (SPLITS_DATA_DIR / "train.csv").exists():
        return ["canonical"]
    return []


@dataclass
class DatasetConfig:
    """Configuration for dataset collection, preprocessing, and filtering."""

    min_chars: int = 30
    max_chars: int = 3500
    min_lines: int = 2
    max_lines: int = 120
    keep_minor_syntax_errors: bool = True
    max_syntax_error_ratio: float = 0.15
    near_dup_jaccard_threshold: float = 0.90
    inferredbugs_url: str = (
        "https://github.com/microsoft/InferredBugs/archive/refs/heads/main.tar.gz"
    )
    max_class_samples_per_repo_inferredbugs: int = 15
    cvefixes_hf_dataset: str = "hitoshura25/cvefixes"
    crossvul_hf_dataset: str = "hitoshura25/crossvul"
    github_max_repos: int = 8
    github_max_commits_per_repo: int = 20
    github_min_stars: int = 300
    request_timeout_seconds: int = 30
    max_retries: int = 3


@dataclass
class SplitConfig:
    """Configuration for deterministic, leakage-free dataset splitting."""

    train_ratio: float = 0.70
    val_ratio: float = 0.15
    test_ratio: float = 0.15
    seed: int = 42
    group_by: str = "repository"
    min_class_count_per_split: int = 2


@dataclass
class BaselineConfig:
    """Configuration for traditional TF-IDF + linear ML baseline models."""

    word_max_features: int = 40000
    char_max_features: int = 40000
    word_min_df: int = 2
    char_min_df: int = 3
    logreg_c: float = 2.0
    logreg_max_iter: int = 1000
    svm_c: float = 1.0
    svm_max_iter: int = 3000
    seed: int = 42


@dataclass
class TransformerConfig:
    """Configuration for pretrained transformer fine-tuning."""

    default_pretrained_model: str = "microsoft/codebert-base"
    alternative_pretrained_models: List[str] = field(
        default_factory=lambda: [
            "microsoft/unixcoder-base-nine",
            "microsoft/graphcodebert-base",
        ]
    )
    max_length: int = 256
    truncation_strategy: str = "head_tail"
    head_ratio: float = 0.70
    epochs: int = 3
    batch_size: int = 8
    eval_batch_size: int = 32
    learning_rate: float = 3e-5
    weight_decay: float = 0.01
    warmup_ratio: float = 0.10
    label_smoothing: float = 0.0
    max_grad_norm: float = 1.0
    freeze_bottom_layers: int = 6
    use_class_weights: bool = True
    seed: int = 42
    device: str = "auto"


@dataclass
class EvaluationConfig:
    """Configuration for accuracy-first validation threshold selection and held-out evaluation."""

    target_accuracy: float = 0.80
    min_class_recall: float = 0.70
    min_class_predictions_ratio: float = 0.10
    min_class_predictions_floor: int = 10
    target_precision: float = 0.80
    min_recall: float = 0.10
    min_bugged_predictions_ratio: float = 0.10
    min_bugged_predictions_floor: int = 10
    default_threshold: float = 0.50


@dataclass
class InferenceConfig:
    """Configuration for local real-time inference."""

    max_inference_chars: int = 200000
    default_model_dir: Path = BEST_MODEL_DIR
    device: str = "auto"
    disclaimer: str = (
        "Model predictions and confidence scores are statistical estimates based on "
        "training data patterns and are not a guarantee of code correctness or security."
    )
