"""Collector for verified C# bug-fix commits from BigCode CommitPack / CommitPackFT."""

from __future__ import annotations

import argparse
import difflib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from application.config import (
    AUDITED_DATASET_DIR,
    RAW_COMMITPACK_DIR,
    SPLITS_DATA_DIR,
    DatasetConfig,
)
from dataset.collectors.base import BaseCollector
from dataset.preprocessors.csharp_parser import (
    clean_raw_code,
    extract_changed_entities,
    has_meaningful_code_change,
    is_likely_csharp,
    parse_csharp,
)
from dataset.schema import DatasetRecord
from utilities.io_utils import load_dataframe


PERMISSIVE_LICENSES: Set[str] = {
    "mit",
    "apache-2.0",
    "bsd-2-clause",
    "bsd-3-clause",
    "isc",
    "mpl-2.0",
    "unlicense",
    "cc0-1.0",
}

_EXCLUDED_CS_PATH_RE = re.compile(
    r"(?:^|/)(?:test|tests|unit[._-]?tests?|integration[._-]?tests?|spec|specs|"
    r"benchmark|benchmarks|sample|samples|example|examples)/|"
    r"(?:tests?|specs?|designer|assemblyinfo)\.cs$|\.g\.cs$|\.generated\.cs$",
    re.IGNORECASE,
)

_NEGATIVE_COMMIT_RE = re.compile(
    r"\b(merge|revert|refactor|reformat|format(?:ting)?|style|lint|whitespace|typo|"
    r"docs?|documentation|readme|chore|bump|dependency|dependencies|upgrade|"
    r"ci|workflow|release|version|cleanup|clean\s+up|unit\s+test|test\s+only|add\s+tests?)\b",
    re.IGNORECASE,
)

_ACTION_WORD_RE = re.compile(
    r"\b(fix(?:es|ed|ing)?|resolve[sd]?|prevent(?:s|ed|ing)?|avoid(?:s|ed|ing)?|patch(?:es|ed)?|correct(?:s|ed)?|guard\s+against)\b",
    re.IGNORECASE,
)

_CATEGORY_RULES: List[Tuple[str, re.Pattern[str]]] = [
    (
        "NULL_DEREFERENCE",
        re.compile(r"\b(null|nre|nullreferenceexception|null\s*check|nullable|dereference)\b", re.IGNORECASE),
    ),
    (
        "RESOURCE_LEAK",
        re.compile(r"\b(leak|dispose|disposal|using\s+statement|close\s+(?:stream|handle|connection|file)|handle\s+leak)\b", re.IGNORECASE),
    ),
    (
        "CONCURRENCY_DEFECT",
        re.compile(r"\b(race\s+condition|deadlock|thread[\s-]?safe|locking|mutex|semaphore|concurrent|synchronization|configureawait)\b", re.IGNORECASE),
    ),
    (
        "BOUNDARY_CHECK",
        re.compile(r"\b(out\s*of\s*range|indexoutofrange|argumentoutofrange|off[\s-]?by[\s-]?one|overflow|underflow|divide\s*by\s*zero|empty\s+collection|bounds)\b", re.IGNORECASE),
    ),
    (
        "SECURITY_FIX",
        re.compile(r"\b(security|xss|sql\s+injection|sqli|xxe|path\s+traversal|ssrf|csrf|deserializ|certificate\s+validation|cve-\d+)\b", re.IGNORECASE),
    ),
    (
        "EXCEPTION_HANDLING",
        re.compile(r"\b(crash|exception|unhandled|invalidoperation|keynotfound|formatexception|tryparse|argumentexception)\b", re.IGNORECASE),
    ),
]


def classify_commit_defect_category(message: str) -> Optional[str]:
    """Return canonical defect category when commit subject/message shows an unambiguous bug fix."""
    first_line = (message or "").splitlines()[0].strip() if message else ""
    if not first_line or len(first_line) < 12 or len(first_line) > 220:
        return None
    if _NEGATIVE_COMMIT_RE.search(first_line):
        return None
    if not _ACTION_WORD_RE.search(first_line):
        return None
    for cat, pat in _CATEGORY_RULES:
        if pat.search(first_line):
            return cat
    return None


