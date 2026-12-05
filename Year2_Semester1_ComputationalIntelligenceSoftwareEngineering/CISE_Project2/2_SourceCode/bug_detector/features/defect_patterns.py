"""Order-aware defect pattern feature extractor (20 Roslyn semantic/structural pattern signals)."""

from __future__ import annotations

from typing import Any

from scipy import sparse

from bug_detector.features.base import BaseFeatureExtractor, ExtractionStats, extract_fixed_dense_matrix

DEFECT_PATTERN_COLUMNS = [
    "pat_direct_as_cast_deref",
    "pat_unchecked_as_local_deref",
    "pat_direct_nullable_call_deref",
    "pat_unchecked_nullable_local_deref",
    "pat_deref_before_null_check",
    "pat_deref_in_null_branch",
    "pat_null_guard_ratio",
    "pat_local_undisposed_disposable",
    "pat_inline_disposable_arg_no_using",
    "pat_disposable_disposal_ratio",
    "pat_off_by_one_loop_bound",
    "pat_empty_catch_block",
    "pat_throw_ex_clobber",
    "pat_async_blocking_wait",
    "pat_async_void_non_handler",
    "pat_unsafe_lock_target",
    "pat_duplicate_condition_operand",
    "pat_ignored_try_return",
    "pat_unchecked_explicit_cast",
    "pat_catch_without_throw_or_call",
]


class DefectPatternFeatureExtractor(BaseFeatureExtractor):
    """Extracts 20 order-aware Roslyn defect pattern features."""

    group_name = "defect_patterns"
    version = "1.0.0"

    def transform(self, records: list[dict[str, Any]]) -> tuple[sparse.csr_matrix, ExtractionStats]:
        return extract_fixed_dense_matrix(
            records,
            payload_key="defect_pattern_metrics",
            columns=DEFECT_PATTERN_COLUMNS,
            group_name=self.group_name,
            version=self.version,
        )

    def get_feature_names(self) -> list[str]:
        return list(DEFECT_PATTERN_COLUMNS)
