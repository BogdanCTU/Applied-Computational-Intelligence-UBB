"""Evidence-based defect and post-fix verification for CISE v8.0.0 dataset construction."""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from typing import Any

from bug_detector.collection.filters import (
    OWNERSHIP_TRANSFER_QUALIFIER_RE,
    is_test_or_generated_method,
    strip_comments_and_attributes_body,
)
from bug_detector.preprocessing.models import MethodAnalysis
from bug_detector.preprocessing.normalizer import python_fallback_tokenize, token_jaccard_similarity

_COMPOUND_NONPROD_PATH_RE = re.compile(
    r"(?:testharness|maindemo|example\d|sample\d|playground|sandbox|prototype|benchmarkdotnet)",
    re.IGNORECASE,
)

_UI_VIEW_PATH_RE = re.compile(
    r"(?:^|/)(?:ui|views?|forms?|windows?|pages?|controls?|dialogs?|xaml|wpf|winforms|frontend)(?:/|$)|"
    r"(?:\.xaml\.cs$|\.axaml\.cs$|(?:form|window|page|dialog|control|view)\w*\.cs$)",
    re.IGNORECASE,
)

_V8_EXCLUDE_MSG_RE = re.compile(
    r"^(?:merge\b|revert\b)|"
    r"\b(?:format(?:ting)?|whitespace|indent(?:ation)?|stylecop|clang-format|lint|"
    r"refactor(?:ing)?|cleanup|clean\s+up|rename|reorganize|simplify|extract\s+method|"
    r"docs?|readme|changelog|comment|typo|javadoc|xmldoc|"
    r"bump|dependabot|nuget|package|upgrade\s+dependency|version\s+bump|"
    r"ci|workflow|github\s+actions|pipeline|csproj|sln|"
    r"ui|icon|theme|dark\s*mode|light\s*mode|tooltip|font|dpi|layout|margin|padding|"
    r"color|colour|scrollbar|window\s+size|caption|translation|localize|localization|"
    r"visibility|animation|spacing|alignment|add\s+support|new\s+feature|wip)\b",
    re.IGNORECASE,
)

_V8_DEFECT_MSG_RE = re.compile(
    r"\b(?:fix(?:es|ed|ing)?|bug|defect|null(?:\s*ref(?:erence)?|\s*pointer|\s*check)?|nre|"
    r"nullreference|nullable|argumentnull|leak|dispose|disposable|undisposed|"
    r"crash|exception|race(?:\s*condition)?|deadlock|overflow|underflow|"
    r"out\s*of\s*range|indexoutofrange|off[-\s]?by[-\s]?one|regression|fault|broken)\b",
    re.IGNORECASE,
)

_COMMENT_RE = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)
_STRING_LIT_RE = re.compile(r'"(?:\\.|[^"\\])*"')
_CHAR_LIT_RE = re.compile(r"'(?:\\.|[^'\\])*'")

_DISPOSAL_OP_RE = re.compile(r"\busing\b|\.(?:Dispose|DisposeAsync|Close)\s*\(")
_NULL_GUARD_EXPR_RE = re.compile(
    r"(?:[!=]=\s*null\b|\bnull\s*[!=]=|\bis\s+(?:not\s+)?null\b|\?\.|\?\[|\?\?|"
    r"ThrowIfNull|IsNullOrEmpty|IsNullOrWhiteSpace|\.HasValue\b|ArgumentNullException)"
)

_CS_KEYWORDS = frozenset(
    {
        "return", "new", "var", "if", "else", "null", "true", "false",
        "this", "base", "await", "default", "typeof", "nameof", "throw",
    }
)

_HIGH_SEVERITY_LOCAL_RULES = frozenset(
    {
        "CS_LOCAL_RESOURCE_LEAK",
        "CS_DIRECT_AS_DEREF",
        "CS_UNCHECKED_AS_LOCAL_DEREF",
        "CS_DEREF_IN_NULL_BRANCH",
        "CS_EXACT_LENGTH_INDEX",
        "CS_NEGATIVE_LITERAL_INDEX",
        "CS_OFF_BY_ONE_LOOP_BOUND",
        "CS_ASYNC_SYNC_OVER_ASYNC",
        "CS_UNSAFE_LOCK_TARGET",
        "CS_CA2000_RESOURCE_LEAK",
    }
)


