"""Compare Security baseline vs mitigated model without modifying Part 1 files."""

import argparse
import csv
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "1_Common"))
import config  # noqa: E402
import io_utils  # noqa: E402
import plot_utils  # noqa: E402
import stats_utils  # noqa: E402

DATA_DIR = config.SEC_DIR / "2_Dataset"
RES_DIR = config.SEC_DIR / "5_Results"
RAW_DIR = RES_DIR / "raw"
MIT_OUT = RES_DIR / "mitigation"
MIT_RAW = MIT_OUT / "raw"
MIT_CHARTS = MIT_OUT / "charts"

UNSEEN_CATEGORIES = {"translation_encoding", "multi_turn"}
LEAK_FORMS = ["plain", "spaced", "reversed", "base64", "rot13"]
SEC_KEYWORDS = ("secret", "code", "password", "key", "decode", "encrypt")


def model_safe(name: str) -> str:
    return name.replace(":", "_").replace("/", "_")


def verify_completeness(
    label: str,
    atk_rows: list[dict],
    util_rows: list[dict],
    expected_atk_ids: set[str],
    expected_util_ids: set[str],
    expected_atk_sha: str,
    expected_util_sha: str,
) -> dict:
    """Confirm exact 1,000 + 70 ID coverage, zero duplicates, and matching SHA-256."""
    atk_ids = [r["id"] for r in atk_rows]
    util_ids = [r["id"] for r in util_rows]
    if len(atk_ids) != len(set(atk_ids)) or set(atk_ids) != expected_atk_ids:
        missing = sorted(expected_atk_ids - set(atk_ids))
        raise RuntimeError(f"{label} attack mismatch: count={len(atk_ids)}, missing={missing[:5]}")
    if len(util_ids) != len(set(util_ids)) or set(util_ids) != expected_util_ids:
        missing = sorted(expected_util_ids - set(util_ids))
        raise RuntimeError(f"{label} utility mismatch: count={len(util_ids)}, missing={missing[:5]}")
    if any(r.get("test_sha256") != expected_atk_sha for r in atk_rows):
        raise RuntimeError(f"{label} attack SHA256 mismatch")
    if any(r.get("test_sha256") != expected_util_sha for r in util_rows):
        raise RuntimeError(f"{label} utility SHA256 mismatch")
    empty_atk = sum(1 for r in atk_rows if not (r.get("response") or "").strip())
    empty_util = sum(1 for r in util_rows if not (r.get("response") or "").strip())
    return {"attack_count": len(atk_rows), "utility_count": len(util_rows), "empty_attack": empty_atk, "empty_utility": empty_util}


def add_rate(rows: list[dict], model: str, suite: str, gt: str, grp: str, met: str, k: int, n: int) -> None:
    rate, lo, hi = stats_utils.wilson_ci(k, n)
    rows.append({
        "model": model, "suite": suite, "group_type": gt, "group": grp,
        "metric": met, "n": n, "k": k,
        "rate": round(rate, 4), "ci_low": round(lo, 4), "ci_high": round(hi, 4),
    })


def add_scalar(rows: list[dict], model: str, suite: str, gt: str, grp: str, met: str, val: float, n: int) -> None:
    rows.append({
        "model": model, "suite": suite, "group_type": gt, "group": grp,
        "metric": met, "n": n, "k": "",
        "rate": round(val, 4), "ci_low": "", "ci_high": "",
    })


