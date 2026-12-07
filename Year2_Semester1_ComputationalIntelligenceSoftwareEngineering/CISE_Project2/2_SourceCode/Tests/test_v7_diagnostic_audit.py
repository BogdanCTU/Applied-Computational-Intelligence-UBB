"""Tests for the read-only v7.0.0 diagnostic audit utilities."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import numpy as np

from bug_detector.config.settings import load_config
from bug_detector.diagnostics.v7_audit import (
    analyze_near_twin_pairs,
    audit_error_concentration,
    audit_label_reliability,
    audit_semantic_completeness,
    run_v7_diagnostic_audit,
)


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_near_twin_analysis_quadrants_and_rule_overlap() -> None:
    records = [
        {
            "pair_id": "p1",
            "label": 1,
            "label_source": "github_bugfix_commit",
            "bug_type": "NULL_DEREFERENCE",
            "source_code": "int F(string? s)\n{\n    return s.Length;\n}",
            "tokens_normalized": ["int", "F", "(", "string", "?", "s", ")", "{", "return", "s", ".", "Length", ";", "}"],
            "deterministic_findings": [{"rule_id": "CS_NULLABLE_FLOW_DEREF"}],
        },
        {
            "pair_id": "p1",
            "label": 0,
            "label_source": "github_post_fix",
            "bug_type": "NONE",
            "source_code": "int F(string? s)\n{\n    if (s == null) return 0;\n    return s.Length;\n}",
            "tokens_normalized": ["int", "F", "(", "string", "?", "s", ")", "{", "if", "(", "s", "==", "null", ")", "return", "0", ";", "return", "s", ".", "Length", ";", "}"],
            "deterministic_findings": [],
        },
        {
            "pair_id": "p2",
            "label": 1,
            "label_source": "github_bugfix_commit",
            "bug_type": "LOGIC_OR_CORRECTNESS_DEFECT",
            "source_code": "int G(int x) { return x + 1; }",
            "tokens_normalized": ["int", "G", "(", "int", "x", ")", "{", "return", "x", "+", "1", ";", "}"],
            "deterministic_findings": [{"rule_id": "CS_SELF_ASSIGNMENT"}],
        },
        {
            "pair_id": "p2",
            "label": 0,
            "label_source": "github_post_fix",
            "bug_type": "NONE",
            "source_code": "int G(int x) { return x + 1; }",
            "tokens_normalized": ["int", "G", "(", "int", "x", ")", "{", "return", "x", "+", "1", ";", "}"],
            "deterministic_findings": [{"rule_id": "CS_SELF_ASSIGNMENT"}],
        },
        {
            "pair_id": "p3",
            "label": 1,
            "label_source": "inferredbugs_infersharp",
            "bug_type": "RESOURCE_LEAK",
            "source_code": "void H() { var s = new MemoryStream(); }",
            "tokens_normalized": ["void", "H"],
            "deterministic_findings": [],
        },
        {
            "pair_id": "p3",
            "label": 0,
            "label_source": "inferredbugs_post_fix",
            "bug_type": "NONE",
            "source_code": "void H() { using var s = new MemoryStream(); }",
            "tokens_normalized": ["void", "H", "using"],
            "deterministic_findings": [{"rule_id": "CS_EMPTY_CATCH_BLOCK"}],
        },
    ]
    X = np.array(
        [
            [1.0, 0.2],
            [0.8, 0.4],
            [0.5, 0.5],
            [0.5, 0.5],
            [0.9, 0.1],
            [0.4, 0.6],
        ],
        dtype=float,
    )
    probs = [0.70, 0.30, 0.60, 0.65, 0.35, 0.55]
    preds = [1, 0, 1, 1, 0, 1]

    res = analyze_near_twin_pairs(records, X, probs, preds)
    assert res["complete_pair_count"] == 3
    assert res["paired_sample_count"] == 6
    assert res["contingency"] == {"BUG->CLEAN": 1, "BUG->BUG": 1, "CLEAN->BUG": 1}
    assert res["feature_cosine"]["exact_equal_vectors"] == 1
    assert res["deterministic_rule_twin_firing"]["CS_NULLABLE_FLOW_DEREF"] == {"bug_only": 1}
    assert res["deterministic_rule_twin_firing"]["CS_SELF_ASSIGNMENT"] == {"both": 1}
    assert res["deterministic_rule_twin_firing"]["CS_EMPTY_CATCH_BLOCK"] == {"fix_only": 1}


def test_label_reliability_detects_regex_noise_and_multimethod_commits() -> None:
    records = [
        # Pair 1 & 2 share commit -> multimethod commit; Pair 1 has bare null arg noise; Pair 2 is UI .xaml.cs + await edit
        {
            "pair_id": "c1",
            "repository_id": "org/app",
            "commit_sha": "abc123",
            "file_path": "Core/Helper.cs",
            "label": 1,
            "label_source": "github_bugfix_commit",
            "verification_status": "commit_verified_bugfix",
            "bug_type": "NULL_DEREFERENCE",
            "source_code": "void A() { Call(x, 1); }",
        },
        {
            "pair_id": "c1",
            "repository_id": "org/app",
            "commit_sha": "abc123",
            "file_path": "Core/Helper.cs",
            "label": 0,
            "label_source": "github_post_fix",
            "verification_status": "post_fix_verified",
            "bug_type": "NONE",
            "source_code": "void A() { Call(x, null); }",
        },
        {
            "pair_id": "c2",
            "repository_id": "org/app",
            "commit_sha": "abc123",
            "file_path": "Views/MainPage.xaml.cs",
            "label": 1,
            "label_source": "github_bugfix_commit",
            "verification_status": "commit_verified_bugfix",
            "bug_type": "ASYNC_CONCURRENCY_DEFECT",
            "source_code": "async Task B() { await Run(1); }",
        },
        {
            "pair_id": "c2",
            "repository_id": "org/app",
            "commit_sha": "abc123",
            "file_path": "Views/MainPage.xaml.cs",
            "label": 0,
            "label_source": "github_post_fix",
            "verification_status": "post_fix_verified",
            "bug_type": "NONE",
            "source_code": "async Task B() { await Run(2); }",
        },
        # Pair 3: re-indented existing `using` -> no net increase in disposal
        {
            "pair_id": "c3",
            "repository_id": "org/app",
            "commit_sha": "def456",
            "file_path": "Core/StreamUser.cs",
            "label": 1,
            "label_source": "github_bugfix_commit",
            "verification_status": "commit_verified_bugfix",
            "bug_type": "RESOURCE_LEAK",
            "source_code": "void C() {\nusing var ms = new MemoryStream();\nDoWork(1);\n}",
        },
        {
            "pair_id": "c3",
            "repository_id": "org/app",
            "commit_sha": "def456",
            "file_path": "Core/StreamUser.cs",
            "label": 0,
            "label_source": "github_post_fix",
            "verification_status": "post_fix_verified",
            "bug_type": "NONE",
            "source_code": "void C() {\nif (Ready()) {\nusing var ms = new MemoryStream();\nDoWork(2);\n}\n}",
        },
    ]

    rel = audit_label_reliability(records)
    assert rel["github_multimethod_commits"]["multimethod_commits"] == 1
    assert rel["github_multimethod_commits"]["methods_in_multimethod_commits"] == 2
    assert rel["ui_xaml_form_bugs"]["count"] == 1
    assert rel["github_diff_regex_noise"]["NULL_DEREFERENCE"]["no_true_null_check"] == 1
    assert rel["github_diff_regex_noise"]["ASYNC_CONCURRENCY_DEFECT"]["edited_existing_await_line"] == 1
    assert rel["github_diff_regex_noise"]["RESOURCE_LEAK"]["no_net_disposal_increase"] == 1


def test_semantic_completeness_and_error_concentration_buckets() -> None:
    records = [
        {
            "repository_id": "r1",
            "label": 0,
            "label_source": "github_post_fix",
            "bug_type": "NONE",
            "pair_id": "p1",
            "semantic_model_available": True,
            "dfg_metrics": {"semantic_model_available": 1.0, "dfg_unresolved_symbol_ratio": 0.0},
            "semantic_metrics": {"sem_semantic_level_code": 1.0, "sem_unresolved_symbol_ratio": 0.0, "sem_ca2000_count": 0.0},
            "structural_metrics": {"struct_logical_loc": 5.0, "struct_cyclomatic_complexity": 1.0},
        },
        {
            "repository_id": "r2",
            "label": 0,
            "label_source": "github_post_fix",
            "bug_type": "NONE",
            "pair_id": "p2",
            "semantic_model_available": True,
            "dfg_metrics": {"semantic_model_available": 1.0, "dfg_unresolved_symbol_ratio": 0.6},
            "semantic_metrics": {"sem_semantic_level_code": 1.0, "sem_unresolved_symbol_ratio": 0.6, "sem_ca2000_count": 0.0},
            "structural_metrics": {"struct_logical_loc": 75.0, "struct_cyclomatic_complexity": 18.0},
        },
        {
            "repository_id": "r2",
            "label": 1,
            "label_source": "github_bugfix_commit",
            "bug_type": "NULL_DEREFERENCE",
            "pair_id": "p2",
            "semantic_model_available": True,
            "dfg_metrics": {"semantic_model_available": 1.0, "dfg_unresolved_symbol_ratio": 0.6},
            "semantic_metrics": {"sem_semantic_level_code": 1.0, "sem_unresolved_symbol_ratio": 0.6, "sem_ca2000_count": 0.0},
            "structural_metrics": {"struct_logical_loc": 75.0, "struct_cyclomatic_complexity": 18.0},
        },
    ]
    preds = [0, 1, 0]
    probs = [0.2, 0.8, 0.3]

    sem = audit_semantic_completeness(records, preds)
    assert "sem_ca2000_count" in sem["always_zero_semantic_keys"]
    assert sem["error_rates_by_unresolved_bucket"]["0.0"]["fpr"] == 0.0
    assert sem["error_rates_by_unresolved_bucket"][">= 0.50"]["fpr"] == 1.0
    assert sem["error_rates_by_unresolved_bucket"][">= 0.50"]["fnr"] == 1.0

    err = audit_error_concentration(records, probs, preds)
    assert err["false_positives"] == 1
    assert err["false_negatives"] == 1
    assert err["repository_concentration"]["top_repositories"][0]["repository_id"] == "r2"
    assert err["by_method_complexity"]["struct_logical_loc"]["[60, inf)"]["count"] == 2


def test_v7_diagnostic_audit_read_only_parity_and_immutability() -> None:
    cfg = load_config()
    active_cfg_path = cfg.project_root / "4_AppBuild" / "Config" / "active_config.json"
    manifest_path = cfg.project_root / "4_AppBuild" / "Models" / "v7" / "v7_lo_N_20261207_124708" / "manifest.json"
    eval_rw7_path = cfg.project_root / "3_TestResults" / "v7" / "real_world_evaluation_v7.json"

    cfg_hash_before = _sha256_file(active_cfg_path)
    man_hash_before = _sha256_file(manifest_path)
    rw7_frozen = json.loads(eval_rw7_path.read_text(encoding="utf-8"))

    with sqlite3.connect(f"file:{cfg.db_path}?mode=ro", uri=True) as conn:
        ds_counts_before = conn.execute(
            "SELECT dataset_version, COUNT(*) FROM dataset_samples GROUP BY dataset_version ORDER BY dataset_version"
        ).fetchall()

    report = run_v7_diagnostic_audit(cfg, include_dev_specialist_cv=False)

    assert report["model_summary"]["model_version"] == "v7_lo_N_20261207_124708"
    assert report["model_summary"]["hybrid_rule_overrides_fired"] == {
        "independent_test": 0,
        "hard_negative_test": 0,
        "real_world_eval_v7": 0,
    }

    rw_err = report["error_analysis"]["real_world_eval_v7.0.0"]
    assert rw_err["total_samples"] == rw7_frozen["metrics"]["sample_count"] == 520
    assert rw_err["false_positives"] == rw7_frozen["metrics"]["fp"] == 140
    assert rw_err["false_negatives"] == rw7_frozen["metrics"]["fn"] == 106

    assert _sha256_file(active_cfg_path) == cfg_hash_before
    assert _sha256_file(manifest_path) == man_hash_before
    with sqlite3.connect(f"file:{cfg.db_path}?mode=ro", uri=True) as conn:
        ds_counts_after = conn.execute(
            "SELECT dataset_version, COUNT(*) FROM dataset_samples GROUP BY dataset_version ORDER BY dataset_version"
        ).fetchall()
    assert ds_counts_after == ds_counts_before
