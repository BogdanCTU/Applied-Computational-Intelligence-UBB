"""Portable project-root path resolution for KROMA Local.

All paths resolve relative to the repository root (containing 1_SourceCode/,
2_Database/, 3_Tests/, 4_TemporalCache/, 5_Build/) or KROMA_ROOT if set,
making execution independent of the caller's current working directory.
"""

from pathlib import Path
import os


def get_project_root() -> Path:
    env_root = os.environ.get("KROMA_ROOT")
    if env_root:
        return Path(env_root).expanduser().resolve()
    # This file lives at <PROJECT_ROOT>/1_SourceCode/kroma/paths.py
    return Path(__file__).resolve().parents[2]


def source_dir() -> Path:
    return get_project_root() / "1_SourceCode"


def configs_dir() -> Path:
    return source_dir() / "configs"


def database_dir() -> Path:
    return get_project_root() / "2_Database"


def datasets_dir() -> Path:
    return database_dir() / "datasets"


def ontologies_dir() -> Path:
    return database_dir() / "ontologies"


def dictionaries_dir() -> Path:
    return database_dir() / "dictionaries"


def knowledge_dir() -> Path:
    return database_dir() / "knowledge"


def tests_dir() -> Path:
    return get_project_root() / "3_Tests"


def cache_dir() -> Path:
    return get_project_root() / "4_TemporalCache"


def embeddings_cache_dir() -> Path:
    path = cache_dir() / "embeddings"
    path.mkdir(parents=True, exist_ok=True)
    return path


def checkpoints_dir() -> Path:
    path = cache_dir() / "checkpoints"
    path.mkdir(parents=True, exist_ok=True)
    return path


def models_cache_dir() -> Path:
    path = cache_dir() / "models"
    path.mkdir(parents=True, exist_ok=True)
    return path


def logs_dir() -> Path:
    path = cache_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def build_dir() -> Path:
    return get_project_root() / "5_Build"


def results_dir() -> Path:
    path = build_dir() / "results"
    path.mkdir(parents=True, exist_ok=True)
    return path


def predictions_dir() -> Path:
    path = build_dir() / "predictions"
    path.mkdir(parents=True, exist_ok=True)
    return path


def reviews_dir() -> Path:
    path = build_dir() / "reviews"
    path.mkdir(parents=True, exist_ok=True)
    return path


def metrics_dir() -> Path:
    path = build_dir() / "metrics"
    path.mkdir(parents=True, exist_ok=True)
    return path


def resolve_project_path(raw_path: str | Path) -> Path:
    """Resolve a path relative to project root if not already absolute."""
    path = Path(raw_path)
    if path.is_absolute():
        return path
    return (get_project_root() / path).resolve()
