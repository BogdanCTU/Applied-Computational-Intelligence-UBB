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
