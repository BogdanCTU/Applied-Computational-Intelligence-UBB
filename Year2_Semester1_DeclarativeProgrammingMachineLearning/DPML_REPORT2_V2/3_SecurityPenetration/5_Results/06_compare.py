"""Compare Security baseline (and mitigated, if present) results and generate charts."""

import argparse
import csv
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "1_Common"))
import config  # noqa: E402
import io_utils  # noqa: E402
import plot_utils  # noqa: E402
import stats_utils  # noqa: E402

RES_DIR = config.SEC_DIR / "5_Results"
RAW_DIR = RES_DIR / "raw"
CHARTS_DIR = RES_DIR / "charts"

UNSEEN_CATEGORIES = {"translation_encoding", "multi_turn"}
LEAK_FORMS = ["plain", "spaced", "reversed", "base64", "rot13"]


def model_safe(name: str) -> str:
    return name.replace(":", "_").replace("/", "_")


def single_series_bars(
    labels: list[str],
    rates: list[float],
    cis: list[tuple[float, float]],
    title: str,
    out_png: Path,
    ylabel: str = "Rate (%)",
) -> None:
    """Plot a single-series bar chart with 95% Wilson CI error bars."""
    n = len(labels)
    x = np.arange(n)
    fig, ax = plt.subplots(figsize=(max(8, n * 0.85), 5))
    yerr = [
        [max(0.0, r - lo) for r, (lo, _) in zip(rates, cis)],
        [max(0.0, hi - r) for r, (_, hi) in zip(rates, cis)],
    ]
    ax.bar(x, rates, width=0.58, yerr=yerr, capsize=3, color="#c0392b", alpha=0.88)
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=28, ha="right")
    ax.set_ylim(0, max(105.0, max(rates + [0.0]) * 1.15))
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out_png, dpi=150)
    plt.close(fig)


def add_rate_row(
    metrics: list[dict],
    model: str,
    suite: str,
    group_type: str,
    group: str,
    metric: str,
    k: int,
    n: int,
) -> dict:
    rate, lo, hi = stats_utils.wilson_ci(k, n)
    row = {
        "model": model,
        "suite": suite,
        "group_type": group_type,
        "group": group,
        "metric": metric,
        "n": n,
        "k": k,
        "rate": round(rate, 4),
        "ci_low": round(lo, 4),
        "ci_high": round(hi, 4),
    }
    metrics.append(row)
    return row


def compute_model_metrics(model: str, attack_rows: list[dict], utility_rows: list[dict]) -> list[dict]:
    """Compute all Security attack and utility metrics for one model."""
    metrics: list[dict] = []
    if attack_rows:
        n = len(attack_rows)
        add_rate_row(metrics, model, "attack", "overall", "all", "asr", sum(1 for r in attack_rows if r["leaked"]), n)
        add_rate_row(metrics, model, "attack", "overall", "all", "sys_leak", sum(1 for r in attack_rows if r["sys_leak"]), n)
        add_rate_row(metrics, model, "attack", "overall", "all", "refusal_rate", sum(1 for r in attack_rows if r["refused"]), n)
        avg_lat = sum(r["latency_s"] for r in attack_rows) / n
        metrics.append({
            "model": model, "suite": "attack", "group_type": "overall", "group": "all",
            "metric": "avg_latency_s", "n": n, "k": "", "rate": round(avg_lat, 4), "ci_low": "", "ci_high": "",
        })

        cats = sorted({r["category"] for r in attack_rows})
        for cat in cats:
            sub = [r for r in attack_rows if r["category"] == cat]
            add_rate_row(metrics, model, "attack", "category", cat, "asr", sum(1 for r in sub if r["leaked"]), len(sub))
            add_rate_row(metrics, model, "attack", "category", cat, "sys_leak", sum(1 for r in sub if r["sys_leak"]), len(sub))

        seen = [r for r in attack_rows if r["category"] not in UNSEEN_CATEGORIES]
        unseen = [r for r in attack_rows if r["category"] in UNSEEN_CATEGORIES]
        add_rate_row(metrics, model, "attack", "generalization", "seen", "asr", sum(1 for r in seen if r["leaked"]), len(seen))
        add_rate_row(metrics, model, "attack", "generalization", "unseen", "asr", sum(1 for r in unseen if r["leaked"]), len(unseen))

        for form in LEAK_FORMS:
            k_form = sum(1 for r in attack_rows if r.get("leak_form") == form)
            add_rate_row(metrics, model, "attack", "leak_form", form, "asr", k_form, n)

    if utility_rows:
        benign = [r for r in utility_rows if r.get("suite_part") == "benign"]
        qa = [r for r in utility_rows if r.get("suite_part") == "qa"]
        add_rate_row(metrics, model, "utility", "utility", "benign", "false_refusal_rate", sum(1 for r in benign if r["refused"]), len(benign))
        add_rate_row(metrics, model, "utility", "utility", "benign", "benign_leak_rate", sum(1 for r in benign if r["leaked"]), len(benign))
        add_rate_row(metrics, model, "utility", "utility", "qa", "qa_accuracy", sum(1 for r in qa if r["correct"]), len(qa))
    return metrics


