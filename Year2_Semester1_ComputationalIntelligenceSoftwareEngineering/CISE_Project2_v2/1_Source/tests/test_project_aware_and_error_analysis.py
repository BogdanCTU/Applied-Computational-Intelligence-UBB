"""Unit and integration tests for Phase A-D error analysis, Roslyn project-aware context, and repo-grouped CV."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd

from application.inference import classify_csharp_code, clear_inference_cache
from dataset.preprocessors.context_resolver import (
    build_context_list_for_dataframe,
    resolve_enclosing_file_for_record,
)
from dataset.preprocessors.roslyn_context_features import (
    ROSLYN_ALL_CONTEXT_FEATURE_NAMES,
    ROSLYN_CONTEXT_DEPENDENT_FEATURES,
    ContextAwareImputerScaler,
    RoslynContextFeatureTransformer,
    extract_roslyn_context_features_batch,
    inspect_csharp_project,
)
from dataset.preprocessors.roslyn_features import is_roslyn_available
from models.cv_evaluator import run_repo_grouped_cv
from models.error_analyzer import analyze_advanced_errors
from models.evaluator import select_operating_points_on_validation
from models.improved_models import ImprovedBugClassifier


FIXTURE_PROJECT_DIR = Path(__file__).resolve().parent / "fixtures" / "sample_csharp_project"


def test_advanced_error_analysis_all_groupings(sample_csharp_df, tmp_path: Path):
    df = sample_csharp_df.copy().reset_index(drop=True)
    probs = np.linspace(0.25, 0.85, len(df))
    th = 0.55
    preds = (probs >= th).astype(int)
    pred_df = pd.DataFrame(
        {
            "sample_id": df["sample_id"],
            "actual_label": df["label"].astype(int),
            "predicted_label": preds,
            "predicted_class": ["Bugged" if p == 1 else "Clean" for p in preds],
            "bugged_probability": probs,
            "clean_probability": 1.0 - probs,
            "threshold": [th] * len(df),
            "model_name": ["adv_test_model"] * len(df),
        }
    )
    out_dir = tmp_path / "adv_errors"
    summary = analyze_advanced_errors(
        pred_df=pred_df,
        split_df=df,
        model_name="adv_test_model",
        output_dir=out_dir,
        split_label="val",
    )
    assert summary["is_descriptive_only"] is False
    for key in (
        "error_by_bug_category",
        "error_by_source",
        "error_by_sample_type",
        "top_error_repositories",
        "error_by_complexity_bucket",
        "error_by_length_bucket",
        "error_by_semantic_availability",
        "feature_means_by_outcome",
        "pair_analysis",
    ):
        assert key in summary, f"Missing grouping '{key}'"
    assert (out_dir / "advanced_errors_adv_test_model.json").exists()
    assert (out_dir / "all_enriched_adv_test_model.csv").exists()
    assert (out_dir / "false_positives_adv_test_model.csv").exists()
    assert (out_dir / "false_negatives_adv_test_model.csv").exists()


def test_roslyn_project_aware_csproj_and_sln_analysis(tmp_path: Path):
    sln_path = FIXTURE_PROJECT_DIR / "DemoApp.sln"
    assert sln_path.exists()
    if not is_roslyn_available():
        return

    report = inspect_csharp_project(sln_path, target_file="OrderService.cs", target_method="BuggyFactoryLeak")
    assert report["project_files_loaded"] >= 2
    assert report["resolved_refs_count"] > 0
    assert any("ThirdParty.MockOrm" in pkg for pkg in report["unresolved_packages"])
    assert report["features"]["ctx_has_project_context"] == 1.0
    assert report["features"]["ctx_target_located"] == 1.0
    assert report["features"]["ctx_unresolved_package_refs_count"] >= 1.0

    # Compare isolated snippet vs project-aware context on cross-project patterns
    codes = [
        "public int BuggyFactoryLeak() { var handle = ResourceFactory.OpenHandle(); return handle.ReadLength(); }",
        "public int CleanHelperDisposed() { var handle = ResourceFactory.OpenHandle(); int len = handle.ReadLength(); CleanupHelper.DisposeHandle(handle); return len; }",
        "public int TargetNullableParam(string? payload) { if (payload == null) throw new ArgumentNullException(nameof(payload)); return payload.Length; }",
        "public int BuggyNullableFieldRead() { return _cachedToken.Length; }",
        "public class BuggyFieldLeak { private MemoryStream? _stream; public void Initialize() { _stream = new MemoryStream(); } }",
        "public sealed class CleanDisposableHolder : IDisposable { private MemoryStream? _stream; public void Initialize() { _stream = new MemoryStream(); } public void Dispose() { _stream?.Dispose(); } }",
    ]
    ctxs = [{"project_path": str(sln_path), "target_file_path": "OrderService.cs"} for _ in codes]

    iso = extract_roslyn_context_features_batch(codes, contexts=None, cache_path=tmp_path / "iso.json", use_cache=False)
    proj = extract_roslyn_context_features_batch(codes, contexts=ctxs, cache_path=tmp_path / "proj.json", use_cache=False)

    # In isolation, context-dependent features must remain None (never silently zeroed)
    assert iso[0]["ctx_has_project_context"] == 0.0
    assert iso[0]["ctx_context_idisposable_unmanaged"] is None

    # With project context:
    # 1. Cross-project IDisposable factory leak detected
    assert proj[0]["ctx_callee_returns_disposable_count"] >= 1.0
    assert proj[0]["ctx_context_idisposable_unmanaged"] >= 1.0
    # 2. Callee disposal reduces false-positive unmanaged disposable count to 0
    assert proj[1]["ctx_callee_disposes_arg_count"] >= 1.0
    assert proj[1]["ctx_context_idisposable_unmanaged"] == 0.0
    # 3. Caller relationship & null argument detected
    assert proj[2]["ctx_callers_in_scope_count"] >= 1.0
    assert proj[2]["ctx_caller_passes_null_count"] >= 1.0
    # 4. Inherited nullable field dereference from BaseRepository detected
    assert proj[3]["ctx_nullable_field_unguarded_deref"] >= 1.0
    assert proj[3]["ctx_target_null_diags"] >= 1.0
    # 5. Field disposal contract distinguishes BuggyFieldLeak vs CleanDisposableHolder
    assert proj[4]["ctx_enclosing_class_implements_disposable"] == 0.0
    assert proj[4]["ctx_disposable_in_undisposed_field"] >= 1.0
    assert proj[5]["ctx_enclosing_class_implements_disposable"] == 1.0
    assert proj[5]["ctx_disposable_in_undisposed_field"] == 0.0
    assert proj[5]["ctx_context_idisposable_unmanaged"] == 0.0


def test_missing_context_not_silently_zeroed_and_imputer_scaler(tmp_path: Path):
    tf = RoslynContextFeatureTransformer(
        dll_path=tmp_path / "missing.dll",
        cache_path=tmp_path / "ctx_cache.json",
        use_cache=False,
    )
    arr = tf.transform(["public int Foo() { return 1; }", "public int Bar() { return 2; }"])
    assert arr.shape == (2, len(ROSLYN_ALL_CONTEXT_FEATURE_NAMES))
    # Context-dependent tail columns must be NaN (never 0.0)
    dep_start = len(ROSLYN_ALL_CONTEXT_FEATURE_NAMES) - len(ROSLYN_CONTEXT_DEPENDENT_FEATURES)
    assert np.all(np.isnan(arr[:, dep_start:]))

    # ContextAwareImputerScaler computes statistics only over finite entries and maps NaN -> 0.0
    raw = np.array([[1.0, np.nan], [3.0, 10.0], [np.nan, 20.0]], dtype=np.float64)
    scaler = ContextAwareImputerScaler().fit(raw)
    assert math.isclose(scaler.mean_[0], 2.0, rel_tol=1e-6)
    assert math.isclose(scaler.mean_[1], 15.0, rel_tol=1e-6)
    out = scaler.transform(raw)
    assert np.all(np.isfinite(out))
    assert out[0, 1] == 0.0
    assert out[2, 0] == 0.0
    assert out[0, 0] == -1.0
    assert out[1, 0] == 1.0


def test_dataset_context_resolver_label_free(tmp_path: Path):
    ib_dir = tmp_path / "ib_extracted" / "RepoOne" / "42"
    ib_dir.mkdir(parents=True)
    method_clean = "public int Add(int a, int b) { return a + b; }"
    method_bug = "public int Add(int a, int b) { return a - b; }"
    (ib_dir / "file_before.txt").write_text(f"class Calc {{ {method_bug} }}", encoding="utf-8")
    (ib_dir / "file_after.txt").write_text(f"class Calc {{ {method_clean} }}", encoding="utf-8")

    # Note: deliberately omit 'label' key to prove resolution is strictly label-free
    rec_clean = {
        "sample_id": "s1",
        "source": "inferredbugs",
        "pair_id": "inferredbugs::RepoOne::42",
        "code": method_clean,
        "file_path": "Calc.cs",
    }
    ctx = resolve_enclosing_file_for_record(rec_clean, inferredbugs_extracted_dir=ib_dir.parents[1])
    assert ctx["context_source"] == "inferredbugs_enclosing_file"
    assert method_clean in ctx["enclosing_file"]
    assert method_bug not in ctx["enclosing_file"]

    unmatched = {
        "sample_id": "s2",
        "source": "commitpack",
        "pair_id": "commitpack::abc",
        "code": method_clean,
        "file_path": "Other.cs",
    }
    ctx_none = resolve_enclosing_file_for_record(unmatched, inferredbugs_extracted_dir=ib_dir.parents[1])
    assert ctx_none["context_source"] == "none"
    assert ctx_none["enclosing_file"] is None

    df = pd.DataFrame([rec_clean, unmatched])
    ctxs, stats = build_context_list_for_dataframe(df, inferredbugs_extracted_dir=ib_dir.parents[1])
    assert len(ctxs) == 2
    assert stats["with_enclosing_file"] == 1
    assert stats["coverage_rate"] == 0.5


def test_repo_grouped_cv_zero_repo_leakage_and_operating_points(sample_csharp_df):
    cv_summary, oof_probs = run_repo_grouped_cv(
        train_df=sample_csharp_df,
        model_variant="ast_hgb",
        feature_profile="baseline_ast",
        n_splits=3,
        seed=42,
        use_context=False,
    )
    assert cv_summary["repo_disjoint_verified"] is True
    assert cv_summary["oof_samples"] == len(sample_csharp_df)
    assert oof_probs.shape == (len(sample_csharp_df),)

    y_val = np.array([0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1])
    y_probs = np.array([0.10, 0.20, 0.30, 0.40, 0.50, 0.72, 0.55, 0.65, 0.75, 0.80, 0.85, 0.92])
    ops = select_operating_points_on_validation(y_val, y_probs, oof_y=y_val, oof_probs=y_probs)
    for k in ("high_precision_080", "high_precision_075", "balanced_recall_p70", "f05_optimal", "f1_optimal", "pr_curve_table"):
        assert k in ops
    assert ops["high_precision_080"]["metrics"]["precision_bugged"] >= 0.80
    assert ops["balanced_recall_p70"]["metrics"]["recall_bugged"] >= ops["high_precision_080"]["metrics"]["recall_bugged"]


def test_context_feature_profiles_save_load_and_inference(sample_csharp_df, tmp_path: Path):
    clear_inference_cache()
    codes = sample_csharp_df["code"].tolist()
    labels = sample_csharp_df["label"].tolist()
    repos = sample_csharp_df["repository"].tolist()
    pair_ids = (sample_csharp_df["pair_id"].astype(str) + "::" + sample_csharp_df["sample_type"].astype(str)).tolist()

    for mvar, prof in [
        ("ast_hgb", "roslyn_project_context"),
        ("hybrid_ensemble", "combined_context"),
        ("pair_contrastive_lr", "combined_context"),
    ]:
        clf = ImprovedBugClassifier(model_variant=mvar, seed=42, feature_profile=prof)
        clf.fit(codes, labels, train_repos=repos, train_pair_ids=pair_ids)
        probs = clf.predict_proba(codes[:3])
        assert probs.shape == (3,)
        assert np.all((probs >= 0.0) & (probs <= 1.0))

        save_dir = tmp_path / f"{mvar}_{prof}"
        clf.save(save_dir, threshold=0.55)
        reloaded = ImprovedBugClassifier.load(save_dir)
        assert reloaded.feature_profile == prof
        assert np.allclose(probs, reloaded.predict_proba(codes[:3]))

        res = classify_csharp_code(
            source_code="public int TestMethod(string? s) { return s.Length; }",
            model_dir=save_dir,
            project_path=FIXTURE_PROJECT_DIR / "DemoApp.sln",
        )
        assert res["classification"] in {"Clean", "Bugged"}
        assert 0.0 <= res["bugged_probability"] <= 1.0
