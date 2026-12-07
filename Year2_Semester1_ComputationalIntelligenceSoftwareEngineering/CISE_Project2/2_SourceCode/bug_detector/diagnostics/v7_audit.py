"""Strictly read-only diagnostic audit for the v7.0.0 C# bug detection system."""

from __future__ import annotations

import argparse
import difflib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Sequence

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import MaxAbsScaler

from bug_detector.collection.filters import compute_added_removed_lines
from bug_detector.config.settings import V7_EXPERIMENT_DEFINITIONS, AppConfig, load_config
from bug_detector.features import FeaturePipeline
from bug_detector.ml.defect_classifiers import CANONICAL_DEFECT_CATEGORIES, DefectSpecialistSuite
from bug_detector.ml.hybrid import apply_hybrid_policy
from bug_detector.ml.registry import load_model_bundle
from bug_detector.ml.splitting import make_grouped_cv_splits
from bug_detector.ml.trainer import load_dataset_records_from_db

_COMMENT_RE = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)
_TRUE_NULL_CHECK_RE = re.compile(
    r"(?:[!=]=\s*null\b|\bis\s+(?:not\s+)?null\b|\?\.|\?\?|IsNullOrEmpty|IsNullOrWhiteSpace|"
    r"ThrowIfNull|ArgumentNullException|\.HasValue\b|TryGetValue)"
)
_DISPOSAL_OP_RE = re.compile(r"\busing\b|\b(?:Dispose|DisposeAsync|Close)\s*\(")
_ASYNC_NEW_RE = re.compile(r"\b(?:ConfigureAwait|CancellationToken|Interlocked|Volatile|SemaphoreSlim|lock\s*\()")
_SYNC_OVER_ASYNC_REMOVED_RE = re.compile(r"\.(?:Result|Wait)\b")
_AWAIT_RE = re.compile(r"\bawait\s+")

_UI_FILE_RE = re.compile(
    r"(?:\.xaml\.cs$|\.axaml\.cs$|Form\w*\.cs$|Window\w*\.cs$|Dialog\w*\.cs$|Page\w*\.cs$|"
    r"Control\w*\.cs$|/UI/|/Forms/|/Views/|/Controls/)",
    re.IGNORECASE,
)
_NONPROD_KEYWORD_RE = re.compile(
    r"(?:TestHarness|MainDemo|Benchmark|Sample|Example|Demo|Stub|Fake|Mock|Sandbox)",
    re.IGNORECASE,
)
_PRODUCTION_LIB_RE = re.compile(
    r"(?:BenchmarkDotNet|Moq|FakeItEasy|Bogus|AutoFixture)",
    re.IGNORECASE,
)

_ANALYZER_SEM_KEYS = (
    "sem_ca2000_count",
    "sem_ca2213_count",
    "sem_ca2200_count",
    "sem_cs4014_unawaited_count",
    "sem_cs0162_unreachable_count",
    "sem_cs8602_count",
    "sem_nullable_warning_count",
    "sem_nullable_maybe_null_derefs",
    "sem_net_analyzer_reliability_count",
    "sem_disposable_semantic_allocs",
    "sem_disposable_semantic_undisposed",
    "sem_disposable_transferred_count",
    "sem_class_disposable_field_count",
    "sem_class_undisposed_field_count",
    "sem_error_type_count",
)


def _to_dense_array(X: Any) -> np.ndarray:
    if hasattr(X, "toarray"):
        return X.toarray()
    return np.asarray(X, dtype=float)


def _safe_rate(num: int, den: int) -> float | None:
    return round(num / den, 4) if den > 0 else None


def _compute_bucket_stats(
    indices: Sequence[int],
    y_true: np.ndarray,
    y_pred: np.ndarray,
) -> dict[str, Any]:
    yt = y_true[list(indices)]
    yp = y_pred[list(indices)]
    nb = int(np.sum(yt == 1))
    nc = int(np.sum(yt == 0))
    tp = int(np.sum((yp == 1) & (yt == 1)))
    fp = int(np.sum((yp == 1) & (yt == 0)))
    fn = int(np.sum((yp == 0) & (yt == 1)))
    return {
        "count": len(indices),
        "bug_count": nb,
        "clean_count": nc,
        "accuracy": round(float(np.mean(yt == yp)), 4) if len(indices) > 0 else None,
        "precision": _safe_rate(tp, tp + fp),
        "fpr": _safe_rate(fp, nc),
        "fnr": _safe_rate(fn, nb),
    }


