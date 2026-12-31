"""Local real-time inference engine for C# bug detection."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from application.config import BEST_MODEL_DIR, InferenceConfig
from dataset.preprocessors.csharp_parser import clean_raw_code, is_likely_csharp, parse_csharp
from dataset.preprocessors.roslyn_context_features import inspect_csharp_project
from models.baseline import BaselineBugClassifier
from models.codebert_classifier import TransformerBugClassifier
from models.embedding_models import EmbeddingBugClassifier
from models.improved_models import CONTEXT_FEATURE_PROFILES, ImprovedBugClassifier
from models.localized_block_model import LocalizedBlockBugClassifier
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
            elif self.model_type == "localized_ml":
                self.model = LocalizedBlockBugClassifier.load(self.model_dir)
            elif self.model_type == "embedding_ml":
                self.model = EmbeddingBugClassifier.load(self.model_dir, device=self.device_arg)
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

        model_uses_context = isinstance(
            self.model,
            (ImprovedBugClassifier, EmbeddingBugClassifier, LocalizedBlockBugClassifier),
        ) and (
            self.model.feature_profile in CONTEXT_FEATURE_PROFILES
        )
        project_context_info: Dict[str, Any] = {
            "requested": bool(project_path is not None or enclosing_file is not None),
            "used_by_model": False,
            "model_supports_context": model_uses_context,
            "status": "snippet_only",
            "warnings": [],
        }

        effective_project_path: Optional[str] = None
        if project_path is not None:
            proj_p = Path(project_path)
            if not proj_p.exists():
                project_context_info["status"] = "missing_project_path"
                project_context_info["warnings"].append(
                    f"Project path not found: '{proj_p}'. Falling back to snippet-only inference."
                )
            else:
                effective_project_path = str(proj_p)
                project_context_info["project_path"] = effective_project_path
                try:
                    inspected = inspect_csharp_project(proj_p, target_file=target_file_path)
                    feats = inspected.get("features") or {}
                    unresolved_pkgs = list(inspected.get("unresolved_packages") or [])
                    project_context_info.update(
                        {
                            "project_files_loaded": int(
                                inspected.get("project_files_loaded")
                                or feats.get("ctx_project_files_count")
                                or 0
                            ),
                            "resolved_refs_count": int(
                                inspected.get("resolved_refs_count")
                                or feats.get("ctx_resolved_refs_count")
                                or 0
                            ),
                            "unresolved_packages": unresolved_pkgs,
                            "symbol_resolution_rate": feats.get("ctx_symbol_resolution_rate"),
                            "unresolved_symbol_errors": int(feats.get("ctx_unresolved_symbol_errors") or 0),
                            "target_located": bool((feats.get("ctx_target_located") or 0.0) >= 1.0),
                        }
                    )
                    if unresolved_pkgs:
                        project_context_info["warnings"].append(
                            "Unresolved package references (gracefully skipped): "
                            + ", ".join(str(pkg) for pkg in unresolved_pkgs)
                        )
                    if int(feats.get("ctx_unresolved_symbol_errors") or 0) > 0:
                        project_context_info["warnings"].append(
                            f"Roslyn reported {int(feats.get('ctx_unresolved_symbol_errors') or 0)} "
                            "unresolved symbol diagnostics due to external or missing dependencies."
                        )
                    if model_uses_context:
                        project_context_info["status"] = "project_context_loaded"
                        project_context_info["used_by_model"] = True
                    else:
                        project_context_info["status"] = "ignored_by_snippet_model"
                        project_context_info["warnings"].append(
                            "Selected model does not use project-level context features; select a "
                            "context-aware model (e.g., hybrid_ensemble with combined_context) to apply .csproj/.sln context."
                        )
                except Exception as proj_exc:
                    effective_project_path = None
                    project_context_info["status"] = "project_inspection_failed"
                    project_context_info["warnings"].append(
                        f"Project inspection failed ({proj_exc}). Falling back to snippet-only inference."
                    )
        elif enclosing_file is not None:
            project_context_info["used_by_model"] = bool(model_uses_context)
            project_context_info["status"] = (
                "enclosing_file_loaded" if model_uses_context else "ignored_by_snippet_model"
            )
            if not model_uses_context:
                project_context_info["warnings"].append(
                    "Selected model does not use enclosing-file context features."
                )

        ctx_payload: Optional[Dict[str, Any]] = None
        if effective_project_path is not None or enclosing_file is not None:
            ctx_payload = {
                "project_path": effective_project_path,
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
            elif ctx_payload is not None and model_uses_context:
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
        if not model_variant and isinstance(self.model, ImprovedBugClassifier):
            model_variant = str(self.model.model_variant).lower()
        probability_calibrated = bool(
            (
                self.model_type == "improved_ml"
                and model_variant in {"ast_rf", "ast_et", "pair_contrastive_lr"}
            )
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
            "feature_profile": getattr(self.model, "feature_profile", None),
            "project_context": project_context_info,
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
