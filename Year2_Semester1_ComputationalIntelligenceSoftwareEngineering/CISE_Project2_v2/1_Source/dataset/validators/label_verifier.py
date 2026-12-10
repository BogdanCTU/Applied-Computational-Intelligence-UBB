"""Multi-level strict bug-fix label verification and uncertain-sample manual review export."""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import pandas as pd

from application.config import MANUAL_REVIEW_DIR


_COMMENT_LINE_RE = re.compile(r"^\s*(?://|/\*|\*|\*/|#region|#endregion|#pragma)")

_CATEGORY_NET_PATTERNS: Dict[str, re.Pattern[str]] = {
    "NULL_DEREFERENCE": re.compile(
        r"(!=\s*null|==\s*null|\bis\s+null\b|\bis\s+not\s+null\b|\?\.|\?\?|"
        r"ArgumentNullException|ThrowIfNull|IsNullOrEmpty|IsNullOrWhiteSpace|"
        r"HasValue|TryGetValue|GetValueOrDefault|string\.IsNullOr)"
    ),
    "RESOURCE_LEAK": re.compile(
        r"(\busing\s*\(|\busing\s+var\b|\bawait\s+using\b|\.Dispose\s*\(|"
        r"\.DisposeAsync\s*\(|\.Close\s*\(|finally\s*\{)"
    ),
    "EXCEPTION_HANDLING": re.compile(
        r"(\btry\s*\{|\bcatch\s*\(|\bcatch\s*\{|\bTryParse\b|\bTryGetValue\b|"
        r"\bContainsKey\b|ArgumentException|InvalidOperationException|FormatException)"
    ),
    "BOUNDARY_CHECK": re.compile(
        r"(\.(?:Length|Count)\s*(?:==|!=|<=?|>=?)\s*\w+|\w+\s*(?:<|<=|>=|>)\s*\w+\.(?:Length|Count)|"
        r"\.(?:Length|Count)\b|ArgumentOutOfRangeException|IndexOutOfRangeException|Math\.Clamp|checked\s*[\(\{])"
    ),
    "CONCURRENCY_DEFECT": re.compile(
        r"(\block\s*\(|ConfigureAwait|Interlocked\.|SemaphoreSlim|Concurrent\w+|"
        r"Volatile\.|Monitor\.|CancellationToken|WaitAsync)"
    ),
    "UNINITIALIZED_VALUE": re.compile(
        r"(\bdefault\s*\(|\bdefault\b|=\s*new\s+|=[^=])"
    ),
    "SECURITY_FIX": re.compile(
        r"(AddWithValue|SqlParameter|Parameters\.Add|HtmlEncode|UrlEncode|EscapeDataString|"
        r"DtdProcessing\.Prohibit|XmlResolver\s*=\s*null|GetFullPath|StartsWith\s*\(|"
        r"AntiForgery|ValidateAntiForgeryToken|SHA256|SHA512|RandomNumberGenerator|"
        r"SslProtocols\.Tls1[23]|Regex\([^)]*TimeSpan\.From)"
    ),
}

_GENERAL_DEFENSIVE_RE = re.compile(
    r"(!=\s*null|==\s*null|\bis\s+null\b|\bis\s+not\s+null\b|\?\.|\?\?|"
    r"\busing\s*\(|\busing\s+var\b|\bawait\s+using\b|\.Dispose\s*\(|\.Close\s*\(|"
    r"\btry\s*\{|\bcatch\s*\(|\bTryParse\b|\bTryGetValue\b|\block\s*\(|ConfigureAwait|"
    r"ArgumentNullException|ArgumentOutOfRangeException|ArgumentException|InvalidOperationException|"
    r"ThrowIfNull|IsNullOrEmpty|IsNullOrWhiteSpace|finally\s*\{)",
)

_SECURITY_ADVISORY_RE = re.compile(r"\b(CVE-\d{4}-\d{4,7}|GHSA-[a-z0-9]{4}-[a-z0-9]{4}-[a-z0-9]{4})\b", re.IGNORECASE)
_ISSUE_REF_RE = re.compile(r"(?:fix(?:es|ed)?|close[sd]?|resolve[sd]?)\s+#\d+|#\d+", re.IGNORECASE)


