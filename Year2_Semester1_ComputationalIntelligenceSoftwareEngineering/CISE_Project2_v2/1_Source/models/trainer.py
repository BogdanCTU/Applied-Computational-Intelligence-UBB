"""Training and validation-only model selection orchestrator with experiment tracking."""

from __future__ import annotations

import shutil
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from application.config import (
    BEST_MODEL_DIR,
    DEFAULT_DATASET_VERSION,
    DEFAULT_FEATURE_PROFILE,
    EXPERIMENTS_DIR,
    MODEL_REGISTRY_PATH,
    MODELS_DIR,
    PREDICTIONS_DIR,
    REPORTS_DIR,
    BaselineConfig,
    EvaluationConfig,
    TransformerConfig,
    ensure_project_directories,
    get_dataset_paths,
)
from dataset.preprocessors.context_resolver import build_context_list_for_dataframe
from models.baseline import BaselineBugClassifier
from models.codebert_classifier import TransformerBugClassifier
from models.embedding_models import EMBEDDING_MODEL_VARIANTS, EmbeddingBugClassifier
from models.evaluator import (
    compute_classification_metrics,
    compute_repo_cluster_bootstrap_ci,
    compute_subgroup_metrics,
    plot_confusion_matrix,
    plot_model_comparison,
    plot_pr_curve,
    plot_roc_curve,
    save_predictions_csv,
    select_threshold_on_validation,
    write_evaluation_reports,
)
from models.experiment_manager import ExperimentManager, ModelRegistry
from models.improved_models import (
    CONTEXT_FEATURE_PROFILES,
    IMPROVED_MODEL_VARIANTS,
    ImprovedBugClassifier,
)
from models.localized_block_model import LocalizedBlockBugClassifier
from utilities.io_utils import load_dataframe, read_json, write_json
from utilities.logging_utils import setup_logger
from utilities.seed_utils import clear_device_cache, set_global_seed


SUPPORTED_TRAIN_MODELS = (
    "baseline_lr",
    "baseline_svm",
    "codebert",
    "unixcoder",
    "ast_hgb",
    "ast_rf",
    "ast_et",
    "hybrid_lr",
    "hybrid_ensemble",
    "pair_contrastive_lr",
    "emb_unixcoder_lr",
    "emb_unixcoder_mlp",
    "emb_codebert_lr",
    "emb_codebert_mlp",
    "emb_ast_hybrid_lr",
    "emb_ast_hybrid_hgb",
    "emb_ast_hybrid_mlp",
    "emb_hybrid_ensemble",
    "localized_block_mil",
)


def _select_best_model_on_validation(
    validation_summaries: Dict[str, Dict[str, Any]],
    target_accuracy: float = 0.80,
    min_class_recall: float = 0.70,
) -> str:
    """Select best model strictly using validation accuracy (never test data)."""
    candidates = list(validation_summaries.items())
    meeting_both = [
        (name, info)
        for name, info in candidates
        if info["validation_metrics"].get("accuracy", 0.0) >= target_accuracy
        and info["validation_metrics"].get("min_class_recall", 0.0) >= min_class_recall
    ]
    pool = meeting_both if meeting_both else candidates
    best_name, _ = max(
        pool,
        key=lambda kv: (
            kv[1]["validation_metrics"].get("accuracy", 0.0),
            kv[1]["validation_metrics"].get("balanced_accuracy", 0.0),
            kv[1]["validation_metrics"].get("min_class_recall", 0.0),
            kv[1]["validation_metrics"].get("macro_f1", 0.0),
            kv[1]["validation_metrics"].get("roc_auc") or 0.0,
        ),
    )
    return best_name


