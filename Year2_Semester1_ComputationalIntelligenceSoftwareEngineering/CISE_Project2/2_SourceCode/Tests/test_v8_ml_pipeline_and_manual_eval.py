"""Comprehensive automated tests for CISE Project 2 v8.0.0 evidence verification, ML pipeline, and manual evaluation."""

from __future__ import annotations

import csv
import json
import sqlite3
from pathlib import Path

import numpy as np
import pytest

from bug_detector.cli import main as cli_main
from bug_detector.collection.deduplicator import detect_and_filter_near_duplicates
from bug_detector.collection.manual_annotation import export_annotation_queue, import_manual_annotations
from bug_detector.collection.models import DatasetSampleRecord
from bug_detector.collection.v8_evidence_verifier import (
    classify_v8_commit_message,
    is_excluded_v8_path,
    verify_method_defect_evidence,
    verify_postfix_clean_evidence,
)
from bug_detector.config import V8_EXPERIMENT_DEFINITIONS, load_config
from bug_detector.db import BugDetectorRepository, DatabaseManager, run_migrations
from bug_detector.features import FeaturePipeline
from bug_detector.ml.calibration import calibrate_precision_oriented_threshold
from bug_detector.ml.manual_evaluation import (
    compute_manual_evaluation_metrics,
    generate_manual_evaluation_pack,
    score_manual_evaluation_file,
)
from bug_detector.ml.predictor import BugDetectorPredictor
from bug_detector.ml.registry import save_model_bundle
from bug_detector.ml.splitting import build_repository_splits, make_grouped_cv_splits, verify_zero_leakage
from bug_detector.ml.v8_experiments import _build_v8_estimator
from bug_detector.preprocessing import RoslynPreprocessorClient


