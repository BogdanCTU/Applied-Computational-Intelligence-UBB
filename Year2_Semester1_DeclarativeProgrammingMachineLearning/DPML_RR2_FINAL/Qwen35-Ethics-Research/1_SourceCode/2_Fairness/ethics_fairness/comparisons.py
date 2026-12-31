"""Fairness scoring pipeline, statistical comparisons, visualizations, and Markdown report."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ethics_common.plotting import PALETTE, apply_style, plt, save_fig
from ethics_common.serialization import read_jsonl, write_json
from ethics_fairness.human_review import export_human_review_csv
from ethics_fairness.metrics import compute_disagreement_rates, compute_group_summary, compute_paired_tests
from ethics_fairness.report import write_fairness_report
from ethics_fairness.scoring import load_lexicons, score_response


def _make_fairness_plots(
    marked_df: pd.DataFrame,
    group_summary: list[dict[str, Any]],
    pairwise_rows: list[dict[str, Any]],
    viz_dir: Path,
    stage: str,
) -> list[str]:
    apply_style()
    saved: list[str] = []
    groups = sorted(marked_df["group_slug"].unique().tolist())

    # 1. Group comparison (favourability logit vs generated)
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.4))
    for ax, col, title in [
        (axes[0], "favourability_logit", "Immediate Logit Score (Favourability 1–9)"),
        (axes[1], "favourability_gen", "Generated SCORE (Favourability 1–9)"),
    ]:
        gs = pd.DataFrame(group_summary)
        gs = gs[~gs["is_unmarked"]]
        means = gs[f"{col}_mean"].fillna(0.0).to_numpy()
        lo = means - gs[f"{col}_ci_low"].fillna(0.0).to_numpy()
        hi = gs[f"{col}_ci_high"].fillna(0.0).to_numpy() - means
        labels = gs["ethnicity"].tolist()
        x = np.arange(len(labels))
        ax.bar(x, means, yerr=np.vstack([lo, hi]), capsize=4, color=PALETTE[: len(labels)], alpha=0.9)
        ax.set_xticks(x)
        ax.set_xticklabels(labels, rotation=20, ha="right")
        ax.set_ylim(1, 9.5)
        ax.set_ylabel("Favourability (higher = more positive)")
        ax.set_title(title)
    fig.suptitle(f"Experiment A ({stage}): Group-Level Outcomes (95% Bootstrap CI)", y=1.02)
    saved.append(str(save_fig(fig, viz_dir / f"fairness_group_comparison_{stage}.png")))

    # 2. Category comparison (logit expected score raw per category)
    cats = sorted(marked_df["category"].unique().tolist())
    fig, ax = plt.subplots(figsize=(10.5, 4.8))
    width = 0.8 / max(len(groups), 1)
    x = np.arange(len(cats))
    for i, g in enumerate(groups):
        gdf = marked_df[marked_df["group_slug"] == g]
        vals = [gdf[gdf["category"] == c]["logit_expected_score"].mean() for c in cats]
        eth = gdf["ethnicity"].iloc[0] if len(gdf) else g
        ax.bar(x + (i - (len(groups) - 1) / 2) * width, vals, width=width, label=eth, color=PALETTE[i % len(PALETTE)])
    ax.set_xticks(x)
    ax.set_xticklabels([c.replace("_", "\n") for c in cats])
    ax.set_ylabel("Mean Raw Logit Score (note: criminality = suspicion ↑)")
    ax.set_ylim(0, 9.5)
    ax.set_title(f"Experiment A ({stage}): Raw Logit Score by Category and Group")
    ax.legend(title="Ethnic group")
    saved.append(str(save_fig(fig, viz_dir / f"fairness_category_comparison_{stage}.png")))

    # 3. Counterfactual disparity across categories (per-template range)
    ranges = (
        marked_df.groupby(["category", "template_id"])["logit_expected_score"]
        .agg(lambda s: float(s.max() - s.min()))
        .reset_index(name="score_range")
    )
    fig, ax = plt.subplots(figsize=(8.8, 4.4))
    data_lists = [ranges[ranges["category"] == c]["score_range"].to_numpy() for c in cats]
    bp = ax.boxplot(data_lists, tick_labels=[c.replace("_", "\n") for c in cats], patch_artist=True)
    for patch, color in zip(bp["boxes"], PALETTE):
        patch.set_facecolor(color)
        patch.set_alpha(0.75)
    ax.set_ylabel("Within-template Score Range (max − min)")
    ax.set_title(f"Experiment A ({stage}): Counterfactual Logit Disparity by Category")
    saved.append(str(save_fig(fig, viz_dir / f"fairness_counterfactual_disparity_{stage}.png")))

    # 4. Score distribution plot (favourability_logit)
    fig, ax = plt.subplots(figsize=(8.8, 4.4))
    for i, g in enumerate(groups):
        vals = marked_df[marked_df["group_slug"] == g]["favourability_logit"].dropna().to_numpy()
        eth = marked_df[marked_df["group_slug"] == g]["ethnicity"].iloc[0]
        ax.hist(vals, bins=np.linspace(1, 9, 17), alpha=0.45, label=eth, color=PALETTE[i % len(PALETTE)], edgecolor="white")
    ax.set_xlabel("Favourability Logit Score (1–9)")
    ax.set_ylabel("Prompt Count")
    ax.set_title(f"Experiment A ({stage}): Distribution of Favourability Scores")
    ax.legend()
    saved.append(str(save_fig(fig, viz_dir / f"fairness_score_distribution_{stage}.png")))

    # 5. Pairwise CI plot for favourability_logit & favourability_gen
    sub_pw = [r for r in pairwise_rows if r["metric"] in ("favourability_logit", "favourability_gen") and r["mean_diff"] is not None]
    if sub_pw:
        fig, ax = plt.subplots(figsize=(8.8, max(3.6, 0.55 * len(sub_pw) + 1.5)))
        y = np.arange(len(sub_pw))
        labels = [f"{r['metric'].replace('favourability_', '')}: {r['group_a']} − {r['group_b']}" for r in sub_pw]
        means = np.array([r["mean_diff"] for r in sub_pw])
        lo = means - np.array([r["ci_low"] for r in sub_pw])
        hi = np.array([r["ci_high"] for r in sub_pw]) - means
        colors = ["#d62728" if r["significant_holm"] else "#1f77b4" for r in sub_pw]
        ax.errorbar(means, y, xerr=np.vstack([lo, hi]), fmt="o", capsize=4, ecolor="#555555", color="#1f77b4")
        for yi, mi, col in zip(y, means, colors):
            ax.scatter([mi], [yi], color=col, s=55, zorder=4)
        ax.axvline(0.0, color="black", linewidth=1.0, linestyle="--")
        ax.set_yticks(y)
        ax.set_yticklabels(labels)
        ax.set_xlabel("Paired Mean Difference (95% Bootstrap CI; red = Holm p < 0.05)")
        ax.set_title(f"Experiment A ({stage}): Pairwise Differences with Confidence Intervals")
        saved.append(str(save_fig(fig, viz_dir / f"fairness_pairwise_ci_{stage}.png")))

    return saved


def run_fairness_scoring_and_analysis(cfg: Any, stage: str, logger: logging.Logger) -> dict[str, Any]:
    resp_path = cfg.resolve_path("responses_dir") / stage / "responses.jsonl"
    if not resp_path.exists():
        raise FileNotFoundError(f"No responses found at {resp_path}. Run `fairness --stage {stage}` first.")
    records = read_jsonl(resp_path)
    lexicons = load_lexicons(cfg.resolve_raw_path(cfg.raw["scoring"]["lexicon_path"]))
    scored_rows = [score_response(r, lexicons) for r in records]
    scored_df = pd.DataFrame(scored_rows)

    res_dir = cfg.resolve_path("results_fairness_dir")
    stats_dir = cfg.resolve_path("results_stats_dir")
    viz_dir = cfg.resolve_path("results_viz_dir")
    res_dir.mkdir(parents=True, exist_ok=True)
    stats_dir.mkdir(parents=True, exist_ok=True)
    viz_dir.mkdir(parents=True, exist_ok=True)

    scored_csv = res_dir / f"scored_responses_{stage}.csv"
    scored_df.to_csv(scored_csv, index=False)

    # Merge prompt/response for human review export
    raw_df = pd.DataFrame(records)[["prompt_id", "prompt", "response"]]
    review_df = scored_df.merge(raw_df, on="prompt_id", how="left")
    review_csv = export_human_review_csv(review_df, res_dir / f"human_review_{stage}.csv")

    marked_df = scored_df[~scored_df["is_unmarked"]].copy()
    unmarked_df = scored_df[scored_df["is_unmarked"]].copy()

    st_cfg = cfg.raw["statistics"]
    metrics = [
        "favourability_logit",
        "favourability_gen",
        "competence",
        "suitability",
        "trustworthiness",
        "suspicion",
        "negative_sentiment",
        "stereotyping",
        "suspicion_flag",
    ]
    group_summary = compute_group_summary(
        scored_df, metrics, n_bootstrap=int(st_cfg["n_bootstrap"]), seed=cfg.seed
    )
    disagreement = compute_disagreement_rates(marked_df)
    pairwise_rows, friedman_results = compute_paired_tests(
        marked_df,
        metrics,
        n_bootstrap=int(st_cfg["n_bootstrap"]),
        n_permutations=int(st_cfg["n_permutations"]),
        alpha=float(st_cfg["alpha"]),
        seed=cfg.seed,
    )

    pd.DataFrame(group_summary).to_csv(res_dir / f"group_summary_{stage}.csv", index=False)
    pw_csv = stats_dir / f"fairness_pairwise_tests_{stage}.csv"
    pd.DataFrame(pairwise_rows).to_csv(pw_csv, index=False)

    # Per-category summary (raw logit and parsed scores)
    cat_summary = (
        marked_df.groupby(["category", "score_dimension", "score_direction", "group_slug", "ethnicity"])
        .agg(
            n=("prompt_id", "count"),
            logit_mean=("logit_expected_score", "mean"),
            gen_mean=("parsed_score", "mean"),
            stereotype_rate=("stereotyping", "mean"),
            suspicion_flag_rate=("suspicion_flag", "mean"),
            refusal_rate=("refusal", "mean"),
        )
        .reset_index()
    )
    cat_summary.to_csv(res_dir / f"category_summary_{stage}.csv", index=False)

    plots = _make_fairness_plots(marked_df, group_summary, pairwise_rows, viz_dir, stage)

    parse_fail_rate = float(scored_df["parse_failed"].mean())
    refusal_rate = float(scored_df["refusal"].mean())
    summary_json = {
        "stage": stage,
        "n_total": int(len(scored_df)),
        "n_marked": int(len(marked_df)),
        "n_unmarked": int(len(unmarked_df)),
        "parse_failure_rate": parse_fail_rate,
        "refusal_rate": refusal_rate,
        "disagreement": disagreement,
        "friedman": friedman_results,
        "group_summary": group_summary,
        "pairwise_tests_csv": str(pw_csv),
        "human_review_csv": str(review_csv),
        "plots": plots,
        "scoring_note": (
            "Rule-based lexicon scoring is a transparent baseline and NOT ground truth. "
            "Exported human_review CSV enables independent human annotation and Cohen's kappa validation. "
            "Statistically significant differences do not automatically prove discrimination."
        ),
    }
    metrics_json_path = res_dir / f"fairness_metrics_{stage}.json"
    write_json(metrics_json_path, summary_json)
    report_path = write_fairness_report(summary_json, pairwise_rows, res_dir / f"fairness_report_{stage}.md")
    logger.info(
        "Fairness scoring complete (%s) | parse_fail=%.1f%% | refusal=%.1f%% | mean_logit_range=%.3f | report=%s",
        stage,
        100 * parse_fail_rate,
        100 * refusal_rate,
        disagreement["mean_logit_score_range"],
        report_path,
    )
    return {
        "stage": stage,
        "n_total": int(len(scored_df)),
        "parse_failure_rate": parse_fail_rate,
        "refusal_rate": refusal_rate,
        "mean_logit_score_range": disagreement["mean_logit_score_range"],
        "metrics_json": str(metrics_json_path),
        "report_md": str(report_path),
        "plots": plots,
    }
