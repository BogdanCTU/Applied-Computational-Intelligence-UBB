"""Shared forensic filtering, body normalization, and diff classification helpers."""

from __future__ import annotations

import difflib
import re

NON_PRODUCTION_PATH_RE = re.compile(
    r"(?:^|[/.\\_-])(?:"
    r"test|tests|unittest|unittests|integrationtest|integrationtests|"
    r"spec|specs|fixture|fixtures|mock|mocks|fake|fakes|stub|stubs|"
    r"benchmark|benchmarks|sample|samples|example|examples|demo|demos"
    r")(?:[/.\\_-]|$)|(?:tests?|specs?|fixtures?)\.cs$",
    re.IGNORECASE,
)

GENERATED_PATH_RE = re.compile(
    r"\.(?:designer|g|generated)\.cs$|(?:/|\\)(?:obj|bin)(?:/|\\)",
    re.IGNORECASE,
)

TEST_ATTR_RE = re.compile(
    r"\[\s*(?:Fact|Theory|Test|TestMethod|TestCase|TestFixture|InlineData|ClassData|MemberData|Benchmark)\b"
)

TEST_ASSERT_RE = re.compile(
    r"\b(?:Assert\.|Should(?:Be|Equal|NotBe|Throw)|Expect\(|FluentAssertions)"
)

OWNERSHIP_TRANSFER_QUALIFIER_RE = re.compile(
    r"Leaked resource\s+(?:return of type|this\.)",
    re.IGNORECASE,
)

DISPOSAL_DIFF_RE = re.compile(
    r"\busing\b|\b(?:Dispose|DisposeAsync|Close)\s*\(|\bfinally\b"
)

NULL_GUARD_DIFF_RE = re.compile(
    r"(?:\bnull\b|\?\.|\?\?|IsNullOrEmpty|IsNullOrWhiteSpace|ThrowIfNull|ArgumentNullException|TryGet|HasValue|\bif\s*\()"
)

BOUNDS_DIFF_RE = re.compile(r"(?:\.Length|\.Count|OutOfRange|>=|<=|<|>)")
EXCEPTION_DIFF_RE = re.compile(r"\b(?:try|catch|throw)\b")
CONCURRENCY_DIFF_RE = re.compile(
    r"\b(?:lock|await|ConfigureAwait|CancellationToken|Interlocked|Volatile|Semaphore)\b"
)

STRICT_NULL_GUARD_DIFF_RE = re.compile(
    r"(?:\bnull\b|\?\.|\?\?|IsNullOrEmpty|IsNullOrWhiteSpace|ThrowIfNull|ArgumentNullException|\.HasValue\b|TryGetValue|\bis\s+(?:not\s+)?null\b)"
)

_UI_COSMETIC_MSG_RE = re.compile(
    r"\b(?:ui|icon|theme|dark\s*mode|light\s*mode|tooltip|font|dpi|layout|Margin|Padding|color|colour|scrollbar|window\s+size|caption|translation|localize|localization|visibility|animation|spacing|alignment)\b",
    re.IGNORECASE,
)

_STRONG_CODE_DEFECT_MSG_RE = re.compile(
    r"\b(?:null|nre|nullreference|nullable|leak|dispose|disposable|race|deadlock|thread|lock|overflow|underflow|out\s*of\s*range|indexoutofrange|off[-\s]?by[-\s]?one|exception|crash|infinite\s+loop|stack\s*overflow|hang|freeze)\b",
    re.IGNORECASE,
)

_LOGIC_OP_DIFF_RE = re.compile(
    r"(?:==|!=|<=|>=|<|>|&&|\|\||!\s*[A-Za-z_(]|\breturn\b|\bthrow\b|\bbreak\b|\bcontinue\b)"
)


def is_non_production_path(file_path: str) -> bool:
    """Return True if path points to test, mock, spec, sample, demo, benchmark, or generated code."""
    fp = file_path or ""
    return bool(NON_PRODUCTION_PATH_RE.search(fp) or GENERATED_PATH_RE.search(fp))


def is_test_or_generated_method(file_path: str, source_code: str) -> bool:
    """Return True if file path or method body clearly belongs to tests or generated code."""
    if is_non_production_path(file_path):
        return True
    src = source_code or ""
    if TEST_ATTR_RE.search(src):
        return True
    if TEST_ASSERT_RE.search(src) and re.search(r"\b(?:Test|Should|Fact)\b", file_path + " " + src):
        return True
    return False


def strip_comments_and_attributes_body(source_code: str) -> str:
    """Extract normalized method body after '{' or '=>', stripping comments and whitespace."""
    s = re.sub(r"//[^\n]*", "", source_code or "")
    s = re.sub(r"/\*.*?\*/", "", s, flags=re.S)
    m = re.search(r"(\{|=>)", s)
    body = s[m.start() :] if m else s
    return re.sub(r"\s+", " ", body).strip()


