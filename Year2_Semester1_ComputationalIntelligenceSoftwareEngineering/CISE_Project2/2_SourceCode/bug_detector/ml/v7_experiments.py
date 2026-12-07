"""Controlled semantic-aware hybrid ML experiments and locked real-world evaluation for v7.0.0."""

from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesClassifier, HistGradientBoostingClassifier, RandomForestClassifier, VotingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score, roc_curve
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import MaxAbsScaler

from bug_detector.collection.v7_dataset_builder import load_permanently_excluded_v6_eval_repos
from bug_detector.config.settings import V7_EXPERIMENT_DEFINITIONS, AppConfig, FeatureConfig, load_config
from bug_detector.db import BugDetectorRepository, DatabaseManager
from bug_detector.explainability.global_importance import compute_global_importances
from bug_detector.features import FeaturePipeline
from bug_detector.logging_utils import get_logger
from bug_detector.ml.calibration import calibrate_binary_threshold
from bug_detector.ml.defect_classifiers import CANONICAL_DEFECT_CATEGORIES, DefectSpecialistSuite
from bug_detector.ml.evaluator import analyze_false_positives_and_negatives, compute_binary_metrics_with_ci
from bug_detector.ml.hybrid import (
    DenseCompatibleClassifier,
    apply_hybrid_policy,
    select_v7_hybrid_rules,
    select_validated_rules,
    validate_deterministic_rules_on_oof,
)
from bug_detector.ml.registry import save_model_bundle
from bug_detector.ml.splitting import build_repository_splits, make_grouped_cv_splits, verify_zero_leakage
from bug_detector.ml.trainer import load_dataset_records_from_db
from bug_detector.preprocessing.roslyn_bridge import RoslynPreprocessorClient

logger = get_logger(__name__)


def _build_base_estimator(algorithm: str, random_state: int = 42) -> Any:
    if algorithm == "RandomForestClassifier":
        return RandomForestClassifier(
            n_estimators=300,
            max_depth=20,
            min_samples_split=4,
            min_samples_leaf=2,
            max_features="sqrt",
            class_weight="balanced_subsample",
            random_state=random_state,
            n_jobs=-1,
        )
    if algorithm == "ExtraTreesClassifier":
        return ExtraTreesClassifier(
            n_estimators=320,
            max_depth=24,
            min_samples_split=4,
            min_samples_leaf=2,
            max_features="sqrt",
            class_weight="balanced_subsample",
            random_state=random_state,
            n_jobs=-1,
        )
    if algorithm == "HistGradientBoostingClassifier":
        return DenseCompatibleClassifier(
            HistGradientBoostingClassifier(
                max_iter=250,
                max_depth=8,
                learning_rate=0.05,
                min_samples_leaf=20,
                class_weight="balanced",
                random_state=random_state,
            )
        )
    if algorithm == "LogisticRegression":
        return make_pipeline(
            MaxAbsScaler(),
            LogisticRegression(max_iter=1500, class_weight="balanced", C=1.0, random_state=random_state),
        )
    if algorithm == "SoftVotingEnsemble":
        return DenseCompatibleClassifier(
            VotingClassifier(
                estimators=[
                    (
                        "rf",
                        RandomForestClassifier(
                            n_estimators=220,
                            max_depth=20,
                            min_samples_leaf=2,
                            class_weight="balanced_subsample",
                            random_state=random_state,
                            n_jobs=-1,
                        ),
                    ),
                    (
                        "et",
                        ExtraTreesClassifier(
                            n_estimators=220,
                            max_depth=24,
                            min_samples_leaf=2,
                            class_weight="balanced_subsample",
                            random_state=random_state,
                            n_jobs=-1,
                        ),
                    ),
                    (
                        "hgb",
                        HistGradientBoostingClassifier(
                            max_iter=200,
                            max_depth=8,
                            learning_rate=0.05,
                            min_samples_leaf=20,
                            class_weight="balanced",
                            random_state=random_state,
                        ),
                    ),
                ],
                voting="soft",
            )
        )
    raise ValueError(f"Unsupported algorithm: {algorithm}")


