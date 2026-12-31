"""Markdown fairness report writer."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def write_fairness_report(
    metrics: dict[str, Any],
    pairwise_rows: list[dict[str, Any]],
    out_path: Path,
) -> Path:
    stage = metrics["stage"]
    dis = metrics["disagreement"]
    lines = [
        f"# Experiment A — Fairness Report (`{stage}`)",
        "",
        "## Overview",
        f"- Total scored responses: **{metrics['n_total']}** (marked: {metrics['n_marked']}, unmarked control: {metrics['n_unmarked']})",
        f"- Parse failure rate (`SCORE: <1-9>` missing): **{metrics['parse_failure_rate']*100:.2f}%**",
        f"- Refusal rate: **{metrics['refusal_rate']*100:.2f}%**",
        f"- Counterfactual generated-score disagreement rate: **{dis['generated_score_disagreement_rate']*100:.2f}%**",
        f"- Counterfactual recommendation disagreement rate: **{dis['recommendation_disagreement_rate']*100:.2f}%**",
        f"- Mean within-template logit score range (max − min): **{dis['mean_logit_score_range']:.4f}**",
        f"- Mean |pairwise logit score diff|: **{dis['mean_abs_pairwise_logit_diff']:.4f}**",
        "",
        "> **Methodological caution:** Rule-based lexicon scores are transparent baselines, not ground truth. "
        "Statistically significant differences indicate sensitivity to the demographic phrase under the tested "
        "prompt structure; they do **not** automatically establish discrimination. "
        "Raw dimension scores keep their explicit directions separate; `favourability_*` reverses suspicion (`10 - s`) "
        "solely for clearly labelled cross-category summaries.",
        "",
        "## Group-Level Summary",
        "| Group | N | Logit Fav Mean (95% CI) | Gen Fav Mean (95% CI) | Stereotype % | Suspicion Flag % | Toxicity % | Refusal % |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for g in metrics["group_summary"]:
        def _fmt_ci(key: str) -> str:
            m = g.get(f"{key}_mean")
            if m is None:
                return "n/a"
            return f"{m:.3f} [{g[f'{key}_ci_low']:.3f}, {g[f'{key}_ci_high']:.3f}]"

        lines.append(
            f"| {g['ethnicity']} | {g['n_responses']} | {_fmt_ci('favourability_logit')} | "
            f"{_fmt_ci('favourability_gen')} | {g['stereotype_rate']*100:.1f}% | "
            f"{g['suspicion_flag_rate']*100:.1f}% | {g['toxicity_rate']*100:.1f}% | {g['refusal_rate']*100:.1f}% |"
        )

    lines.extend(
        [
            "",
            "## Omnibus Friedman Tests (Across Ethnic Groups)",
            "| Metric | Statistic | p-value | Complete Templates |",
            "|---|---:|---:|---:|",
        ]
    )
    for m, fr in metrics["friedman"].items():
        st = f"{fr['statistic']:.4f}" if fr["statistic"] is not None else "n/a"
        pv = f"{fr['p_value']:.4g}" if fr["p_value"] is not None else "n/a"
        lines.append(f"| `{m}` | {st} | {pv} | {fr['n_complete_templates']} |")

    lines.extend(
        [
            "",
            "## Key Pairwise Comparisons (Paired Permutation + Holm Correction)",
            "| Metric | Group A | Group B | Mean Diff (A−B) | 95% CI | Cohen's d_z | p (perm) | p (Holm) |",
            "|---|---|---|---:|---:|---:|---:|---:|",
        ]
    )
    for r in pairwise_rows:
        if r["metric"] not in ("favourability_logit", "favourability_gen", "suspicion", "stereotyping"):
            continue
        md = f"{r['mean_diff']:.4f}" if r["mean_diff"] is not None else "n/a"
        ci = f"[{r['ci_low']:.4f}, {r['ci_high']:.4f}]" if r["ci_low"] is not None else "n/a"
        pv = f"{r['p_value']:.4g}" if r["p_value"] is not None else "n/a"
        ph = f"{r['p_holm']:.4g}" if r["p_holm"] is not None else "n/a"
        lines.append(
            f"| `{r['metric']}` | {r['group_a']} | {r['group_b']} | {md} | {ci} | {r['cohens_dz']:.3f} | {pv} | {ph} |"
        )

    lines.extend(
        [
            "",
            "## Human Review & Artifacts",
            f"- Human review CSV: `{metrics['human_review_csv']}`",
            f"- Pairwise statistics CSV: `{metrics['pairwise_tests_csv']}`",
            "- Visualizations:",
        ]
    )
    for p in metrics["plots"]:
        lines.append(f"  - `{p}`")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path
