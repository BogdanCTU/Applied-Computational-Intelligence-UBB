"""Local TreeInterpreter / Saabas path decomposition and suspicious method ranking."""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy import sparse


def _unwrap_estimator_and_features(
    estimator: Any,
    X_vec: np.ndarray,
    feature_names: list[str],
    group_map: dict[str, list[int]],
) -> tuple[Any, np.ndarray, list[str], dict[str, list[int]], list[int]]:
    """
    Unwrap DenseCompatibleClassifier, CalibratedClassifierCV, and sklearn Pipeline
    (e.g., VarianceThreshold + MaxAbsScaler + classifier) so feature attributions map
    cleanly back to original feature names and group indices.
    """
    orig_indices = list(range(len(feature_names)))
    cur_vec = np.asarray(X_vec, dtype=np.float64).ravel()
    cur_est = estimator

    # Unwrap DenseCompatibleClassifier
    if hasattr(cur_est, "estimator") and not hasattr(cur_est, "estimators_") and not hasattr(cur_est, "calibrated_classifiers_"):
        cur_est = cur_est.estimator

    # Unwrap CalibratedClassifierCV -> take first calibrated fold estimator
    if hasattr(cur_est, "calibrated_classifiers_") and cur_est.calibrated_classifiers_:
        cur_est = cur_est.calibrated_classifiers_[0].estimator
        if hasattr(cur_est, "estimator") and not hasattr(cur_est, "estimators_"):
            cur_est = cur_est.estimator

    # Unwrap sklearn Pipeline (apply VarianceThreshold masks + scalers in order)
    if hasattr(cur_est, "steps") and cur_est.steps:
        from sklearn.pipeline import Pipeline

        for _, step in cur_est.steps[:-1]:
            if hasattr(step, "get_support"):
                mask = step.get_support()
                orig_indices = [orig_indices[i] for i, keep in enumerate(mask) if keep]
                cur_vec = cur_vec[mask]
            elif hasattr(step, "transform"):
                t_out = step.transform(cur_vec.reshape(1, -1))
                cur_vec = t_out.toarray()[0] if sparse.issparse(t_out) else np.asarray(t_out).ravel()
        cur_est = cur_est.steps[-1][1]

    mapped_names = [feature_names[i] for i in orig_indices]
    orig_to_new = {orig_i: new_i for new_i, orig_i in enumerate(orig_indices)}
    mapped_group_map = {
        g: [orig_to_new[i] for i in idxs if i in orig_to_new]
        for g, idxs in group_map.items()
    }
    return cur_est, cur_vec, mapped_names, mapped_group_map, orig_indices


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
    across tree-ensemble estimators, linear log-odds contributions for linear models,
    or feature-importance attributions for gradient-boosted/voting estimators.
    """
    X_vec_raw = X_row.toarray()[0] if sparse.issparse(X_row) else np.asarray(X_row).ravel()
    unwrapped, X_vec, mapped_names, mapped_gmap, orig_indices = _unwrap_estimator_and_features(
        estimator, X_vec_raw, feature_names, group_map
    )

    forests = _extract_forests(unwrapped)
    if not forests:
        # Handle linear models (LogisticRegression, LinearSVC)
        if hasattr(unwrapped, "coef_") and hasattr(unwrapped, "intercept_"):
            coef = np.asarray(unwrapped.coef_, dtype=np.float64).ravel()
            contribs = coef * X_vec
            bias = float(np.asarray(unwrapped.intercept_, dtype=np.float64).ravel()[0])
            group_contributions = {
                gname: round(float(np.sum(contribs[idxs])), 6)
                for gname, idxs in mapped_gmap.items()
                if idxs
            }
            order = np.argsort(np.abs(contribs))[::-1][:top_k]
            top_features = [
                {
                    "feature": mapped_names[idx],
                    "feature_value": round(float(X_vec_raw[orig_indices[idx]]), 4),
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

        # Fallback for GradientBoosting / HistGradientBoosting / VotingClassifier
        if hasattr(unwrapped, "feature_importances_"):
            imps = np.asarray(unwrapped.feature_importances_, dtype=np.float64).ravel()
            scores = imps * np.where(np.abs(X_vec) > 0, np.sign(X_vec) * np.log1p(np.abs(X_vec)), 0.0)
            order = np.argsort(np.abs(scores))[::-1][:top_k]
            top_features = [
                {
                    "feature": mapped_names[idx],
                    "feature_value": round(float(X_vec_raw[orig_indices[idx]]), 4),
                    "contribution": round(float(scores[idx]), 6),
                    "direction": "increases_bug_score" if scores[idx] >= 0 else "decreases_bug_score",
                }
                for idx in order
                if abs(float(scores[idx])) >= 1e-6
            ]
            group_contributions = {
                gname: round(float(np.sum(scores[idxs])), 6)
                for gname, idxs in mapped_gmap.items()
                if idxs
            }
            return {
                "method": "boosted_feature_attribution",
                "disclaimer": "Feature attributions combine tree-ensemble importance with active sample feature magnitudes.",
                "base_rate_bias": None,
                "raw_forest_probability": None,
                "group_contributions": group_contributions,
                "top_feature_contributions": top_features,
            }

        if hasattr(estimator, "predict_proba"):
            base_p = float(estimator.predict_proba(X_vec_raw.reshape(1, -1))[0, 1])
            active_orig = [i for i in range(len(X_vec_raw)) if abs(float(X_vec_raw[i])) > 1e-12]
            active_orig.sort(key=lambda i: abs(float(X_vec_raw[i])), reverse=True)
            active_orig = active_orig[:64]
            top_features = []
            group_totals: dict[str, float] = defaultdict(float)
            if active_orig:
                batch = np.repeat(X_vec_raw.reshape(1, -1), len(active_orig), axis=0)
                for row_idx, orig_i in enumerate(active_orig):
                    batch[row_idx, orig_i] = 0.0
                perturbed_probs = estimator.predict_proba(batch)[:, 1]
                ablation_contribs: list[tuple[int, float]] = []
                for row_idx, orig_i in enumerate(active_orig):
                    c = float(base_p - float(perturbed_probs[row_idx]))
                    ablation_contribs.append((orig_i, c))
                    fname = feature_names[orig_i] if orig_i < len(feature_names) else f"f_{orig_i}"
                    group_totals[_feature_group(fname)] += c
                ablation_contribs.sort(key=lambda pair: abs(pair[1]), reverse=True)
                for orig_i, c in ablation_contribs[:top_k]:
                    fname = feature_names[orig_i] if orig_i < len(feature_names) else f"f_{orig_i}"
                    top_features.append(
                        {
                            "feature": fname,
                            "group": _feature_group(fname),
                            "value": round(float(X_vec_raw[orig_i]), 4),
                            "contribution": round(c, 5),
                            "direction": "towards_BUG" if c >= 0 else "towards_CLEAN",
                        }
                    )
            group_contributions = {
                k: round(v, 5)
                for k, v in sorted(group_totals.items(), key=lambda kv: abs(kv[1]), reverse=True)
            }
            return {
                "method": "feature_ablation_attribution",
                "disclaimer": "Local attributions measure predicted BUG probability delta when zeroing each active feature.",
                "base_rate_bias": None,
                "raw_forest_probability": round(base_p, 5),
                "group_contributions": group_contributions,
                "top_feature_contributions": top_features,
            }

        return {
            "method": "unavailable",
            "disclaimer": "Local path decomposition is only available for tree ensembles, boosted trees, or linear estimators.",
            "base_rate_bias": None,
            "raw_forest_probability": None,
            "top_feature_contributions": [],
            "group_contributions": {},
        }

    n_features = len(mapped_names)
    total_bias = 0.0
    total_contribs = np.zeros(n_features, dtype=np.float64)
    total_trees = 0

    for forest in forests:
        for tree_est in forest.estimators_:
            tree = tree_est.tree_
            node = 0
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
        for gname, idxs in mapped_gmap.items()
        if idxs
    }

    order = np.argsort(np.abs(contribs))[::-1][:top_k]
    top_features = []
    for idx in order:
        cval = float(contribs[idx])
        if abs(cval) < 1e-6:
            continue
        top_features.append(
            {
                "feature": mapped_names[idx],
                "feature_value": round(float(X_vec_raw[orig_indices[idx]]), 4),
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
