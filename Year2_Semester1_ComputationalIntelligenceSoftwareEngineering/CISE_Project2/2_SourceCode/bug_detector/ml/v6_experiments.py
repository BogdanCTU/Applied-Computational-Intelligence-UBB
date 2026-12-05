"""Controlled precision-oriented binary ML experiments and isolated real-world evaluation for v6.0.0."""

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
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import ExtraTreesClassifier, HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score, roc_curve
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import MaxAbsScaler

from bug_detector.config.settings import V6_EXPERIMENT_DEFINITIONS, AppConfig, FeatureConfig, load_config, save_config
from bug_detector.db import BugDetectorRepository, DatabaseManager
from bug_detector.explainability.global_importance import compute_global_importances
from bug_detector.features import FeaturePipeline
from bug_detector.logging_utils import get_logger
from bug_detector.ml.calibration import calibrate_binary_threshold
from bug_detector.ml.evaluator import analyze_false_positives_and_negatives, compute_binary_metrics_with_ci
from bug_detector.ml.hybrid import (
    DenseCompatibleClassifier,
    apply_hybrid_policy,
    select_validated_rules,
    validate_deterministic_rules_on_oof,
)
from bug_detector.ml.registry import save_model_bundle
from bug_detector.ml.splitting import build_repository_splits, make_grouped_cv_splits, verify_zero_leakage
from bug_detector.ml.trainer import load_dataset_records_from_db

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
            n_estimators=300,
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
    raise ValueError(f"Unsupported algorithm: {algorithm}")


def _fit_estimator(
    X_train: Any,
    y_train: np.ndarray,
    algorithm: str,
    calibration_method: str = "none",
    random_state: int = 42,
) -> Any:
    base = _build_base_estimator(algorithm, random_state=random_state)
    if calibration_method in {"sigmoid", "isotonic"} and len(y_train) >= 60:
        clf: Any = CalibratedClassifierCV(base, method=calibration_method, cv=3)
    else:
        clf = base
    clf.fit(X_train, y_train)
    return clf


