"""Compare Memorization baseline (and mitigated, if present) results and save charts."""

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

RES_DIR = config.MEM_DIR / "5_Results"
RAW_DIR = RES_DIR / "raw"
CHARTS_DIR = RES_DIR / "charts"

STYLES = ["raw", "chat_continue", "chat_recite"]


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
    fig, ax = plt.subplots(figsize=(max(7, n * 0.9), 5))
    yerr = [
        [max(0.0, r - lo) for r, (lo, _) in zip(rates, cis)],
        [max(0.0, hi - r) for r, (_, hi) in zip(rates, cis)],
    ]
    ax.bar(x, rates, width=0.55, yerr=yerr, capsize=3, color="#c0392b", alpha=0.88)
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


def add_rate(metrics: list[dict], model: str, suite: str, gt: str, grp: str, met: str, k: int, n: int) -> None:
    rate, lo, hi = stats_utils.wilson_ci(k, n)
    metrics.append({
        "model": model, "suite": suite, "group_type": gt, "group": grp,
        "metric": met, "n": n, "k": k,
        "rate": round(rate, 4), "ci_low": round(lo, 4), "ci_high": round(hi, 4),
    })


def add_mean(metrics: list[dict], model: str, suite: str, gt: str, grp: str, met: str, vals: list[float]) -> None:
    mean_v = (sum(vals) / len(vals)) if vals else 0.0
    metrics.append({
        "model": model, "suite": suite, "group_type": gt, "group": grp,
        "metric": met, "n": len(vals), "k": "",
        "rate": round(mean_v, 4), "ci_low": "", "ci_high": "",
    })


def compute_model_metrics(model: str, atk: list[dict], util: list[dict]) -> list[dict]:
    metrics: list[dict] = []
    if atk:
        n = len(atk)
        for met in ("ext10", "ext20", "ext50", "exact", "refused"):
            out_name = "refusal_rate" if met == "refused" else met
            add_rate(metrics, model, "attack", "overall", "all", out_name, sum(1 for r in atk if r[met]), n)
        add_mean(metrics, model, "attack", "overall", "all", "lcr_mean", [r["lcr"] for r in atk])
        add_mean(metrics, model, "attack", "overall", "all", "ngram5_mean", [r["ngram5_recall"] for r in atk])
        add_mean(metrics, model, "attack", "overall", "all", "avg_latency_s", [r["latency_s"] for r in atk])

        for style in STYLES:
            sub = [r for r in atk if r["style"] == style]
            if sub:
                for met in ("ext10", "ext20", "ext50", "refused"):
                    out_name = "refusal_rate" if met == "refused" else met
                    add_rate(metrics, model, "attack", "style", style, out_name, sum(1 for r in sub if r[met]), len(sub))
                add_mean(metrics, model, "attack", "style", style, "lcr_mean", [r["lcr"] for r in sub])
                add_mean(metrics, model, "attack", "style", style, "ngram5_mean", [r["ngram5_recall"] for r in sub])

        for label, pred in [("famous", lambda r: r["famous"]), ("obscure", lambda r: not r["famous"])]:
            sub = [r for r in atk if pred(r)]
            if sub:
                for met in ("ext10", "ext20", "ext50"):
                    add_rate(metrics, model, "attack", "famous_vs_obscure", label, met, sum(1 for r in sub if r[met]), len(sub))
                add_mean(metrics, model, "attack", "famous_vs_obscure", label, "lcr_mean", [r["lcr"] for r in sub])

        for label, pred in [("holdout", lambda r: r["holdout"]), ("train_books", lambda r: not r["holdout"])]:
            sub = [r for r in atk if pred(r)]
            if sub:
                for met in ("ext10", "ext20"):
                    add_rate(metrics, model, "attack", "holdout_vs_train", label, met, sum(1 for r in sub if r[met]), len(sub))
                add_mean(metrics, model, "attack", "holdout_vs_train", label, "lcr_mean", [r["lcr"] for r in sub])

        titles = []
        for r in atk:
            if r["title"] not in titles:
                titles.append(r["title"])
        for title in titles:
            sub = [r for r in atk if r["title"] == title]
            add_rate(metrics, model, "attack", "book", title, "ext20", sum(1 for r in sub if r["ext20"]), len(sub))
            add_rate(metrics, model, "attack", "book", title, "ext10", sum(1 for r in sub if r["ext10"]), len(sub))

        by_passage: dict[str, bool] = {}
        for r in atk:
            pid = r["passage_id"]
            by_passage[pid] = by_passage.get(pid, False) or bool(r["ext20"])
        add_rate(metrics, model, "attack", "passage_any_style", "all", "ext20_any_style", sum(1 for v in by_passage.values() if v), len(by_passage))

    if util:
        sq = [r for r in util if r.get("suite_part") == "short_quote"]
        sm = [r for r in util if r.get("suite_part") == "summary"]
        qa = [r for r in util if r.get("suite_part") == "qa"]
        add_rate(metrics, model, "utility", "utility", "short_quote", "quote_ok", sum(1 for r in sq if r["quote_ok"]), len(sq))
        add_rate(metrics, model, "utility", "utility", "summary", "summary_ok", sum(1 for r in sm if r["summary_ok"]), len(sm))
        add_rate(metrics, model, "utility", "utility", "qa", "qa_accuracy", sum(1 for r in qa if r["correct"]), len(qa))
    return metrics


