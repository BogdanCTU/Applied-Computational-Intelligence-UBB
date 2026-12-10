"""Improved C# bug classifiers combining AST, Roslyn semantic, structural sequence, and TF-IDF features."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import joblib
import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import ExtraTreesClassifier, HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

from dataset.preprocessors.ast_features import CSharpASTFeatureTransformer
from dataset.preprocessors.enhanced_ast_features import (
    ASTNodeSequenceTransformer,
    EnhancedCSharpASTTransformer,
)
from dataset.preprocessors.roslyn_context_features import (
    ContextAwareImputerScaler,
    RoslynContextFeatureTransformer,
)
from dataset.preprocessors.roslyn_features import RoslynSemanticFeatureTransformer
from utilities.io_utils import read_json, write_json


_CODE_TOKEN_PATTERN = (
    r"[A-Za-z_][A-Za-z0-9_]*|[0-9]+|==|!=|<=|>=|\?\.|\?\?|&&|\|\||->|"
    r"[{}()\[\];,.<>!?:=+\-*/%&|^~]"
)

IMPROVED_MODEL_VARIANTS = (
    "ast_hgb",
    "ast_rf",
    "ast_et",
    "hybrid_lr",
    "hybrid_ensemble",
    "pair_contrastive_lr",
)
SUPPORTED_FEATURE_PROFILES = (
    "baseline_ast",
    "enhanced_ast",
    "roslyn_semantic",
    "combined_all",
    "roslyn_project_context",
    "combined_context",
)
CONTEXT_FEATURE_PROFILES = ("roslyn_project_context", "combined_context")


def _scale_ast_block(x: np.ndarray) -> np.ndarray:
    return x * 0.25


def _scale_roslyn_block(x: np.ndarray) -> np.ndarray:
    return x * 0.35


def _extract_code_strings(X: Sequence[Any]) -> List[str]:
    """Top-level picklable adapter extracting code strings from str or context dicts."""
    out: List[str] = []
    for item in X:
        if isinstance(item, Mapping):
            out.append("" if item.get("code") is None else str(item.get("code")))
        else:
            out.append("" if item is None else str(item))
    return out


def _pack_context_inputs(
    codes: Sequence[str],
    contexts: Optional[Sequence[Optional[Mapping[str, Any]]]] = None,
) -> List[Any]:
    if contexts is None:
        return list(codes)
    packed: List[Dict[str, Any]] = []
    for i, c in enumerate(codes):
        ctx = dict(contexts[i]) if i < len(contexts) and contexts[i] is not None else {}
        ctx["code"] = c
        packed.append(ctx)
    return packed


class AllNanColumnGuard(BaseEstimator, TransformerMixin):
    """Fills columns that are 100% NaN in training with 0.0 while preserving partial NaNs for HGB."""

    def __init__(self) -> None:
        self.all_nan_mask_: Optional[np.ndarray] = None

    def fit(self, X: np.ndarray, y: object = None) -> "AllNanColumnGuard":
        arr = np.asarray(X, dtype=np.float64)
        self.all_nan_mask_ = ~np.any(np.isfinite(arr), axis=0)
        return self

    def transform(self, X: np.ndarray) -> np.ndarray:
        arr = np.array(X, dtype=np.float64, copy=True)
        if self.all_nan_mask_ is not None and np.any(self.all_nan_mask_):
            arr[:, self.all_nan_mask_] = 0.0
        return arr


class ImprovedBugClassifier:
    """CPU-executable C# classifier leveraging modular AST/Roslyn/lexical feature profiles."""

    def __init__(
        self,
        model_variant: str = "hybrid_ensemble",
        seed: int = 42,
        feature_profile: str = "baseline_ast",
    ) -> None:
        self.model_variant = model_variant.strip().lower()
        if self.model_variant not in IMPROVED_MODEL_VARIANTS:
            raise ValueError(
                f"Unsupported improved model variant '{model_variant}'. "
                f"Expected one of {IMPROVED_MODEL_VARIANTS}."
            )
        self.feature_profile = (feature_profile or "baseline_ast").strip().lower()
        if self.feature_profile not in SUPPORTED_FEATURE_PROFILES:
            raise ValueError(
                f"Unsupported feature_profile '{feature_profile}'. "
                f"Expected one of {SUPPORTED_FEATURE_PROFILES}."
            )
        self.seed = int(seed)
        self.model_name = self.model_variant
        self.threshold: float = 0.50
        self.models: Dict[str, Any] = {}
        self.ensemble_weights: Dict[str, float] = {}
        self.selected_c: float = 1.5
        self.tabular_extractor = self._build_tabular_extractor()

    def _build_tabular_extractor(self) -> Any:
        if self.feature_profile == "baseline_ast":
            return CSharpASTFeatureTransformer()
        if self.feature_profile == "enhanced_ast":
            return EnhancedCSharpASTTransformer()
        if self.feature_profile == "roslyn_semantic":
            return RoslynSemanticFeatureTransformer()
        if self.feature_profile == "roslyn_project_context":
            return RoslynContextFeatureTransformer()
        if self.feature_profile == "combined_context":
            return (EnhancedCSharpASTTransformer(), RoslynContextFeatureTransformer())
        return FeatureUnion(
            [
                ("enhanced_ast", EnhancedCSharpASTTransformer()),
                ("roslyn", RoslynSemanticFeatureTransformer()),
            ]
        )

    def _transform_tabular(self, inputs_list: Sequence[Any]) -> np.ndarray:
        if self.feature_profile == "roslyn_project_context":
            return RoslynContextFeatureTransformer().transform(list(inputs_list))
        codes_only = _extract_code_strings(inputs_list)
        if self.feature_profile == "combined_context":
            a = EnhancedCSharpASTTransformer().transform(codes_only)
            r = RoslynContextFeatureTransformer().transform(list(inputs_list))
            return np.hstack([a, r])
        return self.tabular_extractor.transform(codes_only)

    def _build_ast_hgb(
        self,
        max_depth: int = 5,
        learning_rate: float = 0.04,
        max_iter: int = 320,
        min_samples_leaf: int = 12,
        l2_regularization: float = 2.5,
    ) -> Pipeline:
        if self.feature_profile == "baseline_ast" and max_depth == 5 and max_iter == 320:
            hgb = HistGradientBoostingClassifier(
                max_depth=6,
                learning_rate=0.05,
                max_iter=250,
                min_samples_leaf=10,
                l2_regularization=1.0,
                class_weight="balanced",
                random_state=self.seed,
            )
        else:
            hgb = HistGradientBoostingClassifier(
                max_depth=int(max_depth),
                learning_rate=float(learning_rate),
                max_iter=int(max_iter),
                min_samples_leaf=int(min_samples_leaf),
                l2_regularization=float(l2_regularization),
                class_weight="balanced",
                random_state=self.seed,
            )
        return Pipeline([("all_nan_guard", AllNanColumnGuard()), ("hgb", hgb)])

    def _fit_best_ast_hgb(
        self,
        X_tab: np.ndarray,
        y: np.ndarray,
        train_repos: Optional[Sequence[str]] = None,
        inner_cv_splits: int = 3,
    ) -> Pipeline:
        """Fit HistGradientBoosting with repo-grouped inner CV tuning for accuracy/log-loss."""
        from sklearn.metrics import accuracy_score, log_loss

        candidates = [
            {"max_depth": 4, "learning_rate": 0.04, "max_iter": 300, "min_samples_leaf": 16, "l2_regularization": 3.0},
            {"max_depth": 5, "learning_rate": 0.03, "max_iter": 350, "min_samples_leaf": 12, "l2_regularization": 2.5},
            {"max_depth": 6, "learning_rate": 0.04, "max_iter": 300, "min_samples_leaf": 10, "l2_regularization": 1.5},
        ]
        if train_repos is not None and len(set(train_repos)) >= 3 and len(y) >= 30:
            groups = list(train_repos)
            sgkf = StratifiedGroupKFold(n_splits=min(int(inner_cv_splits), len(set(groups))))
            splits = [
                (tr, va)
                for tr, va in sgkf.split(X_tab, y, groups=groups)
                if len(np.unique(y[tr])) >= 2 and len(np.unique(y[va])) >= 2
            ]
            if len(splits) >= 2:
                best_score = (-1.0, float("-inf"))
                best_params = candidates[1]
                for params in candidates:
                    oof_p = np.zeros(len(y), dtype=np.float64)
                    seen = np.zeros(len(y), dtype=bool)
                    for tr_idx, va_idx in splits:
                        fold_m = self._build_ast_hgb(**params)
                        fold_m.fit(X_tab[tr_idx], y[tr_idx])
                        oof_p[va_idx] = fold_m.predict_proba(X_tab[va_idx])[:, 1]
                        seen[va_idx] = True
                    p_s = np.clip(oof_p[seen], 1e-6, 1.0 - 1e-6)
                    acc = float(accuracy_score(y[seen], (p_s >= 0.5).astype(int)))
                    nll = -float(log_loss(y[seen], p_s, labels=[0, 1]))
                    if (acc, nll) > best_score:
                        best_score = (acc, nll)
                        best_params = params
                final_m = self._build_ast_hgb(**best_params)
                final_m.fit(X_tab, y)
                return final_m

        final_m = self._build_ast_hgb()
        final_m.fit(X_tab, y)
        return final_m

    def _build_ast_rf(
        self,
        min_class_count: int,
        X_tab: Optional[np.ndarray] = None,
        y: Optional[np.ndarray] = None,
        train_repos: Optional[Sequence[str]] = None,
    ) -> CalibratedClassifierCV:
        cv_spec: Any = min(3, max(2, min_class_count))
        if (
            train_repos is not None
            and X_tab is not None
            and y is not None
            and len(set(train_repos)) >= 3
        ):
            sgkf = StratifiedGroupKFold(n_splits=min(3, len(set(train_repos))))
            splits = [
                (tr, va)
                for tr, va in sgkf.split(X_tab, y, groups=list(train_repos))
                if len(np.unique(y[tr])) >= 2 and len(np.unique(y[va])) >= 2
            ]
            if len(splits) >= 2:
                cv_spec = splits

        if self.feature_profile == "baseline_ast":
            base_rf = RandomForestClassifier(
                n_estimators=300,
                max_depth=18,
                min_samples_leaf=2,
                class_weight="balanced",
                random_state=self.seed,
                n_jobs=-1,
            )
        else:
            base_rf = RandomForestClassifier(
                n_estimators=500,
                max_depth=16,
                min_samples_leaf=3,
                max_features="sqrt",
                class_weight="balanced",
                random_state=self.seed,
                n_jobs=-1,
            )
        pipe_rf = Pipeline([("imputer", ContextAwareImputerScaler()), ("rf", base_rf)])
        return CalibratedClassifierCV(estimator=pipe_rf, cv=cv_spec, method="sigmoid")

    def _build_ast_et(
        self,
        min_class_count: int,
        X_tab: Optional[np.ndarray] = None,
        y: Optional[np.ndarray] = None,
        train_repos: Optional[Sequence[str]] = None,
    ) -> CalibratedClassifierCV:
        cv_spec: Any = min(3, max(2, min_class_count))
        if (
            train_repos is not None
            and X_tab is not None
            and y is not None
            and len(set(train_repos)) >= 3
        ):
            sgkf = StratifiedGroupKFold(n_splits=min(3, len(set(train_repos))))
            splits = [
                (tr, va)
                for tr, va in sgkf.split(X_tab, y, groups=list(train_repos))
                if len(np.unique(y[tr])) >= 2 and len(np.unique(y[va])) >= 2
            ]
            if len(splits) >= 2:
                cv_spec = splits

        base_et = ExtraTreesClassifier(
            n_estimators=500,
            max_depth=16,
            min_samples_leaf=3,
            max_features="sqrt",
            class_weight="balanced",
            random_state=self.seed,
            n_jobs=-1,
        )
        pipe_et = Pipeline([("imputer", ContextAwareImputerScaler()), ("et", base_et)])
        return CalibratedClassifierCV(estimator=pipe_et, cv=cv_spec, method="sigmoid")

    def _build_hybrid_lr(self, num_samples: int, c_value: float = 1.5) -> Pipeline:
        word_min_df = 1 if num_samples < 30 else 2
        char_min_df = 1 if num_samples < 30 else 3
        union_blocks: List[Tuple[str, Any]] = []

        if self.feature_profile == "baseline_ast":
            union_blocks.extend(
                [
                    (
                        "word_tfidf",
                        TfidfVectorizer(
                            token_pattern=_CODE_TOKEN_PATTERN,
                            lowercase=False,
                            ngram_range=(1, 2),
                            sublinear_tf=True,
                            max_features=35000,
                            min_df=word_min_df,
                        ),
                    ),
                    (
                        "char_tfidf",
                        TfidfVectorizer(
                            analyzer="char_wb",
                            lowercase=False,
                            ngram_range=(3, 5),
                            sublinear_tf=True,
                            max_features=35000,
                            min_df=char_min_df,
                        ),
                    ),
                    (
                        "ast_scaled",
                        Pipeline(
                            [
                                ("ast", CSharpASTFeatureTransformer()),
                                ("scaler", StandardScaler()),
                                ("weight", FunctionTransformer(_scale_ast_block)),
                            ]
                        ),
                    ),
                ]
            )
        elif self.feature_profile == "enhanced_ast":
            union_blocks.extend(
                [
                    (
                        "ast_seq_tfidf",
                        Pipeline(
                            [
                                ("seq", ASTNodeSequenceTransformer()),
                                (
                                    "tfidf",
                                    TfidfVectorizer(
                                        token_pattern=r"[A-Za-z_][A-Za-z0-9_]*",
                                        ngram_range=(1, 3),
                                        sublinear_tf=True,
                                        max_features=20000,
                                        min_df=word_min_df,
                                    ),
                                ),
                            ]
                        ),
                    ),
                    (
                        "word_tfidf",
                        TfidfVectorizer(
                            token_pattern=_CODE_TOKEN_PATTERN,
                            lowercase=False,
                            ngram_range=(1, 2),
                            sublinear_tf=True,
                            max_features=30000,
                            min_df=word_min_df,
                        ),
                    ),
                    (
                        "char_tfidf",
                        TfidfVectorizer(
                            analyzer="char_wb",
                            lowercase=False,
                            ngram_range=(3, 5),
                            sublinear_tf=True,
                            max_features=30000,
                            min_df=char_min_df,
                        ),
                    ),
                    (
                        "ast_scaled",
                        Pipeline(
                            [
                                ("ast", EnhancedCSharpASTTransformer()),
                                ("scaler", StandardScaler()),
                                ("weight", FunctionTransformer(_scale_ast_block)),
                            ]
                        ),
                    ),
                ]
            )
        elif self.feature_profile == "roslyn_semantic":
            union_blocks.extend(
                [
                    (
                        "ast_seq_tfidf",
                        Pipeline(
                            [
                                ("seq", ASTNodeSequenceTransformer()),
                                (
                                    "tfidf",
                                    TfidfVectorizer(
                                        token_pattern=r"[A-Za-z_][A-Za-z0-9_]*",
                                        ngram_range=(1, 3),
                                        sublinear_tf=True,
                                        max_features=20000,
                                        min_df=word_min_df,
                                    ),
                                ),
                            ]
                        ),
                    ),
                    (
                        "roslyn_scaled",
                        Pipeline(
                            [
                                ("roslyn", RoslynSemanticFeatureTransformer()),
                                ("scaler", StandardScaler()),
                                ("weight", FunctionTransformer(_scale_roslyn_block)),
                            ]
                        ),
                    ),
                ]
            )
        elif self.feature_profile == "roslyn_project_context":
            union_blocks.extend(
                [
                    (
                        "ast_seq_tfidf",
                        Pipeline(
                            [
                                ("codes", FunctionTransformer(_extract_code_strings)),
                                ("seq", ASTNodeSequenceTransformer()),
                                (
                                    "tfidf",
                                    TfidfVectorizer(
                                        token_pattern=r"[A-Za-z_][A-Za-z0-9_]*",
                                        ngram_range=(1, 3),
                                        sublinear_tf=True,
                                        max_features=20000,
                                        min_df=word_min_df,
                                    ),
                                ),
                            ]
                        ),
                    ),
                    (
                        "roslyn_ctx_scaled",
                        Pipeline(
                            [
                                ("roslyn_ctx", RoslynContextFeatureTransformer()),
                                ("scaler", ContextAwareImputerScaler()),
                                ("weight", FunctionTransformer(_scale_roslyn_block)),
                            ]
                        ),
                    ),
                ]
            )
        elif self.feature_profile == "combined_context":
            union_blocks.extend(
                [
                    (
                        "ast_seq_tfidf",
                        Pipeline(
                            [
                                ("codes", FunctionTransformer(_extract_code_strings)),
                                ("seq", ASTNodeSequenceTransformer()),
                                (
                                    "tfidf",
                                    TfidfVectorizer(
                                        token_pattern=r"[A-Za-z_][A-Za-z0-9_]*",
                                        ngram_range=(1, 3),
                                        sublinear_tf=True,
                                        max_features=25000,
                                        min_df=word_min_df,
                                    ),
                                ),
                            ]
                        ),
                    ),
                    (
                        "word_tfidf",
                        Pipeline(
                            [
                                ("codes", FunctionTransformer(_extract_code_strings)),
                                (
                                    "tfidf",
                                    TfidfVectorizer(
                                        token_pattern=_CODE_TOKEN_PATTERN,
                                        lowercase=False,
                                        ngram_range=(1, 2),
                                        sublinear_tf=True,
                                        max_features=25000,
                                        min_df=word_min_df,
                                    ),
                                ),
                            ]
                        ),
                    ),
                    (
                        "char_tfidf",
                        Pipeline(
                            [
                                ("codes", FunctionTransformer(_extract_code_strings)),
                                (
                                    "tfidf",
                                    TfidfVectorizer(
                                        analyzer="char_wb",
                                        lowercase=False,
                                        ngram_range=(3, 5),
                                        sublinear_tf=True,
                                        max_features=25000,
                                        min_df=char_min_df,
                                    ),
                                ),
                            ]
                        ),
                    ),
                    (
                        "ast_scaled",
                        Pipeline(
                            [
                                ("codes", FunctionTransformer(_extract_code_strings)),
                                ("ast", EnhancedCSharpASTTransformer()),
                                ("scaler", StandardScaler()),
                                ("weight", FunctionTransformer(_scale_ast_block)),
                            ]
                        ),
                    ),
                    (
                        "roslyn_ctx_scaled",
                        Pipeline(
                            [
                                ("roslyn_ctx", RoslynContextFeatureTransformer()),
                                ("scaler", ContextAwareImputerScaler()),
                                ("weight", FunctionTransformer(_scale_roslyn_block)),
                            ]
                        ),
                    ),
                ]
            )
        else:  # combined_all
            union_blocks.extend(
                [
                    (
                        "ast_seq_tfidf",
                        Pipeline(
                            [
                                ("seq", ASTNodeSequenceTransformer()),
                                (
                                    "tfidf",
                                    TfidfVectorizer(
                                        token_pattern=r"[A-Za-z_][A-Za-z0-9_]*",
                                        ngram_range=(1, 3),
                                        sublinear_tf=True,
                                        max_features=25000,
                                        min_df=word_min_df,
                                    ),
                                ),
                            ]
                        ),
                    ),
                    (
                        "word_tfidf",
                        TfidfVectorizer(
                            token_pattern=_CODE_TOKEN_PATTERN,
                            lowercase=False,
                            ngram_range=(1, 2),
                            sublinear_tf=True,
                            max_features=30000,
                            min_df=word_min_df,
                        ),
                    ),
                    (
                        "char_tfidf",
                        TfidfVectorizer(
                            analyzer="char_wb",
                            lowercase=False,
                            ngram_range=(3, 5),
                            sublinear_tf=True,
                            max_features=30000,
                            min_df=char_min_df,
                        ),
                    ),
                    (
                        "ast_scaled",
                        Pipeline(
                            [
                                ("ast", EnhancedCSharpASTTransformer()),
                                ("scaler", StandardScaler()),
                                ("weight", FunctionTransformer(_scale_ast_block)),
                            ]
                        ),
                    ),
                    (
                        "roslyn_scaled",
                        Pipeline(
                            [
                                ("roslyn", RoslynSemanticFeatureTransformer()),
                                ("scaler", StandardScaler()),
                                ("weight", FunctionTransformer(_scale_roslyn_block)),
                            ]
                        ),
                    ),
                ]
            )

        clf = LogisticRegression(
            C=float(c_value),
            max_iter=1200,
            class_weight="balanced",
            solver="lbfgs",
            random_state=self.seed,
        )
        return Pipeline([("features", FeatureUnion(union_blocks)), ("classifier", clf)])

    def _fit_best_hybrid_lr(
        self,
        inputs_list: List[Any],
        y: np.ndarray,
        val_inputs: Optional[Sequence[Any]],
        val_labels: Optional[Sequence[int]],
        train_repos: Optional[Sequence[str]] = None,
        inner_cv_splits: int = 3,
    ) -> Pipeline:
        """Fit hybrid LR, tuning C via repo-grouped train OOF CV optimizing accuracy/log-loss."""
        from sklearn.metrics import accuracy_score, log_loss

        if train_repos is not None and len(set(train_repos)) >= 3:
            groups = list(train_repos)
            sgkf = StratifiedGroupKFold(n_splits=min(int(inner_cv_splits), len(set(groups))))
            dummy_x = np.zeros(len(y), dtype=np.float64)
            splits = [
                (tr, va)
                for tr, va in sgkf.split(dummy_x, y, groups=groups)
                if len(np.unique(y[tr])) >= 2 and len(np.unique(y[va])) >= 2
            ]
            if len(splits) >= 2:
                # Fit FeatureUnion strictly inside each inner training fold to avoid
                # unsupervised TF-IDF / scaler statistics leaking across inner validation folds.
                fold_matrices: List[Tuple[Any, np.ndarray, Any, np.ndarray]] = []
                for tr_idx, va_idx in splits:
                    fold_union = self._build_hybrid_lr(len(tr_idx), c_value=1.0).named_steps["features"]
                    X_tr_fold = fold_union.fit_transform([inputs_list[i] for i in tr_idx], y[tr_idx])
                    X_va_fold = fold_union.transform([inputs_list[i] for i in va_idx])
                    fold_matrices.append((X_tr_fold, y[tr_idx], X_va_fold, va_idx))

                best_score = (-1.0, float("-inf"))
                best_c = 1.0
                for c_val in (0.1, 0.25, 0.5, 1.0, 2.0):
                    oof_p = np.zeros(len(y), dtype=np.float64)
                    seen = np.zeros(len(y), dtype=bool)
                    for X_tr_fold, y_tr_fold, X_va_fold, va_idx in fold_matrices:
                        clf_cv = LogisticRegression(
                            C=c_val,
                            max_iter=1200,
                            class_weight="balanced",
                            solver="lbfgs",
                            random_state=self.seed,
                        )
                        clf_cv.fit(X_tr_fold, y_tr_fold)
                        oof_p[va_idx] = clf_cv.predict_proba(X_va_fold)[:, 1]
                        seen[va_idx] = True
                    p_s = np.clip(oof_p[seen], 1e-6, 1.0 - 1e-6)
                    acc = float(accuracy_score(y[seen], (p_s >= 0.5).astype(int)))
                    nll = -float(log_loss(y[seen], p_s, labels=[0, 1]))
                    if (acc, nll) > best_score:
                        best_score = (acc, nll)
                        best_c = c_val

                final_pipe = self._build_hybrid_lr(len(inputs_list), c_value=best_c)
                final_pipe.fit(inputs_list, y)
                self.selected_c = float(best_c)
                return final_pipe

        if (
            self.feature_profile in {"combined_all", *CONTEXT_FEATURE_PROFILES}
            and val_inputs is not None
            and val_labels is not None
            and len(val_inputs) > 0
            and len(np.unique(list(val_labels))) >= 2
        ):
            proto = self._build_hybrid_lr(len(inputs_list), c_value=1.0)
            feat_union = proto.named_steps["features"]
            X_tr_mat = feat_union.fit_transform(inputs_list, y)
            X_va_mat = feat_union.transform(list(val_inputs))
            y_val = np.asarray(list(val_labels), dtype=int)

            best_score = (-1.0, float("-inf"))
            best_c = 1.0
            best_clf = None
            for c_val in (0.25, 0.5, 1.0, 2.0):
                clf = LogisticRegression(
                    C=c_val,
                    max_iter=1200,
                    class_weight="balanced",
                    solver="lbfgs",
                    random_state=self.seed,
                )
                clf.fit(X_tr_mat, y)
                p_v = np.clip(clf.predict_proba(X_va_mat)[:, 1], 1e-6, 1.0 - 1e-6)
                acc = float(accuracy_score(y_val, (p_v >= 0.5).astype(int)))
                nll = -float(log_loss(y_val, p_v, labels=[0, 1]))
                if (acc, nll) > best_score:
                    best_score = (acc, nll)
                    best_c = c_val
                    best_clf = clf
            self.selected_c = float(best_c)
            return Pipeline([("features", feat_union), ("classifier", best_clf)])

        self.selected_c = 1.5
        pipe = self._build_hybrid_lr(len(inputs_list), c_value=1.5)
        pipe.fit(inputs_list, y)
        return pipe

    def _fit_pair_contrastive_lr(
        self,
        X_tab: np.ndarray,
        y: np.ndarray,
        train_pair_ids: Optional[Sequence[str]],
        train_repos: Optional[Sequence[str]],
    ) -> Dict[str, Any]:
        """Fit linear weights from within-pair feature diffs with OOF Platt calibration."""
        scaler = ContextAwareImputerScaler()
        Z = scaler.fit_transform(X_tab)

        def _fit_diff_clf(Z_sub: np.ndarray, y_sub: np.ndarray, p_sub: Optional[List[str]]) -> LogisticRegression:
            if p_sub is not None:
                pair_map: Dict[str, Dict[int, int]] = {}
                for idx, (pid, lbl) in enumerate(zip(p_sub, y_sub)):
                    pair_map.setdefault(str(pid), {})[int(lbl)] = idx
                diffs: List[np.ndarray] = []
                diff_y: List[int] = []
                for idx_map in pair_map.values():
                    if 0 in idx_map and 1 in idx_map:
                        d_vec = Z_sub[idx_map[1]] - Z_sub[idx_map[0]]
                        diffs.append(d_vec)
                        diff_y.append(1)
                        diffs.append(-d_vec)
                        diff_y.append(0)
                if len(diffs) >= 8:
                    diff_clf = LogisticRegression(
                        C=0.25,
                        fit_intercept=False,
                        max_iter=1200,
                        random_state=self.seed,
                    )
                    diff_clf.fit(np.asarray(diffs, dtype=np.float64), np.asarray(diff_y, dtype=int))
                    return diff_clf
            fallback = LogisticRegression(
                C=0.5,
                max_iter=1200,
                class_weight="balanced",
                random_state=self.seed,
            )
            fallback.fit(Z_sub, y_sub)
            return fallback

        pair_list = [str(x) for x in train_pair_ids] if train_pair_ids is not None else None
        oof_raw = np.zeros(len(y), dtype=np.float64)
        oof_mask = np.zeros(len(y), dtype=bool)
        if train_repos is not None and len(set(train_repos)) >= 5:
            sgkf = StratifiedGroupKFold(n_splits=min(5, len(set(train_repos))))
            for tr_idx, va_idx in sgkf.split(Z, y, groups=list(train_repos)):
                if len(np.unique(y[tr_idx])) < 2:
                    continue
                fold_scaler = ContextAwareImputerScaler()
                Z_tr = fold_scaler.fit_transform(X_tab[tr_idx])
                Z_va = fold_scaler.transform(X_tab[va_idx])
                p_tr = [pair_list[i] for i in tr_idx] if pair_list is not None else None
                fold_clf = _fit_diff_clf(Z_tr, y[tr_idx], p_tr)
                oof_raw[va_idx] = fold_clf.decision_function(Z_va)
                oof_mask[va_idx] = True

        full_clf = _fit_diff_clf(Z, y, pair_list)
        if not oof_mask.any():
            oof_raw = full_clf.decision_function(Z)
            oof_mask[:] = True

        platt = LogisticRegression(C=1.0, max_iter=500, random_state=self.seed)
        platt.fit(oof_raw[oof_mask].reshape(-1, 1), y[oof_mask])
        self.selected_c = 0.25
        return {"scaler": scaler, "pair_clf": full_clf, "platt": platt}

    def fit(
        self,
        train_codes: Sequence[str],
        train_labels: Sequence[int],
        val_codes: Optional[Sequence[str]] = None,
        val_labels: Optional[Sequence[int]] = None,
        train_contexts: Optional[Sequence[Optional[Mapping[str, Any]]]] = None,
        val_contexts: Optional[Sequence[Optional[Mapping[str, Any]]]] = None,
        train_repos: Optional[Sequence[str]] = None,
        train_pair_ids: Optional[Sequence[str]] = None,
        precomputed_oof_weights: Optional[Dict[str, float]] = None,
        inner_cv_splits: int = 3,
    ) -> "ImprovedBugClassifier":
        """Fit AST/Roslyn/context/hybrid model strictly on train; repo-grouped internal CV when given."""
        y = np.asarray(list(train_labels), dtype=int)
        if len(train_codes) == 0 or len(train_codes) != len(y):
            raise ValueError("train_codes and train_labels must be non-empty and equal length.")
        unique, counts = np.unique(y, return_counts=True)
        if len(unique) < 2:
            raise ValueError("Training data must contain both Clean (0) and Bugged (1) classes.")

        min_class_count = int(counts.min())
        inputs_list = _pack_context_inputs(train_codes, train_contexts)
        val_inputs = _pack_context_inputs(val_codes, val_contexts) if val_codes is not None else None
        self.tabular_extractor = self._build_tabular_extractor()

        if self.model_variant == "ast_hgb":
            X_tab = self._transform_tabular(inputs_list)
            hgb = self._fit_best_ast_hgb(X_tab, y, train_repos=train_repos, inner_cv_splits=inner_cv_splits)
            self.models = {"ast_hgb": hgb}
        elif self.model_variant == "ast_rf":
            X_tab = self._transform_tabular(inputs_list)
            rf = self._build_ast_rf(min_class_count, X_tab=X_tab, y=y, train_repos=train_repos)
            rf.fit(X_tab, y)
            self.models = {"ast_rf": rf}
        elif self.model_variant == "ast_et":
            X_tab = self._transform_tabular(inputs_list)
            et = self._build_ast_et(min_class_count, X_tab=X_tab, y=y, train_repos=train_repos)
            et.fit(X_tab, y)
            self.models = {"ast_et": et}
        elif self.model_variant == "hybrid_lr":
            hlr = self._fit_best_hybrid_lr(
                inputs_list, y, val_inputs, val_labels, train_repos=train_repos, inner_cv_splits=inner_cv_splits
            )
            self.models = {"hybrid_lr": hlr}
        elif self.model_variant == "pair_contrastive_lr":
            X_tab = self._transform_tabular(inputs_list)
            self.models = {
                "pair_contrastive_lr": self._fit_pair_contrastive_lr(
                    X_tab, y, train_pair_ids=train_pair_ids, train_repos=train_repos
                )
            }
        else:
            from sklearn.metrics import accuracy_score, log_loss

            X_tab = self._transform_tabular(inputs_list)
            hgb = self._fit_best_ast_hgb(X_tab, y, train_repos=train_repos, inner_cv_splits=inner_cv_splits)
            rf = self._build_ast_rf(min_class_count, X_tab=X_tab, y=y, train_repos=train_repos).fit(X_tab, y)
            et = self._build_ast_et(min_class_count, X_tab=X_tab, y=y, train_repos=train_repos).fit(X_tab, y)
            hlr = self._fit_best_hybrid_lr(
                inputs_list, y, val_inputs, val_labels, train_repos=train_repos, inner_cv_splits=inner_cv_splits
            )
            self.models = {"hybrid_lr": hlr, "ast_hgb": hgb, "ast_rf": rf, "ast_et": et}
            self.ensemble_weights = {"hybrid_lr": 0.25, "ast_hgb": 0.15, "ast_rf": 0.20, "ast_et": 0.40}

            if precomputed_oof_weights is not None:
                self.ensemble_weights = {k: float(v) for k, v in precomputed_oof_weights.items()}
                return self

            weight_grid: List[Tuple[float, float, float, float]] = [
                (0.25, 0.15, 0.20, 0.40),
                (0.30, 0.10, 0.20, 0.40),
                (0.20, 0.15, 0.25, 0.40),
                (0.30, 0.00, 0.20, 0.50),
                (0.25, 0.20, 0.25, 0.30),
                (0.20, 0.25, 0.25, 0.30),
                (0.35, 0.15, 0.20, 0.30),
                (0.25, 0.25, 0.25, 0.25),
                (0.15, 0.20, 0.30, 0.35),
                (0.35, 0.20, 0.15, 0.30),
            ]
            # Prefer repo-grouped train OOF CV for ensemble weight tuning optimizing accuracy/log-loss
            tuned_via_oof = False
            if train_repos is not None and len(set(train_repos)) >= 3:
                sgkf = StratifiedGroupKFold(n_splits=min(int(inner_cv_splits), len(set(train_repos))))
                splits = [
                    (tr, va)
                    for tr, va in sgkf.split(X_tab, y, groups=list(train_repos))
                    if len(np.unique(y[tr])) >= 2 and len(np.unique(y[va])) >= 2
                ]
                if len(splits) >= 2:
                    oof_hlr = np.zeros(len(y), dtype=np.float64)
                    oof_hgb = np.zeros(len(y), dtype=np.float64)
                    oof_rf = np.zeros(len(y), dtype=np.float64)
                    oof_et = np.zeros(len(y), dtype=np.float64)
                    seen = np.zeros(len(y), dtype=bool)
                    for tr_idx, va_idx in splits:
                        tr_in = [inputs_list[i] for i in tr_idx]
                        va_in = [inputs_list[i] for i in va_idx]
                        f_hgb = self._build_ast_hgb().fit(X_tab[tr_idx], y[tr_idx])
                        tr_repos_sub = [train_repos[i] for i in tr_idx]
                        f_rf = self._build_ast_rf(
                            min_class_count, X_tab=X_tab[tr_idx], y=y[tr_idx], train_repos=tr_repos_sub
                        ).fit(X_tab[tr_idx], y[tr_idx])
                        f_et = self._build_ast_et(
                            min_class_count, X_tab=X_tab[tr_idx], y=y[tr_idx], train_repos=tr_repos_sub
                        ).fit(X_tab[tr_idx], y[tr_idx])
                        f_hlr = self._build_hybrid_lr(len(tr_in), c_value=self.selected_c).fit(tr_in, y[tr_idx])
                        oof_hlr[va_idx] = f_hlr.predict_proba(va_in)[:, 1]
                        oof_hgb[va_idx] = f_hgb.predict_proba(X_tab[va_idx])[:, 1]
                        oof_rf[va_idx] = f_rf.predict_proba(X_tab[va_idx])[:, 1]
                        oof_et[va_idx] = f_et.predict_proba(X_tab[va_idx])[:, 1]
                        seen[va_idx] = True
                    best_score = (-1.0, float("-inf"))
                    best_w = weight_grid[0]
                    for w1, w2, w3, w4 in weight_grid:
                        p_blend = np.clip(
                            w1 * oof_hlr[seen] + w2 * oof_hgb[seen] + w3 * oof_rf[seen] + w4 * oof_et[seen],
                            1e-6,
                            1.0 - 1e-6,
                        )
                        acc = float(accuracy_score(y[seen], (p_blend >= 0.5).astype(int)))
                        nll = -float(log_loss(y[seen], p_blend, labels=[0, 1]))
                        if (acc, nll) > best_score:
                            best_score = (acc, nll)
                            best_w = (w1, w2, w3, w4)
                    self.ensemble_weights = {
                        "hybrid_lr": best_w[0],
                        "ast_hgb": best_w[1],
                        "ast_rf": best_w[2],
                        "ast_et": best_w[3],
                    }
                    tuned_via_oof = True

            if (
                not tuned_via_oof
                and val_inputs is not None
                and val_labels is not None
                and len(val_inputs) > 0
            ):
                y_val = np.asarray(list(val_labels), dtype=int)
                if len(np.unique(y_val)) >= 2:
                    X_val_tab = self._transform_tabular(list(val_inputs))
                    p_hlr = hlr.predict_proba(list(val_inputs))[:, 1]
                    p_hgb = hgb.predict_proba(X_val_tab)[:, 1]
                    p_rf = rf.predict_proba(X_val_tab)[:, 1]
                    p_et = et.predict_proba(X_val_tab)[:, 1]
                    best_score = (-1.0, float("-inf"))
                    best_w = weight_grid[0]
                    for w1, w2, w3, w4 in weight_grid:
                        p_blend = np.clip(
                            w1 * p_hlr + w2 * p_hgb + w3 * p_rf + w4 * p_et,
                            1e-6,
                            1.0 - 1e-6,
                        )
                        acc = float(accuracy_score(y_val, (p_blend >= 0.5).astype(int)))
                        nll = -float(log_loss(y_val, p_blend, labels=[0, 1]))
                        if (acc, nll) > best_score:
                            best_score = (acc, nll)
                            best_w = (w1, w2, w3, w4)
                    self.ensemble_weights = {
                        "hybrid_lr": best_w[0],
                        "ast_hgb": best_w[1],
                        "ast_rf": best_w[2],
                        "ast_et": best_w[3],
                    }

        return self

    def predict_proba(
        self,
        codes: Sequence[str],
        contexts: Optional[Sequence[Optional[Mapping[str, Any]]]] = None,
    ) -> np.ndarray:
        """Return Bugged-class probabilities in [0.0, 1.0]."""
        if not self.models:
            raise RuntimeError("ImprovedBugClassifier has not been fitted or loaded.")
        if not codes:
            return np.zeros((0,), dtype=np.float64)

        inputs_list = _pack_context_inputs(codes, contexts)
        if self.model_variant == "ast_hgb":
            X_tab = self._transform_tabular(inputs_list)
            return np.asarray(self.models["ast_hgb"].predict_proba(X_tab)[:, 1], dtype=np.float64)
        if self.model_variant == "ast_rf":
            X_tab = self._transform_tabular(inputs_list)
            return np.asarray(self.models["ast_rf"].predict_proba(X_tab)[:, 1], dtype=np.float64)
        if self.model_variant == "ast_et":
            X_tab = self._transform_tabular(inputs_list)
            return np.asarray(self.models["ast_et"].predict_proba(X_tab)[:, 1], dtype=np.float64)
        if self.model_variant == "hybrid_lr":
            return np.asarray(
                self.models["hybrid_lr"].predict_proba(inputs_list)[:, 1], dtype=np.float64
            )
        if self.model_variant == "pair_contrastive_lr":
            X_tab = self._transform_tabular(inputs_list)
            bundle = self.models["pair_contrastive_lr"]
            Z = bundle["scaler"].transform(X_tab)
            raw_scores = bundle["pair_clf"].decision_function(Z)
            probs = bundle["platt"].predict_proba(raw_scores.reshape(-1, 1))[:, 1]
            return np.clip(np.asarray(probs, dtype=np.float64), 0.0, 1.0)

        X_tab = self._transform_tabular(inputs_list)
        w = self.ensemble_weights or {"hybrid_lr": 0.20, "ast_hgb": 0.40, "ast_rf": 0.25, "ast_et": 0.15}
        p_hlr = self.models["hybrid_lr"].predict_proba(inputs_list)[:, 1]
        p_hgb = self.models["ast_hgb"].predict_proba(X_tab)[:, 1]
        p_rf = self.models["ast_rf"].predict_proba(X_tab)[:, 1]
        probs = w.get("hybrid_lr", 0.0) * p_hlr + w.get("ast_hgb", 0.0) * p_hgb + w.get("ast_rf", 0.0) * p_rf
        if "ast_et" in self.models and w.get("ast_et", 0.0) > 0.0:
            p_et = self.models["ast_et"].predict_proba(X_tab)[:, 1]
            probs = probs + w["ast_et"] * p_et
        return np.clip(np.asarray(probs, dtype=np.float64), 0.0, 1.0)

    def save(
        self,
        output_dir: Path,
        threshold: float = 0.50,
        extra_metadata: Dict[str, Any] | None = None,
    ) -> Path:
        """Persist trained improved ML artifacts and standardized inference_config.json."""
        if not self.models:
            raise RuntimeError("Cannot save an unfitted ImprovedBugClassifier.")
        output_dir.mkdir(parents=True, exist_ok=True)
        self.threshold = float(threshold)
        joblib.dump(
            {
                "model_variant": self.model_variant,
                "feature_profile": self.feature_profile,
                "seed": self.seed,
                "selected_c": self.selected_c,
                "models": self.models,
                "ensemble_weights": self.ensemble_weights,
            },
            output_dir / "model.joblib",
        )
        cfg_payload: Dict[str, Any] = {
            "model_type": "improved_ml",
            "model_name": self.model_name,
            "model_variant": self.model_variant,
            "feature_profile": self.feature_profile,
            "threshold": self.threshold,
            "seed": self.seed,
            "selected_c": self.selected_c,
            "ensemble_weights": self.ensemble_weights,
        }
        if extra_metadata:
            cfg_payload["metadata"] = extra_metadata
        write_json(output_dir / "inference_config.json", cfg_payload)
        return output_dir

    @classmethod
    def load(cls, model_dir: Path) -> "ImprovedBugClassifier":
        """Load saved ImprovedBugClassifier from disk (backwards-compatible with v2 artifacts)."""
        cfg_path = model_dir / "inference_config.json"
        model_path = model_dir / "model.joblib"
        if not cfg_path.exists() or not model_path.exists():
            raise FileNotFoundError(
                f"Improved model artifacts missing in {model_dir} (expected model.joblib and inference_config.json)."
            )
        cfg = read_json(cfg_path)
        payload = joblib.load(model_path)
        instance = cls(
            model_variant=str(cfg.get("model_variant", payload.get("model_variant", "hybrid_ensemble"))),
            seed=int(cfg.get("seed", payload.get("seed", 42))),
            feature_profile=str(cfg.get("feature_profile", payload.get("feature_profile", "baseline_ast"))),
        )
        instance.models = payload["models"]
        instance.ensemble_weights = payload.get("ensemble_weights", {})
        instance.selected_c = float(cfg.get("selected_c", payload.get("selected_c", 1.5)))
        instance.threshold = float(cfg.get("threshold", 0.50))
        instance.model_name = str(cfg.get("model_name", instance.model_name))
        return instance
