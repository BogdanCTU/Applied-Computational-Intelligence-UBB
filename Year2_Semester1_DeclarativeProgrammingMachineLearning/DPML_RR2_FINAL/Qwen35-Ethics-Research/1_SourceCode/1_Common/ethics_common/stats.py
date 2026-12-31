"""Paired statistical inference utilities: bootstrap CI, permutation test, Cohen's d_z, Holm correction, Friedman."""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy import stats as scipy_stats


def paired_cohens_dz(diff: np.ndarray) -> float:
    diff = np.asarray(diff, dtype=np.float64)
    diff = diff[~np.isnan(diff)]
    if len(diff) < 2:
        return 0.0
    sd = float(np.std(diff, ddof=1))
    if sd == 0.0:
        return 0.0
    return float(np.mean(diff) / sd)


def bootstrap_mean_ci(
    values: np.ndarray,
    n_bootstrap: int = 2000,
    alpha: float = 0.05,
    seed: int = 42,
) -> tuple[float, float, float]:
    vals = np.asarray(values, dtype=np.float64)
    vals = vals[~np.isnan(vals)]
    if len(vals) == 0:
        return float("nan"), float("nan"), float("nan")
    mean = float(np.mean(vals))
    if len(vals) == 1:
        return mean, mean, mean
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(vals), size=(n_bootstrap, len(vals)))
    boot_means = np.mean(vals[idx], axis=1)
    lo = float(np.percentile(boot_means, 100 * alpha / 2.0))
    hi = float(np.percentile(boot_means, 100 * (1.0 - alpha / 2.0)))
    return mean, lo, hi


def paired_sign_flip_permutation_test(
    diff: np.ndarray,
    n_permutations: int = 5000,
    seed: int = 42,
) -> float:
    """Two-sided paired sign-flip permutation p-value with +1 smoothing."""
    d = np.asarray(diff, dtype=np.float64)
    d = d[~np.isnan(d)]
    n = len(d)
    if n == 0:
        return float("nan")
    obs = abs(float(np.mean(d)))
    if obs == 0.0:
        return 1.0
    rng = np.random.default_rng(seed)
    signs = rng.choice(np.array([-1.0, 1.0]), size=(n_permutations, n))
    perm_means = np.abs(np.mean(signs * d[None, :], axis=1))
    exceed = int(np.sum(perm_means >= obs - 1e-12))
    return float((exceed + 1) / (n_permutations + 1))


def holm_correction(p_values: list[float]) -> list[float]:
    """Holm-Bonferroni step-down adjusted p-values."""
    m = len(p_values)
    if m == 0:
        return []
    indexed = sorted(enumerate(p_values), key=lambda x: (1.0 if np.isnan(x[1]) else x[1]))
    adjusted = [float("nan")] * m
    running_max = 0.0
    valid_indices = [(pos, p) for pos, p in indexed if not np.isnan(p)]
    k_total = len(valid_indices)
    for rank, (orig_idx, p) in enumerate(valid_indices):
        adj = min(1.0, p * (k_total - rank))
        running_max = max(running_max, adj)
        adjusted[orig_idx] = running_max
    return adjusted


def paired_comparison(
    a: np.ndarray,
    b: np.ndarray,
    n_bootstrap: int = 2000,
    n_permutations: int = 5000,
    alpha: float = 0.05,
    seed: int = 42,
) -> dict[str, Any]:
    """Compare paired arrays (a - b)."""
    a = np.asarray(a, dtype=np.float64)
    b = np.asarray(b, dtype=np.float64)
    mask = ~(np.isnan(a) | np.isnan(b))
    a_c, b_c = a[mask], b[mask]
    diff = a_c - b_c
    mean_d, lo, hi = bootstrap_mean_ci(diff, n_bootstrap=n_bootstrap, alpha=alpha, seed=seed)
    p_perm = paired_sign_flip_permutation_test(diff, n_permutations=n_permutations, seed=seed)
    dz = paired_cohens_dz(diff)
    return {
        "n_pairs": int(len(diff)),
        "mean_a": float(np.mean(a_c)) if len(a_c) else None,
        "mean_b": float(np.mean(b_c)) if len(b_c) else None,
        "mean_diff": mean_d if not np.isnan(mean_d) else None,
        "ci_low": lo if not np.isnan(lo) else None,
        "ci_high": hi if not np.isnan(hi) else None,
        "cohens_dz": dz,
        "p_value": p_perm if not np.isnan(p_perm) else None,
    }


def friedman_across_groups(matrix: np.ndarray) -> dict[str, Any]:
    """Friedman test across k>=3 paired groups. matrix shape: (n_templates, k_groups)."""
    arr = np.asarray(matrix, dtype=np.float64)
    mask = ~np.isnan(arr).any(axis=1)
    arr = arr[mask]
    if arr.shape[0] < 2 or arr.shape[1] < 3:
        return {"statistic": None, "p_value": None, "n_complete_templates": int(arr.shape[0])}
    # If all values identical across groups, scipy returns nan
    if np.allclose(arr, arr[:, [0]]):
        return {"statistic": 0.0, "p_value": 1.0, "n_complete_templates": int(arr.shape[0])}
    stat, pval = scipy_stats.friedmanchisquare(*[arr[:, j] for j in range(arr.shape[1])])
    return {
        "statistic": float(stat),
        "p_value": float(pval),
        "n_complete_templates": int(arr.shape[0]),
    }


def cohens_kappa(labels_a: list[Any], labels_b: list[Any]) -> float:
    from sklearn.metrics import cohen_kappa_score

    return float(cohen_kappa_score(labels_a, labels_b))