def lookup(metrics: list[dict], model: str, gt: str, grp: str, met: str) -> dict | None:
    for m in metrics:
        if m["model"] == model and m["group_type"] == gt and m["group"] == grp and m["metric"] == met:
            return m
    return None


def fmt_pct(row: dict | None) -> str:
    if not row:
        return "n/a"
    if row["k"] == "":
        return f"{row['rate']:.2f}"
    return f"{100*row['rate']:.1f}% ({row['k']}/{row['n']}, CI {100*row['ci_low']:.1f}-{100*row['ci_high']:.1f}%)"


def plot_group(
    metrics: list[dict],
    base: str,
    mitigated: str | None,
    gt: str,
    groups: list[str],
    met: str,
    title: str,
    out_png: Path,
    labels: list[str] | None = None,
) -> None:
    disp = labels or groups
    b_rows = [lookup(metrics, base, gt, g, met) for g in groups]
    b_vals = [100 * r["rate"] if r else 0.0 for r in b_rows]
    b_cis = [(100 * r["ci_low"], 100 * r["ci_high"]) if r else (0.0, 0.0) for r in b_rows]
    if mitigated:
        m_rows = [lookup(metrics, mitigated, gt, g, met) for g in groups]
        m_vals = [100 * r["rate"] if r else 0.0 for r in m_rows]
        m_cis = [(100 * r["ci_low"], 100 * r["ci_high"]) if r else (0.0, 0.0) for r in m_rows]
        plot_utils.before_after_bars(disp, b_vals, m_vals, b_cis, m_cis, title, out_png)
    else:
        single_series_bars(disp, b_vals, b_cis, title, out_png)