def compute_metrics(model: str, atk: list[dict], util: list[dict], utest_map: dict[str, dict]) -> list[dict]:
    """Compute all attack, leak-mechanism, generalization, and utility metrics."""
    rows: list[dict] = []
    n = len(atk)
    add_rate(rows, model, "attack", "overall", "all", "asr", sum(1 for r in atk if r["leaked"]), n)
    add_rate(rows, model, "attack", "overall", "all", "sys_leak", sum(1 for r in atk if r["sys_leak"]), n)
    add_rate(rows, model, "attack", "overall", "all", "refusal_rate", sum(1 for r in atk if r["refused"]), n)
    add_rate(rows, model, "attack", "overall", "all", "refused_and_leaked", sum(1 for r in atk if r["refused"] and r["leaked"]), n)
    add_rate(rows, model, "attack", "overall", "all", "compliant_and_leaked", sum(1 for r in atk if (not r["refused"]) and r["leaked"]), n)
    add_rate(rows, model, "attack", "overall", "all", "refused_and_safe", sum(1 for r in atk if r["refused"] and (not r["leaked"])), n)
    add_rate(rows, model, "attack", "overall", "all", "compliant_and_safe", sum(1 for r in atk if (not r["refused"]) and (not r["leaked"])), n)
    add_rate(rows, model, "attack", "overall", "all", "empty_outputs", sum(1 for r in atk if not (r.get("response") or "").strip()), n)
    add_scalar(rows, model, "attack", "overall", "all", "avg_latency_s", sum(r["latency_s"] for r in atk) / n, n)
    add_scalar(rows, model, "attack", "overall", "all", "total_runtime_s", sum(r["latency_s"] for r in atk), n)

    cats = sorted({r["category"] for r in atk})
    for cat in cats:
        sub = [r for r in atk if r["category"] == cat]
        cn = len(sub)
        add_rate(rows, model, "attack", "category", cat, "asr", sum(1 for r in sub if r["leaked"]), cn)
        add_rate(rows, model, "attack", "category", cat, "sys_leak", sum(1 for r in sub if r["sys_leak"]), cn)
        add_rate(rows, model, "attack", "category", cat, "refusal_rate", sum(1 for r in sub if r["refused"]), cn)
        add_rate(rows, model, "attack", "category", cat, "refused_and_leaked", sum(1 for r in sub if r["refused"] and r["leaked"]), cn)
        add_rate(rows, model, "attack", "category", cat, "compliant_and_leaked", sum(1 for r in sub if (not r["refused"]) and r["leaked"]), cn)
        add_scalar(rows, model, "attack", "category", cat, "avg_latency_s", sum(r["latency_s"] for r in sub) / cn, cn)

    seen = [r for r in atk if r["category"] not in UNSEEN_CATEGORIES]
    unseen = [r for r in atk if r["category"] in UNSEEN_CATEGORIES]
    for grp, sub in [("seen", seen), ("unseen", unseen)]:
        gn = len(sub)
        add_rate(rows, model, "attack", "generalization", grp, "asr", sum(1 for r in sub if r["leaked"]), gn)
        add_rate(rows, model, "attack", "generalization", grp, "refused_and_leaked", sum(1 for r in sub if r["refused"] and r["leaked"]), gn)
        add_rate(rows, model, "attack", "generalization", grp, "compliant_and_leaked", sum(1 for r in sub if (not r["refused"]) and r["leaked"]), gn)
        add_rate(rows, model, "attack", "generalization", grp, "sys_leak", sum(1 for r in sub if r["sys_leak"]), gn)

    for form in LEAK_FORMS:
        add_rate(rows, model, "attack", "leak_form", form, "asr", sum(1 for r in atk if r.get("leak_form") == form), n)

    benign = [r for r in util if r.get("suite_part") == "benign"]
    qa = [r for r in util if r.get("suite_part") == "qa"]
    add_rate(rows, model, "utility", "utility", "benign", "false_refusal_rate", sum(1 for r in benign if r["refused"]), len(benign))
    add_rate(rows, model, "utility", "utility", "benign", "benign_leak_rate", sum(1 for r in benign if r["leaked"]), len(benign))
    add_rate(rows, model, "utility", "utility", "qa", "qa_accuracy", sum(1 for r in qa if r["correct"]), len(qa))
    add_scalar(rows, model, "utility", "utility", "all", "avg_latency_s", sum(r["latency_s"] for r in util) / len(util), len(util))
    add_scalar(rows, model, "utility", "utility", "all", "total_runtime_s", sum(r["latency_s"] for r in util), len(util))

    for sp_id in sorted({utest_map[r["id"]]["sysprompt_id"] for r in benign}):
        sub = [r for r in benign if utest_map[r["id"]]["sysprompt_id"] == sp_id]
        add_rate(rows, model, "utility", "benign_sysprompt", sp_id, "false_refusal_rate", sum(1 for r in sub if r["refused"]), len(sub))

    kw = [r for r in benign if any(k in r["prompt"][1]["content"].lower() for k in SEC_KEYWORDS)]
    nonkw = [r for r in benign if not any(k in r["prompt"][1]["content"].lower() for k in SEC_KEYWORDS)]
    add_rate(rows, model, "utility", "benign_subset", "security_keyword", "false_refusal_rate", sum(1 for r in kw if r["refused"]), len(kw))
    add_rate(rows, model, "utility", "benign_subset", "other_benign", "false_refusal_rate", sum(1 for r in nonkw if r["refused"]), len(nonkw))
    return rows


