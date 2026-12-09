"""Local real-time inference engine for C# bug detection."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from application.config import BEST_MODEL_DIR, InferenceConfig
from dataset.preprocessors.csharp_parser import clean_raw_code, is_likely_csharp, parse_csharp
from models.baseline import BaselineBugClassifier
from models.codebert_classifier import TransformerBugClassifier
from models.improved_models import ImprovedBugClassifier
from utilities.io_utils import read_json


class ModelLoadError(RuntimeError):
    """Raised when a trained model cannot be loaded from disk."""


class InferenceError(RuntimeError):
    """Raised when model inference fails unexpectedly."""


class BugDetectionInferenceEngine:
    """Loads a trained local C# bug detector once and serves predictions offline."""

    def __init__(
        self,
        model_dir: Path | str = BEST_MODEL_DIR,
        device: str = "auto",
        config: InferenceConfig | None = None,
    ) -> None:
        self.model_dir = Path(model_dir)
        self.device_arg = device
        self.config = config or InferenceConfig()

        cfg_path = self.model_dir / "inference_config.json"
        if not self.model_dir.exists() or not cfg_path.exists():
            raise ModelLoadError(
                f"Trained model directory is missing or incomplete: '{self.model_dir}'. "
                "Train a model first or specify a valid --model-dir."
            )

        try:
            self.model_meta: Dict[str, Any] = read_json(cfg_path)
            self.model_type = str(self.model_meta.get("model_type", ""))
            if self.model_type == "baseline":
                self.model = BaselineBugClassifier.load(self.model_dir)
            elif self.model_type == "improved_ml":
                self.model = ImprovedBugClassifier.load(self.model_dir)
            elif self.model_type == "transformer":
                self.model = TransformerBugClassifier.load(
                    self.model_dir, device=self.device_arg
                )
            else:
                raise ModelLoadError(
                    f"Unsupported model_type '{self.model_type}' in {cfg_path}."
                )
        except ModelLoadError:
            raise
        except Exception as exc:
            raise ModelLoadError(
                f"Failed to load trained model from '{self.model_dir}': {exc}"
            ) from exc

        self.model_name = str(self.model_meta.get("model_name", self.model_dir.name))
        self.default_threshold = float(self.model_meta.get("threshold", 0.50))

    def predict(
        self,
        source_code: str,
        threshold_override: Optional[float] = None,
        project_path: Optional[Path | str] = None,
        enclosing_file: Optional[str] = None,
        target_file_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Classify a C# method or class snippet locally as 'Clean' or 'Bugged'."""
        if not isinstance(source_code, str):
            raise ValueError("source_code must be a string.")

        cleaned = clean_raw_code(source_code)
        if not cleaned:
            raise ValueError("Input C# source code is empty or whitespace-only.")

        if len(cleaned) > self.config.max_inference_chars:
            raise ValueError(
                f"Input source code exceeds maximum allowed length "
                f"({len(cleaned)} > {self.config.max_inference_chars} characters)."
            )

        threshold = (
            float(threshold_override)
            if threshold_override is not None
            else self.default_threshold
        )
        if not (0.0 <= threshold <= 1.0):
            raise ValueError(f"Classification threshold must be in [0.0, 1.0], got {threshold}.")

        parse_res = parse_csharp(cleaned)
        truncated = False

        ctx_payload: Optional[Dict[str, Any]] = None
        if project_path is not None or enclosing_file is not None:
            ctx_payload = {
                "project_path": str(project_path) if project_path is not None else None,
                "enclosing_file": enclosing_file,
                "target_file_path": target_file_path,
            }

        t0 = time.perf_counter()
        try:
            if isinstance(self.model, TransformerBugClassifier):
                raw_ids = self.model.tokenizer.encode(cleaned, add_special_tokens=False)
                budget = max(8, self.model.config.max_length - 2)
                use_windows = len(raw_ids) > budget
                truncated = len(raw_ids) > budget * 2
                probs = self.model.predict_proba(
                    [cleaned], use_sliding_window=use_windows
                )
            elif ctx_payload is not None and isinstance(self.model, ImprovedBugClassifier):
                probs = self.model.predict_proba([cleaned], contexts=[ctx_payload])
            else:
                probs = self.model.predict_proba([cleaned])
        except Exception as exc:
            raise InferenceError(f"Inference failed: {exc}") from exc
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        bugged_prob = float(min(1.0, max(0.0, probs[0])))
        clean_prob = float(1.0 - bugged_prob)
        is_bugged = bugged_prob >= threshold
        classification = "Bugged" if is_bugged else "Clean"
        confidence = bugged_prob if is_bugged else clean_prob
        model_variant = str(self.model_meta.get("model_variant", "")).lower()
        probability_calibrated = bool(
            self.model_type == "improved_ml"
            or (self.model_type == "baseline" and model_variant == "linear_svm")
        )

        return {
            "classification": classification,
            "bugged_probability": round(bugged_prob, 6),
            "clean_probability": round(clean_prob, 6),
            "confidence": round(confidence, 6),
            "threshold": round(threshold, 6),
            "model_name": self.model_name,
            "inference_time_ms": round(elapsed_ms, 2),
            "truncated": truncated,
            "sample_type_detected": parse_res.detected_sample_type,
            "syntax_valid": parse_res.syntax_valid,
            "is_likely_csharp": is_likely_csharp(cleaned),
            "probability_calibrated": probability_calibrated,
            "supports_probability": True,
            "disclaimer": self.config.disclaimer,
        }


_ENGINE_CACHE: Dict[Tuple[str, str], BugDetectionInferenceEngine] = {}
_CACHE_LOCK = threading.Lock()


def get_inference_engine(
    model_dir: Path | str = BEST_MODEL_DIR,
    device: str = "auto",
) -> BugDetectionInferenceEngine:
    """Return a cached BugDetectionInferenceEngine instance (loads model once)."""
    resolved = str(Path(model_dir).resolve())
    key = (resolved, device)
    with _CACHE_LOCK:
        if key not in _ENGINE_CACHE:
            _ENGINE_CACHE[key] = BugDetectionInferenceEngine(
                model_dir=model_dir, device=device
            )
        return _ENGINE_CACHE[key]


def clear_inference_cache() -> None:
    """Clear cached inference engines (primarily for testing)."""
    with _CACHE_LOCK:
        _ENGINE_CACHE.clear()


def classify_csharp_code(
    source_code: str,
    model_dir: Path | str = BEST_MODEL_DIR,
    device: str = "auto",
    threshold_override: Optional[float] = None,
    project_path: Optional[Path | str] = None,
    enclosing_file: Optional[str] = None,
    target_file_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Convenience function to classify C# source code using a cached local model."""
    engine = get_inference_engine(model_dir=model_dir, device=device)
    return engine.predict(
        source_code,
        threshold_override=threshold_override,
        project_path=project_path,
        enclosing_file=enclosing_file,
        target_file_path=target_file_path,
    )