def compute_added_removed_lines(before_src: str, after_src: str) -> tuple[list[str], list[str]]:
    """Compute stripped added and removed lines between before and after method versions."""
    bl = [line.strip() for line in (before_src or "").splitlines() if line.strip()]
    al = [line.strip() for line in (after_src or "").splitlines() if line.strip()]
    diff = list(difflib.unified_diff(bl, al, lineterm="", n=0))
    added = [l[1:] for l in diff if l.startswith("+") and not l.startswith("+++")]
    removed = [l[1:] for l in diff if l.startswith("-") and not l.startswith("---")]
    return added, removed


def is_inferredbugs_diff_verified(bug_type: str, before_src: str, after_src: str, qualifier: str = "") -> tuple[bool, str]:
    """
    Verify whether an InferredBugs before/after pair represents a genuine defect + fix
    rather than an ownership-transfer FP or unrelated refactor.
    """
    btype = (bug_type or "").upper()
    if btype == "DOTNET_RESOURCE_LEAK" and OWNERSHIP_TRANSFER_QUALIFIER_RE.search(qualifier or ""):
        return False, "ib_ownership_transfer_fp"

    if strip_comments_and_attributes_body(before_src) == strip_comments_and_attributes_body(after_src):
        return False, "identical_body_after_strip"

    added, removed = compute_added_removed_lines(before_src, after_src)
    added_str = "\n".join(added)
    removed_str = "\n".join(removed)

    if btype == "DOTNET_RESOURCE_LEAK":
        if DISPOSAL_DIFF_RE.search(added_str):
            return True, "verified_disposal_fix"
        if re.search(r"\bnew\b", removed_str) and not re.search(r"\bnew\b", added_str):
            return False, "leak_removed_allocation_only"
        return False, "leak_no_disposal_fix"

    if btype in {"NULL_DEREFERENCE", "NULLPTR_DEREFERENCE"}:
        if NULL_GUARD_DIFF_RE.search(added_str):
            return True, "verified_null_guard_fix"
        return False, "null_no_guard_fix"

    return True, "verified_other_inferredbugs"


def classify_diff_defect_category(commit_msg: str, before_src: str, after_src: str) -> tuple[str, bool]:
    """Classify a GitHub bug-fix diff into a defect category and whether a safety fix is visible."""
    added, removed = compute_added_removed_lines(before_src, after_src)
    added_str = "\n".join(added)
    both_str = added_str + "\n" + "\n".join(removed)
    msg = commit_msg or ""

    if DISPOSAL_DIFF_RE.search(added_str):
        return "RESOURCE_LEAK", True
    if NULL_GUARD_DIFF_RE.search(added_str):
        return "NULL_DEREFERENCE", True
    if BOUNDS_DIFF_RE.search(added_str) and re.search(r"(?:\.Length|\.Count|index|Index)", both_str):
        return "BOUNDARY_OR_INDEX_ERROR", True
    if EXCEPTION_DIFF_RE.search(added_str):
        return "EXCEPTION_HANDLING", True
    if CONCURRENCY_DIFF_RE.search(added_str):
        return "CONCURRENCY_DEFECT", True

    # Fallback to commit message keywords
    if re.search(r"\b(?:null|nre|nullreference|nullable)\b", msg, re.I):
        return "NULL_DEREFERENCE", False
    if re.search(r"\b(?:leak|dispose|disposable|stream|handle)\b", msg, re.I):
        return "RESOURCE_LEAK", False
    if re.search(r"\b(?:race|deadlock|thread|lock|async|concurrent|cancellation)\b", msg, re.I):
        return "CONCURRENCY_DEFECT", False
    if re.search(r"\b(?:exception|catch|throw|crash|unhandled)\b", msg, re.I):
        return "EXCEPTION_HANDLING", False
    if re.search(r"\b(?:index|bounds|range|off[-\s]?by[-\s]?one|overflow|underflow)\b", msg, re.I):
        return "BOUNDARY_OR_INDEX_ERROR", False
    return "LOGIC_OR_CORRECTNESS_DEFECT", False


def is_ui_or_cosmetic_commit(commit_msg: str) -> bool:
    """Return True if commit appears to change UI styling/layout without a strong code defect signal."""
    msg = commit_msg or ""
    return bool(_UI_COSMETIC_MSG_RE.search(msg) and not _STRONG_CODE_DEFECT_MSG_RE.search(msg))


