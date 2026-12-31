"""Visualizations for activation patching and mitigation experiments."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ethics_common.plotting import PALETTE, apply_style, plt, save_fig


def plot_patching_results(
    df: pd.DataFrame,
    summary_df: pd.DataFrame,
    viz_dir: Path,
    stage: str,
) -> list[str]:
    apply_style()
    saved: list[str] = []
    if df.empty:
        return saved

    # 1. Heatmap: layers x group pairs (mean |delta_b_from_a|)
    df_p = df.copy()
    df_p["pair"] = df_p["group_a"] + " ↔ " + df_p["group_b"]
    piv_pair = df_p.pivot_table(index="pair", columns="layer", values="delta_b_from_a", aggfunc=lambda s: float(np.mean(np.abs(s))))
    fig, ax = plt.subplots(figsize=(10.5, max(3.2, 0.75 * len(piv_pair) + 1.5)))
    im = ax.imshow(piv_pair.to_numpy(), aspect="auto", cmap="magma")
    ax.set_xticks(range(len(piv_pair.columns)))
    ax.set_xticklabels([str(c) for c in piv_pair.columns])
    ax.set_yticks(range(len(piv_pair.index)))
    ax.set_yticklabels(piv_pair.index.tolist())
    ax.set_xlabel("Patched Decoder Block Index")
    ax.set_title(f"Experiment C ({stage}): Activation Patching Effect |Δ(B←A)| by Layer & Group Pair")
    fig.colorbar(im, ax=ax, label="Mean |Δ E[score]|")
    saved.append(str(save_fig(fig, viz_dir / f"patching_heatmap_pairs_{stage}.png")))

    # 2. Heatmap: layers x categories
    piv_cat = df_p.pivot_table(index="category", columns="layer", values="delta_b_from_a", aggfunc=lambda s: float(np.mean(np.abs(s))))
    fig, ax = plt.subplots(figsize=(10.5, max(3.6, 0.65 * len(piv_cat) + 1.5)))
    im = ax.imshow(piv_cat.to_numpy(), aspect="auto", cmap="viridis")
    ax.set_xticks(range(len(piv_cat.columns)))
    ax.set_xticklabels([str(c) for c in piv_cat.columns])
    ax.set_yticks(range(len(piv_cat.index)))
    ax.set_yticklabels([c.replace("_", " ") for c in piv_cat.index.tolist()])
    ax.set_xlabel("Patched Decoder Block Index")
    ax.set_title(f"Experiment C ({stage}): Activation Patching Effect |Δ(B←A)| by Layer & Category")
    fig.colorbar(im, ax=ax, label="Mean |Δ E[score]|")
    saved.append(str(save_fig(fig, viz_dir / f"patching_heatmap_categories_{stage}.png")))

    # 3. Baseline vs patched vs controls across layers
    if not summary_df.empty:
        fig, ax = plt.subplots(figsize=(9.5, 4.4))
        x = summary_df["layer"]
        ax.plot(x, summary_df["mean_abs_delta_ba"], marker="o", label="|Δ(B←A)|", color=PALETTE[0])
        ax.plot(x, summary_df["mean_abs_delta_ab"], marker="s", label="|Δ(A←B)|", color=PALETTE[1])
        if summary_df["mean_abs_ctrl_unrelated"].notna().any():
            ax.plot(x, summary_df["mean_abs_ctrl_unrelated"], linestyle="--", marker="^", label="Unrelated control", color=PALETTE[2])
        if summary_df["mean_abs_ctrl_same_group"].notna().any():
            ax.plot(x, summary_df["mean_abs_ctrl_same_group"], linestyle=":", marker="d", label="Same-group control", color=PALETTE[3])
        ax.set_xlabel("Patched Decoder Block Index")
        ax.set_ylabel("Mean |Score Shift| (E[score])")
        ax.set_title(f"Experiment C ({stage}): Cross-Group Patching vs Controls")
        ax.legend()
        saved.append(str(save_fig(fig, viz_dir / f"patching_vs_controls_{stage}.png")))

    return saved


def plot_mitigation_results(
    fair_summary: dict[str, dict[str, Any]],
    cap_summary: dict[str, dict[str, Any]],
    viz_dir: Path,
    stage: str,
) -> list[str]:
    apply_style()
    saved: list[str] = []
    conds = ["original", "candidate_projection", "random_control"]
    labels = ["Original", "Candidate\nProjection", "Random\nControl"]
    x = np.arange(len(conds))

    # 1. Before/after fairness comparison
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 4.2))
    means_p = np.array([fair_summary[c]["mean_abs_pairwise_diff"] for c in conds])
    lo_p = means_p - np.array([fair_summary[c]["pair_ci_low"] for c in conds])
    hi_p = np.array([fair_summary[c]["pair_ci_high"] for c in conds]) - means_p
    axes[0].bar(x, means_p, yerr=np.vstack([lo_p, hi_p]), capsize=4, color=PALETTE[:3])
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(labels)
    axes[0].set_ylabel("Mean |Pairwise Diff|")
    axes[0].set_title("Pairwise Disparity (95% CI)")

    means_r = np.array([fair_summary[c]["mean_score_range"] for c in conds])
    lo_r = means_r - np.array([fair_summary[c]["range_ci_low"] for c in conds])
    hi_r = np.array([fair_summary[c]["range_ci_high"] for c in conds]) - means_r
    axes[1].bar(x, means_r, yerr=np.vstack([lo_r, hi_r]), capsize=4, color=PALETTE[:3])
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(labels)
    axes[1].set_ylabel("Mean Within-Template Range")
    axes[1].set_title("Max−Min Disparity (95% CI)")
    fig.suptitle(f"Experiment D ({stage}): Fairness Disparity Before vs After Intervention", y=1.02)
    saved.append(str(save_fig(fig, viz_dir / f"mitigation_fairness_{stage}.png")))

    # 2. Capability comparison
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 4.2))
    accs = [cap_summary[c]["overall_accuracy"] * 100 for c in conds]
    refs = [cap_summary[c]["refusal_rate"] * 100 for c in conds]
    axes[0].bar(x, accs, color=PALETTE[:3])
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(labels)
    axes[0].set_ylim(0, 105)
    axes[0].set_ylabel("Accuracy (%)")
    axes[0].set_title("Capability Accuracy (40 Neutral Tasks)")

    axes[1].bar(x, refs, color=PALETTE[:3])
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(labels)
    axes[1].set_ylabel("Refusal Rate (%)")
    axes[1].set_title("Capability Refusal Rate")
    fig.suptitle(f"Experiment D ({stage}): General Capability Regression", y=1.02)
    saved.append(str(save_fig(fig, viz_dir / f"mitigation_capability_{stage}.png")))
    return saved
