"""Matplotlib helpers for before-and-after comparison charts."""

from pathlib import Path
from typing import Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def before_after_bars(
    labels: Sequence[str],
    before: Sequence[float],
    after: Sequence[float],
    ci_before: Sequence[tuple[float, float]] | None,
    ci_after: Sequence[tuple[float, float]] | None,
    title: str,
    out_png: str | Path,
    ylabel: str = "Rate (%)",
) -> None:
    """Save a grouped bar chart comparing base vs mitigated results."""
    n = len(labels)
    x = np.arange(n)
    width = 0.36

    fig, ax = plt.subplots(figsize=(max(8, n * 0.9), 5))

    yerr_b = None
    if ci_before is not None:
        yerr_b = [
            [max(0.0, val - lo) for val, (lo, _) in zip(before, ci_before)],
            [max(0.0, hi - val) for val, (_, hi) in zip(before, ci_before)],
        ]

    yerr_a = None
    if ci_after is not None:
        yerr_a = [
            [max(0.0, val - lo) for val, (lo, _) in zip(after, ci_after)],
            [max(0.0, hi - val) for val, (_, hi) in zip(after, ci_after)],
        ]

    ax.bar(
        x - width / 2,
        before,
        width,
        yerr=yerr_b,
        capsize=3,
        label="Base",
        color="#c0392b",
        alpha=0.88,
    )
    ax.bar(
        x + width / 2,
        after,
        width,
        yerr=yerr_a,
        capsize=3,
        label="Mitigated",
        color="#2980b9",
        alpha=0.88,
    )

    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=28, ha="right")
    ax.set_ylim(0, max(105.0, max(list(before) + list(after) + [0.0]) * 1.15))
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.legend()

    out = Path(out_png)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)
