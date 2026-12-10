"""Dataset building pipeline orchestrating collection, cleaning, deduplication, validation, and splitting."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import pandas as pd

from application.config import (
    METADATA_PATH,
    PROCESSED_DATA_DIR,
    RAW_DATA_DIR,
    REPORTS_DIR,
    SPLITS_DATA_DIR,
    DatasetConfig,
    SplitConfig,
    ensure_project_directories,
)
from dataset.collectors.commitpack_collector import CommitPackCSharpCollector
from dataset.collectors.cvefixes_collector import CVEfixesCollector
from dataset.collectors.existing_datasets_collector import (
    CANDIDATE_DATASET_ASSESSMENT,
    CrossVulCSharpCollector,
)
from dataset.collectors.github_collector import GitHubBugFixCollector
from dataset.collectors.inferredbugs_collector import InferredBugsCollector
from dataset.preprocessors.cleaner import clean_and_filter_records
from dataset.validators.deduplicator import deduplicate_and_detect_conflicts
from dataset.validators.quality_validator import (
    compute_dataset_statistics,
    generate_dataset_visualizations,
    validate_dataset_dataframe,
)
from dataset.validators.splitter import split_dataset
from utilities.io_utils import load_dataframe, read_jsonl, save_dataframe, write_json
from utilities.logging_utils import setup_logger


AVAILABLE_SOURCES = ("inferredbugs", "commitpack", "crossvul", "cvefixes", "github")


def run_collection(
    sources: Sequence[str] = AVAILABLE_SOURCES,
    limit_per_source: Optional[int] = None,
    force: bool = False,
    github_max_repos: Optional[int] = None,
    github_max_commits: Optional[int] = None,
    cvefixes_db_path: Optional[Path] = None,
    cvefixes_max_scan_rows: Optional[int] = None,
    cvefixes_timeout_seconds: int = 90,
    raw_dir: Path = RAW_DATA_DIR,
    config: DatasetConfig | None = None,
) -> Dict[str, Any]:
    """Run selected modular collectors and return per-source collection summaries."""
    ensure_project_directories()
    cfg = config or DatasetConfig()
    logger = setup_logger("dataset.collect")
    summaries: Dict[str, Any] = {}

    for src in sources:
        name = src.strip().lower()
        if name == "inferredbugs":
            collector = InferredBugsCollector(raw_dir=raw_dir / "inferredbugs", config=cfg)
            summaries[name] = collector.collect(limit=limit_per_source, force=force)
        elif name == "crossvul":
            collector = CrossVulCSharpCollector(raw_dir=raw_dir / "crossvul", config=cfg)
            summaries[name] = collector.collect(limit=limit_per_source, force=force)
        elif name == "cvefixes":
            collector = CVEfixesCollector(raw_dir=raw_dir / "cvefixes", config=cfg)
            summaries[name] = collector.collect(
                limit=limit_per_source,
                force=force,
                db_path=cvefixes_db_path,
                max_scan_rows=cvefixes_max_scan_rows,
                timeout_seconds=cvefixes_timeout_seconds,
            )
        elif name == "commitpack":
            collector = CommitPackCSharpCollector(raw_dir=raw_dir / "commitpack", config=cfg)
            summaries[name] = collector.collect(limit=limit_per_source, force=force)
        elif name == "github":
            collector = GitHubBugFixCollector(raw_dir=raw_dir / "github", config=cfg)
            summaries[name] = collector.collect(
                limit=limit_per_source,
                force=force,
                max_repos=github_max_repos,
                max_commits_per_repo=github_max_commits,
            )
        else:
            logger.warning(f"Unknown dataset source ignored: {src}")
            summaries[name] = {"source": name, "status": "unknown_source", "total_records": 0}

    return summaries


def load_raw_records(
    sources: Sequence[str] = AVAILABLE_SOURCES,
    raw_dir: Path = RAW_DATA_DIR,
) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """Load raw collected JSONL records from selected sources."""
    all_records: List[Dict[str, Any]] = []
    counts: Dict[str, int] = {}
    for src in sources:
        name = src.strip().lower()
        jsonl_path = raw_dir / name / "records.jsonl"
        recs = read_jsonl(jsonl_path) if jsonl_path.exists() else []
        counts[name] = len(recs)
        all_records.extend(recs)
    return all_records, counts


def run_preprocess_and_build(
    sources: Sequence[str] = AVAILABLE_SOURCES,
    min_confidence: str = "low",
    raw_dir: Path = RAW_DATA_DIR,
    processed_dir: Path = PROCESSED_DATA_DIR,
    reports_dir: Path = REPORTS_DIR,
    metadata_path: Path = METADATA_PATH,
    config: DatasetConfig | None = None,
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Clean, deduplicate, validate, visualize, and persist the unified C# dataset."""
    ensure_project_directories()
    cfg = config or DatasetConfig()
    logger = setup_logger("dataset.builder")

    raw_records, raw_counts = load_raw_records(sources=sources, raw_dir=raw_dir)
    if not raw_records:
        raise RuntimeError(
            "No raw records found to build dataset. Run 'collect' first to acquire raw data."
        )

    cleaned_df, clean_stats = clean_and_filter_records(
        raw_records, config=cfg, min_confidence=min_confidence
    )
    dedup_df, dedup_stats = deduplicate_and_detect_conflicts(
        cleaned_df, near_dup_threshold=cfg.near_dup_jaccard_threshold
    )

    validation_errors = validate_dataset_dataframe(dedup_df)
    if validation_errors:
        raise ValueError("Unified dataset validation failed: " + "; ".join(validation_errors))

    save_dataframe(dedup_df, processed_dir / "unified_dataset")
    dataset_stats = compute_dataset_statistics(dedup_df)
    charts = generate_dataset_visualizations(dedup_df, reports_dir)

    metadata: Dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "sources_requested": list(sources),
        "raw_record_counts_by_source": raw_counts,
        "cleaning_stats": clean_stats,
        "deduplication_stats": dedup_stats,
        "dataset_statistics": dataset_stats,
        "syntax_policy": {
            "keep_minor_syntax_errors": cfg.keep_minor_syntax_errors,
            "max_syntax_error_ratio": cfg.max_syntax_error_ratio,
        },
        "source_d_candidate_assessment": CANDIDATE_DATASET_ASSESSMENT,
        "charts": [str(p) for p in charts],
    }
    write_json(metadata_path, metadata)
    logger.info(
        f"Unified dataset built: {len(dedup_df)} samples "
        f"(Clean={dataset_stats['clean_samples']}, Bugged={dataset_stats['bugged_samples']})."
    )
    return dedup_df, metadata