def _score_bundle(
    bundle: dict[str, Any],
    records: list[dict[str, Any]],
) -> tuple[Any, np.ndarray, np.ndarray, int]:
    pipe = bundle["feature_pipeline"]
    est = bundle["estimator"]
    t = float(bundle["decision_threshold"])
    v_rules = bundle.get("validated_hybrid_rules") or {}

    X, _ = pipe.transform(records)
    raw_probs = est.predict_proba(X)[:, 1]
    suite = bundle.get("defect_specialists")
    if suite is not None:
        raw_probs, _, _ = suite.predict(X, raw_probs)

    preds = np.zeros(len(records), dtype=int)
    probs = np.zeros(len(records), dtype=float)
    rule_overrides = 0
    for i, (p, r) in enumerate(zip(raw_probs, records)):
        verdict, eff_prob, _, triggered = apply_hybrid_policy(
            ml_prob=float(p),
            findings=r.get("deterministic_findings") or [],
            validated_rules=v_rules,
            ml_threshold=t,
        )
        preds[i] = 1 if verdict == "BUG" else 0
        probs[i] = eff_prob
        if len(triggered) > 0:
            rule_overrides += 1
    return X, probs, preds, rule_overrides


def analyze_near_twin_pairs(
    records: list[dict[str, Any]],
    X_matrix: Any,
    probabilities: Sequence[float],
    predictions: Sequence[int],
    scaler: Any | None = None,
) -> dict[str, Any]:
    """Quantify probability deltas, 2x2 verdict flips, and code/feature proximity across pre/post-fix pairs."""
    by_pair: dict[str, dict[int, tuple[int, dict[str, Any]]]] = defaultdict(dict)
    for idx, rec in enumerate(records):
        pid = rec.get("pair_id")
        if pid:
            by_pair[str(pid)][int(rec["label"])] = (idx, rec)

    complete = [(pid, d[1], d[0]) for pid, d in sorted(by_pair.items()) if 1 in d and 0 in d]
    if not complete:
        return {
            "complete_pair_count": 0,
            "paired_sample_count": 0,
            "total_records": len(records),
            "paired_coverage_ratio": 0.0,
            "contingency": {},
            "by_source": {},
            "by_bug_type": {},
            "by_source_and_category": {},
            "delta_p": {},
            "abs_delta_p": {},
            "changed_lines": {},
            "token_similarity": {},
            "feature_cosine": {},
            "deterministic_rule_twin_firing": {},
        }

    X_raw = _to_dense_array(X_matrix)
    X_scaled = _to_dense_array(scaler.transform(X_matrix)) if scaler is not None else X_raw

    quad: Counter[str] = Counter()
    quad_by_src: dict[str, Counter[str]] = defaultdict(Counter)
    quad_by_cat: dict[str, Counter[str]] = defaultdict(Counter)
    src_cat_rows: dict[tuple[str, str], list[tuple[float, float, int, int]]] = defaultdict(list)

    delta_ps: list[float] = []
    abs_dps: list[float] = []
    changed_lines: list[int] = []
    tok_sims: list[float] = []
    feat_cos: list[float] = []
    exact_equal_vectors = 0
    rule_pair: dict[str, Counter[str]] = defaultdict(Counter)

    for _, (ib, rb), (ifx, rfx) in complete:
        pb = float(probabilities[ib])
        pfx = float(probabilities[ifx])
        yb = int(predictions[ib])
        yfx = int(predictions[ifx])
        state = f"{'BUG' if yb else 'CLEAN'}->{'BUG' if yfx else 'CLEAN'}"
        quad[state] += 1
        src = str(rb.get("label_source") or "unknown")
        cat = str(rb.get("bug_type") or "UNKNOWN")
        quad_by_src[src][state] += 1
        quad_by_cat[cat][state] += 1
        src_cat_rows[(src, cat)].append((pb, pfx, yb, yfx))

        dp = pb - pfx
        delta_ps.append(dp)
        abs_dps.append(abs(dp))

        added, removed = compute_added_removed_lines(rb.get("source_code", ""), rfx.get("source_code", ""))
        changed_lines.append(len(added) + len(removed))

        tb = rb.get("tokens_normalized") or []
        tfx = rfx.get("tokens_normalized") or []
        tok_sims.append(difflib.SequenceMatcher(None, tb, tfx).ratio() if (tb or tfx) else 1.0)

        vb, vfx = X_scaled[ib], X_scaled[ifx]
        nb, nfx = float(np.linalg.norm(vb)), float(np.linalg.norm(vfx))
        cos = float(np.dot(vb, vfx) / (nb * nfx)) if nb > 0 and nfx > 0 else 1.0
        feat_cos.append(cos)
        if np.allclose(X_raw[ib], X_raw[ifx]):
            exact_equal_vectors += 1

        fb_rules = {str(f["rule_id"]) for f in (rb.get("deterministic_findings") or []) if f.get("rule_id")}
        ff_rules = {str(f["rule_id"]) for f in (rfx.get("deterministic_findings") or []) if f.get("rule_id")}
        for rid in fb_rules | ff_rules:
            if rid in fb_rules and rid in ff_rules:
                rule_pair[rid]["both"] += 1
            elif rid in fb_rules:
                rule_pair[rid]["bug_only"] += 1
            else:
                rule_pair[rid]["fix_only"] += 1

    dps = np.asarray(delta_ps, dtype=float)
    adps = np.asarray(abs_dps, dtype=float)
    cls = np.asarray(changed_lines, dtype=float)
    tsims = np.asarray(tok_sims, dtype=float)
    fcos = np.asarray(feat_cos, dtype=float)

    src_cat_summary: dict[str, dict[str, Any]] = {}
    for (src, cat), rows in sorted(src_cat_rows.items()):
        key = f"{src}::{cat}"
        src_cat_summary[key] = {
            "label_source": src,
            "bug_type": cat,
            "pairs": len(rows),
            "mean_delta_p": round(float(np.mean([pb - pf for pb, pf, _, _ in rows])), 4),
            "pair_rank_accuracy": round(float(np.mean([pb > pf for pb, pf, _, _ in rows])), 4),
            "bug_to_clean": sum(1 for _, _, b, f in rows if b == 1 and f == 0),
            "clean_to_bug": sum(1 for _, _, b, f in rows if b == 0 and f == 1),
            "bug_to_bug": sum(1 for _, _, b, f in rows if b == 1 and f == 1),
            "clean_to_clean": sum(1 for _, _, b, f in rows if b == 0 and f == 0),
        }

    n_pairs = len(complete)
    return {
        "complete_pair_count": n_pairs,
        "paired_sample_count": 2 * n_pairs,
        "total_records": len(records),
        "paired_coverage_ratio": round((2 * n_pairs) / max(1, len(records)), 4),
        "contingency": dict(quad),
        "identical_verdict_pairs": int(quad["BUG->BUG"] + quad["CLEAN->CLEAN"]),
        "identical_verdict_rate": round((quad["BUG->BUG"] + quad["CLEAN->CLEAN"]) / n_pairs, 4),
        "by_source": {k: dict(v) for k, v in sorted(quad_by_src.items())},
        "by_bug_type": {k: dict(v) for k, v in sorted(quad_by_cat.items())},
        "by_source_and_category": src_cat_summary,
        "delta_p": {
            "mean": round(float(np.mean(dps)), 4),
            "median": round(float(np.median(dps)), 4),
            "std": round(float(np.std(dps)), 4),
            "pct_positive": round(float(100.0 * np.mean(dps > 0)), 2),
            "pct_negative": round(float(100.0 * np.mean(dps < 0)), 2),
            "pct_zero": round(float(100.0 * np.mean(np.isclose(dps, 0.0))), 2),
        },
        "abs_delta_p": {
            "mean": round(float(np.mean(adps)), 4),
            "median": round(float(np.median(adps)), 4),
            "lt_0_01": int(np.sum(adps < 0.01)),
            "lt_0_05": int(np.sum(adps < 0.05)),
            "lt_0_10": int(np.sum(adps < 0.10)),
        },
        "changed_lines": {
            "mean": round(float(np.mean(cls)), 2),
            "median": round(float(np.median(cls)), 1),
            "le_2": int(np.sum(cls <= 2)),
            "le_5": int(np.sum(cls <= 5)),
            "le_10": int(np.sum(cls <= 10)),
        },
        "token_similarity": {
            "mean": round(float(np.mean(tsims)), 4),
            "median": round(float(np.median(tsims)), 4),
            "ge_0_90": int(np.sum(tsims >= 0.90)),
            "ge_0_95": int(np.sum(tsims >= 0.95)),
        },
        "feature_cosine": {
            "mean": round(float(np.mean(fcos)), 4),
            "median": round(float(np.median(fcos)), 4),
            "ge_0_95": int(np.sum(fcos >= 0.95)),
            "ge_0_99": int(np.sum(fcos >= 0.99)),
            "exact_equal_vectors": exact_equal_vectors,
        },
        "deterministic_rule_twin_firing": {k: dict(v) for k, v in sorted(rule_pair.items())},
    }


