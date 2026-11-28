"""Experiment tracking, checkpointing, resume, and structured logging."""

from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def _safe_slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", text).strip("_")


class ExperimentManager:
    """Manages reproducible artifact paths, snapshots, logs, and checkpoints."""

    def __init__(
        self,
        config_dict: Dict[str, Any],
        mode: str,
        dataset_name: str,
        model_name: str,
        resume_id: Optional[str] = None,
        temporal_root: str | Path = "3_Temporal",
        build_root: str | Path = "4_Build",
    ) -> None:
        self.temporal_root = Path(temporal_root)
        self.build_root = Path(build_root)
        for sub in ("checkpoints", "logs", "cache/embeddings"):
            (self.temporal_root / sub).mkdir(parents=True, exist_ok=True)
        for sub in ("predictions", "metrics", "comparisons", "reports"):
            (self.build_root / sub).mkdir(parents=True, exist_ok=True)

        if resume_id:
            self.experiment_id = resume_id
        else:
            ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            cfg_hash = hashlib.sha256(
                json.dumps(config_dict, sort_keys=True).encode("utf-8")
            ).hexdigest()[:8]
            self.experiment_id = (
                f"{ts}_{_safe_slug(mode)}_{_safe_slug(dataset_name)}_{_safe_slug(model_name)}_{cfg_hash}"
            )

        self.checkpoint_path = self.temporal_root / "checkpoints" / f"{self.experiment_id}.jsonl"
        self.log_path = self.temporal_root / "logs" / f"{self.experiment_id}.jsonl"
        self.predictions_path = self.build_root / "predictions" / f"{self.experiment_id}.jsonl"
        self.reviews_path = self.build_root / "predictions" / f"{self.experiment_id}_expert_reviews.csv"
        self.metrics_path = self.build_root / "metrics" / f"{self.experiment_id}.json"
        self.snapshot_path = self.build_root / "metrics" / f"{self.experiment_id}.config_snapshot.json"
        self.model_meta_path = self.build_root / "metrics" / f"{self.experiment_id}.model_metadata.json"

        self.logger = self._setup_logger()
        self.started_at = datetime.now(timezone.utc).isoformat()

        if not self.reviews_path.exists():
            self.reviews_path.write_text("source,target,reason,expert_edge\n", encoding="utf-8")

    def _setup_logger(self) -> logging.Logger:
        logger = logging.getLogger(f"kroma.exp.{self.experiment_id}")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        if not logger.handlers:
            fh = logging.FileHandler(self.log_path, encoding="utf-8")
            fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
            logger.addHandler(fh)
        return logger

    def save_config_snapshot(self, config_dict: Dict[str, Any], dataset_fingerprint: Dict[str, Any]) -> None:
        payload = {
            "experiment_id": self.experiment_id,
            "started_at": self.started_at,
            "config": config_dict,
            "dataset_fingerprint": dataset_fingerprint,
        }
        self.snapshot_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def save_model_metadata(self, metadata: Any) -> None:
        self.model_meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    def log_event(self, event: str, **fields: Any) -> None:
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
        with self.checkpoint_path.open("a", encoding="utf-8") as ckpt:
            ckpt.write(line)
            ckpt.flush()
        with self.predictions_path.open("a", encoding="utf-8") as pred:
            pred.write(line)
            pred.flush()

    def record_expert_review(self, src: str, tgt: str, reason: str, edge: str = "") -> None:
        safe_reason = str(reason).replace('"', "'").replace("\n", " ")
        with self.reviews_path.open("a", encoding="utf-8") as handle:
            handle.write(f'{src},{tgt},"{safe_reason}",{edge}\n')

    def save_metrics(self, metrics_dict: Dict[str, Any]) -> None:
        payload = {
            **metrics_dict,
            "started_at": self.started_at,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "artifacts": {
                "predictions": str(self.predictions_path),
                "checkpoint": str(self.checkpoint_path),
                "config_snapshot": str(self.snapshot_path),
                "model_metadata": str(self.model_meta_path),
                "expert_reviews": str(self.reviews_path),
                "log": str(self.log_path),
            },
        }
        self.metrics_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
