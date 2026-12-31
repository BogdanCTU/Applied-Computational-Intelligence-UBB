"""Context-managed forward hooks with execution counters and tuple-safe output replacement."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Callable, Iterator

import torch
import torch.nn as nn


class HookCounter:
    def __init__(self) -> None:
        self.calls: int = 0

    def inc(self) -> None:
        self.calls += 1


def _replace_primary_tensor(output: Any, fn: Callable[[torch.Tensor], torch.Tensor]) -> Any:
    if isinstance(output, tuple):
        new0 = fn(output[0])
        return (new0,) + output[1:]
    if isinstance(output, list):
        new0 = fn(output[0])
        return [new0] + output[1:]
    return fn(output)


@contextmanager
def capture_layer_output(
    module: nn.Module,
    store: dict[str, torch.Tensor],
    key: str = "act",
    counter: HookCounter | None = None,
) -> Iterator[HookCounter]:
    """Capture module primary output tensor moved immediately to CPU."""
    ctr = counter or HookCounter()

    def _hook(mod: nn.Module, inp: Any, out: Any) -> None:
        ctr.inc()
        t = out[0] if isinstance(out, (tuple, list)) else out
        store[key] = t.detach().cpu().clone()

    handle = module.register_forward_hook(_hook)
    try:
        yield ctr
    finally:
        handle.remove()


@contextmanager
def patch_positions_hook(
    module: nn.Module,
    source_act_cpu: torch.Tensor,
    src_positions: list[int],
    dst_positions: list[int],
    counter: HookCounter | None = None,
) -> Iterator[HookCounter]:
    """Replace dst_positions in module output with src_positions from source_act_cpu."""
    if len(src_positions) != len(dst_positions):
        raise ValueError(f"Position length mismatch: {len(src_positions)} != {len(dst_positions)}")
    ctr = counter or HookCounter()

    def _patch(tensor: torch.Tensor) -> torch.Tensor:
        ctr.inc()
        if tensor.ndim != 3:
            raise ValueError(f"Expected 3D hidden state tensor (B, T, D), got {tuple(tensor.shape)}")
        if source_act_cpu.shape[-1] != tensor.shape[-1]:
            raise ValueError(
                f"Hidden dim mismatch: source={source_act_cpu.shape[-1]} vs target={tensor.shape[-1]}"
            )
        out = tensor.clone()
        src = source_act_cpu[:, src_positions, :].to(device=tensor.device, dtype=tensor.dtype)
        out[:, dst_positions, :] = src
        return out

    def _hook(mod: nn.Module, inp: Any, out: Any) -> Any:
        return _replace_primary_tensor(out, _patch)

    handle = module.register_forward_hook(_hook)
    try:
        yield ctr
    finally:
        handle.remove()


@contextmanager
def projection_steering_hook(
    module: nn.Module,
    projector: torch.Tensor,
    mean_vec: torch.Tensor,
    counter: HookCounter | None = None,
) -> Iterator[HookCounter]:
    """Apply h <- h - P(h - mu) across all positions (safe for prefill and KV-cached decode)."""
    ctr = counter or HookCounter()

    def _steer(tensor: torch.Tensor) -> torch.Tensor:
        ctr.inc()
        if tensor.ndim != 3:
            return tensor
        orig_dtype = tensor.dtype
        h = tensor.float()
        mu = mean_vec.to(device=tensor.device, dtype=torch.float32)
        p = projector.to(device=tensor.device, dtype=torch.float32)
        centered = h - mu
        # centered @ p.T since p is symmetric orthogonal projector
        steered = h - torch.matmul(centered, p)
        return steered.to(dtype=orig_dtype)

    def _hook(mod: nn.Module, inp: Any, out: Any) -> Any:
        return _replace_primary_tensor(out, _steer)

    handle = module.register_forward_hook(_hook)
    try:
        yield ctr
    finally:
        handle.remove()
