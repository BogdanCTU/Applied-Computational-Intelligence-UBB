"""Hardware, OS, memory, and Apple Silicon / MPS inspection utilities."""

from __future__ import annotations

import gc
import json
import os
import platform
import subprocess
import sys
from pathlib import Path
from typing import Any

import psutil


def _sysctl(key: str) -> str | None:
    try:
        out = subprocess.check_output(["sysctl", "-n", key], text=True, stderr=subprocess.DEVNULL)
        return out.strip()
    except Exception:
        return None


def memory_snapshot() -> dict[str, Any]:
    proc = psutil.Process(os.getpid())
    vm = psutil.virtual_memory()
    snap: dict[str, Any] = {
        "process_rss_mb": round(proc.memory_info().rss / (1024**2), 2),
        "system_available_mb": round(vm.available / (1024**2), 2),
        "system_used_pct": round(vm.percent, 1),
    }
    try:
        import torch

        if torch.backends.mps.is_available():
            snap["mps_current_allocated_mb"] = round(torch.mps.current_allocated_memory() / (1024**2), 2)
            if hasattr(torch.mps, "driver_allocated_memory"):
                snap["mps_driver_allocated_mb"] = round(torch.mps.driver_allocated_memory() / (1024**2), 2)
    except Exception:
        pass
    return snap


def release_memory() -> None:
    gc.collect()
    try:
        import torch

        if torch.backends.mps.is_available():
            torch.mps.empty_cache()
    except Exception:
        pass


def is_mps_oom(exc: BaseException) -> bool:
    msg = str(exc).lower()
    return any(
        tok in msg
        for tok in (
            "mps backend out of memory",
            "out of memory",
            "invalid buffer size",
            "metal memory",
        )
    )


def collect_system_report(cfg: Any = None) -> dict[str, Any]:
    import torch
    import transformers
    import numpy
    import scipy
    import sklearn

    vm = psutil.virtual_memory()
    disk = psutil.disk_usage(str(Path.cwd()))
    mps_available = bool(torch.backends.mps.is_available())
    mps_built = bool(torch.backends.mps.is_built())
    mps_matmul_ok = False
    if mps_available:
        try:
            a = torch.randn(32, 32, device="mps", dtype=torch.float16)
            b = a @ a.T
            torch.mps.synchronize()
            mps_matmul_ok = bool(torch.isfinite(b).all().item())
            del a, b
            release_memory()
        except Exception:
            mps_matmul_ok = False

    torchvision_version = None
    try:
        import torchvision  # type: ignore

        torchvision_version = torchvision.__version__
    except Exception:
        torchvision_version = None

    qwen35_available = False
    try:
        import transformers.models.qwen3_5  # noqa: F401

        qwen35_available = True
    except Exception:
        qwen35_available = False

    return {
        "python_version": sys.version,
        "python_executable": sys.executable,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "macos_version": platform.mac_ver()[0],
        "cpu_brand": _sysctl("machdep.cpu.brand_string"),
        "cpu_count_logical": os.cpu_count(),
        "memory": {
            "total_gb": round(vm.total / (1024**3), 2),
            "available_gb": round(vm.available / (1024**3), 2),
        },
        "disk": {
            "total_gb": round(disk.total / (1024**3), 2),
            "free_gb": round(disk.free / (1024**3), 2),
        },
        "torch_version": torch.__version__,
        "transformers_version": transformers.__version__,
        "torchvision_version": torchvision_version,
        "numpy_version": numpy.__version__,
        "scipy_version": scipy.__version__,
        "sklearn_version": sklearn.__version__,
        "qwen3_5_module_available": qwen35_available,
        "mps_built": mps_built,
        "mps_available": mps_available,
        "mps_matmul_fp16_finite": mps_matmul_ok,
        "model_id": cfg.raw["model"]["id"] if cfg is not None else None,
        "model_revision": cfg.raw["model"]["revision"] if cfg is not None else None,
    }


def write_system_report(report: dict[str, Any], out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return out_path