def verify_commitpack_fix_evidence(
    before_code: str,
    after_code: str,
    category: str,
    max_changed_lines: int = 30,
    max_changed_ratio: float = 0.45,
) -> Tuple[bool, str]:
    """Verify deterministic local diff evidence matching the claimed defect category."""
    b_lines = before_code.splitlines()
    c_lines = after_code.splitlines()
    diff_lines = [
        line
        for line in difflib.unified_diff(b_lines, c_lines, lineterm="", n=0)
        if (line.startswith("+") or line.startswith("-"))
        and not line.startswith("+++")
        and not line.startswith("---")
    ]
    if not diff_lines:
        return False, "empty_diff"
    if len(diff_lines) > max_changed_lines:
        return False, "too_many_changed_lines"
    changed_ratio = len(diff_lines) / max(1, len(b_lines) + len(c_lines))
    if changed_ratio > max_changed_ratio:
        return False, "large_rewrite_ratio"

    added = "\n".join(l[1:] for l in diff_lines if l.startswith("+")).lower()
    removed = "\n".join(l[1:] for l in diff_lines if l.startswith("-")).lower()
    if not added.strip() and not removed.strip():
        return False, "blank_diff"

    cat = category.upper()
    if cat == "NULL_DEREFERENCE":
        ok = any(
            kw in added
            for kw in ("null", "?.", "??", "isnull", "throwifnull", "argumentnullexception", "trygetvalue", "if (", "if(")
        ) or (" as " in removed and " as " not in added)
        return (True, "null_guard_added") if ok else (False, "no_null_fix_in_diff")

    if cat == "RESOURCE_LEAK":
        ok = any(kw in added for kw in ("using", "dispose", "close(", "disposeasync", "finally"))
        return (True, "resource_disposal_added") if ok else (False, "no_resource_fix_in_diff")

    if cat == "BOUNDARY_CHECK":
        ok = any(
            kw in added
            for kw in ("length", "count", "< 0", "<= 0", "> 0", ">= 0", "!= 0", "== 0", "if (", "if(", "min(", "max(", "checked", "argumentoutofrange")
        )
        return (True, "boundary_guard_added") if ok else (False, "no_boundary_fix_in_diff")

    if cat == "CONCURRENCY_DEFECT":
        ok = any(
            kw in added
            for kw in ("lock", "interlocked", "concurrent", "semaphore", "monitor", "volatile", "configureawait", "await ")
        )
        return (True, "concurrency_guard_added") if ok else (False, "no_concurrency_fix_in_diff")

    if cat == "SECURITY_FIX":
        ok = any(
            kw in added
            for kw in ("parameter", "addwithvalue", "encode", "escape", "dtdprocessing", "prohibit", "validate", "sanitize", "getfullpath", "startswith")
        )
        return (True, "security_fix_added") if ok else (False, "no_security_fix_in_diff")

    if cat == "EXCEPTION_HANDLING":
        ok = any(
            kw in added
            for kw in ("try", "catch", "tryparse", "trygetvalue", "throw new", "if (", "if(", "null", "containskey", "hasvalue")
        )
        return (True, "exception_guard_added") if ok else (False, "no_exception_fix_in_diff")

    return False, "unknown_category"


def load_excluded_test_repo_keys() -> Tuple[Set[str], Set[str]]:
    """Load exact lowercased repo names and short tails from held-out test splits."""
    full_names: Set[str] = set()
    short_tails: Set[str] = set()
    for sp_dir in (AUDITED_DATASET_DIR / "splits", SPLITS_DATA_DIR):
        test_base = sp_dir / "test"
        if test_base.with_suffix(".parquet").exists() or test_base.with_suffix(".csv").exists():
            try:
                df = load_dataframe(test_base)
                for repo in df["repository"].astype(str).tolist():
                    norm = repo.strip().lower()
                    if norm:
                        full_names.add(norm)
                        short_tails.add(norm.split("/")[-1])
            except Exception:
                continue
    return full_names, short_tails


def _parse_repo_candidates(repos_field: Any) -> List[str]:
    if not repos_field:
        return []
    if isinstance(repos_field, list):
        raw_items = [str(x).strip() for x in repos_field]
    else:
        raw_items = [x.strip() for x in str(repos_field).split(",")]
    return [r for r in raw_items if r]