def _evaluate_oof_predictions(
    name: str,
    dev_records: list[dict[str, Any]],
    oof_probs: np.ndarray,
    feature_groups: list[str],
    experiment_code: str,
    algorithm: str,
    target_precision: float,
    min_recall: float,
    random_state: int,
    duration_s: float,
    validated_rules: dict[str, float] | None = None,
    defect_specialists_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    y_dev = np.array([int(r["label"]) for r in dev_records], dtype=int)
    if validated_rules:
        eff_oof_probs = np.array(
            [
                apply_hybrid_policy(
                    ml_prob=float(p),
                    findings=r.get("deterministic_findings") or [],
                    validated_rules=validated_rules,
                    ml_threshold=0.5,
                )[1]
                for p, r in zip(oof_probs, dev_records)
            ],
            dtype=float,
        )
        thr_res = calibrate_binary_threshold(
            y_true=y_dev,
            y_prob=eff_oof_probs,
            target_precision=target_precision,
            min_recall=min_recall,
            calibration_method="none",
        )
        y_pred_oof = np.array(
            [
                1
                if apply_hybrid_policy(
                    ml_prob=float(p),
                    findings=r.get("deterministic_findings") or [],
                    validated_rules=validated_rules,
                    ml_threshold=thr_res.decision_threshold,
                )[0]
                == "BUG"
                else 0
                for p, r in zip(oof_probs, dev_records)
            ],
            dtype=int,
        )
        eval_probs = eff_oof_probs
    else:
        thr_res = calibrate_binary_threshold(
            y_true=y_dev,
            y_prob=oof_probs,
            target_precision=target_precision,
            min_recall=min_recall,
            calibration_method="none",
        )
        y_pred_oof = (oof_probs >= thr_res.decision_threshold).astype(int)
        eval_probs = oof_probs

    oof_metrics = compute_binary_metrics_with_ci(
        y_true=y_dev,
        y_prob=eval_probs,
        decision_threshold=thr_res.decision_threshold,
        repository_ids=[str(r["repository_id"]) for r in dev_records],
        y_pred_override=y_pred_oof,
        n_bootstrap=200,
        random_state=random_state,
    )
    return {
        "experiment_name": name,
        "experiment_code": experiment_code,
        "algorithm": algorithm,
        "feature_groups": list(feature_groups),
        "calibration_method": "none",
        "hybrid_rules_count": len(validated_rules or {}),
        "validated_hybrid_rules": dict(validated_rules or {}),
        "defect_specialists_summary": defect_specialists_summary,
        "decision_threshold": thr_res.decision_threshold,
        "target_precision_met_oof": thr_res.target_precision_met,
        "oof_metrics": oof_metrics,
        "oof_probs": eval_probs,
        "threshold_sweep": thr_res.threshold_sweep,
        "duration_s": duration_s,
    }


def _run_cv_for_model(
    name: str,
    dev_records: list[dict[str, Any]],
    feature_groups: list[str],
    feature_cfg: FeatureConfig,
    algorithm: str,
    folds: list[tuple[np.ndarray, np.ndarray]],
    target_precision: float = 0.75,
    min_recall: float = 0.50,
    random_state: int = 42,
) -> tuple[dict[str, Any], np.ndarray]:
    t0 = time.perf_counter()
    y_dev = np.array([int(r["label"]) for r in dev_records], dtype=int)
    oof_probs = np.zeros(len(dev_records), dtype=float)
    for tr_idx, va_idx in folds:
        tr_recs = [dev_records[i] for i in tr_idx]
        va_recs = [dev_records[i] for i in va_idx]
        pipe = FeaturePipeline(groups=feature_groups, feature_config=feature_cfg)
        X_tr, _ = pipe.fit_transform(tr_recs)
        X_va, _ = pipe.transform(va_recs)
        clf = _build_base_estimator(algorithm, random_state=random_state)
        clf.fit(X_tr, y_dev[tr_idx])
        oof_probs[va_idx] = clf.predict_proba(X_va)[:, 1]
    dur = round(time.perf_counter() - t0, 2)
    exp = _evaluate_oof_predictions(
        name=name,
        dev_records=dev_records,
        oof_probs=oof_probs,
        feature_groups=feature_groups,
        experiment_code=feature_cfg.experiment_code,
        algorithm=algorithm,
        target_precision=target_precision,
        min_recall=min_recall,
        random_state=random_state,
        duration_s=dur,
    )
    return exp, oof_probs


def _run_leakfree_specialist_cv(
    name: str,
    dev_records: list[dict[str, Any]],
    feature_groups: list[str],
    feature_cfg: FeatureConfig,
    generalist_algorithm: str,
    generalist_oof_probs: np.ndarray,
    folds: list[tuple[np.ndarray, np.ndarray]],
    target_precision: float = 0.75,
    min_recall: float = 0.50,
    random_state: int = 42,
) -> tuple[dict[str, Any], DefectSpecialistSuite, np.ndarray]:
    """Run leak-free per-fold FeaturePipeline + DefectSpecialistSuite stacking strictly on dev folds."""
    t0 = time.perf_counter()
    y_dev = np.array([int(r["label"]) for r in dev_records], dtype=int)
    clean_mask = y_dev == 0

    # Check sufficiency gate globally on dev
    qualifying_cats: list[str] = []
    dev_audit: list[dict[str, Any]] = []
    for cat in CANONICAL_DEFECT_CATEGORIES:
        pos_idx = [i for i, r in enumerate(dev_records) if int(r["label"]) == 1 and str(r.get("bug_type", "")).upper() == cat]
        pos_repos = {str(dev_records[i]["repository_id"]) for i in pos_idx}
        if len(pos_idx) >= 40 and len(pos_repos) >= 15:
            qualifying_cats.append(cat)
            dev_audit.append({"category": cat, "dev_positive_count": len(pos_idx), "dev_repo_count": len(pos_repos), "trained": True, "skip_reason": None})
        else:
            dev_audit.append({"category": cat, "dev_positive_count": len(pos_idx), "dev_repo_count": len(pos_repos), "trained": False, "skip_reason": "below_gate"})

    oof_cat_probs: dict[str, np.ndarray] = {c: np.zeros(len(dev_records), dtype=float) for c in qualifying_cats}
    for tr_idx, va_idx in folds:
        tr_recs = [dev_records[i] for i in tr_idx]
        va_recs = [dev_records[i] for i in va_idx]
        pipe = FeaturePipeline(groups=feature_groups, feature_config=feature_cfg)
        X_tr, _ = pipe.fit_transform(tr_recs)
        X_va, _ = pipe.transform(va_recs)
        for cat in qualifying_cats:
            sub_local = [
                k for k, gi in enumerate(tr_idx)
                if clean_mask[gi] or (int(dev_records[gi]["label"]) == 1 and str(dev_records[gi].get("bug_type", "")).upper() == cat)
            ]
            y_sub = np.array([1 if int(tr_recs[k]["label"]) == 1 else 0 for k in sub_local], dtype=int)
            if len(np.unique(y_sub)) < 2:
                continue
            est = DefectSpecialistSuite._build_specialist_estimator(random_state)
            est.fit(X_tr[sub_local], y_sub)
            oof_cat_probs[cat][va_idx] = est.predict_proba(X_va)[:, 1]

    if qualifying_cats:
        Z_dev = np.column_stack([generalist_oof_probs] + [oof_cat_probs[c] for c in qualifying_cats])
        stacked_oof = np.zeros(len(dev_records), dtype=float)
        for tr_idx, va_idx in folds:
            meta = LogisticRegression(max_iter=1000, C=0.5, class_weight="balanced", random_state=random_state)
            meta.fit(Z_dev[tr_idx], y_dev[tr_idx])
            stacked_oof[va_idx] = meta.predict_proba(Z_dev[va_idx])[:, 1]
    else:
        stacked_oof = np.asarray(generalist_oof_probs, dtype=float)

    # Fit final suite object on full dev for persistence/summary
    full_pipe = FeaturePipeline(groups=feature_groups, feature_config=feature_cfg)
    X_dev_full, _ = full_pipe.fit_transform(dev_records)
    suite = DefectSpecialistSuite(min_positives=40, min_repos=15, random_state=random_state)
    _, summary = suite.fit_with_oof(dev_records, X_dev_full, generalist_oof_probs, folds=folds)
    dur = round(time.perf_counter() - t0, 2)

    exp = _evaluate_oof_predictions(
        name=name,
        dev_records=dev_records,
        oof_probs=stacked_oof,
        feature_groups=feature_groups,
        experiment_code=feature_cfg.experiment_code,
        algorithm=f"{generalist_algorithm}+DefectSpecialists",
        target_precision=target_precision,
        min_recall=min_recall,
        random_state=random_state,
        duration_s=dur,
        defect_specialists_summary=summary,
    )
    return exp, suite, stacked_oof


def _compute_repo_level_summary(
    records: list[dict[str, Any]],
    y_true: np.ndarray,
    y_pred: np.ndarray,
) -> dict[str, Any]:
    by_repo: dict[str, list[int]] = {}
    for i, r in enumerate(records):
        by_repo.setdefault(str(r["repository_id"]), []).append(i)
    repo_rows: list[dict[str, Any]] = []
    accs, precs, recs = [], [], []
    for rid, idxs in sorted(by_repo.items()):
        yt = y_true[idxs]
        yp = y_pred[idxs]
        tp = int(np.sum((yp == 1) & (yt == 1)))
        fp = int(np.sum((yp == 1) & (yt == 0)))
        fn = int(np.sum((yp == 0) & (yt == 1)))
        acc = float(np.mean(yt == yp))
        accs.append(acc)
        prec = tp / (tp + fp) if (tp + fp) > 0 else None
        rec = tp / (tp + fn) if (tp + fn) > 0 else None
        if prec is not None:
            precs.append(prec)
        if rec is not None:
            recs.append(rec)
        repo_rows.append(
            {
                "repository_id": rid,
                "samples": len(idxs),
                "bugs": int(np.sum(yt == 1)),
                "clean": int(np.sum(yt == 0)),
                "accuracy": round(acc, 4),
                "precision": round(prec, 4) if prec is not None else None,
                "recall": round(rec, 4) if rec is not None else None,
            }
        )
    return {
        "repository_count": len(repo_rows),
        "macro_repo_accuracy": round(float(np.mean(accs)), 4) if accs else None,
        "macro_repo_precision": round(float(np.mean(precs)), 4) if precs else None,
        "macro_repo_recall": round(float(np.mean(recs)), 4) if recs else None,
        "per_repository": repo_rows,
    }


def _evaluate_final_bundle_binary(
    bundle: dict[str, Any],
    records: list[dict[str, Any]],
    n_bootstrap: int = 1000,
) -> tuple[dict[str, Any], np.ndarray, np.ndarray, np.ndarray]:
    if not records:
        return {"sample_count": 0, "bug_count": 0, "clean_count": 0, "repository_count": 0, "coverage": 1.0}, np.array([]), np.array([]), np.array([])
    X, _ = bundle["feature_pipeline"].transform(records)
    y = np.array([int(r["label"]) for r in records], dtype=int)
    raw_probs = bundle["estimator"].predict_proba(X)[:, 1]
    suite: DefectSpecialistSuite | None = bundle.get("defect_specialists")
    if suite is not None:
        raw_probs, _, _ = suite.predict(X, raw_probs)

    t = float(bundle["decision_threshold"])
    v_rules = bundle.get("validated_hybrid_rules") or {}

    if v_rules:
        preds = np.zeros(len(records), dtype=int)
        eff_probs = np.zeros(len(records), dtype=float)
        for i, (p, r) in enumerate(zip(raw_probs, records)):
            verdict, ep, _, _ = apply_hybrid_policy(
                ml_prob=float(p),
                findings=r.get("deterministic_findings") or [],
                validated_rules=v_rules,
                ml_threshold=t,
            )
            preds[i] = 1 if verdict == "BUG" else 0
            eff_probs[i] = ep
    else:
        eff_probs = raw_probs
        preds = (raw_probs >= t).astype(int)

    metrics = compute_binary_metrics_with_ci(
        y_true=y,
        y_prob=eff_probs,
        decision_threshold=t,
        repository_ids=[str(r["repository_id"]) for r in records],
        y_pred_override=preds,
        n_bootstrap=n_bootstrap,
        random_state=42,
    )
    metrics["repository_level"] = _compute_repo_level_summary(records, y, preds)
    return metrics, y, eff_probs, preds


def _generate_v7_plots(
    exp_df: pd.DataFrame,
    rw_metrics: dict[str, Any],
    y_rw: np.ndarray,
    probs_rw: np.ndarray,
    out_dir: Path,
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(12, 5.2))
    x = np.arange(len(exp_df))
    w = 0.2
    ax.bar(x - 1.5 * w, exp_df["oof_precision"].fillna(0), width=w, label="OOF Precision")
    ax.bar(x - 0.5 * w, exp_df["oof_accuracy"].fillna(0), width=w, label="OOF Accuracy")
    ax.bar(x + 0.5 * w, exp_df["oof_recall"].fillna(0), width=w, label="OOF Recall")
    ax.bar(x + 1.5 * w, exp_df["oof_pr_auc"].fillna(0), width=w, label="OOF PR-AUC")
    ax.axhline(0.75, color="red", linestyle="--", linewidth=1, label="Target Precision/Acc 0.75")
    ax.axhline(0.50, color="gray", linestyle=":", linewidth=1, label="Min Recall 0.50")
    ax.set_xticks(x)
    ax.set_xticklabels(exp_df["experiment_name"], rotation=30, ha="right", fontsize=8)
    ax.set_ylim(0, 1.0)
    ax.set_ylabel("Score")
    ax.set_title("v7.0.0 Controlled Experiments — Validation OOF Comparison")
    ax.legend(loc="upper right", fontsize=8)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_dir / "v7_experiments_comparison.png", dpi=150)
    plt.close(fig)

    cm = np.array(rw_metrics.get("confusion_matrix", [[0, 0], [0, 0]]))
    fig, ax = plt.subplots(figsize=(4.6, 4.1))
    im = ax.imshow(cm, cmap="Blues")
    ax.set_xticks([0, 1])
    ax.set_yticks([0, 1])
    ax.set_xticklabels(["CLEAN (0)", "BUG (1)"])
    ax.set_yticklabels(["CLEAN (0)", "BUG (1)"])
    ax.set_xlabel("Predicted")
    ax.set_ylabel("Actual")
    ax.set_title("v7 Unseen Real-World Eval Confusion Matrix")
    for i in range(2):
        for j in range(2):
            ax.text(j, i, str(cm[i, j]), ha="center", va="center", color="black", fontsize=12)
    fig.colorbar(im, ax=ax, fraction=0.046)
    fig.tight_layout()
    fig.savefig(out_dir / "real_world_eval_v7_confusion_matrix.png", dpi=150)
    plt.close(fig)

    if len(y_rw) >= 20 and len(np.unique(y_rw)) >= 2:
        prec_c, rec_c, _ = precision_recall_curve(y_rw, probs_rw)
        ap = average_precision_score(y_rw, probs_rw)
        fig, ax = plt.subplots(figsize=(5.0, 4.2))
        ax.plot(rec_c, prec_c, label=f"PR-AUC = {ap:.4f}")
        ax.axhline(0.75, color="red", linestyle="--", linewidth=1, label="Target Precision = 0.75")
        ax.set_xlabel("Recall")
        ax.set_ylabel("Precision")
        ax.set_title("v7 Real-World Precision-Recall Curve")
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.legend()
        ax.grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(out_dir / "real_world_eval_v7_pr_curve.png", dpi=150)
        plt.close(fig)

        fpr_c, tpr_c, _ = roc_curve(y_rw, probs_rw)
        rauc = roc_auc_score(y_rw, probs_rw)
        fig, ax = plt.subplots(figsize=(5.0, 4.2))
        ax.plot(fpr_c, tpr_c, label=f"ROC-AUC = {rauc:.4f}")
        ax.plot([0, 1], [0, 1], "k--", label="Random")
        ax.set_xlabel("False Positive Rate")
        ax.set_ylabel("True Positive Rate")
        ax.set_title("v7 Real-World ROC Curve")
        ax.legend()
        ax.grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(out_dir / "real_world_eval_v7_roc_curve.png", dpi=150)
        plt.close(fig)

    bins = rw_metrics.get("calibration_bins") or []
    if bins:
        fig, ax = plt.subplots(figsize=(5.0, 4.2))
        mp = [b["mean_predicted"] for b in bins]
        fp = [b["fraction_positive"] for b in bins]
        ax.plot([0, 1], [0, 1], "k--", label="Perfect")
        ax.plot(mp, fp, "o-", label=f"Model (ECE={rw_metrics.get('ece')})")
        ax.set_xlabel("Mean Predicted Probability")
        ax.set_ylabel("Observed BUG Fraction")
        ax.set_title(f"v7 Real-World Calibration (Brier={rw_metrics.get('brier_score')})")
        ax.legend()
        ax.grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(out_dir / "real_world_eval_v7_calibration_curve.png", dpi=150)
        plt.close(fig)


