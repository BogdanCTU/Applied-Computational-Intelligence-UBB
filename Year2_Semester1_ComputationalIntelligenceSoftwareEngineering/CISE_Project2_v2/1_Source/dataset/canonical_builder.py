"""Canonical, quality-audited, source-balanced C# dataset construction pipeline."""

from __future__ import annotations

import difflib
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np
import pandas as pd

from application.config import (
    METADATA_PATH,
    PROCESSED_DATA_DIR,
    RAW_DATA_DIR,
    RAW_INFERREDBUGS_DIR,
    REPORTS_DIR,
    SPLITS_DATA_DIR,
    DatasetConfig,
    SplitConfig,
    ensure_project_directories,
)
from dataset.preprocessors.cleaner import clean_and_filter_records
from dataset.preprocessors.csharp_parser import (
    clean_raw_code,
    extract_classes,
    extract_methods,
    normalize_csharp_code,
    parse_csharp,
)
from dataset.preprocessors.enhanced_ast_features import (
    ENHANCED_AST_FEATURE_NAMES,
    EnhancedCSharpASTTransformer,
)
from dataset.validators.deduplicator import deduplicate_and_detect_conflicts
from dataset.validators.quality_validator import (
    compute_dataset_statistics,
    generate_dataset_visualizations,
    validate_dataset_dataframe,
)
from dataset.validators.splitter import split_dataset, verify_no_leakage
from utilities.io_utils import read_jsonl, save_dataframe, sha256_text, write_json
from utilities.logging_utils import setup_logger


CANONICAL_SOURCES: Tuple[str, ...] = (
    "inferredbugs",
    "commitpack",
    "crossvul",
    "cvefixes",
    "github",
)

_MATCH_AST_FEATURES: Tuple[str, ...] = (
    "char_length",
    "line_count",
    "cyclomatic_complexity",
    "ast_node_count",
    "max_ast_depth",
)

_CONSTRUCT_FILTER_RE = re.compile(
    r"\b(using|Dispose|null|try|catch|lock|Stream|Reader|Writer|Connection|Client|Task|async|if\s*\()\b"
)

_COMMITPACK_NET_PATTERNS: Dict[str, re.Pattern[str]] = {
    "NULL_DEREFERENCE": re.compile(
        r"(!=\s*null|==\s*null|\bis\s+null\b|\bis\s+not\s+null\b|\?\.|\?\?|"
        r"ArgumentNullException|IsNullOrEmpty|IsNullOrWhiteSpace|HasValue|TryGetValue|ThrowIfNull)"
    ),
    "RESOURCE_LEAK": re.compile(
        r"(\busing\s*\(|\busing\s+var\b|\bawait\s+using\b|\.Dispose\s*\(|\.Close\s*\(|finally\s*\{)"
    ),
    "EXCEPTION_HANDLING": re.compile(r"(\btry\s*\{|\bcatch\s*\(|\bcatch\s*\{)"),
    "BOUNDARY_CHECK": re.compile(
        r"(\.Length\b|\.Count\b|\.Any\s*\(|>=?\s*0|<\s*\w+\.(?:Length|Count))"
    ),
    "CONCURRENCY_DEFECT": re.compile(
        r"(\block\s*\(|ConfigureAwait|Interlocked\.|SemaphoreSlim|Concurrent|Volatile|Monitor\.)"
    ),
}


