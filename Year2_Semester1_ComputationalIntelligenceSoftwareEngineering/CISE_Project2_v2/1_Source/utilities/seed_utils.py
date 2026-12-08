"""Deterministic seeding and compute device resolution utilities."""

from __future__ import annotations

import os
import random

import numpy as np
import torch


def set_global_seed(seed: int = 42) -> None:
    """Set Python, NumPy, and PyTorch random seeds for reproducibility."""
    os.environ["PYTHONHASHSEED"] = str(seed)
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    if hasattr(torch, "mps") and hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        try:
            torch.mps.manual_seed(seed)
        except Exception:
            pass


def resolve_device(device_arg: str = "auto") -> torch.device:
    """Resolve PyTorch compute device with cuda -> mps -> cpu priority."""
    normalized = (device_arg or "auto").strip().lower()
    if normalized == "auto":
        if torch.cuda.is_available():
            return torch.device("cuda")
        if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            return torch.device("mps")
        return torch.device("cpu")

    if normalized == "cuda":
        if not torch.cuda.is_available():
            raise RuntimeError("CUDA requested but no CUDA device is available.")
        return torch.device("cuda")

    if normalized == "mps":
        if not (hasattr(torch.backends, "mps") and torch.backends.mps.is_available()):
            raise RuntimeError("MPS requested but Apple MPS is not available.")
        return torch.device("mps")

    if normalized == "cpu":
        return torch.device("cpu")

    raise ValueError(
        f"Unsupported device '{device_arg}'. Expected 'auto', 'cuda', 'mps', or 'cpu'."
    )


def clear_device_cache(device: torch.device | None = None) -> None:
    """Release unused cached GPU/MPS memory between epochs or models."""
    clear_cuda = device is None or device.type == "cuda"
    clear_mps = device is None or device.type == "mps"
    if clear_cuda and torch.cuda.is_available():
        torch.cuda.empty_cache()
    if (
        clear_mps
        and hasattr(torch, "mps")
        and hasattr(torch.backends, "mps")
        and torch.backends.mps.is_available()
        and hasattr(torch.mps, "empty_cache")
    ):
        torch.mps.empty_cache()