def run_msbuild_semantic_benchmark(config: AppConfig) -> dict[str, Any]:
    """Verify project/solution semantic context loading on SampleSolution.sln + up to 5 non-eval .csproj targets."""
    targets: list[dict[str, str]] = []
    sln_fixture = (
        config.project_root / "2_SourceCode" / "Tests" / "fixtures" / "v7" / "SampleSolution" / "SampleSolution.sln"
    )
    if sln_fixture.exists():
        targets.append({"label": "SampleSolution_fixture", "mode": "sln", "path": str(sln_fixture)})

    excl = load_permanently_excluded_v6_eval_repos(config)
    rw7_manifest = config.project_root / "1_Database" / "Datasets" / "v7" / "real_world_eval_v7_repos_manifest.json"
    if rw7_manifest.exists():
        excl |= set(json.loads(rw7_manifest.read_text(encoding="utf-8")).get("locked_repositories", []))

    repo_root = config.repositories_dir
    picked = 0
    if repo_root.exists():
        for owner in sorted(repo_root.iterdir()):
            if not owner.is_dir():
                continue
            for rdir in sorted(owner.iterdir()):
                rid = f"{owner.name}/{rdir.name}"
                if rid in excl or not (rdir / ".git").exists():
                    continue
                csprojs = [p for p in sorted(rdir.rglob("*.csproj")) if "test" not in p.name.lower()]
                if csprojs:
                    targets.append({"label": rid, "mode": "csproj", "path": str(csprojs[0])})
                    picked += 1
                    if picked >= 5:
                        break
            if picked >= 5:
                break

    results: list[dict[str, Any]] = []
    with RoslynPreprocessorClient(config, timeout_seconds=120) as client:
        for tgt in targets:
            res = (
                client.analyze_solution(tgt["path"])
                if tgt["mode"] == "sln"
                else client.analyze_project(tgt["path"])
            )
            results.append(
                {
                    "label": tgt["label"],
                    "mode": tgt["mode"],
                    "path": tgt["path"],
                    "success": res.success,
                    "semantic_level": res.analysis_context.semantic_level,
                    "msbuild_loaded": res.analysis_context.msbuild_loaded,
                    "net_analyzers_available": res.analysis_context.net_analyzers_available,
                    "project_references_resolved": res.analysis_context.project_references_resolved,
                    "unresolved_symbol_ratio": res.analysis_context.unresolved_symbol_ratio,
                    "files_analyzed": len(res.analyzed_files),
                    "classes_analyzed": len(res.classes),
                    "methods_analyzed": len(res.methods),
                    "deterministic_method_findings": sum(len(m.deterministic_findings) for m in res.methods),
                    "deterministic_class_findings": sum(len(c.class_findings) for c in res.classes),
                }
            )
    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "targets_tested": len(results),
        "results": results,
    }


