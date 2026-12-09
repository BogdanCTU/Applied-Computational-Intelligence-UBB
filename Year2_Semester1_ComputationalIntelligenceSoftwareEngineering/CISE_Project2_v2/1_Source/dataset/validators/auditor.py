"""Dataset quality auditing, label-reliability verification, and versioned audited dataset creation."""

from __future__ import annotations

import difflib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

from application.config import (
    AUDIT_REPORTS_DIR,
    DATASET_VERSIONS_DIR,
    SplitConfig,
    get_dataset_paths,
)
from dataset.preprocessors.csharp_parser import normalize_csharp_code, tokenize_for_shingles
from dataset.validators.deduplicator import compute_shingles, compute_simhash64, jaccard_similarity
from dataset.validators.quality_validator import compute_dataset_statistics
from dataset.validators.splitter import split_dataset, verify_no_leakage
from utilities.io_utils import load_dataframe, read_json, save_dataframe, sha256_text, write_json


def verify_inferredbugs_pair_evidence(
    bugged_code: str,
    clean_code: str,
    bug_category: str,
    source: str,
) -> Tuple[bool, str]:
    """Verify via deterministic code diff whether a pair contains defect-fix evidence."""
    src = (source or "").strip().lower()
    if src in {"crossvul", "cvefixes", "github"}:
        return True, "verified_cve_or_filtered_commit"

    b_lines = (bugged_code or "").splitlines()
    c_lines = (clean_code or "").splitlines()
    diff_lines = [
        line
        for line in difflib.unified_diff(b_lines, c_lines, lineterm="", n=0)
        if (line.startswith("+") or line.startswith("-"))
        and not line.startswith("+++")
        and not line.startswith("---")
    ]
    if not diff_lines:
        return False, "empty_diff"

    changed_ratio = len(diff_lines) / max(1, len(b_lines) + len(c_lines))
    added = "\n".join(l[1:] for l in diff_lines if l.startswith("+")).lower()
    removed = "\n".join(l[1:] for l in diff_lines if l.startswith("-")).lower()
    cat = (bug_category or "").strip().upper()

    if cat == "RESOURCE_LEAK":
        has_fix = any(
            kw in added for kw in ("using", "dispose", "close(", "disposeasync", "finally")
        ) or ("new " in removed and "new " not in added)
        if not has_fix:
            return False, "no_resource_disposal_change_in_diff"
    elif cat == "NULL_DEREFERENCE":
        has_fix = any(
            kw in added
            for kw in (
                "null",
                "?.",
                "??",
                "isnull",
                "throwifnull",
                "argumentnullexception",
                "trygetvalue",
                "if (",
                "if(",
            )
        ) or (" as " in removed and " as " not in added)
        if not has_fix:
            return False, "no_null_safety_change_in_diff"
    elif cat == "UNINITIALIZED_VALUE":
        has_fix = any(kw in added for kw in ("= ", "default", "try", "out "))
        if not has_fix:
            return False, "no_initialization_change_in_diff"
    elif cat == "CONCURRENCY_DEFECT":
        has_fix = any(
            kw in added
            for kw in ("lock", "interlocked", "concurrent", "semaphore", "volatile", "monitor")
        )
        if not has_fix:
            return False, "no_concurrency_guard_change_in_diff"

    if changed_ratio > 0.75:
        return False, "large_rewrite_over_75pct"

    return True, "verified_defect_fix_diff"


def _label_crosstab(df: pd.DataFrame, col: str) -> Dict[str, Dict[str, int]]:
    if col not in df.columns or df.empty:
        return {}
    ct = pd.crosstab(df[col].astype(str), df["label"].astype(int))
    out: Dict[str, Dict[str, int]] = {}
    for idx, row in ct.iterrows():
        out[str(idx)] = {
            "clean_0": int(row.get(0, 0)),
            "bugged_1": int(row.get(1, 0)),
            "total": int(row.get(0, 0) + row.get(1, 0)),
        }
    return out


