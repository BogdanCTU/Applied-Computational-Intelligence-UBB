"""Read-only diagnostic auditing utilities for CISE Project 2."""

from __future__ import annotations

from typing import Any

__all__ = [
    "analyze_near_twin_pairs",
    "audit_error_concentration",
    "audit_label_reliability",
    "audit_semantic_completeness",
    "audit_specialist_vs_generalist_dev",
    "run_v7_diagnostic_audit",
]


def __getattr__(name: str) -> Any:
    if name in __all__:
        from bug_detector.diagnostics import v7_audit

        return getattr(v7_audit, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