def test_v8_evidence_verifier_null_leak_and_postfix_gates() -> None:
    # 1. Path & commit message filtering
    assert is_excluded_v8_path("src/Views/MainWindow.xaml.cs")[0] is True
    assert is_excluded_v8_path("TestHarness/Runner.cs")[0] is True
    assert is_excluded_v8_path("src/Core/StreamProcessor.cs")[0] is False

    assert classify_v8_commit_message("Fix null reference in parser")[0] is True
    assert classify_v8_commit_message("Dark mode UI icon spacing tweaks")[0] is False
    assert classify_v8_commit_message("Bump NuGet dependencies")[0] is False

    # 2. Roslyn-backed method defect & post-fix verification
    with RoslynPreprocessorClient() as client:
        # Genuine RESOURCE_LEAK fixed with using
        leak_b = client.analyze_source(
            (
                "using System.IO;\nclass C {\n"
                "  string Read(string p) {\n"
                "    var info = p.Trim();\n"
                "    var sr = new StreamReader(info);\n"
                "    var text = sr.ReadToEnd();\n"
                "    return text;\n"
                "  }\n}"
            ),
            mode="file",
            enable_net_analyzers=False,
        ).methods[0]
        leak_a = client.analyze_source(
            (
                "using System.IO;\nclass C {\n"
                "  string Read(string p) {\n"
                "    var info = p.Trim();\n"
                "    using var sr = new StreamReader(info);\n"
                "    var text = sr.ReadToEnd();\n"
                "    return text;\n"
                "  }\n}"
            ),
            mode="file",
            enable_net_analyzers=False,
        ).methods[0]
        ev_leak = verify_method_defect_evidence(leak_b, leak_a, "Fix stream leak", "github_bugfix")
        assert ev_leak.verified is True and ev_leak.category == "RESOURCE_LEAK"
        cln_leak = verify_postfix_clean_evidence(leak_b, leak_a, ev_leak, subsequently_bugfixed=False)
        assert cln_leak.verified_clean is True

        # Re-indented existing `using` must be rejected (no net disposal increase)
        reindent_b = client.analyze_source(
            (
                "using System.IO;\nclass C {\n"
                "  string Read(string p, bool flag) {\n"
                "    var info = p.Trim();\n"
                "    using var sr = new StreamReader(info);\n"
                "    var text = sr.ReadToEnd();\n"
                "    return text;\n"
                "  }\n}"
            ),
            mode="file",
            enable_net_analyzers=False,
        ).methods[0]
        reindent_a = client.analyze_source(
            (
                "using System.IO;\nclass C {\n"
                "  string Read(string p, bool flag) {\n"
                "    var info = p.Trim();\n"
                "    if (flag) {\n"
                "      using var sr = new StreamReader(info);\n"
                "      var text = sr.ReadToEnd();\n"
                "      return text;\n"
                "    }\n"
                "    return string.Empty;\n"
                "  }\n}"
            ),
            mode="file",
            enable_net_analyzers=False,
        ).methods[0]
        # Note: pure branch wrap with net_disp == 0 -> must reject!
        ev_reindent = verify_method_defect_evidence(reindent_b, reindent_a, "Refactor block", "github_bugfix")
        assert ev_reindent.verified is False

        # Genuine NULL_DEREFERENCE fixed on bound variable `item`
        null_b = client.analyze_source(
            (
                "using System.Linq;\nclass C {\n"
                "  int F(string[] arr) {\n"
                "    var count = arr.Length;\n"
                "    var item = arr.FirstOrDefault();\n"
                "    var len = item.Length;\n"
                "    return count + len;\n"
                "  }\n}"
            ),
            mode="file",
            enable_net_analyzers=False,
        ).methods[0]
        null_a = client.analyze_source(
            (
                "using System.Linq;\nclass C {\n"
                "  int F(string[] arr) {\n"
                "    var count = arr.Length;\n"
                "    var item = arr.FirstOrDefault();\n"
                "    if (item == null) return 0;\n"
                "    var len = item.Length;\n"
                "    return count + len;\n"
                "  }\n}"
            ),
            mode="file",
            enable_net_analyzers=False,
        ).methods[0]
        ev_null = verify_method_defect_evidence(null_b, null_a, "Fix null reference", "github_bugfix")
        assert ev_null.verified is True and ev_null.category == "NULL_DEREFERENCE"
        # Post-fix clean gate rejects if file was subsequently bug-fixed
        cln_subseq = verify_postfix_clean_evidence(null_b, null_a, ev_null, subsequently_bugfixed=True)
        assert cln_subseq.verified_clean is False and cln_subseq.reason == "postfix_subsequently_bugfixed"

        # Bare `null` argument noise must be rejected
        arg_b = client.analyze_source(
            (
                "class C {\n"
                "  void F(int x) {\n"
                "    int a = x + 1;\n"
                "    int b = a * 2;\n"
                "    Call(b, 1);\n"
                "    Call(a, 2);\n"
                "  }\n"
                "  void Call(int a, object? b) {}\n}"
            ),
            mode="file",
            enable_net_analyzers=False,
        ).methods[0]
        arg_a = client.analyze_source(
            (
                "class C {\n"
                "  void F(int x) {\n"
                "    int a = x + 1;\n"
                "    int b = a * 2;\n"
                "    Call(b, null);\n"
                "    Call(a, 2);\n"
                "  }\n"
                "  void Call(int a, object? b) {}\n}"
            ),
            mode="file",
            enable_net_analyzers=False,
        ).methods[0]
        ev_arg = verify_method_defect_evidence(arg_b, arg_a, "Fix call", "github_bugfix")
        assert ev_arg.verified is False


def test_near_duplicate_filter_and_zero_leakage_splits() -> None:
    toks = ["public", "int", "Compute", "(", "int", "x", ")", "{", "if", "(", "x", ">", "0", ")", "return", "x", "*", "2", ";", "return", "0", ";", "}"]
    base = dict(
        repository_url="https://github.com/org/repo",
        commit_sha="abc123",
        file_path="Core/Calc.cs",
        class_name="Calc",
        method_name="Compute",
        method_signature="int Compute(int)",
        source_code="public int Compute(int x) { if (x > 0) return x * 2; return 0; }",
        normalized_source="public int Compute ( int x ) { if ( x > 0 ) return x * 2 ; return 0 ; }",
        label=0,
        label_source="verified_ordinary_clean",
        verification_status="test_backed_verified",
        bug_type="NONE",
        collection_timestamp="2026-12-07T00:00:00Z",
        dataset_version="v8.0.0",
    )
    recs = [
        DatasetSampleRecord(
            sample_id="s1", repository_id="org/repo_a", source_hash="h1", structural_hash="sh1",
            features_payload={"tokens_normalized": toks}, **base,
        ),
        DatasetSampleRecord(
            sample_id="s2", repository_id="org/repo_b", source_hash="h2", structural_hash="sh2",
            features_payload={"tokens_normalized": toks}, **base,
        ),
    ]
    kept, excl, stats = detect_and_filter_near_duplicates(recs, similarity_threshold=0.90, ngram_size=5)
    assert len(kept) == 1
    assert stats["cross_repo_near_duplicates_removed"] == 1
    assert excl[0].exclusion_reason == "cross_repo_near_duplicate"

    # Verify zero-leakage repository split assertions
    split_recs = [
        {
            "sample_id": f"id_{i}",
            "repository_id": f"org/r_{i // 2}",
            "label": i % 2,
            "label_source": "github_bugfix_commit" if i % 2 == 1 else "github_post_fix",
            "pair_id": f"p_{i // 2}",
            "source_hash": f"sh_{i}",
            "commit_timestamp": f"2025-0{(i % 9) + 1}-01T00:00:00Z",
        }
        for i in range(16)
    ]
    splits = build_repository_splits(split_recs, independent_test_fraction=0.25, random_state=42)
    verify_zero_leakage(splits["dev"], splits["independent_test"], splits["hard_negative_test"])


