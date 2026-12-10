"""Collector for verified C# bug-fix commits from BigCode CommitPack / CommitPackFT."""

from __future__ import annotations

import argparse
import json
import re
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple
from urllib.parse import quote

import requests

from application.config import (
    BENCHMARKS_DIR,
    RAW_COMMITPACK_DIR,
    SPLITS_DATA_DIR,
    TEMP_DIR,
    DatasetConfig,
)
from dataset.collectors.base import BaseCollector
from dataset.preprocessors.csharp_parser import (
    clean_raw_code,
    extract_classes,
    extract_methods,
    is_likely_csharp,
    parse_csharp,
)
from dataset.preprocessors.roslyn_pair_extractor import extract_aligned_pairs_batch
from dataset.schema import DatasetRecord
from dataset.validators.label_verifier import verify_bugfix_pair
from dataset.validators.provenance import (
    canonicalize_repo_family,
    load_baseline_benchmark_exclusions,
    now_utc_iso,
)
from utilities.io_utils import load_dataframe, read_jsonl, sha256_text, write_jsonl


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

_SIBLING_CONSTRUCT_RE = re.compile(
    r"\b(using|Dispose|null|try|catch|lock|Stream|Reader|Writer|Connection|Client|Task|async|if\s*\()\b"
)

_GENERAL_DEFENSIVE_HINT_RE = re.compile(
    r"(null|\?\.|\?\?|\busing\b|\.dispose|\.close\(|finally\s*\{|\btry\s*\{|\bcatch\s*[\(\{]|"
    r"tryparse|trygetvalue|containskey|\.length\b|\.count\b|outofrange|math\.clamp|\block\s*\(|"
    r"configureawait|interlocked|semaphore|concurrent|volatile|sqlparameter|addwithvalue|"
    r"encode|escape|prohibit|getfullpath|antiforgery|throwifnull|argument\w*exception)",
    re.IGNORECASE,
)


def _build_all_commitpack_hf_paths() -> Tuple[str, ...]:
    paths = ["datasets/bigcode/commitpackft/data/c#/data.jsonl"]
    for idx in range(1, 67):
        paths.append(f"datasets/bigcode/commitpack/data/c#/c#-{idx:04d}.jsonl")
    return tuple(paths)


_DEFECT_HINT_RE = re.compile(
    r"\b(bug|issue|error|fail(?:s|ed|ing|ure)?|crash(?:es|ed|ing)?|wrong|broken|incorrect|"
    r"hang(?:s|ing)?|freeze|exception|null|nre|leak|dispose|race|deadlock|overflow|bounds|"
    r"missing|prevent|invalid|fix)\b|#\d+",
    re.IGNORECASE,
)


def classify_commit_defect_category(message: str) -> Optional[str]:
    """Return canonical defect category when commit subject/message shows an unambiguous bug fix."""
    first_line = (message or "").splitlines()[0].strip() if message else ""
    if not first_line or len(first_line) < 12 or len(first_line) > 240:
        return None
    if _NEGATIVE_COMMIT_RE.search(first_line):
        return None
    if not _ACTION_WORD_RE.search(first_line):
        return None
    for cat, pat in _CATEGORY_RULES:
        if pat.search(first_line):
            return cat
    return None


def detect_commitpack_candidate_category(message: str) -> Optional[str]:
    """Return specific category or GENERAL_BUG_FIX when subject signals a bug fix without noise."""
    cat = classify_commit_defect_category(message)
    if cat is not None:
        return cat
    first_line = (message or "").splitlines()[0].strip() if message else ""
    if not first_line or len(first_line) < 12 or len(first_line) > 240:
        return None
    if _NEGATIVE_COMMIT_RE.search(first_line):
        return None
    if _ACTION_WORD_RE.search(first_line) and _DEFECT_HINT_RE.search(first_line):
        return "GENERAL_BUG_FIX"
    return None