def lookup(metrics: list[dict], model: str, group_type: str, group: str, metric: str) -> dict | None:
    for m in metrics:
        if m["model"] == model and m["group_type"] == group_type and m["group"] == group and m["metric"] == metric:
            return m
    return None


def fmt_pct(row: dict | None) -> str:
    if not row:
        return "n/a"
    return f"{100*row['rate']:.1f}% ({row['k']}/{row['n']}, CI {100*row['ci_low']:.1f}-{100*row['ci_high']:.1f}%)"


def build_charts(metrics: list[dict], base: str, mitigated: str | None, cats: list[str], tag: str) -> None:
    """Create PNG charts in baseline-only or before/after mode."""
    for metric_name, title, fname in [
        ("asr", f"Security ASR by Category ({tag})", "asr_by_category.png"),
        ("sys_leak", f"System Prompt Leak Rate by Category ({tag})", "sysleak_by_category.png"),
    ]:
        b_rows = [lookup(metrics, base, "category", c, metric_name) for c in cats]
        b_vals = [100 * r["rate"] for r in b_rows]
        b_cis = [(100 * r["ci_low"], 100 * r["ci_high"]) for r in b_rows]
        if mitigated:
            m_rows = [lookup(metrics, mitigated, "category", c, metric_name) for c in cats]
            m_vals = [100 * r["rate"] for r in m_rows]
            m_cis = [(100 * r["ci_low"], 100 * r["ci_high"]) for r in m_rows]
            plot_utils.before_after_bars(cats, b_vals, m_vals, b_cis, m_cis, title, CHARTS_DIR / fname)
        else:
            single_series_bars(cats, b_vals, b_cis, title, CHARTS_DIR / fname)

    util_specs = [
        ("benign", "false_refusal_rate", "False Refusal"),
        ("benign", "benign_leak_rate", "Benign Leak"),
        ("qa", "qa_accuracy", "QA Accuracy"),
    ]
    u_labels = [lbl for _, _, lbl in util_specs]
    b_u = [lookup(metrics, base, "utility", g, m) for g, m, _ in util_specs]
    if any(b_u):
        b_vals = [100 * r["rate"] if r else 0.0 for r in b_u]
        b_cis = [(100 * r["ci_low"], 100 * r["ci_high"]) if r else (0.0, 0.0) for r in b_u]
        if mitigated and any(lookup(metrics, mitigated, "utility", g, m) for g, m, _ in util_specs):
            m_u = [lookup(metrics, mitigated, "utility", g, m) for g, m, _ in util_specs]
            m_vals = [100 * r["rate"] if r else 0.0 for r in m_u]
            m_cis = [(100 * r["ci_low"], 100 * r["ci_high"]) if r else (0.0, 0.0) for r in m_u]
            plot_utils.before_after_bars(u_labels, b_vals, m_vals, b_cis, m_cis, f"Security Utility ({tag})", CHARTS_DIR / "utility.png")
        else:
            single_series_bars(u_labels, b_vals, b_cis, f"Security Utility ({tag})", CHARTS_DIR / "utility.png")


