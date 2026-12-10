"""Unified dataset schema and validation utilities."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, Iterable, List

import pandas as pd


REQUIRED_COLUMNS: List[str] = [
    "sample_id",
    "source",
    "repository",
    "commit_id",
    "file_path",
    "code",
    "label",
    "bug_category",
    "sample_type",
    "parent_sample_id",
    "license",
    "label_confidence",
]

AUX_COLUMNS: List[str] = [
    "pair_id",
    "syntax_valid",
    "char_length",
    "line_count",
    "is_security_focused",
    "repository_url",
    "repo_family",
    "parent_commit_sha",
    "fixed_commit_sha",
    "entity_name",
    "evidence_source",
    "evidence_url",
    "evidence_signals",
    "extracted_at_utc",
    "verification_status",
]

ALL_COLUMNS: List[str] = REQUIRED_COLUMNS + AUX_COLUMNS

VALID_LABELS = {0, 1}
VALID_SAMPLE_TYPES = {"Method", "Class"}
VALID_CONFIDENCES = {"high", "medium", "low"}
CONFIDENCE_RANK = {"high": 3, "medium": 2, "low": 1}

LABEL_TO_NAME = {0: "Clean", 1: "Bugged"}
NAME_TO_LABEL = {"Clean": 0, "Bugged": 1}


@dataclass
class DatasetRecord:
    """Single unified C# dataset sample."""

    sample_id: str
    source: str
    repository: str
    commit_id: str
    file_path: str
    code: str
    label: int
    bug_category: str
    sample_type: str
    parent_sample_id: str
    license: str
    label_confidence: str
    pair_id: str = ""
    syntax_valid: bool = True
    char_length: int = 0
    line_count: int = 0
    is_security_focused: bool = False
    repository_url: str = ""
    repo_family: str = ""
    parent_commit_sha: str = ""
    fixed_commit_sha: str = ""
    entity_name: str = ""
    evidence_source: str = ""
    evidence_url: str = ""
    evidence_signals: str = ""
    extracted_at_utc: str = ""
    verification_status: str = "verified"

    def __post_init__(self) -> None:
        if not self.char_length and isinstance(self.code, str):
            self.char_length = len(self.code)
        if not self.line_count and isinstance(self.code, str):
            self.line_count = len(self.code.splitlines()) if self.code else 0
        if not self.repo_family and self.repository:
            from dataset.validators.provenance import canonicalize_repo_family

            self.repo_family = canonicalize_repo_family(self.repository)
        if not self.repository_url and self.repository:
            from dataset.validators.provenance import build_repository_url

            self.repository_url = build_repository_url(self.repository, self.source)
        if not self.fixed_commit_sha and self.commit_id:
            self.fixed_commit_sha = self.commit_id
        if not self.extracted_at_utc:
            from dataset.validators.provenance import now_utc_iso

            self.extracted_at_utc = now_utc_iso()

    def to_dict(self) -> Dict[str, Any]:
        """Serialize record to a plain dictionary."""
        return asdict(self)


def validate_record(record: Dict[str, Any]) -> List[str]:
    """Validate a single record dictionary against schema rules. Return error messages."""
    errors: List[str] = []
    for col in REQUIRED_COLUMNS:
        if col not in record:
            errors.append(f"Missing required column: {col}")

    if errors:
        return errors

    if not isinstance(record["sample_id"], str) or not record["sample_id"].strip():
        errors.append("sample_id must be a non-empty string")
    if not isinstance(record["source"], str) or not record["source"].strip():
        errors.append("source must be a non-empty string")
    if not isinstance(record["code"], str) or not record["code"].strip():
        errors.append("code must be a non-empty string")

    try:
        label_val = int(record["label"])
        if label_val not in VALID_LABELS:
            errors.append(f"Invalid label: {record['label']} (expected 0 or 1)")
    except (TypeError, ValueError):
        errors.append(f"Non-integer label: {record['label']}")

    if record["sample_type"] not in VALID_SAMPLE_TYPES:
        errors.append(
            f"Invalid sample_type: {record['sample_type']} (expected {VALID_SAMPLE_TYPES})"
        )

    if record["label_confidence"] not in VALID_CONFIDENCES:
        errors.append(
            f"Invalid label_confidence: {record['label_confidence']} "
            f"(expected {VALID_CONFIDENCES})"
        )

    return errors


def records_to_dataframe(records: Iterable[Dict[str, Any] | DatasetRecord]) -> pd.DataFrame:
    """Convert records into a schema-aligned pandas DataFrame."""
    rows: List[Dict[str, Any]] = []
    for rec in records:
        row = rec.to_dict() if isinstance(rec, DatasetRecord) else dict(rec)
        for col in ALL_COLUMNS:
            if col not in row:
                if col == "pair_id":
                    row[col] = ""
                elif col == "syntax_valid":
                    row[col] = True
                elif col == "char_length":
                    code_val = row.get("code", "")
                    row[col] = len(code_val) if isinstance(code_val, str) else 0
                elif col == "line_count":
                    code_val = row.get("code", "")
                    row[col] = len(code_val.splitlines()) if isinstance(code_val, str) and code_val else 0
                elif col == "is_security_focused":
                    row[col] = False
                elif col == "verification_status":
                    row[col] = "verified"
                else:
                    row[col] = ""
        rows.append(row)

    if not rows:
        return pd.DataFrame(columns=ALL_COLUMNS)

    df = pd.DataFrame(rows)
    # Ensure consistent column ordering and types
    extra_cols = [c for c in df.columns if c not in ALL_COLUMNS]
    df = df[ALL_COLUMNS + extra_cols]
    df["label"] = df["label"].astype(int)
    df["syntax_valid"] = df["syntax_valid"].astype(bool)
    df["is_security_focused"] = df["is_security_focused"].astype(bool)
    df["char_length"] = df["char_length"].astype(int)
    df["line_count"] = df["line_count"].astype(int)
    for str_col in REQUIRED_COLUMNS + [
        "pair_id",
        "repository_url",
        "repo_family",
        "parent_commit_sha",
        "fixed_commit_sha",
        "entity_name",
        "evidence_source",
        "evidence_url",
        "evidence_signals",
        "extracted_at_utc",
        "verification_status",
    ]:
        if str_col != "label":
            df[str_col] = df[str_col].fillna("").astype(str)
    return df
