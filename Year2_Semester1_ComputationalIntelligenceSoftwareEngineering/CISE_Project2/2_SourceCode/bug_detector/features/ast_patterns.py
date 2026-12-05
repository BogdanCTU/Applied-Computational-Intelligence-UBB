"""AST parent-child pattern TF-IDF feature extractor (train-only fit)."""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy import sparse
from sklearn.feature_extraction.text import TfidfVectorizer

from bug_detector.features.base import BaseFeatureExtractor, ExtractionStats
from bug_detector.features.lexical import _identity_preprocessor, _identity_tokenizer


class AstPatternFeatureExtractor(BaseFeatureExtractor):
    """Extracts training-fitted TF-IDF frequencies over Roslyn AST parent->child syntax pairs."""

    group_name = "ast_patterns"
    version = "1.0.0"

    def __init__(self, max_features: int = 150, min_df: int = 2) -> None:
        self.max_features = max_features
        self.min_df = min_df
        self._vectorizer: TfidfVectorizer | None = None
        self._feature_names: list[str] = []

    def fit(self, records: list[dict[str, Any]]) -> "AstPatternFeatureExtractor":
        docs = [list(rec.get("ast_patterns") or []) for rec in records]
        effective_min_df = min(self.min_df, max(1, len(records)))
        if any(docs):
            self._vectorizer = TfidfVectorizer(
                tokenizer=_identity_tokenizer,
                preprocessor=_identity_preprocessor,
                token_pattern=None,
                lowercase=False,
                ngram_range=(1, 1),
                max_features=self.max_features,
                min_df=effective_min_df,
                sublinear_tf=True,
                dtype=np.float64,
            )
            try:
                self._vectorizer.fit(docs)
                self._feature_names = [f"ast_pat_tfidf::{t}" for t in self._vectorizer.get_feature_names_out()]
            except ValueError:
                self._vectorizer = None
                self._feature_names = []
        else:
            self._vectorizer = None
            self._feature_names = []
        return self

    def transform(self, records: list[dict[str, Any]]) -> tuple[sparse.csr_matrix, ExtractionStats]:
        n = len(records)
        failed = sum(1 for rec in records if rec.get("extraction_failed"))
        missing_sem = sum(1 for rec in records if not rec.get("semantic_model_available", False))
        if self._vectorizer is None:
            mat = sparse.csr_matrix((n, 0), dtype=np.float64)
            return mat, ExtractionStats(
                group_name=self.group_name,
                extractor_version=self.version,
                total_items=n,
                failed_items=failed,
                missing_semantic_items=missing_sem,
            )
        docs = [list(rec.get("ast_patterns") or []) for rec in records]
        mat = self._vectorizer.transform(docs).tocsr()
        return mat, ExtractionStats(
            group_name=self.group_name,
            extractor_version=self.version,
            total_items=n,
            failed_items=failed,
            missing_semantic_items=missing_sem,
        )

    def get_feature_names(self) -> list[str]:
        return list(self._feature_names)