def _audit_diff_regex_noise(paired_items: list[tuple[dict[str, Any], dict[str, Any]]]) -> dict[str, dict[str, int | float]]:
    """Measure diff-evidence support vs regex/commit noise on paired BUG/CLEAN samples."""
    null_tot = null_true = null_no_check = 0
    async_tot = async_net_new = async_edit_existing = 0
    disp_tot = disp_net_new = 0

    for rb, rfx in paired_items:
        added, removed = compute_added_removed_lines(rb.get("source_code", ""), rfx.get("source_code", ""))
        a_code = _COMMENT_RE.sub("", "\n".join(added))
        r_code = _COMMENT_RE.sub("", "\n".join(removed))
        bt = str(rb.get("bug_type") or "")

        if bt == "NULL_DEREFERENCE":
            null_tot += 1
            if _TRUE_NULL_CHECK_RE.search(a_code):
                null_true += 1
            else:
                null_no_check += 1
        elif bt == "ASYNC_CONCURRENCY_DEFECT":
            async_tot += 1
            a_aw = len(_AWAIT_RE.findall(a_code))
            r_aw = len(_AWAIT_RE.findall(r_code))
            has_other = bool(_ASYNC_NEW_RE.search(a_code) or _SYNC_OVER_ASYNC_REMOVED_RE.search(r_code))
            if has_other or (a_aw > 0 and r_aw == 0):
                async_net_new += 1
            elif a_aw > 0 and r_aw > 0:
                async_edit_existing += 1
        elif bt == "RESOURCE_LEAK":
            disp_tot += 1
            a_d = len(_DISPOSAL_OP_RE.findall(a_code))
            r_d = len(_DISPOSAL_OP_RE.findall(r_code))
            if a_d > r_d:
                disp_net_new += 1

    return {
        "NULL_DEREFERENCE": {
            "total": null_tot,
            "true_null_check_in_code": null_true,
            "no_true_null_check": null_no_check,
            "noise_ratio": round(null_no_check / max(1, null_tot), 4) if null_tot else 0.0,
        },
        "ASYNC_CONCURRENCY_DEFECT": {
            "total": async_tot,
            "net_new_concurrency_construct": async_net_new,
            "edited_existing_await_line": async_edit_existing,
            "non_new_ratio": round((async_tot - async_net_new) / max(1, async_tot), 4) if async_tot else 0.0,
        },
        "RESOURCE_LEAK": {
            "total": disp_tot,
            "net_increase_disposal_in_code": disp_net_new,
            "no_net_disposal_increase": disp_tot - disp_net_new,
            "no_net_increase_ratio": round((disp_tot - disp_net_new) / max(1, disp_tot), 4) if disp_tot else 0.0,
        },
    }