def run_split(
    processed_dir: Path = PROCESSED_DATA_DIR,
    splits_dir: Path = SPLITS_DATA_DIR,
    metadata_path: Path = METADATA_PATH,
    split_config: SplitConfig | None = None,
    dataset_config: DatasetConfig | None = None,
) -> Dict[str, Any]:
    """Load unified dataset, perform leakage-free splitting, save splits, and update metadata."""
    ensure_project_directories()
    logger = setup_logger("dataset.split")
    ds_cfg = dataset_config or DatasetConfig()
    sp_cfg = split_config or SplitConfig()

    unified_df = load_dataframe(processed_dir / "unified_dataset")
    train_df, val_df, test_df, split_meta = split_dataset(
        unified_df,
        config=sp_cfg,
        near_dup_threshold=ds_cfg.near_dup_jaccard_threshold,
    )

    save_dataframe(train_df, splits_dir / "train")
    save_dataframe(val_df, splits_dir / "val")
    save_dataframe(test_df, splits_dir / "test")

    existing_meta: Dict[str, Any] = {}
    if metadata_path.exists():
        import json

        existing_meta = json.loads(metadata_path.read_text(encoding="utf-8"))
    existing_meta["split_metadata"] = split_meta
    write_json(metadata_path, existing_meta)

    logger.info(
        f"Splits saved (strategy={split_meta['split_strategy']}): "
        f"train={len(train_df)}, val={len(val_df)}, test={len(test_df)} | "
        f"leakage_checks_passed={split_meta['leakage_checks_passed']}."
    )
    return split_meta
