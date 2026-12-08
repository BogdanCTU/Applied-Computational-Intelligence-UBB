"""Collector for Source A: Microsoft InferredBugs (C# subset)."""

from __future__ import annotations

import argparse
import json
import tarfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from application.config import RAW_INFERREDBUGS_DIR, DatasetConfig
from dataset.collectors.base import BaseCollector
from dataset.preprocessors.csharp_parser import (
    clean_raw_code,
    find_enclosing_class,
    has_meaningful_code_change,
)
from dataset.schema import DatasetRecord


class InferredBugsCollector(BaseCollector):
    """Downloads and parses the C# portion of microsoft/InferredBugs."""

    source_name = "inferredbugs"

    def __init__(
        self,
        raw_dir: Path = RAW_INFERREDBUGS_DIR,
        config: DatasetConfig | None = None,
    ) -> None:
        super().__init__(raw_dir=raw_dir, config=config)
        self.archive_path = self.raw_dir / "inferredbugs_main.tar.gz"
        self.extracted_dir = self.raw_dir / "extracted"

    def _download_archive(self, force: bool = False) -> bool:
        """Download InferredBugs main tarball if not already cached. Returns True if ready."""
        if self.archive_path.exists() and self.archive_path.stat().st_size > 1_000_000 and not force:
            self.logger.info(f"Using cached InferredBugs archive: {self.archive_path}")
            return True

        tmp_archive = self.raw_dir / "inferredbugs_main.tar.gz.part"
        self.logger.info(f"Downloading InferredBugs archive from {self.config.inferredbugs_url}...")
        resp = self.request_with_retry(self.config.inferredbugs_url, stream=True, timeout=120)
        with open(tmp_archive, "wb") as handle:
            for chunk in resp.iter_content(chunk_size=1024 * 256):
                if chunk:
                    handle.write(chunk)
        tmp_archive.replace(self.archive_path)
        self.logger.info(
            f"Downloaded InferredBugs archive ({self.archive_path.stat().st_size / (1024 * 1024):.1f} MB)."
        )
        return True

    def _extract_csharp_subset(self, force: bool = False) -> Path:
        """Extract only inferredbugs/csharp/* files from the tarball."""
        marker = self.extracted_dir / ".extract_complete"
        if marker.exists() and not force:
            self.logger.info(f"Using previously extracted C# InferredBugs at {self.extracted_dir}")
            return self.extracted_dir

        self.extracted_dir.mkdir(parents=True, exist_ok=True)
        extracted_files = 0
        with tarfile.open(self.archive_path, "r:gz") as tar:
            for member in tar.getmembers():
                if not member.isfile():
                    continue
                marker_str = "inferredbugs/csharp/"
                pos = member.name.find(marker_str)
                if pos == -1:
                    continue
                rel_path = member.name[pos + len(marker_str) :]
                if not rel_path or ".." in Path(rel_path).parts:
                    continue
                target_path = self.extracted_dir / rel_path
                target_path.parent.mkdir(parents=True, exist_ok=True)
                src = tar.extractfile(member)
                if src is not None:
                    with open(target_path, "wb") as dst:
                        dst.write(src.read())
                    extracted_files += 1

        marker.write_text(f"extracted_files={extracted_files}\n", encoding="utf-8")
        self.logger.info(f"Extracted {extracted_files} C# files from InferredBugs archive.")
        return self.extracted_dir

    @staticmethod
    def _read_json_safe(path: Path) -> Dict[str, Any]:
        if not path.exists():
            return {}
        try:
            return json.loads(path.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            return {}

    @staticmethod
    def _read_text_safe(path: Path) -> str:
        if not path.exists():
            return ""
        return clean_raw_code(path.read_text(encoding="utf-8", errors="replace"))

    def collect(
        self,
        limit: Optional[int] = None,
        force: bool = False,
    ) -> Dict[str, Any]:
        """Collect C# method and class pairs from InferredBugs."""
        if self.records_path.exists() and not force and limit is None:
            cached = self.load_cached_records()
            if cached:
                stats = self.load_state() or {
                    "source": self.source_name,
                    "status": "cached",
                    "total_records": len(cached),
                }
                stats["status"] = "cached"
                stats["total_records"] = len(cached)
                self.logger.info(f"Loaded {len(cached)} cached InferredBugs records.")
                return stats

        try:
            self._download_archive(force=force)
            self._extract_csharp_subset(force=force)
        except Exception as exc:
            msg = f"InferredBugs acquisition failed (network or archive unavailable): {exc}"
            self.logger.error(msg)
            return {
                "source": self.source_name,
                "status": "unavailable",
                "error": msg,
                "total_records": 0,
            }

        records: List[Dict[str, Any]] = []
        bug_dirs_scanned = 0
        skipped_no_meaningful_diff = 0
        method_pairs_kept = 0
        class_pairs_kept = 0
        repo_class_counts: Dict[str, int] = {}

        repo_dirs = sorted(
            [p for p in self.extracted_dir.iterdir() if p.is_dir()],
            key=lambda p: p.name.lower(),
        )

        for repo_dir in repo_dirs:
            repo_name = repo_dir.name
            bug_dirs = sorted(
                [p for p in repo_dir.iterdir() if p.is_dir()],
                key=lambda p: (0, int(p.name)) if p.name.isdigit() else (1, p.name),
            )
            for bug_dir in bug_dirs:
                if limit is not None and len(records) >= limit:
                    break
                bug_dirs_scanned += 1
                bug_id = bug_dir.name
                bug_meta = self._read_json_safe(bug_dir / "bug.json")
                commit_meta = self._read_json_safe(bug_dir / "commit_info.json")

                bug_type = str(bug_meta.get("bug_type") or "GENERAL_BUG").strip()
                file_path = str(bug_meta.get("file") or "").strip()
                commit_hash = str(commit_meta.get("hash") or "").strip()
                pair_id = f"inferredbugs::{repo_name}::{bug_id}"

                method_before = self._read_text_safe(bug_dir / "method_before.txt")
                method_after = self._read_text_safe(bug_dir / "method_after.txt")

                if method_before and method_after and has_meaningful_code_change(method_before, method_after):
                    bug_sample_id = f"{pair_id}::method::bugged"
                    clean_sample_id = f"{pair_id}::method::clean"

                    # Higher confidence for Clean when commit diff exists and method actually changed
                    clean_conf = "high" if commit_hash else "medium"
                    records.append(
                        DatasetRecord(
                            sample_id=bug_sample_id,
                            source=self.source_name,
                            repository=repo_name,
                            commit_id=commit_hash,
                            file_path=file_path,
                            code=method_before,
                            label=1,
                            bug_category=bug_type,
                            sample_type="Method",
                            parent_sample_id=pair_id,
                            license="MIT",
                            label_confidence="high",
                            pair_id=pair_id,
                            is_security_focused=False,
                        ).to_dict()
                    )
                    records.append(
                        DatasetRecord(
                            sample_id=clean_sample_id,
                            source=self.source_name,
                            repository=repo_name,
                            commit_id=commit_hash,
                            file_path=file_path,
                            code=method_after,
                            label=0,
                            bug_category="NONE",
                            sample_type="Method",
                            parent_sample_id=bug_sample_id,
                            license="MIT",
                            label_confidence=clean_conf,
                            pair_id=pair_id,
                            is_security_focused=False,
                        ).to_dict()
                    )
                    method_pairs_kept += 1
                else:
                    skipped_no_meaningful_diff += 1

                # Optionally extract enclosing class pair when within configured bounds
                if limit is not None and len(records) >= limit:
                    break

                cls_cap = self.config.max_class_samples_per_repo_inferredbugs
                if repo_class_counts.get(repo_name, 0) < cls_cap:
                    file_before = self._read_text_safe(bug_dir / "file_before.txt")
                    file_after = self._read_text_safe(bug_dir / "file_after.txt")
                    target_line = int(
                        bug_meta.get("procedure_start_line")
                        or bug_meta.get("line")
                        or 0
                    )
                    if file_before and file_after and target_line > 0:
                        cls_before = find_enclosing_class(file_before, target_line)
                        if cls_before is not None and len(cls_before.code) <= self.config.max_chars:
                            # Locate matching class in file_after
                            cls_after = find_enclosing_class(file_after, target_line)
                            if (
                                cls_after is not None
                                and cls_after.name == cls_before.name
                                and len(cls_after.code) <= self.config.max_chars
                                and has_meaningful_code_change(cls_before.code, cls_after.code)
                            ):
                                cls_bug_id = f"{pair_id}::class::bugged"
                                cls_clean_id = f"{pair_id}::class::clean"
                                records.append(
                                    DatasetRecord(
                                        sample_id=cls_bug_id,
                                        source=self.source_name,
                                        repository=repo_name,
                                        commit_id=commit_hash,
                                        file_path=file_path,
                                        code=cls_before.code,
                                        label=1,
                                        bug_category=bug_type,
                                        sample_type="Class",
                                        parent_sample_id=pair_id,
                                        license="MIT",
                                        label_confidence="high",
                                        pair_id=pair_id,
                                        is_security_focused=False,
                                    ).to_dict()
                                )
                                records.append(
                                    DatasetRecord(
                                        sample_id=cls_clean_id,
                                        source=self.source_name,
                                        repository=repo_name,
                                        commit_id=commit_hash,
                                        file_path=file_path,
                                        code=cls_after.code,
                                        label=0,
                                        bug_category="NONE",
                                        sample_type="Class",
                                        parent_sample_id=cls_bug_id,
                                        license="MIT",
                                        label_confidence="medium",
                                        pair_id=pair_id,
                                        is_security_focused=False,
                                    ).to_dict()
                                )
                                repo_class_counts[repo_name] = (
                                    repo_class_counts.get(repo_name, 0) + 1
                                )
                                class_pairs_kept += 1

            if limit is not None and len(records) >= limit:
                break

        stats = {
            "source": self.source_name,
            "status": "completed",
            "repositories_scanned": len(repo_dirs),
            "bug_dirs_scanned": bug_dirs_scanned,
            "method_pairs_kept": method_pairs_kept,
            "class_pairs_kept": class_pairs_kept,
            "skipped_no_meaningful_diff": skipped_no_meaningful_diff,
            "total_records": len(records),
        }
        self.save_results(records, stats)
        self.save_state(stats)
        self.logger.info(
            f"InferredBugs collection complete: {len(records)} records "
            f"({method_pairs_kept} method pairs, {class_pairs_kept} class pairs, "
            f"{skipped_no_meaningful_diff} skipped cosmetic/empty diffs)."
        )
        return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Collect C# bug data from InferredBugs.")
    parser.add_argument("--limit", type=int, default=None, help="Maximum records to collect.")
    parser.add_argument("--force", action="store_true", help="Re-download and re-extract archive.")
    args = parser.parse_args()
    collector = InferredBugsCollector()
    result = collector.collect(limit=args.limit, force=args.force)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