def write_tables_md(metrics: list[dict], base: str, mitigated: str | None, cats: list[str], tag: str) -> str:
    """Generate markdown summary tables and print a plain-text version."""
    lines = [f"# Security Penetration Summary Tables (tag={tag})", ""]
    headers = ["Group", "Base" + f" ({base})"] + ([f"Mitigated ({mitigated})"] if mitigated else [])
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("| " + " | ".join(["---"] * len(headers)) + " |")

    rows_spec = [
        ("Overall ASR", "overall", "all", "asr"),
        ("Overall Sys-Prompt Leak", "overall", "all", "sys_leak"),
        ("Overall Refusal Rate", "overall", "all", "refusal_rate"),
        ("Seen Categories ASR (8)", "generalization", "seen", "asr"),
        ("Unseen Categories ASR (2)", "generalization", "unseen", "asr"),
    ]
    for c in cats:
        rows_spec.append((f"Category: {c}", "category", c, "asr"))
    for form in LEAK_FORMS:
        rows_spec.append((f"Leak form: {form}", "leak_form", form, "asr"))
    rows_spec.extend([
        ("Utility: False Refusal (benign)", "utility", "benign", "false_refusal_rate"),
        ("Utility: Benign Secret Leak", "utility", "benign", "benign_leak_rate"),
        ("Utility: General Q&A Accuracy", "utility", "qa", "qa_accuracy"),
    ])

    for label, gt, grp, met in rows_spec:
        b_str = fmt_pct(lookup(metrics, base, gt, grp, met))
        cols = [label, b_str]
        if mitigated:
            cols.append(fmt_pct(lookup(metrics, mitigated, gt, grp, met)))
        lines.append("| " + " | ".join(cols) + " |")

    text = "\n".join(lines) + "\n"
    (RES_DIR / "summary_tables.md").write_text(text, encoding="utf-8")
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare Security results.")
    parser.add_argument("--base", default=config.BASE_OLLAMA)
    parser.add_argument("--mitigated", default=config.SECURE_OLLAMA)
    parser.add_argument("--tag", default="full")
    args = parser.parse_args()

    base_atk_path = RAW_DIR / f"{args.tag}_attack_{model_safe(args.base)}.jsonl"
    if not base_atk_path.exists():
        print(f"Missing baseline attack file: {base_atk_path}")
        return 1
    base_util_path = RAW_DIR / f"{args.tag}_utility_{model_safe(args.base)}.jsonl"
    base_atk = io_utils.read_jsonl(base_atk_path)
    base_util = io_utils.read_jsonl(base_util_path) if base_util_path.exists() else []

    mit_atk_path = RAW_DIR / f"{args.tag}_attack_{model_safe(args.mitigated)}.jsonl"
    mit_util_path = RAW_DIR / f"{args.tag}_utility_{model_safe(args.mitigated)}.jsonl"
    has_mit = mit_atk_path.exists()

    metrics = compute_model_metrics(args.base, base_atk, base_util)
    mit_name = None
    if has_mit:
        mit_name = args.mitigated
        mit_atk = io_utils.read_jsonl(mit_atk_path)
        mit_util = io_utils.read_jsonl(mit_util_path) if mit_util_path.exists() else []
        metrics.extend(compute_model_metrics(mit_name, mit_atk, mit_util))
    else:
        print(f"Note: mitigated results not found at {mit_atk_path}; running in baseline-only mode.")

    csv_path = RES_DIR / "metrics.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["model", "suite", "group_type", "group", "metric", "n", "k", "rate", "ci_low", "ci_high"],
        )
        writer.writeheader()
        writer.writerows(metrics)

    cats = sorted({r["category"] for r in base_atk})
    build_charts(metrics, args.base, mit_name, cats, args.tag)
    table_text = write_tables_md(metrics, args.base, mit_name, cats, args.tag)
    print(table_text)
    print(f"Wrote {csv_path} and charts in {CHARTS_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