def test_precision_risk_features_threshold_and_ml_models(tmp_path: Path, temp_config) -> None:
    with RoslynPreprocessorClient(temp_config) as client:
        m_bug = client.analyze_source(
            "using System.IO;\nusing System.Threading.Tasks;\nclass C { async Task<int> Run(string? s, string p) { var r = new StreamReader(p); var x = await GetAsync(); return s.Length + x.Length; } Task<string?> GetAsync() => Task.FromResult<string?>(null); }",
            mode="file",
            enable_net_analyzers=False,
        ).methods[0]
        m_cln = client.analyze_source(
            "using System.IO;\nclass C { int Safe(string? s, string p) { if (s == null) return 0; using var r = new StreamReader(p); return s.Length + r.Read(); } }",
            mode="file",
            enable_net_analyzers=False,
        ).methods[0]

    def _to_rec(m, sid: str, repo: str, lbl: int) -> dict:
        return {
            "sample_id": sid,
            "repository_id": repo,
            "label": lbl,
            "bug_type": "RESOURCE_LEAK" if lbl == 1 else "NONE",
            "source_code": m.raw_source,
            "extraction_failed": False,
            "semantic_model_available": True,
            "tokens_normalized": m.tokens_normalized,
            "api_calls": m.api_calls,
            "ast_patterns": m.ast_patterns,
            "lexical_metrics": m.lexical_metrics,
            "ast_metrics": m.ast_metrics,
            "cfg_metrics": m.cfg_metrics,
            "dfg_metrics": m.dfg_metrics,
            "structural_metrics": m.structural_metrics,
            "defect_pattern_metrics": m.defect_pattern_metrics,
            "semantic_metrics": m.semantic_metrics,
            "deterministic_findings": [],
        }

    records = []
    for i in range(24):
        lbl = 1 if i % 2 == 0 else 0
        m = m_bug if lbl == 1 else m_cln
        records.append(_to_rec(m, f"s_{i}", f"org/repo_{i // 2}", lbl))

    pipe = FeaturePipeline(groups=V8_EXPERIMENT_DEFINITIONS["P"])
    X, _ = pipe.fit_transform(records)
    assert X.shape[0] == 24 and np.all(np.isfinite(X.toarray()))
    fnames = pipe.get_feature_names()
    assert "pr_nullable_param_unchecked_deref_count" in fnames
    assert "pr_undisposed_alloc_ratio" in fnames
    idx_np = fnames.index("pr_nullable_param_unchecked_deref_count")
    assert X[0, idx_np] >= 1.0 and X[1, idx_np] == 0.0

    # Validation-only threshold selection targeting >= 0.75 precision
    y_val = np.array([0] * 40 + [1] * 20)
    p_val = np.array([0.2 + 0.01 * (i % 20) for i in range(40)] + [0.65 + 0.015 * i for i in range(20)])
    thr_res = calibrate_precision_oriented_threshold(y_val, p_val, target_precision=0.75, min_recall=0.20)
    assert thr_res.target_precision_met is True
    assert thr_res.oof_precision >= 0.75

    # Test all required v8 model families train cleanly & produce binary output + local_evidence
    y_arr = np.array([r["label"] for r in records])
    folds = make_grouped_cv_splits(records, n_splits=3, random_state=42)
    assert len(folds) == 3

    temp_config.models_dir_relpath = str(tmp_path / "models_v8")
    repo = BugDetectorRepository(DatabaseManager(temp_config.db_path))
    repo.register_dataset_version("v8-test", "test", {"valid_records": len(records)})

    for alg in [
        "LogisticRegression",
        "LinearSVC",
        "RandomForestClassifier",
        "ExtraTreesClassifier",
        "GradientBoostingClassifier",
        "HistGradientBoostingClassifier",
    ]:
        clf = _build_v8_estimator(alg, random_state=42)
        clf.fit(X, y_arr)
        probs = clf.predict_proba(X)[:, 1]
        assert np.all((probs >= 0.0) & (probs <= 1.0))

    # Save ExtraTrees bundle & verify predictor + CLI batch-dir + manual eval pack
    et_clf = _build_v8_estimator("ExtraTreesClassifier", random_state=42)
    et_clf.fit(X, y_arr)
    bundle = {
        "model_version": "v8_test_model",
        "analyzer_version": "roslyn-v7.0.0",
        "algorithm": "ExtraTreesClassifier",
        "experiment_code": "P",
        "binary_mode": True,
        "dataset_version": "v8-test",
        "feature_groups": list(V8_EXPERIMENT_DEFINITIONS["P"]),
        "feature_schema": pipe.schema_dict(),
        "feature_pipeline": pipe,
        "estimator": et_clf,
        "hyperparameters": {"algorithm": "ExtraTreesClassifier"},
        "calibration_method": "none",
        "decision_threshold": 0.55,
        "threshold_low": 0.55,
        "threshold_center": 0.55,
        "threshold_high": 0.55,
        "validated_hybrid_rules": {},
    }
    save_model_bundle("v8_test_model", bundle, config=temp_config, activate=True)

    predictor = BugDetectorPredictor(model_path_or_version="v8_test_model", config=temp_config)
    res = predictor.predict_source("public int F(string? s) { return s.Length; }", analysis_mode="standalone_method", persist_run=False)
    assert res["analysis_status"] == "OK"
    assert res["methods"][0]["prediction"] in {"BUG", "CLEAN"}
    assert res["methods"][0]["local_evidence"]["top_feature_contributions"]

    # Manual evaluation pack generation + scoring
    pack_dir = tmp_path / "manual_eval"
    pack_info = generate_manual_evaluation_pack(
        bundle=bundle,
        records=records[:6],
        split_name="test_split",
        out_dir=pack_dir,
        max_clean_sample=3,
        config=temp_config,
        persist_to_db=True,
    )
    assert Path(pack_info["csv_path"]).exists()
    assert Path(pack_info["json_path"]).exists()
    assert Path(pack_info["markdown_path"]).exists()

    # Pending check: before human review, precision must be None and status PENDING_MANUAL_REVIEW
    pending_metrics = score_manual_evaluation_file(Path(pack_info["csv_path"]), config=temp_config, persist=False)
    assert pending_metrics["target_precision_status"] == "PENDING_MANUAL_REVIEW"
    assert pending_metrics["manually_verified_bug_precision"] is None

    # Simulate professor marking 4 CORRECT and 1 INCORRECT BUG predictions -> 80% precision >= 75%
    sim_items = [
        {"predicted_label": "BUG", "evaluator_verdict": "CORRECT"},
        {"predicted_label": "BUG", "evaluator_verdict": "CORRECT"},
        {"predicted_label": "BUG", "evaluator_verdict": "CORRECT"},
        {"predicted_label": "BUG", "evaluator_verdict": "CORRECT"},
        {"predicted_label": "BUG", "evaluator_verdict": "INCORRECT"},
        {"predicted_label": "CLEAN", "evaluator_verdict": "CORRECT"},
    ]
    sim_m = compute_manual_evaluation_metrics(sim_items, target_precision=0.75)
    assert sim_m["manually_verified_bug_precision"] == 0.8
    assert sim_m["target_precision_status"] == "MET"
    assert sim_m["precision_wilson_95_ci"]["low"] > 0.0

    # Batch-dir + CSV export CLI check
    cs_dir = tmp_path / "cs_batch"
    cs_dir.mkdir()
    (cs_dir / "A.cs").write_text("public class A { public int Id(int x) => x; }", encoding="utf-8")
    out_csv = tmp_path / "batch_out.csv"
    rc = cli_main(
        [
            "detect",
            "--batch-dir",
            str(cs_dir),
            "--output",
            str(out_csv),
            "--model",
            str(tmp_path / "models_v8" / "v8_test_model" / "model.joblib"),
            "--no-persist",
            "--json",
        ]
    )
    assert rc == 0 and out_csv.exists()
    with out_csv.open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 1 and rows[0]["prediction"] in {"BUG", "CLEAN"}