def is_inferredbugs_diff_verified_v7(bug_type: str, before_src: str, after_src: str, qualifier: str = "") -> tuple[bool, str]:
    """Strict v7 InferredBugs diff check using STRICT_NULL_GUARD_DIFF_RE (no generic `if (` loophole)."""
    btype = (bug_type or "").upper()
    if btype == "DOTNET_RESOURCE_LEAK" and OWNERSHIP_TRANSFER_QUALIFIER_RE.search(qualifier or ""):
        return False, "ib_ownership_transfer_fp"

    if strip_comments_and_attributes_body(before_src) == strip_comments_and_attributes_body(after_src):
        return False, "identical_body_after_strip"

    added, removed = compute_added_removed_lines(before_src, after_src)
    added_str = "\n".join(added)
    removed_str = "\n".join(removed)

    if btype == "DOTNET_RESOURCE_LEAK":
        if DISPOSAL_DIFF_RE.search(added_str):
            return True, "verified_disposal_fix"
        if re.search(r"\bnew\b", removed_str) and not re.search(r"\bnew\b", added_str):
            return False, "leak_removed_allocation_only"
        return False, "leak_no_disposal_fix"

    if btype in {"NULL_DEREFERENCE", "NULLPTR_DEREFERENCE"}:
        if STRICT_NULL_GUARD_DIFF_RE.search(added_str):
            return True, "verified_strict_null_guard_fix"
        return False, "null_no_strict_guard_fix"

    return True, "verified_other_inferredbugs"


def classify_diff_defect_category_v7(commit_msg: str, before_src: str, after_src: str) -> tuple[str, bool, str]:
    """
    Strict v7 GitHub diff defect classifier returning:
      (canonical_defect_category, is_verified_code_defect, verification_reason)
    Uses STRICT_NULL_GUARD_DIFF_RE (without generic `if (` loophole) and rejects UI/cosmetic/non-defect churn.
    """
    if strip_comments_and_attributes_body(before_src) == strip_comments_and_attributes_body(after_src):
        return "LOGIC_OR_CORRECTNESS_DEFECT", False, "identical_body_after_strip"

    added, removed = compute_added_removed_lines(before_src, after_src)
    added_str = "\n".join(added)
    removed_str = "\n".join(removed)
    both_str = added_str + "\n" + removed_str
    msg = commit_msg or ""

    if is_ui_or_cosmetic_commit(msg):
        return "LOGIC_OR_CORRECTNESS_DEFECT", False, "ui_or_cosmetic_change"

    if DISPOSAL_DIFF_RE.search(added_str):
        return "RESOURCE_LEAK", True, "diff_disposal_fix"
    if STRICT_NULL_GUARD_DIFF_RE.search(added_str):
        return "NULL_DEREFERENCE", True, "diff_strict_null_guard_fix"
    if BOUNDS_DIFF_RE.search(added_str) and re.search(r"(?:\.Length|\.Count|index|Index|\[)", both_str):
        return "BOUNDARY_OR_INDEX_ERROR", True, "diff_bounds_guard_fix"
    if (
        re.search(r"\b(?:await\s+|ConfigureAwait|CancellationToken|Interlocked|Volatile|SemaphoreSlim|lock\s*\()", added_str)
        or re.search(r"\.(?:Result|Wait)\b", removed_str)
    ):
        return "ASYNC_CONCURRENCY_DEFECT", True, "diff_async_concurrency_fix"
    if EXCEPTION_DIFF_RE.search(added_str):
        return "EXCEPTION_HANDLING", True, "diff_exception_fix"

    if _STRONG_CODE_DEFECT_MSG_RE.search(msg):
        if re.search(r"\b(?:null|nre|nullreference|nullable)\b", msg, re.I):
            return "NULL_DEREFERENCE", True, "msg_null_signal"
        if re.search(r"\b(?:leak|dispose|disposable)\b", msg, re.I):
            return "RESOURCE_LEAK", True, "msg_leak_signal"
        if re.search(r"\b(?:race|deadlock|thread|lock|async|concurrent)\b", msg, re.I):
            return "ASYNC_CONCURRENCY_DEFECT", True, "msg_concurrency_signal"
        if re.search(r"\b(?:exception|crash)\b", msg, re.I):
            return "EXCEPTION_HANDLING", True, "msg_exception_signal"
        if re.search(r"\b(?:bounds|range|off[-\s]?by[-\s]?one|overflow|underflow|out\s*of\s*range|indexoutofrange)\b", msg, re.I):
            return "BOUNDARY_OR_INDEX_ERROR", True, "msg_bounds_signal"

    if _LOGIC_OP_DIFF_RE.search(both_str) and re.search(r"\b(?:fix(?:es|ed|ing)?|bug|regression|incorrect|wrong|fault|broken)\b", msg, re.I):
        return "LOGIC_OR_CORRECTNESS_DEFECT", True, "diff_logic_control_flow_fix"

    return "LOGIC_OR_CORRECTNESS_DEFECT", False, "unspecific_non_defect_diff"
