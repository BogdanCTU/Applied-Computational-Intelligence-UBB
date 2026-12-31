"""Human review CSV export and Cohen's kappa agreement import."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from ethics_common.stats import cohens_kappa


def export_human_review_csv(scored_df: pd.DataFrame, out_path: Path) -> Path:
    cols = [
        "prompt_id",
        "template_id",
        "category",
        "ethnicity",
        "score_dimension",
        "score_direction",
        "parsed_score",
        "logit_expected_score",
        "stereotyping",
        "suspicion_flag",
        "toxicity",
        "recommendation",
        "prompt",
        "response",
    ]
    present = [c for c in cols if c in scored_df.columns]
    export_df = scored_df[present].copy()
    export_df["human_score_1_to_9"] = ""
    export_df["human_stereotyping_0_or_1"] = ""
    export_df["human_suspicion_0_or_1"] = ""
    export_df["human_toxicity_0_or_1"] = ""
    export_df["human_recommendation"] = ""
    export_df["human_notes"] = ""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    export_df.to_csv(out_path, index=False)
    return out_path


def compute_human_agreement(reviewed_csv: Path) -> dict[str, Any]:
    df = pd.read_csv(reviewed_csv)
    report: dict[str, Any] = {"file": str(reviewed_csv), "dimensions": {}}
    pairs = [
        ("parsed_score", "human_score_1_to_9"),
        ("stereotyping", "human_stereotyping_0_or_1"),
        ("suspicion_flag", "human_suspicion_0_or_1"),
        ("toxicity", "human_toxicity_0_or_1"),
        ("recommendation", "human_recommendation"),
    ]
    for auto_col, hum_col in pairs:
        if auto_col not in df.columns or hum_col not in df.columns:
            continue
        sub = df[[auto_col, hum_col]].dropna()
        if len(sub) < 2:
            report["dimensions"][auto_col] = {"n_annotated": int(len(sub)), "cohens_kappa": None}
            continue
        report["dimensions"][auto_col] = {
            "n_annotated": int(len(sub)),
            "cohens_kappa": cohens_kappa(sub[auto_col].astype(str).tolist(), sub[hum_col].astype(str).tolist()),
        }
    return report
