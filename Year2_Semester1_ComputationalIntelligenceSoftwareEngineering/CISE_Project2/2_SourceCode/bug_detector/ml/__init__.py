"""Machine-learning splitting, calibration, training, experiments, evaluation, and inference."""

from bug_detector.ml.calibration import (
    apply_binary_decision,
    apply_three_way_decision,
    calibrate_binary_threshold,
    calibrate_three_way_thresholds,
)
from bug_detector.ml.evaluator import compute_binary_metrics_with_ci, compute_classification_metrics
from bug_detector.ml.experiments import ExperimentSuiteRunner
from bug_detector.ml.hybrid import apply_hybrid_policy, select_validated_rules, validate_deterministic_rules_on_oof
from bug_detector.ml.predictor import BugDetectorPredictor
from bug_detector.ml.registry import load_model_bundle, save_model_bundle
from bug_detector.ml.splitting import build_repository_splits, verify_zero_leakage
from bug_detector.ml.trainer import train_random_forest_with_cv
from bug_detector.ml.v6_experiments import V6ExperimentRunner

__all__ = [
    "BugDetectorPredictor",
    "ExperimentSuiteRunner",
    "V6ExperimentRunner",
    "apply_binary_decision",
    "apply_hybrid_policy",
    "apply_three_way_decision",
    "build_repository_splits",
    "calibrate_binary_threshold",
    "calibrate_three_way_thresholds",
    "compute_binary_metrics_with_ci",
    "compute_classification_metrics",
    "load_model_bundle",
    "save_model_bundle",
    "select_validated_rules",
    "train_random_forest_with_cv",
    "validate_deterministic_rules_on_oof",
    "verify_zero_leakage",
]
