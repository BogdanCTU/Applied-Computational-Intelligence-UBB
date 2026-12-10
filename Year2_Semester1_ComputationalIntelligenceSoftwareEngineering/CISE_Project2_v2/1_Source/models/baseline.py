"""Traditional ML baseline classifiers (TF-IDF + Logistic Regression / Linear SVM)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Sequence

import joblib
import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

from application.config import BaselineConfig
from utilities.io_utils import read_json, write_json


_CODE_TOKEN_PATTERN = (
    r"[A-Za-z_][A-Za-z0-9_]*|[0-9]+|==|!=|<=|>=|\?\.|\?\?|&&|\|\||->|"
    r"[{}()\[\];,.<>!?:=+\-*/%&|^~]"
)


class BaselineBugClassifier:
    """CPU-executable TF-IDF + linear model classifier for C# bug detection."""

    def __init__(
        self,
        model_variant: str = "logistic_regression",
        config: BaselineConfig | None = None,
    ) -> None:
        self.model_variant = model_variant.strip().lower()
        if self.model_variant not in {"logistic_regression", "linear_svm"}:
            raise ValueError(
                f"Unsupported baseline variant '{model_variant}'. "
                "Expected 'logistic_regression' or 'linear_svm'."
            )
        self.config = config or BaselineConfig()
        self.pipeline: Pipeline | None = None
        self.threshold: float = 0.50
        self.model_name: str = f"baseline_{self.model_variant}"

    def _build_pipeline(
        self,
        num_samples: int,
        min_class_count: int,
        cv_spec: Any = None,
    ) -> Pipeline:
        word_min_df = 1 if num_samples < 30 else self.config.word_min_df
        char_min_df = 1 if num_samples < 30 else self.config.char_min_df

        features = FeatureUnion(
            [
                (
                    "word_tfidf",
                    TfidfVectorizer(
                        token_pattern=_CODE_TOKEN_PATTERN,
                        lowercase=False,
                        ngram_range=(1, 2),
                        sublinear_tf=True,
                        max_features=self.config.word_max_features,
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
                        max_features=self.config.char_max_features,
                        min_df=char_min_df,
                    ),
                ),
            ]
        )

        if self.model_variant == "logistic_regression":
            clf = LogisticRegression(
                C=self.config.logreg_c,
                max_iter=self.config.logreg_max_iter,
                solver="lbfgs",
                random_state=self.config.seed,
            )
        else:
            cv_folds = cv_spec if cv_spec is not None else min(3, max(2, min_class_count))
            base_svm = LinearSVC(
                C=self.config.svm_c,
                max_iter=self.config.svm_max_iter,
                random_state=self.config.seed,
            )
            clf = CalibratedClassifierCV(
                estimator=base_svm,
                cv=cv_folds,
                method="sigmoid",
            )

        return Pipeline([("features", features), ("classifier", clf)])

    def fit(
        self,
        codes: Sequence[str],
        labels: Sequence[int],
        groups: Sequence[str] | None = None,
    ) -> "BaselineBugClassifier":
        """Train TF-IDF + linear classifier on C# source snippets."""
        y = np.asarray(list(labels), dtype=int)
        if len(codes) == 0 or len(codes) != len(y):
            raise ValueError("Training codes and labels must be non-empty and equal length.")
        unique, counts = np.unique(y, return_counts=True)
        if len(unique) < 2:
            raise ValueError("Training data must include both Clean (0) and Bugged (1) labels.")

        min_class_count = int(counts.min())
        rng = np.random.default_rng(self.config.seed)
        perm = rng.permutation(len(y))
        codes_shuffled = [list(codes)[i] for i in perm]
        y_shuffled = y[perm]

        cv_spec: Any = None
        if self.model_variant == "linear_svm" and groups is not None and len(groups) == len(y):
            g_arr = np.asarray([str(groups[i]).strip().lower() for i in perm], dtype=object)
            n_unique_groups = len({g for g in g_arr if g})
            if n_unique_groups >= 3:
                sgkf = StratifiedGroupKFold(n_splits=min(3, n_unique_groups))
                splits = [
                    (tr, va)
                    for tr, va in sgkf.split(codes_shuffled, y_shuffled, groups=g_arr)
                    if len(np.unique(y_shuffled[tr])) >= 2 and len(np.unique(y_shuffled[va])) >= 2
                ]
                if len(splits) >= 2:
                    cv_spec = splits

        self.pipeline = self._build_pipeline(
            len(codes_shuffled),
            min_class_count=min_class_count,
            cv_spec=cv_spec,
        )
        self.pipeline.fit(codes_shuffled, y_shuffled)
        return self

    def predict_proba(self, codes: Sequence[str]) -> np.ndarray:
        """Return Bugged-class (label=1) probability array in [0.0, 1.0]."""
        if self.pipeline is None:
            raise RuntimeError("BaselineBugClassifier has not been fitted or loaded.")
        if not codes:
            return np.zeros((0,), dtype=np.float64)
        probs = self.pipeline.predict_proba(list(codes))
        return np.asarray(probs[:, 1], dtype=np.float64)

    def save(
        self,
        output_dir: Path,
        threshold: float = 0.50,
        extra_metadata: Dict[str, Any] | None = None,
    ) -> Path:
        """Persist trained scikit-learn pipeline and standardized inference_config.json."""
        if self.pipeline is None:
            raise RuntimeError("Cannot save an unfitted BaselineBugClassifier.")
        output_dir.mkdir(parents=True, exist_ok=True)
        self.threshold = float(threshold)
        joblib.dump(self.pipeline, output_dir / "model.joblib")

        cfg_payload: Dict[str, Any] = {
            "model_type": "baseline",
            "model_name": self.model_name,
            "model_variant": self.model_variant,
            "threshold": self.threshold,
            "config": {
                "word_max_features": self.config.word_max_features,
                "char_max_features": self.config.char_max_features,
                "seed": self.config.seed,
            },
        }
        if extra_metadata:
            cfg_payload["metadata"] = extra_metadata
        write_json(output_dir / "inference_config.json", cfg_payload)
        return output_dir

    @classmethod
    def load(cls, model_dir: Path) -> "BaselineBugClassifier":
        """Load saved baseline classifier and configuration from disk."""
        cfg_path = model_dir / "inference_config.json"
        model_path = model_dir / "model.joblib"
        if not cfg_path.exists() or not model_path.exists():
            raise FileNotFoundError(
                f"Baseline model artifacts missing in {model_dir} (expected model.joblib and inference_config.json)."
            )
        cfg = read_json(cfg_path)
        instance = cls(model_variant=cfg.get("model_variant", "logistic_regression"))
        instance.pipeline = joblib.load(model_path)
        instance.threshold = float(cfg.get("threshold", 0.50))
        instance.model_name = str(cfg.get("model_name", instance.model_name))
        return instance