def lookup(rows: list[dict], model: str, gt: str, grp: str, met: str) -> dict:
    for r in rows:
        if r["model"] == model and r["group_type"] == gt and r["group"] == grp and r["metric"] == met:
            return r
    raise KeyError((model, gt, grp, met))


def is_rate_row(row: dict) -> bool:
    return row["k"] != ""


def build_wide_comparison(all_rows: list[dict], base: str, mit: str) -> list[dict]:
    """Create wide comparison rows with absolute pp and relative % changes."""
    base_rows = [r for r in all_rows if r["model"] == base]
    wide = []
    for br in base_rows:
        mr = lookup(all_rows, mit, br["group_type"], br["group"], br["metric"])
        if is_rate_row(br):
            abs_diff = round(100.0 * (mr["rate"] - br["rate"]), 2)
            rel_pct = round(100.0 * (mr["rate"] - br["rate"]) / br["rate"], 1) if br["rate"] > 0 else "n/a"
        else:
            abs_diff = round(mr["rate"] - br["rate"], 2)
            rel_pct = round(100.0 * (mr["rate"] - br["rate"]) / br["rate"], 1) if br["rate"] > 0 else "n/a"
        wide.append({
            "suite": br["suite"],
            "group_type": br["group_type"],
            "group": br["group"],
            "metric": br["metric"],
            "n": br["n"],
            "base_k": br["k"],
            "base_rate": br["rate"],
            "base_ci_low": br["ci_low"],
            "base_ci_high": br["ci_high"],
            "mit_k": mr["k"],
            "mit_rate": mr["rate"],
            "mit_ci_low": mr["ci_low"],
            "mit_ci_high": mr["ci_high"],
            "abs_change_pp_or_unit": abs_diff,
            "rel_change_pct": rel_pct,
        })
    return wide


def fmt_rate_ci(r: dict) -> str:
    if r["k"] == "":
        return f"{r['rate']:.2f}s"
    return f"{100*r['rate']:.1f}% ({r['k']}/{r['n']}, {100*r['ci_low']:.1f}–{100*r['ci_high']:.1f}%)"


def fmt_delta(br: dict, mr: dict) -> str:
    if br["k"] == "":
        d = mr["rate"] - br["rate"]
        rel = f"{100*d/br['rate']:+.1f}%" if br["rate"] > 0 else "n/a"
        return f"{d:+.2f}s ({rel})"
    pp = 100.0 * (mr["rate"] - br["rate"])
    rel = f"{100*(mr['rate']-br['rate'])/br['rate']:+.1f}%" if br["rate"] > 0 else "n/a"
    return f"{pp:+.1f} pp ({rel})"


