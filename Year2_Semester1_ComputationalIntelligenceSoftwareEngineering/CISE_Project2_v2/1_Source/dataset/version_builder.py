"""Build versioned expanded dataset (v3_expanded) without modifying v1_original or v2_audited."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Set

import pandas as pd

from application.config import (
    AUDITED_DATASET_DIR,
    EXPANDED_DATASET_DIR,
    RAW_COMMITPACK_DIR,
    DatasetConfig,
    SplitConfig,
    ensure_project_directories,
)
from dataset.collectors.commitpack_collector import CommitPackCSharpCollector
from dataset.preprocessors.cleaner import clean_and_filter_records
from dataset.validators.deduplicator import deduplicate_and_detect_conflicts
from dataset.validators.quality_validator import compute_dataset_statistics, validate_dataset_dataframe
from dataset.validators.splitter import (
    _assign_groups_greedy,
    _build_component_groups,
    split_dataset,
    verify_no_leakage,
)
from utilities.io_utils import load_dataframe, read_jsonl, save_dataframe, write_json
from utilities.logging_utils import setup_logger


def _retain_complete_balanced_pairs(df: pd.DataFrame) -> pd.DataFrame:
    """Retain only complete (pair_id, sample_type) pairs having both Clean (0) and Bugged (1)."""
    if df.empty:
        return df
    pair_sizes = df.groupby(["pair_id", "sample_type"], sort=False)["label"].nunique()
    valid_keys = {k for k, cnt in pair_sizes.items() if cnt == 2}
    mask = [
        (str(pid), str(stype)) in valid_keys
        for pid, stype in zip(df["pair_id"].astype(str), df["sample_type"].astype(str))
    ]
    return df[mask].reset_index(drop=True)


def _split_with_pinned_test_repos(
    df: pd.DataFrame,
    pinned_test_repos: Set[str],
    config: SplitConfig,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, Dict[str, Any]]:
    """Split repository-disjoint while keeping v2_audited held-out test repos strictly in test."""
    if not pinned_test_repos:
        return split_dataset(df, config=config)

    pinned_low = {r.strip().lower() for r in pinned_test_repos if r.strip()}
    pinned_mask = df["repository"].astype(str).str.lower().isin(pinned_low)
    pinned_df = df[pinned_mask].copy().reset_index(drop=True)
    rem_df = df[~pinned_mask].copy().reset_index(drop=True)

    if pinned_df.empty or len(rem_df) < 10:
        return split_dataset(df, config=config)

    total_n = len(df)
    target_test_n = max(len(pinned_df), int(round(total_n * config.test_ratio)))
    extra_test_n = max(0, target_test_n - len(pinned_df))
    rem_n = len(rem_df)
    rem_test_ratio = min(0.15, extra_test_n / max(1, rem_n))
    rem_val_ratio = min(0.30, (total_n * config.val_ratio) / max(1, rem_n))
    rem_train_ratio = max(0.50, 1.0 - rem_val_ratio - rem_test_ratio)

    rem_cfg = SplitConfig(
        train_ratio=rem_train_ratio,
        val_ratio=rem_val_ratio,
        test_ratio=rem_test_ratio,
        seed=config.seed,
        group_by="repository",
        min_class_count_per_split=config.min_class_count_per_split,
    )
    groups = _build_component_groups(rem_df, group_by_repository=True)
    tr_df, va_df, te_extra = _assign_groups_greedy(rem_df, groups, rem_cfg)
    te_df = pd.concat([pinned_df, te_extra], ignore_index=True)

    leakage_report = verify_no_leakage(
        tr_df,
        va_df,
        te_df,
        require_repo_disjoint=True,
        near_dup_threshold=0.90,
    )

    tr_repos = set(tr_df["repository"].astype(str).str.lower())
    va_repos = set(va_df["repository"].astype(str).str.lower())
    assert not (tr_repos & pinned_low), "Pinned v2 test repository leaked into v3 train!"
    assert not (va_repos & pinned_low), "Pinned v2 test repository leaked into v3 val!"

    split_meta = {
        "split_strategy": "repository_grouped_with_pinned_v2_test_repos",
        "fallback_reason": "",
        "seed": config.seed,
        "target_ratios": {
            "train": config.train_ratio,
            "val": config.val_ratio,
            "test": config.test_ratio,
        },
        "pinned_v2_test_repos_count": len(pinned_low),
        "actual_counts": {
            "train": {
                "total": int(len(tr_df)),
                "clean": int((tr_df["label"] == 0).sum()),
                "bugged": int((tr_df["label"] == 1).sum()),
                "repositories": int(tr_df["repository"].nunique()),
            },
            "val": {
                "total": int(len(va_df)),
                "clean": int((va_df["label"] == 0).sum()),
                "bugged": int((va_df["label"] == 1).sum()),
                "repositories": int(va_df["repository"].nunique()),
            },
            "test": {
                "total": int(len(te_df)),
                "clean": int((te_df["label"] == 0).sum()),
                "bugged": int((te_df["label"] == 1).sum()),
                "repositories": int(te_df["repository"].nunique()),
            },
        },
        **leakage_report,
    }
    return tr_df, va_df, te_df, split_meta


def build_expanded_dataset_version(
    target_commitpack_pairs: int = 1050,
    max_lines_per_shard: int = 45000,
    force_collect: bool = False,
    seed: int = 42,
    raw_commitpack_dir: Path = RAW_COMMITPACK_DIR,
    base_audited_dir: Path = AUDITED_DATASET_DIR,
    output_version_dir: Path = EXPANDED_DATASET_DIR,
) -> Dict[str, Any]:
    """Collect verified CommitPack C# pairs, merge with v2_audited, deduplicate, and split."""
    ensure_project_directories()
    logger = setup_logger("dataset.expansion")
    cfg = DatasetConfig()

    collector = CommitPackCSharpCollector(raw_dir=raw_commitpack_dir, config=cfg)
    collect_stats = collector.collect(
        target_pairs=target_commitpack_pairs,
        force=force_collect,
        max_lines_per_shard=max_lines_per_shard,
    )
    cp_records = read_jsonl(raw_commitpack_dir / "records.jsonl") if (raw_commitpack_dir / "records.jsonl").exists() else []
    cp_cleaned_df, cp_clean_stats = clean_and_filter_records(cp_records, config=cfg, min_confidence="low") if cp_records else (pd.DataFrame(), {})

    base_df = load_dataframe(base_audited_dir / "processed" / "unified_dataset")
    v2_test_df = load_dataframe(base_audited_dir / "splits" / "test")
    pinned_test_repos = set(v2_test_df["repository"].astype(str).tolist())

    merged_df = pd.concat([base_df, cp_cleaned_df], ignore_index=True) if not cp_cleaned_df.empty else base_df.copy()
    dedup_df, dedup_stats = deduplicate_and_detect_conflicts(
        merged_df, near_dup_threshold=cfg.near_dup_jaccard_threshold
    )
    balanced_df = _retain_complete_balanced_pairs(dedup_df)

    val_errs = validate_dataset_dataframe(balanced_df)
    if val_errs:
        raise ValueError("Expanded dataset validation failed: " + "; ".join(val_errs))

    tr_df, va_df, te_df, split_meta = _split_with_pinned_test_repos(
        balanced_df,
        pinned_test_repos=pinned_test_repos,
        config=SplitConfig(seed=seed),
    )

    proc_dir = output_version_dir / "processed"
    sp_dir = output_version_dir / "splits"
    save_dataframe(balanced_df, proc_dir / "unified_dataset")
    save_dataframe(tr_df, sp_dir / "train")
    save_dataframe(va_df, sp_dir / "val")
    save_dataframe(te_df, sp_dir / "test")

    stats = compute_dataset_statistics(balanced_df)
    metadata: Dict[str, Any] = {
        "dataset_version": output_version_dir.name,
        "derived_from": ["v2_audited", "commitpack"],
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "commitpack_collection_stats": collect_stats,
        "commitpack_cleaning_stats": cp_clean_stats,
        "deduplication_stats": dedup_stats,
        "dataset_statistics": stats,
        "split_metadata": split_meta,
    }
    write_json(output_version_dir / "dataset_metadata.json", metadata)

    logger.info(
        f"Built '{output_version_dir.name}': total={stats['total_samples']} "
        f"(repos={stats['unique_repositories']}, train={len(tr_df)}, val={len(va_df)}, test={len(te_df)}, "
        f"leakage_passed={split_meta['leakage_checks_passed']})"
    )
    return metadata
