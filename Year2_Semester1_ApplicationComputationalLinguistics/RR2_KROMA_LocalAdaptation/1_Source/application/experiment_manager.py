"""Experiment tracking, checkpointing, immutability guards, and Git-independent provenance."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import platform
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple


class ExperimentAlreadyExistsError(FileExistsError):
    """Raised when an experiment ID collides with existing immutable artifacts."""


class ExperimentImmutableError(PermissionError):
    """Raised when attempting to overwrite or resume a completed experiment."""


def _safe_slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", text).strip("_")


def compute_source_tree_sha256(roots: Sequence[str | Path] = ("1_Source",)) -> str:
    """Compute a deterministic Git-independent SHA-256 fingerprint of Python source files."""
    h = hashlib.sha256()
    files: List[Path] = []
    for root in roots:
        rp = Path(root)
        if rp.exists():
            files.extend(p for p in rp.rglob("*.py") if "__pycache__" not in p.parts)
    for fp in sorted(set(files), key=lambda p: p.as_posix()):
        h.update(fp.as_posix().encode("utf-8"))
        h.update(b"\0")
        h.update(fp.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def compute_prompt_sha256(prompt_variant: str, schema_mode: str) -> str:
    """Compute SHA-256 of prompt templates combined with variant and schema settings."""
    h = hashlib.sha256()
    prompts_file = Path("1_Source/agents/prompts.py")
    if prompts_file.exists():
        h.update(prompts_file.read_bytes())
    h.update(f"|variant={prompt_variant}|schema={schema_mode}".encode("utf-8"))
    return h.hexdigest()


def collect_runtime_environment() -> Dict[str, Any]:
    """Collect hardware and runtime environment metadata without external calls."""
    env: Dict[str, Any] = {
        "python_version": sys.version.split()[0],
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "cpu_count": os.cpu_count(),
    }
    try:
        import torch

        env["torch_version"] = getattr(torch, "__version__", "unknown")
    except Exception:
        env["torch_version"] = None
    try:
        import transformers

        env["transformers_version"] = getattr(transformers, "__version__", "unknown")
    except Exception:
        env["transformers_version"] = None
    return env


class ExperimentManager:
    """Manages reproducible artifact paths, snapshots, immutability, logs, and checkpoints."""

    def __init__(
        self,
        config_dict: Dict[str, Any],
        mode: str,
        dataset_name: str,
        model_name: str,
        resume_id: Optional[str] = None,
        explicit_experiment_id: Optional[str] = None,
        temporal_root: str | Path = "3_Temporal",
        build_root: str | Path = "4_Build",
    ) -> None:
        self.temporal_root = Path(temporal_root)
        self.build_root = Path(build_root)
        for sub in ("checkpoints", "logs", "cache/embeddings"):
            (self.temporal_root / sub).mkdir(parents=True, exist_ok=True)
        for sub in ("predictions", "metrics", "comparisons", "reports"):
            (self.build_root / sub).mkdir(parents=True, exist_ok=True)

        self.is_resume = bool(resume_id)
        if resume_id:
            self.experiment_id = resume_id
        elif explicit_experiment_id:
            self.experiment_id = explicit_experiment_id
        else:
            ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            cfg_hash = hashlib.sha256(
                json.dumps(config_dict, sort_keys=True).encode("utf-8")
            ).hexdigest()[:8]
            base_id = (
                f"{ts}_{_safe_slug(mode)}_{_safe_slug(dataset_name)}_{_safe_slug(model_name)}_{cfg_hash}"
            )
            # Disambiguate sub-second collisions if an identical timestamped ID already exists
            candidate = base_id
            suffix = 1
            while (self.build_root / "metrics" / f"{candidate}.json").exists() or (
                self.temporal_root / "checkpoints" / f"{candidate}.jsonl"
            ).exists():
                candidate = f"{base_id}_{suffix}"
                suffix += 1
            self.experiment_id = candidate

        self.checkpoint_path = self.temporal_root / "checkpoints" / f"{self.experiment_id}.jsonl"
        self.refinement_state_path = self.temporal_root / "checkpoints" / f"{self.experiment_id}.refinement_state.json"
        self.log_path = self.temporal_root / "logs" / f"{self.experiment_id}.jsonl"
        self.predictions_path = self.build_root / "predictions" / f"{self.experiment_id}.jsonl"
        self.final_alignment_path = self.build_root / "predictions" / f"{self.experiment_id}_final_alignment.json"
        self.reviews_path = self.build_root / "predictions" / f"{self.experiment_id}_expert_reviews.csv"
        self.metrics_path = self.build_root / "metrics" / f"{self.experiment_id}.json"
        self.snapshot_path = self.build_root / "metrics" / f"{self.experiment_id}.config_snapshot.json"
        self.model_meta_path = self.build_root / "metrics" / f"{self.experiment_id}.model_metadata.json"
        self.split_manifest_path = self.build_root / "metrics" / f"{self.experiment_id}.split_manifest.json"

        # Enforce artifact immutability and prevent accidental ID reuse
        if not self.is_resume:
            for p in (self.metrics_path, self.predictions_path, self.snapshot_path, self.checkpoint_path):
                if p.exists():
                    raise ExperimentAlreadyExistsError(
                        f"Experiment ID '{self.experiment_id}' already exists ({p}); "
                        "refusing to overwrite historical artifacts."
                    )
        else:
            if self.metrics_path.exists():
                raise ExperimentImmutableError(
                    f"Completed experiment '{self.experiment_id}' already has metrics at "
                    f"{self.metrics_path}; refusing to modify completed run."
                )
            if self.snapshot_path.exists():
                try:
                    prev_snap = json.loads(self.snapshot_path.read_text(encoding="utf-8"))
                    prev_proto = (prev_snap.get("config") or {}).get("dataset", {}).get("benchmark_protocol")
                    cur_proto = (config_dict.get("dataset") or {}).get("benchmark_protocol")
                    if prev_proto and cur_proto and prev_proto != cur_proto:
                        raise ExperimentImmutableError(
                            f"Checkpoint '{self.experiment_id}' belongs to protocol '{prev_proto}', "
                            f"cannot resume under '{cur_proto}'."
                        )
                except ExperimentImmutableError:
                    raise
                except Exception:
                    pass

        self.logger = self._setup_logger()
        self.started_at = datetime.now(timezone.utc).isoformat()

        if not self.reviews_path.exists():
            self.reviews_path.write_text("source,target,reason,expert_edge\n", encoding="utf-8")

    def _setup_logger(self) -> logging.Logger:
        logger = logging.getLogger(f"kroma.exp.{self.experiment_id}")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        if not logger.handlers:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            fh = logging.FileHandler(self.log_path, encoding="utf-8", delay=True)
            fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
            logger.addHandler(fh)
        return logger

    def close(self) -> None:
        """Flush and close file handlers so Windows does not hold open file locks."""
        for handler in list(self.logger.handlers):
            try:
                handler.flush()
            except Exception:
                pass
            try:
                handler.close()
            except Exception:
                pass
            self.logger.removeHandler(handler)

    def save_config_snapshot(
        self,
        config_dict: Dict[str, Any],
        dataset_fingerprint: Dict[str, Any],
        provenance: Optional[Dict[str, Any]] = None,
    ) -> None:
        config_sha256 = hashlib.sha256(
            json.dumps(config_dict, sort_keys=True).encode("utf-8")
        ).hexdigest()
        payload = {
            "experiment_id": self.experiment_id,
            "started_at": self.started_at,
            "config_sha256": config_sha256,
            "config": config_dict,
            "dataset_fingerprint": dataset_fingerprint,
            "provenance": provenance or {},
        }
        self.snapshot_path.parent.mkdir(parents=True, exist_ok=True)
        self.snapshot_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def save_model_metadata(self, metadata: Any) -> None:
        self.model_meta_path.parent.mkdir(parents=True, exist_ok=True)
        self.model_meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    def save_split_manifest(self, manifest_dict: Dict[str, Any]) -> None:
        self.split_manifest_path.parent.mkdir(parents=True, exist_ok=True)
        self.split_manifest_path.write_text(json.dumps(manifest_dict, indent=2), encoding="utf-8")

    def log_event(self, event: str, **fields: Any) -> None:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "experiment_id": self.experiment_id,
            "event": event,
            **fields,
        }
        self.logger.info(json.dumps(record))

    def load_checkpoint(self) -> Tuple[Dict[Tuple[str, str], Dict[str, Any]], List[Dict[str, Any]]]:
        """Load already-evaluated pairs from checkpoint JSONL for exact resume."""
        seen: Dict[Tuple[str, str], Dict[str, Any]] = {}
        rows: List[Dict[str, Any]] = []
        if not self.checkpoint_path.exists():
            return seen, rows
        for line in self.checkpoint_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                key = (str(rec["source"]), str(rec["target"]))
                if key not in seen:
                    seen[key] = rec
                    rows.append(rec)
            except (json.JSONDecodeError, KeyError):
                continue
        return seen, rows

    def record_prediction(self, row: Dict[str, Any]) -> None:
        line = json.dumps(row) + "\n"
        self.checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        with self.checkpoint_path.open("a", encoding="utf-8") as ckpt:
            ckpt.write(line)
            ckpt.flush()
        self.predictions_path.parent.mkdir(parents=True, exist_ok=True)
        with self.predictions_path.open("a", encoding="utf-8") as pred:
            pred.write(line)
            pred.flush()

    def save_refinement_state(self, state: Dict[str, Any]) -> None:
        self.refinement_state_path.parent.mkdir(parents=True, exist_ok=True)
        self.refinement_state_path.write_text(json.dumps(state), encoding="utf-8")

    def load_refinement_state(self) -> Optional[Dict[str, Any]]:
        if not self.refinement_state_path.exists():
            return None
        try:
            return json.loads(self.refinement_state_path.read_text(encoding="utf-8"))
        except Exception:
            return None

    def save_final_alignment(self, alignment: Dict[str, Any]) -> None:
        self.final_alignment_path.parent.mkdir(parents=True, exist_ok=True)
        self.final_alignment_path.write_text(json.dumps(alignment, indent=2), encoding="utf-8")

    def record_expert_review(self, src: str, tgt: str, reason: str, edge: str = "") -> None:
        safe_reason = str(reason).replace('"', "'").replace("\n", " ")
        self.reviews_path.parent.mkdir(parents=True, exist_ok=True)
        with self.reviews_path.open("a", encoding="utf-8") as handle:
            handle.write(f'{src},{tgt},"{safe_reason}",{edge}\n')

    def save_metrics(self, metrics_dict: Dict[str, Any], provenance: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if self.metrics_path.exists():
            raise ExperimentImmutableError(
                f"Metrics file already exists at {self.metrics_path}; refusing to overwrite."
            )
        payload = {
            **metrics_dict,
            "started_at": self.started_at,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "provenance": provenance or {},
            "artifacts": {
                "predictions": str(self.predictions_path),
                "final_alignment": str(self.final_alignment_path),
                "metrics": str(self.metrics_path),
                "checkpoint": str(self.checkpoint_path),
                "refinement_state": str(self.refinement_state_path),
                "config_snapshot": str(self.snapshot_path),
                "model_metadata": str(self.model_meta_path),
                "split_manifest": str(self.split_manifest_path),
                "expert_reviews": str(self.reviews_path),
                "log": str(self.log_path),
            },
        }
        self.metrics_path.parent.mkdir(parents=True, exist_ok=True)
        self.metrics_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return payload