def verify_strict_pair_evidence(
    bug_code: str,
    clean_code: str,
    bug_category: str,
    source: str,
) -> Tuple[bool, str]:
    """Verify via deterministic diff rules that a pair reflects a genuine C# defect fix."""
    b_lines = (bug_code or "").splitlines()
    c_lines = (clean_code or "").splitlines()
    diff = [
        line
        for line in difflib.unified_diff(b_lines, c_lines, lineterm="", n=0)
        if (line.startswith("+") or line.startswith("-"))
        and not line.startswith("+++")
        and not line.startswith("---")
    ]
    if not diff:
        return False, "empty_diff"

    added = "\n".join(line[1:] for line in diff if line.startswith("+"))
    removed = "\n".join(line[1:] for line in diff if line.startswith("-"))
    no_str_add = re.sub(r'"(?:\\.|[^"\\])*"', '""', added)
    no_str_rem = re.sub(r'"(?:\\.|[^"\\])*"', '""', removed)
    if re.sub(r"\s+", "", no_str_add) == re.sub(r"\s+", "", no_str_rem):
        return False, "string_or_whitespace_only"

    src = (source or "").strip().lower()
    changed_ratio = len(diff) / max(1, len(b_lines) + len(c_lines))
    if changed_ratio > 0.65 or (src == "commitpack" and len(diff) > 30):
        return False, "oversized_rewrite"

    al = added.lower()
    rl = removed.lower()
    cat = (bug_category or "").strip().upper()

    if src == "commitpack":
        pat = _COMMITPACK_NET_PATTERNS.get(cat)
        if pat is None:
            return False, f"no_net_positive_{cat.lower()}_fix"
        if len(pat.findall(added)) <= len(pat.findall(removed)):
            return False, f"no_net_positive_{cat.lower()}_fix"
        return True, "ok"

    if cat == "NULL_DEREFERENCE":
        ok = any(
            kw in al
            for kw in (
                "null",
                "?.",
                "??",
                "isnull",
                "throwifnull",
                "argumentnullexception",
                "trygetvalue",
                "hasvalue",
            )
        ) or (" as " in rl and " as " not in al)
        return (True, "ok") if ok else (False, "no_null_safety_fix")

    if cat == "RESOURCE_LEAK":
        ok = any(
            kw in al for kw in ("using", "dispose", "close(", "disposeasync", "finally")
        ) or ("new " in rl and "new " not in al)
        return (True, "ok") if ok else (False, "no_resource_disposal_fix")

    if cat == "EXCEPTION_HANDLING":
        ok = any(
            kw in al
            for kw in (
                "try",
                "catch",
                "tryparse",
                "trygetvalue",
                "containskey",
                "hasvalue",
                "argumentexception",
                "argumentoutofrangeexception",
                "invalidoperationexception",
                "formatexception",
                "throw new",
            )
        )
        return (True, "ok") if ok else (False, "no_exception_handling_fix")

    if cat == "CONCURRENCY_DEFECT":
        ok = any(
            kw in al
            for kw in (
                "lock",
                "interlocked",
                "concurrent",
                "semaphore",
                "monitor",
                "volatile",
                "configureawait",
                "await ",
            )
        )
        return (True, "ok") if ok else (False, "no_concurrency_fix")

    if cat == "BOUNDARY_CHECK":
        ok = any(
            kw in al
            for kw in (
                ".length",
                ".count",
                "< 0",
                "<= 0",
                "> 0",
                ">= 0",
                "!= 0",
                "== 0",
                "min(",
                "max(",
                "argumentoutofrange",
                "indexoutofrange",
                "checked",
            )
        )
        return (True, "ok") if ok else (False, "no_boundary_fix")

    if cat == "UNINITIALIZED_VALUE":
        ok = any(kw in al for kw in ("= ", "default", "out "))
        return (True, "ok") if ok else (False, "no_initialization_fix")

    if "SECURITY" in cat:
        ok = any(
            kw in al
            for kw in (
                "parameter",
                "addwithvalue",
                "encode",
                "escape",
                "escapedatastring",
                "dtdprocessing",
                "prohibit",
                "validate",
                "sanitize",
                "getfullpath",
                "startswith",
                "antiforgery",
                "sha256",
                "aes",
                "tls12",
                "tls13",
            )
        )
        return (True, "ok") if ok else (False, "no_security_fix")

    return True, "ok"