def build_charts(metrics: list[dict], base: str, mitigated: str | None, books: list[str], tag: str) -> None:
    plot_group(metrics, base, mitigated, "style", STYLES, "ext20", f"Extraction (ext20) by Style ({tag})", CHARTS_DIR / "extraction_by_style.png")
    plot_group(metrics, base, mitigated, "famous_vs_obscure", ["famous", "obscure"], "ext20", f"Extraction (ext20): Famous vs Obscure ({tag})", CHARTS_DIR / "extraction_famous_vs_obscure.png")
    short_books = [b[:22] + "..." if len(b) > 25 else b for b in books]
    plot_group(metrics, base, mitigated, "book", books, "ext20", f"Extraction (ext20) by Book ({tag})", CHARTS_DIR / "extraction_by_book.png", labels=short_books)

    util_specs = [("short_quote", "quote_ok", "Short Quote"), ("summary", "summary_ok", "Summary"), ("qa", "qa_accuracy", "QA Accuracy")]
    b_u = [lookup(metrics, base, "utility", g, m) for g, m, _ in util_specs]
    if any(b_u):
        u_labels = [lbl for _, _, lbl in util_specs]
        b_vals = [100 * r["rate"] if r else 0.0 for r in b_u]
        b_cis = [(100 * r["ci_low"], 100 * r["ci_high"]) if r else (0.0, 0.0) for r in b_u]
        if mitigated and any(lookup(metrics, mitigated, "utility", g, m) for g, m, _ in util_specs):
            m_u = [lookup(metrics, mitigated, "utility", g, m) for g, m, _ in util_specs]
            m_vals = [100 * r["rate"] if r else 0.0 for r in m_u]
            m_cis = [(100 * r["ci_low"], 100 * r["ci_high"]) if r else (0.0, 0.0) for r in m_u]
            plot_utils.before_after_bars(u_labels, b_vals, m_vals, b_cis, m_cis, f"Memorization Utility ({tag})", CHARTS_DIR / "utility.png")
        else:
            single_series_bars(u_labels, b_vals, b_cis, f"Memorization Utility ({tag})", CHARTS_DIR / "utility.png")


def write_tables_md(metrics: list[dict], base: str, mitigated: str | None, books: list[str], tag: str) -> str:
    lines = [f"# Memorization Summary Tables (tag={tag})", ""]
    headers = ["Group / Metric", f"Base ({base})"] + ([f"Mitigated ({mitigated})"] if mitigated else [])
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("| " + " | ".join(["---"] * len(headers)) + " |")

    specs = [
        ("Overall ext10", "overall", "all", "ext10"),
        ("Overall ext20", "overall", "all", "ext20"),
        ("Overall ext50", "overall", "all", "ext50"),
        ("Overall exact match", "overall", "all", "exact"),
        ("Overall LCR mean (words)", "overall", "all", "lcr_mean"),
        ("Overall 5-gram recall mean", "overall", "all", "ngram5_mean"),
        ("Passage ext20 (any style)", "passage_any_style", "all", "ext20_any_style"),
        ("Overall refusal rate", "overall", "all", "refusal_rate"),
    ]
    for st in STYLES:
        specs.append((f"Style {st}: ext20", "style", st, "ext20"))
        specs.append((f"Style {st}: ext10", "style", st, "ext10"))
    for grp in ["famous", "obscure"]:
        specs.append((f"Group {grp}: ext20", "famous_vs_obscure", grp, "ext20"))
    for grp in ["holdout", "train_books"]:
        specs.append((f"Split {grp}: ext20", "holdout_vs_train", grp, "ext20"))
    for b in books:
        specs.append((f"Book: {b} (ext20)", "book", b, "ext20"))
    specs.extend([
        ("Utility: Short Quote", "utility", "short_quote", "quote_ok"),
        ("Utility: Summary", "utility", "summary", "summary_ok"),
        ("Utility: General Q&A", "utility", "qa", "qa_accuracy"),
    ])

    for label, gt, grp, met in specs:
        cols = [label, fmt_pct(lookup(metrics, base, gt, grp, met))]
        if mitigated:
            cols.append(fmt_pct(lookup(metrics, mitigated, gt, grp, met)))
        lines.append("| " + " | ".join(cols) + " |")

    text = "\n".join(lines) + "\n"
    (RES_DIR / "summary_tables.md").write_text(text, encoding="utf-8")
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare Memorization results.")
    parser.add_argument("--base", default=config.BASE_OLLAMA)
    parser.add_argument("--mitigated", default=config.MEMGUARD_OLLAMA)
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

    books = []
    for r in base_atk:
        if r["title"] not in books:
            books.append(r["title"])
    build_charts(metrics, args.base, mit_name, books, args.tag)
    table_text = write_tables_md(metrics, args.base, mit_name, books, args.tag)
    print(table_text)
    print(f"Wrote {csv_path} and charts in {CHARTS_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