def verify_commitpack_fix_evidence(
    before_code: str,
    after_code: str,
    category: str,
    max_changed_lines: int = 35,
    max_changed_ratio: float = 0.55,
    roslyn_deltas: Optional[Dict[str, float]] = None,
) -> Tuple[bool, str]:
    """Verify deterministic local diff evidence matching the claimed defect category."""
    res = verify_bugfix_pair(
        before_code=before_code,
        after_code=after_code,
        bug_category=category,
        source="commitpack",
        roslyn_deltas=roslyn_deltas,
        max_diff_lines_commit=max_changed_lines,
        max_changed_ratio=max_changed_ratio,
    )
    return res.is_verified, res.reason


def load_excluded_test_repo_keys() -> Tuple[Set[str], Set[str]]:
    """Load exact lowercased repo names and repo families from preserved benchmark and held-out test splits."""
    ex = load_baseline_benchmark_exclusions()
    full_names: Set[str] = set(ex["repositories"])
    families: Set[str] = set(ex["repo_families"])
    for test_base in (BENCHMARKS_DIR / "baseline_test_280", SPLITS_DATA_DIR / "test"):
        if test_base.with_suffix(".parquet").exists() or test_base.with_suffix(".csv").exists():
            try:
                df = load_dataframe(test_base)
                for repo in df["repository"].astype(str).tolist():
                    norm = repo.strip().lower()
                    if norm:
                        full_names.add(norm)
                        families.add(canonicalize_repo_family(norm))
            except Exception:
                continue
    return full_names, {f for f in families if f}


def _parse_repo_candidates(repos_field: Any) -> List[str]:
    if not repos_field:
        return []
    if isinstance(repos_field, list):
        raw_items = [str(x).strip() for x in repos_field]
    else:
        raw_items = [x.strip() for x in str(repos_field).split(",")]
    return [r for r in raw_items if r]


def _hf_resolve_url(shard_path: str) -> str:
    # shard_path format: datasets/<org>/<repo>/<rel_path>
    parts = shard_path.split("/", 3)
    if len(parts) == 4 and parts[0] == "datasets":
        return f"https://huggingface.co/datasets/{parts[1]}/{parts[2]}/resolve/main/{quote(parts[3], safe='/')}"
    return ""


