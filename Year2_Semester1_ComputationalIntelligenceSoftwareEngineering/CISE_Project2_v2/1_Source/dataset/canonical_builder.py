"""Canonical, quality-audited, source-balanced C# dataset construction pipeline."""

from __future__ import annotations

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
from dataset.validators.confounder_audit import run_confounder_audit
from dataset.validators.deduplicator import deduplicate_and_detect_conflicts
from dataset.validators.label_verifier import verify_bugfix_pair
from dataset.validators.provenance import (
    build_repository_url,
    canonicalize_repo_family,
    load_baseline_benchmark_exclusions,
    now_utc_iso,
)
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


def verify_strict_pair_evidence(
    bug_code: str,
    clean_code: str,
    bug_category: str,
    source: str,
) -> Tuple[bool, str]:
    """Verify via deterministic diff rules that a pair reflects a genuine C# defect fix."""
    res = verify_bugfix_pair(
        before_code=bug_code,
        after_code=clean_code,
        bug_category=bug_category,
        source=source,
    )
    return res.is_verified, res.reason


def _enrich_provenance_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Populate missing provenance columns cleanly on historical and newly mined records."""
    work = df.copy()
    if "repository_url" not in work.columns:
        work["repository_url"] = ""
    if "repo_family" not in work.columns:
        work["repo_family"] = ""
    if "parent_commit_sha" not in work.columns:
        work["parent_commit_sha"] = ""
    if "fixed_commit_sha" not in work.columns:
        work["fixed_commit_sha"] = ""
    if "entity_name" not in work.columns:
        work["entity_name"] = ""
    if "evidence_source" not in work.columns:
        work["evidence_source"] = ""
    if "evidence_url" not in work.columns:
        work["evidence_url"] = ""
    if "evidence_signals" not in work.columns:
        work["evidence_signals"] = ""
    if "extracted_at_utc" not in work.columns:
        work["extracted_at_utc"] = ""
    if "verification_status" not in work.columns:
        work["verification_status"] = "verified"

    repos = work["repository"].astype(str).tolist()
    sources = work["source"].astype(str).tolist()
    commits = work["commit_id"].astype(str).tolist()
    fams = work["repo_family"].fillna("").astype(str).tolist()
    urls = work["repository_url"].fillna("").astype(str).tolist()
    fixed_shas = work["fixed_commit_sha"].fillna("").astype(str).tolist()
    ev_srcs = work["evidence_source"].fillna("").astype(str).tolist()
    ev_urls = work["evidence_url"].fillna("").astype(str).tolist()
    ts_vals = work["extracted_at_utc"].fillna("").astype(str).tolist()
    now_str = now_utc_iso()

    for i, (repo, src, cid) in enumerate(zip(repos, sources, commits)):
        if not fams[i]:
            fams[i] = canonicalize_repo_family(repo)
        if not urls[i]:
            urls[i] = build_repository_url(repo, src)
        if not fixed_shas[i] and cid and not cid.startswith("clean_sib_"):
            fixed_shas[i] = cid
        if not ev_srcs[i]:
            ev_srcs[i] = f"{src}_verified_pair"
        if not ev_urls[i] and urls[i] and fixed_shas[i] and "/" in repo:
            ev_urls[i] = f"{urls[i]}/commit/{fixed_shas[i]}"
        if not ts_vals[i]:
            ts_vals[i] = now_str

    work["repo_family"] = fams
    work["repository_url"] = urls
    work["fixed_commit_sha"] = fixed_shas
    work["evidence_source"] = ev_srcs
    work["evidence_url"] = ev_urls
    work["extracted_at_utc"] = ts_vals
    work["verification_status"] = work["verification_status"].replace("", "verified").fillna("verified")
    return work


def _exclude_baseline_benchmark_records(df: pd.DataFrame) -> Tuple[pd.DataFrame, int]:
    """Exclude any repository, repo_family, or code snippet belonging to baseline_test_280."""
    ex = load_baseline_benchmark_exclusions()
    if df.empty or (not ex["repositories"] and not ex["exact_hashes"]):
        return df, 0

    repos_l = df["repository"].astype(str).str.strip().str.lower()
    fams_l = df["repo_family"].astype(str).str.strip().str.lower()
    eh = df["code"].astype(str).map(sha256_text)
    nh = df["code"].astype(str).map(lambda c: sha256_text(normalize_csharp_code(c)))

    keep_mask = ~(
        repos_l.isin(ex["repositories"])
        | fams_l.isin(ex["repo_families"])
        | eh.isin(ex["exact_hashes"])
        | nh.isin(ex["normalized_hashes"])
    )
    dropped = int((~keep_mask).sum())
    return df[keep_mask].copy().reset_index(drop=True), dropped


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


def _match_and_replace_clean_siblings_for_source(
    src_df: pd.DataFrame,
    cands: List[Dict[str, Any]],
    sib_frac: float,
    max_z_dist_sq: float,
    seed: int,
) -> Tuple[pd.DataFrame, int, int]:
    """Replace `sib_frac` of a source's clean twins with 5-feature-matched clean siblings."""
    if src_df.empty or sib_frac <= 0.0 or not cands:
        return src_df, 0, int((src_df["label"] == 0).sum())

    rng = np.random.default_rng(seed)
    ast_t = EnhancedCSharpASTTransformer()
    match_cols = [ENHANCED_AST_FEATURE_NAMES.index(col) for col in _MATCH_AST_FEATURES]
    cand_feats = ast_t.transform([c["code"] for c in cands])[:, match_cols]

    bug_df = src_df[src_df["label"] == 1].copy()
    clean_df = src_df[src_df["label"] == 0].copy()
    parts: List[pd.DataFrame] = [bug_df]
    selected_rows: List[Dict[str, Any]] = []
    twins_retained = 0

    for stype in ("Method", "Class"):
        bug_sub = bug_df[bug_df["sample_type"] == stype]
        clean_sub = clean_df[clean_df["sample_type"] == stype]
        target_sib = int(round(len(bug_sub) * sib_frac))
        idx_type = [i for i, c in enumerate(cands) if c["sample_type"] == stype]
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
                        row = dict(cands[idx_type[p_int]])
                        row["negative_origin"] = "hard_clean_sibling"
                        selected_rows.append(row)
                        taken_sib += 1
                        break

        need_twins = max(0, len(bug_sub) - taken_sib)
        if need_twins > 0 and not clean_sub.empty:
            sampled_twins = clean_sub.sample(n=min(need_twins, len(clean_sub)), random_state=seed)
            parts.append(sampled_twins)
            twins_retained += len(sampled_twins)

    if selected_rows:
        parts.append(pd.DataFrame(selected_rows))
    out = pd.concat(parts, ignore_index=True)
    return out, len(selected_rows), twins_retained


