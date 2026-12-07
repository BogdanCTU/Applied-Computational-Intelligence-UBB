"""Semantic and class-context feature extractor (26 Roslyn SemanticModel/CFG/NetAnalyzers signals)."""

from __future__ import annotations

from typing import Any

from scipy import sparse

from bug_detector.features.base import BaseFeatureExtractor, ExtractionStats, extract_fixed_dense_matrix

SEMANTIC_COLUMNS = [
    "sem_semantic_level_code",
    "sem_resolved_symbol_ratio",
    "sem_error_type_count",
    "sem_nullable_maybe_null_derefs",
    "sem_nullable_warning_count",
    "sem_cs8602_count",
    "sem_net_analyzer_reliability_count",
    "sem_ca2000_count",
    "sem_ca2213_count",
    "sem_ca2200_count",
    "sem_compiler_warning_count",
    "sem_cs4014_unawaited_count",
    "sem_cs0162_unreachable_count",
    "sem_cfg_block_count",
    "sem_cfg_unreachable_block_count",
    "sem_cfg_exception_region_count",
    "sem_disposable_semantic_allocs",
    "sem_disposable_semantic_undisposed",
    "sem_disposable_transferred_count",
    "sem_class_disposable_field_count",
    "sem_class_implements_idisposable",
    "sem_class_undisposed_field_count",
    "sem_class_field_reads",
    "sem_class_field_writes",
    "sem_internal_call_count",
    "sem_called_by_count",
]


class SemanticFeatureExtractor(BaseFeatureExtractor):
    """Extracts 26 Roslyn semantic, nullable flow, NetAnalyzers, and class-context features."""

    group_name = "semantic"
    version = "1.0.0"

    def transform(self, records: list[dict[str, Any]]) -> tuple[sparse.csr_matrix, ExtractionStats]:
        return extract_fixed_dense_matrix(
            records,
            payload_key="semantic_metrics",
            columns=SEMANTIC_COLUMNS,
            group_name=self.group_name,
            version=self.version,
        )

    def get_feature_names(self) -> list[str]:
        return list(SEMANTIC_COLUMNS)