def train_and_select_models(
    model_keys: Sequence[str] = ("baseline_lr", "baseline_svm", "ast_rf", "ast_et", "ast_hgb", "hybrid_lr", "hybrid_ensemble"),
    splits_dir: Path | None = None,
    models_dir: Path = MODELS_DIR,
    best_model_dir: Path = BEST_MODEL_DIR,
    reports_dir: Path = REPORTS_DIR,
    baseline_config: BaselineConfig | None = None,
    transformer_config: TransformerConfig | None = None,
    eval_config: EvaluationConfig | None = None,
    custom_pretrained_model: Optional[str] = None,
    explicit_threshold: Optional[float] = None,
    dataset_version: str = DEFAULT_DATASET_VERSION,
    version_tag: str = "",
    feature_profile: str = DEFAULT_FEATURE_PROFILE,
    update_best_model: bool = True,
    experiments_dir: Path = EXPERIMENTS_DIR,
    registry_path: Path = MODEL_REGISTRY_PATH,
) -> Dict[str, Any]:
    """Train requested models on train split, tune thresholds & pick best model on val split."""
    ensure_project_directories()
    logger = setup_logger("models.trainer")
    b_cfg = baseline_config or BaselineConfig()
    t_cfg = transformer_config or TransformerConfig()
    e_cfg = eval_config or EvaluationConfig()
    set_global_seed(t_cfg.seed)

    effective_splits_dir = splits_dir or get_dataset_paths(dataset_version)["splits_dir"]
    train_df = load_dataframe(effective_splits_dir / "train")
    val_df = load_dataframe(effective_splits_dir / "val")

    train_codes = train_df["code"].astype(str).tolist()
    train_labels = train_df["label"].astype(int).tolist()
    val_codes = val_df["code"].astype(str).tolist()
    val_labels = val_df["label"].astype(int).tolist()
    y_val_arr = np.asarray(val_labels, dtype=int)

    eff_exp_dir = (
        models_dir.parent / "experiments"
        if models_dir != MODELS_DIR and experiments_dir == EXPERIMENTS_DIR
        else experiments_dir
    )
    eff_reg_path = (
        models_dir / "model_registry.json"
        if models_dir != MODELS_DIR and registry_path == MODEL_REGISTRY_PATH
        else registry_path
    )
    exp_mgr = ExperimentManager(experiments_dir=eff_exp_dir)
    registry = ModelRegistry(registry_path=eff_reg_path, models_dir=models_dir)
    validation_summaries: Dict[str, Dict[str, Any]] = {}

    tr_repos = (
        train_df["repo_family"].replace("", np.nan).fillna(train_df["repository"]).astype(str).tolist()
        if "repo_family" in train_df.columns
        else (train_df["repository"].astype(str).tolist() if "repository" in train_df.columns else None)
    )

    for raw_key in model_keys:
        key = raw_key.strip().lower()
        model_id = f"{key}__{dataset_version}__{version_tag}" if version_tag else key
        out_dir = models_dir / model_id
        if out_dir.exists():
            shutil.rmtree(out_dir)

        t0 = time.perf_counter()
        if key in {"baseline_lr", "baseline_svm"}:
            variant = "logistic_regression" if key == "baseline_lr" else "linear_svm"
            logger.info(f"Training baseline '{model_id}' ({variant}) on {dataset_version} (CPU)...")
            clf = BaselineBugClassifier(model_variant=variant, config=b_cfg)
            clf.fit(train_codes, train_labels, groups=tr_repos)
            val_probs = clf.predict_proba(val_codes)
            model_type = "baseline"
            architecture = variant
            device_used = "cpu"
            train_cfg_dict = {"seed": b_cfg.seed, "variant": variant}
            train_info: Dict[str, Any] = {"device": "cpu", "train_samples": len(train_codes)}
        elif key in IMPROVED_MODEL_VARIANTS:
            logger.info(
                f"Training improved model '{model_id}' (profile={feature_profile}) on {dataset_version} (CPU)..."
            )
            use_ctx = feature_profile in CONTEXT_FEATURE_PROFILES
            tr_contexts = build_context_list_for_dataframe(train_df)[0] if use_ctx else None
            va_contexts = build_context_list_for_dataframe(val_df)[0] if use_ctx else None
            tr_pairs = (
                (train_df["pair_id"].astype(str) + "::" + train_df["sample_type"].astype(str)).tolist()
                if "pair_id" in train_df.columns and "sample_type" in train_df.columns
                else None
            )
            clf = ImprovedBugClassifier(
                model_variant=key,
                seed=b_cfg.seed,
                feature_profile=feature_profile,
            )
            clf.fit(
                train_codes,
                train_labels,
                val_codes=val_codes,
                val_labels=val_labels,
                train_contexts=tr_contexts,
                val_contexts=va_contexts,
                train_repos=tr_repos,
                train_pair_ids=tr_pairs,
            )
            val_probs = clf.predict_proba(val_codes, contexts=va_contexts)
            model_type = "improved_ml"
            architecture = f"{key}:{feature_profile}"
            device_used = "cpu"
            train_cfg_dict = {
                "seed": b_cfg.seed,
                "variant": key,
                "feature_profile": feature_profile,
                "selected_c": clf.selected_c,
                "ensemble_weights": clf.ensemble_weights,
            }
            train_info = {
                "device": "cpu",
                "train_samples": len(train_codes),
                "feature_profile": feature_profile,
                "selected_c": clf.selected_c,
                "ensemble_weights": clf.ensemble_weights,
            }
        elif key == "localized_block_mil":
            logger.info(
                f"Training localized block-level MIL model '{model_id}' (combined_context) on {dataset_version} (CPU)..."
            )
            tr_contexts = build_context_list_for_dataframe(train_df)[0]
            va_contexts = build_context_list_for_dataframe(val_df)[0]
            clf = LocalizedBlockBugClassifier(
                model_variant=key,
                seed=b_cfg.seed,
            )
            clf.fit(
                train_codes,
                train_labels,
                train_contexts=tr_contexts,
                train_repos=tr_repos,
            )
            val_probs = clf.predict_proba(val_codes, contexts=va_contexts)
            model_type = "localized_ml"
            architecture = f"{key}:combined_context"
            device_used = "cpu"
            train_cfg_dict = {
                "seed": b_cfg.seed,
                "variant": key,
                "feature_profile": clf.feature_profile,
                "max_blocks": clf.max_blocks,
                "combined_hgb_weight": clf.combined_hgb_weight,
            }
            train_info = {
                "device": "cpu",
                "train_samples": len(train_codes),
                "feature_profile": clf.feature_profile,
                "max_blocks": clf.max_blocks,
                "combined_hgb_weight": clf.combined_hgb_weight,
            }
        elif key in EMBEDDING_MODEL_VARIANTS:
            logger.info(
                f"Training embedding/hybrid model '{model_id}' (device={t_cfg.device})..."
            )
            use_ctx = ("ast" in key) or (key == "emb_hybrid_ensemble")
            tr_contexts = build_context_list_for_dataframe(train_df)[0] if use_ctx else None
            va_contexts = build_context_list_for_dataframe(val_df)[0] if use_ctx else None
            tr_pairs = (
                (train_df["pair_id"].astype(str) + "::" + train_df["sample_type"].astype(str)).tolist()
                if "pair_id" in train_df.columns and "sample_type" in train_df.columns
                else None
            )
            clf = EmbeddingBugClassifier(
                model_variant=key,
                seed=b_cfg.seed,
                max_length=max(256, int(t_cfg.max_length)),
                device=t_cfg.device,
            )
            clf.fit(
                train_codes,
                train_labels,
                train_contexts=tr_contexts,
                train_repos=tr_repos,
                train_pair_ids=tr_pairs,
            )
            val_probs = clf.predict_proba(val_codes, contexts=va_contexts)
            model_type = "embedding_ml"
            architecture = f"{key}:{clf.feature_profile}"
            device_used = str(t_cfg.device)
            train_cfg_dict = {
                "seed": b_cfg.seed,
                "variant": key,
                "feature_profile": clf.feature_profile,
                "selected_c": clf.selected_c,
                "ensemble_weights": clf.ensemble_weights,
            }
            train_info = {
                "device": device_used,
                "train_samples": len(train_codes),
                "feature_profile": clf.feature_profile,
                "selected_c": clf.selected_c,
                "ensemble_weights": clf.ensemble_weights,
            }
        elif key in {"codebert", "unixcoder", "graphcodebert", "transformer"}:
            if custom_pretrained_model and key in {"codebert", "transformer"}:
                pretrained = custom_pretrained_model
            elif key == "unixcoder":
                pretrained = "microsoft/unixcoder-base-nine"
            elif key == "graphcodebert":
                pretrained = "microsoft/graphcodebert-base"
            else:
                pretrained = t_cfg.default_pretrained_model

            logger.info(
                f"Fine-tuning transformer '{model_id}' from '{pretrained}' on {dataset_version}..."
            )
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
            model_type = "transformer"
            architecture = pretrained
            device_used = str(train_info.get("device", t_cfg.device))
            train_cfg_dict = {
                "pretrained_model": pretrained,
                "epochs": t_cfg.epochs,
                "batch_size": t_cfg.batch_size,
                "learning_rate": t_cfg.learning_rate,
                "max_length": t_cfg.max_length,
                "freeze_bottom_layers": t_cfg.freeze_bottom_layers,
                "use_class_weights": t_cfg.use_class_weights,
                "seed": t_cfg.seed,
            }
        else:
            raise ValueError(
                f"Unknown model key '{raw_key}'. Supported: {SUPPORTED_TRAIN_MODELS} "
                "(plus aliases 'graphcodebert', 'transformer')."
            )
        elapsed_sec = time.perf_counter() - t0

        if explicit_threshold is not None:
            th = float(explicit_threshold)
            val_metrics = compute_classification_metrics(
                y_val_arr,
                val_probs,
                threshold=th,
                target_precision=e_cfg.target_precision,
                target_accuracy=e_cfg.target_accuracy,
                min_class_recall=e_cfg.min_class_recall,
            )
            th_info = {
                "selected_threshold": th,
                "target_met_on_validation": val_metrics["accuracy_target_achieved"],
                "min_recall_enforced": e_cfg.min_class_recall,
                "min_recall_satisfied": bool(val_metrics["class_recall_safeguard_achieved"]),
                "note": f"User-specified explicit threshold {th:.4f}",
                "validation_metrics": val_metrics,
            }
        else:
            th_info = select_threshold_on_validation(
                y_val_arr,
                val_probs,
                target_accuracy=e_cfg.target_accuracy,
                min_class_recall=e_cfg.min_class_recall,
                target_precision=e_cfg.target_precision,
                min_recall=e_cfg.min_recall,
                config=e_cfg,
            )
            th = float(th_info["selected_threshold"])
            val_metrics = th_info["validation_metrics"]

        model_ver = version_tag or "canonical"
        exp_record = exp_mgr.record_experiment(
            model_name=key,
            model_version=model_ver,
            model_type=model_type,
            architecture=architecture,
            dataset_version=dataset_version,
            training_config=train_cfg_dict,
            seed=t_cfg.seed,
            device=device_used,
            training_duration_seconds=elapsed_sec,
            validation_metrics=val_metrics,
            selected_threshold=th,
            artifact_path=out_dir,
        )

        clf.save(
            out_dir,
            threshold=th,
            extra_metadata={
                "model_id": model_id,
                "model_version": model_ver,
                "dataset_version": dataset_version,
                "experiment_id": exp_record["experiment_id"],
                "validation_metrics": val_metrics,
                "threshold_selection": th_info["note"],
                "train_info": train_info,
            },
        )
        registry.register_model(
            model_id=model_id,
            model_name=key,
            model_version=model_ver,
            model_type=model_type,
            architecture=architecture,
            dataset_version=dataset_version,
            validation_metrics=val_metrics,
            selected_threshold=th,
            artifact_path=out_dir,
            training_date=exp_record["timestamp"],
            experiment_id=exp_record["experiment_id"],
            is_best=False,
        )

        validation_summaries[model_id] = {
            "model_id": model_id,
            "base_model": key,
            "model_dir": str(out_dir),
            "experiment_id": exp_record["experiment_id"],
            "selected_threshold": th,
            "target_met_on_validation": th_info["target_met_on_validation"],
            "min_recall_satisfied": th_info.get("min_recall_satisfied", True),
            "threshold_note": th_info["note"],
            "validation_metrics": val_metrics,
            "train_info": train_info,
            "training_duration_seconds": round(elapsed_sec, 2),
        }
        logger.info(
            f"[{model_id}] Validation complete | th={th:.4f} | "
            f"Acc={val_metrics['accuracy']:.4f} | BalAcc={val_metrics.get('balanced_accuracy', 0.0):.4f} | "
            f"Clean_Rec={val_metrics['recall_clean']:.4f} | Bug_Rec={val_metrics['recall_bugged']:.4f} | "
            f"ROC={val_metrics['roc_auc']} | time={elapsed_sec:.1f}s"
        )

        del clf
        clear_device_cache()

    best_id = _select_best_model_on_validation(
        validation_summaries,
        target_accuracy=e_cfg.target_accuracy,
        min_class_recall=e_cfg.min_class_recall,
    )
    if update_best_model:
        best_src_dir = Path(validation_summaries[best_id]["model_dir"])
        if best_model_dir.exists():
            shutil.rmtree(best_model_dir)
        shutil.copytree(best_src_dir, best_model_dir)
        best_info = validation_summaries[best_id]
        registry.register_model(
            model_id=best_id,
            model_name=best_info["base_model"],
            model_version=version_tag or "canonical",
            model_type=read_json(best_src_dir / "inference_config.json").get("model_type", ""),
            architecture=str(
                read_json(best_src_dir / "inference_config.json").get("pretrained_model_name")
                or read_json(best_src_dir / "inference_config.json").get("model_variant")
                or best_info["base_model"]
            ),
            dataset_version=dataset_version,
            validation_metrics=best_info["validation_metrics"],
            selected_threshold=best_info["selected_threshold"],
            artifact_path=best_src_dir,
            experiment_id=best_info["experiment_id"],
            is_best=True,
        )

    comp_filename = (
        f"validation_model_comparison_{dataset_version}_{version_tag}.json"
        if version_tag
        else "validation_model_comparison.json"
    )
    comp_payload = {
        "best_model": best_id,
        "dataset_version": dataset_version,
        "version_tag": version_tag or "canonical",
        "feature_profile": feature_profile,
        "selection_split": "val",
        "selection_metric": "accuracy",
        "target_accuracy": e_cfg.target_accuracy,
        "min_class_recall": e_cfg.min_class_recall,
        "target_precision": e_cfg.target_precision,
        "min_recall": e_cfg.min_recall,
        "models": validation_summaries,
    }
    write_json(reports_dir / comp_filename, comp_payload)

    logger.info(
        f"Best model selected on validation ({dataset_version}): '{best_id}'"
        + (f" -> copied to {best_model_dir}" if update_best_model else "")
    )
    return comp_payload