class CommitPackCSharpCollector(BaseCollector):
    """Collects permissively licensed, Roslyn-aligned & diff-verified C# bug fixes from CommitPack."""

    source_name = "commitpack"
    DEFAULT_HF_PATHS: Tuple[str, ...] = _build_all_commitpack_hf_paths()

    def __init__(
        self,
        raw_dir: Path = RAW_COMMITPACK_DIR,
        temp_shards_dir: Path = TEMP_DIR / "commitpack_shards",
        config: DatasetConfig | None = None,
    ) -> None:
        super().__init__(raw_dir=raw_dir, config=config)
        self.temp_shards_dir = Path(temp_shards_dir)
        self.temp_shards_dir.mkdir(parents=True, exist_ok=True)
        self.siblings_path = self.raw_dir / "clean_siblings.jsonl"

    @staticmethod
    def is_valid_production_cs_path(file_path: str) -> bool:
        fp = (file_path or "").strip()
        return fp.lower().endswith(".cs") and not bool(_EXCLUDED_CS_PATH_RE.search(fp))

    @staticmethod
    def _is_excluded_repo(
        repo_candidates: List[str],
        excluded_full: Set[str],
        excluded_families: Set[str],
    ) -> bool:
        for cand in repo_candidates:
            low = cand.lower()
            fam = canonicalize_repo_family(low)
            if low in excluded_full or (fam and fam in excluded_families):
                return True
        return False

    def _download_shard_to_temp(self, shard_path: str, target_name: str = "active_shard.jsonl") -> Path:
        """Download a single HuggingFace shard via streaming HTTP into 3_Temporal/commitpack_shards/."""
        url = _hf_resolve_url(shard_path)
        active_path = self.temp_shards_dir / target_name
        part_path = self.temp_shards_dir / f"{target_name}.part"
        if part_path.exists():
            part_path.unlink()
        if active_path.exists():
            active_path.unlink()

        last_exc: Exception | None = None
        for attempt in range(1, 4):
            try:
                with requests.get(url, stream=True, timeout=(15, 90)) as resp:
                    resp.raise_for_status()
                    with open(part_path, "wb") as out_f:
                        for chunk in resp.iter_content(chunk_size=1024 * 256):
                            if chunk:
                                out_f.write(chunk)
                part_path.replace(active_path)
                return active_path
            except Exception as exc:
                last_exc = exc
                self.logger.warning(f"Shard download attempt {attempt}/3 failed for {shard_path}: {exc}")
                if part_path.exists():
                    part_path.unlink()
        raise ConnectionError(f"Failed to download {shard_path}: {last_exc}")

    @staticmethod
    def _harvest_clean_sibling(
        new_code: str,
        excluded_codes: Set[str],
        canonical_repo: str,
        repo_family: str,
        repo_url: str,
        commit_sha: str,
        fpath: str,
        lic: str,
    ) -> Optional[Dict[str, Any]]:
        """Harvest up to 1 untouched, syntax-valid sibling method/class from the fixed file."""
        for m_ent in extract_methods(new_code):
            c = m_ent.code.strip()
            if c in excluded_codes or not (80 <= len(c) <= 3500 and 3 <= len(c.splitlines()) <= 120):
                continue
            if not _SIBLING_CONSTRUCT_RE.search(c):
                continue
            if not parse_csharp(c).syntax_valid:
                continue
            eh = sha256_text(c)
            return {
                "sample_id": f"commitpack::{commit_sha[:12]}::sib_{eh[:10]}",
                "source": "commitpack",
                "repository": canonical_repo,
                "repo_family": repo_family,
                "repository_url": repo_url,
                "commit_id": f"clean_sib_{commit_sha[:12]}",
                "parent_commit_sha": "",
                "fixed_commit_sha": commit_sha,
                "file_path": fpath,
                "entity_name": m_ent.name,
                "code": c,
                "label": 0,
                "bug_category": "NONE",
                "sample_type": "Method",
                "parent_sample_id": "",
                "license": lic,
                "label_confidence": "high",
                "pair_id": f"commitpack::{commit_sha[:12]}::{Path(fpath).stem}",
                "syntax_valid": True,
                "is_security_focused": False,
                "evidence_source": "commitpack_clean_sibling",
                "evidence_url": f"{repo_url}/commit/{commit_sha}",
                "evidence_signals": "untouched_method_in_fixed_file",
                "extracted_at_utc": now_utc_iso(),
                "verification_status": "verified",
            }
        for c_ent in extract_classes(new_code):
            c = c_ent.code.strip()
            if any(ex in c for ex in excluded_codes if len(ex) >= 20):
                continue
            if not (120 <= len(c) <= 3500 and 5 <= len(c.splitlines()) <= 120):
                continue
            if not parse_csharp(c).syntax_valid:
                continue
            eh = sha256_text(c)
            return {
                "sample_id": f"commitpack::{commit_sha[:12]}::sibc_{eh[:10]}",
                "source": "commitpack",
                "repository": canonical_repo,
                "repo_family": repo_family,
                "repository_url": repo_url,
                "commit_id": f"clean_sib_{commit_sha[:12]}",
                "parent_commit_sha": "",
                "fixed_commit_sha": commit_sha,
                "file_path": fpath,
                "entity_name": c_ent.name,
                "code": c,
                "label": 0,
                "bug_category": "NONE",
                "sample_type": "Class",
                "parent_sample_id": "",
                "license": lic,
                "label_confidence": "high",
                "pair_id": f"commitpack::{commit_sha[:12]}::{Path(fpath).stem}",
                "syntax_valid": True,
                "is_security_focused": False,
                "evidence_source": "commitpack_clean_sibling",
                "evidence_url": f"{repo_url}/commit/{commit_sha}",
                "evidence_signals": "untouched_class_in_fixed_file",
                "extracted_at_utc": now_utc_iso(),
                "verification_status": "verified",
            }
        return None

    def _process_candidate_batch(
        self,
        candidates: List[Dict[str, Any]],
        records: List[Dict[str, Any]],
        siblings: List[Dict[str, Any]],
        seen_commits: Set[str],
        seen_ids: Set[str],
        category_counts: Dict[str, int],
        rejected_counts: Dict[str, int],
        max_records: int,
    ) -> int:
        if not candidates or len(records) >= max_records:
            return 0

        batch_inputs = [
            (c["batch_key"], c["old_code"], c["new_code"]) for c in candidates
        ]
        extracted_map = extract_aligned_pairs_batch(
            batch_inputs,
            min_chars=self.config.min_chars,
            max_chars=self.config.max_chars,
            batch_size=80,
        )

        added_pairs = 0
        for cand in candidates:
            if len(records) >= max_records:
                break
            sha = cand["commit_sha"]
            if sha in seen_commits:
                continue
            res = extracted_map.get(cand["batch_key"], {"pairs": [], "rejected": []})
            for rej in res.get("rejected", []):
                rkey = str(rej.get("reason") or "extractor_rejected")
                rejected_counts[rkey] = rejected_counts.get(rkey, 0) + 1

            kept_method = False
            kept_class = False
            excluded_for_sib: Set[str] = set()

            for idx, ep in enumerate(res.get("pairs", [])):
                if len(records) >= max_records:
                    break
                if ep.sample_type == "Method" and kept_method:
                    continue
                if ep.sample_type == "Class" and kept_class:
                    continue

                pb = parse_csharp(ep.before_code)
                pa = parse_csharp(ep.after_code)
                if (
                    pb.error_ratio > self.config.max_syntax_error_ratio
                    or pa.error_ratio > self.config.max_syntax_error_ratio
                ):
                    rejected_counts["syntax_error_ratio"] = rejected_counts.get("syntax_error_ratio", 0) + 1
                    continue

                ver = verify_bugfix_pair(
                    before_code=ep.before_code,
                    after_code=ep.after_code,
                    bug_category=cand["category"],
                    source=self.source_name,
                    commit_message=cand["subject"],
                    roslyn_deltas={
                        "roslyn_null_diag_delta": ep.roslyn_null_diag_delta,
                        "roslyn_disposable_delta": ep.roslyn_disposable_delta,
                        "roslyn_unassigned_delta": ep.roslyn_unassigned_delta,
                    },
                )
                if not ver.is_verified:
                    rejected_counts[ver.reason] = rejected_counts.get(ver.reason, 0) + 1
                    continue

                resolved_cat = ver.resolved_category or cand["category"]
                if resolved_cat == "GENERAL_BUG_FIX":
                    rejected_counts["unresolved_general_category"] = rejected_counts.get("unresolved_general_category", 0) + 1
                    continue

                tag = "m" if ep.sample_type == "Method" else "c"
                pair_id = f"commitpack::{sha[:12]}::{Path(cand['fpath']).stem}::{tag}{idx}"
                b_id = f"{pair_id}::bugged"
                a_id = f"{pair_id}::clean"
                if b_id in seen_ids:
                    continue

                ev_str = ",".join(ver.evidence_signals)
                ts_now = now_utc_iso()
                common_kw = dict(
                    source=self.source_name,
                    repository=cand["canonical_repo"],
                    commit_id=sha,
                    file_path=cand["fpath"],
                    sample_type=ep.sample_type,
                    license=cand["license"],
                    label_confidence="high",
                    pair_id=pair_id,
                    is_security_focused=(resolved_cat == "SECURITY_FIX"),
                    repository_url=cand["repo_url"],
                    repo_family=cand["repo_family"],
                    parent_commit_sha="",
                    fixed_commit_sha=sha,
                    entity_name=ep.entity_name,
                    evidence_source="commitpack_github_commit",
                    evidence_url=f"{cand['repo_url']}/commit/{sha}",
                    evidence_signals=ev_str,
                    extracted_at_utc=ts_now,
                    verification_status="verified",
                )
                records.append(
                    DatasetRecord(
                        sample_id=b_id,
                        code=ep.before_code,
                        label=1,
                        bug_category=resolved_cat,
                        parent_sample_id=pair_id,
                        syntax_valid=pb.syntax_valid,
                        **common_kw,
                    ).to_dict()
                )
                records.append(
                    DatasetRecord(
                        sample_id=a_id,
                        code=ep.after_code,
                        label=0,
                        bug_category="NONE",
                        parent_sample_id=b_id,
                        syntax_valid=pa.syntax_valid,
                        **common_kw,
                    ).to_dict()
                )
                seen_ids.update({b_id, a_id})
                excluded_for_sib.update({ep.before_code.strip(), ep.after_code.strip()})
                category_counts[resolved_cat] = category_counts.get(resolved_cat, 0) + 1
                added_pairs += 1
                if ep.sample_type == "Method":
                    kept_method = True
                else:
                    kept_class = True

            if kept_method or kept_class:
                seen_commits.add(sha)
                sib = self._harvest_clean_sibling(
                    new_code=cand["new_code"],
                    excluded_codes=excluded_for_sib,
                    canonical_repo=cand["canonical_repo"],
                    repo_family=cand["repo_family"],
                    repo_url=cand["repo_url"],
                    commit_sha=sha,
                    fpath=cand["fpath"],
                    lic=cand["license"],
                )
                if sib is not None:
                    siblings.append(sib)

        return added_pairs

    def collect(
        self,
        target_pairs: int = 6500,
        limit: Optional[int] = None,
        force: bool = False,
        hf_paths: Optional[Tuple[str, ...]] = None,
        max_lines_per_shard: int = 120000,
        max_shards: Optional[int] = None,
        use_direct_http: bool = True,
    ) -> Dict[str, Any]:
        """Collect verified C# bug-fix pairs incrementally across CommitPack shards."""
        existing_records = [] if force else self.load_cached_records()
        existing_siblings = [] if (force or not self.siblings_path.exists()) else read_jsonl(self.siblings_path)
        prev_state = {} if force else (self.load_state() or {})
        scanned_shards: Set[str] = set(prev_state.get("scanned_shards", []))
        target_rec_count = limit if limit is not None else target_pairs * 2

        if existing_records and len(existing_records) >= target_rec_count and not force:
            stats = dict(prev_state)
            stats["source"] = self.source_name
            stats["status"] = "cached"
            stats["total_records"] = len(existing_records)
            return stats

        excluded_full, excluded_families = load_excluded_test_repo_keys()
        shards = list(hf_paths or self.DEFAULT_HF_PATHS)

        records: List[Dict[str, Any]] = list(existing_records)
        siblings: List[Dict[str, Any]] = list(existing_siblings)
        seen_commits: Set[str] = {
            str(r.get("commit_id") or "") for r in records if r.get("commit_id")
        }
        seen_ids: Set[str] = {str(r.get("sample_id") or "") for r in records}
        family_to_canonical_repo: Dict[str, str] = {}
        for r in records:
            repo_s = str(r.get("repository") or "")
            if repo_s:
                fam = str(r.get("repo_family") or canonicalize_repo_family(repo_s))
                if fam:
                    family_to_canonical_repo.setdefault(fam, repo_s)

        pairs_collected = len(records) // 2
        lines_scanned = int(prev_state.get("lines_scanned", 0))
        skipped_excluded_repo = int(prev_state.get("skipped_excluded_test_repos", 0))
        category_counts: Dict[str, int] = dict(prev_state.get("category_counts", {}))
        rejected_counts: Dict[str, int] = dict(prev_state.get("rejected_counts", {}))

        pending_shards = [s for s in shards if s not in scanned_shards]
        if max_shards is not None:
            pending_shards = pending_shards[:max_shards]

        def _start_prefetch(executor: ThreadPoolExecutor, spath: str) -> Optional[Future[Path]]:
            if use_direct_http and _hf_resolve_url(spath):
                safe_fname = f"prefetch_{spath.split('/')[-1].replace('#', '_')}"
                return executor.submit(self._download_shard_to_temp, spath, safe_fname)
            return None

        with ThreadPoolExecutor(max_workers=1) as prefetch_pool:
            next_future: Optional[Future[Path]] = (
                _start_prefetch(prefetch_pool, pending_shards[0]) if pending_shards else None
            )

            for idx_s, shard_path in enumerate(pending_shards):
                if len(records) >= target_rec_count:
                    if next_future is not None:
                        try:
                            p_cancel = next_future.result(timeout=5)
                            if p_cancel.exists():
                                p_cancel.unlink()
                        except Exception:
                            pass
                    break

                self.logger.info(f"Processing CommitPack shard: {shard_path}")
                temp_file: Optional[Path] = None
                handle = None
                try:
                    if next_future is not None:
                        temp_file = next_future.result()
                        next_future = None
                        if idx_s + 1 < len(pending_shards):
                            next_future = _start_prefetch(prefetch_pool, pending_shards[idx_s + 1])
                        handle = open(temp_file, "r", encoding="utf-8", errors="replace")
                    elif use_direct_http and _hf_resolve_url(shard_path):
                        temp_file = self._download_shard_to_temp(shard_path)
                        handle = open(temp_file, "r", encoding="utf-8", errors="replace")
                    else:
                        from huggingface_hub import HfFileSystem

                        handle = HfFileSystem().open(shard_path, "r", encoding="utf-8")
                except Exception as exc:
                    self.logger.warning(f"Could not acquire shard {shard_path}: {exc}")
                    if temp_file and temp_file.exists():
                        temp_file.unlink()
                    if idx_s + 1 < len(pending_shards) and next_future is None:
                        next_future = _start_prefetch(prefetch_pool, pending_shards[idx_s + 1])
                    continue

                candidates_buf: List[Dict[str, Any]] = []
                try:
                    for line_idx, line in enumerate(handle):
                        if line_idx >= max_lines_per_shard or len(records) >= target_rec_count:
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
                        category = detect_commitpack_candidate_category(subj)
                        if category is None:
                            continue

                        commit_sha = str(row.get("commit") or "").strip()
                        if not commit_sha or commit_sha in seen_commits:
                            continue

                        repo_cands = _parse_repo_candidates(row.get("repos"))
                        if not repo_cands:
                            continue
                        if self._is_excluded_repo(repo_cands, excluded_full, excluded_families):
                            skipped_excluded_repo += 1
                            continue

                        old_code = clean_raw_code(str(row.get("old_contents") or ""))
                        new_code = clean_raw_code(str(row.get("new_contents") or ""))
                        if (
                            not old_code
                            or not new_code
                            or old_code == new_code
                            or len(old_code) > 30000
                            or len(new_code) > 30000
                        ):
                            continue
                        if not (is_likely_csharp(old_code) and is_likely_csharp(new_code)):
                            continue
                        if category == "GENERAL_BUG_FIX":
                            # Fast line-diff check before expensive Roslyn compilation
                            old_set = set(old_code.splitlines())
                            added_text = "\n".join(ln for ln in new_code.splitlines() if ln not in old_set)
                            if not _GENERAL_DEFENSIVE_HINT_RE.search(added_text):
                                rejected_counts["prefilter_no_defensive_addition"] = (
                                    rejected_counts.get("prefilter_no_defensive_addition", 0) + 1
                                )
                                continue

                        sorted_cands = sorted(repo_cands, key=lambda r: (len(r), r.lower()))
                        primary = sorted_cands[0]
                        fam = canonicalize_repo_family(primary)
                        canonical_repo = family_to_canonical_repo.setdefault(fam, primary) if fam else primary
                        repo_url = f"https://github.com/{canonical_repo}" if "/" in canonical_repo else ""

                        candidates_buf.append(
                            {
                                "batch_key": f"{commit_sha[:12]}::{line_idx}",
                                "commit_sha": commit_sha,
                                "canonical_repo": canonical_repo,
                                "repo_family": fam,
                                "repo_url": repo_url,
                                "fpath": fpath,
                                "subject": subj,
                                "category": category,
                                "license": lic,
                                "old_code": old_code,
                                "new_code": new_code,
                            }
                        )

                        if len(candidates_buf) >= 100:
                            pairs_collected += self._process_candidate_batch(
                                candidates_buf,
                                records,
                                siblings,
                                seen_commits,
                                seen_ids,
                                category_counts,
                                rejected_counts,
                                target_rec_count,
                            )
                            candidates_buf.clear()

                    if candidates_buf and len(records) < target_rec_count:
                        pairs_collected += self._process_candidate_batch(
                            candidates_buf,
                            records,
                            siblings,
                            seen_commits,
                            seen_ids,
                            category_counts,
                            rejected_counts,
                            target_rec_count,
                        )
                        candidates_buf.clear()
                finally:
                    if handle is not None:
                        handle.close()
                    if temp_file is not None and temp_file.exists():
                        temp_file.unlink()
                    scanned_shards.add(shard_path)

                    ckpt_stats = {
                        "source": self.source_name,
                        "status": "in_progress",
                        "lines_scanned": lines_scanned,
                        "pairs_collected": len(records) // 2,
                        "total_records": len(records),
                        "clean_siblings_harvested": len(siblings),
                        "unique_repositories": len({r["repository"] for r in records}),
                        "unique_repo_families": len({r.get("repo_family") or r["repository"] for r in records}),
                        "scanned_shards": sorted(scanned_shards),
                        "skipped_excluded_test_repos": skipped_excluded_repo,
                        "rejected_counts": rejected_counts,
                        "category_counts": category_counts,
                    }
                    self.save_results(records, ckpt_stats)
                    write_jsonl(self.siblings_path, siblings)
                    self.save_state(ckpt_stats)
                    self.logger.info(
                        f"Shard checkpoint ({len(scanned_shards)} shards): "
                        f"{len(records)} records, {ckpt_stats['unique_repo_families']} repo families, "
                        f"{len(siblings)} clean siblings."
                    )

        stats = {
            "source": self.source_name,
            "status": "completed",
            "lines_scanned": lines_scanned,
            "pairs_collected": len(records) // 2,
            "total_records": len(records),
            "clean_siblings_harvested": len(siblings),
            "unique_repositories": len({r["repository"] for r in records}),
            "unique_repo_families": len({r.get("repo_family") or r["repository"] for r in records}),
            "skipped_excluded_test_repos": skipped_excluded_repo,
            "rejected_counts": rejected_counts,
            "category_counts": category_counts,
            "scanned_shards": sorted(scanned_shards),
        }
        self.save_results(records, stats)
        write_jsonl(self.siblings_path, siblings)
        self.save_state(stats)
        self.logger.info(
            f"CommitPack collection finished: {len(records)} records "
            f"({stats['unique_repo_families']} repo families, {lines_scanned} lines scanned)."
        )
        return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Collect verified C# bug-fix pairs from BigCode CommitPack.")
    parser.add_argument("--target-pairs", type=int, default=6500)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--max-shards", type=int, default=None)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--max-lines-per-shard", type=int, default=120000)
    args = parser.parse_args()
    collector = CommitPackCSharpCollector()
    res = collector.collect(
        target_pairs=args.target_pairs,
        limit=args.limit,
        force=args.force,
        max_lines_per_shard=args.max_lines_per_shard,
        max_shards=args.max_shards,
    )
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
