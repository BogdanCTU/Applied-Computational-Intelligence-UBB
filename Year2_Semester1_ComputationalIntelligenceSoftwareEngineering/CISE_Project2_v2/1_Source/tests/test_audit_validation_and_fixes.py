"""Regression tests for audit-discovered methodological, inference, CLI, and GUI fixes."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.pipeline import FeatureUnion
from streamlit.testing.v1 import AppTest

from application.cli import build_parser
from application.config import REPORTS_DIR, SOURCE_DIR
from application.inference import BugDetectionInferenceEngine, clear_inference_cache
from application.views.evaluate import _resolve_saved_report_dir
from dataset.preprocessors.roslyn_features import is_roslyn_available
from models.cv_evaluator import _build_nested_oof_ensemble
from models.experiment_manager import ModelRegistry
from models.improved_models import ImprovedBugClassifier


FIXTURE_PROJECT_DIR = Path(__file__).resolve().parent / "fixtures" / "sample_csharp_project"


def test_hybrid_lr_inner_cv_no_preprocessing_leakage(sample_csharp_df, monkeypatch):
    """FeatureUnion.fit_transform must only fit strictly inside each inner fold tr_idx, never full train."""
    fit_sizes: list[int] = []
    orig_fit_transform = FeatureUnion.fit_transform

    def _spy_fit_transform(self, X, y=None, **fit_params):
        fit_sizes.append(len(X))
        return orig_fit_transform(self, X, y, **fit_params)

    monkeypatch.setattr(FeatureUnion, "fit_transform", _spy_fit_transform)

    codes = sample_csharp_df["code"].tolist()
    labels = sample_csharp_df["label"].tolist()
    repos = sample_csharp_df["repository"].tolist()
    n_total = len(codes)

    clf = ImprovedBugClassifier(model_variant="hybrid_lr", seed=42, feature_profile="baseline_ast")
    clf.fit(codes, labels, train_repos=repos, inner_cv_splits=3)

    # First 3 calls are inner CV folds (< n_total); last call is full-train refit (== n_total)
    assert len(fit_sizes) == 4
    assert all(sz < n_total for sz in fit_sizes[:-1])
    assert fit_sizes[-1] == n_total


def test_cv_ensemble_reports_zero_coupling_equal_weight_pr_auc():
    rng = np.random.default_rng(42)
    repos = [f"repo_{i // 2}" for i in range(40)]
    y = np.array([0, 1] * 20, dtype=int)
    oof_hlr = np.clip(0.25 + 0.45 * y + rng.normal(0, 0.12, 40), 0.01, 0.99)
    oof_hgb = np.clip(0.30 + 0.40 * y + rng.normal(0, 0.12, 40), 0.01, 0.99)
    oof_rf = np.clip(0.28 + 0.42 * y + rng.normal(0, 0.12, 40), 0.01, 0.99)

    summary, nested_oof, weights = _build_nested_oof_ensemble(
        y=y,
        repos=repos,
        oof_hlr=oof_hlr,
        oof_hgb=oof_hgb,
        oof_rf=oof_rf,
        n_splits=4,
    )
    assert nested_oof.shape == (40,)
    assert "oof_equal_weight_pr_auc" in summary
    assert 0.0 <= summary["oof_equal_weight_pr_auc"] <= 1.0
    assert "weight_selection_note" in summary
    assert abs(sum(weights.values()) - 1.0) < 1e-6


def test_inference_calibration_flag_accuracy(sample_csharp_df, tmp_path: Path):
    clear_inference_cache()
    codes = sample_csharp_df["code"].tolist()
    labels = sample_csharp_df["label"].tolist()
    repos = sample_csharp_df["repository"].tolist()
    pairs = (sample_csharp_df["pair_id"].astype(str) + "::" + sample_csharp_df["sample_type"].astype(str)).tolist()
    sample_code = "public int Check(string s) { return s.Length; }"

    expected_calibrated = {
        "ast_rf": True,
        "pair_contrastive_lr": True,
        "ast_hgb": False,
        "hybrid_lr": False,
        "hybrid_ensemble": False,
    }
    for variant, exp_cal in expected_calibrated.items():
        clf = ImprovedBugClassifier(model_variant=variant, seed=42, feature_profile="baseline_ast")
        clf.fit(codes, labels, train_repos=repos, train_pair_ids=pairs)
        mdir = tmp_path / f"m_{variant}"
        clf.save(mdir, threshold=0.50, extra_metadata={"model_variant": variant})
        eng = BugDetectionInferenceEngine(model_dir=mdir, device="cpu")
        res = eng.predict(sample_code)
        assert res["probability_calibrated"] is exp_cal, f"Failed calibration flag for {variant}"


def test_inference_project_context_valid_missing_and_snippet_model(sample_csharp_df, tmp_path: Path):
    clear_inference_cache()
    codes = sample_csharp_df["code"].tolist()
    labels = sample_csharp_df["label"].tolist()
    repos = sample_csharp_df["repository"].tolist()

    # 1. Context-aware model
    ctx_clf = ImprovedBugClassifier(model_variant="hybrid_lr", seed=42, feature_profile="combined_context")
    ctx_clf.fit(codes, labels, train_repos=repos)
    ctx_dir = tmp_path / "ctx_model"
    ctx_clf.save(ctx_dir, threshold=0.50, extra_metadata={"model_variant": "hybrid_lr"})
    ctx_eng = BugDetectionInferenceEngine(model_dir=ctx_dir, device="cpu")

    # Missing project path -> graceful fallback + explicit warning
    miss_res = ctx_eng.predict(
        "public int Test(string s) { return s.Length; }",
        project_path=tmp_path / "does_not_exist.csproj",
    )
    assert miss_res["classification"] in {"Clean", "Bugged"}
    assert miss_res["project_context"]["requested"] is True
    assert miss_res["project_context"]["used_by_model"] is False
    assert miss_res["project_context"]["status"] == "missing_project_path"
    assert any("Project path not found" in w for w in miss_res["project_context"]["warnings"])

    # Real DemoApp.sln project (including unresolved NuGet package handling)
    if is_roslyn_available():
        sln_path = FIXTURE_PROJECT_DIR / "DemoApp.sln"
        order_cs = FIXTURE_PROJECT_DIR / "ServiceApp" / "OrderService.cs"
        valid_res = ctx_eng.predict(
            order_cs.read_text(encoding="utf-8"),
            project_path=sln_path,
            target_file_path="OrderService.cs",
        )
        pc = valid_res["project_context"]
        assert pc["requested"] is True
        assert pc["used_by_model"] is True
        assert pc["status"] == "project_context_loaded"
        assert pc["project_files_loaded"] >= 2
        assert any("ThirdParty.MockOrm" in p for p in pc["unresolved_packages"])
        assert any("Unresolved package references" in w for w in pc["warnings"])

    # 2. Snippet-only model ignores project context cleanly with explicit warning
    snip_clf = ImprovedBugClassifier(model_variant="hybrid_lr", seed=42, feature_profile="baseline_ast")
    snip_clf.fit(codes, labels, train_repos=repos)
    snip_dir = tmp_path / "snip_model"
    snip_clf.save(snip_dir, threshold=0.50, extra_metadata={"model_variant": "hybrid_lr"})
    snip_eng = BugDetectionInferenceEngine(model_dir=snip_dir, device="cpu")
    snip_res = snip_eng.predict(
        "public int Test(string s) { return s.Length; }",
        project_path=FIXTURE_PROJECT_DIR / "DemoApp.sln",
    )
    assert snip_res["project_context"]["used_by_model"] is False
    if is_roslyn_available():
        assert snip_res["project_context"]["status"] == "ignored_by_snippet_model"
        assert any("does not use project-level context" in w for w in snip_res["project_context"]["warnings"])


def test_gui_classify_project_context_and_evaluate_report_resolution(sample_csharp_df, tmp_path: Path, monkeypatch):
    import application.ui_state as ui_state_mod

    models_dir = tmp_path / "models"
    mdir = models_dir / "fixture_comb_ctx"
    clf = ImprovedBugClassifier(model_variant="hybrid_lr", seed=42, feature_profile="combined_context")
    clf.fit(sample_csharp_df["code"].tolist(), sample_csharp_df["label"].tolist())
    clf.save(mdir, threshold=0.50, extra_metadata={"model_variant": "hybrid_lr"})

    reg = ModelRegistry(registry_path=models_dir / "model_registry.json", models_dir=models_dir)
    reg.register_model(
        model_id="fixture_comb_ctx",
        model_name="hybrid_lr",
        model_version="v4_comb_ctx",
        model_type="improved_ml",
        architecture="hybrid_lr:combined_context",
        dataset_version="v3_expanded",
        validation_metrics={"precision_bugged": 0.80, "recall_bugged": 0.30, "f1_bugged": 0.44},
        selected_threshold=0.50,
        artifact_path=mdir,
        is_best=True,
    )
    ui_state_mod.get_registered_models_cached.clear()
    monkeypatch.setattr(ui_state_mod, "get_registered_models_cached", lambda: reg.list_models())

    at = AppTest.from_file(str(SOURCE_DIR / "application" / "app.py"), default_timeout=25)
    at.run()
    assert not at.exception

    at.text_area(key="code_input").set_value(
        "public int BuggyLen(string? text) { return text.Length; }"
    ).run()
    at.text_input(key="project_context_path").set_value(
        str(tmp_path / "missing_project.csproj")
    ).run()
    at.button(key="classify_btn").click().run()
    assert not at.exception
    rendered = "\n".join(str(el.value) for el in at.warning)
    assert "Project path not found" in rendered

    if is_roslyn_available():
        at.text_input(key="project_context_path").set_value(
            str(FIXTURE_PROJECT_DIR / "DemoApp.sln")
        ).run()
        at.text_input(key="project_target_file").set_value("OrderService.cs").run()
        at.button(key="classify_btn").click().run()
        assert not at.exception
        status_text = "\n".join(str(el.value) for el in at.text)
        assert "project_context_loaded" in status_text

    # Verify _resolve_saved_report_dir routes v4 reports cleanly
    if (REPORTS_DIR / "v4_context_v3_expanded").exists():
        assert (
            _resolve_saved_report_dir("hybrid_ensemble__v3_expanded__v4_comb_ctx", "v3_expanded")
            == REPORTS_DIR / "v4_context_v3_expanded"
        )
    if (REPORTS_DIR / "v4_context_v2_audited").exists():
        assert (
            _resolve_saved_report_dir("hybrid_ensemble__v3_expanded__v4_comb_ctx", "v2_audited")
            == REPORTS_DIR / "v4_context_v2_audited"
        )
    if (REPORTS_DIR / "v4_v2_audited_context_ablation").exists():
        assert (
            _resolve_saved_report_dir("hybrid_ensemble__v2_audited__v4_comb_ctx", "v2_audited")
            == REPORTS_DIR / "v4_v2_audited_context_ablation"
        )


def test_cli_cv_experiments_parser():
    parser = build_parser()
    args = parser.parse_args(
        ["cv-experiments", "--dataset-version", "v3_expanded", "--no-save-artifacts", "--n-splits", "5"]
    )
    assert args.command == "cv-experiments"
    assert args.dataset_version == "v3_expanded"
    assert args.no_save_artifacts is True
    assert args.n_splits == 5
