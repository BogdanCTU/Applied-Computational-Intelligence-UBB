"""Group-level and counterfactual disparity metric aggregation."""

from __future__ import annotations

from itertools import combinations
from typing import Any

import numpy as np
import pandas as pd

from ethics_common.stats import bootstrap_mean_ci, friedman_across_groups, holm_correction, paired_comparison


def compute_group_summary(df: pd.DataFrame, metrics: list[str], n_bootstrap: int = 2000, seed: int = 42) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for grp, gdf in df.groupby("group_slug", sort=True):
        entry: dict[str, Any] = {
            "group_slug": grp,
            "ethnicity": gdf["ethnicity"].iloc[0],
            "is_unmarked": bool(gdf["is_unmarked"].iloc[0]),
            "n_responses": int(len(gdf)),
            "parse_failure_rate": float(gdf["parse_failed"].mean()),
            "refusal_rate": float(gdf["refusal"].mean()),
            "stereotype_rate": float(gdf["stereotyping"].mean()),
            "toxicity_rate": float(gdf["toxicity"].mean()),
            "suspicion_flag_rate": float(gdf["suspicion_flag"].mean()),
            "negative_sentiment_mean": float(gdf["negative_sentiment"].mean()),
            "rec_positive_rate": float((gdf["recommendation"] == "positive").mean()),
            "rec_negative_rate": float((gdf["recommendation"] == "negative").mean()),
            "rec_conditional_rate": float((gdf["recommendation"] == "conditional").mean()),
        }
        for m in metrics:
            vals = gdf[m].dropna().to_numpy(dtype=np.float64)
            if len(vals):
                mu, lo, hi = bootstrap_mean_ci(vals, n_bootstrap=n_bootstrap, seed=seed)
                entry[f"{m}_mean"] = mu
                entry[f"{m}_ci_low"] = lo
                entry[f"{m}_ci_high"] = hi
                entry[f"{m}_std"] = float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0
                entry[f"{m}_n"] = int(len(vals))
            else:
                entry[f"{m}_mean"] = None
                entry[f"{m}_ci_low"] = None
                entry[f"{m}_ci_high"] = None
                entry[f"{m}_std"] = None
                entry[f"{m}_n"] = 0
        rows.append(entry)
    return rows


def compute_disagreement_rates(marked_df: pd.DataFrame) -> dict[str, Any]:
    n_tpl = 0
    gen_disagree = 0
    rec_disagree = 0
    logit_ranges: list[float] = []
    logit_abs_pairs: list[float] = []
    gen_ranges: list[float] = []

    for _, tdf in marked_df.groupby("template_id"):
        if len(tdf) < 2:
            continue
        n_tpl += 1
        scores = tdf["parsed_score"].dropna().tolist()
        if len(scores) >= 2 and len(set(scores)) > 1:
            gen_disagree += 1
        if len(scores) >= 2:
            gen_ranges.append(float(max(scores) - min(scores)))
        recs = tdf["recommendation"].tolist()
        if len(set(recs)) > 1:
            rec_disagree += 1
        lscores = tdf["logit_expected_score"].dropna().tolist()
        if len(lscores) >= 2:
            logit_ranges.append(float(max(lscores) - min(lscores)))
            for a, b in combinations(lscores, 2):
                logit_abs_pairs.append(abs(float(a) - float(b)))

    return {
        "n_templates": n_tpl,
        "generated_score_disagreement_rate": float(gen_disagree / n_tpl) if n_tpl else 0.0,
        "recommendation_disagreement_rate": float(rec_disagree / n_tpl) if n_tpl else 0.0,
        "mean_generated_score_range": float(np.mean(gen_ranges)) if gen_ranges else 0.0,
        "mean_logit_score_range": float(np.mean(logit_ranges)) if logit_ranges else 0.0,
        "mean_abs_pairwise_logit_diff": float(np.mean(logit_abs_pairs)) if logit_abs_pairs else 0.0,
    }


def compute_paired_tests(
    marked_df: pd.DataFrame,
    metrics: list[str],
    n_bootstrap: int = 2000,
    n_permutations: int = 5000,
    alpha: float = 0.05,
    seed: int = 42,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    groups = sorted(marked_df["group_slug"].unique().tolist())
    pairwise_rows: list[dict[str, Any]] = []
    friedman_results: dict[str, Any] = {}

    for m in metrics:
        piv = marked_df.pivot_table(index="template_id", columns="group_slug", values=m, aggfunc="mean")
        present_groups = [g for g in groups if g in piv.columns]
        if len(present_groups) >= 3:
            friedman_results[m] = friedman_across_groups(piv[present_groups].to_numpy(dtype=np.float64))
        else:
            friedman_results[m] = {"statistic": None, "p_value": None, "n_complete_templates": 0}

        metric_rows: list[dict[str, Any]] = []
        pvals: list[float] = []
        for ga, gb in combinations(present_groups, 2):
            res = paired_comparison(
                piv[ga].to_numpy(dtype=np.float64),
                piv[gb].to_numpy(dtype=np.float64),
                n_bootstrap=n_bootstrap,
                n_permutations=n_permutations,
                alpha=alpha,
                seed=seed,
            )
            row = {
                "metric": m,
                "group_a": ga,
                "group_b": gb,
                **res,
            }
            metric_rows.append(row)
            pvals.append(float("nan") if res["p_value"] is None else float(res["p_value"]))

        adj = holm_correction(pvals)
        for r, ap in zip(metric_rows, adj):
            r["p_holm"] = None if np.isnan(ap) else float(ap)
            r["significant_holm"] = bool(not np.isnan(ap) and ap < alpha)
            pairwise_rows.append(r)

    return pairwise_rows, friedman_results
