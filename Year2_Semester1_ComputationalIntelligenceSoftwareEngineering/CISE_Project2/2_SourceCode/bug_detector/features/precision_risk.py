"""Precision-oriented C# structural, resource-lifecycle, and null-safety risk feature extractor."""

from __future__ import annotations

import re
from typing import Any

import numpy as np
from scipy import sparse

from bug_detector.features.base import BaseFeatureExtractor, ExtractionStats

PRECISION_RISK_COLUMNS = [
    "pr_has_disposable_alloc",
    "pr_undisposed_alloc_ratio",
    "pr_using_coverage_ratio",
    "pr_safe_disposal_coverage_ratio",
    "pr_unwrapped_disposable_gap",
    "pr_disposal_vs_using_ast_gap",
    "pr_has_undisposed_leak_signal",
    "pr_disposable_per_loc",
    "pr_unchecked_param_deref_ratio",
    "pr_checked_param_null_ratio",
    "pr_unchecked_nullable_local_ratio",
    "pr_nullable_deref_risk_sum",
    "pr_nullable_deref_per_loc",
    "pr_null_safety_ratio",
    "pr_null_guard_minus_risk_per_loc",
    "pr_has_nullable_deref_signal",
    "pr_nullable_param_unchecked_deref_count",
    "pr_awaited_nullable_call_unchecked_deref_count",
    "pr_exception_protection_density",
    "pr_guard_return_density",
    "pr_total_structural_risk_signals",
    "pr_structural_risk_density",
    "pr_branch_to_guard_ratio",
    "pr_complexity_per_loc",
    "pr_is_trivial_short_method",
    "pr_unresolved_symbol_adjusted_risk",
]

_COMMENT_RE = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)
_STRING_RE = re.compile(r'"(?:\\.|[^"\\])*"')
_NULLABLE_PARAM_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_<>,\[\]\s]*\?\s+([A-Za-z_][A-Za-z0-9_]*)\b|([A-Za-z_][A-Za-z0-9_]*)\s*=\s*null\b")
_AWAITED_NULLABLE_ASSIGN_RE = re.compile(
    r"(?:var|[A-Za-z_][A-Za-z0-9_<>\[\]?]*)\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*await\b[^;\n]*?"
    r"\.(?:FirstOrDefaultAsync|SingleOrDefaultAsync|LastOrDefaultAsync|FindAsync|ReadLineAsync)\s*\("
)


def _strip_comments_and_strings(src: str) -> str:
    return _STRING_RE.sub('""', _COMMENT_RE.sub("", src or ""))


def _count_nullable_param_and_awaited_derefs(source_code: str) -> tuple[float, float]:
    clean = _strip_comments_and_strings(source_code)
    if not clean:
        return 0.0, 0.0
    m_body = re.search(r"(\{|=>)", clean)
    header = clean[: m_body.start()] if m_body else ""
    body = clean[m_body.start() :] if m_body else clean

    nullable_params: set[str] = set()
    p_start = header.find("(")
    p_end = header.rfind(")")
    if 0 <= p_start < p_end:
        param_str = header[p_start + 1 : p_end]
        for m in _NULLABLE_PARAM_RE.finditer(param_str):
            pname = m.group(1) or m.group(2)
            if pname:
                nullable_params.add(pname)

    def _is_unguarded_deref(var_name: str) -> bool:
        dm = re.search(rf"\b{re.escape(var_name)}\s*(?:\.|\[)", body)
        if not dm:
            return False
        prefix = body[: dm.start()]
        guarded = re.search(
            rf"(?:\b{re.escape(var_name)}\s*(?:==|!=|\bis\s+(?:not\s+)?)\s*null\b|"
            rf"\bnull\s*(?:==|!=)\s*{re.escape(var_name)}\b|"
            rf"\b{re.escape(var_name)}\s*(?:\?\.|\?\[|\?\?)|"
            rf"(?:ThrowIfNull|IsNullOrEmpty|IsNullOrWhiteSpace)\s*\(\s*{re.escape(var_name)}\b|"
            rf"\b{re.escape(var_name)}\.HasValue\b)",
            prefix,
        )
        return guarded is None

    unck_nullable_param = sum(1 for p in nullable_params if _is_unguarded_deref(p))

    awaited_vars = {m.group(1) for m in _AWAITED_NULLABLE_ASSIGN_RE.finditer(body)}
    unck_awaited = sum(1 for v in awaited_vars if _is_unguarded_deref(v))
    return float(unck_nullable_param), float(unck_awaited)


