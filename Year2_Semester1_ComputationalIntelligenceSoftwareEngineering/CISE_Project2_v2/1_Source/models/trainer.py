"""Training and validation-only model selection orchestrator."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from application.config import (
    BEST_MODEL_DIR,
    MODELS_DIR,
    PREDICTIONS_DIR,
    REPORTS_DIR,
    SPLITS_DATA_DIR,
    BaselineConfig,
    EvaluationConfig,
    TransformerConfig,
    ensure_project_directories,
)
from models.baseline import BaselineBugClassifier
from models.codebert_classifier import TransformerBugClassifier
from models.evaluator import (
    compute_classification_metrics,
    compute_subgroup_metrics,
    plot_confusion_matrix,
    plot_model_comparison,
    plot_pr_curve,
    plot_roc_curve,
    save_predictions_csv,
    select_threshold_on_validation,
    write_evaluation_reports,
)
from utilities.io_utils import load_dataframe, read_json, write_json
from utilities.logging_utils import setup_logger
from utilities.seed_utils import clear_device_cache, set_global_seed


SUPPORTED_TRAIN_MODELS = ("baseline_lr", "baseline_svm", "codebert", "unixcoder")


def _select_best_model_on_validation(
    validation_summaries: Dict[str, Dict[str, Any]],
    target_precision: float,
) -> str:
    """Select best model strictly using validation metrics (never test data)."""
    candidates = list(validation_summaries.items())
    meeting = [
        (name, info)
        for name, info in candidates
        if info["validation_metrics"]["precision_bugged"] >= target_precision
    ]

    if meeting:
        best_name, _ = max(
            meeting,
            key=lambda kv: (
                kv[1]["validation_metrics"]["recall_bugged"],
                kv[1]["validation_metrics"]["f1_bugged"],
                kv[1]["validation_metrics"].get("pr_auc") or 0.0,
            ),
        )
        return best_name

    best_name, _ = max(
        candidates,
        key=lambda kv: (
            kv[1]["validation_metrics"]["precision_bugged"],
            kv[1]["validation_metrics"].get("pr_auc") or 0.0,
            kv[1]["validation_metrics"]["f1_bugged"],
        ),
    )
    return best_name


def train_and_select_models(
    model_keys: Sequence[str] = ("baseline_lr", "baseline_svm", "codebert", "unixcoder"),
    splits_dir: Path = SPLITS_DATA_DIR,
    models_dir: Path = MODELS_DIR,
    best_model_dir: Path = BEST_MODEL_DIR,
    reports_dir: Path = REPORTS_DIR,
    baseline_config: BaselineConfig | None = None,
    transformer_config: TransformerConfig | None = None,
    eval_config: EvaluationConfig | None = None,
    custom_pretrained_model: Optional[str] = None,
    explicit_threshold: Optional[float] = None,
) -> Dict[str, Any]:
    """Train requested models on train split, tune thresholds & pick best model on val split."""
    ensure_project_directories()
    logger = setup_logger("models.trainer")
    b_cfg = baseline_config or BaselineConfig()
    t_cfg = transformer_config or TransformerConfig()
    e_cfg = eval_config or EvaluationConfig()
    set_global_seed(t_cfg.seed)

    train_df = load_dataframe(splits_dir / "train")
    val_df = load_dataframe(splits_dir / "val")

    train_codes = train_df["code"].astype(str).tolist()
    train_labels = train_df["label"].astype(int).tolist()
    val_codes = val_df["code"].astype(str).tolist()
    val_labels = val_df["label"].astype(int).tolist()
    y_val_arr = np.asarray(val_labels, dtype=int)

    validation_summaries: Dict[str, Dict[str, Any]] = {}

    for raw_key in model_keys:
        key = raw_key.strip().lower()
        out_dir = models_dir / key
        if out_dir.exists():
            shutil.rmtree(out_dir)

        if key in {"baseline_lr", "baseline_svm"}:
            variant = "logistic_regression" if key == "baseline_lr" else "linear_svm"
            logger.info(f"Training traditional ML baseline '{key}' ({variant}) on CPU...")
            clf = BaselineBugClassifier(model_variant=variant, config=b_cfg)
            clf.fit(train_codes, train_labels)
            val_probs = clf.predict_proba(val_codes)
            train_info = {"device": "cpu", "train_samples": len(train_codes)}
        elif key in {"codebert", "unixcoder", "graphcodebert", "transformer"}:
            if custom_pretrained_model and key in {"codebert", "transformer"}:
                pretrained = custom_pretrained_model
            elif key == "unixcoder":
                pretrained = "microsoft/unixcoder-base-nine"
            elif key == "graphcodebert":
                pretrained = "microsoft/graphcodebert-base"
            else:
                pretrained = t_cfg.default_pretrained_model

            logger.info(f"Fine-tuning transformer '{key}' from '{pretrained}'...")
            clf = TransformerBugClassifier(
                pretrained_model_name=pretrained,
                model_name=key,
                config=t_cfg,
            )
            train_info = clf.fit(
                train_codes=train_codes,
                train_labels=train_labels,
                val_codes=val_codes,
                val_labels=val_labels,
            )
            val_probs = clf.predict_proba(val_codes, batch_size=t_cfg.eval_batch_size)
        else:
            raise ValueError(
                f"Unknown model key '{raw_key}'. Supported: {SUPPORTED_TRAIN_MODELS}"
            )

        if explicit_threshold is not None:
            th = float(explicit_threshold)
            val_metrics = compute_classification_metrics(
                y_val_arr,
                val_probs,
                threshold=th,
                target_precision=e_cfg.target_precision,
            )
            th_info = {
                "selected_threshold": th,
                "target_met_on_validation": val_metrics["precision_target_achieved"],
                "note": f"User-specified explicit threshold {th:.4f}",
                "validation_metrics": val_metrics,
            }
        else:
            th_info = select_threshold_on_validation(
                y_val_arr,
                val_probs,
                target_precision=e_cfg.target_precision,
                config=e_cfg,
            )
            th = float(th_info["selected_threshold"])
            val_metrics = th_info["validation_metrics"]

        clf.save(
            out_dir,
            threshold=th,
            extra_metadata={
                "validation_metrics": val_metrics,
                "threshold_selection": th_info["note"],
                "train_info": train_info,
            },
        )
        validation_summaries[key] = {
            "model_dir": str(out_dir),
            "selected_threshold": th,
            "target_met_on_validation": th_info["target_met_on_validation"],
            "threshold_note": th_info["note"],
            "validation_metrics": val_metrics,
            "train_info": train_info,
        }
        logger.info(
            f"[{key}] Validation complete | th={th:.4f} | "
            f"Prec_Bug={val_metrics['precision_bugged']:.4f} | "
            f"Rec_Bug={val_metrics['recall_bugged']:.4f} | "
            f"F1_Bug={val_metrics['f1_bugged']:.4f} | "
            f"PR-AUC={val_metrics['pr_auc']}"
        )

        # Free device memory between transformer runs
        del clf
        clear_device_cache()

    best_name = _select_best_model_on_validation(
        validation_summaries, target_precision=e_cfg.target_precision
    )
    best_src_dir = Path(validation_summaries[best_name]["model_dir"])
    if best_model_dir.exists():
        shutil.rmtree(best_model_dir)
    shutil.copytree(best_src_dir, best_model_dir)

    comp_payload = {
        "best_model": best_name,
        "selection_split": "val",
        "target_precision": e_cfg.target_precision,
        "models": validation_summaries,
    }
    write_json(reports_dir / "validation_model_comparison.json", comp_payload)
    logger.info(
        f"Best model selected on validation data: '{best_name}' -> copied to {best_model_dir}"
    )
    return comp_payload


def _load_model_from_dir(model_dir: Path, device: str = "auto") -> Any:
    cfg = read_json(model_dir / "inference_config.json")
    if cfg.get("model_type") == "baseline":
        return BaselineBugClassifier.load(model_dir)
    return TransformerBugClassifier.load(model_dir, device=device)


def evaluate_models_on_test(
    splits_dir: Path = SPLITS_DATA_DIR,
    models_dir: Path = MODELS_DIR,
    reports_dir: Path = REPORTS_DIR,
    predictions_dir: Path = PREDICTIONS_DIR,
    model_names: Optional[Sequence[str]] = None,
    device: str = "auto",
    target_precision: float = 0.80,
    threshold_override: Optional[float] = None,
    use_sliding_window: bool = False,
) -> Dict[str, Any]:
    """Evaluate trained models ONCE on the held-out test split using validation thresholds."""
    ensure_project_directories()
    logger = setup_logger("models.evaluator")

    test_df = load_dataframe(splits_dir / "test")
    test_codes = test_df["code"].astype(str).tolist()
    y_test = test_df["label"].to_numpy(dtype=int)

    val_comp_path = reports_dir / "validation_model_comparison.json"
    val_comp = read_json(val_comp_path) if val_comp_path.exists() else {}

    if model_names:
        candidates = [m.strip().lower() for m in model_names]
    else:
        candidates = sorted(
            [
                p.name
                for p in models_dir.iterdir()
                if p.is_dir() and p.name != "best_model" and (p / "inference_config.json").exists()
            ]
        )
        if not candidates and (models_dir / "best_model" / "inference_config.json").exists():
            candidates = ["best_model"]

    if not candidates:
        raise FileNotFoundError(
            f"No trained models found in {models_dir}. Run 'train' before 'evaluate'."
        )

    test_results: Dict[str, Dict[str, Any]] = {}
    pr_curves: Dict[str, np.ndarray] = {}

    for name in candidates:
        mdir = models_dir / name
        if not (mdir / "inference_config.json").exists():
            raise FileNotFoundError(f"Trained model '{name}' not found at {mdir}.")

        model = _load_model_from_dir(mdir, device=device)
        threshold = float(threshold_override if threshold_override is not None else model.threshold)
        if isinstance(model, TransformerBugClassifier):
            probs = model.predict_proba(test_codes, use_sliding_window=use_sliding_window)
        else:
            probs = model.predict_proba(test_codes)

        metrics = compute_classification_metrics(
            y_test,
            probs,
            threshold=threshold,
            target_precision=target_precision,
        )
        by_type = compute_subgroup_metrics(
            test_df, probs, threshold=threshold, target_precision=target_precision, group_col="sample_type"
        )
        by_source = compute_subgroup_metrics(
            test_df, probs, threshold=threshold, target_precision=target_precision, group_col="source"
        )

        save_predictions_csv(
            test_df,
            probs,
            threshold=threshold,
            model_name=name,
            output_path=predictions_dir / f"test_predictions_{name}.csv",
        )
        plot_confusion_matrix(
            metrics,
            model_name=name,
            output_path=reports_dir / f"confusion_matrix_{name}.png",
        )
        pr_curves[name] = probs

        val_info = (val_comp.get("models") or {}).get(name, {})
        test_results[name] = {
            "validation_metrics": val_info.get("validation_metrics"),
            "test_metrics": metrics,
            "breakdown_by_sample_type": by_type,
            "breakdown_by_source": by_source,
        }
        logger.info(
            f"[TEST:{name}] th={threshold:.4f} | Prec_Bug={metrics['precision_bugged']:.4f} | "
            f"Rec_Bug={metrics['recall_bugged']:.4f} | F1_Bug={metrics['f1_bugged']:.4f} | "
            f"Macro_F1={metrics['macro_f1']:.4f} | Target>=0.80: {metrics['precision_target_achieved']}"
        )
        del model
        clear_device_cache()

    best_name = val_comp.get("best_model")
    if not best_name or best_name not in test_results:
        best_name = next(iter(test_results.keys()))

    plot_pr_curve(y_test, pr_curves, reports_dir / "pr_curve_comparison.png", target_precision=target_precision)
    plot_roc_curve(y_test, pr_curves, reports_dir / "roc_curve_comparison.png")
    plot_model_comparison(test_results, reports_dir / "model_comparison.png", target_precision=target_precision)
    report_paths = write_evaluation_reports(
        model_results=test_results,
        best_model_name=best_name,
        reports_dir=reports_dir,
        target_precision=target_precision,
    )

    return {
        "best_model": best_name,
        "test_results": test_results,
        "report_paths": {k: str(v) for k, v in report_paths.items()},
    }
