"""CSV alignment dataset loader."""

from __future__ import annotations

import ast
import csv
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Tuple


class CsvAlignmentLoader:
    """Load pairwise ontology alignment records from CSV benchmark files."""

    def __init__(self, csv_paths: List[str], dataset: str = "generic") -> None:
        self.csv_paths = csv_paths
        self.dataset = dataset

    def load(
        self,
    ) -> Tuple[
        Dict[Tuple[str, str], Any],
        Dict[Tuple[str, str], Any],
        List[Tuple[Tuple[str, str], Tuple[str, str], str]],
    ]:
        g1: Dict[Tuple[str, str], List[Any]] = defaultdict(list)
        g2: Dict[Tuple[str, str], List[Any]] = defaultdict(list)
        alignments: List[Tuple[Tuple[str, str], Tuple[str, str], str]] = []

        for path in self.csv_paths:
            with Path(path).open(encoding="utf-8") as handle:
                for row in csv.DictReader(handle):
                    if self.dataset == "ncit-doid" and "src_code" in row:
                        s_lbl, s_uri = row["src_code"].strip(), row["src_ety"].strip()
                        t_lbl, t_uri = row["tgt_code"].strip(), row["tgt_ety"].strip()
                        candidates = ast.literal_eval(row.get("tgt_cands", "[]"))
                        truth = row.get("score", "0").strip()
                        for cand in candidates or [t_uri]:
                            lbl = "1" if (cand == t_uri and truth == "1") else "0"
                            cand_lbl = cand.split("#")[-1] if "#" in cand else cand
                            alignments.append(((s_lbl, s_uri), (cand_lbl, cand), lbl))
                    else:
                        s_lbl, s_uri = row.get("source", ""), row.get("source_uri", "")
                        t_lbl, t_uri = row.get("target", ""), row.get("target_uri", "")
                        lbl = row.get("Relation", row.get("relation", row.get("label", "1"))).strip()
                        alignments.append(((s_lbl, s_uri), (t_lbl, t_uri), lbl))

                    g1.setdefault((s_lbl, s_uri), [])
                    g2.setdefault((t_lbl, t_uri), [])

        return g1, g2, alignments