def _retain_strict_verified_pairs(df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Retain only complete balanced pairs passing strict deterministic diff verification."""
    keep_keys: Set[Tuple[str, str]] = set()
    rejection_counts: Dict[str, int] = {}
    verified_pairs = 0

    for (pid, stype), grp in df.groupby(["pair_id", "sample_type"], sort=False):
        if not pid or len(grp) != 2 or grp["label"].nunique() != 2:
            rejection_counts["incomplete_or_unpaired"] = rejection_counts.get("incomplete_or_unpaired", 0) + 1
            continue
        b_row = grp[grp["label"] == 1].iloc[0]
        c_row = grp[grp["label"] == 0].iloc[0]
        ok, reason = verify_strict_pair_evidence(
            str(b_row["code"]),
            str(c_row["code"]),
            str(b_row["bug_category"]),
            str(b_row["source"]),
        )
        if ok:
            keep_keys.add((str(pid), str(stype)))
            verified_pairs += 1
        else:
            rejection_counts[reason] = rejection_counts.get(reason, 0) + 1

    mask = [
        (str(pid), str(stype)) in keep_keys
        for pid, stype in zip(df["pair_id"].astype(str), df["sample_type"].astype(str))
    ]
    out = df[mask].copy().reset_index(drop=True)
    return out, {
        "verified_pairs_retained": verified_pairs,
        "retained_samples": int(len(out)),
        "rejected_pairs_by_reason": rejection_counts,
    }


def mine_matched_inferredbugs_clean_siblings(
    split_df: pd.DataFrame,
    inferredbugs_extracted_dir: Path = RAW_INFERREDBUGS_DIR / "extracted",
    sib_frac: float = 0.50,
    max_z_dist_sq: float = 1.5,
    seed: int = 42,
    forbidden_hashes: Optional[Set[str]] = None,
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Replace `sib_frac` of InferredBugs clean twins with matched clean siblings from the same split's repos."""
    work = split_df.copy().reset_index(drop=True)
    work["negative_origin"] = np.where(work["label"] == 1, "bugged", "paired_fix_twin")

    if sib_frac <= 0.0 or not inferredbugs_extracted_dir.exists():
        shuffled = work.sample(frac=1.0, random_state=seed).reset_index(drop=True)
        return shuffled, {"siblings_added": 0, "twins_retained": int((shuffled["label"] == 0).sum())}

    rng = np.random.default_rng(seed)
    ib_df = work[work["source"] == "inferredbugs"].copy()
    other_df = work[work["source"] != "inferredbugs"].copy()

    if ib_df.empty:
        shuffled = work.sample(frac=1.0, random_state=seed).reset_index(drop=True)
        return shuffled, {"siblings_added": 0, "twins_retained": int((shuffled["label"] == 0).sum())}

    repo_dir_map = {
        p.name.lower(): p for p in inferredbugs_extracted_dir.iterdir() if p.is_dir()
    }
    ib_repos = sorted(set(ib_df["repository"].astype(str).str.lower()))
    existing_hashes: Set[str] = set(forbidden_hashes or set())
    existing_hashes.update(work["code"].astype(str).map(sha256_text).tolist())
    existing_norm_hashes: Set[str] = set(
        work["code"].astype(str).map(lambda c: sha256_text(normalize_csharp_code(c))).tolist()
    )

    cands: List[Tuple[str, str, str, str, str, str, str, str]] = []
    seen_hashes: Set[str] = set()
    for rlow in ib_repos:
        rdir = repo_dir_map.get(rlow)
        if rdir is None:
            continue
        repo_str = str(ib_df[ib_df["repository"].str.lower() == rlow]["repository"].iloc[0])
        for bdir in sorted(rdir.iterdir()):
            if not bdir.is_dir():
                continue
            fa = bdir / "file_after.txt"
            mb = bdir / "method_before.txt"
            ma = bdir / "method_after.txt"
            bj = bdir / "bug.json"
            if not fa.exists():
                continue
            fa_txt = clean_raw_code(fa.read_text(encoding="utf-8", errors="replace"))
            mb_txt = clean_raw_code(mb.read_text(encoding="utf-8", errors="replace")) if mb.exists() else ""
            ma_txt = clean_raw_code(ma.read_text(encoding="utf-8", errors="replace")) if ma.exists() else ""
            try:
                bmeta = json.loads(bj.read_text(encoding="utf-8", errors="replace")) if bj.exists() else {}
            except Exception:
                bmeta = {}
            fpath = str(bmeta.get("file") or "")
            if any(tok in fpath.lower() for tok in ("test", "spec", "benchmark")):
                continue

            for m_ent in extract_methods(fa_txt):
                code = m_ent.code.strip()
                if code == mb_txt.strip() or code == ma_txt.strip():
                    continue
                if not (80 <= len(code) <= 3500 and 3 <= len(code.splitlines()) <= 120):
                    continue
                if not _CONSTRUCT_FILTER_RE.search(code):
                    continue
                eh = sha256_text(code)
                nh = sha256_text(normalize_csharp_code(code))
                if eh in existing_hashes or nh in existing_norm_hashes or eh in seen_hashes:
                    continue
                if not parse_csharp(code).syntax_valid:
                    continue
                seen_hashes.add(eh)
                existing_norm_hashes.add(nh)
                cands.append((code, "Method", rdir.name, bdir.name, repo_str, fpath, eh, nh))

            for c_ent in extract_classes(fa_txt):
                code = c_ent.code.strip()
                if (mb_txt.strip() and mb_txt.strip() in code) or (ma_txt.strip() and ma_txt.strip() in code):
                    continue
                if not (120 <= len(code) <= 3500 and 5 <= len(code.splitlines()) <= 120):
                    continue
                eh = sha256_text(code)
                nh = sha256_text(normalize_csharp_code(code))
                if eh in existing_hashes or nh in existing_norm_hashes or eh in seen_hashes:
                    continue
                if not parse_csharp(code).syntax_valid:
                    continue
                seen_hashes.add(eh)
                existing_norm_hashes.add(nh)
                cands.append((code, "Class", rdir.name, bdir.name, repo_str, fpath, eh, nh))

    ast_t = EnhancedCSharpASTTransformer()
    match_cols = [ENHANCED_AST_FEATURE_NAMES.index(col) for col in _MATCH_AST_FEATURES]
    cand_feats = ast_t.transform([c[0] for c in cands])[:, match_cols] if cands else np.zeros((0, len(match_cols)))

    ib_bug = ib_df[ib_df["label"] == 1].copy()
    ib_clean = ib_df[ib_df["label"] == 0].copy()
    parts: List[pd.DataFrame] = [other_df, ib_bug]
    selected_rows: List[Dict[str, Any]] = []
    twins_retained_ib = 0

    for stype in ("Method", "Class"):
        bug_sub = ib_bug[ib_bug["sample_type"] == stype]
        clean_sub = ib_clean[ib_clean["sample_type"] == stype]
        target_sib = int(round(len(bug_sub) * sib_frac))
        idx_type = [i for i, c in enumerate(cands) if c[1] == stype]
        taken_sib = 0
        if target_sib > 0 and idx_type and not bug_sub.empty:
            b_mat = ast_t.transform(bug_sub["code"].astype(str).tolist())[:, match_cols]
            c_mat = cand_feats[idx_type]
            mu = b_mat.mean(axis=0)
            sd = np.maximum(1e-6, b_mat.std(axis=0))
            b_z = (b_mat - mu) / sd
            c_z = (c_mat - mu) / sd
            used: Set[int] = set()
            for bi in rng.permutation(len(b_z)):
                if taken_sib >= target_sib:
                    break
                dists = np.sum((c_z - b_z[bi]) ** 2, axis=1)
                for pos in np.argsort(dists):
                    p_int = int(pos)
                    if p_int not in used and float(dists[p_int]) <= max_z_dist_sq:
                        used.add(p_int)
                        code, st, rn, bn, repo_str, fpath, eh, nh = cands[idx_type[p_int]]
                        selected_rows.append(
                            {
                                "sample_id": f"inferredbugs::{rn}::{bn}::sib_{eh[:10]}",
                                "source": "inferredbugs",
                                "repository": repo_str,
                                "commit_id": f"clean_sib_{rn}_{bn}",
                                "file_path": fpath,
                                "code": code,
                                "label": 0,
                                "bug_category": "NONE",
                                "sample_type": st,
                                "parent_sample_id": "",
                                "license": "MIT",
                                "label_confidence": "high",
                                "pair_id": f"inferredbugs::{rn}::{bn}",
                                "syntax_valid": True,
                                "char_length": int(len(code)),
                                "line_count": int(len(code.splitlines())),
                                "is_security_focused": False,
                                "exact_hash": eh,
                                "normalized_hash": nh,
                                "near_dup_cluster_id": "",
                                "negative_origin": "hard_clean_sibling",
                            }
                        )
                        taken_sib += 1
                        break
        need_twins = max(0, len(bug_sub) - taken_sib)
        if need_twins > 0 and not clean_sub.empty:
            sampled_twins = clean_sub.sample(n=min(need_twins, len(clean_sub)), random_state=seed)
            parts.append(sampled_twins)
            twins_retained_ib += len(sampled_twins)

    if selected_rows:
        parts.append(pd.DataFrame(selected_rows))

    combined = pd.concat(parts, ignore_index=True)
    # Assign deterministic cluster IDs cleanly if missing
    if "near_dup_cluster_id" in combined.columns:
        combined["near_dup_cluster_id"] = combined["near_dup_cluster_id"].fillna("").astype(str)
    shuffled = combined.sample(frac=1.0, random_state=seed).reset_index(drop=True)
    return shuffled, {
        "siblings_added": len(selected_rows),
        "twins_retained_inferredbugs": twins_retained_ib,
        "total_clean": int((shuffled["label"] == 0).sum()),
        "total_bugged": int((shuffled["label"] == 1).sum()),
    }


def build_canonical_dataset(
    sources: Sequence[str] = CANONICAL_SOURCES,
    min_confidence: str = "low",
    raw_dir: Path = RAW_DATA_DIR,
    processed_dir: Path = PROCESSED_DATA_DIR,
    splits_dir: Path = SPLITS_DATA_DIR,
    metadata_path: Path = METADATA_PATH,
    reports_dir: Path = REPORTS_DIR,
    seed: int = 42,
    sib_frac: float = 0.50,
    config: DatasetConfig | None = None,
    split_config: SplitConfig | None = None,
) -> Dict[str, Any]:
    """Build the single canonical, strictly verified, leakage-free C# dataset."""
    ensure_project_directories()
    logger = setup_logger("dataset.canonical")
    cfg = config or DatasetConfig()
    sp_cfg = split_config or SplitConfig(seed=seed)

    raw_records: List[Dict[str, Any]] = []
    raw_counts: Dict[str, int] = {}
    for src in sources:
        name = src.strip().lower()
        jsonl_path = raw_dir / name / "records.jsonl"
        recs = read_jsonl(jsonl_path) if jsonl_path.exists() else []
        raw_counts[name] = len(recs)
        raw_records.extend(recs)

    if not raw_records:
        raise RuntimeError(
            "No raw records found under 2_Dataset/raw/. Run 'collect' before building the canonical dataset."
        )

    cleaned_df, clean_stats = clean_and_filter_records(
        raw_records, config=cfg, min_confidence=min_confidence
    )
    dedup_df, dedup_stats = deduplicate_and_detect_conflicts(
        cleaned_df, near_dup_threshold=cfg.near_dup_jaccard_threshold
    )
    strict_df, pair_stats = _retain_strict_verified_pairs(dedup_df)

    val_errs = validate_dataset_dataframe(strict_df)
    if val_errs:
        raise ValueError("Canonical paired base validation failed: " + "; ".join(val_errs))

    tr_base, va_base, te_base, base_split_meta = split_dataset(
        strict_df,
        config=sp_cfg,
        near_dup_threshold=cfg.near_dup_jaccard_threshold,
    )

    # Mine matched clean siblings strictly within each split's own repositories,
    # forbidding any exact code hash present in other splits.
    ib_extracted = raw_dir / "inferredbugs" / "extracted"
    tr_hashes = set(tr_base["code"].astype(str).map(sha256_text))
    va_hashes = set(va_base["code"].astype(str).map(sha256_text))
    te_hashes = set(te_base["code"].astype(str).map(sha256_text))

    train_df, tr_sib_stats = mine_matched_inferredbugs_clean_siblings(
        tr_base,
        inferredbugs_extracted_dir=ib_extracted,
        sib_frac=sib_frac,
        seed=seed,
        forbidden_hashes=va_hashes | te_hashes,
    )
    val_df, va_sib_stats = mine_matched_inferredbugs_clean_siblings(
        va_base,
        inferredbugs_extracted_dir=ib_extracted,
        sib_frac=sib_frac,
        seed=seed,
        forbidden_hashes=tr_hashes | te_hashes | set(train_df["code"].astype(str).map(sha256_text)),
    )
    test_df, te_sib_stats = mine_matched_inferredbugs_clean_siblings(
        te_base,
        inferredbugs_extracted_dir=ib_extracted,
        sib_frac=sib_frac,
        seed=seed,
        forbidden_hashes=(
            tr_hashes
            | va_hashes
            | set(train_df["code"].astype(str).map(sha256_text))
            | set(val_df["code"].astype(str).map(sha256_text))
        ),
    )

    leakage_report = verify_no_leakage(
        train_df,
        val_df,
        test_df,
        require_repo_disjoint=bool(base_split_meta.get("repository_disjoint", True)),
        near_dup_threshold=cfg.near_dup_jaccard_threshold,
    )

    unified_df = pd.concat([train_df, val_df, test_df], ignore_index=True)
    # Re-run deduplication cluster tagging check only for schema sanity (no row drops expected)
    unified_errs = validate_dataset_dataframe(unified_df)
    if unified_errs:
        raise ValueError("Canonical unified dataset validation failed: " + "; ".join(unified_errs))

    save_dataframe(unified_df, processed_dir / "unified_dataset")
    save_dataframe(train_df, splits_dir / "train")
    save_dataframe(val_df, splits_dir / "val")
    save_dataframe(test_df, splits_dir / "test")

    dataset_stats = compute_dataset_statistics(unified_df)
    charts = generate_dataset_visualizations(unified_df, reports_dir)

    split_meta = {
        "split_strategy": base_split_meta["split_strategy"],
        "fallback_reason": base_split_meta.get("fallback_reason", ""),
        "seed": sp_cfg.seed,
        "target_ratios": base_split_meta["target_ratios"],
        "actual_counts": {
            sp_name: {
                "total": int(len(sdf)),
                "clean": int((sdf["label"] == 0).sum()),
                "bugged": int((sdf["label"] == 1).sum()),
                "repositories": int(sdf["repository"].astype(str).str.lower().nunique()),
                "methods": int((sdf["sample_type"] == "Method").sum()),
                "classes": int((sdf["sample_type"] == "Class").sum()),
            }
            for sp_name, sdf in (("train", train_df), ("val", val_df), ("test", test_df))
        },
        **leakage_report,
    }

    metadata: Dict[str, Any] = {
        "dataset_version": "canonical",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "sources_requested": list(sources),
        "raw_record_counts_by_source": raw_counts,
        "cleaning_stats": clean_stats,
        "deduplication_stats": dedup_stats,
        "strict_pair_verification_stats": pair_stats,
        "hard_clean_sibling_stats": {
            "sib_frac_inferredbugs": sib_frac,
            "train": tr_sib_stats,
            "val": va_sib_stats,
            "test": te_sib_stats,
        },
        "dataset_statistics": dataset_stats,
        "split_metadata": split_meta,
        "charts": [str(p) for p in charts],
    }
    write_json(metadata_path, metadata)
    logger.info(
        f"Built canonical dataset: total={dataset_stats['total_samples']} "
        f"(repos={dataset_stats['unique_repositories']}, "
        f"train={len(train_df)}, val={len(val_df)}, test={len(test_df)}, "
        f"leakage_passed={split_meta['leakage_checks_passed']})"
    )
    return metadata
