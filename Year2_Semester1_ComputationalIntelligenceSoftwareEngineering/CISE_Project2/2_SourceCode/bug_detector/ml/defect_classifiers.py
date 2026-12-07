"""Defect-category-specific specialist classifiers with strict dev sufficiency gating & OOF stacking."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any

import numpy as np
from sklearn.linear_model import LogisticRegression

from bug_detector.ml.hybrid import DenseCompatibleClassifier
from bug_detector.ml.splitting import make_grouped_cv_splits

CANONICAL_DEFECT_CATEGORIES = [
    "NULL_DEREFERENCE",
    "RESOURCE_LEAK",
    "BOUNDARY_OR_INDEX_ERROR",
    "ASYNC_CONCURRENCY_DEFECT",
    "EXCEPTION_HANDLING",
    "LOGIC_OR_CORRECTNESS_DEFECT",
]


@dataclass(frozen=True)
class SpecialistAuditEntry:
    category: str
    dev_positive_count: int
    dev_repo_count: int
    trained: bool
    skip_reason: str | None = None
    oof_roc_auc: float | None = None
    oof_pr_auc: float | None = None


class DefectSpecialistSuite:
    """
    Trains one-vs-clean binary specialist classifiers for each canonical defect category
    meeting strict development-set sufficiency criteria (min_positives, min_repos), then
    combines specialist OOF probabilities + generalist OOF probability via a data-driven
    LogisticRegression meta-stacker fitted strictly on `dev` OOF predictions.
    """

    def __init__(
        self,
        min_positives: int = 40,
        min_repos: int = 15,
        random_state: int = 42,
    ) -> None:
        self.min_positives = min_positives
        self.min_repos = min_repos
        self.random_state = random_state
        self.specialists: dict[str, Any] = {}
        self.specialist_categories: list[str] = []
        self.audit: list[dict[str, Any]] = []
        self.meta_stacker: LogisticRegression | None = None

    @staticmethod
    def _build_specialist_estimator(random_state: int) -> Any:
        from sklearn.ensemble import ExtraTreesClassifier

        return ExtraTreesClassifier(
            n_estimators=220,
            max_depth=20,
            min_samples_split=4,
            min_samples_leaf=2,
            max_features="sqrt",
            class_weight="balanced_subsample",
            random_state=random_state,
            n_jobs=-1,
        )

    def fit_with_oof(
        self,
        dev_records: list[dict[str, Any]],
        X_dev: Any,
        generalist_oof_probs: np.ndarray,
        folds: list[tuple[np.ndarray, np.ndarray]] | None = None,
    ) -> tuple[np.ndarray, dict[str, Any]]:
        """
        Fit all qualifying defect-category specialists using identical grouped folds,
        generate OOF stacked probabilities on `dev_records`, and refit final specialists +
        meta-stacker on full `dev_records`.
        """
        from sklearn.metrics import average_precision_score, roc_auc_score

        y_dev = np.array([int(r["label"]) for r in dev_records], dtype=int)
        clean_mask = y_dev == 0
        if folds is None:
            folds = make_grouped_cv_splits(dev_records, n_splits=5, random_state=self.random_state)

        self.specialists = {}
        self.specialist_categories = []
        self.audit = []

        oof_specialist_cols: dict[str, np.ndarray] = {}

        for cat in CANONICAL_DEFECT_CATEGORIES:
            pos_idx = [
                i for i, r in enumerate(dev_records)
                if int(r["label"]) == 1 and str(r.get("bug_type", "")).upper() == cat
            ]
            pos_repos = {str(dev_records[i]["repository_id"]) for i in pos_idx}
            n_pos = len(pos_idx)
            n_rep = len(pos_repos)
            if n_pos < self.min_positives or n_rep < self.min_repos:
                self.audit.append(
                    {
                        "category": cat,
                        "dev_positive_count": n_pos,
                        "dev_repo_count": n_rep,
                        "trained": False,
                        "skip_reason": f"below_gate(pos={n_pos}<{self.min_positives} or repos={n_rep}<{self.min_repos})",
                        "oof_roc_auc": None,
                        "oof_pr_auc": None,
                    }
                )
                continue

            pos_set = set(pos_idx)
            oof_cat = np.zeros(len(dev_records), dtype=float)
            y_cat_full = np.array([1 if i in pos_set else 0 for i in range(len(dev_records))], dtype=int)
            eval_mask = np.array([bool(clean_mask[i] or (i in pos_set)) for i in range(len(dev_records))], dtype=bool)

            for tr_idx, va_idx in folds:
                # Train specialist ONLY on (cat positives vs CLEAN) in training fold
                tr_sub = [i for i in tr_idx if (i in pos_set) or clean_mask[i]]
                if not tr_sub or len({int(y_cat_full[i]) for i in tr_sub}) < 2:
                    oof_cat[va_idx] = 0.0
                    continue
                est = self._build_specialist_estimator(self.random_state)
                est.fit(X_dev[tr_sub], y_cat_full[tr_sub])
                oof_cat[va_idx] = est.predict_proba(X_dev[va_idx])[:, 1]

            roc_c = (
                float(roc_auc_score(y_cat_full[eval_mask], oof_cat[eval_mask]))
                if len(np.unique(y_cat_full[eval_mask])) >= 2
                else None
            )
            pr_c = (
                float(average_precision_score(y_cat_full[eval_mask], oof_cat[eval_mask]))
                if len(np.unique(y_cat_full[eval_mask])) >= 2
                else None
            )

            # Refit specialist on full dev (cat positives vs CLEAN)
            full_sub = [i for i in range(len(dev_records)) if (i in pos_set) or clean_mask[i]]
            final_est = self._build_specialist_estimator(self.random_state)
            final_est.fit(X_dev[full_sub], y_cat_full[full_sub])

            self.specialists[cat] = final_est
            self.specialist_categories.append(cat)
            oof_specialist_cols[cat] = oof_cat
            self.audit.append(
                {
                    "category": cat,
                    "dev_positive_count": n_pos,
                    "dev_repo_count": n_rep,
                    "trained": True,
                    "skip_reason": None,
                    "oof_roc_auc": round(roc_c, 4) if roc_c is not None else None,
                    "oof_pr_auc": round(pr_c, 4) if pr_c is not None else None,
                }
            )

        if not self.specialist_categories:
            return np.asarray(generalist_oof_probs, dtype=float), self.summary()

        # Fit LogisticRegression meta-stacker strictly using OOF predictions (no arbitrary weights!)
        stack_cols = [np.asarray(generalist_oof_probs, dtype=float)] + [
            oof_specialist_cols[c] for c in self.specialist_categories
        ]
        Z_dev = np.column_stack(stack_cols)

        stacked_oof = np.zeros(len(dev_records), dtype=float)
        for tr_idx, va_idx in folds:
            meta = LogisticRegression(max_iter=1000, C=0.5, class_weight="balanced", random_state=self.random_state)
            meta.fit(Z_dev[tr_idx], y_dev[tr_idx])
            stacked_oof[va_idx] = meta.predict_proba(Z_dev[va_idx])[:, 1]

        self.meta_stacker = LogisticRegression(max_iter=1000, C=0.5, class_weight="balanced", random_state=self.random_state)
        self.meta_stacker.fit(Z_dev, y_dev)

        return stacked_oof, self.summary()

    def predict(
        self,
        X: Any,
        generalist_probs: np.ndarray,
    ) -> tuple[np.ndarray, list[str | None], list[dict[str, float]]]:
        """
        Return (stacked_bug_probabilities, top_predicted_categories, per_category_prob_dicts).
        """
        gen_arr = np.asarray(generalist_probs, dtype=float)
        n = len(gen_arr)
        per_row_dicts: list[dict[str, float]] = [{} for _ in range(n)]
        if not self.specialist_categories or self.meta_stacker is None:
            return gen_arr, [None] * n, per_row_dicts

        spec_cols: list[np.ndarray] = []
        for cat in self.specialist_categories:
            p_cat = self.specialists[cat].predict_proba(X)[:, 1]
            spec_cols.append(p_cat)
            for i in range(n):
                per_row_dicts[i][cat] = round(float(p_cat[i]), 4)

        Z = np.column_stack([gen_arr] + spec_cols)
        stacked = self.meta_stacker.predict_proba(Z)[:, 1]

        top_cats: list[str | None] = []
        for i in range(n):
            if per_row_dicts[i]:
                best_cat = max(per_row_dicts[i].items(), key=lambda kv: kv[1])[0]
                top_cats.append(best_cat)
            else:
                top_cats.append(None)

        return stacked, top_cats, per_row_dicts

    def summary(self) -> dict[str, Any]:
        weights = {}
        if self.meta_stacker is not None and len(self.meta_stacker.coef_) > 0:
            names = ["generalist_ml"] + [f"specialist_{c}" for c in self.specialist_categories]
            weights = {k: round(float(w), 4) for k, w in zip(names, self.meta_stacker.coef_[0])}
            weights["intercept"] = round(float(self.meta_stacker.intercept_[0]), 4)
        return {
            "min_positives": self.min_positives,
            "min_repos": self.min_repos,
            "trained_categories": list(self.specialist_categories),
            "meta_stacker_weights": weights,
            "category_audit": list(self.audit),
        }
