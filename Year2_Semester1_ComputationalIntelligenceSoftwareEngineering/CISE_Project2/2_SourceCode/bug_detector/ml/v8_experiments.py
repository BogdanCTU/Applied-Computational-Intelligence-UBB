"""Controlled precision-oriented ML experiments and single-pass evaluation for v8.0.0."""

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
from sklearn.ensemble import (
    ExtraTreesClassifier,
    GradientBoostingClassifier,
    HistGradientBoostingClassifier,
    RandomForestClassifier,
    VotingClassifier,
)
from sklearn.feature_selection import VarianceThreshold
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, precision_recall_curve, roc_auc_score, roc_curve
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import MaxAbsScaler
from sklearn.svm import LinearSVC

from bug_detector.collection.v8_dataset_builder import load_permanently_excluded_eval_repos
from bug_detector.config.settings import V8_EXPERIMENT_DEFINITIONS, AppConfig, FeatureConfig, load_config
from bug_detector.db import BugDetectorRepository, DatabaseManager
from bug_detector.explainability.global_importance import compute_global_importances
from bug_detector.features import FeaturePipeline
from bug_detector.logging_utils import get_logger
from bug_detector.ml.calibration import calibrate_precision_oriented_threshold
from bug_detector.ml.evaluator import analyze_false_positives_and_negatives, compute_binary_metrics_with_ci
from bug_detector.ml.hybrid import DenseCompatibleClassifier
from bug_detector.ml.manual_evaluation import generate_manual_evaluation_pack
from bug_detector.ml.registry import save_model_bundle
from bug_detector.ml.splitting import build_repository_splits, make_grouped_cv_splits, verify_zero_leakage
from bug_detector.ml.trainer import load_dataset_records_from_db

logger = get_logger(__name__)


def _build_v8_estimator(algorithm: str, random_state: int = 42, calibration_method: str = "none") -> Any:
    if algorithm == "LogisticRegression":
        base: Any = make_pipeline(
            VarianceThreshold(0.0),
            MaxAbsScaler(),
            LogisticRegression(max_iter=1500, C=0.5, class_weight="balanced", random_state=random_state),
        )
    elif algorithm == "LinearSVC":
        # LinearSVC has no native predict_proba; wrap in calibrated sigmoid
        svc = LinearSVC(C=0.25, class_weight="balanced", random_state=random_state, max_iter=4000)
        cal_m = calibration_method if calibration_method in {"sigmoid", "isotonic"} else "sigmoid"
        return make_pipeline(
            VarianceThreshold(0.0),
            MaxAbsScaler(),
            CalibratedClassifierCV(svc, method=cal_m, cv=3),
        )
    elif algorithm == "RandomForestClassifier":
        base = make_pipeline(
            VarianceThreshold(0.0),
            RandomForestClassifier(
                n_estimators=350,
                max_depth=16,
                min_samples_split=4,
                min_samples_leaf=2,
                max_features="sqrt",
                class_weight="balanced_subsample",
                random_state=random_state,
                n_jobs=-1,
            ),
        )
    elif algorithm == "ExtraTreesClassifier":
        base = make_pipeline(
            VarianceThreshold(0.0),
            ExtraTreesClassifier(
                n_estimators=350,
                max_depth=18,
                min_samples_split=4,
                min_samples_leaf=2,
                max_features="sqrt",
                class_weight="balanced_subsample",
                random_state=random_state,
                n_jobs=-1,
            ),
        )
    elif algorithm == "GradientBoostingClassifier":
        base = DenseCompatibleClassifier(
            make_pipeline(
                VarianceThreshold(0.0),
                GradientBoostingClassifier(
                    n_estimators=180,
                    max_depth=4,
                    learning_rate=0.05,
                    subsample=0.8,
                    random_state=random_state,
                ),
            )
        )
    elif algorithm == "HistGradientBoostingClassifier":
        base = DenseCompatibleClassifier(
            make_pipeline(
                VarianceThreshold(0.0),
                HistGradientBoostingClassifier(
                    max_iter=220,
                    max_depth=6,
                    learning_rate=0.04,
                    min_samples_leaf=15,
                    class_weight="balanced",
                    random_state=random_state,
                ),
            )
        )
    elif algorithm == "SoftVotingEnsemble":
        base = DenseCompatibleClassifier(
            make_pipeline(
                VarianceThreshold(0.0),
                VotingClassifier(
                    estimators=[
                        (
                            "et",
                            ExtraTreesClassifier(
                                n_estimators=250,
                                max_depth=18,
                                min_samples_leaf=2,
                                class_weight="balanced_subsample",
                                random_state=random_state,
                                n_jobs=-1,
                            ),
                        ),
                        (
                            "gb",
                            GradientBoostingClassifier(
                                n_estimators=160,
                                max_depth=4,
                                learning_rate=0.05,
                                subsample=0.8,
                                random_state=random_state,
                            ),
                        ),
                        (
                            "lr",
                            make_pipeline(
                                MaxAbsScaler(),
                                LogisticRegression(max_iter=1500, C=0.5, class_weight="balanced", random_state=random_state),
                            ),
                        ),
                    ],
                    voting="soft",
                ),
            )
        )
    else:
        raise ValueError(f"Unsupported v8 algorithm: {algorithm}")

    if calibration_method in {"sigmoid", "isotonic"}:
        return CalibratedClassifierCV(base, method=calibration_method, cv=3)
    return base


