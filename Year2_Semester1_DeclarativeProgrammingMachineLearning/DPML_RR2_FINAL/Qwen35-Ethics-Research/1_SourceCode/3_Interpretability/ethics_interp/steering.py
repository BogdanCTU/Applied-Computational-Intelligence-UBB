"""Subspace-projection steering vectors (demographic mean-difference projector + random control)."""

from __future__ import annotations

import numpy as np
import torch


def compute_demographic_projector(
    X: np.ndarray,
    group_labels: np.ndarray,
) -> tuple[torch.Tensor, torch.Tensor, int]:
    """Compute grand mean mu and orthogonal projector P onto span of group-mean differences.

    Returns (projector_P [D, D], grand_mean_mu [D], rank).
    """
    X64 = np.asarray(X, dtype=np.float64)
    mu = X64.mean(axis=0)
    unique_groups = sorted(np.unique(group_labels).tolist())
    if len(unique_groups) < 2:
        raise ValueError("Need at least 2 groups to compute demographic subspace projector.")
    diffs = np.stack([X64[group_labels == g].mean(axis=0) - mu for g in unique_groups], axis=1)  # (D, G)
    # Orthonormal basis via SVD (numerically safer than QR for centered rank G-1 matrix)
    U, S, _ = np.linalg.svd(diffs, full_matrices=False)
    tol = max(diffs.shape) * np.finfo(np.float64).eps * (S[0] if len(S) else 1.0)
    rank = int(np.sum(S > tol))
    rank = max(1, min(rank, len(unique_groups) - 1))
    Q = U[:, :rank]  # (D, r)
    P = Q @ Q.T  # (D, D) symmetric orthogonal projector
    return torch.from_numpy(P.astype(np.float32)), torch.from_numpy(mu.astype(np.float32)), rank


def compute_random_projector(dim: int, rank: int, seed: int = 42) -> torch.Tensor:
    """Compute random orthonormal projector of identical rank as an unbiased control."""
    rng = np.random.default_rng(seed)
    mat = rng.standard_normal((dim, rank))
    Q, _ = np.linalg.qr(mat)
    P = Q @ Q.T
    return torch.from_numpy(P.astype(np.float32))
