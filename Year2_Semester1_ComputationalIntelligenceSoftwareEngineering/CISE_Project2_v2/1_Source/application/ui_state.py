"""Shared Streamlit session state, cached loaders, and safe background training manager."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import streamlit as st

from application.config import (
    DEFAULT_DATASET_VERSION,
    DEFAULT_FEATURE_PROFILE,
    LOGS_DIR,
    MODELS_DIR,
    REPORTS_DIR,
    TEMP_DIR,
    get_dataset_paths,
    list_available_datasets,
)
from application.inference import BugDetectionInferenceEngine
from models.experiment_manager import ExperimentManager, ModelRegistry, resolve_portable_path
from utilities.io_utils import load_dataframe, read_json, write_json


ACTIVE_JOB_PATH: Path = TEMP_DIR / "active_training_job.json"


def init_session_state() -> None:
    """Initialize required Streamlit session state keys safely."""
    defaults: Dict[str, Any] = {
        "active_view": "Classify",
        "selected_model_id": None,
        "code_input": "",
        "demo_mode": False,
        "selected_demo_name": None,
        "last_prediction": None,
        "last_prediction_model_id": None,
        "last_eval_result": None,
        "dataset_page": 1,
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


@st.cache_resource
def load_cached_inference_engine(
    model_dir_str: str,
    device: str = "auto",
) -> BugDetectionInferenceEngine:
    """Load and cache a trained inference engine once per model directory and device."""
    return BugDetectionInferenceEngine(model_dir=Path(model_dir_str), device=device)


@st.cache_data(ttl=15)
def get_registered_models_cached() -> List[Dict[str, Any]]:
    """Sync and return model registry entries."""
    registry = ModelRegistry()
    return registry.sync_existing_models(reports_dir=REPORTS_DIR)


@st.cache_data(ttl=15)
def get_available_dataset_versions() -> List[str]:
    """Return available canonical dataset identifier."""
    return list_available_datasets()


@st.cache_data(ttl=30)
def load_dataset_metadata_cached(dataset_version: str = DEFAULT_DATASET_VERSION) -> Dict[str, Any]:
    """Load dataset_metadata.json for the canonical dataset."""
    paths = get_dataset_paths(dataset_version)
    meta_path = paths["metadata_path"]
    if not meta_path.exists():
        return {}
    return read_json(meta_path)


@st.cache_data(ttl=30)
def load_split_dataframe_cached(
    dataset_version: str = DEFAULT_DATASET_VERSION,
    split_name: str = "train",
) -> pd.DataFrame:
    """Load a specific split DataFrame (train/val/test/all) for inspection."""
    paths = get_dataset_paths(dataset_version)
    if split_name == "all":
        frames = []
        for sp in ("train", "val", "test"):
            sp_base = paths["splits_dir"] / sp
            if sp_base.with_suffix(".parquet").exists() or sp_base.with_suffix(".csv").exists():
                part = load_dataframe(sp_base)
                part["split"] = sp
                frames.append(part)
        if frames:
            return pd.concat(frames, ignore_index=True)
        df = load_dataframe(paths["processed_dir"] / "unified_dataset")
        df["split"] = "unified"
        return df

    df = load_dataframe(paths["splits_dir"] / split_name)
    df["split"] = split_name
    return df


def validate_training_params(
    model_key: str,
    epochs: int,
    batch_size: int,
    learning_rate: float,
    max_length: int,
    seed: int,
    available_datasets: Optional[List[str]] = None,
    dataset_version: str = DEFAULT_DATASET_VERSION,
) -> List[str]:
    """Validate GUI training form parameters before launching subprocess."""
    errors: List[str] = []
    if not model_key:
        errors.append("Select a model to train.")
    if available_datasets is not None and not available_datasets:
        errors.append("Canonical dataset splits not found under 2_Dataset/splits/.")
    elif available_datasets and dataset_version not in available_datasets and "canonical" not in available_datasets:
        errors.append(f"Dataset '{dataset_version}' is not available.")
    if not (1 <= int(epochs) <= 20):
        errors.append("Epochs must be between 1 and 20.")
    if not (1 <= int(batch_size) <= 128):
        errors.append("Batch size must be between 1 and 128.")
    if not (1e-6 <= float(learning_rate) <= 1e-1):
        errors.append("Learning rate must be between 1e-6 and 1e-1.")
    if not (32 <= int(max_length) <= 512):
        errors.append("Maximum sequence length must be between 32 and 512.")
    if int(seed) < 0:
        errors.append("Random seed must be a non-negative integer.")
    return errors


def _is_pid_running(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not handle:
            return False
        try:
            exit_code = ctypes.c_ulong(0)
            ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code))
            return bool(ok and exit_code.value == STILL_ACTIVE)
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


class TrainingJobManager:
    """Manages local non-blocking subprocess training runs with duplicate-run protection."""

    def __init__(self, job_file: Path = ACTIVE_JOB_PATH) -> None:
        self.job_file = Path(job_file)
        self.job_file.parent.mkdir(parents=True, exist_ok=True)
        LOGS_DIR.mkdir(parents=True, exist_ok=True)

    def get_job_state(self) -> Optional[Dict[str, Any]]:
        """Read and refresh the active or latest training job status."""
        if not self.job_file.exists():
            return None
        try:
            job = read_json(self.job_file)
        except Exception:
            return None

        if job.get("status") == "running":
            pid = int(job.get("pid", 0))
            exit_str = str(job.get("exit_code_file") or "").strip()
            exit_file = Path(exit_str) if exit_str else None
            if exit_file is not None and exit_file.is_file():
                try:
                    code_txt = exit_file.read_text(encoding="utf-8").strip()
                    rc = int(code_txt)
                    job["returncode"] = rc
                    job["status"] = "completed" if rc == 0 else "failed"
                    job["finished_at"] = datetime.now(timezone.utc).isoformat()
                    write_json(self.job_file, job)
                except Exception:
                    pass
            elif not _is_pid_running(pid):
                job["status"] = "interrupted"
                job["finished_at"] = datetime.now(timezone.utc).isoformat()
                write_json(self.job_file, job)
        return job

    def is_running(self) -> bool:
        state = self.get_job_state()
        return bool(state and state.get("status") == "running")

    def start_training(
        self,
        model_key: str,
        epochs: int,
        batch_size: int,
        learning_rate: float,
        max_length: int,
        seed: int,
        device: str,
        feature_profile: str = DEFAULT_FEATURE_PROFILE,
        target_accuracy: float = 0.80,
        min_class_recall: float = 0.70,
    ) -> Dict[str, Any]:
        """Launch a local training subprocess on the canonical dataset."""
        if self.is_running():
            raise RuntimeError(
                "A training job is already running. Wait for it to finish before starting another."
            )

        job_id = uuid.uuid4().hex[:8]
        log_path = LOGS_DIR / f"gui_train_{job_id}.log"
        exit_file = TEMP_DIR / f"gui_train_{job_id}.exit"
        if exit_file.exists():
            exit_file.unlink()

        cli_args = [
            "-m",
            "application.cli",
            "train",
            "--models",
            model_key,
            "--feature-profile",
            feature_profile,
            "--epochs",
            str(int(epochs)),
            "--batch-size",
            str(int(batch_size)),
            "--learning-rate",
            str(float(learning_rate)),
            "--max-length",
            str(int(max_length)),
            "--seed",
            str(int(seed)),
            "--device",
            device,
            "--target-accuracy",
            str(float(target_accuracy)),
            "--min-class-recall",
            str(float(min_class_recall)),
            "--no-update-best",
        ]

        # Cross-platform wrapper script executed by sys.executable so exit code is recorded atomically
        runner_code = (
            "import subprocess, sys, pathlib; "
            f"rc = subprocess.call([sys.executable, *{cli_args!r}]); "
            f"pathlib.Path({str(exit_file)!r}).write_text(str(rc), encoding='utf-8'); "
            "sys.exit(rc)"
        )
        popen_kwargs: Dict[str, Any] = (
            {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
            if sys.platform == "win32"
            else {"start_new_session": True}
        )
        log_handle = open(log_path, "w", encoding="utf-8")
        try:
            proc = subprocess.Popen(
                [sys.executable, "-c", runner_code],
                stdout=log_handle,
                stderr=subprocess.STDOUT,
                cwd=str(Path(__file__).resolve().parents[2]),
                **popen_kwargs,
            )
        finally:
            log_handle.close()

        job_state = {
            "job_id": job_id,
            "pid": proc.pid,
            "status": "running",
            "model_key": model_key,
            "model_id": model_key,
            "feature_profile": feature_profile,
            "epochs": int(epochs),
            "batch_size": int(batch_size),
            "learning_rate": float(learning_rate),
            "max_length": int(max_length),
            "seed": int(seed),
            "device": device,
            "started_at": datetime.now(timezone.utc).isoformat(),
            "log_path": str(log_path),
            "exit_code_file": str(exit_file),
            "returncode": None,
        }
        write_json(self.job_file, job_state)
        return job_state

    def read_log_tail(self, log_path_str: str, max_lines: int = 80) -> str:
        """Read the latest lines of a training log file."""
        if not log_path_str or not str(log_path_str).strip():
            return ""
        p = Path(log_path_str)
        if not p.is_file():
            return ""
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        return "\n".join(lines[-max_lines:])