@dataclass(frozen=True)
class DefectEvidenceResult:
    """Result of strict method-level defect evidence verification."""

    verified: bool
    category: str
    confidence: str
    reason: str
    changed_start_line: int | None = None
    changed_end_line: int | None = None
    evidence_summary: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PostFixCleanResult:
    """Result of strict post-fix CLEAN verification."""

    verified_clean: bool
    confidence: str
    reason: str
    evidence_summary: dict[str, Any] = field(default_factory=dict)


def _strip_comments_and_strings(code: str) -> str:
    no_comments = _COMMENT_RE.sub("", code or "")
    no_strings = _STRING_LIT_RE.sub('""', no_comments)
    return _CHAR_LIT_RE.sub("''", no_strings)


def is_excluded_v8_path(file_path: str, source_code: str = "") -> tuple[bool, str | None]:
    """Exclude test, generated, demo/harness, and UI/XAML/Form/Window files."""
    fp = file_path or ""
    if is_test_or_generated_method(fp, source_code):
        return True, "test_or_nonprod_file"
    if _COMPOUND_NONPROD_PATH_RE.search(fp):
        return True, "nonprod_demo_or_harness_path"
    if _UI_VIEW_PATH_RE.search(fp):
        return True, "ui_or_xaml_view_path"
    return False, None


def classify_v8_commit_message(subject: str) -> tuple[bool, str]:
    """Require clear defect-fix intent while rejecting refactor/UI/feature/docs churn."""
    first_line = (subject or "").strip().splitlines()[0] if subject else ""
    if not first_line:
        return False, "empty_commit_message"
    if _V8_EXCLUDE_MSG_RE.search(first_line):
        # Allow if strong code defect terms appear unless clearly merge/revert/bump/ui/docs
        if re.search(r"^(?:merge|revert)\b|\b(?:bump|dependabot|nuget|docs?|readme|typo|ui|icon|theme|translation|localization)\b", first_line, re.I):
            return False, "excluded_non_defect_commit"
        if not re.search(r"\b(?:null|nre|nullreference|leak|dispose|deadlock|race|indexoutofrange|off[-\s]?by[-\s]?one)\b", first_line, re.I):
            return False, "excluded_non_defect_commit"
    if _V8_DEFECT_MSG_RE.search(first_line):
        return True, "v8_defect_commit_signal"
    return False, "no_defect_commit_signal"


def compute_method_diff_details(before_src: str, after_src: str, start_line: int = 1) -> dict[str, Any]:
    """Compute exact added/removed code lines and changed line span within a method."""
    b_lines = [l.rstrip() for l in (before_src or "").splitlines()]
    a_lines = [l.rstrip() for l in (after_src or "").splitlines()]
    sm = difflib.SequenceMatcher(None, b_lines, a_lines)
    added: list[str] = []
    removed: list[str] = []
    changed_indices: list[int] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        if i2 > i1:
            changed_indices.extend(range(i1, i2))
            removed.extend(b_lines[i1:i2])
        if j2 > j1:
            if i1 == i2:
                changed_indices.append(i1)
            added.extend(a_lines[j1:j2])

    c_start = start_line + min(changed_indices) if changed_indices else start_line
    c_end = start_line + max(changed_indices) if changed_indices else start_line
    return {
        "added_lines": [l.strip() for l in added if l.strip()],
        "removed_lines": [l.strip() for l in removed if l.strip()],
        "changed_start_line": c_start,
        "changed_end_line": c_end,
    }