def test_manual_annotation_workflow_never_fabricates_labels(tmp_path: Path, temp_config) -> None:
    run_migrations(temp_config.db_path)
    repo = BugDetectorRepository(DatabaseManager(temp_config.db_path))
    sample = DatasetSampleRecord(
        sample_id="ann_s1",
        repository_id="org/r1",
        repository_url="https://github.com/org/r1",
        commit_sha="c1",
        file_path="Core/A.cs",
        class_name="A",
        method_name="M",
        method_signature="void M()",
        source_code="void M() { int x = 1; }",
        normalized_source="void M ( ) { int x = 1 ; }",
        structural_hash="sh_ann_1",
        label=0,
        label_source="verified_ordinary_clean",
        verification_status="test_backed_verified",
        bug_type="NONE",
        source_hash="hash_ann_1",
        collection_timestamp="2026-12-07T00:00:00Z",
        dataset_version="v8-ann",
        label_confidence="standard",
        manual_verification_status="pending",
    )
    repo.replace_dataset_contents(
        dataset_version="v8-ann",
        description="ann test",
        repositories=[{"repository_id": "org/r1", "full_name": "org/r1", "repository_url": "https://github.com/org/r1", "source_origin": "hard_negative"}],
        samples=[sample.model_dump()],
        exclusions=[],
        stats={"valid_records": 1, "clean_count": 1, "repository_count": 1},
    )

    q_paths = export_annotation_queue("v8-ann", tmp_path / "ann", limit=10, config=temp_config)
    assert q_paths["csv"].exists() and q_paths["json"].exists()
    # Importing untouched PENDING file must NOT mark sample verified
    imp1 = import_manual_annotations(q_paths["json"], reviewer_name="Prof", config=temp_config)
    assert imp1["applied_human_verdicts"] == 0 and imp1["pending_rows"] == 1

    # Explicitly confirm one row -> updates DB status
    data = json.loads(q_paths["json"].read_text(encoding="utf-8"))
    data[0]["manual_verdict"] = "CONFIRMED_CLEAN"
    reviewed_json = tmp_path / "ann" / "reviewed.json"
    reviewed_json.write_text(json.dumps(data), encoding="utf-8")
    imp2 = import_manual_annotations(reviewed_json, reviewer_name="Prof", config=temp_config)
    assert imp2["applied_human_verdicts"] == 1
    with sqlite3.connect(str(temp_config.db_path)) as conn:
        st_val = conn.execute("SELECT manual_verification_status FROM dataset_samples WHERE sample_id = 'ann_s1'").fetchone()[0]
    assert st_val == "confirmed_clean"