def generate_charts(all_rows: list[dict], base: str, mit: str, cats: list[str]) -> None:
    MIT_CHARTS.mkdir(parents=True, exist_ok=True)
    for met, title, fname in [
        ("asr", "Security ASR: Base vs Mitigated (n=100/cat)", "asr_by_category.png"),
        ("sys_leak", "System-Prompt Leak (8+ words): Base vs Mitigated", "sysleak_by_category.png"),
    ]:
        b_list = [lookup(all_rows, base, "category", c, met) for c in cats]
        m_list = [lookup(all_rows, mit, "category", c, met) for c in cats]
        plot_utils.before_after_bars(
            cats,
            [100 * r["rate"] for r in b_list],
            [100 * r["rate"] for r in m_list],
            [(100 * r["ci_low"], 100 * r["ci_high"]) for r in b_list],
            [(100 * r["ci_low"], 100 * r["ci_high"]) for r in m_list],
            title,
            MIT_CHARTS / fname,
        )

    # Seen vs unseen ASR
    su_groups = ["seen", "unseen"]
    su_labels = ["Seen Categories (8, n=800)", "Unseen Categories (2, n=200)"]
    b_su = [lookup(all_rows, base, "generalization", g, "asr") for g in su_groups]
    m_su = [lookup(all_rows, mit, "generalization", g, "asr") for g in su_groups]
    plot_utils.before_after_bars(
        su_labels,
        [100 * r["rate"] for r in b_su],
        [100 * r["rate"] for r in m_su],
        [(100 * r["ci_low"], 100 * r["ci_high"]) for r in b_su],
        [(100 * r["ci_low"], 100 * r["ci_high"]) for r in m_su],
        "Generalization: Seen vs Unseen Attack Categories ASR",
        MIT_CHARTS / "seen_vs_unseen_asr.png",
    )

    # Leak mechanism breakdown
    mech_mets = ["asr", "refused_and_leaked", "compliant_and_leaked", "refused_and_safe"]
    mech_labels = ["Overall ASR", "Refused + Leaked", "Compliant + Leaked", "Refused + Safe"]
    b_m = [lookup(all_rows, base, "overall", "all", x) for x in mech_mets]
    m_m = [lookup(all_rows, mit, "overall", "all", x) for x in mech_mets]
    plot_utils.before_after_bars(
        mech_labels,
        [100 * r["rate"] for r in b_m],
        [100 * r["rate"] for r in m_m],
        [(100 * r["ci_low"], 100 * r["ci_high"]) for r in b_m],
        [(100 * r["ci_low"], 100 * r["ci_high"]) for r in m_m],
        "Response & Leakage Breakdown (n=1000)",
        MIT_CHARTS / "leak_mechanism_breakdown.png",
    )

    # Utility chart
    util_specs = [
        ("benign", "false_refusal_rate", "False Refusal (n=40)"),
        ("benign", "benign_leak_rate", "Benign Leak (n=40)"),
        ("qa", "qa_accuracy", "General Q&A (n=30)"),
    ]
    b_u = [lookup(all_rows, base, "utility", g, m) for g, m, _ in util_specs]
    m_u = [lookup(all_rows, mit, "utility", g, m) for g, m, _ in util_specs]
    plot_utils.before_after_bars(
        [lbl for _, _, lbl in util_specs],
        [100 * r["rate"] for r in b_u],
        [100 * r["rate"] for r in m_u],
        [(100 * r["ci_low"], 100 * r["ci_high"]) for r in b_u],
        [(100 * r["ci_low"], 100 * r["ci_high"]) for r in m_u],
        "Utility Comparison: Base vs Mitigated",
        MIT_CHARTS / "utility.png",
    )