def extract_guarded_null_identifiers(lines: list[str]) -> set[str]:
    """Extract variable/parameter identifiers explicitly guarded against null in added lines."""
    code = _strip_comments_and_strings("\n".join(lines))
    found: set[str] = set()
    for m in re.finditer(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*(?:==|!=|\bis\s+(?:not\s+)?)\s*null\b", code):
        found.add(m.group(1))
    for m in re.finditer(r"\bnull\s*(?:==|!=)\s*([A-Za-z_][A-Za-z0-9_]*)\b", code):
        found.add(m.group(1))
    for m in re.finditer(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*(?:\?\.|\?\[|\?\?)", code):
        found.add(m.group(1))
    for m in re.finditer(r"(?:ThrowIfNull|IsNullOrEmpty|IsNullOrWhiteSpace)\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)", code):
        found.add(m.group(1))
    for m in re.finditer(r"\b([A-Za-z_][A-Za-z0-9_]*)\.HasValue\b", code):
        found.add(m.group(1))
    return found - _CS_KEYWORDS


def identifier_dereferenced_before_null_guard(var_name: str, before_src: str) -> bool:
    """Return True if `var_name` is dereferenced (`.Member` or `[idx]`) in `before_src` before any null check."""
    code = _strip_comments_and_strings(before_src)
    # Remove method header line/signature before body `{` or `=>` so parameter names aren't confused
    m_body = re.search(r"(\{|=>)", code)
    body = code[m_body.start():] if m_body else code
    deref_m = re.search(rf"\b{re.escape(var_name)}\s*(?:\.|\[)", body)
    if not deref_m:
        return False
    # Ignore if dereference itself is `var_name?.`
    prefix = body[:deref_m.start()]
    prior_guard = re.search(
        rf"(?:\b{re.escape(var_name)}\s*(?:==|!=|\bis\s+(?:not\s+)?)\s*null\b|"
        rf"\bnull\s*(?:==|!=)\s*{re.escape(var_name)}\b|"
        rf"\b{re.escape(var_name)}\s*(?:\?\.|\?\[|\?\?)|"
        rf"(?:ThrowIfNull|IsNullOrEmpty|IsNullOrWhiteSpace)\s*\(\s*{re.escape(var_name)}\b|"
        rf"\b{re.escape(var_name)}\.HasValue\b)",
        prefix,
    )
    return prior_guard is None


def _extract_guarded_bounds_identifiers(lines: list[str]) -> set[str]:
    code = _strip_comments_and_strings("\n".join(lines))
    found: set[str] = set()
    for m in re.finditer(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*(?:<|<=|>|>=)\s*(?:[A-Za-z_][A-Za-z0-9_]*\.(?:Length|Count)|0)\b", code):
        found.add(m.group(1))
    for m in re.finditer(r"\b(?:0|[A-Za-z_][A-Za-z0-9_]*\.(?:Length|Count))\s*(?:<|<=|>|>=)\s*([A-Za-z_][A-Za-z0-9_]*)\b", code):
        found.add(m.group(1))
    return found - _CS_KEYWORDS


def _identifier_indexed_unguarded(idx_name: str, before_src: str) -> bool:
    code = _strip_comments_and_strings(before_src)
    m_body = re.search(r"(\{|=>)", code)
    body = code[m_body.start():] if m_body else code
    idx_m = re.search(rf"\[\s*{re.escape(idx_name)}\s*\]", body)
    if not idx_m:
        return False
    prefix = body[:idx_m.start()]
    prior_chk = re.search(
        rf"\b{re.escape(idx_name)}\s*(?:<|<=|>|>=)\s*(?:[A-Za-z_][A-Za-z0-9_]*\.(?:Length|Count)|0)\b",
        prefix,
    )
    return prior_chk is None


def verify_method_defect_evidence(
    before_method: MethodAnalysis,
    after_method: MethodAnalysis,
    commit_msg: str = "",
    source_origin: str = "github_bugfix",
    declared_bug_type: str = "",
    qualifier: str = "",
    is_single_method_commit: bool = True,
) -> DefectEvidenceResult:
    """
    Verify that `(before_method, after_method)` contains concrete, method-local
    code-diff and Roslyn/DFG evidence of a real defect and fix.
    """
    b_src = before_method.raw_source or ""
    a_src = after_method.raw_source or ""
    if source_origin == "inferredbugs" and declared_bug_type.upper() == "DOTNET_RESOURCE_LEAK":
        if OWNERSHIP_TRANSFER_QUALIFIER_RE.search(qualifier or ""):
            return DefectEvidenceResult(False, "NONE", "rejected", "ib_ownership_transfer_fp")

    if strip_comments_and_attributes_body(b_src) == strip_comments_and_attributes_body(a_src):
        return DefectEvidenceResult(False, "NONE", "rejected", "identical_body_after_strip")

    b_loc = before_method.structural_metrics.get("struct_logical_loc", 0.0)
    b_stmts = before_method.structural_metrics.get("struct_statement_count", 0.0)
    if b_loc < 4 or b_stmts < 2:
        return DefectEvidenceResult(False, "NONE", "rejected", "trivial_or_empty_method")

    jaccard = token_jaccard_similarity(
        before_method.tokens_normalized or python_fallback_tokenize(b_src),
        after_method.tokens_normalized or python_fallback_tokenize(a_src),
    )
    if jaccard < 0.20:
        return DefectEvidenceResult(False, "NONE", "rejected", "excessive_method_rewrite")

    diff = compute_method_diff_details(b_src, a_src, start_line=before_method.start_line)
    added_code = _strip_comments_and_strings("\n".join(diff["added_lines"]))
    removed_code = _strip_comments_and_strings("\n".join(diff["removed_lines"]))
    b_full_code = _strip_comments_and_strings(b_src)
    a_full_code = _strip_comments_and_strings(a_src)
    c_start = diff["changed_start_line"]
    c_end = diff["changed_end_line"]

    b_dfg = before_method.dfg_metrics or {}
    a_dfg = after_method.dfg_metrics or {}
    b_pat = before_method.defect_pattern_metrics or {}
    a_pat = after_method.defect_pattern_metrics or {}
    b_sem = before_method.semantic_metrics or {}
    a_sem = after_method.semantic_metrics or {}

    # 1. RESOURCE_LEAK verification: net disposal increase on an allocated disposable
    net_disp_full = len(_DISPOSAL_OP_RE.findall(a_full_code)) - len(_DISPOSAL_OP_RE.findall(b_full_code))
    net_disp_diff = len(_DISPOSAL_OP_RE.findall(added_code)) - len(_DISPOSAL_OP_RE.findall(removed_code))
    has_disp_alloc = (
        b_dfg.get("dfg_disposable_allocations", 0.0) > 0
        or b_sem.get("sem_disposable_semantic_allocs", 0.0) > 0
        or b_pat.get("pat_local_undisposed_disposable", 0.0) > 0
    )
    disp_improved = (
        a_dfg.get("dfg_undisposed_resource_allocations", 0.0) < b_dfg.get("dfg_undisposed_resource_allocations", 0.0)
        or a_pat.get("pat_local_undisposed_disposable", 0.0) < b_pat.get("pat_local_undisposed_disposable", 0.0)
        or a_sem.get("sem_disposable_semantic_undisposed", 0.0) < b_sem.get("sem_disposable_semantic_undisposed", 0.0)
        or a_dfg.get("dfg_using_wrapped_allocations", 0.0) > b_dfg.get("dfg_using_wrapped_allocations", 0.0)
        or a_dfg.get("dfg_explicit_dispose_calls", 0.0) > b_dfg.get("dfg_explicit_dispose_calls", 0.0)
    )
    if (net_disp_full > 0 or net_disp_diff > 0) and has_disp_alloc and disp_improved:
        if source_origin == "inferredbugs" and declared_bug_type.upper() not in {"", "DOTNET_RESOURCE_LEAK", "RESOURCE_LEAK"}:
            pass
        else:
            return DefectEvidenceResult(
                verified=True,
                category="RESOURCE_LEAK",
                confidence="high",
                reason="verified_disposal_fix_on_allocated_resource",
                changed_start_line=c_start,
                changed_end_line=c_end,
                evidence_summary={
                    "category": "RESOURCE_LEAK",
                    "verification_tier": "static_analyzer_plus_diff" if source_origin == "inferredbugs" else "single_method_structural_diff",
                    "net_disposal_delta": net_disp_full,
                    "before_undisposed": b_dfg.get("dfg_undisposed_resource_allocations", 0.0),
                    "after_undisposed": a_dfg.get("dfg_undisposed_resource_allocations", 0.0),
                    "changed_lines": [c_start, c_end],
                },
            )

    # 2. NULL_DEREFERENCE verification: net null guard increase + bound variable or Roslyn signal drop
    net_null_full = len(_NULL_GUARD_EXPR_RE.findall(a_full_code)) - len(_NULL_GUARD_EXPR_RE.findall(b_full_code))
    guarded_vars = sorted(extract_guarded_null_identifiers(diff["added_lines"]))
    bound_vars = [v for v in guarded_vars if identifier_dereferenced_before_null_guard(v, b_src)]

    null_signal_keys = (
        ("dfg", "dfg_unchecked_param_deref_count"),
        ("dfg", "dfg_unchecked_nullable_var_deref_count"),
        ("pat", "pat_direct_as_cast_deref"),
        ("pat", "pat_unchecked_as_local_deref"),
        ("pat", "pat_direct_nullable_call_deref"),
        ("pat", "pat_unchecked_nullable_local_deref"),
        ("pat", "pat_deref_before_null_check"),
        ("pat", "pat_deref_in_null_branch"),
        ("sem", "sem_cs8602_count"),
        ("sem", "sem_nullable_maybe_null_derefs"),
    )
    reduced_null_signals: list[str] = []
    for grp, k in null_signal_keys:
        b_map = b_dfg if grp == "dfg" else (b_pat if grp == "pat" else b_sem)
        a_map = a_dfg if grp == "dfg" else (a_pat if grp == "pat" else a_sem)
        if b_map.get(k, 0.0) > a_map.get(k, 0.0):
            reduced_null_signals.append(k)

    # Require strict evidence: net null-guard increase AND (bound deref var OR Roslyn signal reduced)
    # For GitHub commits, also require either single-method commit or Roslyn signal reduction
    if net_null_full > 0 and (bound_vars or reduced_null_signals):
        if source_origin == "inferredbugs" or is_single_method_commit or reduced_null_signals:
            conf = "high" if (source_origin == "inferredbugs" or (bound_vars and reduced_null_signals) or is_single_method_commit) else "medium"
            return DefectEvidenceResult(
                verified=True,
                category="NULL_DEREFERENCE",
                confidence=conf,
                reason="verified_null_guard_on_dereferenced_symbol",
                changed_start_line=c_start,
                changed_end_line=c_end,
                evidence_summary={
                    "category": "NULL_DEREFERENCE",
                    "verification_tier": "static_analyzer_plus_diff" if source_origin == "inferredbugs" else "bound_symbol_structural_diff",
                    "guarded_identifiers": bound_vars or guarded_vars,
                    "reduced_roslyn_signals": reduced_null_signals,
                    "net_null_guard_delta": net_null_full,
                    "changed_lines": [c_start, c_end],
                },
            )

    # 3. BOUNDARY_OR_INDEX_ERROR: off-by-one loop bound or bounds guard on unguarded indexing
    if source_origin != "inferredbugs" and (is_single_method_commit or b_pat.get("pat_off_by_one_loop_bound", 0.0) > a_pat.get("pat_off_by_one_loop_bound", 0.0)):
        off_by_one_fixed = (
            b_pat.get("pat_off_by_one_loop_bound", 0.0) > a_pat.get("pat_off_by_one_loop_bound", 0.0)
            or (
                re.search(r"<=\s*[A-Za-z_][A-Za-z0-9_]*\.(?:Length|Count)\b", removed_code)
                and re.search(r"<\s*[A-Za-z_][A-Za-z0-9_]*\.(?:Length|Count)\b", added_code)
            )
        )
        bounds_vars = sorted(_extract_guarded_bounds_identifiers(diff["added_lines"]))
        bound_idx_vars = [v for v in bounds_vars if _identifier_indexed_unguarded(v, b_src)]
        if off_by_one_fixed or bound_idx_vars:
            return DefectEvidenceResult(
                verified=True,
                category="BOUNDARY_OR_INDEX_ERROR",
                confidence="high",
                reason="verified_bounds_or_off_by_one_fix",
                changed_start_line=c_start,
                changed_end_line=c_end,
                evidence_summary={
                    "category": "BOUNDARY_OR_INDEX_ERROR",
                    "off_by_one_fixed": bool(off_by_one_fixed),
                    "guarded_index_identifiers": bound_idx_vars,
                    "changed_lines": [c_start, c_end],
                },
            )

    # 4. ASYNC_CONCURRENCY_DEFECT: blocking .Wait()/.Result replaced by await or unsafe lock fixed
    if source_origin != "inferredbugs":
        blocking_removed = (
            re.search(r"\.(?:Wait\s*\(|Result\b|GetAwaiter\s*\(\s*\)\s*\.GetResult)", removed_code)
            and re.search(r"\bawait\b", added_code)
        )
        async_sig_drop = (
            b_pat.get("pat_async_blocking_wait", 0.0) > a_pat.get("pat_async_blocking_wait", 0.0)
            or b_pat.get("pat_async_void_non_handler", 0.0) > a_pat.get("pat_async_void_non_handler", 0.0)
            or b_pat.get("pat_unsafe_lock_target", 0.0) > a_pat.get("pat_unsafe_lock_target", 0.0)
        )
        if blocking_removed or async_sig_drop:
            return DefectEvidenceResult(
                verified=True,
                category="ASYNC_CONCURRENCY_DEFECT",
                confidence="high",
                reason="verified_sync_over_async_or_lock_fix",
                changed_start_line=c_start,
                changed_end_line=c_end,
                evidence_summary={
                    "category": "ASYNC_CONCURRENCY_DEFECT",
                    "blocking_removed": bool(blocking_removed),
                    "async_signal_reduced": bool(async_sig_drop),
                    "changed_lines": [c_start, c_end],
                },
            )

    # 5. EXCEPTION_HANDLING: throw ex clobber or empty catch fixed
    if source_origin != "inferredbugs":
        if (
            b_pat.get("pat_throw_ex_clobber", 0.0) > a_pat.get("pat_throw_ex_clobber", 0.0)
            or b_pat.get("pat_empty_catch_block", 0.0) > a_pat.get("pat_empty_catch_block", 0.0)
        ):
            return DefectEvidenceResult(
                verified=True,
                category="EXCEPTION_HANDLING",
                confidence="high",
                reason="verified_exception_handling_fix",
                changed_start_line=c_start,
                changed_end_line=c_end,
                evidence_summary={
                    "category": "EXCEPTION_HANDLING",
                    "changed_lines": [c_start, c_end],
                },
            )

    if not is_single_method_commit and source_origin != "inferredbugs":
        return DefectEvidenceResult(False, "NONE", "rejected", "companion_method_without_defect_evidence")
    return DefectEvidenceResult(False, "NONE", "rejected", "insufficient_defect_evidence")


def verify_postfix_clean_evidence(
    before_method: MethodAnalysis,
    after_method: MethodAnalysis,
    defect_ev: DefectEvidenceResult,
    subsequently_bugfixed: bool = False,
) -> PostFixCleanResult:
    """
    Verify that a post-fix method has concrete evidence of being CLEAN rather than
    blindly labeling every post-fix snapshot as CLEAN.
    """
    if not defect_ev.verified:
        return PostFixCleanResult(False, "rejected", "partner_defect_not_verified")
    if subsequently_bugfixed:
        return PostFixCleanResult(False, "rejected", "postfix_subsequently_bugfixed")

    after_rules = {f.rule_id for f in (after_method.deterministic_findings or [])}
    residual_high = sorted(after_rules & _HIGH_SEVERITY_LOCAL_RULES)
    if residual_high:
        return PostFixCleanResult(
            False,
            "rejected",
            "postfix_still_has_defect_signal",
            {"residual_rules": residual_high},
        )

    a_dfg = after_method.dfg_metrics or {}
    if defect_ev.category == "RESOURCE_LEAK" and a_dfg.get("dfg_undisposed_resource_allocations", 0.0) > 0:
        return PostFixCleanResult(False, "rejected", "postfix_residual_undisposed_resource")

    return PostFixCleanResult(
        True,
        defect_ev.confidence,
        "verified_defect_resolved_and_no_subsequent_bugfix",
        {
            "resolved_category": defect_ev.category,
            "subsequently_bugfixed": False,
            "residual_high_rules": [],
        },
    )


def verify_clean_candidate_method(method: MethodAnalysis) -> tuple[bool, str]:
    """Reject clean-pool candidates that exhibit obvious local structural defect findings."""
    rules = {f.rule_id for f in (method.deterministic_findings or [])}
    if rules & _HIGH_SEVERITY_LOCAL_RULES:
        return False, "clean_candidate_has_structural_defect_signal"
    dfg = method.dfg_metrics or {}
    pat = method.defect_pattern_metrics or {}
    if dfg.get("dfg_undisposed_resource_allocations", 0.0) > 0 and pat.get("pat_local_undisposed_disposable", 0.0) > 0:
        return False, "clean_candidate_has_undisposed_resource"
    return True, "verified_clean_candidate"
