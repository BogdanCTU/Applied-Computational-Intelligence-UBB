"""Dataset quality validation, statistics computation, and diagnostic plotting."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

from dataset.schema import REQUIRED_COLUMNS, VALID_CONFIDENCES, VALID_LABELS, VALID_SAMPLE_TYPES


def validate_dataset_dataframe(df: pd.DataFrame) -> List[str]:
    """Run structural and domain validation checks on the unified dataset DataFrame."""
    errors: List[str] = []
    missing_cols = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing_cols:
        errors.append(f"Missing required columns: {missing_cols}")
        return errors

    if df.empty:
        errors.append("Dataset DataFrame is empty.")
        return errors

    if df["sample_id"].duplicated().any():
        errors.append("Duplicate sample_id values detected.")

    empty_code = df["code"].astype(str).str.strip().eq("").sum()
    if empty_code > 0:
        errors.append(f"Found {int(empty_code)} empty code records.")

    bad_labels = set(df["label"].unique()) - VALID_LABELS
    if bad_labels:
        errors.append(f"Invalid labels found: {bad_labels}")

    bad_types = set(df["sample_type"].unique()) - VALID_SAMPLE_TYPES
    if bad_types:
        errors.append(f"Invalid sample_type values found: {bad_types}")

    bad_confs = set(df["label_confidence"].unique()) - VALID_CONFIDENCES
    if bad_confs:
        errors.append(f"Invalid label_confidence values found: {bad_confs}")

    return errors


def compute_dataset_statistics(df: pd.DataFrame) -> Dict[str, Any]:
    """Compute class balance, source, category, sample type, syntax, and length distributions."""
    if df.empty:
        return {"total_samples": 0}

    label_counts = df["label"].value_counts().to_dict()
    clean_cnt = int(label_counts.get(0, 0))
    bugged_cnt = int(label_counts.get(1, 0))
    total = int(len(df))

    char_lens = df["code"].astype(str).str.len()
    line_cnts = df["code"].astype(str).map(lambda c: len(c.splitlines()))

    return {
        "total_samples": total,
        "clean_samples": clean_cnt,
        "bugged_samples": bugged_cnt,
        "bugged_ratio": round(bugged_cnt / total, 4) if total else 0.0,
        "unique_repositories": int(df["repository"].nunique()),
        "unique_pairs": int(df["pair_id"].replace("", pd.NA).dropna().nunique()) if "pair_id" in df.columns else 0,
        "source_distribution": {str(k): int(v) for k, v in df["source"].value_counts().to_dict().items()},
        "sample_type_distribution": {str(k): int(v) for k, v in df["sample_type"].value_counts().to_dict().items()},
        "bug_category_distribution": {str(k): int(v) for k, v in df["bug_category"].value_counts().to_dict().items()},
        "label_confidence_distribution": {str(k): int(v) for k, v in df["label_confidence"].value_counts().to_dict().items()},
        "syntax_valid_rate": round(float(df["syntax_valid"].mean()), 4) if "syntax_valid" in df.columns else None,
        "char_length_stats": {
            "min": int(char_lens.min()),
            "median": float(char_lens.median()),
            "mean": round(float(char_lens.mean()), 2),
            "p90": float(char_lens.quantile(0.90)),
            "max": int(char_lens.max()),
        },
        "line_count_stats": {
            "min": int(line_cnts.min()),
            "median": float(line_cnts.median()),
            "mean": round(float(line_cnts.mean()), 2),
            "p90": float(line_cnts.quantile(0.90)),
            "max": int(line_cnts.max()),
        },
    }


def generate_dataset_visualizations(df: pd.DataFrame, output_dir: Path) -> List[Path]:
    """Create dataset summary plots and return list of created image paths."""
    if df.empty:
        return []
    output_dir.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid")
    saved: List[Path] = []

    # 1. Class balance and sample type
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    label_series = df["label"].map({0: "Clean (0)", 1: "Bugged (1)"})
    sns.countplot(x=label_series, hue=label_series, legend=False, ax=axes[0], palette=["#2e7d32", "#c62828"])
    axes[0].set_title("Class Distribution (Clean vs Bugged)")
    axes[0].set_xlabel("Class")
    axes[0].set_ylabel("Samples")

    sns.countplot(data=df, x="sample_type", hue=label_series, ax=axes[1], palette=["#2e7d32", "#c62828"])
    axes[1].set_title("Sample Type Distribution (Method vs Class)")
    axes[1].set_xlabel("Sample Type")
    axes[1].set_ylabel("Samples")
    axes[1].legend(title="Class")
    plt.tight_layout()
    p1 = output_dir / "dataset_class_and_type_distribution.png"
    fig.savefig(p1, dpi=150)
    plt.close(fig)
    saved.append(p1)

    # 2. Source distribution and top bug categories
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    src_counts = df["source"].value_counts()
    sns.barplot(x=src_counts.index, y=src_counts.values, ax=axes[0], color="#1565c0")
    axes[0].set_title("Samples by Data Source")
    axes[0].set_xlabel("Source")
    axes[0].set_ylabel("Samples")

    bug_cats = df[df["label"] == 1]["bug_category"].value_counts().head(10)
    if not bug_cats.empty:
        sns.barplot(y=bug_cats.index, x=bug_cats.values, ax=axes[1], color="#ad1457")
        axes[1].set_title("Top 10 Bug Categories (Bugged Samples)")
        axes[1].set_xlabel("Count")
        axes[1].set_ylabel("Category")
    else:
        axes[1].text(0.5, 0.5, "No Bugged Samples", ha="center", va="center")
    plt.tight_layout()
    p2 = output_dir / "dataset_source_and_category_distribution.png"
    fig.savefig(p2, dpi=150)
    plt.close(fig)
    saved.append(p2)

    # 3. Code character length distribution
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    lengths = df["code"].astype(str).str.len().clip(upper=5000)
    sns.histplot(
        data=pd.DataFrame({"char_length": lengths, "Class": label_series}),
        x="char_length",
        hue="Class",
        bins=40,
        multiple="layer",
        alpha=0.5,
        palette=["#2e7d32", "#c62828"],
        ax=ax,
    )
    ax.set_title("C# Code Length Distribution (clipped at 5,000 chars)")
    ax.set_xlabel("Character Length")
    ax.set_ylabel("Frequency")
    plt.tight_layout()
    p3 = output_dir / "dataset_length_distribution.png"
    fig.savefig(p3, dpi=150)
    plt.close(fig)
    saved.append(p3)

    return saved