def _run_grouped_cv_experiment(
    name: str,
    dev_records: list[dict[str, Any]],
    feature_groups: list[str],
    feature_cfg: FeatureConfig,
    algorithm: str = "RandomForestClassifier",
    calibration_method: str = "none",
    target_precision: float = 0.75,
    min_recall: float = 0.25,
    n_splits: int = 5,
    random_state: int = 42,
    validated_rules: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Run one controlled grouped-CV experiment strictly on `dev_records`."""
    t0 = time.perf_counter()
    folds = make_grouped_cv_splits(dev_records, n_splits=n_splits, random_state=random_state)
    y_dev = np.array([int(r["label"]) for r in dev_records], dtype=int)
    oof_probs = np.zeros(len(dev_records), dtype=float)

    for tr_idx, va_idx in folds:
        tr_recs = [dev_records[i] for i in tr_idx]
        va_recs = [dev_records[i] for i in va_idx]
        pipe = FeaturePipeline(groups=feature_groups, feature_config=feature_cfg)
        X_tr, _ = pipe.fit_transform(tr_recs)
        X_va, _ = pipe.transform(va_recs)
        clf = _fit_estimator(X_tr, y_dev[tr_idx], algorithm=algorithm, calibration_method=calibration_method, random_state=random_state)
        oof_probs[va_idx] = clf.predict_proba(X_va)[:, 1]

    # Calibrate binary threshold strictly on validation OOF predictions
    if validated_rules:
        # Adjust OOF probs with validated rules (no double counting) before threshold sweep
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
            calibration_method=calibration_method,
        )
        y_pred_oof = np.array(
            [
                1
                if apply_hybrid_policy(
                    ml_prob=float(p),
                    findings=r.get("deterministic_findings") or [],
                    validated_rules=validated_rules,
                    ml_threshold=thr_res.decision_threshold,
                )[0] == "BUG"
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
            calibration_method=calibration_method,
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
    duration_s = round(time.perf_counter() - t0, 2)
    return {
        "experiment_name": name,
        "algorithm": algorithm,
        "feature_groups": list(feature_groups),
        "calibration_method": calibration_method,
        "hybrid_rules_count": len(validated_rules or {}),
        "validated_hybrid_rules": dict(validated_rules or {}),
        "decision_threshold": thr_res.decision_threshold,
        "target_precision_met_oof": thr_res.target_precision_met,
        "oof_metrics": oof_metrics,
        "oof_probs": eval_probs,
        "threshold_sweep": thr_res.threshold_sweep,
        "duration_s": duration_s,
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
    return metrics, y, eff_probs, preds


def _generate_v6_plots(
    exp_df: pd.DataFrame,
    rw_metrics: dict[str, Any],
    y_rw: np.ndarray,
    probs_rw: np.ndarray,
    out_dir: Path,
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Experiment comparison (OOF Precision, Accuracy, ROC-AUC, PR-AUC)
    fig, ax = plt.subplots(figsize=(11, 5.0))
    x = np.arange(len(exp_df))
    w = 0.2
    ax.bar(x - 1.5 * w, exp_df["oof_precision"].fillna(0), width=w, label="OOF Precision")
    ax.bar(x - 0.5 * w, exp_df["oof_accuracy"].fillna(0), width=w, label="OOF Accuracy")
    ax.bar(x + 0.5 * w, exp_df["oof_pr_auc"].fillna(0), width=w, label="OOF PR-AUC")
    ax.bar(x + 1.5 * w, exp_df["oof_roc_auc"].fillna(0), width=w, label="OOF ROC-AUC")
    ax.axhline(0.75, color="red", linestyle="--", linewidth=1, label="Target 0.75")
    ax.set_xticks(x)
    ax.set_xticklabels(exp_df["experiment_name"], rotation=25, ha="right", fontsize=8.5)
    ax.set_ylim(0, 1.0)
    ax.set_ylabel("Score")
    ax.set_title("v6.0.0 Controlled Experiments — Validation OOF Comparison")
    ax.legend(loc="upper right")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_dir / "v6_experiments_comparison.png", dpi=150)
    plt.close(fig)

    # 2. Real-World Eval Confusion Matrix
    cm = np.array(rw_metrics.get("confusion_matrix", [[0, 0], [0, 0]]))
    fig, ax = plt.subplots(figsize=(4.6, 4.1))
    im = ax.imshow(cm, cmap="Blues")
    ax.set_xticks([0, 1])
    ax.set_yticks([0, 1])
    ax.set_xticklabels(["CLEAN (0)", "BUG (1)"])
    ax.set_yticklabels(["CLEAN (0)", "BUG (1)"])
    ax.set_xlabel("Predicted")
    ax.set_ylabel("Actual")
    ax.set_title("Unseen Real-World Eval Confusion Matrix")
    for i in range(2):
        for j in range(2):
            ax.text(j, i, str(cm[i, j]), ha="center", va="center", color="black", fontsize=12)
    fig.colorbar(im, ax=ax, fraction=0.046)
    fig.tight_layout()
    fig.savefig(out_dir / "real_world_eval_confusion_matrix.png", dpi=150)
    plt.close(fig)

    if len(y_rw) >= 20 and len(np.unique(y_rw)) >= 2:
        # 3. PR Curve
        prec_c, rec_c, _ = precision_recall_curve(y_rw, probs_rw)
        ap = average_precision_score(y_rw, probs_rw)
        fig, ax = plt.subplots(figsize=(5.0, 4.2))
        ax.plot(rec_c, prec_c, label=f"PR-AUC = {ap:.4f}")
        ax.axhline(0.75, color="red", linestyle="--", linewidth=1, label="Target Precision = 0.75")
        ax.set_xlabel("Recall")
        ax.set_ylabel("Precision")
        ax.set_title("Unseen Real-World Precision-Recall Curve")
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.legend()
        ax.grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(out_dir / "real_world_eval_pr_curve.png", dpi=150)
        plt.close(fig)

        # 4. ROC Curve
        fpr_c, tpr_c, _ = roc_curve(y_rw, probs_rw)
        rauc = roc_auc_score(y_rw, probs_rw)
        fig, ax = plt.subplots(figsize=(5.0, 4.2))
        ax.plot(fpr_c, tpr_c, label=f"ROC-AUC = {rauc:.4f}")
        ax.plot([0, 1], [0, 1], "k--", label="Random")
        ax.set_xlabel("False Positive Rate")
        ax.set_ylabel("True Positive Rate")
        ax.set_title("Unseen Real-World ROC Curve")
        ax.legend()
        ax.grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(out_dir / "real_world_eval_roc_curve.png", dpi=150)
        plt.close(fig)

    # 5. Calibration Curve
    bins = rw_metrics.get("calibration_bins") or []
    if bins:
        fig, ax = plt.subplots(figsize=(5.0, 4.2))
        mp = [b["mean_predicted"] for b in bins]
        fp = [b["fraction_positive"] for b in bins]
        ax.plot([0, 1], [0, 1], "k--", label="Perfect")
        ax.plot(mp, fp, "o-", label=f"Model (ECE={rw_metrics.get('ece')})")
        ax.set_xlabel("Mean Predicted Probability")
        ax.set_ylabel("Observed BUG Fraction")
        ax.set_title(f"Real-World Calibration (Brier={rw_metrics.get('brier_score')})")
        ax.legend()
        ax.grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(out_dir / "real_world_eval_calibration_curve.png", dpi=150)
        plt.close(fig)


class V6ExperimentRunner:
    """Runs controlled precision-oriented v6 experiments and single-pass real-world evaluation."""

    def __init__(self, config: AppConfig | None = None) -> None:
        self.config = config or load_config()
        self.repo = BugDetectorRepository(DatabaseManager(self.config.db_path))

    def run_all(
        self,
        dataset_version: str = "v6.0.0",
        real_world_dataset_version: str = "real_world_eval_v6.0.0",
    ) -> dict[str, Any]:
        records, ds_meta = load_dataset_records_from_db(dataset_version, self.config)
        ds_sha = ds_meta.get("dataset_sha256")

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

        # Load isolated real-world eval dataset (held completely untouched until Step 5 final pass)
        rw_recs, rw_meta = load_dataset_records_from_db(real_world_dataset_version, self.config)

        feat_cfg = self.config.features
        rs = self.config.validation.random_state
        n_folds = self.config.validation.outer_folds
        target_p = self.config.thresholds.target_precision
        min_r = self.config.thresholds.min_recall

        experiments: list[dict[str, Any]] = []

        # E0-E3: Feature representation ablation strictly on dev CV
        feature_specs = [
            ("V6_E0_Baseline_RF_v5feats", "I", V6_EXPERIMENT_DEFINITIONS["I"]),
            ("V6_E1_RF_plus_DefectPatterns", "J", V6_EXPERIMENT_DEFINITIONS["J"]),
            ("V6_E2_RF_plus_AstPatterns", "K", V6_EXPERIMENT_DEFINITIONS["K"]),
            ("V6_E3_RF_NoLexical_AntiShortcut", "L", V6_EXPERIMENT_DEFINITIONS["L"]),
        ]
        for ename, ecode, groups in feature_specs:
            logger.info("Running %s (%s)...", ename, groups)
            res = _run_grouped_cv_experiment(
                name=ename,
                dev_records=dev_recs,
                feature_groups=groups,
                feature_cfg=feat_cfg.model_copy(update={"experiment_code": ecode, "enabled_groups": groups}),
                algorithm="RandomForestClassifier",
                calibration_method="none",
                target_precision=target_p,
                min_recall=min_r,
                n_splits=n_folds,
                random_state=rs,
            )
            res["experiment_code"] = ecode
            experiments.append(res)

        # Pick best feature set strictly on dev OOF PR-AUC (tie-break: F0.5/precision)
        best_feat_exp = max(
            experiments,
            key=lambda e: (e["oof_metrics"].get("pr_auc") or 0.0, e["oof_metrics"].get("precision") or 0.0),
        )
        best_groups = best_feat_exp["feature_groups"]
        best_ecode = best_feat_exp["experiment_code"]
        best_feat_cfg = feat_cfg.model_copy(update={"experiment_code": best_ecode, "enabled_groups": best_groups})
        logger.info("Best validation feature set: %s (%s)", best_feat_exp["experiment_name"], best_groups)

        # E4: Probability calibration comparison strictly on dev CV
        cal_exps: list[dict[str, Any]] = []
        for cal_m in ["none", "sigmoid", "isotonic"]:
            ename = f"V6_E4_RF_Cal_{cal_m}"
            logger.info("Running %s...", ename)
            res = _run_grouped_cv_experiment(
                name=ename,
                dev_records=dev_recs,
                feature_groups=best_groups,
                feature_cfg=best_feat_cfg,
                algorithm="RandomForestClassifier",
                calibration_method=cal_m,
                target_precision=target_p,
                min_recall=min_r,
                n_splits=n_folds,
                random_state=rs,
            )
            res["experiment_code"] = best_ecode
            experiments.append(res)
            cal_exps.append(res)

        best_cal_exp = min(cal_exps, key=lambda e: (e["oof_metrics"].get("brier_score") or 1.0, e["oof_metrics"].get("ece") or 1.0))
        best_cal = best_cal_exp["calibration_method"]

        # E5: Model family comparison strictly on dev CV
        model_exps: list[dict[str, Any]] = []
        for alg in ["RandomForestClassifier", "ExtraTreesClassifier", "HistGradientBoostingClassifier", "LogisticRegression"]:
            ename = f"V6_E5_{alg}_{best_cal}"
            logger.info("Running %s...", ename)
            res = _run_grouped_cv_experiment(
                name=ename,
                dev_records=dev_recs,
                feature_groups=best_groups,
                feature_cfg=best_feat_cfg,
                algorithm=alg,
                calibration_method=best_cal,
                target_precision=target_p,
                min_recall=min_r,
                n_splits=n_folds,
                random_state=rs,
            )
            res["experiment_code"] = best_ecode
            experiments.append(res)
            model_exps.append(res)

        def _selection_key(e: dict[str, Any]) -> tuple[float, float, float, float]:
            m = e["oof_metrics"]
            prec = float(m.get("precision") or 0.0)
            acc = float(m.get("accuracy") or 0.0)
            rec = float(m.get("recall") or 0.0)
            pr_auc = float(m.get("pr_auc") or 0.0)
            met = 1.0 if (prec >= target_p and rec >= min_r) else 0.0
            return (met, 0.5 * prec + 0.5 * acc if rec >= 0.20 else 0.0, pr_auc, acc)

        best_ml_exp = max(model_exps, key=_selection_key)

        # E6: Hybrid Roslyn deterministic rules + best ML model (rules validated strictly on dev!)
        rule_stats_dev = validate_deterministic_rules_on_oof(dev_recs)
        validated_rules = select_validated_rules(rule_stats_dev, min_precision=0.80, min_fires=5)
        logger.info("Dev-validated deterministic rules (>=0.80 prec, >=5 fires): %s", validated_rules)

        hybrid_exp = _run_grouped_cv_experiment(
            name=f"V6_E6_Hybrid_{best_ml_exp['algorithm']}",
            dev_records=dev_recs,
            feature_groups=best_groups,
            feature_cfg=best_feat_cfg,
            algorithm=best_ml_exp["algorithm"],
            calibration_method=best_ml_exp["calibration_method"],
            target_precision=target_p,
            min_recall=min_r,
            n_splits=n_folds,
            random_state=rs,
            validated_rules=validated_rules,
        )
        hybrid_exp["experiment_code"] = best_ecode
        experiments.append(hybrid_exp)

        # Select final champion strictly on dev OOF metrics
        champion_exp = max(experiments, key=_selection_key)
        logger.info(
            "Selected v6 champion on validation OOF: %s | OOF Prec=%.4f Acc=%.4f Rec=%.4f PR-AUC=%.4f thr=%.4f",
            champion_exp["experiment_name"],
            champion_exp["oof_metrics"]["precision"],
            champion_exp["oof_metrics"]["accuracy"],
            champion_exp["oof_metrics"]["recall"],
            champion_exp["oof_metrics"]["pr_auc"],
            champion_exp["decision_threshold"],
        )

        # Refit champion FeaturePipeline + Estimator strictly on full dev_recs
        t_refit = time.perf_counter()
        y_dev = np.array([int(r["label"]) for r in dev_recs], dtype=int)
        final_pipe = FeaturePipeline(groups=champion_exp["feature_groups"], feature_config=best_feat_cfg)
        X_dev, _ = final_pipe.fit_transform(dev_recs)
        final_est = _fit_estimator(
            X_dev,
            y_dev,
            algorithm=champion_exp["algorithm"],
            calibration_method=champion_exp["calibration_method"],
            random_state=rs,
        )
        refit_dur = round(time.perf_counter() - t_refit, 2)

        champ_version = f"v6_{champion_exp['algorithm'][:2].lower()}_{champion_exp['experiment_code']}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
        dec_t = float(champion_exp["decision_threshold"])
        champ_bundle: dict[str, Any] = {
            "model_version": champ_version,
            "experiment_id": f"v6_champ_{uuid.uuid4().hex[:8]}",
            "algorithm": champion_exp["algorithm"],
            "experiment_code": champion_exp["experiment_code"],
            "dataset_version": dataset_version,
            "dataset_sha256": ds_sha,
            "feature_groups": champion_exp["feature_groups"],
            "feature_schema": final_pipe.schema_dict(),
            "feature_pipeline": final_pipe,
            "estimator": final_est,
            "hyperparameters": {
                "algorithm": champion_exp["algorithm"],
                "calibration_method": champion_exp["calibration_method"],
                "hybrid_rules": champion_exp["validated_hybrid_rules"],
            },
            "calibration_method": champion_exp["calibration_method"],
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

        # Evaluate on v6 independent_test, hard_negative_test, AND ONCE on locked real_world_eval_v6.0.0
        test_m, y_test, probs_test, preds_test = _evaluate_final_bundle_binary(champ_bundle, test_recs, n_bootstrap=1000)
        hn_m, _, _, _ = _evaluate_final_bundle_binary(champ_bundle, hn_recs, n_bootstrap=500)
        rw_m, y_rw, probs_rw, preds_rw = _evaluate_final_bundle_binary(champ_bundle, rw_recs, n_bootstrap=1000)

        champ_bundle["independent_test_metrics"] = test_m
        champ_bundle["hard_negative_metrics"] = hn_m
        champ_bundle["real_world_eval_metrics"] = rw_m

        # Update config dirs and champion feature config before saving & activating champion (preserves all v5 files!)
        v6_cfg = self.config.model_copy(
            update={
                "system_version": "6.0.0",
                "dataset_version": dataset_version,
                "datasets_dir_relpath": "1_Database/Datasets/v6",
                "models_dir_relpath": "4_AppBuild/Models/v6",
                "results_dir_relpath": "3_TestResults/v6",
                "features": self.config.features.model_copy(
                    update={
                        "experiment_code": champ_bundle["experiment_code"],
                        "enabled_groups": list(champ_bundle["feature_groups"]),
                    }
                ),
            }
        )
        # Save champion into training_experiments first so FK satisfies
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
        artifact_path, manifest_path = save_model_bundle(champ_version, champ_bundle, config=v6_cfg, activate=True)
        self.repo.save_evaluation_result(champ_version, "dev_nested_cv_oof", champ_bundle["cv_metrics"])
        self.repo.save_evaluation_result(champ_version, "independent_test", test_m)
        if hn_recs:
            self.repo.save_evaluation_result(champ_version, "hard_negative_test", hn_m)
        self.repo.save_evaluation_result(champ_version, "real_world_eval", rw_m)

        # Breakdowns by label_source & bug_type on independent_test and real_world_eval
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

        # Held-out global permutation importance on v6 independent_test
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
        error_analysis_v6 = analyze_false_positives_and_negatives(
            records=test_recs,
            y_true=y_test,
            y_prob=probs_test,
            threshold_center=dec_t,
            limit=15,
        )
        rw_error_summary = analyze_false_positives_and_negatives(
            records=rw_recs,
            y_true=y_rw,
            y_prob=probs_rw,
            threshold_center=dec_t,
            limit=15,
        )
        rw_rule_stats = validate_deterministic_rules_on_oof(rw_recs)

        # Save outputs into 3_TestResults/v6/
        out_dir = self.config.project_root / "3_TestResults" / "v6"
        out_dir.mkdir(parents=True, exist_ok=True)

        exp_rows = [
            {
                "experiment_name": e["experiment_name"],
                "experiment_code": e["experiment_code"],
                "algorithm": e["algorithm"],
                "calibration_method": e["calibration_method"],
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
        exp_df.to_csv(out_dir / "v6_experiments.csv", index=False)

        (out_dir / "hybrid_rule_validation.json").write_text(
            json.dumps(
                {
                    "dev_rule_stats": rule_stats_dev,
                    "selected_validated_rules": validated_rules,
                    "real_world_eval_rule_stats": rw_rule_stats,
                },
                indent=2,
            ) + "\n",
            encoding="utf-8",
        )
        (out_dir / "error_analysis_v6.json").write_text(json.dumps(error_analysis_v6, indent=2) + "\n", encoding="utf-8")
        (out_dir / "global_importance_v6.json").write_text(json.dumps(test_global_imp, indent=2) + "\n", encoding="utf-8")
        self._generate_plots_safe(exp_df, rw_m, y_rw, probs_rw, out_dir)

        real_world_summary = {
            "dataset_version": real_world_dataset_version,
            "dataset_sha256": rw_meta.get("dataset_sha256"),
            "champion_model_version": champ_version,
            "algorithm": champ_bundle["algorithm"],
            "calibration_method": champ_bundle["calibration_method"],
            "decision_threshold": dec_t,
            "validated_hybrid_rules": validated_rules,
            "acceptance_targets": {
                "target_precision": 0.75,
                "target_accuracy": 0.75,
                "measured_precision": rw_m.get("precision"),
                "measured_accuracy": rw_m.get("accuracy"),
                "precision_target_met": bool((rw_m.get("precision") or 0.0) >= 0.75),
                "accuracy_target_met": bool((rw_m.get("accuracy") or 0.0) >= 0.75),
                "both_targets_met": bool((rw_m.get("precision") or 0.0) >= 0.75 and (rw_m.get("accuracy") or 0.0) >= 0.75),
            },
            "metrics": rw_m,
            "per_source_breakdown": rw_source_bd,
            "per_bug_category_breakdown": rw_bugtype_bd,
            "error_analysis": rw_error_summary,
        }
        (out_dir / "real_world_evaluation_v6.json").write_text(json.dumps(real_world_summary, indent=2) + "\n", encoding="utf-8")

        eval_summary = {
            "dataset_version": dataset_version,
            "dataset_sha256": ds_sha,
            "champion_model_version": champ_version,
            "selected_experiment": champion_exp["experiment_name"],
            "artifact_path": str(artifact_path),
            "manifest_path": str(manifest_path),
            "partition_counts": {
                "dev": {"samples": len(dev_recs), "repos": len({r["repository_id"] for r in dev_recs}), "bugs": int(np.sum(y_dev == 1))},
                "independent_test": {"samples": len(test_recs), "repos": len({r["repository_id"] for r in test_recs}), "bugs": int(np.sum(y_test == 1))},
                "hard_negative_test": {"samples": len(hn_recs), "repos": len({r["repository_id"] for r in hn_recs})},
                "real_world_eval": {"samples": len(rw_recs), "repos": len({r["repository_id"] for r in rw_recs}), "bugs": int(np.sum(y_rw == 1))},
            },
            "champion_cv_metrics": champ_bundle["cv_metrics"],
            "champion_independent_test_metrics": test_m,
            "champion_hard_negative_metrics": hn_m,
            "independent_test_source_breakdown": indep_source_bd,
            "experiments": exp_rows,
            "real_world_evaluation": real_world_summary,
        }
        (out_dir / "evaluation_summary_v6.json").write_text(json.dumps(eval_summary, indent=2) + "\n", encoding="utf-8")
        return eval_summary

    @staticmethod
    def _generate_plots_safe(
        exp_df: pd.DataFrame,
        rw_metrics: dict[str, Any],
        y_rw: np.ndarray,
        probs_rw: np.ndarray,
        out_dir: Path,
    ) -> None:
        _generate_v6_plots(exp_df, rw_metrics, y_rw, probs_rw, out_dir)
