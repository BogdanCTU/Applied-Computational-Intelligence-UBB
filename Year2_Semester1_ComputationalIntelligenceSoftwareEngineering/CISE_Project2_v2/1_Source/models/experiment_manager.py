"""Lightweight immutable experiment tracking and cross-platform model registry."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from application.config import (
    EXPERIMENTS_DIR,
    MODEL_REGISTRY_PATH,
    MODELS_DIR,
    PROJECT_ROOT,
    REPORTS_DIR,
)
from utilities.io_utils import read_json, write_json


def to_portable_path(path: Path | str) -> str:
    """Convert an absolute path inside PROJECT_ROOT to a POSIX relative path for portability."""
    p = Path(path)
    try:
        rel = p.resolve().relative_to(PROJECT_ROOT.resolve())
        return rel.as_posix()
    except Exception:
        return p.as_posix()


def resolve_portable_path(path_str: str) -> Path:
    """Resolve a stored relative or absolute path cross-platform via PROJECT_ROOT."""
    p = Path(path_str)
    if p.is_absolute():
        return p
    return (PROJECT_ROOT / p).resolve()


class ExperimentManager:
    """Records immutable experiment metadata JSON files under 4_Build/experiments/."""

    def __init__(self, experiments_dir: Path = EXPERIMENTS_DIR) -> None:
        self.experiments_dir = Path(experiments_dir)
        self.experiments_dir.mkdir(parents=True, exist_ok=True)

    def record_experiment(
        self,
        model_name: str,
        model_version: str,
        model_type: str,
        architecture: str,
        dataset_version: str,
        training_config: Dict[str, Any],
        seed: int,
        device: str,
        training_duration_seconds: float,
        validation_metrics: Dict[str, Any],
        selected_threshold: float,
        artifact_path: Path | str,
        test_evaluation_status: str = "not_evaluated",
        test_metrics: Optional[Dict[str, Any]] = None,
        inference_duration_seconds: Optional[float] = None,
        cv_metrics: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Create and persist a unique, non-overwriting experiment JSON record."""
        now = datetime.now(timezone.utc)
        short_id = uuid.uuid4().hex[:6]
        safe_model = model_name.replace("/", "_")
        safe_ds = dataset_version.replace("/", "_")
        exp_id = f"exp_{now.strftime('%Y%m%d_%H%M%S')}_{safe_model}_{safe_ds}_{short_id}"
        exp_path = self.experiments_dir / f"{exp_id}.json"

        payload: Dict[str, Any] = {
            "experiment_id": exp_id,
            "timestamp": now.isoformat(),
            "model_name": model_name,
            "model_version": model_version,
            "model_type": model_type,
            "architecture": architecture,
            "dataset_version": dataset_version,
            "training_config": training_config,
            "seed": int(seed),
            "device": str(device),
            "training_duration_seconds": round(float(training_duration_seconds), 3),
            "validation_metrics": validation_metrics,
            "selected_threshold": float(selected_threshold),
            "artifact_path": to_portable_path(artifact_path),
            "test_evaluation_status": test_evaluation_status,
            "test_metrics": test_metrics,
        }
        if inference_duration_seconds is not None:
            payload["inference_duration_seconds"] = round(float(inference_duration_seconds), 4)
        if cv_metrics is not None:
            payload["cv_metrics"] = cv_metrics
        write_json(exp_path, payload)
        return payload

    def update_test_evaluation(
        self,
        experiment_id: str,
        test_metrics: Dict[str, Any],
        test_dataset_version: str,
    ) -> Optional[Dict[str, Any]]:
        """Update test evaluation status and metrics for an existing experiment."""
        exp_path = self.experiments_dir / f"{experiment_id}.json"
        if not exp_path.exists():
            return None
        data = read_json(exp_path)
        data["test_evaluation_status"] = f"evaluated_on_{test_dataset_version}"
        data["test_metrics"] = test_metrics
        data["test_evaluated_at"] = datetime.now(timezone.utc).isoformat()
        write_json(exp_path, data)
        return data

    def list_experiments(self) -> List[Dict[str, Any]]:
        """Return all recorded experiments sorted newest first."""
        if not self.experiments_dir.exists():
            return []
        items = []
        for path in sorted(self.experiments_dir.glob("exp_*.json"), reverse=True):
            try:
                items.append(read_json(path))
            except Exception:
                continue
        return items