def test_preserved_v5_v6_v7_artifacts_intact() -> None:
    cfg = load_config()
    root = cfg.project_root
    for rel in [
        "1_Database/Datasets/v5/csharp_bug_detection_v5.0.0.parquet",
        "1_Database/Datasets/v6/csharp_bug_detection_v6.0.0.parquet",
        "1_Database/Datasets/v6/real_world_eval_v6.0.0.parquet",
        "1_Database/Datasets/v7/csharp_bug_detection_v7.0.0.parquet",
        "1_Database/Datasets/v7/real_world_eval_v7.0.0.parquet",
        "3_TestResults/v5/evaluation_summary_v5.json",
        "3_TestResults/v6/real_world_evaluation_v6.json",
        "3_TestResults/v7/real_world_evaluation_v7.json",
        "4_AppBuild/Models/v5/rf_I_v5.0.0_20261126_150933/model.joblib",
        "4_AppBuild/Models/v6/v6_ra_J_20261205_194031/model.joblib",
        "4_AppBuild/Models/v7/v7_lo_N_20261207_124708/model.joblib",
    ]:
        assert (root / rel).exists(), f"Preserved artifact missing: {rel}"

    with sqlite3.connect(f"file:{cfg.db_path}?mode=ro", uri=True) as conn:
        counts = dict(
            conn.execute(
                "SELECT dataset_version, COUNT(*) FROM dataset_samples GROUP BY dataset_version"
            ).fetchall()
        )
    assert counts.get("v5.0.0") == 5275
    assert counts.get("v6.0.0") == 4707
    assert counts.get("real_world_eval_v6.0.0") == 1067
    assert counts.get("v7.0.0") == 4540
    assert counts.get("real_world_eval_v7.0.0") == 520