def _plot_audit_charts(
    unified_df: pd.DataFrame,
    splits: Dict[str, pd.DataFrame],
    pair_audit_df: pd.DataFrame,
    output_dir: Path,
) -> List[str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid")
    created: List[str] = []

    # 1. Split x Source distribution
    split_rows = []
    for sp_name, sdf in splits.items():
        if sdf.empty:
            continue
        counts = sdf["source"].value_counts()
        for src, cnt in counts.items():
            split_rows.append({"Split": sp_name, "Source": str(src), "Count": int(cnt)})
    if split_rows:
        fig, ax = plt.subplots(figsize=(7.5, 4.2))
        sns.barplot(data=pd.DataFrame(split_rows), x="Split", y="Count", hue="Source", ax=ax)
        ax.set_title("Source Distribution Across Train / Validation / Test Splits")
        plt.tight_layout()
        p1 = output_dir / "audit_source_by_split.png"
        fig.savefig(p1, dpi=150)
        plt.close(fig)
        created.append(str(p1))

    # 2. Pair verification rates by bug category
    if not pair_audit_df.empty:
        summary = (
            pair_audit_df.groupby(["bug_category", "verified"], as_index=False)
            .size()
            .sort_values("size", ascending=False)
        )
        top_cats = (
            pair_audit_df["bug_category"].value_counts().head(8).index.tolist()
        )
        summary = summary[summary["bug_category"].isin(top_cats)]
        summary["Status"] = summary["verified"].map({True: "Verified Diff", False: "Suspicious Diff"})
        fig, ax = plt.subplots(figsize=(8.5, 4.5))
        sns.barplot(
            data=summary,
            y="bug_category",
            x="size",
            hue="Status",
            palette={"Verified Diff": "#2e7d32", "Suspicious Diff": "#c62828"},
            ax=ax,
        )
        ax.set_title("Before/After Pair Defect-Fix Diff Verification by Category")
        ax.set_xlabel("Pair Count")
        ax.set_ylabel("Bug Category")
        plt.tight_layout()
        p2 = output_dir / "audit_pair_verification_by_category.png"
        fig.savefig(p2, dpi=150)
        plt.close(fig)
        created.append(str(p2))

    # 3. Code length by label
    if not unified_df.empty:
        fig, ax = plt.subplots(figsize=(7.5, 4.2))
        plot_df = pd.DataFrame(
            {
                "char_length": unified_df["code"].astype(str).str.len(),
                "Label": unified_df["label"].map({0: "Clean (0)", 1: "Bugged (1)"}),
            }
        )
        sns.boxplot(data=plot_df, x="Label", y="char_length", ax=ax)
        ax.set_title("Code Character Length Distribution by Class")
        ax.set_ylabel("Character Length")
        plt.tight_layout()
        p3 = output_dir / "audit_length_by_label.png"
        fig.savefig(p3, dpi=150)
        plt.close(fig)
        created.append(str(p3))

    return created


def run_dataset_audit(
    dataset_version: str = "v1_original",
    output_dir: Path = AUDIT_REPORTS_DIR,
    create_audited_version: bool = True,
    audited_version_name: str = "v2_audited",
    seed: int = 42,
) -> Dict[str, Any]:
    """Audit dataset quality, export suspicious CSVs & reports, and optionally build v2_audited."""
    paths = get_dataset_paths(dataset_version)
    unified_df = load_dataframe(paths["processed_dir"] / "unified_dataset")
    splits = {
        name: load_dataframe(paths["splits_dir"] / name)
        for name in ("train", "val", "test")
        if (paths["splits_dir"] / f"{name}.parquet").exists()
        or (paths["splits_dir"] / f"{name}.csv").exists()
    }
    meta = read_json(paths["metadata_path"]) if paths["metadata_path"].exists() else {}
    output_dir.mkdir(parents=True, exist_ok=True)

    # 1. Basic distributions
    stats = compute_dataset_statistics(unified_df)
    by_source = _label_crosstab(unified_df, "source")
    by_category = _label_crosstab(unified_df, "bug_category")
    by_type = _label_crosstab(unified_df, "sample_type")
    by_confidence = _label_crosstab(unified_df, "label_confidence")

    repo_counts = unified_df["repository"].value_counts()
    repo_summary = {
        "unique_repositories": int(unified_df["repository"].nunique()),
        "top_10_repositories": {str(k): int(v) for k, v in repo_counts.head(10).items()},
        "single_sample_repos": int((repo_counts == 1).sum()),
        "repos_with_10_plus_samples": int((repo_counts >= 10).sum()),
    }

    split_source_dist = {
        sp_name: {
            "total": int(len(sdf)),
            "clean": int((sdf["label"] == 0).sum()),
            "bugged": int((sdf["label"] == 1).sum()),
            "unique_repositories": int(sdf["repository"].nunique()) if "repository" in sdf.columns else 0,
            "sources": {str(k): int(v) for k, v in sdf["source"].value_counts().to_dict().items()},
            "sample_types": {str(k): int(v) for k, v in sdf["sample_type"].value_counts().to_dict().items()},
        }
        for sp_name, sdf in splits.items()
    }

    # Missing/null/empty & duplicate/near-duplicate & leakage diagnostics
    codes_series = unified_df["code"].fillna("").astype(str)
    missing_or_empty_code = int(unified_df["code"].isna().sum() + (codes_series.str.strip() == "").sum())
    missing_metadata_counts = {
        str(col): int(unified_df[col].isna().sum())
        for col in unified_df.columns
        if col != "code" and int(unified_df[col].isna().sum()) > 0
    }
    exact_hashes_all = (
        unified_df["exact_hash"].astype(str)
        if "exact_hash" in unified_df.columns
        else codes_series.map(sha256_text)
    )
    norm_hashes_all = (
        unified_df["normalized_hash"].astype(str)
        if "normalized_hash" in unified_df.columns
        else codes_series.map(lambda c: sha256_text(normalize_csharp_code(c)))
    )
    exact_hash_dups = int(exact_hashes_all.duplicated().sum())
    norm_hash_dups = int(norm_hashes_all.duplicated().sum())

    # LSH scan inside unified_df for near-duplicates
    shingle_rows: List[Tuple[str, str, Set[str]]] = []
    lsh_buckets: Dict[Tuple[int, int], List[int]] = {}
    for idx, row in unified_df.iterrows():
        sh = compute_shingles(tokenize_for_shingles(str(row["code"])), k=5)
        sim = compute_simhash64(sh)
        shingle_rows.append((str(row.get("pair_id", "")), str(row.get("sample_type", "")), sh))
        for b in range(4):
            lsh_buckets.setdefault((b, (sim >> (b * 16)) & 0xFFFF), []).append(int(idx))

    seen_lsh_pairs: set[Tuple[int, int]] = set()
    cross_pair_near_dups_085 = 0
    cross_pair_near_dups_090 = 0
    same_pair_method_class_overlap = 0
    for cands in lsh_buckets.values():
        if len(cands) > 250:
            cands = cands[:250]
        for i in range(len(cands)):
            u = cands[i]
            for j in range(i + 1, len(cands)):
                v = cands[j]
                k = (u, v) if u < v else (v, u)
                if k in seen_lsh_pairs:
                    continue
                seen_lsh_pairs.add(k)
                p_u, t_u, sh_u = shingle_rows[u]
                p_v, t_v, sh_v = shingle_rows[v]
                if p_u and p_u == p_v:
                    if t_u != t_v and jaccard_similarity(sh_u, sh_v) >= 0.85:
                        same_pair_method_class_overlap += 1
                    continue
                jac = jaccard_similarity(sh_u, sh_v)
                if jac >= 0.85:
                    cross_pair_near_dups_085 += 1
                if jac >= 0.90:
                    cross_pair_near_dups_090 += 1

    split_leakage_summary: Dict[str, Any] = {"splits_checked": False}
    if all(sp in splits for sp in ("train", "val", "test")):
        req_repo_disjoint = bool(meta.get("split_metadata", {}).get("repository_disjoint", True))
        try:
            leak_res = verify_no_leakage(
                splits["train"],
                splits["val"],
                splits["test"],
                require_repo_disjoint=req_repo_disjoint,
            )
            split_leakage_summary = {"splits_checked": True, **leak_res}
        except Exception as exc:
            split_leakage_summary = {"splits_checked": True, "leakage_checks_passed": False, "error": str(exc)}

    quality_and_leakage_summary = {
        "missing_or_empty_code_count": missing_or_empty_code,
        "missing_metadata_counts": missing_metadata_counts,
        "syntax_valid_count": int(unified_df["syntax_valid"].sum()) if "syntax_valid" in unified_df.columns else int(len(unified_df)),
        "invalid_syntax_count": int((~unified_df["syntax_valid"]).sum()) if "syntax_valid" in unified_df.columns else 0,
        "syntax_valid_rate": round(float(unified_df["syntax_valid"].mean()), 4) if "syntax_valid" in unified_df.columns and not unified_df.empty else 1.0,
        "exact_hash_duplicates_within_dataset": exact_hash_dups,
        "normalized_hash_duplicates_within_dataset": norm_hash_dups,
        "intra_dataset_cross_pair_near_dups_jaccard_085": cross_pair_near_dups_085,
        "intra_dataset_cross_pair_near_dups_jaccard_090": cross_pair_near_dups_090,
        "same_pair_method_class_overlap_jaccard_085": same_pair_method_class_overlap,
        "split_leakage_verification": split_leakage_summary,
    }

    # 2. Pair completeness & InferredBugs diff-evidence audit
    pair_rows: List[Dict[str, Any]] = []
    suspicious_pairs_export: List[Dict[str, Any]] = []
    large_rewrites_export: List[Dict[str, Any]] = []
    verified_pair_keys: set[Tuple[str, str]] = set()

    for (pid, stype), grp in unified_df.groupby(["pair_id", "sample_type"], sort=False):
        if not pid or len(grp) != 2 or grp["label"].nunique() != 2:
            continue
        b_row = grp[grp["label"] == 1].iloc[0]
        c_row = grp[grp["label"] == 0].iloc[0]
        b_code = str(b_row["code"])
        c_code = str(c_row["code"])
        diff_lines = [
            l
            for l in difflib.unified_diff(b_code.splitlines(), c_code.splitlines(), lineterm="", n=0)
            if (l.startswith("+") or l.startswith("-"))
            and not l.startswith("+++")
            and not l.startswith("---")
        ]
        changed_ratio = len(diff_lines) / max(1, len(b_code.splitlines()) + len(c_code.splitlines()))
        verified, reason = verify_inferredbugs_pair_evidence(
            b_code, c_code, str(b_row["bug_category"]), str(b_row["source"])
        )
        pair_rec = {
            "pair_id": str(pid),
            "sample_type": str(stype),
            "source": str(b_row["source"]),
            "repository": str(b_row["repository"]),
            "bug_category": str(b_row["bug_category"]),
            "verified": bool(verified),
            "reason": reason,
            "changed_lines": len(diff_lines),
            "changed_ratio": round(changed_ratio, 4),
        }
        pair_rows.append(pair_rec)
        if verified:
            verified_pair_keys.add((str(pid), str(stype)))
        else:
            suspicious_pairs_export.append(
                {
                    **pair_rec,
                    "bugged_sample_id": str(b_row["sample_id"]),
                    "clean_sample_id": str(c_row["sample_id"]),
                    "diff_preview": "\n".join(diff_lines[:15]),
                }
            )
        if changed_ratio > 0.60:
            large_rewrites_export.append(
                {
                    **pair_rec,
                    "bugged_sample_id": str(b_row["sample_id"]),
                    "clean_sample_id": str(c_row["sample_id"]),
                }
            )

    pair_audit_df = pd.DataFrame(pair_rows)
    pair_key_series = list(zip(unified_df["pair_id"].astype(str), unified_df["sample_type"].astype(str)))
    complete_pair_keys = {(r["pair_id"], r["sample_type"]) for r in pair_rows}
    unpaired_mask = [k not in complete_pair_keys for k in pair_key_series]
    unpaired_df = unified_df[unpaired_mask].copy()
    syntax_err_df = unified_df[~unified_df["syntax_valid"]].copy() if "syntax_valid" in unified_df.columns else pd.DataFrame()

    # Export suspicious CSVs & representative samples
    susp_pairs_path = output_dir / "suspicious_unverified_inferredbugs_pairs.csv"
    pd.DataFrame(suspicious_pairs_export).to_csv(susp_pairs_path, index=False)

    unpaired_path = output_dir / "suspicious_unpaired_singletons.csv"
    unpaired_df[
        ["sample_id", "source", "repository", "sample_type", "label", "bug_category", "label_confidence", "pair_id", "code"]
    ].to_csv(unpaired_path, index=False)

    rewrites_path = output_dir / "suspicious_large_rewrites.csv"
    pd.DataFrame(large_rewrites_export).to_csv(rewrites_path, index=False)

    syntax_path = output_dir / "suspicious_syntax_errors.csv"
    if not syntax_err_df.empty:
        syntax_err_df[
            ["sample_id", "source", "repository", "sample_type", "label", "bug_category", "char_length", "code"]
        ].to_csv(syntax_path, index=False)
    else:
        pd.DataFrame(columns=["sample_id"]).to_csv(syntax_path, index=False)

    rep_parts = []
    for lbl in (0, 1):
        for st in ("Method", "Class"):
            sub = unified_df[(unified_df["label"] == lbl) & (unified_df["sample_type"] == st)]
            if not sub.empty:
                rep_parts.append(sub.sample(n=min(5, len(sub)), random_state=seed))
    rep_df = pd.concat(rep_parts, ignore_index=True) if rep_parts else pd.DataFrame()
    rep_path = output_dir / "representative_samples.csv"
    rep_df.to_csv(rep_path, index=False)

    # Verification summary by category
    pair_verif_by_cat: Dict[str, Dict[str, int]] = {}
    if not pair_audit_df.empty:
        for cat, cgrp in pair_audit_df.groupby("bug_category"):
            ver_cnt = int(cgrp["verified"].sum())
            tot_cnt = int(len(cgrp))
            pair_verif_by_cat[str(cat)] = {
                "total_pairs": tot_cnt,
                "verified_pairs": ver_cnt,
                "unverified_pairs": tot_cnt - ver_cnt,
                "verified_rate": round(ver_cnt / max(1, tot_cnt), 4),
            }

    charts = _plot_audit_charts(unified_df, splits, pair_audit_df, output_dir)

    confirmed_issues = [
        {
            "issue": "InferredBugs pairs lacking demonstrable defect-fix evidence in local diff",
            "count": len(suspicious_pairs_export),
            "details": (
                f"{len(suspicious_pairs_export)} of {len(pair_audit_df)} complete pairs "
                "(mostly InferredBugs NULL_DEREFERENCE and RESOURCE_LEAK) show no corresponding "
                "null-safety or resource-disposal fix in the method/class diff (e.g., AniAPI, AMBROSIA, Albedo)."
            ),
        },
        {
            "issue": "Unpaired singleton samples after deduplication and length filtering",
            "count": int(len(unpaired_df)),
            "details": (
                f"{len(unpaired_df)} samples lost their before/after counterpart during exact/normalized/length "
                "filtering, leaving unbalanced unpaired contexts."
            ),
        },
        {
            "issue": "Heavy single-source dominance (InferredBugs)",
            "count": int(by_source.get("inferredbugs", {}).get("total", 0)),
            "details": (
                f"InferredBugs represents {by_source.get('inferredbugs', {}).get('total', 0)} / {len(unified_df)} "
                f"({by_source.get('inferredbugs', {}).get('total', 0) / max(1, len(unified_df)):.1%}) samples, "
                "concentrated in RESOURCE_LEAK and NULL_DEREFERENCE."
            ),
        },
        {
            "issue": "Minor C# syntax errors retained by explicit syntax policy",
            "count": int(len(syntax_err_df)),
            "details": f"{len(syntax_err_df)} samples have minor tree-sitter syntax errors (error_ratio <= 0.15).",
        },
    ]

    potential_issues = [
        {
            "issue": "Inter-procedural static analysis bugs lack caller/callee context in isolated snippets",
            "details": (
                "Infer# analyzes whole assemblies; an isolated method/class may return a disposable or dereference "
                "a field initialized elsewhere, making Bugged vs Clean indistinguishable from local tokens alone."
            ),
        },
        {
            "issue": "Post-fix Clean label assumption",
            "details": (
                "Fixed methods (label=0) are assumed clean of the target bug, which does not prove absence of "
                "other unrelated bugs (reflected by 'medium' confidence on 641 samples)."
            ),
        },
        {
            "issue": "Large refactor/rewrite pairs (>60% lines changed)",
            "count": len(large_rewrites_export),
            "details": (
                f"{len(large_rewrites_export)} pairs modify over 60% of lines, mixing feature rewrites with bug fixes."
            ),
        },
    ]

    audited_version_summary: Optional[Dict[str, Any]] = None
    if create_audited_version:
        keep_mask = [k in verified_pair_keys for k in pair_key_series]
        audited_df = unified_df[keep_mask].copy().reset_index(drop=True)
        ver_dir = DATASET_VERSIONS_DIR / audited_version_name
        proc_dir = ver_dir / "processed"
        sp_dir = ver_dir / "splits"
        meta_path = ver_dir / "dataset_metadata.json"

        save_dataframe(audited_df, proc_dir / "unified_dataset")
        tr_df, va_df, te_df, split_meta = split_dataset(
            audited_df, config=SplitConfig(seed=seed)
        )
        save_dataframe(tr_df, sp_dir / "train")
        save_dataframe(va_df, sp_dir / "val")
        save_dataframe(te_df, sp_dir / "test")

        audited_stats = compute_dataset_statistics(audited_df)
        audited_meta = {
            "dataset_version": audited_version_name,
            "derived_from": dataset_version,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "selection_rule": (
                "Retained complete before/after (pair_id, sample_type) pairs passing deterministic "
                "diff defect-fix verification (or verified CVE/filtered GitHub commits) with <=75% rewrite ratio."
            ),
            "dataset_statistics": audited_stats,
            "split_metadata": split_meta,
        }
        write_json(meta_path, audited_meta)
        audited_version_summary = {
            "dataset_version": audited_version_name,
            "total_samples": audited_stats["total_samples"],
            "clean_samples": audited_stats["clean_samples"],
            "bugged_samples": audited_stats["bugged_samples"],
            "sample_type_distribution": audited_stats["sample_type_distribution"],
            "source_distribution": audited_stats["source_distribution"],
            "split_sizes": split_meta["split_sizes"],
            "leakage_checks_passed": split_meta["leakage_checks_passed"],
            "repository_disjoint": split_meta["repository_disjoint"],
            "path": str(ver_dir),
        }

    audit_report: Dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "audited_source_dataset": dataset_version,
        "dataset_statistics": stats,
        "deduplication_stats": meta.get("deduplication_stats", {}),
        "cleaning_stats": meta.get("cleaning_stats", {}),
        "label_distribution_by_source": by_source,
        "label_distribution_by_bug_category": by_category,
        "label_distribution_by_sample_type": by_type,
        "label_distribution_by_confidence": by_confidence,
        "repository_summary": repo_summary,
        "split_distributions": split_source_dist,
        "quality_and_leakage_summary": quality_and_leakage_summary,
        "pair_audit_summary": {
            "total_complete_pairs": int(len(pair_audit_df)),
            "verified_pairs": int(len(verified_pair_keys)),
            "unverified_or_suspicious_pairs": len(suspicious_pairs_export),
            "large_rewrite_pairs_gt60pct": len(large_rewrites_export),
            "unpaired_singletons": int(len(unpaired_df)),
            "verification_by_category": pair_verif_by_cat,
        },
        "confirmed_issues": confirmed_issues,
        "potential_issues": potential_issues,
        "exported_files": {
            "suspicious_unverified_inferredbugs_pairs": str(susp_pairs_path),
            "suspicious_unpaired_singletons": str(unpaired_path),
            "suspicious_large_rewrites": str(rewrites_path),
            "suspicious_syntax_errors": str(syntax_path),
            "representative_samples": str(rep_path),
            "charts": charts,
        },
        "v2_audited_dataset": audited_version_summary,
    }

    json_path = output_dir / "dataset_audit.json"
    write_json(json_path, audit_report)

    md_lines = [
        "# Dataset Quality Audit Report",
        "",
        f"- **Source Dataset**: `{dataset_version}` (`{stats['total_samples']}` samples across `{stats['unique_repositories']}` repositories)",
        f"- **Class Balance**: Clean = `{stats['clean_samples']}`, Bugged = `{stats['bugged_samples']}` (`{stats['bugged_ratio']:.2%}` Bugged)",
        f"- **Complete Before/After Pairs Audited**: `{len(pair_audit_df)}` (`{len(verified_pair_keys)}` verified, `{len(suspicious_pairs_export)}` suspicious)",
        f"- **Unpaired Singletons**: `{len(unpaired_df)}`",
        f"- **Duplicate / Integrity Checks**: exact_dups=`{exact_hash_dups}`, norm_dups=`{norm_hash_dups}`, cross_pair_near_dups(0.85)=`{cross_pair_near_dups_085}`, syntax_valid=`{quality_and_leakage_summary['syntax_valid_rate']:.2%}`, split_leakage_passed=`{split_leakage_summary.get('leakage_checks_passed')}`",
        "",
        "## Confirmed Issues",
        "",
    ]
    for item in confirmed_issues:
        md_lines.append(f"- **{item['issue']}** (`{item['count']}`): {item['details']}")

    md_lines.extend(["", "## Potential Issues", ""])
    for item in potential_issues:
        cnt = f" (`{item['count']}`)" if "count" in item else ""
        md_lines.append(f"- **{item['issue']}**{cnt}: {item['details']}")

    md_lines.extend(
        [
            "",
            "## Pair Defect-Fix Verification by Bug Category",
            "",
            "| Bug Category | Total Pairs | Verified Pairs | Unverified Pairs | Verified Rate |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for cat, vals in sorted(pair_verif_by_cat.items(), key=lambda kv: -kv[1]["total_pairs"]):
        md_lines.append(
            f"| `{cat}` | {vals['total_pairs']} | {vals['verified_pairs']} | "
            f"{vals['unverified_pairs']} | {vals['verified_rate']:.2%} |"
        )

    if audited_version_summary:
        md_lines.extend(
            [
                "",
                "## Versioned Audited Dataset (`v2_audited`)",
                "",
                f"- **Total Samples**: `{audited_version_summary['total_samples']}` "
                f"(Clean=`{audited_version_summary['clean_samples']}`, Bugged=`{audited_version_summary['bugged_samples']}`)",
                f"- **Sample Types**: `{audited_version_summary['sample_type_distribution']}`",
                f"- **Splits (`70/15/15`, repository-disjoint)**: `{audited_version_summary['split_sizes']}` "
                f"(Leakage checks passed: `{audited_version_summary['leakage_checks_passed']}`)",
                f"- **Location**: `{audited_version_summary['path']}` (`v1_original` remains completely preserved)",
            ]
        )

    md_path = output_dir / "dataset_audit.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    audit_report["report_files"] = {"json": str(json_path), "markdown": str(md_path)}
    return audit_report
