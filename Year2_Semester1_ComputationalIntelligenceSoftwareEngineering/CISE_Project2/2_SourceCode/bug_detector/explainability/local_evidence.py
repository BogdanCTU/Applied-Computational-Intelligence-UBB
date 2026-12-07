"""Local TreeInterpreter / Saabas path decomposition and suspicious method ranking."""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy import sparse


def _extract_forests(estimator: Any) -> list[Any]:
    if hasattr(estimator, "estimators_") and not hasattr(estimator, "coef_"):
        subs = estimator.estimators_
        if subs and hasattr(subs[0], "tree_"):
            return [estimator]
        sub_forests = [e for e in subs if hasattr(e, "estimators_") and getattr(e, "estimators_", None) and hasattr(e.estimators_[0], "tree_")]
        if sub_forests:
            return sub_forests
    if hasattr(estimator, "calibrated_classifiers_") and estimator.calibrated_classifiers_:
        return [cc.estimator for cc in estimator.calibrated_classifiers_ if hasattr(cc.estimator, "estimators_")]
    return []


def compute_tree_path_contributions(
    estimator: Any,
    X_row: Any,
    feature_names: list[str],
    group_map: dict[str, list[int]],
    top_k: int = 8,
) -> dict[str, Any]:
    """
    Compute exact additive Saabas / TreeInterpreter path contributions for the BUG class (class 1)
    across tree-ensemble estimators, or linear feature contributions for LogisticRegression.
    """
    X_vec = X_row.toarray()[0] if sparse.issparse(X_row) else np.asarray(X_row).ravel()
    forests = _extract_forests(estimator)
    if not forests:
        # Handle linear models (or calibrated / pipeline-wrapped linear models)
        lin = estimator
        if hasattr(estimator, "calibrated_classifiers_") and estimator.calibrated_classifiers_:
            lin = estimator.calibrated_classifiers_[0].estimator
        if hasattr(lin, "steps") and lin.steps:
            # Scale feature vector through preceding steps if present (e.g., MaxAbsScaler)
            if len(lin.steps) > 1:
                from sklearn.pipeline import Pipeline
                prep = Pipeline(lin.steps[:-1])
                X_scaled = prep.transform(X_vec.reshape(1, -1))
                X_vec_lin = X_scaled.toarray()[0] if sparse.issparse(X_scaled) else np.asarray(X_scaled).ravel()
            else:
                X_vec_lin = X_vec
            lin = lin.steps[-1][1]
        else:
            X_vec_lin = X_vec
        if hasattr(lin, "coef_") and hasattr(lin, "intercept_"):
            coef = np.asarray(lin.coef_, dtype=np.float64).ravel()
            contribs = coef * X_vec_lin
            bias = float(np.asarray(lin.intercept_, dtype=np.float64).ravel()[0])
            group_contributions = {
                gname: round(float(np.sum(contribs[idxs])), 6)
                for gname, idxs in group_map.items()
                if idxs
            }
            order = np.argsort(np.abs(contribs))[::-1][:top_k]
            top_features = [
                {
                    "feature": feature_names[idx],
                    "feature_value": round(float(X_vec[idx]), 4),
                    "contribution": round(float(contribs[idx]), 6),
                    "direction": "increases_bug_score" if contribs[idx] > 0 else "decreases_bug_score",
                }
                for idx in order
                if abs(float(contribs[idx])) >= 1e-6
            ]
            return {
                "method": "linear_log_odds_contributions",
                "disclaimer": "Linear log-odds contributions reflect statistical feature weights, not causal proof.",
                "base_rate_bias": round(bias, 6),
                "raw_forest_probability": None,
                "group_contributions": group_contributions,
                "top_feature_contributions": top_features,
            }
        return {
            "method": "unavailable",
            "disclaimer": "Local path decomposition is only available for Random Forest, ExtraTrees, or linear estimators.",
            "base_rate_bias": None,
            "raw_forest_probability": None,
            "top_feature_contributions": [],
            "group_contributions": {},
        }

    n_features = len(feature_names)
    total_bias = 0.0
    total_contribs = np.zeros(n_features, dtype=np.float64)
    total_trees = 0

    for forest in forests:
        for tree_est in forest.estimators_:
            tree = tree_est.tree_
            node = 0
            # Probability of class 1 at root
            root_counts = tree.value[0, 0]
            root_sum = float(np.sum(root_counts))
            curr_prob = float(root_counts[1] / root_sum) if (root_sum > 0 and len(root_counts) > 1) else 0.5
            total_bias += curr_prob

            while tree.children_left[node] != tree.children_right[node]:
                feat_idx = int(tree.feature[node])
                thresh = float(tree.threshold[node])
                next_node = int(
                    tree.children_left[node] if X_vec[feat_idx] <= thresh else tree.children_right[node]
                )
                next_counts = tree.value[next_node, 0]
                next_sum = float(np.sum(next_counts))
                next_prob = float(next_counts[1] / next_sum) if (next_sum > 0 and len(next_counts) > 1) else curr_prob
                total_contribs[feat_idx] += (next_prob - curr_prob)
                curr_prob = next_prob
                node = next_node
            total_trees += 1

    bias = total_bias / max(total_trees, 1)
    contribs = total_contribs / max(total_trees, 1)
    raw_forest_prob = float(bias + np.sum(contribs))

    group_contributions = {
        gname: round(float(np.sum(contribs[idxs])), 6)
        for gname, idxs in group_map.items()
        if idxs
    }

    # Sort by absolute contribution magnitude
    order = np.argsort(np.abs(contribs))[::-1][:top_k]
    top_features = []
    for idx in order:
        cval = float(contribs[idx])
        if abs(cval) < 1e-6:
            continue
        top_features.append(
            {
                "feature": feature_names[idx],
                "feature_value": round(float(X_vec[idx]), 4),
                "contribution": round(cval, 6),
                "direction": "increases_bug_score" if cval > 0 else "decreases_bug_score",
            }
        )

    return {
        "method": "tree_path_saabas_decomposition",
        "disclaimer": (
            "Feature contributions explain how the Random Forest shifted its probability estimate from the "
            "training base rate; they represent learned statistical evidence, not causal proof or exact line localization."
        ),
        "base_rate_bias": round(float(bias), 6),
        "raw_forest_probability": round(raw_forest_prob, 6),
        "group_contributions": group_contributions,
        "top_feature_contributions": top_features,
    }


def rank_suspicious_methods(predictions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Assign descending suspicious_rank (1 = highest bug probability) within a single source file."""
    valid = [p for p in predictions if p.get("probability") is not None]
    ordered = sorted(valid, key=lambda p: float(p["probability"]), reverse=True)
    for rank, pred in enumerate(ordered, start=1):
        pred["suspicious_rank"] = rank
    return predictions
