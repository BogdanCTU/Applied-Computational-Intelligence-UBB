"""Typed configuration management for the C# Source-Code Bug Detection System."""

from bug_detector.config.settings import (
    EXPERIMENT_DEFINITIONS,
    V6_EXPERIMENT_DEFINITIONS,
    V7_EXPERIMENT_DEFINITIONS,
    V8_EXPERIMENT_DEFINITIONS,
    AppConfig,
    CollectionConfig,
    FeatureConfig,
    InferenceConfig,
    NormalizationConfig,
    RandomForestConfig,
    ThresholdConfig,
    ValidationConfig,
    get_project_root,
    load_config,
    save_config,
)

__all__ = [
    "EXPERIMENT_DEFINITIONS",
    "V6_EXPERIMENT_DEFINITIONS",
    "V7_EXPERIMENT_DEFINITIONS",
    "V8_EXPERIMENT_DEFINITIONS",
    "AppConfig",
    "CollectionConfig",
    "FeatureConfig",
    "InferenceConfig",
    "NormalizationConfig",
    "RandomForestConfig",
    "ThresholdConfig",
    "ValidationConfig",
    "get_project_root",
    "load_config",
    "save_config",
]
