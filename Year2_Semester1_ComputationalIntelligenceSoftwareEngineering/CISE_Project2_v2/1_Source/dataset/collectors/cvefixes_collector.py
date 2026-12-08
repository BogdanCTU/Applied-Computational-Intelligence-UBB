"""Collector for Source B: CVEfixes (C# security vulnerabilities only)."""

from __future__ import annotations

import argparse
import json
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from application.config import RAW_CVEFIXES_DIR, DatasetConfig
from dataset.collectors.base import BaseCollector
from dataset.preprocessors.csharp_parser import (
    clean_raw_code,
    extract_changed_entities,
    has_meaningful_code_change,
    is_likely_csharp,
)
from dataset.schema import DatasetRecord


_CSHARP_LANG_VALUES = {"c#", "csharp", "cs", "c_sharp"}


class CVEfixesCollector(BaseCollector):
    """Collects C# security vulnerability pairs from CVEfixes (HF or local SQLite)."""

    source_name = "cvefixes"

    def __init__(
        self,
        raw_dir: Path = RAW_CVEFIXES_DIR,
        config: DatasetConfig | None = None,
    ) -> None:
        super().__init__(raw_dir=raw_dir, config=config)

    @staticmethod
    def _is_csharp_row(language: Any, file_paths: Any) -> bool:
        lang_str = str(language or "").strip().lower()
        if lang_str in _CSHARP_LANG_VALUES:
            return True
        if isinstance(file_paths, (list, tuple)):
            return any(str(p).strip().lower().endswith(".cs") for p in file_paths)
        fp_str = str(file_paths or "").lower()
        return ".cs" in fp_str and not ".css" in fp_str and not ".csv" in fp_str

    @staticmethod
    def _extract_repo_name(repo_url: str, fallback: str) -> str:
        url = (repo_url or "").strip().rstrip("/")
        if "github.com/" in url:
            parts = url.split("github.com/")[-1].split("/")
            if len(parts) >= 2:
                return f"{parts[0]}/{parts[1]}"
        return url or fallback

    def _records_from_pair(
        self,
        vuln_code: str,
        fixed_code: str,
        cve_id: str,
        cwe_id: str,
        repo_name: str,
        commit_hash: str,
        file_path: str,
        row_idx: int,
        limit: Optional[int],
        current_count: int,
    ) -> List[Dict[str, Any]]:
        """Extract C# method and class records from a vulnerable/fixed pair."""
        vuln_clean = clean_raw_code(vuln_code)
        fixed_clean = clean_raw_code(fixed_code)
        if not vuln_clean or not fixed_clean:
            return []
        if not (is_likely_csharp(vuln_clean) and is_likely_csharp(fixed_clean)):
            return []

        cwe_norm = str(cwe_id or "CWE_UNKNOWN").strip().upper()
        bug_cat = f"SECURITY_{cwe_norm}"
        pair_id = f"cvefixes::{cve_id or row_idx}::{commit_hash[:10] or row_idx}"
        out: List[Dict[str, Any]] = []

        def _append_pair(b_code: str, a_code: str, sample_type: str, suffix: str) -> None:
            nonlocal current_count
            if limit is not None and current_count + len(out) >= limit:
                return
            sub_id = f"{pair_id}::{suffix}"
            b_id = f"{sub_id}::bugged"
            a_id = f"{sub_id}::clean"
            out.append(
                DatasetRecord(
                    sample_id=b_id,
                    source=self.source_name,
                    repository=repo_name,
                    commit_id=commit_hash,
                    file_path=file_path,
                    code=b_code,
                    label=1,
                    bug_category=bug_cat,
                    sample_type=sample_type,
                    parent_sample_id=pair_id,
                    license="Apache-2.0 (derived from CVEfixes CC-BY-4.0)",
                    label_confidence="high",
                    pair_id=pair_id,
                    is_security_focused=True,
                ).to_dict()
            )
            out.append(
                DatasetRecord(
                    sample_id=a_id,
                    source=self.source_name,
                    repository=repo_name,
                    commit_id=commit_hash,
                    file_path=file_path,
                    code=a_code,
                    label=0,
                    bug_category="NONE",
                    sample_type=sample_type,
                    parent_sample_id=b_id,
                    license="Apache-2.0 (derived from CVEfixes CC-BY-4.0)",
                    label_confidence="medium",
                    pair_id=pair_id,
                    is_security_focused=True,
                ).to_dict()
            )

        changed_methods = extract_changed_entities(vuln_clean, fixed_clean, entity_type="Method")
        for m_idx, (b_m, a_m) in enumerate(changed_methods):
            _append_pair(b_m.code, a_m.code, "Method", f"m{m_idx}")

        changed_classes = extract_changed_entities(vuln_clean, fixed_clean, entity_type="Class")
        for c_idx, (b_c, a_c) in enumerate(changed_classes):
            if len(b_c.code) <= self.config.max_chars and len(a_c.code) <= self.config.max_chars:
                _append_pair(b_c.code, a_c.code, "Class", f"c{c_idx}")

        # If snippet itself is already a single method without enclosing class
        if not out and has_meaningful_code_change(vuln_clean, fixed_clean):
            if len(vuln_clean) <= self.config.max_chars and len(fixed_clean) <= self.config.max_chars:
                _append_pair(vuln_clean, fixed_clean, "Method", "snippet")

        return out

    def _collect_from_sqlite(
        self,
        db_path: Path,
        limit: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Collect C# vulnerability pairs from a local CVEfixes SQLite database."""
        if not db_path.exists():
            raise FileNotFoundError(f"CVEfixes SQLite database not found: {db_path}")

        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        records: List[Dict[str, Any]] = []
        rows_scanned = 0
        try:
            query = """
                SELECT
                    c.cve_id,
                    f.repo_url,
                    f.hash AS commit_hash,
                    fc.filename,
                    fc.new_path,
                    fc.programming_language,
                    mc.code_before,
                    mc.code_after,
                    cc.cwe_id
                FROM method_change mc
                JOIN file_change fc ON mc.file_change_id = fc.file_change_id
                JOIN commits f ON fc.hash = f.hash
                JOIN fixes fx ON f.hash = fx.hash
                JOIN cve c ON fx.cve_id = c.cve_id
                LEFT JOIN cwe_classification cc ON c.cve_id = cc.cve_id
                WHERE LOWER(COALESCE(fc.programming_language, '')) IN ('c#', 'csharp')
                   OR LOWER(COALESCE(fc.filename, '')) LIKE '%.cs'
            """
            cursor = conn.execute(query)
            for idx, row in enumerate(cursor):
                if limit is not None and len(records) >= limit:
                    break
                rows_scanned += 1
                extracted = self._records_from_pair(
                    vuln_code=row["code_before"] or "",
                    fixed_code=row["code_after"] or "",
                    cve_id=row["cve_id"] or f"row_{idx}",
                    cwe_id=row["cwe_id"] or "CWE_UNKNOWN",
                    repo_name=self._extract_repo_name(row["repo_url"] or "", f"cve_{idx}"),
                    commit_hash=row["commit_hash"] or "",
                    file_path=row["new_path"] or row["filename"] or "",
                    row_idx=idx,
                    limit=limit,
                    current_count=len(records),
                )
                records.extend(extracted)
        finally:
            conn.close()

        stats = {
            "source": self.source_name,
            "mode": "sqlite",
            "status": "completed",
            "rows_scanned": rows_scanned,
            "total_records": len(records),
            "security_focused": True,
        }
        self.save_results(records, stats)
        self.save_state(stats)
        return stats

    def _collect_from_huggingface_parquet(
        self,
        limit: Optional[int] = None,
        max_scan_rows: Optional[int] = None,
        timeout_seconds: int = 120,
    ) -> Dict[str, Any]:
        """Selectively scan HF CVEfixes parquet files by reading lightweight columns first."""
        import pyarrow.parquet as pq
        from huggingface_hub import HfFileSystem

        fs = HfFileSystem()
        repo_glob = f"datasets/{self.config.cvefixes_hf_dataset}/**/*.parquet"
        parquet_files = sorted(fs.glob(repo_glob))
        if not parquet_files:
            raise FileNotFoundError(
                f"No parquet files found for {self.config.cvefixes_hf_dataset}"
            )

        records: List[Dict[str, Any]] = []
        rows_scanned = 0
        csharp_rows_matched = 0
        start_time = time.monotonic()
        timed_out = False

        for pq_path in parquet_files:
            if limit is not None and len(records) >= limit:
                break
            if time.monotonic() - start_time > timeout_seconds:
                timed_out = True
                break

            with fs.open(pq_path, "rb") as fobj:
                pf = pq.ParquetFile(fobj)
                schema_names = set(pf.schema_arrow.names)
                filter_cols = [c for c in ("language", "file_paths") if c in schema_names]
                for rg_idx in range(pf.num_row_groups):
                    if limit is not None and len(records) >= limit:
                        break
                    if max_scan_rows is not None and rows_scanned >= max_scan_rows:
                        break
                    if time.monotonic() - start_time > timeout_seconds:
                        timed_out = True
                        break

                    meta_table = pf.read_row_group(rg_idx, columns=filter_cols)
                    rg_len = meta_table.num_rows
                    rows_scanned += rg_len
                    langs = (
                        meta_table["language"].to_pylist()
                        if "language" in filter_cols
                        else [None] * rg_len
                    )
                    fpaths = (
                        meta_table["file_paths"].to_pylist()
                        if "file_paths" in filter_cols
                        else [None] * rg_len
                    )
                    match_indices = [
                        i
                        for i in range(rg_len)
                        if self._is_csharp_row(langs[i], fpaths[i])
                    ]
                    if not match_indices:
                        continue

                    csharp_rows_matched += len(match_indices)
                    read_cols = [
                        c
                        for c in (
                            "cve_id",
                            "hash",
                            "repo_url",
                            "cwe_id",
                            "file_paths",
                            "language",
                            "vulnerable_code",
                            "fixed_code",
                        )
                        if c in schema_names
                    ]
                    full_rg = pf.read_row_group(rg_idx, columns=read_cols)
                    rg_dict = full_rg.to_pydict()
                    for local_i in match_indices:
                        if limit is not None and len(records) >= limit:
                            break
                        fp_val = rg_dict.get("file_paths", [""])[local_i]
                        if isinstance(fp_val, list):
                            fp_str = ", ".join(str(x) for x in fp_val[:3])
                        else:
                            fp_str = str(fp_val or "")

                        extracted = self._records_from_pair(
                            vuln_code=str(rg_dict.get("vulnerable_code", [""])[local_i] or ""),
                            fixed_code=str(rg_dict.get("fixed_code", [""])[local_i] or ""),
                            cve_id=str(rg_dict.get("cve_id", [""])[local_i] or ""),
                            cwe_id=str(rg_dict.get("cwe_id", [""])[local_i] or "CWE_UNKNOWN"),
                            repo_name=self._extract_repo_name(
                                str(rg_dict.get("repo_url", [""])[local_i] or ""),
                                f"cve_{rg_idx}_{local_i}",
                            ),
                            commit_hash=str(rg_dict.get("hash", [""])[local_i] or ""),
                            file_path=fp_str,
                            row_idx=rg_idx * 10000 + local_i,
                            limit=limit,
                            current_count=len(records),
                        )
                        records.extend(extracted)

            if max_scan_rows is not None and rows_scanned >= max_scan_rows:
                break

        stats = {
            "source": self.source_name,
            "mode": "huggingface_parquet_selective",
            "status": "partial_timeout" if timed_out else "completed",
            "rows_scanned": rows_scanned,
            "csharp_rows_matched": csharp_rows_matched,
            "total_records": len(records),
            "security_focused": True,
            "elapsed_seconds": round(time.monotonic() - start_time, 2),
        }
        self.save_results(records, stats)
        self.save_state(stats)
        return stats

    def collect(
        self,
        limit: Optional[int] = None,
        force: bool = False,
        db_path: Optional[Path] = None,
        max_scan_rows: Optional[int] = None,
        timeout_seconds: int = 120,
    ) -> Dict[str, Any]:
        """Collect C# vulnerability pairs from CVEfixes."""
        if self.records_path.exists() and not force and limit is None:
            cached = self.load_cached_records()
            if cached or self.stats_path.exists():
                stats = self.load_state() or {}
                stats["source"] = self.source_name
                stats["status"] = "cached"
                stats["total_records"] = len(cached)
                return stats

        try:
            if db_path is not None:
                stats = self._collect_from_sqlite(db_path=db_path, limit=limit)
            else:
                stats = self._collect_from_huggingface_parquet(
                    limit=limit,
                    max_scan_rows=max_scan_rows,
                    timeout_seconds=timeout_seconds,
                )
            self.logger.info(
                f"CVEfixes C# collection finished ({stats['status']}): "
                f"{stats['total_records']} records extracted."
            )
            return stats
        except Exception as exc:
            msg = f"CVEfixes acquisition failed: {exc}"
            self.logger.warning(msg)
            return {
                "source": self.source_name,
                "status": "unavailable",
                "error": msg,
                "total_records": 0,
                "security_focused": True,
            }


def main() -> None:
    parser = argparse.ArgumentParser(description="Collect C# security records from CVEfixes.")
    parser.add_argument("--limit", type=int, default=None, help="Maximum records to extract.")
    parser.add_argument("--force", action="store_true", help="Ignore cached records.")
    parser.add_argument("--db-path", type=Path, default=None, help="Optional local CVEfixes SQLite path.")
    parser.add_argument("--max-scan-rows", type=int, default=None, help="Cap parquet rows scanned.")
    parser.add_argument("--timeout-seconds", type=int, default=120, help="Scan timeout in seconds.")
    args = parser.parse_args()
    collector = CVEfixesCollector()
    result = collector.collect(
        limit=args.limit,
        force=args.force,
        db_path=args.db_path,
        max_scan_rows=args.max_scan_rows,
        timeout_seconds=args.timeout_seconds,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