class PrecisionRiskFeatureExtractor(BaseFeatureExtractor):
    """Extracts 26 ratio, interaction, and precision-oriented C# defect risk features."""

    group_name = "precision_risk"
    version = "1.0.0"

    def transform(self, records: list[dict[str, Any]]) -> tuple[sparse.csr_matrix, ExtractionStats]:
        rows: list[list[float]] = []
        failed = 0
        for rec in records:
            if rec.get("extraction_failed"):
                failed += 1
            ast = rec.get("ast_metrics") or {}
            cfg = rec.get("cfg_metrics") or {}
            dfg = rec.get("dfg_metrics") or {}
            st = rec.get("structural_metrics") or {}
            pat = rec.get("defect_pattern_metrics") or {}
            sem = rec.get("semantic_metrics") or {}
            src = str(rec.get("source_code") or "")

            lloc = max(1.0, float(st.get("struct_logical_loc", 1.0)))
            params = float(st.get("struct_parameter_count", 0.0))
            cc = float(st.get("struct_cyclomatic_complexity", 1.0))

            d_alloc = float(dfg.get("dfg_disposable_allocations", 0.0))
            s_alloc = float(sem.get("sem_disposable_semantic_allocs", 0.0))
            tot_alloc = max(d_alloc, s_alloc)
            d_using = float(dfg.get("dfg_using_wrapped_allocations", 0.0))
            d_disp = float(dfg.get("dfg_explicit_dispose_calls", 0.0))
            d_undisp = float(dfg.get("dfg_undisposed_resource_allocations", 0.0))
            s_undisp = float(sem.get("sem_disposable_semantic_undisposed", 0.0))
            s_trans = float(sem.get("sem_disposable_transferred_count", 0.0))
            ast_using = float(ast.get("ast_using_stmt_count", 0.0))
            pat_undisp = float(pat.get("pat_local_undisposed_disposable", 0.0))
            ca2000 = float(sem.get("sem_ca2000_count", 0.0))

            has_disp = 1.0 if tot_alloc > 0 else 0.0
            undisp_ratio = (d_undisp + s_undisp + pat_undisp) / max(1.0, tot_alloc * 3.0) if tot_alloc > 0 else 0.0
            using_cov = min(1.0, (d_using + ast_using) / tot_alloc) if tot_alloc > 0 else 0.0
            safe_disp_cov = min(1.0, (d_using + d_disp + s_trans) / tot_alloc) if tot_alloc > 0 else 0.0
            unwrapped_gap = max(0.0, tot_alloc - d_using - d_disp - s_trans)
            disp_ast_gap = max(0.0, tot_alloc - ast_using - d_disp)
            leak_flag = 1.0 if (pat_undisp > 0 or d_undisp > 0 or s_undisp > 0 or ca2000 > 0) else 0.0
            disp_per_loc = tot_alloc / lloc

            unck_param = float(dfg.get("dfg_unchecked_param_deref_count", 0.0))
            chk_param = float(dfg.get("dfg_checked_param_null_count", 0.0))
            unck_null_var = float(dfg.get("dfg_unchecked_nullable_var_deref_count", 0.0))
            null_assigned = float(dfg.get("dfg_nullable_assigned_var_count", 0.0))
            pat_unck_null = float(pat.get("pat_unchecked_nullable_local_deref", 0.0))
            pat_as = float(pat.get("pat_direct_as_cast_deref", 0.0)) + float(pat.get("pat_unchecked_as_local_deref", 0.0))
            pat_dir_null = float(pat.get("pat_direct_nullable_call_deref", 0.0))
            pat_deref_pre = float(pat.get("pat_deref_before_null_check", 0.0))
            pat_deref_in_null = float(pat.get("pat_deref_in_null_branch", 0.0))
            cs8602 = float(sem.get("sem_cs8602_count", 0.0))
            maybe_null = float(sem.get("sem_nullable_maybe_null_derefs", 0.0))
            null_checks = (
                float(ast.get("ast_null_check_count", 0.0))
                + float(ast.get("ast_conditional_access_count", 0.0))
                + float(ast.get("ast_null_coalescing_count", 0.0))
            )

            unck_param_null_hdr, unck_awaited_null = _count_nullable_param_and_awaited_derefs(src)

            unck_param_ratio = unck_param / max(1.0, params) if params > 0 else 0.0
            chk_param_ratio = chk_param / max(1.0, params) if params > 0 else 0.0
            unck_null_var_ratio = unck_null_var / max(1.0, null_assigned) if null_assigned > 0 else 0.0
            null_risk_sum = (
                unck_null_var
                + pat_unck_null
                + pat_as
                + pat_dir_null
                + pat_deref_pre
                + pat_deref_in_null
                + cs8602
                + maybe_null
                + unck_param_null_hdr
                + unck_awaited_null
            )
            null_risk_per_loc = null_risk_sum / lloc
            null_safety_ratio = null_checks / max(1.0, null_checks + null_risk_sum + unck_param)
            null_guard_diff_loc = (null_checks - null_risk_sum) / lloc
            null_flag = 1.0 if null_risk_sum > 0 else 0.0

            exc_prot_density = (
                float(cfg.get("cfg_try_count", 0.0))
                + float(ast.get("ast_finally_clause_count", 0.0))
                + ast_using
            ) / lloc
            guard_ret_density = float(cfg.get("cfg_early_return_count", 0.0)) / max(
                1.0, float(cfg.get("cfg_branch_nodes", 0.0)) + 1.0
            )
            other_struct_risk = (
                float(pat.get("pat_off_by_one_loop_bound", 0.0))
                + float(pat.get("pat_async_blocking_wait", 0.0))
                + float(pat.get("pat_async_void_non_handler", 0.0))
                + float(pat.get("pat_unsafe_lock_target", 0.0))
                + float(pat.get("pat_throw_ex_clobber", 0.0))
                + float(pat.get("pat_empty_catch_block", 0.0))
            )
            tot_risk = pat_undisp + d_undisp + s_undisp + ca2000 + null_risk_sum + other_struct_risk
            risk_density = tot_risk / lloc
            branch_to_guard = float(cfg.get("cfg_branch_nodes", 0.0)) / max(1.0, null_checks + ast_using + 1.0)
            cc_per_loc = cc / lloc
            is_trivial = 1.0 if (lloc <= 5.0 and cc <= 1.0 and tot_risk == 0.0) else 0.0
            unres = float(dfg.get("dfg_unresolved_symbol_ratio", 0.0))
            unres_adj_risk = tot_risk * (1.0 - 0.5 * min(1.0, max(0.0, unres)))

            rows.append(
                [
                    has_disp,
                    undisp_ratio,
                    using_cov,
                    safe_disp_cov,
                    unwrapped_gap,
                    disp_ast_gap,
                    leak_flag,
                    disp_per_loc,
                    unck_param_ratio,
                    chk_param_ratio,
                    unck_null_var_ratio,
                    null_risk_sum,
                    null_risk_per_loc,
                    null_safety_ratio,
                    null_guard_diff_loc,
                    null_flag,
                    unck_param_null_hdr,
                    unck_awaited_null,
                    exc_prot_density,
                    guard_ret_density,
                    tot_risk,
                    risk_density,
                    branch_to_guard,
                    cc_per_loc,
                    is_trivial,
                    unres_adj_risk,
                ]
            )

        arr = np.nan_to_num(np.asarray(rows, dtype=np.float64), nan=0.0, posinf=0.0, neginf=0.0)
        stats = ExtractionStats(
            group_name=self.group_name,
            extractor_version=self.version,
            total_items=len(records),
            failed_items=failed,
        )
        return sparse.csr_matrix(arr), stats

    def get_feature_names(self) -> list[str]:
        return list(PRECISION_RISK_COLUMNS)
