"""Collector for Source D: Existing public C# datasets (CrossVul C# subset + assessment catalog)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from application.config import RAW_CROSSVUL_DIR, DatasetConfig
from dataset.collectors.base import BaseCollector
from dataset.preprocessors.csharp_parser import (
    clean_raw_code,
    extract_changed_entities,
    has_meaningful_code_change,
    is_likely_csharp,
)
from dataset.schema import DatasetRecord


# Documented evaluation of candidate external datasets for Source D
CANDIDATE_DATASET_ASSESSMENT: List[Dict[str, Any]] = [
    {
        "name": "CrossVul (C# subset via hitoshura25/crossvul)",
        "url": "https://huggingface.co/datasets/hitoshura25/crossvul",
        "languages": "21 languages; filtered strictly to language == 'csharp' (94 CVE file pairs)",
        "license": "Apache-2.0 / Zenodo 4734050",
        "label_quality": "High (real NVD CVE-linked before/after file pairs)",
        "granularity": "File-level before/after -> parsed into C# Method & Class pairs",
        "included": True,
        "reason": "Real-world C# vulnerability fixes with verifiable CVE/CWE provenance.",
    },
    {
        "name": "Juliet Test Suite for C# 1.3 (NIST SAMATE)",
        "url": "https://samate.nist.gov/SARD/testsuites.php",
        "languages": "C#",
        "license": "Public Domain (NIST) / community mirrors unverified",
        "label_quality": "Synthetic SAST benchmark patterns (bad()/good() naming artifacts)",
        "granularity": "Classes/Methods",
        "included": False,
        "reason": (
            "Excluded from training/test because synthetic CWE boilerplate and bad/good "
            "naming conventions create severe shortcut leakage for ML classifiers; also NIST "
            "direct archive URL returned HTTP 404."
        ),
    },
    {
        "name": "CyberNative/Code_Vulnerability_Security_DPO",
        "url": "https://huggingface.co/datasets/CyberNative/Code_Vulnerability_Security_DPO",
        "languages": "11 languages (423 c# rows)",
        "license": "Apache-2.0",
        "label_quality": "Unverified AI-generated DPO preference pairs (89.8% length bias noted by publisher)",
        "granularity": "Snippets",
        "included": False,
        "reason": (
            "Excluded per publisher correction notice warning that chosen/rejected labels are "
            "model-generated preferences, not verified security ground truth."
        ),
    },
    {
        "name": "BigVul / Devign / DiverseVul / Defects4J",
        "url": "https://github.com/rjust/defects4j",
        "languages": "C/C++ (BigVul, Devign, DiverseVul) and Java (Defects4J)",
        "license": "Various",
        "label_quality": "High in native languages",
        "granularity": "Functions/Methods",
        "included": False,
        "reason": "Excluded because they contain zero C# code; mixing languages violates task constraints.",
    },
]


class CrossVulCSharpCollector(BaseCollector):
    """Collects the C# subset of the CrossVul dataset (hitoshura25/crossvul)."""

    source_name = "crossvul"
    HF_FILTER_URL = "https://datasets-server.huggingface.co/filter"

    def __init__(
        self,
        raw_dir: Path = RAW_CROSSVUL_DIR,
        config: DatasetConfig | None = None,
    ) -> None:
        super().__init__(raw_dir=raw_dir, config=config)
        self.raw_cache_file = self.raw_dir / "crossvul_csharp_raw.json"

    def _fetch_csharp_rows(self, force: bool = False) -> List[Dict[str, Any]]:
        if self.raw_cache_file.exists() and not force:
            cached = json.loads(self.raw_cache_file.read_text(encoding="utf-8"))
            if isinstance(cached, list) and cached:
                self.logger.info(f"Using cached CrossVul C# rows ({len(cached)} rows).")
                return cached

        rows: List[Dict[str, Any]] = []
        offset = 0
        page_size = 100
        while True:
            resp = self.request_with_retry(
                self.HF_FILTER_URL,
                params={
                    "dataset": self.config.crossvul_hf_dataset,
                    "config": "default",
                    "split": "train",
                    "where": "\"language\"='csharp'",
                    "offset": offset,
                    "length": page_size,
                },
            )
            payload = resp.json()
            batch = [item.get("row", {}) for item in payload.get("rows", [])]
            if not batch:
                break
            rows.extend(batch)
            total = payload.get("num_rows_total") or len(rows)
            offset += len(batch)
            if offset >= total:
                break

        self.raw_cache_file.write_text(
            json.dumps(rows, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return rows

    def collect(
        self,
        limit: Optional[int] = None,
        force: bool = False,
    ) -> Dict[str, Any]:
        """Collect verified C# vulnerability/fix pairs from CrossVul."""
        if self.records_path.exists() and not force and limit is None:
            cached = self.load_cached_records()
            if cached:
                stats = self.load_state() or {}
                stats["source"] = self.source_name
                stats["status"] = "cached"
                stats["total_records"] = len(cached)
                return stats

        try:
            raw_rows = self._fetch_csharp_rows(force=force)
        except Exception as exc:
            msg = f"CrossVul C# acquisition failed: {exc}"
            self.logger.error(msg)
            return {
                "source": self.source_name,
                "status": "unavailable",
                "error": msg,
                "total_records": 0,
            }

        records: List[Dict[str, Any]] = []
        pairs_extracted = 0
        for idx, row in enumerate(raw_rows):
            if limit is not None and len(records) >= limit:
                break

            lang = str(row.get("language") or "").strip().lower()
            if lang not in {"csharp", "c#", "cs"}:
                continue

            vuln_file = clean_raw_code(row.get("vulnerable_code") or "")
            fixed_file = clean_raw_code(row.get("fixed_code") or "")
            if not vuln_file or not fixed_file:
                continue
            if not (is_likely_csharp(vuln_file) and is_likely_csharp(fixed_file)):
                continue

            cwe_id = str(row.get("cwe_id") or "CWE_UNKNOWN").strip().upper()
            pair_key = str(row.get("file_pair_id") or idx)
            pair_id = f"crossvul::{pair_key}"
            repo_id = f"crossvul_pair_{pair_key}"
            bug_cat = f"SECURITY_{cwe_id}"

            # Extract changed methods first; fall back to changed classes if within length limits
            changed_methods = extract_changed_entities(vuln_file, fixed_file, entity_type="Method")
            for m_idx, (b_ent, a_ent) in enumerate(changed_methods):
                if limit is not None and len(records) >= limit:
                    break
                sub_pair_id = f"{pair_id}::m{m_idx}"
                b_id = f"{sub_pair_id}::bugged"
                a_id = f"{sub_pair_id}::clean"
                records.append(
                    DatasetRecord(
                        sample_id=b_id,
                        source=self.source_name,
                        repository=repo_id,
                        commit_id=pair_key,
                        file_path=f"crossvul_{pair_key}.cs",
                        code=b_ent.code,
                        label=1,
                        bug_category=bug_cat,
                        sample_type="Method",
                        parent_sample_id=pair_id,
                        license="Apache-2.0",
                        label_confidence="high",
                        pair_id=pair_id,
                        is_security_focused=True,
                    ).to_dict()
                )
                records.append(
                    DatasetRecord(
                        sample_id=a_id,
                        source=self.source_name,
                        repository=repo_id,
                        commit_id=pair_key,
                        file_path=f"crossvul_{pair_key}.cs",
                        code=a_ent.code,
                        label=0,
                        bug_category="NONE",
                        sample_type="Method",
                        parent_sample_id=b_id,
                        license="Apache-2.0",
                        label_confidence="medium",
                        pair_id=pair_id,
                        is_security_focused=True,
                    ).to_dict()
                )
                pairs_extracted += 1

            changed_classes = extract_changed_entities(vuln_file, fixed_file, entity_type="Class")
            for c_idx, (b_cls, a_cls) in enumerate(changed_classes):
                if limit is not None and len(records) >= limit:
                    break
                if len(b_cls.code) > self.config.max_chars or len(a_cls.code) > self.config.max_chars:
                    continue
                if not has_meaningful_code_change(b_cls.code, a_cls.code):
                    continue
                sub_pair_id = f"{pair_id}::c{c_idx}"
                b_id = f"{sub_pair_id}::bugged"
                a_id = f"{sub_pair_id}::clean"
                records.append(
                    DatasetRecord(
                        sample_id=b_id,
                        source=self.source_name,
                        repository=repo_id,
                        commit_id=pair_key,
                        file_path=f"crossvul_{pair_key}.cs",
                        code=b_cls.code,
                        label=1,
                        bug_category=bug_cat,
                        sample_type="Class",
                        parent_sample_id=pair_id,
                        license="Apache-2.0",
                        label_confidence="high",
                        pair_id=pair_id,
                        is_security_focused=True,
                    ).to_dict()
                )
                records.append(
                    DatasetRecord(
                        sample_id=a_id,
                        source=self.source_name,
                        repository=repo_id,
                        commit_id=pair_key,
                        file_path=f"crossvul_{pair_key}.cs",
                        code=a_cls.code,
                        label=0,
                        bug_category="NONE",
                        sample_type="Class",
                        parent_sample_id=b_id,
                        license="Apache-2.0",
                        label_confidence="medium",
                        pair_id=pair_id,
                        is_security_focused=True,
                    ).to_dict()
                )
                pairs_extracted += 1

        stats = {
            "source": self.source_name,
            "status": "completed",
            "raw_csharp_file_pairs": len(raw_rows),
            "entity_pairs_extracted": pairs_extracted,
            "total_records": len(records),
            "security_focused": True,
            "candidate_assessment": CANDIDATE_DATASET_ASSESSMENT,
        }
        self.save_results(records, stats)
        self.save_state(stats)
        self.logger.info(
            f"CrossVul C# collection complete: {len(records)} records from {len(raw_rows)} C# file pairs."
        )
        return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Collect C# security fix pairs from CrossVul.")
    parser.add_argument("--limit", type=int, default=None, help="Maximum records to collect.")
    parser.add_argument("--force", action="store_true", help="Ignore local cache and re-fetch.")
    args = parser.parse_args()
    collector = CrossVulCSharpCollector()
    result = collector.collect(limit=args.limit, force=args.force)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
