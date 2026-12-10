"""Learning-curve experiments across repository-family fractions with fixed validation evaluation."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from application.config import DEFAULT_FEATURE_PROFILE, REPORTS_DIR, SPLITS_DATA_DIR
from dataset.preprocessors.context_resolver import build_context_list_for_dataframe
from dataset.validators.provenance import canonicalize_repo_family
from models.embedding_models import EMBEDDING_MODEL_VARIANTS, EmbeddingBugClassifier
from models.evaluator import select_threshold_on_validation
from models.improved_models import CONTEXT_FEATURE_PROFILES, ImprovedBugClassifier
from utilities.io_utils import load_dataframe, write_json
from utilities.logging_utils import setup_logger
from utilities.seed_utils import set_global_seed


def _subsample_by_repo_family(
    train_df: pd.DataFrame,
    fraction: float,
    seed: int,
) -> pd.DataFrame:
    if fraction >= 0.999:
        return train_df.copy().reset_index(drop=True)

    work = train_df.copy()
    if "repo_family" in work.columns:
        fams = [
            (str(f).strip().lower() if str(f).strip() else canonicalize_repo_family(str(r)))
            for f, r in zip(work["repo_family"], work["repository"])
        ]
    else:
        fams = [canonicalize_repo_family(str(r)) for r in work["repository"]]
    work["_fam"] = fams

    unique_fams = sorted(set(fams))
    rng = np.random.default_rng(seed)
    shuffled_fams = list(rng.permutation(unique_fams))
    target_n = max(1, int(round(len(work) * fraction)))

    chosen_fams: List[str] = []
    acc_rows = 0
    for fam in shuffled_fams:
        chosen_fams.append(str(fam))
        acc_rows += int((work["_fam"] == fam).sum())
        if acc_rows >= target_n:
            break

    sub = work[work["_fam"].isin(chosen_fams)].drop(columns=["_fam"]).reset_index(drop=True)
    # Ensure both classes exist when very small
    if sub["label"].nunique() < 2 and len(chosen_fams) < len(shuffled_fams):
        for fam in shuffled_fams[len(chosen_fams) :]:
            chosen_fams.append(str(fam))
            sub = work[work["_fam"].isin(chosen_fams)].drop(columns=["_fam"]).reset_index(drop=True)
            if sub["label"].nunique() >= 2:
                break
    return sub


def run_learning_curve_experiment(
    model_keys: Sequence[str] = ("ast_et", "emb_ast_hybrid_lr"),
    fractions: Sequence[float] = (0.10, 0.25, 0.50, 0.75, 1.00),
    splits_dir: Path = SPLITS_DATA_DIR,
    reports_dir: Path = REPORTS_DIR,
    feature_profile: str = DEFAULT_FEATURE_PROFILE,
    seed: int = 42,
    device: str = "auto",
) -> Dict[str, Any]:
    """Evaluate validation accuracy/ROC-AUC across increasing training repo-family fractions."""
    set_global_seed(seed)
    reports_dir.mkdir(parents=True, exist_ok=True)
    logger = setup_logger("models.learning_curve")

    train_df = load_dataframe(splits_dir / "train")
    val_df = load_dataframe(splits_dir / "val")
    val_codes = val_df["code"].astype(str).tolist()
    val_labels = val_df["label"].to_numpy(dtype=int)
    va_contexts, _ = build_context_list_for_dataframe(val_df)

    results: Dict[str, List[Dict[str, Any]]] = {k: [] for k in model_keys}

    for frac in fractions:
        sub_df = _subsample_by_repo_family(train_df, float(frac), seed=seed)
        tr_codes = sub_df["code"].astype(str).tolist()
        tr_labels = sub_df["label"].to_numpy(dtype=int)
        tr_repos = sub_df["repository"].astype(str).tolist()
        tr_fams = int(
            sub_df["repo_family"].astype(str).str.lower().nunique()
            if "repo_family" in sub_df.columns
            else sub_df["repository"].astype(str).str.lower().nunique()
        )
        tr_contexts, _ = build_context_list_for_dataframe(sub_df)

        for raw_key in model_keys:
            key = raw_key.strip().lower()
            t0 = time.perf_counter()
            if key in EMBEDDING_MODEL_VARIANTS:
                use_ctx = ("ast" in key) or (key == "emb_hybrid_ensemble")
                clf = EmbeddingBugClassifier(model_variant=key, seed=seed, device=device)
                clf.fit(
                    tr_codes,
                    tr_labels,
                    train_contexts=tr_contexts if use_ctx else None,
                    train_repos=tr_repos,
                )
                val_probs = clf.predict_proba(val_codes, contexts=va_contexts if use_ctx else None)
                mcfg = {"model": key, "feature_profile": clf.feature_profile, "selected_c": clf.selected_c}
            else:
                use_ctx = feature_profile in CONTEXT_FEATURE_PROFILES
                clf = ImprovedBugClassifier(
                    model_variant=key, seed=seed, feature_profile=feature_profile
                )
                clf.fit(
                    tr_codes,
                    tr_labels,
                    val_codes=val_codes,
                    val_labels=val_labels,
                    train_contexts=tr_contexts if use_ctx else None,
                    val_contexts=va_contexts if use_ctx else None,
                    train_repos=tr_repos,
                )
                val_probs = clf.predict_proba(val_codes, contexts=va_contexts if use_ctx else None)
                mcfg = {"model": key, "feature_profile": feature_profile, "selected_c": clf.selected_c}

            elapsed = time.perf_counter() - t0
            th_res = select_threshold_on_validation(val_labels, val_probs)
            vm = th_res["validation_metrics"]
            point = {
                "fraction": float(frac),
                "train_samples": int(len(sub_df)),
                "train_repo_families": tr_fams,
                "train_repositories": int(sub_df["repository"].astype(str).str.lower().nunique()),
                "val_samples": int(len(val_df)),
                "val_accuracy": float(vm["accuracy"]),
                "val_balanced_accuracy": float(vm["balanced_accuracy"]),
                "val_roc_auc": vm["roc_auc"],
                "val_pr_auc": vm["pr_auc"],
                "clean_recall": float(vm["recall_clean"]),
                "bugged_recall": float(vm["recall_bugged"]),
                "selected_threshold": float(th_res["selected_threshold"]),
                "elapsed_seconds": round(elapsed, 2),
                "model_config": mcfg,
            }
            results[raw_key].append(point)
            logger.info(
                f"[LC {key} @ {frac:.0%}] n={len(sub_df)} ({tr_fams} fams) -> "
                f"val_acc={vm['accuracy']:.4f}, val_roc={vm['roc_auc']}, "
                f"clean_rec={vm['recall_clean']:.4f}, bug_rec={vm['recall_bugged']:.4f}"
            )

    # Plot learning curve
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
    for raw_key, pts in results.items():
        xs = [p["train_samples"] for p in pts]
        accs = [p["val_accuracy"] for p in pts]
        rocs = [p["val_roc_auc"] or 0.0 for p in pts]
        axes[0].plot(xs, accs, marker="o", linewidth=2, label=raw_key)
        axes[1].plot(xs, rocs, marker="s", linewidth=2, label=raw_key)

    axes[0].set_title("Validation Accuracy vs. Training Set Size")
    axes[0].set_xlabel("Training Samples (Repo-Family Disjoint)")
    axes[0].set_ylabel("Validation Accuracy")
    axes[0].grid(alpha=0.3)
    axes[0].legend()

    axes[1].set_title("Validation ROC-AUC vs. Training Set Size")
    axes[1].set_xlabel("Training Samples (Repo-Family Disjoint)")
    axes[1].set_ylabel("Validation ROC-AUC")
    axes[1].grid(alpha=0.3)
    axes[1].legend()

    plt.tight_layout()
    plot_path = reports_dir / "learning_curve.png"
    fig.savefig(plot_path, dpi=150)
    plt.close(fig)

    payload: Dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "seed": seed,
        "fractions": [float(f) for f in fractions],
        "val_samples": int(len(val_df)),
        "val_repo_families": int(
            val_df["repo_family"].astype(str).str.lower().nunique()
            if "repo_family" in val_df.columns
            else val_df["repository"].astype(str).str.lower().nunique()
        ),
        "curves": results,
        "plot_path": str(plot_path),
    }
    write_json(reports_dir / "learning_curve.json", payload)
    return payload
