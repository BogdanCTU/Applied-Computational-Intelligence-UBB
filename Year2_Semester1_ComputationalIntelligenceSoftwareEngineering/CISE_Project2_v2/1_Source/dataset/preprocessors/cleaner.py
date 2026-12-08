"""Dataset record cleaning, filtering, syntax annotation, and category normalization."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

import pandas as pd

from application.config import DatasetConfig
from dataset.preprocessors.csharp_parser import clean_raw_code, is_likely_csharp, parse_csharp
from dataset.schema import CONFIDENCE_RANK, DatasetRecord, records_to_dataframe, validate_record


def normalize_bug_category(raw_category: str, label: int) -> str:
    """Standardize bug category labels across heterogeneous data sources."""
    if int(label) == 0:
        return "NONE"
    cat = (raw_category or "").strip().upper()
    if not cat:
        return "GENERAL_BUG_FIX"
    cat = re.sub(r"\s+", "_", cat)
    if cat in {"NULLPTR_DEREFERENCE", "NULL_DEREFERENCE"}:
        return "NULL_DEREFERENCE"
    if cat in {"DOTNET_RESOURCE_LEAK", "RESOURCE_LEAK"}:
        return "RESOURCE_LEAK"
    if "UNINITIALIZED" in cat:
        return "UNINITIALIZED_VALUE"
    if "RACE" in cat or "THREAD" in cat or "DEADLOCK" in cat:
        return "CONCURRENCY_DEFECT"
    return cat


def clean_and_filter_records(
    raw_records: List[Dict[str, Any] | DatasetRecord],
    config: DatasetConfig | None = None,
    min_confidence: str = "low",
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Clean code, validate schema, enforce length & C# quality rules, and return DataFrame + stats."""
    cfg = config or DatasetConfig()
    min_rank = CONFIDENCE_RANK.get(min_confidence, 1)

    stats: Dict[str, Any] = {
        "input_records": len(raw_records),
        "rejected_schema_or_empty": 0,
        "rejected_low_confidence": 0,
        "rejected_length": 0,
        "rejected_non_csharp_or_corrupt": 0,
        "retained_minor_syntax_errors": 0,
        "dropped_severe_syntax_errors": 0,
        "syntax_valid_count": 0,
        "output_records": 0,
    }

    cleaned_rows: List[Dict[str, Any]] = []
    for item in raw_records:
        rec = item.to_dict() if isinstance(item, DatasetRecord) else dict(item)
        code = clean_raw_code(rec.get("code", ""))
        rec["code"] = code

        errors = validate_record(rec)
        if errors:
            stats["rejected_schema_or_empty"] += 1
            continue

        conf = rec.get("label_confidence", "low")
        if CONFIDENCE_RANK.get(conf, 0) < min_rank:
            stats["rejected_low_confidence"] += 1
            continue

        char_len = len(code)
        line_cnt = len(code.splitlines())
        if (
            char_len < cfg.min_chars
            or char_len > cfg.max_chars
            or line_cnt < cfg.min_lines
            or line_cnt > cfg.max_lines
        ):
            stats["rejected_length"] += 1
            continue

        if not is_likely_csharp(code):
            stats["rejected_non_csharp_or_corrupt"] += 1
            continue

        parse_res = parse_csharp(code)
        if not parse_res.syntax_valid:
            if parse_res.error_ratio > cfg.max_syntax_error_ratio:
                stats["dropped_severe_syntax_errors"] += 1
                continue
            if not cfg.keep_minor_syntax_errors:
                stats["dropped_severe_syntax_errors"] += 1
                continue
            stats["retained_minor_syntax_errors"] += 1
        else:
            stats["syntax_valid_count"] += 1

        rec["char_length"] = char_len
        rec["line_count"] = line_cnt
        rec["syntax_valid"] = bool(parse_res.syntax_valid)
        rec["bug_category"] = normalize_bug_category(
            rec.get("bug_category", ""), int(rec["label"])
        )
        # Trust explicit sample_type if valid, otherwise use AST-detected type
        if rec.get("sample_type") not in {"Method", "Class"}:
            rec["sample_type"] = parse_res.detected_sample_type
        cleaned_rows.append(rec)

    df = records_to_dataframe(cleaned_rows)
    stats["output_records"] = int(len(df))
    return df, stats