@dataclass
class VerificationResult:
    """Outcome of multi-level bug-fix pair verification."""

    status: str  # "verified", "manual_review", or "rejected"
    reason: str
    label_confidence: str  # "high", "medium", or "low"
    evidence_signals: List[str] = field(default_factory=list)
    diff_lines_count: int = 0
    changed_ratio: float = 0.0
    diff_preview: str = ""
    resolved_category: Optional[str] = None

    @property
    def is_verified(self) -> bool:
        return self.status == "verified"


def _strip_comments_and_strings(text: str) -> str:
    no_block = re.sub(r"/\*[\s\S]*?\*/", "", text)
    lines = [
        re.sub(r"//.*$", "", ln)
        for ln in no_block.splitlines()
        if not _COMMENT_LINE_RE.match(ln)
    ]
    joined = "\n".join(lines)
    joined = re.sub(r'"(?:\\.|[^"\\])*"', '""', joined)
    return re.sub(r"\s+", "", joined)


def verify_bugfix_pair(
    before_code: str,
    after_code: str,
    bug_category: str,
    source: str,
    commit_message: str = "",
    has_regression_test: bool = False,
    linked_issue_refs: Sequence[str] = (),
    roslyn_deltas: Optional[Dict[str, float]] = None,
    max_diff_lines_commit: int = 35,
    max_changed_ratio: float = 0.65,
) -> VerificationResult:
    """Verify whether a before/after C# pair provides trustworthy defect-fix evidence."""
    b_lines = (before_code or "").splitlines()
    c_lines = (after_code or "").splitlines()
    diff = [
        line
        for line in difflib.unified_diff(b_lines, c_lines, lineterm="", n=0)
        if (line.startswith("+") or line.startswith("-"))
        and not line.startswith("+++")
        and not line.startswith("---")
    ]
    if not diff:
        return VerificationResult("rejected", "empty_diff", "low")

    added = "\n".join(line[1:] for line in diff if line.startswith("+"))
    removed = "\n".join(line[1:] for line in diff if line.startswith("-"))
    if _strip_comments_and_strings(added) == _strip_comments_and_strings(removed):
        return VerificationResult("rejected", "comment_string_or_whitespace_only", "low")

    src = (source or "").strip().lower()
    changed_ratio = len(diff) / max(1, len(b_lines) + len(c_lines))
    diff_preview = "\n".join(diff[:20])
    if changed_ratio > max_changed_ratio or (src in {"commitpack", "github"} and len(diff) > max_diff_lines_commit):
        return VerificationResult(
            "rejected",
            "oversized_rewrite",
            "low",
            diff_lines_count=len(diff),
            changed_ratio=round(changed_ratio, 4),
            diff_preview=diff_preview,
        )

    signals: List[str] = []
    deltas = roslyn_deltas or {}
    if float(deltas.get("roslyn_null_diag_delta", 0.0)) > 0:
        signals.append("roslyn_null_diag_reduced")
    if float(deltas.get("roslyn_disposable_delta", 0.0)) > 0:
        signals.append("roslyn_disposable_leak_reduced")
    if float(deltas.get("roslyn_unassigned_delta", 0.0)) > 0:
        signals.append("roslyn_unassigned_diag_reduced")

    if has_regression_test:
        signals.append("regression_test_cochange")

    issue_hits = list(linked_issue_refs)
    if not issue_hits and commit_message:
        issue_hits = _ISSUE_REF_RE.findall(commit_message)
    if issue_hits:
        signals.append("linked_issue_or_pr")

    has_advisory = bool(_SECURITY_ADVISORY_RE.search(commit_message or "")) or ("SECURITY" in (bug_category or "").upper())
    if has_advisory and src in {"crossvul", "cvefixes"}:
        signals.append("security_advisory_cve")

    cat = (bug_category or "").strip().upper()
    al = added.lower()
    rl = removed.lower()

    # Check category-specific net-positive pattern delta
    pat = _CATEGORY_NET_PATTERNS.get(cat)
    if pat is not None:
        add_cnt = len(pat.findall(added))
        rem_cnt = len(pat.findall(removed))
        if add_cnt > rem_cnt:
            signals.append(f"net_positive_{cat.lower()}")

    # General defensive construct increase (used with regression tests / issue refs / advisories)
    gen_add = len(_GENERAL_DEFENSIVE_RE.findall(added))
    gen_rem = len(_GENERAL_DEFENSIVE_RE.findall(removed))
    if gen_add > gen_rem:
        signals.append("net_positive_defensive_construct")

    # Source-specific deterministic rules
    if src == "inferredbugs":
        if cat == "NULL_DEREFERENCE":
            ok = (
                "roslyn_null_diag_reduced" in signals
                or any(
                    kw in al
                    for kw in ("null", "?.", "??", "isnull", "throwifnull", "argumentnullexception", "trygetvalue", "hasvalue")
                )
                or (" as " in rl and " as " not in al)
            )
            if ok:
                signals.append("inferredbugs_null_fix")
                return VerificationResult("verified", "ok", "high", signals, len(diff), round(changed_ratio, 4), diff_preview)
            return VerificationResult("rejected", "no_null_safety_fix", "low", signals, len(diff), round(changed_ratio, 4), diff_preview)

        if cat == "RESOURCE_LEAK":
            ok = (
                "roslyn_disposable_leak_reduced" in signals
                or any(kw in al for kw in ("using", "dispose", "close(", "disposeasync", "finally"))
                or ("new " in rl and "new " not in al)
            )
            if ok:
                signals.append("inferredbugs_resource_fix")
                return VerificationResult("verified", "ok", "high", signals, len(diff), round(changed_ratio, 4), diff_preview)
            return VerificationResult("rejected", "no_resource_disposal_fix", "low", signals, len(diff), round(changed_ratio, 4), diff_preview)

    if "SECURITY" in cat or src in {"crossvul", "cvefixes"}:
        sec_pat = _CATEGORY_NET_PATTERNS["SECURITY_FIX"]
        sec_ok = len(sec_pat.findall(added)) > len(sec_pat.findall(removed)) or any(
            kw in al
            for kw in (
                "parameter",
                "addwithvalue",
                "encode",
                "escape",
                "escapedatastring",
                "dtdprocessing",
                "prohibit",
                "validate",
                "sanitize",
                "getfullpath",
                "startswith",
                "antiforgery",
                "sha256",
                "aes",
                "tls12",
                "tls13",
            )
        )
        if sec_ok:
            signals.append("security_defensive_fix")
            return VerificationResult("verified", "ok", "high", signals, len(diff), round(changed_ratio, 4), diff_preview)
        return VerificationResult("rejected", "no_security_fix", "low", signals, len(diff), round(changed_ratio, 4), diff_preview)

    if src == "commitpack":
        if f"net_positive_{cat.lower()}" in signals:
            return VerificationResult("verified", "ok", "high", signals, len(diff), round(changed_ratio, 4), diff_preview, resolved_category=cat)
        # If Roslyn directly detected a diagnostic reduction in the snippet, also high-confidence
        if "roslyn_null_diag_reduced" in signals:
            return VerificationResult("verified", "ok_roslyn_delta", "high", signals, len(diff), round(changed_ratio, 4), diff_preview, resolved_category="NULL_DEREFERENCE")
        if "roslyn_disposable_leak_reduced" in signals:
            return VerificationResult("verified", "ok_roslyn_delta", "high", signals, len(diff), round(changed_ratio, 4), diff_preview, resolved_category="RESOURCE_LEAK")
        if "roslyn_unassigned_diag_reduced" in signals:
            return VerificationResult("verified", "ok_roslyn_delta", "high", signals, len(diff), round(changed_ratio, 4), diff_preview, resolved_category="UNINITIALIZED_VALUE")
        # For GENERAL_BUG_FIX or EXCEPTION_HANDLING (e.g. "Fix crash ..."), verify localized net-positive defensive fix
        if cat in {"GENERAL_BUG_FIX", "EXCEPTION_HANDLING"} and len(diff) <= 25 and changed_ratio <= 0.50:
            for alt_cat in (
                "NULL_DEREFERENCE",
                "RESOURCE_LEAK",
                "BOUNDARY_CHECK",
                "CONCURRENCY_DEFECT",
                "SECURITY_FIX",
                "EXCEPTION_HANDLING",
            ):
                alt_pat = _CATEGORY_NET_PATTERNS.get(alt_cat)
                if alt_pat is not None and len(alt_pat.findall(added)) > len(alt_pat.findall(removed)):
                    signals.append(f"net_positive_{alt_cat.lower()}")
                    return VerificationResult(
                        "verified",
                        f"ok_inferred_{alt_cat.lower()}",
                        "high",
                        signals,
                        len(diff),
                        round(changed_ratio, 4),
                        diff_preview,
                        resolved_category=alt_cat,
                    )
        return VerificationResult(
            "rejected",
            f"no_net_positive_{cat.lower()}_fix",
            "low",
            signals,
            len(diff),
            round(changed_ratio, 4),
            diff_preview,
        )

    if src == "github":
        # Strong GitHub evidence: (category net-positive), OR (Roslyn diag reduced),
        # OR (regression test + localized defensive/semantic fix), OR (issue ref + defensive construct)
        if (
            f"net_positive_{cat.lower()}" in signals
            or any(s.startswith("roslyn_") for s in signals)
            or (has_regression_test and len(diff) <= 25 and ("net_positive_defensive_construct" in signals or len(diff) <= 12))
            or ("linked_issue_or_pr" in signals and "net_positive_defensive_construct" in signals)
        ):
            return VerificationResult("verified", "ok", "high", signals, len(diff), round(changed_ratio, 4), diff_preview)
        # Uncertain bug-fix commit with explicit issue/regression test or localized change -> manual review
        if (has_regression_test or "linked_issue_or_pr" in signals or commit_message) and len(diff) <= 20:
            return VerificationResult(
                "manual_review",
                "uncertain_semantic_fix_needs_review",
                "medium",
                signals,
                len(diff),
                round(changed_ratio, 4),
                diff_preview,
            )
        return VerificationResult("rejected", "insufficient_github_evidence", "low", signals, len(diff), round(changed_ratio, 4), diff_preview)

    # Other categories (EXCEPTION_HANDLING, CONCURRENCY_DEFECT, BOUNDARY_CHECK, UNINITIALIZED_VALUE)
    if f"net_positive_{cat.lower()}" in signals or any(s.startswith("roslyn_") for s in signals):
        return VerificationResult("verified", "ok", "high", signals, len(diff), round(changed_ratio, 4), diff_preview)

    if cat == "UNINITIALIZED_VALUE" and any(kw in al for kw in ("= ", "default", "out ")):
        signals.append("initialization_fix")
        return VerificationResult("verified", "ok", "high", signals, len(diff), round(changed_ratio, 4), diff_preview)

    if cat == "CONCURRENCY_DEFECT" and any(
        kw in al for kw in ("lock", "interlocked", "concurrent", "semaphore", "monitor", "volatile", "configureawait", "await ")
    ):
        signals.append("concurrency_fix")
        return VerificationResult("verified", "ok", "high", signals, len(diff), round(changed_ratio, 4), diff_preview)

    if cat == "EXCEPTION_HANDLING" and any(
        kw in al for kw in ("try", "catch", "tryparse", "trygetvalue", "containskey", "hasvalue", "exception", "throw new")
    ):
        signals.append("exception_fix")
        return VerificationResult("verified", "ok", "high", signals, len(diff), round(changed_ratio, 4), diff_preview)

    if cat == "BOUNDARY_CHECK" and any(
        kw in al for kw in (".length", ".count", "< 0", "<= 0", "> 0", ">= 0", "!= 0", "== 0", "min(", "max(", "outofrange", "checked")
    ):
        signals.append("boundary_fix")
        return VerificationResult("verified", "ok", "high", signals, len(diff), round(changed_ratio, 4), diff_preview)

    return VerificationResult("rejected", f"no_{cat.lower()}_fix", "low", signals, len(diff), round(changed_ratio, 4), diff_preview)


def export_manual_review_records(
    records: Iterable[Dict[str, Any]],
    output_path: Path = MANUAL_REVIEW_DIR / "uncertain_samples.csv",
) -> Path:
    """Write uncertain/manual-review candidates to CSV without inserting them into training splits."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    rows = list(records)
    if not rows:
        pd.DataFrame(
            columns=[
                "pair_id",
                "source",
                "repository",
                "commit_id",
                "file_path",
                "entity_name",
                "sample_type",
                "bug_category",
                "reason",
                "evidence_signals",
                "evidence_url",
                "diff_preview",
            ]
        ).to_csv(output_path, index=False)
        return output_path

    df = pd.DataFrame(rows)
    if "pair_id" in df.columns:
        df = df.drop_duplicates(subset=["pair_id"]).reset_index(drop=True)
    df.to_csv(output_path, index=False)
    return output_path
