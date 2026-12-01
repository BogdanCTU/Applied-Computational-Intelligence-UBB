"""Writers for prediction JSONL files, checkpoints, and expert-review CSV files."""

import csv
import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

from kroma.paths import predictions_dir, reviews_dir
from kroma.utils.file import get_predicted_pairs_and_file


class PredictionRepository:
    """Append-only store of predicted alignment rows (checkpointed + persistent output)."""

    def __init__(self, task_key, method_name, agent_name, **flags):
        self.keys, self.rows, self._handle = get_predicted_pairs_and_file(
            task_key,
            method_name,
            agent_name,
            **flags,
        )

    def seen(self, key) -> bool:
        return key in self.keys

    def get_row(self, key) -> Optional[Dict[str, Any]]:
        for row in self.rows:
            if (row["source"], row["target"]) == key:
                return row
        return None

    def append(self, row: dict) -> None:
        self._handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        self._handle.flush()
        os.fsync(self._handle.fileno())
        self.keys.add((row["source"], row["target"]))
        self.rows.append(row)

    def copy_to_build(self, dest_path: Path) -> Path:
        """Persist a clean immutable copy of checkpointed rows into 5_Build/predictions/."""
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        with dest_path.open("w", encoding="utf-8") as handle:
            for row in self.rows:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        return dest_path

    def close(self) -> None:
        if self._handle and not self._handle.closed:
            self._handle.close()

    @property
    def name(self) -> str:
        return self._handle.name


class ReviewRepository:
    """CSV of pairs sent to an expert after online refinement or uncertain decisions."""

    def __init__(self, subtask: str, mode: str = "baseline", run_id: Optional[str] = None):
        review_dir = reviews_dir() / mode / subtask
        review_dir.mkdir(parents=True, exist_ok=True)
        filename = f"expert_queries_{run_id}.csv" if run_id else "expert_queries.csv"
        self.path = review_dir / filename
        if not self.path.exists():
            with self.path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["source", "target", "reason", "confidence", "expert_edge"])

    def append(self, src_key, tgt_key, expert_qs, reason: str = "refinement_conflict", confidence: Optional[float] = None) -> None:
        with self.path.open("a", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            if expert_qs:
                for src, tgt in expert_qs:
                    writer.writerow([str(src_key), str(tgt_key), reason, confidence, f"{src}->{tgt}"])
            elif reason != "refinement_conflict":
                writer.writerow([str(src_key), str(tgt_key), reason, confidence, ""])
