"""Apple Silicon & MPS hardware checks."""

from __future__ import annotations

import platform

import pytest
import torch

from ethics_common.hardware import memory_snapshot, release_memory


@pytest.mark.hardware
def test_apple_silicon_and_mps_execution():
    assert platform.machine() == "arm64"
    assert torch.backends.mps.is_available()
    a = torch.randn(64, 64, device="mps", dtype=torch.float16)
    b = a @ a.T
    torch.mps.synchronize()
    assert torch.isfinite(b).all().item()
    snap = memory_snapshot()
    assert snap["process_rss_mb"] > 0
    assert "mps_current_allocated_mb" in snap
    del a, b
    release_memory()