class ModelRegistry:
    """Maintains a cross-platform registry of trained models in 4_Build/models/model_registry.json."""

    def __init__(
        self,
        registry_path: Path = MODEL_REGISTRY_PATH,
        models_dir: Path = MODELS_DIR,
    ) -> None:
        self.registry_path = Path(registry_path)
        self.models_dir = Path(models_dir)
        self.registry_path.parent.mkdir(parents=True, exist_ok=True)

    def _read_raw(self) -> Dict[str, Any]:
        if not self.registry_path.exists():
            return {"updated_at": "", "models": {}}
        try:
            data = read_json(self.registry_path)
            if isinstance(data, dict) and "models" in data:
                return data
        except Exception:
            pass
        return {"updated_at": "", "models": {}}

    def _write_raw(self, data: Dict[str, Any]) -> None:
        data["updated_at"] = datetime.now(timezone.utc).isoformat()
        write_json(self.registry_path, data)

    def register_model(
        self,
        model_id: str,
        model_name: str,
        model_version: str,
        model_type: str,
        architecture: str,
        dataset_version: str,
        validation_metrics: Dict[str, Any],
        selected_threshold: float,
        artifact_path: Path | str,
        training_date: Optional[str] = None,
        experiment_id: str = "",
        test_evaluation_status: str = "not_evaluated",
        test_metrics: Optional[Dict[str, Any]] = None,
        is_best: bool = False,
    ) -> Dict[str, Any]:
        """Register or update a model entry in the registry."""
        raw = self._read_raw()
        if is_best:
            for existing in raw["models"].values():
                existing["is_best"] = False

        entry = {
            "model_id": model_id,
            "model_name": model_name,
            "model_version": model_version,
            "model_type": model_type,
            "architecture": architecture,
            "dataset_version": dataset_version,
            "training_date": training_date or datetime.now(timezone.utc).isoformat(),
            "validation_metrics": validation_metrics,
            "selected_threshold": float(selected_threshold),
            "artifact_path": to_portable_path(artifact_path),
            "experiment_id": experiment_id,
            "test_evaluation_status": test_evaluation_status,
            "test_metrics": test_metrics,
            "is_best": bool(is_best),
        }
        raw["models"][model_id] = entry
        self._write_raw(raw)
        return entry

    def update_test_evaluation(
        self,
        model_id: str,
        test_metrics: Dict[str, Any],
        test_dataset_version: str,
    ) -> None:
        """Record held-out test metrics on an existing registered model."""
        raw = self._read_raw()
        if model_id in raw["models"]:
            raw["models"][model_id]["test_evaluation_status"] = f"evaluated_on_{test_dataset_version}"
            raw["models"][model_id]["test_metrics"] = test_metrics
            self._write_raw(raw)

    def sync_existing_models(self, reports_dir: Path = REPORTS_DIR) -> List[Dict[str, Any]]:
        """Discover existing local model directories and sync missing entries non-destructively."""
        if not self.models_dir.exists():
            return []

        raw = self._read_raw()
        val_comp = {}
        eval_rep = {}
        val_path = reports_dir / "validation_model_comparison.json"
        eval_path = reports_dir / "evaluation_report.json"
        if val_path.exists():
            val_comp = read_json(val_path)
        if eval_path.exists():
            eval_rep = read_json(eval_path)

        best_model_name = val_comp.get("best_model") or eval_rep.get("best_model_selected_on_validation")

        for child in sorted(self.models_dir.iterdir()):
            if not child.is_dir() or child.name == "best_model":
                continue
            cfg_file = child / "inference_config.json"
            if not cfg_file.exists():
                continue
            cfg = read_json(cfg_file)
            mname = str(cfg.get("model_name", child.name))
            mtype = str(cfg.get("model_type", "unknown"))
            meta = cfg.get("metadata") or {}
            ds_ver = str(meta.get("dataset_version", "canonical"))
            ver_tag = str(meta.get("model_version", "canonical"))
            model_id = str(meta.get("model_id", child.name))

            if model_id in raw["models"]:
                continue

            val_metrics = meta.get("validation_metrics") or (
                (val_comp.get("models") or {}).get(child.name, {}).get("validation_metrics", {})
            )
            test_info = (eval_rep.get("models") or {}).get(child.name, {})
            test_metrics = test_info.get("test_metrics") if test_info else None
            test_status = f"evaluated_on_{ds_ver}" if test_metrics else "not_evaluated"

            arch = str(
                cfg.get("pretrained_model_name")
                or cfg.get("model_variant")
                or mname
            )
            mtime = datetime.fromtimestamp(cfg_file.stat().st_mtime, tz=timezone.utc).isoformat()
            raw["models"][model_id] = {
                "model_id": model_id,
                "model_name": mname,
                "model_version": ver_tag,
                "model_type": mtype,
                "architecture": arch,
                "dataset_version": ds_ver,
                "training_date": mtime,
                "validation_metrics": val_metrics,
                "selected_threshold": float(cfg.get("threshold", 0.50)),
                "artifact_path": to_portable_path(child),
                "experiment_id": str(meta.get("experiment_id", "")),
                "test_evaluation_status": test_status,
                "test_metrics": test_metrics,
                "is_best": bool(child.name == best_model_name and not any(
                    v.get("is_best") for v in raw["models"].values()
                )),
            }

        self._write_raw(raw)
        return self.list_models()

    @staticmethod
    def _inspect_artifact_status(resolved: Path) -> str:
        """Inspect a model artifact directory and return Available, Missing, or Incompatible."""
        cfg_file = resolved / "inference_config.json"
        if not resolved.exists() or not cfg_file.exists():
            return "Missing"
        try:
            cfg = read_json(cfg_file)
            if not isinstance(cfg, dict):
                return "Incompatible"
            mtype = str(cfg.get("model_type", ""))
            if mtype in {"baseline", "improved_ml", "embedding_ml"}:
                return "Available" if (resolved / "model.joblib").exists() else "Incompatible"
            if mtype == "transformer":
                return "Available" if (resolved / "config.json").exists() else "Incompatible"
            return "Incompatible"
        except Exception:
            return "Incompatible"

    def list_models(self) -> List[Dict[str, Any]]:
        """Return registered models with live artifact availability status."""
        raw = self._read_raw()
        out: List[Dict[str, Any]] = []
        for entry in raw.get("models", {}).values():
            item = dict(entry)
            resolved = resolve_portable_path(item.get("artifact_path", ""))
            item["resolved_artifact_path"] = str(resolved)
            item["artifact_status"] = self._inspect_artifact_status(resolved)
            out.append(item)
        out.sort(key=lambda x: (0 if x.get("is_best") else 1, x.get("training_date", "")), reverse=False)
        return out

    def get_model(self, model_id: str) -> Optional[Dict[str, Any]]:
        """Look up a single registered model by model_id."""
        for item in self.list_models():
            if item["model_id"] == model_id:
                return item
        return None