class CommitPackCSharpCollector(BaseCollector):
    """Streams permissively licensed, diff-verified C# bug fixes from BigCode CommitPack."""

    source_name = "commitpack"
    DEFAULT_HF_PATHS: Tuple[str, ...] = (
        "datasets/bigcode/commitpackft/data/c#/data.jsonl",
        "datasets/bigcode/commitpack/data/c#/c#-0001.jsonl",
        "datasets/bigcode/commitpack/data/c#/c#-0002.jsonl",
        "datasets/bigcode/commitpack/data/c#/c#-0003.jsonl",
        "datasets/bigcode/commitpack/data/c#/c#-0004.jsonl",
        "datasets/bigcode/commitpack/data/c#/c#-0005.jsonl",
        "datasets/bigcode/commitpack/data/c#/c#-0006.jsonl",
        "datasets/bigcode/commitpack/data/c#/c#-0007.jsonl",
        "datasets/bigcode/commitpack/data/c#/c#-0008.jsonl",
        "datasets/bigcode/commitpack/data/c#/c#-0009.jsonl",
    )

    def __init__(
        self,
        raw_dir: Path = RAW_COMMITPACK_DIR,
        config: DatasetConfig | None = None,
    ) -> None:
        super().__init__(raw_dir=raw_dir, config=config)

    @staticmethod
    def is_valid_production_cs_path(file_path: str) -> bool:
        fp = (file_path or "").strip()
        return fp.lower().endswith(".cs") and not bool(_EXCLUDED_CS_PATH_RE.search(fp))

    @staticmethod
    def _is_excluded_repo(
        repo_candidates: List[str],
        excluded_full: Set[str],
        excluded_tails: Set[str],
    ) -> bool:
        for cand in repo_candidates:
            low = cand.lower()
            tail = low.split("/")[-1]
            if low in excluded_full or tail in excluded_tails:
                return True
        return False

    def collect(
        self,
        target_pairs: int = 850,
        limit: Optional[int] = None,
        force: bool = False,
        hf_paths: Optional[Tuple[str, ...]] = None,
        max_lines_per_shard: int = 45000,
    ) -> Dict[str, Any]:
        """Collect verified C# bug-fix pairs from CommitPack shards on HuggingFace Hub."""
        existing_records = [] if force else self.load_cached_records()
        prev_state = {} if force else (self.load_state() or {})
        scanned_shards: Set[str] = set(prev_state.get("scanned_shards", []))
        target_rec_count = limit if limit is not None else target_pairs * 2

        if existing_records and len(existing_records) >= target_rec_count and not force:
            stats = dict(prev_state)
            stats["source"] = self.source_name
            stats["status"] = "cached"
            stats["total_records"] = len(existing_records)
            return stats

        from huggingface_hub import HfFileSystem

        fs = HfFileSystem()
        excluded_full, excluded_tails = load_excluded_test_repo_keys()
        shards = hf_paths or self.DEFAULT_HF_PATHS

        records: List[Dict[str, Any]] = list(existing_records)
        seen_commits: Set[str] = {str(r.get("commit_id") or "") for r in records if r.get("commit_id")}
        tail_to_canonical_repo: Dict[str, str] = {}
        for r in records:
            repo_s = str(r.get("repository") or "")
            if repo_s:
                tail_to_canonical_repo.setdefault(repo_s.split("/")[-1].lower(), repo_s)
        pairs_collected = len(records) // 2
        lines_scanned = int(prev_state.get("lines_scanned", 0))
        skipped_excluded_repo = int(prev_state.get("skipped_excluded_test_repos", 0))
        skipped_no_diff_evidence = int(prev_state.get("skipped_no_diff_evidence", 0))
        category_counts: Dict[str, int] = dict(prev_state.get("category_counts", {}))

        max_records = target_rec_count

        for shard_path in shards:
            if len(records) >= max_records:
                break
            if shard_path in scanned_shards:
                continue
            self.logger.info(f"Streaming CommitPack shard: {shard_path}")
            try:
                handle = fs.open(shard_path, "r", encoding="utf-8")
            except Exception as exc:
                self.logger.warning(f"Could not open shard {shard_path}: {exc}")
                continue

            try:
                for line_idx, line in enumerate(handle):
                    if line_idx >= max_lines_per_shard or len(records) >= max_records:
                        break
                    lines_scanned += 1
                    try:
                        row = json.loads(line)
                    except Exception:
                        continue

                    lic = str(row.get("license") or "").strip().lower()
                    if lic not in PERMISSIVE_LICENSES:
                        continue

                    fpath = str(row.get("new_file") or row.get("old_file") or "").strip()
                    if not self.is_valid_production_cs_path(fpath):
                        continue

                    subj = str(row.get("subject") or row.get("message") or "")
                    category = classify_commit_defect_category(subj)
                    if category is None:
                        continue

                    commit_sha = str(row.get("commit") or "").strip()
                    if not commit_sha or commit_sha in seen_commits:
                        continue

                    repo_cands = _parse_repo_candidates(row.get("repos"))
                    if not repo_cands:
                        continue
                    if self._is_excluded_repo(repo_cands, excluded_full, excluded_tails):
                        skipped_excluded_repo += 1
                        continue

                    old_code = clean_raw_code(str(row.get("old_contents") or ""))
                    new_code = clean_raw_code(str(row.get("new_contents") or ""))
                    if (
                        not old_code
                        or not new_code
                        or old_code == new_code
                        or len(old_code) > 25000
                        or len(new_code) > 25000
                    ):
                        continue
                    if not (is_likely_csharp(old_code) and is_likely_csharp(new_code)):
                        continue

                    # Canonicalize repository name across forks of the same project
                    sorted_cands = sorted(repo_cands, key=lambda r: (len(r), r.lower()))
                    primary = sorted_cands[0]
                    tail = primary.split("/")[-1].lower()
                    canonical_repo = tail_to_canonical_repo.setdefault(tail, primary)

                    changed_methods = extract_changed_entities(old_code, new_code, entity_type="Method")
                    extracted_any = False

                    for m_idx, (b_ent, a_ent) in enumerate(changed_methods):
                        if len(records) >= max_records:
                            break
                        if not (
                            self.config.min_chars <= len(b_ent.code) <= self.config.max_chars
                            and self.config.min_chars <= len(a_ent.code) <= self.config.max_chars
                        ):
                            continue
                        if not has_meaningful_code_change(b_ent.code, a_ent.code):
                            continue
                        ok_diff, _ = verify_commitpack_fix_evidence(b_ent.code, a_ent.code, category)
                        if not ok_diff:
                            skipped_no_diff_evidence += 1
                            continue
                        pb = parse_csharp(b_ent.code)
                        pa = parse_csharp(a_ent.code)
                        if pb.error_ratio > self.config.max_syntax_error_ratio or pa.error_ratio > self.config.max_syntax_error_ratio:
                            continue

                        pair_id = f"commitpack::{commit_sha[:12]}::{Path(fpath).stem}::m{m_idx}"
                        b_id = f"{pair_id}::bugged"
                        a_id = f"{pair_id}::clean"
                        records.append(
                            DatasetRecord(
                                sample_id=b_id,
                                source=self.source_name,
                                repository=canonical_repo,
                                commit_id=commit_sha,
                                file_path=fpath,
                                code=b_ent.code,
                                label=1,
                                bug_category=category,
                                sample_type="Method",
                                parent_sample_id=pair_id,
                                license=lic,
                                label_confidence="high",
                                pair_id=pair_id,
                                is_security_focused=(category == "SECURITY_FIX"),
                            ).to_dict()
                        )
                        records.append(
                            DatasetRecord(
                                sample_id=a_id,
                                source=self.source_name,
                                repository=canonical_repo,
                                commit_id=commit_sha,
                                file_path=fpath,
                                code=a_ent.code,
                                label=0,
                                bug_category="NONE",
                                sample_type="Method",
                                parent_sample_id=b_id,
                                license=lic,
                                label_confidence="high",
                                pair_id=pair_id,
                                is_security_focused=(category == "SECURITY_FIX"),
                            ).to_dict()
                        )
                        pairs_collected += 1
                        category_counts[category] = category_counts.get(category, 0) + 1
                        extracted_any = True
                        break  # Keep at most 1 clean method pair per commit for repo diversity

                    if not extracted_any and len(records) < max_records:
                        changed_classes = extract_changed_entities(old_code, new_code, entity_type="Class")
                        for c_idx, (b_cls, a_cls) in enumerate(changed_classes):
                            if not (
                                self.config.min_chars <= len(b_cls.code) <= self.config.max_chars
                                and self.config.min_chars <= len(a_cls.code) <= self.config.max_chars
                            ):
                                continue
                            if not has_meaningful_code_change(b_cls.code, a_cls.code):
                                continue
                            ok_diff, _ = verify_commitpack_fix_evidence(b_cls.code, a_cls.code, category)
                            if not ok_diff:
                                skipped_no_diff_evidence += 1
                                continue
                            pair_id = f"commitpack::{commit_sha[:12]}::{Path(fpath).stem}::c{c_idx}"
                            b_id = f"{pair_id}::bugged"
                            a_id = f"{pair_id}::clean"
                            records.append(
                                DatasetRecord(
                                    sample_id=b_id,
                                    source=self.source_name,
                                    repository=canonical_repo,
                                    commit_id=commit_sha,
                                    file_path=fpath,
                                    code=b_cls.code,
                                    label=1,
                                    bug_category=category,
                                    sample_type="Class",
                                    parent_sample_id=pair_id,
                                    license=lic,
                                    label_confidence="high",
                                    pair_id=pair_id,
                                    is_security_focused=(category == "SECURITY_FIX"),
                                ).to_dict()
                            )
                            records.append(
                                DatasetRecord(
                                    sample_id=a_id,
                                    source=self.source_name,
                                    repository=canonical_repo,
                                    commit_id=commit_sha,
                                    file_path=fpath,
                                    code=a_cls.code,
                                    label=0,
                                    bug_category="NONE",
                                    sample_type="Class",
                                    parent_sample_id=b_id,
                                    license=lic,
                                    label_confidence="high",
                                    pair_id=pair_id,
                                    is_security_focused=(category == "SECURITY_FIX"),
                                ).to_dict()
                            )
                            pairs_collected += 1
                            category_counts[category] = category_counts.get(category, 0) + 1
                            extracted_any = True
                            break

                    if extracted_any:
                        seen_commits.add(commit_sha)
            finally:
                handle.close()
                scanned_shards.add(shard_path)
                self.save_results(records, {
                    "source": self.source_name,
                    "lines_scanned": lines_scanned,
                    "pairs_collected": pairs_collected,
                    "total_records": len(records),
                    "scanned_shards": sorted(scanned_shards),
                    "skipped_excluded_test_repos": skipped_excluded_repo,
                    "skipped_no_diff_evidence": skipped_no_diff_evidence,
                    "category_counts": category_counts,
                })
                self.save_state({
                    "source": self.source_name,
                    "lines_scanned": lines_scanned,
                    "pairs_collected": pairs_collected,
                    "total_records": len(records),
                    "scanned_shards": sorted(scanned_shards),
                    "skipped_excluded_test_repos": skipped_excluded_repo,
                    "skipped_no_diff_evidence": skipped_no_diff_evidence,
                    "category_counts": category_counts,
                })

        stats = {
            "source": self.source_name,
            "status": "completed",
            "lines_scanned": lines_scanned,
            "pairs_collected": pairs_collected,
            "total_records": len(records),
            "unique_repositories": len({r["repository"] for r in records}),
            "skipped_excluded_test_repos": skipped_excluded_repo,
            "skipped_no_diff_evidence": skipped_no_diff_evidence,
            "category_counts": category_counts,
            "scanned_shards": sorted(scanned_shards),
        }
        self.save_results(records, stats)
        self.save_state(stats)
        self.logger.info(
            f"CommitPack collection complete: {len(records)} records ({pairs_collected} pairs, "
            f"{stats['unique_repositories']} repos, scanned {lines_scanned} lines)."
        )
        return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Collect verified C# bug-fix pairs from BigCode CommitPack.")
    parser.add_argument("--target-pairs", type=int, default=1050)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--max-lines-per-shard", type=int, default=45000)
    args = parser.parse_args()
    collector = CommitPackCSharpCollector()
    res = collector.collect(
        target_pairs=args.target_pairs,
        limit=args.limit,
        force=args.force,
        max_lines_per_shard=args.max_lines_per_shard,
    )
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