def _load_model_from_dir(model_dir: Path, device: str = "auto") -> Any:
    cfg = read_json(model_dir / "inference_config.json")
    mtype = cfg.get("model_type")
    if mtype == "baseline":
        return BaselineBugClassifier.load(model_dir)
    if mtype == "improved_ml":
        return ImprovedBugClassifier.load(model_dir)
    if mtype == "localized_ml":
        return LocalizedBlockBugClassifier.load(model_dir)
    if mtype == "embedding_ml":
        return EmbeddingBugClassifier.load(model_dir, device=device)
    if mtype == "transformer":
        return TransformerBugClassifier.load(model_dir, device=device)
    raise ValueError(f"Unsupported model_type '{mtype}' in {model_dir / 'inference_config.json'}.")


def evaluate_models_on_test(
    splits_dir: Path | None = None,
    models_dir: Path = MODELS_DIR,
    reports_dir: Path = REPORTS_DIR,
    predictions_dir: Path = PREDICTIONS_DIR,
    model_names: Optional[Sequence[str]] = None,
    device: str = "auto",
    target_accuracy: float = 0.80,
    min_class_recall: float = 0.70,
    target_precision: float = 0.80,
    threshold_override: Optional[float] = None,
    use_sliding_window: bool = False,
    dataset_version: str = DEFAULT_DATASET_VERSION,
    validation_comparison_path: Optional[Path] = None,
    experiments_dir: Path = EXPERIMENTS_DIR,
    registry_path: Path = MODEL_REGISTRY_PATH,
) -> Dict[str, Any]:
    """Evaluate trained models ONCE on the held-out test split using frozen validation thresholds."""
    ensure_project_directories()
    logger = setup_logger("models.evaluator")

    effective_splits_dir = splits_dir or get_dataset_paths(dataset_version)["splits_dir"]
    test_df = load_dataframe(effective_splits_dir / "test")
    test_codes = test_df["code"].astype(str).tolist()
    y_test = test_df["label"].to_numpy(dtype=int)

    val_comp_path = validation_comparison_path or (reports_dir / "validation_model_comparison.json")
    val_comp = read_json(val_comp_path) if val_comp_path.exists() else {}

    if model_names:
        candidates = [m.strip() for m in model_names]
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

    eff_exp_dir = (
        models_dir.parent / "experiments"
        if models_dir != MODELS_DIR and experiments_dir == EXPERIMENTS_DIR
        else experiments_dir
    )
    eff_reg_path = (
        models_dir / "model_registry.json"
        if models_dir != MODELS_DIR and registry_path == MODEL_REGISTRY_PATH
        else registry_path
    )
    exp_mgr = ExperimentManager(experiments_dir=eff_exp_dir)
    registry = ModelRegistry(registry_path=eff_reg_path, models_dir=models_dir)
    test_results: Dict[str, Dict[str, Any]] = {}
    pr_curves: Dict[str, np.ndarray] = {}

    test_contexts_cached: Optional[List[Dict[str, Any]]] = None
    for name in candidates:
        mdir = models_dir / name
        if not (mdir / "inference_config.json").exists():
            raise FileNotFoundError(f"Trained model '{name}' not found at {mdir}.")

        cfg_json = read_json(mdir / "inference_config.json")
        meta = cfg_json.get("metadata") or {}
        model = _load_model_from_dir(mdir, device=device)
        threshold = float(threshold_override if threshold_override is not None else model.threshold)
        t_inf0 = time.perf_counter()
        if isinstance(model, TransformerBugClassifier):
            probs = model.predict_proba(test_codes, use_sliding_window=use_sliding_window)
        elif (
            isinstance(model, (ImprovedBugClassifier, EmbeddingBugClassifier, LocalizedBlockBugClassifier))
            and model.feature_profile in CONTEXT_FEATURE_PROFILES
        ):
            if test_contexts_cached is None:
                test_contexts_cached = build_context_list_for_dataframe(test_df)[0]
            probs = model.predict_proba(test_codes, contexts=test_contexts_cached)
        else:
            probs = model.predict_proba(test_codes)
        inf_sec = time.perf_counter() - t_inf0

        metrics = compute_classification_metrics(
            y_test,
            probs,
            threshold=threshold,
            target_precision=target_precision,
            target_accuracy=target_accuracy,
            min_class_recall=min_class_recall,
        )
        metrics["inference_duration_seconds"] = round(float(inf_sec), 4)
        if "repository" in test_df.columns:
            cluster_col = "repo_family" if "repo_family" in test_df.columns else "repository"
            cluster_vals = (
                test_df[cluster_col].replace("", np.nan).fillna(test_df["repository"]).astype(str).tolist()
            )
            metrics["test_repositories"] = int(test_df["repository"].astype(str).str.lower().nunique())
            metrics["test_repo_families"] = int(len({v.lower() for v in cluster_vals if v}))
            metrics["cluster_bootstrap_ci95"] = compute_repo_cluster_bootstrap_ci(
                y_test,
                probs,
                cluster_vals,
                threshold=threshold,
                n_bootstrap=2000,
                seed=42,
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

        val_metrics = meta.get("validation_metrics") or (
            (val_comp.get("models") or {}).get(name, {}).get("validation_metrics")
        )
        test_results[name] = {
            "dataset_version": dataset_version,
            "validation_metrics": val_metrics,
            "test_metrics": metrics,
            "breakdown_by_sample_type": by_type,
            "breakdown_by_source": by_source,
        }

        if meta.get("experiment_id"):
            exp_mgr.update_test_evaluation(meta["experiment_id"], metrics, dataset_version)
        registry.update_test_evaluation(name, metrics, dataset_version)

        logger.info(
            f"[TEST:{name}@{dataset_version}] th={threshold:.4f} | "
            f"Acc={metrics['accuracy']:.4f} | BalAcc={metrics.get('balanced_accuracy', 0.0):.4f} | "
            f"Clean_Rec={metrics['recall_clean']:.4f} | Bug_Rec={metrics['recall_bugged']:.4f} | "
            f"Macro_F1={metrics['macro_f1']:.4f} | Target>=0.80: {metrics['accuracy_target_achieved']}"
        )
        del model
        clear_device_cache()

    best_name = val_comp.get("best_model")
    if not best_name or best_name not in test_results:
        best_name = max(
            test_results.keys(),
            key=lambda k: (
                (test_results[k].get("validation_metrics") or {}).get("accuracy", 0.0),
                (test_results[k].get("validation_metrics") or {}).get("balanced_accuracy", 0.0),
                (test_results[k].get("validation_metrics") or {}).get("macro_f1", 0.0),
            ),
        )

    plot_pr_curve(y_test, pr_curves, reports_dir / "pr_curve_comparison.png", target_precision=target_precision)
    plot_roc_curve(y_test, pr_curves, reports_dir / "roc_curve_comparison.png")
    plot_model_comparison(
        test_results,
        reports_dir / "model_comparison.png",
        target_accuracy=target_accuracy,
        target_precision=target_precision,
    )
    ds_summary = {
        "test_samples": int(len(test_df)),
        "test_repositories": int(test_df["repository"].astype(str).str.lower().nunique())
        if "repository" in test_df.columns
        else 0,
        "test_class_distribution": {
            "clean_0": int((y_test == 0).sum()),
            "bugged_1": int((y_test == 1).sum()),
        },
        "test_sample_types": (
            {str(k): int(v) for k, v in test_df["sample_type"].value_counts().to_dict().items()}
            if "sample_type" in test_df.columns
            else {}
        ),
    }
    report_paths = write_evaluation_reports(
        model_results=test_results,
        best_model_name=best_name,
        reports_dir=reports_dir,
        target_accuracy=target_accuracy,
        target_precision=target_precision,
        dataset_summary=ds_summary,
    )

    return {
        "best_model": best_name,
        "dataset_version": dataset_version,
        "test_results": test_results,
        "report_paths": {k: str(v) for k, v in report_paths.items()},
    }