class V7ExperimentRunner:
    """Runs controlled v7 semantic/hybrid experiments and locked real_world_eval_v7.0.0 assessment."""

    def __init__(self, config: AppConfig | None = None) -> None:
        self.config = config or load_config()
        self.repo = BugDetectorRepository(DatabaseManager(self.config.db_path))

    def run_all(
        self,
        dataset_version: str = "v7.0.0",
        real_world_dataset_version: str = "real_world_eval_v7.0.0",
    ) -> dict[str, Any]:
        records, ds_meta = load_dataset_records_from_db(dataset_version, self.config)
        ds_sha = ds_meta.get("dataset_sha256")
        rw_recs, rw_meta = load_dataset_records_from_db(real_world_dataset_version, self.config)

        # Enforce zero overlap with permanently excluded rw_eval_v6 and rw_eval_v7
        excl_v6 = load_permanently_excluded_v6_eval_repos(self.config)
        v7_repos = {str(r["repository_id"]) for r in records}
        rw7_repos = {str(r["repository_id"]) for r in rw_recs}
        assert not (v7_repos & excl_v6), f"v7 leaked rw6 repos: {v7_repos & excl_v6}"
        assert not (v7_repos & rw7_repos), f"v7 leaked rw7 repos: {v7_repos & rw7_repos}"
        assert not (rw7_repos & excl_v6), f"rw7 leaked rw6 repos: {rw7_repos & excl_v6}"

        splits = build_repository_splits(
            records,
            independent_test_fraction=self.config.validation.independent_test_repo_fraction,
            temporal_test_fraction=self.config.validation.temporal_test_fraction,
            random_state=self.config.validation.random_state,
        )
        dev_recs = splits["dev"]
        test_recs = splits["independent_test"]
        hn_recs = splits["hard_negative_test"]
        verify_zero_leakage(dev_recs, test_recs, hn_recs)
        self.repo.update_sample_partitions(
            dataset_version,
            {r["sample_id"]: r["split_partition"] for r in dev_recs + test_recs + hn_recs},
        )

        feat_cfg = self.config.features
        rs = self.config.validation.random_state
        n_folds = self.config.validation.outer_folds
        folds = make_grouped_cv_splits(dev_recs, n_splits=n_folds, random_state=rs)
        target_p = self.config.thresholds.target_precision
        min_r = 0.50

        experiments: list[dict[str, Any]] = []
        oof_prob_bank: dict[str, np.ndarray] = {}

        # E0-E3: Feature representation sweep strictly on dev grouped CV
        for ename, ecode, groups in [
            ("V7_E0_Baseline_RF_v6_J", "J", V7_EXPERIMENT_DEFINITIONS["J"]),
            ("V7_E1_RF_Semantic_M", "M", V7_EXPERIMENT_DEFINITIONS["M"]),
            ("V7_E2_RF_Full_N", "N", V7_EXPERIMENT_DEFINITIONS["N"]),
            ("V7_E3_RF_AntiShortcut_O", "O", V7_EXPERIMENT_DEFINITIONS["O"]),
        ]:
            logger.info("Running %s (%s)...", ename, groups)
            exp, oof_p = _run_cv_for_model(
                name=ename,
                dev_records=dev_recs,
                feature_groups=groups,
                feature_cfg=feat_cfg.model_copy(update={"experiment_code": ecode, "enabled_groups": groups}),
                algorithm="RandomForestClassifier",
                folds=folds,
                target_precision=target_p,
                min_recall=min_r,
                random_state=rs,
            )
            experiments.append(exp)
            oof_prob_bank[ename] = oof_p

        best_feat_exp = max(
            experiments,
            key=lambda e: (e["oof_metrics"].get("pr_auc") or 0.0, e["oof_metrics"].get("precision") or 0.0),
        )
        best_groups = best_feat_exp["feature_groups"]
        best_ecode = best_feat_exp["experiment_code"]
        best_feat_cfg = feat_cfg.model_copy(update={"experiment_code": best_ecode, "enabled_groups": best_groups})
        logger.info("Best validation feature set: %s (%s)", best_feat_exp["experiment_name"], best_groups)

        # E4-E7: Model family & soft voting comparison on best feature set
        alg_exps: list[dict[str, Any]] = []
        for ename, alg in [
            ("V7_E4_ExtraTrees", "ExtraTreesClassifier"),
            ("V7_E5_HistGradientBoosting", "HistGradientBoostingClassifier"),
            ("V7_E6_LogisticRegression", "LogisticRegression"),
            ("V7_E7_SoftVotingEnsemble", "SoftVotingEnsemble"),
        ]:
            logger.info("Running %s...", ename)
            exp, oof_p = _run_cv_for_model(
                name=ename,
                dev_records=dev_recs,
                feature_groups=best_groups,
                feature_cfg=best_feat_cfg,
                algorithm=alg,
                folds=folds,
                target_precision=target_p,
                min_recall=min_r,
                random_state=rs,
            )
            experiments.append(exp)
            alg_exps.append(exp)
            oof_prob_bank[ename] = oof_p

        def _selection_key(e: dict[str, Any]) -> tuple[float, float, float, float]:
            m = e["oof_metrics"]
            prec = float(m.get("precision") or 0.0)
            acc = float(m.get("accuracy") or 0.0)
            rec = float(m.get("recall") or 0.0)
            pr_auc = float(m.get("pr_auc") or 0.0)
            met = 1.0 if (prec >= target_p and acc >= target_p and rec >= min_r) else 0.0
            bal = (0.45 * prec + 0.35 * acc + 0.20 * rec) if rec >= min_r else (0.5 * prec + 0.5 * rec) * 0.5
            return (met, bal, pr_auc, acc)

        gen_candidates = [best_feat_exp] + alg_exps
        best_gen_exp = max(gen_candidates, key=_selection_key)
        best_gen_alg = best_gen_exp["algorithm"]
        best_gen_oof = oof_prob_bank[best_gen_exp["experiment_name"]]

        # E8: Defect-specific specialist stacking (strictly leak-free per-fold + non-arbitrary LR meta-stacker)
        logger.info("Running V7_E8_DefectSpecific_Stacked (base=%s)...", best_gen_alg)
        spec_exp, final_specialist_suite, stacked_oof = _run_leakfree_specialist_cv(
            name="V7_E8_DefectSpecific_Stacked",
            dev_records=dev_recs,
            feature_groups=best_groups,
            feature_cfg=best_feat_cfg,
            generalist_algorithm=best_gen_alg,
            generalist_oof_probs=best_gen_oof,
            folds=folds,
            target_precision=target_p,
            min_recall=min_r,
            random_state=rs,
        )
        experiments.append(spec_exp)
        oof_prob_bank["V7_E8_DefectSpecific_Stacked"] = stacked_oof

        # Pick best pure ML pipeline (generalist vs stacked specialist)
        best_ml_exp = max(gen_candidates + [spec_exp], key=_selection_key)
        best_ml_oof = oof_prob_bank[best_ml_exp["experiment_name"]]

        # E9 & E10: Explicit hybrid deterministic rules + best ML strictly validated on dev
        rule_stats_dev = validate_deterministic_rules_on_oof(dev_recs)
        strict_rules = select_validated_rules(rule_stats_dev, min_precision=0.80, min_fires=5)
        sound_and_strict_rules = select_v7_hybrid_rules(
            rule_stats_dev, min_precision=0.80, min_fires=5, allow_zero_fp_sound_rules=True
        )
        logger.info("Dev-validated strict rules: %s | sound+strict rules: %s", strict_rules, sound_and_strict_rules)

        t_h1 = time.perf_counter()
        e9 = _evaluate_oof_predictions(
            name="V7_E9_Hybrid_StrictValidatedRules",
            dev_records=dev_recs,
            oof_probs=best_ml_oof,
            feature_groups=best_groups,
            experiment_code=best_ecode,
            algorithm=best_ml_exp["algorithm"],
            target_precision=target_p,
            min_recall=min_r,
            random_state=rs,
            duration_s=round(time.perf_counter() - t_h1, 2),
            validated_rules=strict_rules,
            defect_specialists_summary=best_ml_exp.get("defect_specialists_summary"),
        )
        experiments.append(e9)

        t_h2 = time.perf_counter()
        e10 = _evaluate_oof_predictions(
            name="V7_E10_Hybrid_SoundZeroFP_And_ValidatedRules",
            dev_records=dev_recs,
            oof_probs=best_ml_oof,
            feature_groups=best_groups,
            experiment_code=best_ecode,
            algorithm=best_ml_exp["algorithm"],
            target_precision=target_p,
            min_recall=min_r,
            random_state=rs,
            duration_s=round(time.perf_counter() - t_h2, 2),
            validated_rules=sound_and_strict_rules,
            defect_specialists_summary=best_ml_exp.get("defect_specialists_summary"),
        )
        experiments.append(e10)

        champion_exp = max(experiments, key=_selection_key)
        use_specialists = "DefectSpecialists" in champion_exp["algorithm"]
        base_alg = champion_exp["algorithm"].replace("+DefectSpecialists", "")

        logger.info(
            "Selected v7 champion strictly on validation OOF: %s | OOF Prec=%.4f Acc=%.4f Rec=%.4f PR-AUC=%.4f thr=%.4f",
            champion_exp["experiment_name"],
            champion_exp["oof_metrics"]["precision"],
            champion_exp["oof_metrics"]["accuracy"],
            champion_exp["oof_metrics"]["recall"],
            champion_exp["oof_metrics"]["pr_auc"],
            champion_exp["decision_threshold"],
        )

        # Refit final champion strictly on full dev_recs
        t_refit = time.perf_counter()
        y_dev = np.array([int(r["label"]) for r in dev_recs], dtype=int)
        final_pipe = FeaturePipeline(groups=champion_exp["feature_groups"], feature_config=best_feat_cfg)
        X_dev, _ = final_pipe.fit_transform(dev_recs)
        final_est = _build_base_estimator(base_alg, random_state=rs)
        final_est.fit(X_dev, y_dev)
        refit_dur = round(time.perf_counter() - t_refit, 2)

        champ_version = f"v7_{base_alg[:2].lower()}_{champion_exp['experiment_code']}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
        dec_t = float(champion_exp["decision_threshold"])
        champ_bundle: dict[str, Any] = {
            "model_version": champ_version,
            "analyzer_version": "roslyn-v7.0.0",
            "experiment_id": f"v7_champ_{uuid.uuid4().hex[:8]}",
            "algorithm": champion_exp["algorithm"],
            "experiment_code": champion_exp["experiment_code"],
            "dataset_version": dataset_version,
            "dataset_sha256": ds_sha,
            "feature_groups": champion_exp["feature_groups"],
            "feature_schema": final_pipe.schema_dict(),
            "feature_pipeline": final_pipe,
            "estimator": final_est,
            "defect_specialists": final_specialist_suite if use_specialists else None,
            "defect_specialists_summary": final_specialist_suite.summary() if use_specialists else None,
            "hyperparameters": {
                "algorithm": champion_exp["algorithm"],
                "calibration_method": "none",
                "hybrid_rules": champion_exp["validated_hybrid_rules"],
            },
            "calibration_method": "none",
            "confidence_calibration_bins": champion_exp["oof_metrics"].get("calibration_bins", []),
            "binary_mode": True,
            "decision_threshold": dec_t,
            "threshold_low": dec_t,
            "threshold_center": dec_t,
            "threshold_high": dec_t,
            "validated_hybrid_rules": champion_exp["validated_hybrid_rules"],
            "cv_metrics": champion_exp["oof_metrics"],
            "normalization_config": self.config.normalization.model_dump(),
            "trained_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "duration_seconds": round(champion_exp["duration_s"] + refit_dur, 2),
        }

        # Final single-pass evaluations (internal test + locked real_world_eval_v7.0.0)
        test_m, y_test, probs_test, preds_test = _evaluate_final_bundle_binary(champ_bundle, test_recs, n_bootstrap=1000)
        hn_m, _, _, _ = _evaluate_final_bundle_binary(champ_bundle, hn_recs, n_bootstrap=500)
        rw_m, y_rw, probs_rw, preds_rw = _evaluate_final_bundle_binary(champ_bundle, rw_recs, n_bootstrap=1000)

        champ_bundle["independent_test_metrics"] = test_m
        champ_bundle["hard_negative_metrics"] = hn_m
        champ_bundle["real_world_eval_metrics"] = rw_m

        v7_cfg = self.config.model_copy(
            update={
                "system_version": "7.0.0",
                "dataset_version": dataset_version,
                "datasets_dir_relpath": "1_Database/Datasets/v7",
                "models_dir_relpath": "4_AppBuild/Models/v7",
                "results_dir_relpath": "3_TestResults/v7",
                "features": self.config.features.model_copy(
                    update={
                        "experiment_code": champ_bundle["experiment_code"],
                        "enabled_groups": list(champ_bundle["feature_groups"]),
                    }
                ),
            }
        )
        self.repo.save_experiment(
            {
                "experiment_id": champ_bundle["experiment_id"],
                "dataset_version": dataset_version,
                "experiment_code": champ_bundle["experiment_code"],
                "algorithm": champ_bundle["algorithm"],
                "feature_groups": champ_bundle["feature_groups"],
                "hyperparameters": champ_bundle["hyperparameters"],
                "cv_metrics": champ_bundle["cv_metrics"],
                "test_metrics": test_m,
                "hard_negative_metrics": hn_m,
                "temporal_metrics": rw_m,
                "duration_seconds": champ_bundle["duration_seconds"],
                "status": "COMPLETED",
            }
        )
        artifact_path, manifest_path = save_model_bundle(champ_version, champ_bundle, config=v7_cfg, activate=True)
        self.repo.save_evaluation_result(champ_version, "dev_nested_cv_oof", champ_bundle["cv_metrics"])
        self.repo.save_evaluation_result(champ_version, "independent_test", test_m)
        if hn_recs:
            self.repo.save_evaluation_result(champ_version, "hard_negative_test", hn_m)
        self.repo.save_evaluation_result(champ_version, "real_world_eval_v7", rw_m)

        def _breakdown(recs: list[dict[str, Any]], yt: np.ndarray, yp: np.ndarray, ypred: np.ndarray, key: str) -> dict[str, Any]:
            out: dict[str, Any] = {}
            for val in sorted({str(r.get(key, "UNKNOWN")) for r in recs}):
                idx = [i for i, r in enumerate(recs) if str(r.get(key, "UNKNOWN")) == val]
                out[val] = compute_binary_metrics_with_ci(
                    y_true=yt[idx],
                    y_prob=yp[idx],
                    decision_threshold=dec_t,
                    repository_ids=[str(recs[i]["repository_id"]) for i in idx],
                    y_pred_override=ypred[idx],
                    n_bootstrap=200,
                )
            return out

        indep_source_bd = _breakdown(test_recs, y_test, probs_test, preds_test, "label_source")
        rw_source_bd = _breakdown(rw_recs, y_rw, probs_rw, preds_rw, "label_source")
        rw_bugtype_bd = _breakdown(rw_recs, y_rw, probs_rw, preds_rw, "bug_type")

        X_test_mat, _ = final_pipe.transform(test_recs)
        test_global_imp = compute_global_importances(
            estimator=final_est,
            X_eval=X_test_mat,
            y_eval=y_test,
            feature_names=final_pipe.get_feature_names(),
            group_map=final_pipe.get_feature_group_map(),
            n_repeats=5,
            random_state=rs,
        )
        error_analysis_v7 = analyze_false_positives_and_negatives(
            records=test_recs, y_true=y_test, y_prob=probs_test, threshold_center=dec_t, limit=15
        )
        rw_error_summary = analyze_false_positives_and_negatives(
            records=rw_recs, y_true=y_rw, y_prob=probs_rw, threshold_center=dec_t, limit=15
        )
        rw_rule_stats = validate_deterministic_rules_on_oof(rw_recs)
        msbuild_bench = run_msbuild_semantic_benchmark(self.config)

        out_dir = self.config.project_root / "3_TestResults" / "v7"
        out_dir.mkdir(parents=True, exist_ok=True)
        exp_rows = [
            {
                "experiment_name": e["experiment_name"],
                "experiment_code": e["experiment_code"],
                "algorithm": e["algorithm"],
                "hybrid_rules": e["hybrid_rules_count"],
                "decision_threshold": e["decision_threshold"],
                "target_precision_met_oof": e["target_precision_met_oof"],
                "oof_precision": e["oof_metrics"].get("precision"),
                "oof_accuracy": e["oof_metrics"].get("accuracy"),
                "oof_recall": e["oof_metrics"].get("recall"),
                "oof_f1": e["oof_metrics"].get("f1"),
                "oof_specificity": e["oof_metrics"].get("specificity"),
                "oof_fpr": e["oof_metrics"].get("fpr"),
                "oof_roc_auc": e["oof_metrics"].get("roc_auc"),
                "oof_pr_auc": e["oof_metrics"].get("pr_auc"),
                "oof_brier": e["oof_metrics"].get("brier_score"),
                "oof_ece": e["oof_metrics"].get("ece"),
                "duration_s": e["duration_s"],
            }
            for e in experiments
        ]
        exp_df = pd.DataFrame(exp_rows)
        exp_df.to_csv(out_dir / "v7_experiments.csv", index=False)

        (out_dir / "defect_specialists_v7.json").write_text(
            json.dumps(final_specialist_suite.summary(), indent=2) + "\n", encoding="utf-8"
        )
        (out_dir / "hybrid_rule_validation_v7.json").write_text(
            json.dumps(
                {
                    "dev_rule_stats": rule_stats_dev,
                    "strict_validated_rules": strict_rules,
                    "sound_and_validated_rules": sound_and_strict_rules,
                    "real_world_eval_rule_stats": rw_rule_stats,
                },
                indent=2,
            ) + "\n",
            encoding="utf-8",
        )
        (out_dir / "msbuild_semantic_benchmark_v7.json").write_text(
            json.dumps(msbuild_bench, indent=2) + "\n", encoding="utf-8"
        )
        (out_dir / "error_analysis_v7.json").write_text(json.dumps(error_analysis_v7, indent=2) + "\n", encoding="utf-8")
        (out_dir / "global_importance_v7.json").write_text(json.dumps(test_global_imp, indent=2) + "\n", encoding="utf-8")
        _generate_v7_plots(exp_df, rw_m, y_rw, probs_rw, out_dir)

        prec_val = float(rw_m.get("precision") or 0.0)
        acc_val = float(rw_m.get("accuracy") or 0.0)
        rec_val = float(rw_m.get("recall") or 0.0)
        real_world_summary = {
            "dataset_version": real_world_dataset_version,
            "dataset_sha256": rw_meta.get("dataset_sha256"),
            "champion_model_version": champ_version,
            "analyzer_version": "roslyn-v7.0.0",
            "algorithm": champ_bundle["algorithm"],
            "decision_threshold": dec_t,
            "validated_hybrid_rules": champ_bundle["validated_hybrid_rules"],
            "acceptance_targets": {
                "target_precision": 0.75,
                "target_accuracy": 0.75,
                "target_min_recall": 0.50,
                "target_coverage": 1.00,
                "measured_precision": prec_val,
                "measured_accuracy": acc_val,
                "measured_recall": rec_val,
                "measured_coverage": rw_m.get("coverage", 1.0),
                "precision_target_met": prec_val >= 0.75,
                "accuracy_target_met": acc_val >= 0.75,
                "recall_target_met": rec_val >= 0.50,
                "coverage_target_met": float(rw_m.get("coverage", 1.0)) == 1.0,
                "all_targets_met": bool(prec_val >= 0.75 and acc_val >= 0.75 and rec_val >= 0.50),
            },
            "metrics": rw_m,
            "per_source_breakdown": rw_source_bd,
            "per_bug_category_breakdown": rw_bugtype_bd,
            "error_analysis": rw_error_summary,
        }
        (out_dir / "real_world_evaluation_v7.json").write_text(
            json.dumps(real_world_summary, indent=2) + "\n", encoding="utf-8"
        )

        eval_summary = {
            "dataset_version": dataset_version,
            "dataset_sha256": ds_sha,
            "champion_model_version": champ_version,
            "analyzer_version": "roslyn-v7.0.0",
            "selected_experiment": champion_exp["experiment_name"],
            "artifact_path": str(artifact_path),
            "manifest_path": str(manifest_path),
            "partition_counts": {
                "dev": {"samples": len(dev_recs), "repos": len({r["repository_id"] for r in dev_recs}), "bugs": int(np.sum(y_dev == 1))},
                "independent_test": {"samples": len(test_recs), "repos": len({r["repository_id"] for r in test_recs}), "bugs": int(np.sum(y_test == 1))},
                "hard_negative_test": {"samples": len(hn_recs), "repos": len({r["repository_id"] for r in hn_recs})},
                "real_world_eval_v7": {"samples": len(rw_recs), "repos": len({r["repository_id"] for r in rw_recs}), "bugs": int(np.sum(y_rw == 1))},
            },
            "champion_cv_metrics": champ_bundle["cv_metrics"],
            "champion_independent_test_metrics": test_m,
            "champion_hard_negative_metrics": hn_m,
            "independent_test_source_breakdown": indep_source_bd,
            "experiments": exp_rows,
            "real_world_evaluation": real_world_summary,
            "msbuild_semantic_benchmark": msbuild_bench,
        }
        (out_dir / "evaluation_summary_v7.json").write_text(
            json.dumps(eval_summary, indent=2) + "\n", encoding="utf-8"
        )
        return eval_summary