def mine_matched_clean_siblings(
    split_df: pd.DataFrame,
    inferredbugs_extracted_dir: Path = RAW_INFERREDBUGS_DIR / "extracted",
    commitpack_siblings_path: Optional[Path] = RAW_DATA_DIR / "commitpack" / "clean_siblings.jsonl",
    sib_frac_ib: float = 0.50,
    sib_frac_cp: float = 0.30,
    max_z_dist_sq: float = 1.5,
    seed: int = 42,
    forbidden_hashes: Optional[Set[str]] = None,
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Replace `sib_frac` of clean twins with 5-feature-matched clean siblings within same split repo families."""
    work = split_df.copy().reset_index(drop=True)
    work["negative_origin"] = np.where(work["label"] == 1, "bugged", "paired_fix_twin")

    existing_hashes: Set[str] = set(forbidden_hashes or set())
    existing_hashes.update(work["code"].astype(str).map(sha256_text).tolist())
    existing_norm_hashes: Set[str] = set(
        work["code"].astype(str).map(lambda c: sha256_text(normalize_csharp_code(c))).tolist()
    )

    ib_df = work[work["source"] == "inferredbugs"].copy()
    cp_df = work[work["source"] == "commitpack"].copy()
    other_df = work[~work["source"].isin(["inferredbugs", "commitpack"])].copy()

    # 1. InferredBugs siblings from extracted directories matching split repos
    ib_cands: List[Dict[str, Any]] = []
    if sib_frac_ib > 0.0 and not ib_df.empty and inferredbugs_extracted_dir.exists():
        repo_dir_map = {
            p.name.lower(): p for p in inferredbugs_extracted_dir.iterdir() if p.is_dir()
        }
        ib_repos = sorted(set(ib_df["repository"].astype(str).str.lower()))
        seen_hashes: Set[str] = set()
        for rlow in ib_repos:
            rdir = repo_dir_map.get(rlow)
            if rdir is None:
                continue
            repo_str = str(ib_df[ib_df["repository"].str.lower() == rlow]["repository"].iloc[0])
            repo_fam = canonicalize_repo_family(repo_str)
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
                    ib_cands.append(
                        {
                            "sample_id": f"inferredbugs::{rdir.name}::{bdir.name}::sib_{eh[:10]}",
                            "source": "inferredbugs",
                            "repository": repo_str,
                            "repo_family": repo_fam,
                            "repository_url": build_repository_url(repo_str, "inferredbugs"),
                            "commit_id": f"clean_sib_{rdir.name}_{bdir.name}",
                            "parent_commit_sha": "",
                            "fixed_commit_sha": "",
                            "file_path": fpath,
                            "entity_name": m_ent.name,
                            "code": code,
                            "label": 0,
                            "bug_category": "NONE",
                            "sample_type": "Method",
                            "parent_sample_id": "",
                            "license": "MIT",
                            "label_confidence": "high",
                            "pair_id": f"inferredbugs::{rdir.name}::{bdir.name}",
                            "syntax_valid": True,
                            "char_length": int(len(code)),
                            "line_count": int(len(code.splitlines())),
                            "is_security_focused": False,
                            "evidence_source": "inferredbugs_clean_sibling",
                            "evidence_url": "",
                            "evidence_signals": "untouched_method_in_clean_file",
                            "extracted_at_utc": now_utc_iso(),
                            "verification_status": "verified",
                            "exact_hash": eh,
                            "whitespace_hash": sha256_text(re.sub(r"\s+", " ", code).strip()),
                            "normalized_hash": nh,
                            "near_dup_cluster_id": "",
                        }
                    )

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
                    ib_cands.append(
                        {
                            "sample_id": f"inferredbugs::{rdir.name}::{bdir.name}::sibc_{eh[:10]}",
                            "source": "inferredbugs",
                            "repository": repo_str,
                            "repo_family": repo_fam,
                            "repository_url": build_repository_url(repo_str, "inferredbugs"),
                            "commit_id": f"clean_sib_{rdir.name}_{bdir.name}",
                            "parent_commit_sha": "",
                            "fixed_commit_sha": "",
                            "file_path": fpath,
                            "entity_name": c_ent.name,
                            "code": code,
                            "label": 0,
                            "bug_category": "NONE",
                            "sample_type": "Class",
                            "parent_sample_id": "",
                            "license": "MIT",
                            "label_confidence": "high",
                            "pair_id": f"inferredbugs::{rdir.name}::{bdir.name}",
                            "syntax_valid": True,
                            "char_length": int(len(code)),
                            "line_count": int(len(code.splitlines())),
                            "is_security_focused": False,
                            "evidence_source": "inferredbugs_clean_sibling",
                            "evidence_url": "",
                            "evidence_signals": "untouched_class_in_clean_file",
                            "extracted_at_utc": now_utc_iso(),
                            "verification_status": "verified",
                            "exact_hash": eh,
                            "whitespace_hash": sha256_text(re.sub(r"\s+", " ", code).strip()),
                            "normalized_hash": nh,
                            "near_dup_cluster_id": "",
                        }
                    )

    ib_out, ib_sibs, ib_twins = _match_and_replace_clean_siblings_for_source(
        ib_df, ib_cands, sib_frac=sib_frac_ib, max_z_dist_sq=max_z_dist_sq, seed=seed
    )

    # 2. CommitPack siblings strictly from this split's own repo families
    cp_cands: List[Dict[str, Any]] = []
    if (
        sib_frac_cp > 0.0
        and not cp_df.empty
        and commitpack_siblings_path is not None
        and commitpack_siblings_path.exists()
    ):
        cp_families = {
            str(f).strip().lower()
            for f in cp_df["repo_family"].astype(str).tolist()
            if str(f).strip()
        }
        ib_new_hashes = set(ib_out["code"].astype(str).map(sha256_text).tolist())
        existing_hashes.update(ib_new_hashes)
        seen_cp_h: Set[str] = set()
        for row in read_jsonl(commitpack_siblings_path):
            fam = str(row.get("repo_family") or canonicalize_repo_family(str(row.get("repository") or ""))).lower()
            if fam not in cp_families:
                continue
            code = clean_raw_code(str(row.get("code") or ""))
            if not code:
                continue
            eh = sha256_text(code)
            nh = sha256_text(normalize_csharp_code(code))
            if eh in existing_hashes or nh in existing_norm_hashes or eh in seen_cp_h:
                continue
            seen_cp_h.add(eh)
            existing_norm_hashes.add(nh)
            enriched = dict(row)
            enriched["code"] = code
            enriched["repo_family"] = fam
            enriched["char_length"] = int(len(code))
            enriched["line_count"] = int(len(code.splitlines()))
            enriched["exact_hash"] = eh
            enriched["whitespace_hash"] = sha256_text(re.sub(r"\s+", " ", code).strip())
            enriched["normalized_hash"] = nh
            enriched["near_dup_cluster_id"] = ""
            cp_cands.append(enriched)

    cp_out, cp_sibs, cp_twins = _match_and_replace_clean_siblings_for_source(
        cp_df, cp_cands, sib_frac=sib_frac_cp, max_z_dist_sq=max_z_dist_sq, seed=seed
    )

    combined = pd.concat([other_df, ib_out, cp_out], ignore_index=True)
    if "near_dup_cluster_id" in combined.columns:
        combined["near_dup_cluster_id"] = combined["near_dup_cluster_id"].fillna("").astype(str)
    shuffled = combined.sample(frac=1.0, random_state=seed).reset_index(drop=True)
    return shuffled, {
        "inferredbugs_siblings_added": ib_sibs,
        "inferredbugs_twins_retained": ib_twins,
        "commitpack_siblings_added": cp_sibs,
        "commitpack_twins_retained": cp_twins,
        "siblings_added": ib_sibs + cp_sibs,
        "total_clean": int((shuffled["label"] == 0).sum()),
        "total_bugged": int((shuffled["label"] == 1).sum()),
    }


# Keep backward-compatible alias name
mine_matched_inferredbugs_clean_siblings = mine_matched_clean_siblings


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
    sib_frac_commitpack: float = 0.30,
    exclude_baseline_benchmark: bool = True,
    run_confounders: bool = True,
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
    cleaned_df = _enrich_provenance_columns(cleaned_df)
    benchmark_dropped = 0
    if exclude_baseline_benchmark:
        cleaned_df, benchmark_dropped = _exclude_baseline_benchmark_records(cleaned_df)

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

    ib_extracted = raw_dir / "inferredbugs" / "extracted"
    cp_sib_path = raw_dir / "commitpack" / "clean_siblings.jsonl"
    tr_hashes = set(tr_base["code"].astype(str).map(sha256_text))
    va_hashes = set(va_base["code"].astype(str).map(sha256_text))
    te_hashes = set(te_base["code"].astype(str).map(sha256_text))

    train_df, tr_sib_stats = mine_matched_clean_siblings(
        tr_base,
        inferredbugs_extracted_dir=ib_extracted,
        commitpack_siblings_path=cp_sib_path,
        sib_frac_ib=sib_frac,
        sib_frac_cp=sib_frac_commitpack,
        seed=seed,
        forbidden_hashes=va_hashes | te_hashes,
    )
    val_df, va_sib_stats = mine_matched_clean_siblings(
        va_base,
        inferredbugs_extracted_dir=ib_extracted,
        commitpack_siblings_path=cp_sib_path,
        sib_frac_ib=sib_frac,
        sib_frac_cp=sib_frac_commitpack,
        seed=seed,
        forbidden_hashes=tr_hashes | te_hashes | set(train_df["code"].astype(str).map(sha256_text)),
    )
    test_df, te_sib_stats = mine_matched_clean_siblings(
        te_base,
        inferredbugs_extracted_dir=ib_extracted,
        commitpack_siblings_path=cp_sib_path,
        sib_frac_ib=sib_frac,
        sib_frac_cp=sib_frac_commitpack,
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
        check_baseline_benchmark=exclude_baseline_benchmark,
    )

    unified_df = pd.concat([train_df, val_df, test_df], ignore_index=True)
    unified_errs = validate_dataset_dataframe(unified_df)
    if unified_errs:
        raise ValueError("Canonical unified dataset validation failed: " + "; ".join(unified_errs))

    save_dataframe(unified_df, processed_dir / "unified_dataset")
    save_dataframe(train_df, splits_dir / "train")
    save_dataframe(val_df, splits_dir / "val")
    save_dataframe(test_df, splits_dir / "test")

    dataset_stats = compute_dataset_statistics(unified_df)
    charts = generate_dataset_visualizations(unified_df, reports_dir)

    confounder_summary: Dict[str, Any] = {}
    if run_confounders and len(train_df) >= 20 and len(val_df) >= 10:
        confounder_summary = run_confounder_audit(
            train_df=train_df,
            val_df=val_df,
            output_path=reports_dir / "confounder_audit.json",
            seed=seed,
        )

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
                "repo_families": int(sdf["repo_family"].astype(str).str.lower().nunique())
                if "repo_family" in sdf.columns
                else int(sdf["repository"].astype(str).str.lower().nunique()),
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
        "baseline_benchmark_records_excluded": benchmark_dropped,
        "deduplication_stats": dedup_stats,
        "strict_pair_verification_stats": pair_stats,
        "hard_clean_sibling_stats": {
            "sib_frac_inferredbugs": sib_frac,
            "sib_frac_commitpack": sib_frac_commitpack,
            "train": tr_sib_stats,
            "val": va_sib_stats,
            "test": te_sib_stats,
        },
        "dataset_statistics": dataset_stats,
        "split_metadata": split_meta,
        "confounder_audit_summary": confounder_summary,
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