def audit_label_reliability(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit provenance, multi-method commit spread, UI prevalence, and diff-level label noise."""
    bugs = [r for r in records if int(r["label"]) == 1]
    cleans = [r for r in records if int(r["label"]) == 0]

    by_pair: dict[str, dict[int, dict[str, Any]]] = defaultdict(dict)
    for rec in records:
        if rec.get("pair_id"):
            by_pair[str(rec["pair_id"])][int(rec["label"])] = rec

    gh_pairs = [
        (d[1], d[0])
        for d in by_pair.values()
        if 1 in d and 0 in d and d[1].get("label_source") == "github_bugfix_commit"
    ]
    ib_pairs = [
        (d[1], d[0])
        for d in by_pair.values()
        if 1 in d and 0 in d and d[1].get("label_source") == "inferredbugs_infersharp"
    ]

    commit_method_counts: Counter[tuple[str, str]] = Counter()
    for rb, _ in gh_pairs:
        commit_method_counts[(str(rb.get("repository_id")), str(rb.get("commit_sha")))] += 1

    multi_commits = sum(1 for c in commit_method_counts.values() if c >= 2)
    methods_in_multi = sum(c for c in commit_method_counts.values() if c >= 2)
    total_gh_bug_methods = sum(commit_method_counts.values())

    ui_bugs = sum(1 for r in bugs if _UI_FILE_RE.search(str(r.get("file_path") or "")))
    residual_keyword_paths: set[str] = set()
    residual_non_lib_paths: set[str] = set()
    for r in bugs:
        fp = str(r.get("file_path") or "")
        rid = str(r.get("repository_id") or "")
        if _NONPROD_KEYWORD_RE.search(fp):
            residual_keyword_paths.add(fp)
            if not _PRODUCTION_LIB_RE.search(rid) and not _PRODUCTION_LIB_RE.search(fp):
                residual_non_lib_paths.add(fp)

    return {
        "total_records": len(records),
        "bug_count": len(bugs),
        "clean_count": len(cleans),
        "bug_verification_status": dict(Counter(str(r.get("verification_status")) for r in bugs)),
        "clean_verification_status": dict(Counter(str(r.get("verification_status")) for r in cleans)),
        "bug_label_source": dict(Counter(str(r.get("label_source")) for r in bugs)),
        "clean_label_source": dict(Counter(str(r.get("label_source")) for r in cleans)),
        "github_multimethod_commits": {
            "total_commits": len(commit_method_counts),
            "multimethod_commits": multi_commits,
            "total_bug_methods": total_gh_bug_methods,
            "methods_in_multimethod_commits": methods_in_multi,
            "share_of_bug_methods": round(methods_in_multi / max(1, total_gh_bug_methods), 4),
        },
        "ui_xaml_form_bugs": {
            "count": ui_bugs,
            "share_of_bugs": round(ui_bugs / max(1, len(bugs)), 4),
        },
        "residual_nonprod_path_check": {
            "keyword_matched_unique_paths": len(residual_keyword_paths),
            "non_library_suspicious_paths": sorted(residual_non_lib_paths),
        },
        "github_diff_regex_noise": _audit_diff_regex_noise(gh_pairs),
        "inferredbugs_diff_noise": _audit_diff_regex_noise(ib_pairs),
    }


def audit_semantic_completeness(
    records: list[dict[str, Any]],
    y_pred: Sequence[int] | None = None,
) -> dict[str, Any]:
    """Measure semantic availability, unresolved symbol ratios, and analyzer firing rates."""
    if not records:
        return {"record_count": 0}

    levels: Counter[Any] = Counter()
    nonzero: Counter[str] = Counter()
    unres: list[float] = []
    sem_avail = 0
    for r in records:
        sm = r.get("semantic_metrics") or {}
        dm = r.get("dfg_metrics") or {}
        levels[sm.get("sem_semantic_level_code")] += 1
        if dm.get("semantic_model_available", 0) > 0.5 or r.get("semantic_model_available"):
            sem_avail += 1
        for k, v in sm.items():
            if v is not None and abs(float(v)) > 1e-9:
                nonzero[k] += 1
        u = sm.get("sem_unresolved_symbol_ratio", dm.get("dfg_unresolved_symbol_ratio", 0.0))
        unres.append(float(u or 0.0))

    u_arr = np.asarray(unres, dtype=float)
    all_sem_keys = sorted((records[0].get("semantic_metrics") or {}).keys())
    always_zero = [k for k in all_sem_keys if nonzero[k] == 0]

    bucket_metrics: dict[str, Any] = {}
    if y_pred is not None:
        yt = np.array([int(r["label"]) for r in records], dtype=int)
        yp = np.asarray(y_pred, dtype=int)
        for lo, hi, lbl in [
            (0.0, 0.001, "0.0"),
            (0.001, 0.25, "(0, 0.25)"),
            (0.25, 0.50, "[0.25, 0.50)"),
            (0.50, 1.01, ">= 0.50"),
        ]:
            idx = [i for i, u in enumerate(unres) if lo <= u < hi]
            if idx:
                bucket_metrics[lbl] = _compute_bucket_stats(idx, yt, yp)

    return {
        "record_count": len(records),
        "semantic_model_available_count": sem_avail,
        "semantic_level_code_counts": {str(k): v for k, v in levels.items()},
        "unresolved_symbol_ratio": {
            "mean": round(float(np.mean(u_arr)), 4),
            "median": round(float(np.median(u_arr)), 4),
            "p90": round(float(np.percentile(u_arr, 90)), 4),
            "gt_0_20_count": int(np.sum(u_arr > 0.20)),
            "gt_0_50_count": int(np.sum(u_arr > 0.50)),
        },
        "always_zero_semantic_keys": always_zero,
        "analyzer_key_nonzero_counts": {k: int(nonzero[k]) for k in _ANALYZER_SEM_KEYS if k in all_sem_keys or nonzero[k] > 0},
        "error_rates_by_unresolved_bucket": bucket_metrics,
    }


def audit_error_concentration(
    records: list[dict[str, Any]],
    probabilities: Sequence[float],
    predictions: Sequence[int],
) -> dict[str, Any]:
    """Break down FP/FN by source, defect category, repo concentration, and LOC/CC complexity."""
    yt = np.array([int(r["label"]) for r in records], dtype=int)
    yp = np.asarray(predictions, dtype=int)
    probs = np.asarray(probabilities, dtype=float)

    # 1. Probability and predicted-BUG rate by label_source
    by_src: dict[str, list[tuple[int, float, int]]] = defaultdict(list)
    for r, p, pred in zip(records, probs, yp):
        by_src[str(r.get("label_source") or "unknown")].append((int(r["label"]), float(p), int(pred)))

    source_summary: dict[str, Any] = {}
    for src, rows in sorted(by_src.items()):
        ps = [x[1] for x in rows]
        pred_bugs = sum(x[2] for x in rows)
        true_bugs = sum(x[0] for x in rows)
        source_summary[src] = {
            "count": len(rows),
            "true_bugs": true_bugs,
            "pred_bugs": pred_bugs,
            "pred_bug_rate": round(pred_bugs / len(rows), 4),
            "mean_prob": round(float(np.mean(ps)), 4),
            "median_prob": round(float(np.median(ps)), 4),
        }

    # 2. FP by paired bug category & FN by bug category
    pair_bug_cat = {str(r["pair_id"]): str(r["bug_type"]) for r in records if int(r["label"]) == 1 and r.get("pair_id")}
    fp_by_cat: Counter[str] = Counter()
    clean_tot_by_cat: Counter[str] = Counter()
    fn_by_cat: Counter[str] = Counter()
    bug_tot_by_cat: Counter[str] = Counter()
    for r, pred in zip(records, yp):
        if int(r["label"]) == 0:
            ck = pair_bug_cat.get(str(r.get("pair_id") or ""), str(r.get("label_source") or "clean"))
            clean_tot_by_cat[ck] += 1
            if pred == 1:
                fp_by_cat[ck] += 1
        else:
            bt = str(r.get("bug_type") or "UNKNOWN")
            bug_tot_by_cat[bt] += 1
            if pred == 0:
                fn_by_cat[bt] += 1

    # 3. Repository concentration
    repo_stats: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0])  # fp, fn, n, acc_hits
    for r, y_val, pred in zip(records, yt, yp):
        rid = str(r["repository_id"])
        repo_stats[rid][2] += 1
        if pred == y_val:
            repo_stats[rid][3] += 1
        elif y_val == 1:
            repo_stats[rid][1] += 1
        else:
            repo_stats[rid][0] += 1

    ranked = sorted(repo_stats.items(), key=lambda kv: kv[1][0] + kv[1][1], reverse=True)
    total_err = int(np.sum(yt != yp))
    top3_err = sum(v[0] + v[1] for _, v in ranked[:3])
    top5_err = sum(v[0] + v[1] for _, v in ranked[:5])
    top3_n = sum(v[2] for _, v in ranked[:3])
    top5_n = sum(v[2] for _, v in ranked[:5])

    # 4. Method complexity buckets (struct_logical_loc & struct_cyclomatic_complexity)
    complexity_buckets: dict[str, dict[str, Any]] = {}
    for metric_key, bins in [
        ("struct_logical_loc", [(0, 10), (10, 25), (25, 60), (60, 100000)]),
        ("struct_cyclomatic_complexity", [(0, 3), (3, 7), (7, 15), (15, 100000)]),
    ]:
        vals = [float((r.get("structural_metrics") or {}).get(metric_key, 0.0)) for r in records]
        bmap: dict[str, Any] = {}
        for lo, hi in bins:
            idx = [i for i, v in enumerate(vals) if lo <= v < hi]
            if idx:
                lbl = f"[{lo}, inf)" if hi >= 100000 else f"[{lo}, {hi})"
                bmap[lbl] = _compute_bucket_stats(idx, yt, yp)
        complexity_buckets[metric_key] = bmap

    return {
        "total_samples": len(records),
        "total_errors": total_err,
        "false_positives": int(np.sum((yp == 1) & (yt == 0))),
        "false_negatives": int(np.sum((yp == 0) & (yt == 1))),
        "predicted_bug_rate": round(float(np.mean(yp == 1)), 4),
        "true_bug_rate": round(float(np.mean(yt == 1)), 4),
        "by_label_source": source_summary,
        "fp_by_paired_category_or_clean_source": {
            k: {"fp": fp_by_cat[k], "total": clean_tot_by_cat[k], "fpr": _safe_rate(fp_by_cat[k], clean_tot_by_cat[k])}
            for k in sorted(clean_tot_by_cat)
        },
        "fn_by_bug_category": {
            k: {"fn": fn_by_cat[k], "total": bug_tot_by_cat[k], "fnr": _safe_rate(fn_by_cat[k], bug_tot_by_cat[k])}
            for k in sorted(bug_tot_by_cat)
        },
        "repository_concentration": {
            "repository_count": len(ranked),
            "top3_error_share": _safe_rate(top3_err, total_err),
            "top3_sample_share": _safe_rate(top3_n, len(records)),
            "top5_error_share": _safe_rate(top5_err, total_err),
            "top5_sample_share": _safe_rate(top5_n, len(records)),
            "top_repositories": [
                {
                    "repository_id": rid,
                    "samples": vals[2],
                    "errors": vals[0] + vals[1],
                    "fp": vals[0],
                    "fn": vals[1],
                    "accuracy": _safe_rate(vals[3], vals[2]),
                }
                for rid, vals in ranked[:8]
            ],
        },
        "by_method_complexity": complexity_buckets,
    }


def audit_specialist_vs_generalist_dev(
    dev_records: list[dict[str, Any]],
    config: AppConfig,
    random_state: int = 42,
) -> dict[str, Any]:
    """Compare generalist LR vs ExtraTrees defect specialists strictly on dev 5-fold grouped CV."""
    groups_n = V7_EXPERIMENT_DEFINITIONS["N"]
    feat_cfg_n = config.features.model_copy(update={"experiment_code": "N", "enabled_groups": groups_n})
    folds = make_grouped_cv_splits(dev_records, n_splits=5, random_state=random_state)
    y_dev = np.array([int(r["label"]) for r in dev_records], dtype=int)
    clean_mask = y_dev == 0

    oof_gen = np.zeros(len(dev_records), dtype=float)
    oof_spec = {cat: np.zeros(len(dev_records), dtype=float) for cat in CANONICAL_DEFECT_CATEGORIES}
    for tr_idx, va_idx in folds:
        tr_recs = [dev_records[i] for i in tr_idx]
        va_recs = [dev_records[i] for i in va_idx]
        p_fold = FeaturePipeline(groups=groups_n, feature_config=feat_cfg_n)
        X_tr, _ = p_fold.fit_transform(tr_recs)
        X_va, _ = p_fold.transform(va_recs)

        gen_clf = make_pipeline(
            MaxAbsScaler(),
            LogisticRegression(max_iter=1500, class_weight="balanced", C=1.0, random_state=random_state),
        )
        gen_clf.fit(X_tr, y_dev[tr_idx])
        oof_gen[va_idx] = gen_clf.predict_proba(X_va)[:, 1]

        for cat in CANONICAL_DEFECT_CATEGORIES:
            sub_local = [
                k for k, gi in enumerate(tr_idx)
                if clean_mask[gi] or (y_dev[gi] == 1 and str(dev_records[gi].get("bug_type")) == cat)
            ]
            y_sub = np.array([1 if int(tr_recs[k]["label"]) == 1 else 0 for k in sub_local], dtype=int)
            if len(np.unique(y_sub)) < 2:
                continue
            sp_clf = DefectSpecialistSuite._build_specialist_estimator(random_state)
            sp_clf.fit(X_tr[sub_local], y_sub)
            oof_spec[cat][va_idx] = sp_clf.predict_proba(X_va)[:, 1]

    dev_pairs: dict[str, dict[int, tuple[int, dict[str, Any]]]] = defaultdict(dict)
    for i, r in enumerate(dev_records):
        if r.get("pair_id"):
            dev_pairs[str(r["pair_id"])][int(r["label"])] = (i, r)

    cln_idx = [i for i, r in enumerate(dev_records) if int(r["label"]) == 0]
    cat_results: list[dict[str, Any]] = []
    for cat in CANONICAL_DEFECT_CATEGORIES:
        pos_idx = [i for i, r in enumerate(dev_records) if int(r["label"]) == 1 and str(r.get("bug_type")) == cat]
        ev_all = pos_idx + cln_idx
        y_all = np.array([1] * len(pos_idx) + [0] * len(cln_idx), dtype=int)
        cat_pairs = [
            (d[1][0], d[0][0])
            for d in dev_pairs.values()
            if 1 in d and 0 in d and str(d[1][1].get("bug_type")) == cat
        ]
        ev_pair = [ib for ib, _ in cat_pairs] + [ifx for _, ifx in cat_pairs]
        y_pair = np.array([1] * len(cat_pairs) + [0] * len(cat_pairs), dtype=int)

        cat_results.append(
            {
                "category": cat,
                "dev_positive_count": len(pos_idx),
                "dev_complete_pairs": len(cat_pairs),
                "generalist_roc_vs_all_clean": round(float(roc_auc_score(y_all, oof_gen[ev_all])), 4),
                "specialist_roc_vs_all_clean": round(float(roc_auc_score(y_all, oof_spec[cat][ev_all])), 4),
                "generalist_roc_vs_pair_fix": round(float(roc_auc_score(y_pair, oof_gen[ev_pair])), 4) if cat_pairs else None,
                "specialist_roc_vs_pair_fix": round(float(roc_auc_score(y_pair, oof_spec[cat][ev_pair])), 4) if cat_pairs else None,
                "generalist_pair_rank_acc": round(float(np.mean([oof_gen[ib] > oof_gen[ifx] for ib, ifx in cat_pairs])), 4) if cat_pairs else None,
                "specialist_pair_rank_acc": round(float(np.mean([oof_spec[cat][ib] > oof_spec[cat][ifx] for ib, ifx in cat_pairs])), 4) if cat_pairs else None,
            }
        )
    return {"dev_sample_count": len(dev_records), "categories": cat_results}


def run_v7_diagnostic_audit(
    config: AppConfig | None = None,
    include_dev_specialist_cv: bool = False,
) -> dict[str, Any]:
    """Execute full read-only diagnostic audit over frozen v7.0.0 and real_world_eval_v7.0.0."""
    cfg = config or load_config()
    bundle = load_model_bundle(model_path_or_version="v7_lo_N_20261207_124708", config=cfg)
    est = bundle["estimator"]
    scaler = est.named_steps.get("maxabsscaler") if hasattr(est, "named_steps") else None

    v7_recs, _ = load_dataset_records_from_db("v7.0.0", cfg)
    rw_recs, _ = load_dataset_records_from_db("real_world_eval_v7.0.0", cfg)

    dev_recs = [r for r in v7_recs if r.get("split_partition") == "dev"]
    test_recs = [r for r in v7_recs if r.get("split_partition") == "independent_test"]
    hn_recs = [r for r in v7_recs if r.get("split_partition") == "hard_negative_test"]

    X_test, p_test, yp_test, ov_test = _score_bundle(bundle, test_recs)
    _, p_hn, yp_hn, ov_hn = _score_bundle(bundle, hn_recs)
    X_rw, p_rw, yp_rw, ov_rw = _score_bundle(bundle, rw_recs)

    report: dict[str, Any] = {
        "model_summary": {
            "model_version": bundle.get("model_version"),
            "algorithm": bundle.get("algorithm"),
            "calibration_method": bundle.get("calibration_method"),
            "decision_threshold": bundle.get("decision_threshold"),
            "validated_hybrid_rules": bundle.get("validated_hybrid_rules"),
            "has_defect_specialists": bundle.get("defect_specialists") is not None,
            "feature_count": len(bundle["feature_pipeline"].get_feature_names()),
            "hybrid_rule_overrides_fired": {
                "independent_test": ov_test,
                "hard_negative_test": ov_hn,
                "real_world_eval_v7": ov_rw,
            },
        },
        "label_reliability": {
            "v7.0.0": audit_label_reliability(v7_recs),
            "real_world_eval_v7.0.0": audit_label_reliability(rw_recs),
        },
        "semantic_completeness": {
            "dev": audit_semantic_completeness(dev_recs),
            "independent_test": audit_semantic_completeness(test_recs, yp_test),
            "hard_negative_test": audit_semantic_completeness(hn_recs, yp_hn),
            "real_world_eval_v7.0.0": audit_semantic_completeness(rw_recs, yp_rw),
        },
        "error_analysis": {
            "independent_test": audit_error_concentration(test_recs, p_test, yp_test),
            "real_world_eval_v7.0.0": audit_error_concentration(rw_recs, p_rw, yp_rw),
        },
        "near_twin_analysis": {
            "independent_test": analyze_near_twin_pairs(test_recs, X_test, p_test, yp_test, scaler=scaler),
            "real_world_eval_v7.0.0": analyze_near_twin_pairs(rw_recs, X_rw, p_rw, yp_rw, scaler=scaler),
        },
    }
    if include_dev_specialist_cv:
        report["specialist_vs_generalist_dev"] = audit_specialist_vs_generalist_dev(dev_recs, cfg)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only v7.0.0 diagnostic audit runner.")
    parser.add_argument("--include-dev-cv", action="store_true", help="Re-run leak-free 5-fold dev specialist vs generalist CV audit.")
    parser.add_argument("--json-out", type=Path, default=None, help="Optional scratch file path to write JSON report.")
    args = parser.parse_args(argv)

    report = run_v7_diagnostic_audit(include_dev_specialist_cv=args.include_dev_cv)
    text = json.dumps(report, indent=2)
    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
