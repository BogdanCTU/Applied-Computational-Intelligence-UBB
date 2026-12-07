"""Tests for CISE Project 2 v7.0.0 semantic-aware hybrid C# bug detection architecture."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import numpy as np
import pytest

from bug_detector.cli import main as cli_main
from bug_detector.collection.filters import classify_diff_defect_category_v7, is_inferredbugs_diff_verified_v7
from bug_detector.config import V7_EXPERIMENT_DEFINITIONS, load_config
from bug_detector.db import BugDetectorRepository, DatabaseManager
from bug_detector.features import FeaturePipeline
from bug_detector.ml import (
    BugDetectorPredictor,
    DefectSpecialistSuite,
    apply_hybrid_policy,
    compute_validated_confidence,
    select_v7_hybrid_rules,
    validate_deterministic_rules_on_oof,
)
from bug_detector.preprocessing.roslyn_bridge import RoslynPreprocessorClient

V7_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "v7"
REPO_ROOT = Path(__file__).resolve().parents[2]

REQUIRED_SECTION9_KEYS = {
    "prediction",
    "bug_probability",
    "decision_threshold",
    "confidence",
    "defect_category",
    "evidence",
    "source_location",
    "analysis_mode",
    "analysis_context",
    "model_version",
    "analyzer_version",
}


def _make_sample(idx: int, repo: str, label: int, bug_type: str, tokens: list[str], pat_bug: float = 0.0) -> dict:
    return {
        "sample_id": f"s_{idx}",
        "repository_id": repo,
        "label": label,
        "bug_type": bug_type if label == 1 else "NONE",
        "extraction_failed": False,
        "semantic_model_available": True,
        "tokens_normalized": tokens,
        "api_calls": ["StreamReader.ReadLine"] if label == 1 else ["string.IsNullOrWhiteSpace"],
        "ast_patterns": ["IfStatement->ReturnStatement"],
        "lexical_metrics": {"lex_token_count": float(len(tokens)), "lex_char_count": 80.0},
        "ast_metrics": {"ast_node_count": 20.0},
        "cfg_metrics": {"cfg_conditional_complexity": 3.0 if label == 1 else 2.0},
        "dfg_metrics": {"dfg_unresolved_symbol_ratio": 0.0, "dfg_undisposed_resource_allocations": pat_bug},
        "structural_metrics": {"struct_logical_loc": 10.0, "struct_cyclomatic_complexity": 3.0},
        "defect_pattern_metrics": {"pat_local_undisposed_disposable": pat_bug, "pat_null_guard_ratio": 0.0 if label == 1 else 0.5},
        "semantic_metrics": {"sem_semantic_level_code": 2.0, "sem_nullable_warning_count": pat_bug},
        "deterministic_findings": [],
    }


def test_standalone_method_mode_preserves_lines_and_semantic_context():
    cfg = load_config()
    src_buggy = (V7_FIXTURES / "standalone_buggy_method.cs").read_text(encoding="utf-8")
    src_clean = (V7_FIXTURES / "standalone_clean_method.cs").read_text(encoding="utf-8")

    with RoslynPreprocessorClient(cfg) as client:
        res_bug = client.analyze_source(src_buggy, file_path="Standalone.cs", mode="standalone_method")
        res_cln = client.analyze_source(src_clean, file_path="Standalone.cs", mode="standalone_method")

    assert res_bug.success is True
    assert res_bug.analysis_mode == "standalone_method"
    assert res_bug.analysis_context.synthetic_wrapper_used is True
    assert res_bug.analysis_context.semantic_level == "bcl_semantic_synthetic_wrapper"
    assert len(res_bug.methods) == 1
    m_bug = res_bug.methods[0]
    assert m_bug.start_line == 1
    assert m_bug.end_line == 6
    rule_ids = {f.rule_id for f in m_bug.deterministic_findings}
    assert "CS_LOCAL_RESOURCE_LEAK" in rule_ids or "CS_NULLABLE_FLOW_DEREF" in rule_ids
    for f in m_bug.deterministic_findings:
        assert 1 <= f.line <= 6
        assert f.evidence

    assert res_cln.success is True
    assert len(res_cln.methods) == 1
    assert not res_cln.methods[0].deterministic_findings


def test_full_class_mode_detects_class_and_member_findings():
    cfg = load_config()
    src_buggy = (V7_FIXTURES / "class_disposable_leak.cs").read_text(encoding="utf-8")
    src_clean = (V7_FIXTURES / "class_disposable_clean.cs").read_text(encoding="utf-8")

    with RoslynPreprocessorClient(cfg) as client:
        res_bug = client.analyze_source(src_buggy, file_path="LeakyFileCache.cs", mode="full_class")
        res_cln = client.analyze_source(src_clean, file_path="SafeFileCache.cs", mode="full_class")

    assert res_bug.success is True
    assert res_bug.analysis_mode == "full_class"
    assert len(res_bug.classes) == 1
    cls_bug = res_bug.classes[0]
    assert cls_bug.implements_idisposable is False
    assert "_writer" in cls_bug.undisposed_disposable_fields
    cls_rules = {f.rule_id for f in cls_bug.class_findings}
    assert "CS_CLASS_UNDISPOSED_DISPOSABLE_FIELD" in cls_rules
    assert "CS_CLASS_UNINITIALIZED_FIELD_DEREF" in cls_rules

    assert res_cln.success is True
    assert len(res_cln.classes) == 1
    cls_cln = res_cln.classes[0]
    assert cls_cln.implements_idisposable is True
    assert cls_cln.undisposed_disposable_fields == []
    assert not cls_cln.class_findings


def test_all_six_defect_categories_positive_and_negative():
    cfg = load_config()
    buggy_path = V7_FIXTURES / "all_categories_buggy.cs"
    clean_path = V7_FIXTURES / "all_categories_clean.cs"

    with RoslynPreprocessorClient(cfg) as client:
        res_bug = client.analyze_file_path(buggy_path)
        res_cln = client.analyze_file_path(clean_path)

    assert res_bug.success is True and res_cln.success is True
    by_name_bug = {m.method_name: m for m in res_bug.methods}
    expected = {
        "NullDerefBug": "NULL_DEREFERENCE",
        "ResourceLeakBug": "RESOURCE_LEAK",
        "BoundaryBug": "BOUNDARY_OR_INDEX_ERROR",
        "AsyncConcurrencyBug": "ASYNC_CONCURRENCY_DEFECT",
        "ExceptionHandlingBug": "EXCEPTION_HANDLING",
        "LogicDefectBug": "LOGIC_OR_CORRECTNESS_DEFECT",
    }
    for mname, expected_cat in expected.items():
        m = by_name_bug[mname]
        cats = {f.category for f in m.deterministic_findings}
        assert expected_cat in cats, f"Expected {expected_cat} in {mname}, got {m.deterministic_findings}"
        assert all(f.evidence and f.start_line >= m.start_line for f in m.deterministic_findings)

    for m in res_cln.methods:
        assert not m.deterministic_findings, f"False positive in clean method {m.method_name}: {m.deterministic_findings}"


def test_csproj_and_sln_msbuild_cross_project_semantic_resolution():
    cfg = load_config()
    sln_path = V7_FIXTURES / "SampleSolution" / "SampleSolution.sln"
    app_proj_path = V7_FIXTURES / "SampleSolution" / "AppService" / "AppService.csproj"

    with RoslynPreprocessorClient(cfg, timeout_seconds=120) as client:
        res_sln = client.analyze_solution(sln_path)
        res_proj = client.analyze_project(app_proj_path)

    for res, exp_mode in [(res_sln, "sln"), (res_proj, "csproj")]:
        assert res.success is True
        assert res.analysis_mode == exp_mode
        assert res.analysis_context.msbuild_loaded is True
        assert res.analysis_context.semantic_model_available is True
        assert res.analysis_context.project_references_resolved is True
        assert res.analysis_context.semantic_level == "msbuild_full_semantic"
        assert res.analysis_context.unresolved_symbol_ratio < 0.05

    by_name = {m.method_name: m for m in res_sln.methods}
    assert "GetCustomerCodeUnsafe" in by_name
    assert "GetCustomerCodeSafe" in by_name
    assert "ExportReceiptUnsafe" in by_name
    unsafe_rules = {f.rule_id for f in by_name["GetCustomerCodeUnsafe"].deterministic_findings}
    assert "CS_NULLABLE_FLOW_DEREF" in unsafe_rules
    assert not by_name["GetCustomerCodeSafe"].deterministic_findings
    leak_rules = {f.rule_id for f in by_name["ExportReceiptUnsafe"].deterministic_findings}
    assert "CS_LOCAL_RESOURCE_LEAK" in leak_rules or "CS_CA2000_RESOURCE_LEAK" in leak_rules


def test_defect_specialists_gate_and_hybrid_policy_and_confidence():
    # Build synthetic dev set with >=45 NULL_DEREFERENCE across 16 repos, and only 10 RESOURCE_LEAK
    records = []
    for i in range(48):
        repo = f"org/repo_{i % 16}"
        records.append(_make_sample(i, repo, 1, "NULL_DEREFERENCE", ["as", "null", "Length"], pat_bug=1.0))
        records.append(_make_sample(100 + i, repo, 0, "NONE", ["if", "is", "not", "null"], pat_bug=0.0))
    for i in range(10):
        records.append(_make_sample(300 + i, f"org/r_{i}", 1, "RESOURCE_LEAK", ["new", "StreamReader"], pat_bug=1.0))

    pipe = FeaturePipeline(groups=V7_EXPERIMENT_DEFINITIONS["M"])
    X, _ = pipe.fit_transform(records)
    gen_oof = np.array([0.75 if r["label"] == 1 else 0.25 for r in records])

    suite = DefectSpecialistSuite(min_positives=40, min_repos=15, random_state=42)
    stacked_oof, summary = suite.fit_with_oof(records, X, gen_oof)
    assert "NULL_DEREFERENCE" in summary["trained_categories"]
    assert "RESOURCE_LEAK" not in summary["trained_categories"]
    assert len(stacked_oof) == len(records)

    # Hybrid rule validation gate: noisy rule rejected, sound rule promoted
    rule_records = [
        {"label": 1, "deterministic_findings": [{"rule_id": "CS_EXACT_LENGTH_INDEX", "category": "BOUNDARY_OR_INDEX_ERROR"}]},
        {"label": 1, "deterministic_findings": [{"rule_id": "CS_EXACT_LENGTH_INDEX", "category": "BOUNDARY_OR_INDEX_ERROR"}]},
        {"label": 0, "deterministic_findings": [{"rule_id": "CS_NOISY_RULE", "category": "LOGIC_OR_CORRECTNESS_DEFECT"}]},
        {"label": 0, "deterministic_findings": [{"rule_id": "CS_NOISY_RULE", "category": "LOGIC_OR_CORRECTNESS_DEFECT"}]},
        {"label": 1, "deterministic_findings": [{"rule_id": "CS_NOISY_RULE", "category": "LOGIC_OR_CORRECTNESS_DEFECT"}]},
    ]
    stats = validate_deterministic_rules_on_oof(rule_records)
    promoted = select_v7_hybrid_rules(stats, min_precision=0.80, min_fires=5, allow_zero_fp_sound_rules=True)
    assert "CS_EXACT_LENGTH_INDEX" in promoted
    assert "CS_NOISY_RULE" not in promoted

    verdict, eff_p, conf, trig = apply_hybrid_policy(0.30, rule_records[0]["deterministic_findings"], promoted, 0.45)
    assert verdict == "BUG"
    assert eff_p >= 0.80
    assert len(trig) == 1

    cinfo = compute_validated_confidence(
        probability=eff_p,
        decision_threshold=0.45,
        calibration_bins=[{"mean_predicted": 0.85, "fraction_positive": 0.88}],
        triggered_rules=trig,
        validated_rules=promoted,
    )
    assert cinfo["prediction"] == "BUG"
    assert 0.0 <= cinfo["confidence"] <= 1.0
    assert cinfo["empirical_bin_precision"] == 0.88
    assert "margin" in cinfo["confidence_definition"].lower()


def test_prediction_contract_error_handling_cli_and_sqlite_persistence(tmp_path):
    cfg = load_config()
    predictor = BugDetectorPredictor(config=cfg)

    # 1. Standalone method contract check
    standalone_src = (V7_FIXTURES / "standalone_buggy_method.cs").read_text(encoding="utf-8")
    res_sa = predictor.predict_source(standalone_src, file_name="MethodOnly.cs", analysis_mode="standalone_method", persist_run=False)
    assert res_sa["analysis_status"] == "OK"
    assert res_sa["analysis_mode"] == "standalone_method"
    m0 = res_sa["methods"][0]
    assert REQUIRED_SECTION9_KEYS.issubset(m0.keys())
    assert m0["prediction"] in {"BUG", "CLEAN"}
    assert m0["prediction"] != "UNCERTAIN"
    assert m0["analysis_context"]["synthetic_wrapper_used"] is True

    # 2. Malformed & unsupported error guards
    malformed = (Path(__file__).resolve().parent / "fixtures" / "malformed_syntax.cs").read_text(encoding="utf-8")
    res_err = predictor.predict_source(malformed, file_name="Broken.cs", persist_run=False)
    assert res_err["analysis_status"] == "ANALYSIS_ERROR"

    bad_ext = tmp_path / "notes.txt"
    bad_ext.write_text("hello", encoding="utf-8")
    res_bad = predictor.predict_path(bad_ext, persist_run=False)
    assert res_bad["analysis_status"] == "ANALYSIS_ERROR"

    # 3. CLI multi-mode smoke check + SQLite migration 003 persistence check on temp DB copy
    sln_path = V7_FIXTURES / "SampleSolution" / "SampleSolution.sln"
    rc_code = cli_main(["detect", "--code", "public int Add(int a, int b) => a + b;", "--mode", "standalone_method", "--no-persist"])
    assert rc_code == 0
    rc_sln = cli_main(["detect", str(sln_path), "--no-persist"])
    assert rc_sln == 0

    tmp_db = tmp_path / "test_v7.db"
    src_conn = sqlite3.connect(str(cfg.db_path))
    dst_conn = sqlite3.connect(str(tmp_db))
    src_conn.backup(dst_conn)
    src_conn.close()
    dst_conn.close()

    test_cfg = cfg.model_copy(update={"database_relpath": str(tmp_db)})
    p_db = BugDetectorPredictor(config=test_cfg)
    p_db.predict_path(sln_path, input_mode="cli", persist_run=True)
    c = sqlite3.connect(str(tmp_db))
    try:
        run_row = c.execute(
            "SELECT analysis_mode, analyzer_version, analysis_context_json, class_findings_json FROM detection_runs ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
        assert run_row[0] == "sln"
        assert run_row[1] == "roslyn-v7.0.0"
        assert "msbuild_loaded" in run_row[2]
        pred_row = c.execute(
            "SELECT defect_category, evidence_json, source_location_json, analysis_mode, member_kind FROM prediction_results ORDER BY prediction_id DESC LIMIT 1"
        ).fetchone()
        assert pred_row[3] == "sln"
        assert pred_row[2] is not None and "file_path" in pred_row[2]
    finally:
        c.close()


def test_v7_filters_fix_if_regex_and_datasets_are_disjoint():
    # Ensure `if (x > 0)` is NO LONGER falsely labeled NULL_DEREFERENCE
    cat, ok, reason = classify_diff_defect_category_v7(
        "Fix calculation when count > 0",
        "int F(int x) { return x; }",
        "int F(int x) { if (x > 0) return x; return 0; }",
    )
    assert cat != "NULL_DEREFERENCE"

    ok_ib, ib_reason = is_inferredbugs_diff_verified_v7(
        "NULL_DEREFERENCE",
        "int F(int x, Node n) { return n.Val; }",
        "int F(int x, Node n) { if (x > 0) return n.Val; return 0; }",
    )
    assert ok_ib is False
    assert ib_reason == "null_no_strict_guard_fix"

    # Verify dataset isolation across v5/v6/rw6/v7/rw7 if built in SQLite
    cfg = load_config()
    if cfg.db_path.exists():
        c = sqlite3.connect(str(cfg.db_path))
        try:
            vers = {r[0] for r in c.execute("SELECT dataset_version FROM dataset_versions").fetchall()}
            assert "v5.0.0" in vers
            assert "v6.0.0" in vers
            if "v7.0.0" in vers and "real_world_eval_v7.0.0" in vers:
                v7_repos = {r[0] for r in c.execute("SELECT DISTINCT repository_id FROM dataset_samples WHERE dataset_version='v7.0.0'").fetchall()}
                rw6_repos = {r[0] for r in c.execute("SELECT DISTINCT repository_id FROM dataset_samples WHERE dataset_version='real_world_eval_v6.0.0'").fetchall()}
                rw7_repos = {r[0] for r in c.execute("SELECT DISTINCT repository_id FROM dataset_samples WHERE dataset_version='real_world_eval_v7.0.0'").fetchall()}
                assert not (v7_repos & rw6_repos)
                assert not (v7_repos & rw7_repos)
                assert not (rw6_repos & rw7_repos)
                v7_hashes = {r[0] for r in c.execute("SELECT DISTINCT source_hash FROM dataset_samples WHERE dataset_version='v7.0.0'").fetchall()}
                rw7_hashes = {r[0] for r in c.execute("SELECT DISTINCT source_hash FROM dataset_samples WHERE dataset_version='real_world_eval_v7.0.0'").fetchall()}
                assert not (v7_hashes & rw7_hashes)
        finally:
            c.close()
