"""Improved C# bug classifiers combining Tree-Sitter AST features, TF-IDF, calibration, and ensembles."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import joblib
import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import ExtraTreesClassifier, HistGradientBoostingClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

from dataset.preprocessors.ast_features import CSharpASTFeatureTransformer
from utilities.io_utils import read_json, write_json


_CODE_TOKEN_PATTERN = (
    r"[A-Za-z_][A-Za-z0-9_]*|[0-9]+|==|!=|<=|>=|\?\.|\?\?|&&|\|\||->|"
    r"[{}()\[\];,.<>!?:=+\-*/%&|^~]"
)

IMPROVED_MODEL_VARIANTS = ("ast_hgb", "ast_rf", "hybrid_lr", "hybrid_ensemble")


def _scale_ast_block(x: np.ndarray) -> np.ndarray:
    return x * 0.25


class ImprovedBugClassifier:
    """CPU-executable C# classifier leveraging Tree-Sitter AST features + lexical TF-IDF."""

    def __init__(
        self,
        model_variant: str = "hybrid_ensemble",
        seed: int = 42,
    ) -> None:
        self.model_variant = model_variant.strip().lower()
        if self.model_variant not in IMPROVED_MODEL_VARIANTS:
            raise ValueError(
                f"Unsupported improved model variant '{model_variant}'. "
                f"Expected one of {IMPROVED_MODEL_VARIANTS}."
            )
        self.seed = int(seed)
        self.model_name = self.model_variant
        self.threshold: float = 0.50
        self.ast_extractor = CSharpASTFeatureTransformer()
        self.models: Dict[str, Any] = {}
        self.ensemble_weights: Dict[str, float] = {}

    def _build_ast_hgb(self) -> HistGradientBoostingClassifier:
        return HistGradientBoostingClassifier(
            max_depth=6,
            learning_rate=0.05,
            max_iter=250,
            min_samples_leaf=10,
            l2_regularization=1.0,
            class_weight="balanced",
            random_state=self.seed,
        )

    def _build_ast_rf(self, min_class_count: int) -> CalibratedClassifierCV:
        cv_folds = min(3, max(2, min_class_count))
        base = ExtraTreesClassifier(
            n_estimators=250,
            max_depth=18,
            min_samples_leaf=2,
            class_weight="balanced",
            random_state=self.seed,
            n_jobs=-1,
        )
        return CalibratedClassifierCV(estimator=base, cv=cv_folds, method="sigmoid")

    def _build_hybrid_lr(self, num_samples: int) -> Pipeline:
        word_min_df = 1 if num_samples < 30 else 2
        char_min_df = 1 if num_samples < 30 else 3
        features = FeatureUnion(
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
        clf = LogisticRegression(
            C=1.5,
            max_iter=1000,
            class_weight="balanced",
            solver="lbfgs",
            random_state=self.seed,
        )
        return Pipeline([("features", features), ("classifier", clf)])

    def fit(
        self,
        train_codes: Sequence[str],
        train_labels: Sequence[int],
        val_codes: Optional[Sequence[str]] = None,
        val_labels: Optional[Sequence[int]] = None,
    ) -> "ImprovedBugClassifier":
        """Fit AST-based or hybrid model on train split; tune ensemble weights strictly on val."""
        y = np.asarray(list(train_labels), dtype=int)
        if len(train_codes) == 0 or len(train_codes) != len(y):
            raise ValueError("train_codes and train_labels must be non-empty and equal length.")
        unique, counts = np.unique(y, return_counts=True)
        if len(unique) < 2:
            raise ValueError("Training data must contain both Clean (0) and Bugged (1) classes.")

        min_class_count = int(counts.min())
        codes_list = list(train_codes)

        if self.model_variant == "ast_hgb":
            X_ast = self.ast_extractor.transform(codes_list)
            hgb = self._build_ast_hgb()
            hgb.fit(X_ast, y)
            self.models = {"ast_hgb": hgb}
        elif self.model_variant == "ast_rf":
            X_ast = self.ast_extractor.transform(codes_list)
            rf = self._build_ast_rf(min_class_count)
            rf.fit(X_ast, y)
            self.models = {"ast_rf": rf}
        elif self.model_variant == "hybrid_lr":
            hlr = self._build_hybrid_lr(len(codes_list))
            hlr.fit(codes_list, y)
            self.models = {"hybrid_lr": hlr}
        else:
            X_ast = self.ast_extractor.transform(codes_list)
            hgb = self._build_ast_hgb().fit(X_ast, y)
            rf = self._build_ast_rf(min_class_count).fit(X_ast, y)
            hlr = self._build_hybrid_lr(len(codes_list)).fit(codes_list, y)
            self.models = {"hybrid_lr": hlr, "ast_hgb": hgb, "ast_rf": rf}
            self.ensemble_weights = {"hybrid_lr": 0.45, "ast_hgb": 0.35, "ast_rf": 0.20}

            if val_codes is not None and val_labels is not None and len(val_codes) > 0:
                from sklearn.metrics import average_precision_score

                y_val = np.asarray(list(val_labels), dtype=int)
                if len(np.unique(y_val)) >= 2:
                    X_val_ast = self.ast_extractor.transform(list(val_codes))
                    p_hlr = hlr.predict_proba(list(val_codes))[:, 1]
                    p_hgb = hgb.predict_proba(X_val_ast)[:, 1]
                    p_rf = rf.predict_proba(X_val_ast)[:, 1]
                    weight_grid: List[Tuple[float, float, float]] = [
                        (0.50, 0.35, 0.15),
                        (0.40, 0.40, 0.20),
                        (0.30, 0.50, 0.20),
                        (0.60, 0.25, 0.15),
                        (0.25, 0.45, 0.30),
                        (0.34, 0.33, 0.33),
                    ]
                    best_ap = -1.0
                    best_w = weight_grid[0]
                    for w1, w2, w3 in weight_grid:
                        p_blend = w1 * p_hlr + w2 * p_hgb + w3 * p_rf
                        ap = float(average_precision_score(y_val, p_blend))
                        if ap > best_ap:
                            best_ap = ap
                            best_w = (w1, w2, w3)
                    self.ensemble_weights = {
                        "hybrid_lr": best_w[0],
                        "ast_hgb": best_w[1],
                        "ast_rf": best_w[2],
                    }

        return self

    def predict_proba(self, codes: Sequence[str]) -> np.ndarray:
        """Return Bugged-class probabilities in [0.0, 1.0]."""
        if not self.models:
            raise RuntimeError("ImprovedBugClassifier has not been fitted or loaded.")
        if not codes:
            return np.zeros((0,), dtype=np.float64)

        codes_list = list(codes)
        if self.model_variant == "ast_hgb":
            X_ast = self.ast_extractor.transform(codes_list)
            return np.asarray(self.models["ast_hgb"].predict_proba(X_ast)[:, 1], dtype=np.float64)
        if self.model_variant == "ast_rf":
            X_ast = self.ast_extractor.transform(codes_list)
            return np.asarray(self.models["ast_rf"].predict_proba(X_ast)[:, 1], dtype=np.float64)
        if self.model_variant == "hybrid_lr":
            return np.asarray(
                self.models["hybrid_lr"].predict_proba(codes_list)[:, 1], dtype=np.float64
            )

        X_ast = self.ast_extractor.transform(codes_list)
        w = self.ensemble_weights or {"hybrid_lr": 0.45, "ast_hgb": 0.35, "ast_rf": 0.20}
        p_hlr = self.models["hybrid_lr"].predict_proba(codes_list)[:, 1]
        p_hgb = self.models["ast_hgb"].predict_proba(X_ast)[:, 1]
        p_rf = self.models["ast_rf"].predict_proba(X_ast)[:, 1]
        probs = w["hybrid_lr"] * p_hlr + w["ast_hgb"] * p_hgb + w["ast_rf"] * p_rf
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
                "seed": self.seed,
                "models": self.models,
                "ensemble_weights": self.ensemble_weights,
            },
            output_dir / "model.joblib",
        )
        cfg_payload: Dict[str, Any] = {
            "model_type": "improved_ml",
            "model_name": self.model_name,
            "model_variant": self.model_variant,
            "threshold": self.threshold,
            "seed": self.seed,
            "ensemble_weights": self.ensemble_weights,
        }
        if extra_metadata:
            cfg_payload["metadata"] = extra_metadata
        write_json(output_dir / "inference_config.json", cfg_payload)
        return output_dir

    @classmethod
    def load(cls, model_dir: Path) -> "ImprovedBugClassifier":
        """Load saved ImprovedBugClassifier from disk."""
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
        )
        instance.models = payload["models"]
        instance.ensemble_weights = payload.get("ensemble_weights", {})
        instance.threshold = float(cfg.get("threshold", 0.50))
        instance.model_name = str(cfg.get("model_name", instance.model_name))
        return instance
