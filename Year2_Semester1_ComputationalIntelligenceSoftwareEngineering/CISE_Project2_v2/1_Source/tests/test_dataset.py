"""Unit tests for dataset schema, C# parsing, deduplication, splitting, and leakage checks."""

from __future__ import annotations

import pandas as pd
import pytest

from application.config import DatasetConfig, SplitConfig
from dataset.canonical_builder import verify_strict_pair_evidence
from dataset.preprocessors.cleaner import clean_and_filter_records
from dataset.preprocessors.csharp_parser import (
    extract_changed_entities,
    extract_classes,
    extract_methods,
    has_meaningful_code_change,
    is_likely_csharp,
    parse_csharp,
)
from dataset.schema import validate_record
from dataset.validators.deduplicator import deduplicate_and_detect_conflicts
from dataset.validators.quality_validator import validate_dataset_dataframe
from dataset.validators.splitter import LeakageError, split_dataset, verify_no_leakage


def test_schema_validation_and_empty_rejection(sample_csharp_records):
    valid_errors = validate_record(sample_csharp_records[0])
    assert valid_errors == []

    bad = dict(sample_csharp_records[0])
    bad["code"] = "   \n  "
    bad["label"] = 5
    bad["sample_type"] = "File"
    errs = validate_record(bad)
    assert any("code" in e for e in errs)
    assert any("label" in e for e in errs)
    assert any("sample_type" in e for e in errs)


def test_csharp_parser_methods_classes_and_cosmetic_diffs():
    method = "public int Foo(string s)\n{\n    return s.Length;\n}"
    cls = "public class Bar\n{\n    public int Foo(string s) { return s.Length; }\n}"
    assert parse_csharp(method).syntax_valid is True
    assert parse_csharp(method).detected_sample_type == "Method"
    assert parse_csharp(cls).syntax_valid is True
    assert parse_csharp(cls).detected_sample_type == "Class"

    assert len(extract_methods(cls)) == 1
    assert len(extract_classes(cls)) == 1

    # Attribute-only or comment-only change is NOT meaningful
    attr_only = '[DOM("foo")]\n// added comment\n' + method
    assert has_meaningful_code_change(method, attr_only) is False
    real_fix = "public int Foo(string s)\n{\n    return s?.Length ?? 0;\n}"
    assert has_meaningful_code_change(method, real_fix) is True

    # Non-C# rejection
    assert is_likely_csharp("<html><body>hello</body></html>") is False
    assert is_likely_csharp("def foo(x):\n    return x + 1") is False

    # Entity alignment
    pairs = extract_changed_entities(
        "public class C { public int F(int x) { return x; } }",
        "public class C { public int F(int x) { return x + 1; } }",
        entity_type="Method",
    )
    assert len(pairs) == 1


def test_clean_and_filter_records(sample_csharp_records):
    dirty = list(sample_csharp_records) + [
        {**sample_csharp_records[0], "sample_id": "empty_id", "code": ""},
        {
            **sample_csharp_records[0],
            "sample_id": "py_id",
            "code": "def foo(x, y):\n    total = x + y\n    return total",
        },
    ]
    df, stats = clean_and_filter_records(dirty, config=DatasetConfig())
    assert stats["rejected_schema_or_empty"] == 1
    assert stats["rejected_non_csharp_or_corrupt"] == 1
    assert len(df) == len(sample_csharp_records)
    assert validate_dataset_dataframe(df) == []


def test_deduplication_and_label_conflict_removal(sample_csharp_df):
    # Add exact duplicate (same label), normalized duplicate (comment diff), and label conflict
    dup_same = sample_csharp_df.iloc[0].to_dict()
    dup_same["sample_id"] = "dup_same_1"
    dup_same["repository"] = "OtherRepo"

    norm_same = sample_csharp_df.iloc[0].to_dict()
    norm_same["sample_id"] = "norm_same_1"
    norm_same["code"] = "// extra comment\n" + norm_same["code"]

    conflict = sample_csharp_df.iloc[2].to_dict()
    conflict["sample_id"] = "conflict_row"
    conflict["label"] = 1 - int(conflict["label"])  # opposite label for identical code!

    augmented = pd.concat(
        [sample_csharp_df, pd.DataFrame([dup_same, norm_same, conflict])],
        ignore_index=True,
    )
    dedup_df, stats = deduplicate_and_detect_conflicts(augmented)
    assert stats["exact_duplicates_removed"] >= 1
    assert stats["normalized_duplicates_removed"] >= 1
    assert stats["exact_label_conflicts_removed"] >= 2
    assert "conflict_row" not in set(dedup_df["sample_id"])


def test_leakage_free_repository_grouped_splitting(sample_csharp_df):
    dedup_df, _ = deduplicate_and_detect_conflicts(sample_csharp_df)
    train_df, val_df, test_df, meta = split_dataset(
        dedup_df,
        config=SplitConfig(train_ratio=0.70, val_ratio=0.15, test_ratio=0.15, seed=42),
    )
    assert meta["leakage_checks_passed"] is True
    assert len(train_df) + len(val_df) + len(test_df) == len(dedup_df)

    # Pairs and repositories must not cross splits when repository-grouped
    assert set(train_df["pair_id"]).isdisjoint(set(val_df["pair_id"]))
    assert set(train_df["pair_id"]).isdisjoint(set(test_df["pair_id"]))
    assert set(val_df["pair_id"]).isdisjoint(set(test_df["pair_id"]))
    if meta["repository_disjoint"]:
        assert set(train_df["repository"]).isdisjoint(set(val_df["repository"]))
        assert set(train_df["repository"]).isdisjoint(set(test_df["repository"]))


def test_verify_no_leakage_catches_leaked_pair_and_exact_duplicate(sample_csharp_df):
    train_df = sample_csharp_df.iloc[:10].copy()
    val_df = sample_csharp_df.iloc[10:12].copy()
    test_df = sample_csharp_df.iloc[12:].copy()
    # Inject leaked duplicate from train into test
    leaked = train_df.iloc[[0]].copy()
    leaked["sample_id"] = "leaked_sample"
    test_leaked = pd.concat([test_df, leaked], ignore_index=True)

    with pytest.raises(LeakageError):
        verify_no_leakage(train_df, val_df, test_leaked, require_repo_disjoint=True)


def test_verify_no_leakage_catches_repo_tail_overlap(sample_csharp_df):
    train_df = sample_csharp_df.iloc[:6].copy()
    val_df = sample_csharp_df.iloc[6:10].copy()
    test_df = sample_csharp_df.iloc[10:].copy()
    train_df.loc[train_df.index[0], "repository"] = "orgA/sharedproj"
    test_df.loc[test_df.index[0], "repository"] = "orgB/sharedproj"

    with pytest.raises(LeakageError, match="Repository tail overlap"):
        verify_no_leakage(train_df, val_df, test_df, require_repo_disjoint=True)


def test_verify_strict_pair_evidence_commitpack_net_positive():
    before = "if (x == null) { return 0; }\nreturn x.Length;"
    domain_after = "if (x == null) { return 1; }\nreturn x.Length;"
    ok_dom, reason_dom = verify_strict_pair_evidence(before, domain_after, "NULL_DEREFERENCE", "commitpack")
    assert ok_dom is False
    assert reason_dom == "no_net_positive_null_dereference_fix"

    fixed_after = "if (x == null) { return 0; }\nif (y == null) { return 0; }\nreturn x.Length + y.Length;"
    ok_fix, reason_fix = verify_strict_pair_evidence(before, fixed_after, "NULL_DEREFERENCE", "commitpack")
    assert ok_fix is True
    assert reason_fix == "ok"