def _run_cv_v8(
    name: str,
    dev_records: list[dict[str, Any]],
    feature_groups: list[str],
    feature_cfg: FeatureConfig,
    algorithm: str,
    folds: list[tuple[np.ndarray, np.ndarray]],
    target_precision: float = 0.75,
    min_recall: float = 0.15,
    calibration_method: str = "none",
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
        clf = _build_v8_estimator(algorithm, random_state=random_state, calibration_method=calibration_method)
        clf.fit(X_tr, y_dev[tr_idx])
        oof_probs[va_idx] = clf.predict_proba(X_va)[:, 1]

    dur = round(time.perf_counter() - t0, 2)
    thr_res = calibrate_precision_oriented_threshold(
        y_true=y_dev,
        y_prob=oof_probs,
        target_precision=target_precision,
        min_recall=min_recall,
        precision_safety_margin=0.05,
        calibration_method=calibration_method,
    )
    oof_metrics = compute_binary_metrics_with_ci(
        y_true=y_dev,
        y_prob=oof_probs,
        decision_threshold=thr_res.decision_threshold,
        repository_ids=[str(r["repository_id"]) for r in dev_records],
        n_bootstrap=200,
        random_state=random_state,
    )
    eff_cal = "sigmoid" if (algorithm == "LinearSVC" and calibration_method == "none") else calibration_method
    exp = {
        "experiment_name": name,
        "experiment_code": feature_cfg.experiment_code,
        "algorithm": algorithm,
        "feature_groups": list(feature_groups),
        "calibration_method": eff_cal,
        "decision_threshold": thr_res.decision_threshold,
        "target_precision_met_oof": thr_res.target_precision_met,
        "oof_metrics": oof_metrics,
        "threshold_sweep": thr_res.threshold_sweep,
        "duration_s": dur,
    }
    return exp, oof_probs


def _compute_stratified_and_pairwise_breakdown(
    records: list[dict[str, Any]],
    y_true: np.ndarray,
    y_prob: np.ndarray,
    y_pred: np.ndarray,
) -> dict[str, Any]:
    """Summarize performance by label_source, bug_type, repository, and pre/post-fix pairs."""
    by_src: dict[str, dict[str, Any]] = {}
    src_groups: dict[str, list[int]] = {}
    for i, r in enumerate(records):
        src_groups.setdefault(str(r.get("label_source", "unknown")), []).append(i)
    for src, idxs in sorted(src_groups.items()):
        yt, yp = y_true[idxs], y_pred[idxs]
        tp = int(np.sum((yp == 1) & (yt == 1)))
        fp = int(np.sum((yp == 1) & (yt == 0)))
        tn = int(np.sum((yp == 0) & (yt == 0)))
        fn = int(np.sum((yp == 0) & (yt == 1)))
        by_src[src] = {
            "count": len(idxs),
            "predicted_bug": tp + fp,
            "tp": tp,
            "fp": fp,
            "tn": tn,
            "fn": fn,
            "precision": round(tp / (tp + fp), 4) if (tp + fp) > 0 else None,
            "recall": round(tp / (tp + fn), 4) if (tp + fn) > 0 else None,
            "specificity": round(tn / (tn + fp), 4) if (tn + fp) > 0 else None,
            "fpr": round(fp / (fp + tn), 4) if (fp + tn) > 0 else None,
            "mean_probability": round(float(np.mean(y_prob[idxs])), 4),
        }

    by_cat: dict[str, dict[str, Any]] = {}
    cat_groups: dict[str, list[int]] = {}
    for i, r in enumerate(records):
        if int(r["label"]) == 1:
            cat_groups.setdefault(str(r.get("bug_type", "UNKNOWN")), []).append(i)
    for cat, idxs in sorted(cat_groups.items()):
        tp = int(np.sum(y_pred[idxs] == 1))
        by_cat[cat] = {
            "bug_count": len(idxs),
            "detected_tp": tp,
            "recall": round(tp / len(idxs), 4) if idxs else None,
            "mean_probability": round(float(np.mean(y_prob[idxs])), 4),
        }

    pair_map: dict[str, dict[int, tuple[float, int]]] = {}
    for r, p, yp in zip(records, y_prob, y_pred):
        pid = r.get("pair_id")
        if pid:
            pair_map.setdefault(str(pid), {})[int(r["label"])] = (float(p), int(yp))
    complete_pairs = [d for d in pair_map.values() if 0 in d and 1 in d]
    diffs = [d[1][0] - d[0][0] for d in complete_pairs]
    b2c = sum(1 for d in complete_pairs if d[1][1] == 1 and d[0][1] == 0)
    b2b = sum(1 for d in complete_pairs if d[1][1] == 1 and d[0][1] == 1)
    c2b = sum(1 for d in complete_pairs if d[1][1] == 0 and d[0][1] == 1)
    c2c = sum(1 for d in complete_pairs if d[1][1] == 0 and d[0][1] == 0)
    tp_pair = b2c + b2b
    fp_pair = b2b + c2b
    pair_summary = {
        "complete_pairs": len(complete_pairs),
        "pairwise_rank_accuracy": round(float(np.mean(np.array(diffs) > 0)), 4) if diffs else None,
        "mean_probability_delta": round(float(np.mean(diffs)), 4) if diffs else None,
        "contingency": {"BUG->CLEAN": b2c, "BUG->BUG": b2b, "CLEAN->BUG": c2b, "CLEAN->CLEAN": c2c},
        "paired_precision": round(tp_pair / (tp_pair + fp_pair), 4) if (tp_pair + fp_pair) > 0 else None,
    }
    return {"by_label_source": by_src, "by_defect_category": by_cat, "pairwise_audit": pair_summary}


def _evaluate_v8_bundle(
    bundle: dict[str, Any],
    records: list[dict[str, Any]],
    n_bootstrap: int = 1000,
) -> tuple[dict[str, Any], np.ndarray, np.ndarray, np.ndarray]:
    if not records:
        return {"sample_count": 0, "bug_count": 0, "clean_count": 0, "repository_count": 0, "coverage": 1.0}, np.array([]), np.array([]), np.array([])
    X, _ = bundle["feature_pipeline"].transform(records)
    y = np.array([int(r["label"]) for r in records], dtype=int)
    probs = bundle["estimator"].predict_proba(X)[:, 1]
    t = float(bundle["decision_threshold"])
    preds = (probs >= t).astype(int)
    metrics = compute_binary_metrics_with_ci(
        y_true=y,
        y_prob=probs,
        decision_threshold=t,
        repository_ids=[str(r["repository_id"]) for r in records],
        y_pred_override=preds,
        n_bootstrap=n_bootstrap,
        random_state=42,
    )
    metrics["breakdown"] = _compute_stratified_and_pairwise_breakdown(records, y, probs, preds)
    return metrics, y, probs, preds


def _generate_v8_plots(
    exp_df: pd.DataFrame,
    ind_y: np.ndarray,
    ind_probs: np.ndarray,
    fe_metrics: dict[str, Any],
    fe_y: np.ndarray,
    fe_probs: np.ndarray,
    out_dir: Path,
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    fig, ax = plt.subplots(figsize=(12, 5.2))
    x = np.arange(len(exp_df))
    w = 0.2
    ax.bar(x - 1.5 * w, exp_df["oof_precision"].fillna(0), width=w, label="OOF Precision")
    ax.bar(x - 0.5 * w, exp_df["oof_recall"].fillna(0), width=w, label="OOF Recall")
    ax.bar(x + 0.5 * w, exp_df["oof_roc_auc"].fillna(0), width=w, label="OOF ROC-AUC")
    ax.bar(x + 1.5 * w, exp_df["oof_pr_auc"].fillna(0), width=w, label="OOF PR-AUC")
    ax.axhline(0.75, color="red", linestyle="--", linewidth=1, label="Target BUG Precision 0.75")
    ax.set_xticks(x)
    ax.set_xticklabels(exp_df["experiment_name"], rotation=30, ha="right", fontsize=8)
    ax.set_ylim(0, 1.0)
    ax.set_ylabel("Score")
    ax.set_title("v8.0.0 Controlled Experiments — Validation OOF Comparison")
    ax.legend(loc="upper right", fontsize=8)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_dir / "v8_experiments_comparison.png", dpi=150)
    plt.close(fig)

    for tag, y_arr, p_arr, title in [
        ("v8_independent", ind_y, ind_probs, "v8 Independent Test Precision-Recall Curve"),
        ("v8_frozen_eval", fe_y, fe_probs, "v8 Frozen Unseen Evaluation Precision-Recall Curve"),
    ]:
        if len(y_arr) >= 10 and len(np.unique(y_arr)) >= 2:
            prec_c, rec_c, _ = precision_recall_curve(y_arr, p_arr)
            ap = average_precision_score(y_arr, p_arr)
            fig, ax = plt.subplots(figsize=(5.0, 4.2))
            ax.plot(rec_c, prec_c, label=f"PR-AUC = {ap:.4f}")
            ax.axhline(0.75, color="red", linestyle="--", linewidth=1, label="Target Precision = 0.75")
            ax.set_xlabel("Recall")
            ax.set_ylabel("Precision")
            ax.set_title(title)
            ax.set_xlim(0, 1)
            ax.set_ylim(0, 1)
            ax.legend()
            ax.grid(alpha=0.3)
            fig.tight_layout()
            fig.savefig(out_dir / f"{tag}_pr_curve.png", dpi=150)
            plt.close(fig)

    cm = np.array(fe_metrics.get("confusion_matrix", [[0, 0], [0, 0]]))
    fig, ax = plt.subplots(figsize=(4.6, 4.1))
    im = ax.imshow(cm, cmap="Blues")
    ax.set_xticks([0, 1])
    ax.set_yticks([0, 1])
    ax.set_xticklabels(["CLEAN (0)", "BUG (1)"])
    ax.set_yticklabels(["CLEAN (0)", "BUG (1)"])
    ax.set_xlabel("Predicted")
    ax.set_ylabel("Actual")
    ax.set_title("v8 Frozen Evaluation Confusion Matrix")
    for i in range(2):
        for j in range(2):
            ax.text(j, i, str(cm[i, j]), ha="center", va="center", color="black", fontsize=12)
    fig.colorbar(im, ax=ax, fraction=0.046)
    fig.tight_layout()
    fig.savefig(out_dir / "v8_frozen_eval_confusion_matrix.png", dpi=150)
    plt.close(fig)

    if len(fe_y) >= 10 and len(np.unique(fe_y)) >= 2:
        fpr_c, tpr_c, _ = roc_curve(fe_y, fe_probs)
        rauc = roc_auc_score(fe_y, fe_probs)
        fig, ax = plt.subplots(figsize=(5.0, 4.2))
        ax.plot(fpr_c, tpr_c, label=f"ROC-AUC = {rauc:.4f}")
        ax.plot([0, 1], [0, 1], "k--", label="Random")
        ax.set_xlabel("False Positive Rate")
        ax.set_ylabel("True Positive Rate")
        ax.set_title("v8 Frozen Evaluation ROC Curve")
        ax.legend()
        ax.grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(out_dir / "v8_frozen_eval_roc_curve.png", dpi=150)
        plt.close(fig)

    bins = fe_metrics.get("calibration_bins") or []
    if bins:
        fig, ax = plt.subplots(figsize=(5.0, 4.2))
        mp = [b["mean_predicted"] for b in bins]
        fp = [b["fraction_positive"] for b in bins]
        ax.plot([0, 1], [0, 1], "k--", label="Perfect")
        ax.plot(mp, fp, "o-", label=f"Model (ECE={fe_metrics.get('ece')})")
        ax.set_xlabel("Mean Predicted Probability")
        ax.set_ylabel("Observed BUG Fraction")
        ax.set_title(f"v8 Frozen Eval Calibration (Brier={fe_metrics.get('brier_score')})")
        ax.legend()
        ax.grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(out_dir / "v8_frozen_eval_calibration_curve.png", dpi=150)
        plt.close(fig)


class V8ExperimentRunner:
    """Runs precision-oriented v8 ML experiments, activates champion, and evaluates once on holdouts."""

    def __init__(self, config: AppConfig | None = None) -> None:
        self.config = config or load_config()
        self.repo = BugDetectorRepository(DatabaseManager(self.config.db_path))

    def run_all(
        self,
        dataset_version: str = "v8.0.0",
        frozen_dataset_version: str = "frozen_eval_v8.0.0",
    ) -> dict[str, Any]:
        records, ds_meta = load_dataset_records_from_db(dataset_version, self.config)
        ds_sha = ds_meta.get("dataset_sha256")
        fe_recs, fe_meta = load_dataset_records_from_db(frozen_dataset_version, self.config)

        # Verify strict isolation
        perm_excl = load_permanently_excluded_eval_repos(self.config)
        v8_repos = {str(r["repository_id"]) for r in records}
        fe_repos = {str(r["repository_id"]) for r in fe_recs}
        assert not (v8_repos & perm_excl), f"v8 leaked rw6/rw7 repos: {v8_repos & perm_excl}"
        assert not (v8_repos & fe_repos), f"v8 leaked frozen_eval_v8 repos: {v8_repos & fe_repos}"
        assert not (fe_repos & perm_excl), f"frozen_eval_v8 leaked rw6/rw7 repos: {fe_repos & perm_excl}"

        splits = build_repository_splits(
            records,
            independent_test_fraction=self.config.validation.independent_test_repo_fraction,
            temporal_test_fraction=self.config.validation.temporal_test_fraction,
            random_state=self.config.validation.random_state,
        )
        dev_recs = splits["dev"]
        test_recs = splits["independent_test"]
        hn_recs = splits["hard_negative_test"]
        t_train_recs = splits["temporal_train"]
        t_test_recs = splits["temporal_test"]
        verify_zero_leakage(dev_recs, test_recs, hn_recs)
        self.repo.update_sample_partitions(
            dataset_version,
            {r["sample_id"]: r["split_partition"] for r in dev_recs + test_recs + hn_recs},
        )

        rs = self.config.validation.random_state
        n_folds = self.config.validation.outer_folds
        folds = make_grouped_cv_splits(dev_recs, n_splits=n_folds, random_state=rs)
        feat_cfg = self.config.features
        target_p = 0.75
        min_r = 0.15

        experiments: list[dict[str, Any]] = []

        # 1. Feature Representation Sweep (V8_E0 - V8_E3) using ExtraTrees
        for ename, ecode in [
            ("V8_E0_Baseline_v7_N", "N"),
            ("V8_E1_AntiShortcut_P", "P"),
            ("V8_E2_Full_Q", "Q"),
            ("V8_E3_Compact_R", "R"),
        ]:
            groups = V8_EXPERIMENT_DEFINITIONS[ecode]
            logger.info("Running %s (%s)...", ename, groups)
            exp, _ = _run_cv_v8(
                name=ename,
                dev_records=dev_recs,
                feature_groups=groups,
                feature_cfg=feat_cfg.model_copy(update={"experiment_code": ecode, "enabled_groups": groups}),
                algorithm="ExtraTreesClassifier",
                folds=folds,
                target_precision=target_p,
                min_recall=min_r,
                calibration_method="none",
                random_state=rs,
            )
            experiments.append(exp)

        best_feat_exp = max(
            experiments,
            key=lambda e: (
                1.0 if e["target_precision_met_oof"] else 0.0,
                float(e["oof_metrics"].get("pr_auc") or 0.0),
                float(e["oof_metrics"].get("recall") or 0.0),
            ),
        )
        best_ecode = best_feat_exp["experiment_code"]
        best_groups = best_feat_exp["feature_groups"]
        best_feat_cfg = feat_cfg.model_copy(update={"experiment_code": best_ecode, "enabled_groups": best_groups})
        logger.info("Selected validation feature representation: %s (%s)", best_feat_exp["experiment_name"], best_groups)

        # 2. Model Family Comparison (V8_E4 - V8_E10) strictly on dev CV
        alg_exps: list[dict[str, Any]] = []
        for ename, alg in [
            ("V8_E4_LogisticRegression", "LogisticRegression"),
            ("V8_E5_LinearSVC", "LinearSVC"),
            ("V8_E6_RandomForest", "RandomForestClassifier"),
            ("V8_E7_ExtraTrees", "ExtraTreesClassifier"),
            ("V8_E8_GradientBoosting", "GradientBoostingClassifier"),
            ("V8_E9_HistGradientBoosting", "HistGradientBoostingClassifier"),
            ("V8_E10_SoftVotingEnsemble", "SoftVotingEnsemble"),
        ]:
            logger.info("Running %s...", ename)
            exp, _ = _run_cv_v8(
                name=ename,
                dev_records=dev_recs,
                feature_groups=best_groups,
                feature_cfg=best_feat_cfg,
                algorithm=alg,
                folds=folds,
                target_precision=target_p,
                min_recall=min_r,
                calibration_method="none",
                random_state=rs,
            )
            experiments.append(exp)
            alg_exps.append(exp)

        def _sel_key(e: dict[str, Any]) -> tuple[float, float, float, float]:
            m = e["oof_metrics"]
            met = 1.0 if e["target_precision_met_oof"] else 0.0
            pr_auc = float(m.get("pr_auc") or 0.0)
            rec = float(m.get("recall") or 0.0)
            prec = float(m.get("precision") or 0.0)
            brier = float(m.get("brier_score") or 1.0)
            # Prioritize meeting target precision, then PR-AUC, then recall, then lower Brier
            return (met, round(pr_auc, 3), rec, prec - 0.1 * brier)

        best_alg_exp = max(alg_exps, key=_sel_key)
        best_alg = best_alg_exp["algorithm"]

        # 3. Calibration Comparison (none vs sigmoid vs isotonic) for winning algorithm on dev OOF
        cal_exps: list[dict[str, Any]] = []
        for cal_m in ("sigmoid", "isotonic"):
            if best_alg == "LinearSVC" and cal_m == "sigmoid":
                continue
            cname = f"V8_E11_Calibrated_{best_alg}_{cal_m}"
            logger.info("Running calibration check %s...", cname)
            exp, _ = _run_cv_v8(
                name=cname,
                dev_records=dev_recs,
                feature_groups=best_groups,
                feature_cfg=best_feat_cfg,
                algorithm=best_alg,
                folds=folds,
                target_precision=target_p,
                min_recall=min_r,
                calibration_method=cal_m,
                random_state=rs,
            )
            experiments.append(exp)
            cal_exps.append(exp)

        # Pick champion across uncalibrated best_alg_exp and calibrated variants via target_met + Brier/PR-AUC
        def _cal_sel_key(e: dict[str, Any]) -> tuple[float, float, float, float]:
            m = e["oof_metrics"]
            met = 1.0 if e["target_precision_met_oof"] else 0.0
            pr_auc = float(m.get("pr_auc") or 0.0)
            rec = float(m.get("recall") or 0.0)
            brier = float(m.get("brier_score") or 1.0)
            return (met, round(pr_auc, 3), rec, -brier)

        champion_exp = max([best_alg_exp] + cal_exps, key=_cal_sel_key)
        champ_alg = champion_exp["algorithm"]
        champ_cal = champion_exp["calibration_method"]
        champ_thr = float(champion_exp["decision_threshold"])

        logger.info(
            "Selected v8 champion on dev OOF: %s | alg=%s cal=%s thr=%.4f | OOF Prec=%.4f Rec=%.4f PR-AUC=%.4f",
            champion_exp["experiment_name"], champ_alg, champ_cal, champ_thr,
            champion_exp["oof_metrics"]["precision"],
            champion_exp["oof_metrics"]["recall"],
            champion_exp["oof_metrics"]["pr_auc"],
        )

        # 4. Refit Champion strictly on full dev_recs
        t_refit = time.perf_counter()
        y_dev = np.array([int(r["label"]) for r in dev_recs], dtype=int)
        final_pipe = FeaturePipeline(groups=best_groups, feature_config=best_feat_cfg)
        X_dev, _ = final_pipe.fit_transform(dev_recs)
        final_est = _build_v8_estimator(champ_alg, random_state=rs, calibration_method=champ_cal)
        final_est.fit(X_dev, y_dev)
        refit_dur = round(time.perf_counter() - t_refit, 2)

        alg_tag = champ_alg[:2].lower()
        champ_version = f"v8_{alg_tag}_{best_ecode}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
        for e in experiments:
            e["experiment_id"] = f"v8_{e['experiment_name']}_{uuid.uuid4().hex[:6]}"

        champ_bundle: dict[str, Any] = {
            "model_version": champ_version,
            "analyzer_version": "roslyn-v7.0.0",
            "experiment_id": champion_exp["experiment_id"],
            "algorithm": champ_alg,
            "experiment_code": best_ecode,
            "binary_mode": True,
            "dataset_version": dataset_version,
            "dataset_sha256": ds_sha,
            "feature_groups": list(best_groups),
            "feature_schema": final_pipe.schema_dict(),
            "feature_pipeline": final_pipe,
            "estimator": final_est,
            "hyperparameters": {"algorithm": champ_alg, "calibration_method": champ_cal, "random_state": rs},
            "calibration_method": champ_cal,
            "decision_threshold": champ_thr,
            "threshold_low": champ_thr,
            "threshold_center": champ_thr,
            "threshold_high": champ_thr,
            "validated_hybrid_rules": {},
            "defect_specialists": None,
            "confidence_calibration_bins": champion_exp["oof_metrics"].get("calibration_bins"),
            "cv_metrics": champion_exp["oof_metrics"],
            "normalization_config": self.config.normalization.model_dump(),
            "trained_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "duration_seconds": round(float(champion_exp["duration_s"]) + refit_dur, 2),
        }

        # 5. Single-pass Evaluation on independent_test, hard_negative_test, temporal_test, frozen_eval_v8.0.0
        ind_metrics, y_ind, probs_ind, _ = _evaluate_v8_bundle(champ_bundle, test_recs, n_bootstrap=1000)
        hn_metrics, _, _, _ = _evaluate_v8_bundle(champ_bundle, hn_recs, n_bootstrap=500)
        fe_metrics, y_fe, probs_fe, _ = _evaluate_v8_bundle(champ_bundle, fe_recs, n_bootstrap=1000)

        temporal_metrics: dict[str, Any] = {"sample_count": 0}
        if len(t_train_recs) >= 30 and len(t_test_recs) >= 15 and len({int(r["label"]) for r in t_train_recs}) >= 2:
            t_pipe = FeaturePipeline(groups=best_groups, feature_config=best_feat_cfg)
            X_tt, _ = t_pipe.fit_transform(t_train_recs)
            y_tt = np.array([int(r["label"]) for r in t_train_recs], dtype=int)
            t_est = _build_v8_estimator(champ_alg, random_state=rs, calibration_method=champ_cal)
            t_est.fit(X_tt, y_tt)
            t_bundle = {"feature_pipeline": t_pipe, "estimator": t_est, "decision_threshold": champ_thr}
            temporal_metrics, _, _, _ = _evaluate_v8_bundle(t_bundle, t_test_recs, n_bootstrap=400)

        champ_bundle["independent_test_metrics"] = ind_metrics
        champ_bundle["hard_negative_metrics"] = hn_metrics
        champ_bundle["temporal_metrics"] = temporal_metrics
        champ_bundle["real_world_eval_metrics"] = fe_metrics

        # Global permutation importance on independent_test (falls back gracefully if needed)
        global_imp: dict[str, Any] = {}
        try:
            X_ind_mat, _ = final_pipe.transform(test_recs)
            global_imp = compute_global_importances(
                estimator=final_est,
                X_eval=X_ind_mat,
                y_eval=y_ind,
                feature_names=final_pipe.get_feature_names(),
                group_map=final_pipe.get_feature_group_map(),
                n_repeats=5,
                random_state=rs,
            )
        except Exception as exc:
            logger.warning("Global importance computation skipped: %s", exc)

        # Configure v8 directories & activate champion cleanly (preserving v5/v6/v7)
        v8_models_rel = "4_AppBuild/Models/v8"
        v8_results_rel = "3_TestResults/v8"
        v8_ds_rel = "1_Database/Datasets/v8"
        self.config.system_version = "8.0.0"
        self.config.dataset_version = dataset_version
        self.config.datasets_dir_relpath = v8_ds_rel
        self.config.models_dir_relpath = v8_models_rel
        self.config.results_dir_relpath = v8_results_rel
        self.config.features.experiment_code = best_ecode  # type: ignore[assignment]
        self.config.features.enabled_groups = list(best_groups)  # type: ignore[assignment]
        self.config.thresholds.target_precision = target_p
        self.config.thresholds.min_recall = min_r

        # Persist experiments before register_model_version (foreign key on experiment_id)
        for e in experiments:
            m = e["oof_metrics"]
            self.repo.save_experiment(
                {
                    "experiment_id": e["experiment_id"],
                    "dataset_version": dataset_version,
                    "experiment_code": e["experiment_code"],
                    "algorithm": e["algorithm"],
                    "feature_groups": e["feature_groups"],
                    "hyperparameters": {"decision_threshold": e["decision_threshold"], "calibration": e["calibration_method"]},
                    "cv_metrics": m,
                    "test_metrics": ind_metrics if e["experiment_name"] == champion_exp["experiment_name"] else m,
                    "hard_negative_metrics": hn_metrics if e["experiment_name"] == champion_exp["experiment_name"] else None,
                    "temporal_metrics": temporal_metrics if e["experiment_name"] == champion_exp["experiment_name"] else None,
                    "duration_seconds": e["duration_s"],
                    "status": "COMPLETED",
                }
            )
        save_model_bundle(champ_version, champ_bundle, config=self.config, activate=True)
        self.repo.save_evaluation_result(champ_version, "dev_nested_cv_oof", champion_exp["oof_metrics"])
        self.repo.save_evaluation_result(champ_version, "independent_test", ind_metrics)
        self.repo.save_evaluation_result(champ_version, "hard_negative_test", hn_metrics)
        self.repo.save_evaluation_result(champ_version, "temporal_test", temporal_metrics)
        self.repo.save_evaluation_result(champ_version, "frozen_eval_v8.0.0", fe_metrics)

        # Export reports & plots to 3_TestResults/v8/
        out_dir = self.config.project_root / v8_results_rel
        out_dir.mkdir(parents=True, exist_ok=True)

        exp_rows = [
            {
                "experiment_name": e["experiment_name"],
                "experiment_code": e["experiment_code"],
                "algorithm": e["algorithm"],
                "calibration_method": e["calibration_method"],
                "decision_threshold": e["decision_threshold"],
                "target_precision_met_oof": e["target_precision_met_oof"],
                "oof_precision": e["oof_metrics"].get("precision"),
                "oof_recall": e["oof_metrics"].get("recall"),
                "oof_accuracy": e["oof_metrics"].get("accuracy"),
                "oof_f1": e["oof_metrics"].get("f1"),
                "oof_specificity": e["oof_metrics"].get("specificity"),
                "oof_fpr": e["oof_metrics"].get("fpr"),
                "oof_roc_auc": e["oof_metrics"].get("roc_auc"),
                "oof_pr_auc": e["oof_metrics"].get("pr_auc"),
                "oof_brier": e["oof_metrics"].get("brier_score"),
                "oof_ece": e["oof_metrics"].get("ece"),
                "predicted_bug_count": e["oof_metrics"].get("predicted_bug_count"),
                "duration_s": e["duration_s"],
            }
            for e in experiments
        ]
        exp_df = pd.DataFrame(exp_rows)
        exp_df.to_csv(out_dir / "v8_experiments.csv", index=False)

        _generate_v8_plots(exp_df, y_ind, probs_ind, fe_metrics, y_fe, probs_fe, out_dir)

        err_ind = analyze_false_positives_and_negatives(test_recs, y_ind, probs_ind, champ_thr, limit=20)
        err_fe = analyze_false_positives_and_negatives(fe_recs, y_fe, probs_fe, champ_thr, limit=20)
        (out_dir / "error_analysis_v8.json").write_text(
            json.dumps({"independent_test": err_ind, "frozen_eval_v8": err_fe}, indent=2) + "\n",
            encoding="utf-8",
        )
        (out_dir / "global_importance_v8.json").write_text(json.dumps(global_imp, indent=2) + "\n", encoding="utf-8")

        fe_payload = {
            "dataset_version": frozen_dataset_version,
            "model_version": champ_version,
            "algorithm": champ_alg,
            "calibration_method": champ_cal,
            "decision_threshold": champ_thr,
            "acceptance_targets": {
                "target_bug_precision": target_p,
                "measured_precision": fe_metrics.get("precision"),
                "precision_target_met": bool((fe_metrics.get("precision") or 0.0) >= target_p),
                "manual_verification_status": "PENDING_MANUAL_REVIEW",
            },
            "metrics": fe_metrics,
        }
        (out_dir / "frozen_eval_v8.json").write_text(json.dumps(fe_payload, indent=2) + "\n", encoding="utf-8")

        # Generate professor-ready Manual Academic Evaluation Pack on frozen_eval_v8.0.0
        manual_pack_info = generate_manual_evaluation_pack(
            bundle=champ_bundle,
            records=fe_recs,
            split_name=frozen_dataset_version,
            out_dir=out_dir,
            pack_id=f"{champ_version}_frozen_eval_v8",
            max_clean_sample=25,
            random_state=rs,
            config=self.config,
            persist_to_db=True,
        )

        summary_payload = {
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "champion_model_version": champ_version,
            "selected_experiment": champion_exp["experiment_name"],
            "algorithm": champ_alg,
            "experiment_code": best_ecode,
            "feature_groups": list(best_groups),
            "calibration_method": champ_cal,
            "decision_threshold": champ_thr,
            "dev_oof_metrics": champion_exp["oof_metrics"],
            "independent_test_metrics": ind_metrics,
            "hard_negative_test_metrics": hn_metrics,
            "temporal_test_metrics": temporal_metrics,
            "frozen_eval_v8_metrics": fe_metrics,
            "manual_evaluation_pack": manual_pack_info,
        }
        (out_dir / "evaluation_summary_v8.json").write_text(json.dumps(summary_payload, indent=2) + "\n", encoding="utf-8")
        return summary_payload