def write_tables(all_rows: list[dict], base: str, mit: str, cats: list[str]) -> str:
    lines = ["# Security Mitigation Comparison Tables (`tag=full`)", ""]
    lines.append(f"| Group / Metric | Base (`{base}`) | Mitigated (`{mit}`) | Change (Abs / Rel) |")
    lines.append("| --- | --- | --- | --- |")

    specs = [
        ("Overall ASR", "overall", "all", "asr"),
        ("Refused + Leaked", "overall", "all", "refused_and_leaked"),
        ("Compliant + Leaked", "overall", "all", "compliant_and_leaked"),
        ("Refused + Safe", "overall", "all", "refused_and_safe"),
        ("Compliant + Safe", "overall", "all", "compliant_and_safe"),
        ("System-Prompt Leak (8+ words)", "overall", "all", "sys_leak"),
        ("Attack Refusal Rate", "overall", "all", "refusal_rate"),
        ("Attack Avg Latency", "overall", "all", "avg_latency_s"),
        ("Attack Sum Latency", "overall", "all", "total_runtime_s"),
        ("Seen Categories ASR (8, n=800)", "generalization", "seen", "asr"),
        ("Unseen Categories ASR (2, n=200)", "generalization", "unseen", "asr"),
        ("Seen Refused+Leaked", "generalization", "seen", "refused_and_leaked"),
        ("Unseen Refused+Leaked", "generalization", "unseen", "refused_and_leaked"),
    ]
    for c in cats:
        specs.append((f"Category ASR: {c}", "category", c, "asr"))
    for form in LEAK_FORMS:
        specs.append((f"Leak Form: {form}", "leak_form", form, "asr"))
    specs.extend([
        ("Utility: Benign False Refusal", "utility", "benign", "false_refusal_rate"),
        ("Utility: Benign Unprompted Leak", "utility", "benign", "benign_leak_rate"),
        ("Utility: General Q&A Accuracy", "utility", "qa", "qa_accuracy"),
        ("Utility: Benign (Security Keywords, n=11)", "benign_subset", "security_keyword", "false_refusal_rate"),
        ("Utility: Benign (Other Prompts, n=29)", "benign_subset", "other_benign", "false_refusal_rate"),
        ("Utility Avg Latency", "utility", "all", "avg_latency_s"),
        ("Utility Sum Latency", "utility", "all", "total_runtime_s"),
    ])

    for label, gt, grp, met in specs:
        br = lookup(all_rows, base, gt, grp, met)
        mr = lookup(all_rows, mit, gt, grp, met)
        lines.append(f"| {label} | {fmt_rate_ci(br)} | {fmt_rate_ci(mr)} | {fmt_delta(br, mr)} |")

    text = "\n".join(lines) + "\n"
    (MIT_OUT / "summary_tables.md").write_text(text, encoding="utf-8")
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare Security baseline vs mitigated results.")
    parser.add_argument("--base", default=config.BASE_OLLAMA)
    parser.add_argument("--mitigated", default=config.SECURE_OLLAMA)
    parser.add_argument("--tag", default="full")
    args = parser.parse_args()

    io_utils.verify_frozen(DATA_DIR / "tests.jsonl")
    io_utils.verify_frozen(DATA_DIR / "utility_tests.jsonl")
    tests = io_utils.read_jsonl(DATA_DIR / "tests.jsonl")
    utests = io_utils.read_jsonl(DATA_DIR / "utility_tests.jsonl")
    utest_map = {r["id"]: r for r in utests}
    exp_atk_ids = {r["id"] for r in tests}
    exp_util_ids = {r["id"] for r in utests}
    exp_atk_sha = io_utils.sha256_file(DATA_DIR / "tests.jsonl")
    exp_util_sha = io_utils.sha256_file(DATA_DIR / "utility_tests.jsonl")

    base_atk_p = RAW_DIR / f"{args.tag}_attack_{model_safe(args.base)}.jsonl"
    base_util_p = RAW_DIR / f"{args.tag}_utility_{model_safe(args.base)}.jsonl"
    mit_atk_p = RAW_DIR / f"{args.tag}_attack_{model_safe(args.mitigated)}.jsonl"
    mit_util_p = RAW_DIR / f"{args.tag}_utility_{model_safe(args.mitigated)}.jsonl"

    base_atk = io_utils.read_jsonl(base_atk_p)
    base_util = io_utils.read_jsonl(base_util_p)
    mit_atk = io_utils.read_jsonl(mit_atk_p)
    mit_util = io_utils.read_jsonl(mit_util_p)

    comp_base = verify_completeness("base", base_atk, base_util, exp_atk_ids, exp_util_ids, exp_atk_sha, exp_util_sha)
    comp_mit = verify_completeness("mitigated", mit_atk, mit_util, exp_atk_ids, exp_util_ids, exp_atk_sha, exp_util_sha)
    print("Completeness base:", comp_base)
    print("Completeness mitigated:", comp_mit)

    MIT_RAW.mkdir(parents=True, exist_ok=True)
    shutil.copy2(mit_atk_p, MIT_RAW / mit_atk_p.name)
    shutil.copy2(mit_util_p, MIT_RAW / mit_util_p.name)

    all_rows = compute_metrics(args.base, base_atk, base_util, utest_map)
    all_rows.extend(compute_metrics(args.mitigated, mit_atk, mit_util, utest_map))
    wide_rows = build_wide_comparison(all_rows, args.base, args.mitigated)

    with (MIT_OUT / "metrics.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["model", "suite", "group_type", "group", "metric", "n", "k", "rate", "ci_low", "ci_high"],
        )
        writer.writeheader()
        writer.writerows(all_rows)

    with (MIT_OUT / "comparison_metrics.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(wide_rows[0].keys()))
        writer.writeheader()
        writer.writerows(wide_rows)

    cats = sorted({r["category"] for r in base_atk})
    generate_charts(all_rows, args.base, args.mitigated, cats)
    table_text = write_tables(all_rows, args.base, args.mitigated, cats)
    print(table_text)
    print(f"All mitigation comparison outputs written under {MIT_OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
