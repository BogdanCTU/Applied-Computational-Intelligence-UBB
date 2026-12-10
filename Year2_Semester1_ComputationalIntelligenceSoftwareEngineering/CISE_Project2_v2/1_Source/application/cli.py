"""Command-line interface for dataset collection, audit, training, evaluation, inference, and GUI."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

_SOURCE_ROOT = Path(__file__).resolve().parents[1]
if str(_SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(_SOURCE_ROOT))

from application.config import (
    AUDIT_REPORTS_DIR,
    BEST_MODEL_DIR,
    DEFAULT_DATASET_VERSION,
    DEFAULT_FEATURE_PROFILE,
    ERROR_ANALYSIS_DIR,
    METADATA_PATH,
    MODELS_DIR,
    PREDICTIONS_DIR,
    PROCESSED_DATA_DIR,
    RAW_DATA_DIR,
    REPORTS_DIR,
    SPLITS_DATA_DIR,
    BaselineConfig,
    EvaluationConfig,
    SplitConfig,
    TransformerConfig,
)
from application.inference import classify_csharp_code
from dataset.canonical_builder import CANONICAL_SOURCES, build_canonical_dataset
from dataset.collectors.github_commit_miner import GitHubCommitMiner
from dataset.collectors.github_repo_discovery import GitHubRepositoryDiscovery
from dataset.dataset_builder import (
    AVAILABLE_SOURCES,
    run_collection,
    run_preprocess_and_build,
    run_split,
)
from dataset.preprocessors.roslyn_context_features import inspect_csharp_project
from dataset.validators.auditor import run_dataset_audit
from dataset.validators.confounder_audit import run_confounder_audit
from models.cv_evaluator import run_controlled_context_experiments
from models.error_analyzer import run_advanced_error_analysis, run_error_analysis_all
from models.experiment_manager import ModelRegistry
from models.improved_models import SUPPORTED_FEATURE_PROFILES
from models.learning_curve import run_learning_curve_experiment
from models.trainer import SUPPORTED_TRAIN_MODELS, evaluate_models_on_test, train_and_select_models


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="application.cli",
        description="C# Bug Detection ML Classifier CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # collect
    p_collect = sub.add_parser("collect", help="Collect raw C# bug datasets from configured sources.")
    p_collect.add_argument(
        "--sources",
        nargs="+",
        default=list(AVAILABLE_SOURCES),
        choices=list(AVAILABLE_SOURCES),
        help="Dataset sources to collect.",
    )
    p_collect.add_argument("--limit", type=int, default=None, help="Optional per-source record limit.")
    p_collect.add_argument("--force", action="store_true", help="Re-download/re-collect ignoring cache.")
    p_collect.add_argument("--github-repos", type=int, default=8, help="Max GitHub repositories.")
    p_collect.add_argument("--github-commits", type=int, default=20, help="Max commits per GitHub repo.")
    p_collect.add_argument("--cvefixes-db", type=Path, default=None, help="Optional local CVEfixes SQLite path.")
    p_collect.add_argument("--cvefixes-max-rows", type=int, default=None, help="Max CVEfixes parquet rows to scan.")
    p_collect.add_argument("--cvefixes-timeout", type=int, default=90, help="Timeout seconds for CVEfixes scan.")
    p_collect.add_argument("--raw-dir", type=Path, default=RAW_DATA_DIR, help="Raw data output directory.")

    # preprocess
    p_prep = sub.add_parser("preprocess", help="Preprocess, clean, and deduplicate raw records.")
    p_prep.add_argument("--sources", nargs="+", default=list(AVAILABLE_SOURCES), help="Sources to include.")
    p_prep.add_argument("--min-confidence", choices=["low", "medium", "high"], default="low")
    p_prep.add_argument("--raw-dir", type=Path, default=RAW_DATA_DIR)
    p_prep.add_argument("--output-dir", type=Path, default=PROCESSED_DATA_DIR)

    # mine-github
    p_mine = sub.add_parser("mine-github", help="Discover C# repositories and mine verified GitHub bug-fix pairs.")
    p_mine.add_argument("--max-repos", type=int, default=25, help="Max C# repositories to inspect.")
    p_mine.add_argument("--max-commits", type=int, default=40, help="Max commits per repository.")
    p_mine.add_argument("--limit", type=int, default=None, help="Optional max records cap.")
    p_mine.add_argument("--force", action="store_true", help="Ignore cached checkpoints.")
    p_mine.add_argument("--diagnostics", action="store_true", help="Print GitHub API rate-limit diagnostics only.")

    # build-dataset (canonical audited dataset + leakage-free splits)
    p_build = sub.add_parser("build-dataset", help="Build the canonical audited dataset and leakage-free splits.")
    p_build.add_argument("--sources", nargs="+", default=list(CANONICAL_SOURCES), help="Sources to include.")
    p_build.add_argument("--min-confidence", choices=["low", "medium", "high"], default="low")
    p_build.add_argument("--seed", type=int, default=42)
    p_build.add_argument("--sib-frac", type=float, default=0.50, help="Fraction of InferredBugs clean twins replaced with matched hard clean siblings.")
    p_build.add_argument("--sib-frac-commitpack", type=float, default=0.30, help="Fraction of CommitPack clean twins replaced with matched hard clean siblings.")
    p_build.add_argument("--raw-dir", type=Path, default=RAW_DATA_DIR)
    p_build.add_argument("--processed-dir", type=Path, default=PROCESSED_DATA_DIR)
    p_build.add_argument("--splits-dir", type=Path, default=SPLITS_DATA_DIR)
    p_build.add_argument("--metadata-path", type=Path, default=METADATA_PATH)
    p_build.add_argument("--reports-dir", type=Path, default=REPORTS_DIR)

    # confounder-audit
    p_conf = sub.add_parser("confounder-audit", help="Run dataset confounder and genuine-signal checks.")
    p_conf.add_argument("--splits-dir", type=Path, default=SPLITS_DATA_DIR)
    p_conf.add_argument("--output", type=Path, default=REPORTS_DIR / "confounder_audit.json")
    p_conf.add_argument("--seed", type=int, default=42)

    # split
    p_split = sub.add_parser("split", help="Create deterministic leakage-free train/val/test splits.")
    p_split.add_argument("--seed", type=int, default=42)
    p_split.add_argument("--train-ratio", type=float, default=0.70)
    p_split.add_argument("--val-ratio", type=float, default=0.15)
    p_split.add_argument("--test-ratio", type=float, default=0.15)
    p_split.add_argument("--group-by", choices=["repository", "commit_pair"], default="repository")
    p_split.add_argument("--processed-dir", type=Path, default=PROCESSED_DATA_DIR)
    p_split.add_argument("--output-dir", type=Path, default=SPLITS_DATA_DIR)

    # audit-dataset
    p_audit = sub.add_parser("audit-dataset", help="Audit quality and leakage of the canonical dataset.")
    p_audit.add_argument("--output-dir", type=Path, default=AUDIT_REPORTS_DIR)
    p_audit.add_argument("--seed", type=int, default=42)

    # error-analysis
    p_err = sub.add_parser("error-analysis", help="Analyze held-out test prediction errors.")
    p_err.add_argument("--predictions-dir", type=Path, default=PREDICTIONS_DIR)
    p_err.add_argument("--splits-dir", type=Path, default=SPLITS_DATA_DIR)
    p_err.add_argument("--output-dir", type=Path, default=ERROR_ANALYSIS_DIR)
    p_err.add_argument("--pattern", type=str, default="test_predictions_*.csv")

    # advanced-error-analysis
    p_aerr = sub.add_parser(
        "advanced-error-analysis",
        help="Run multi-dimensional AST/Roslyn/pair error analysis on val or frozen test splits.",
    )
    p_aerr.add_argument("--split", choices=["val", "test"], default="val")
    p_aerr.add_argument("--predictions-dir", type=Path, default=None)
    p_aerr.add_argument("--models", nargs="+", default=None)
    p_aerr.add_argument("--models-dir", type=Path, default=MODELS_DIR)
    p_aerr.add_argument("--device", choices=["auto", "cpu", "cuda", "mps"], default="auto")
    p_aerr.add_argument("--output-dir", type=Path, default=ERROR_ANALYSIS_DIR)

    # list-models
    p_list = sub.add_parser("list-models", help="Sync and list models in the model registry.")
    p_list.add_argument("--models-dir", type=Path, default=MODELS_DIR)

    # train
    p_train = sub.add_parser("train", help="Train models on the canonical dataset and select the best model on validation accuracy.")
    p_train.add_argument(
        "--models",
        nargs="+",
        default=["baseline_lr", "baseline_svm", "ast_rf", "ast_et", "ast_hgb", "hybrid_lr", "hybrid_ensemble"],
        help=f"Models to train ({', '.join(SUPPORTED_TRAIN_MODELS)}).",
    )
    p_train.add_argument(
        "--feature-profile",
        choices=list(SUPPORTED_FEATURE_PROFILES),
        default=DEFAULT_FEATURE_PROFILE,
        help="Feature profile for improved ML models.",
    )
    p_train.add_argument("--pretrained-model", type=str, default=None, help="Override HF pretrained model ID.")
    p_train.add_argument("--epochs", type=int, default=3)
    p_train.add_argument("--batch-size", type=int, default=8)
    p_train.add_argument("--learning-rate", type=float, default=3e-5)
    p_train.add_argument("--max-length", type=int, default=256)
    p_train.add_argument("--freeze-layers", type=int, default=6, help="Freeze embeddings + bottom N transformer layers.")
    p_train.add_argument("--no-class-weights", action="store_true")
    p_train.add_argument("--seed", type=int, default=42)
    p_train.add_argument("--device", choices=["auto", "cpu", "cuda", "mps"], default="auto")
    p_train.add_argument("--target-accuracy", type=float, default=0.80)
    p_train.add_argument("--min-class-recall", type=float, default=0.70)
    p_train.add_argument("--threshold", type=float, default=None, help="Optional fixed threshold.")
    p_train.add_argument("--no-update-best", action="store_true", help="Do not overwrite 4_Build/models/best_model.")
    p_train.add_argument("--splits-dir", type=Path, default=None)
    p_train.add_argument("--output-dir", type=Path, default=MODELS_DIR)
    p_train.add_argument("--reports-dir", type=Path, default=REPORTS_DIR)

    # evaluate
    p_eval = sub.add_parser("evaluate", help="Evaluate trained models on the canonical held-out test split.")
    p_eval.add_argument("--models", nargs="+", default=None, help="Specific trained model folder names.")
    p_eval.add_argument("--device", choices=["auto", "cpu", "cuda", "mps"], default="auto")
    p_eval.add_argument("--target-accuracy", type=float, default=0.80)
    p_eval.add_argument("--min-class-recall", type=float, default=0.70)
    p_eval.add_argument("--threshold", type=float, default=None, help="Optional override threshold.")
    p_eval.add_argument("--sliding-window", action="store_true", help="Enable sliding-window inference for long files.")
    p_eval.add_argument("--splits-dir", type=Path, default=None)
    p_eval.add_argument("--models-dir", type=Path, default=MODELS_DIR)
    p_eval.add_argument("--reports-dir", type=Path, default=REPORTS_DIR)
    p_eval.add_argument("--predictions-dir", type=Path, default=PREDICTIONS_DIR)
    p_eval.add_argument("--val-comparison", type=Path, default=None)

    # predict
    p_pred = sub.add_parser("predict", help="Run real-time local inference on C# source code.")
    src_group = p_pred.add_mutually_exclusive_group(required=True)
    src_group.add_argument("--file", type=Path, help="Path to a .cs file to classify.")
    src_group.add_argument("--code", type=str, help="Inline C# source code string.")
    p_pred.add_argument("--model-dir", type=Path, default=BEST_MODEL_DIR)
    p_pred.add_argument("--device", choices=["auto", "cpu", "cuda", "mps"], default="auto")
    p_pred.add_argument("--threshold", type=float, default=None)
    p_pred.add_argument("--project", type=Path, default=None, help="Optional .csproj, .sln, or C# project dir.")
    p_pred.add_argument("--enclosing-file", type=Path, default=None, help="Optional enclosing .cs file for context.")

    # analyze-project
    p_proj = sub.add_parser("analyze-project", help="Inspect a .csproj, .sln, or C# directory with Roslyn.")
    p_proj.add_argument("--project", type=Path, required=True, help="Path to .csproj, .sln, or project directory.")
    p_proj.add_argument("--target-file", type=str, default=None)
    p_proj.add_argument("--target-method", type=str, default=None)

    # cv-experiments
    p_cv = sub.add_parser(
        "cv-experiments",
        help="Run reproducible 5-fold repository-grouped CV and feature-profile ablation.",
    )
    p_cv.add_argument(
        "--profiles",
        nargs="+",
        default=[
            "baseline_ast",
            "enhanced_ast",
            "roslyn_semantic",
            "roslyn_project_context",
            "combined_context",
        ],
    )
    p_cv.add_argument(
        "--models",
        nargs="+",
        default=["ast_hgb", "ast_rf", "ast_et", "hybrid_lr", "hybrid_ensemble"],
    )
    p_cv.add_argument("--n-splits", type=int, default=5)
    p_cv.add_argument("--seed", type=int, default=42)
    p_cv.add_argument("--reports-dir", type=Path, default=REPORTS_DIR / "cv_experiments")
    p_cv.add_argument(
        "--no-save-artifacts",
        action="store_true",
        help="Reproduce CV/validation metrics without overwriting saved model artifacts.",
    )

    # learning-curve
    p_lc = sub.add_parser("learning-curve", help="Run learning-curve experiments across training fractions.")
    p_lc.add_argument("--models", nargs="+", default=["ast_et", "emb_ast_hybrid_lr"])
    p_lc.add_argument("--fractions", nargs="+", type=float, default=[0.10, 0.25, 0.50, 0.75, 1.00])
    p_lc.add_argument("--splits-dir", type=Path, default=SPLITS_DATA_DIR)
    p_lc.add_argument("--reports-dir", type=Path, default=REPORTS_DIR)
    p_lc.add_argument("--seed", type=int, default=42)
    p_lc.add_argument("--device", choices=["auto", "cpu", "cuda", "mps"], default="auto")

    # app
    p_app = sub.add_parser("app", help="Launch the local Streamlit web interface.")
    p_app.add_argument("--port", type=int, default=8501)
    p_app.add_argument("--address", type=str, default="127.0.0.1")
    p_app.add_argument("--headless", action="store_true", help="Run without automatically opening a browser tab.")

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "collect":
            res = run_collection(
                sources=args.sources,
                limit_per_source=args.limit,
                force=args.force,
                github_max_repos=args.github_repos,
                github_max_commits=args.github_commits,
                cvefixes_db_path=args.cvefixes_db,
                cvefixes_max_scan_rows=args.cvefixes_max_rows,
                cvefixes_timeout_seconds=args.cvefixes_timeout,
                raw_dir=args.raw_dir,
            )
            print(json.dumps(res, indent=2, default=str))
            return 0

        if args.command == "preprocess":
            _, meta = run_preprocess_and_build(
                sources=args.sources,
                min_confidence=args.min_confidence,
                raw_dir=args.raw_dir,
                processed_dir=args.output_dir,
            )
            print(json.dumps(meta["dataset_statistics"], indent=2))
            return 0

        if args.command == "mine-github":
            if args.diagnostics:
                diag = GitHubRepositoryDiscovery().get_rate_limit_diagnostics()
                print(json.dumps(diag, indent=2, default=str))
                return 0
            res = GitHubCommitMiner().collect(
                limit=args.limit,
                force=args.force,
                max_repos=args.max_repos,
                max_commits_per_repo=args.max_commits,
            )
            print(json.dumps({k: v for k, v in res.items() if k != "processed_commits"}, indent=2, default=str))
            return 0

        if args.command == "build-dataset":
            meta = build_canonical_dataset(
                sources=args.sources,
                min_confidence=args.min_confidence,
                raw_dir=args.raw_dir,
                processed_dir=args.processed_dir,
                splits_dir=args.splits_dir,
                metadata_path=args.metadata_path,
                reports_dir=args.reports_dir,
                seed=args.seed,
                sib_frac=args.sib_frac,
                sib_frac_commitpack=args.sib_frac_commitpack,
            )
            print(json.dumps(meta, indent=2, default=str))
            return 0

        if args.command == "confounder-audit":
            res = run_confounder_audit(
                splits_dir=args.splits_dir,
                output_path=args.output,
                seed=args.seed,
            )
            print(json.dumps(res, indent=2, default=str))
            return 0

        if args.command == "split":
            if abs((args.train_ratio + args.val_ratio + args.test_ratio) - 1.0) > 1e-6:
                raise ValueError("train-ratio + val-ratio + test-ratio must sum to 1.0.")
            split_meta = run_split(
                processed_dir=args.processed_dir,
                splits_dir=args.output_dir,
                split_config=SplitConfig(
                    train_ratio=args.train_ratio,
                    val_ratio=args.val_ratio,
                    test_ratio=args.test_ratio,
                    seed=args.seed,
                    group_by=args.group_by,
                ),
            )
            print(json.dumps(split_meta, indent=2))
            return 0

        if args.command == "audit-dataset":
            res = run_dataset_audit(
                output_dir=args.output_dir,
                seed=args.seed,
            )
            print(json.dumps(res, indent=2, default=str))
            return 0

        if args.command == "error-analysis":
            res = run_error_analysis_all(
                predictions_dir=args.predictions_dir,
                splits_dir=args.splits_dir,
                output_dir=args.output_dir,
                file_pattern=args.pattern,
            )
            print(json.dumps(res, indent=2, default=str))
            return 0

        if args.command == "advanced-error-analysis":
            res = run_advanced_error_analysis(
                dataset_version=DEFAULT_DATASET_VERSION,
                split_name=args.split,
                output_dir=args.output_dir,
                predictions_dir=args.predictions_dir,
                model_names=args.models,
                models_dir=args.models_dir,
                device=args.device,
            )
            print(json.dumps({"dataset_version": res["dataset_version"], "split": res["split_name"], "models": list(res["models"].keys())}, indent=2))
            return 0

        if args.command == "list-models":
            reg = ModelRegistry(models_dir=args.models_dir)
            models = reg.sync_existing_models()
            print(json.dumps(models, indent=2, default=str))
            return 0

        if args.command == "train":
            b_cfg = BaselineConfig(seed=args.seed)
            t_cfg = TransformerConfig(
                epochs=args.epochs,
                batch_size=args.batch_size,
                learning_rate=args.learning_rate,
                max_length=args.max_length,
                freeze_bottom_layers=args.freeze_layers,
                use_class_weights=not args.no_class_weights,
                seed=args.seed,
                device=args.device,
            )
            e_cfg = EvaluationConfig(
                target_accuracy=args.target_accuracy,
                min_class_recall=args.min_class_recall,
            )
            res = train_and_select_models(
                model_keys=args.models,
                splits_dir=args.splits_dir,
                models_dir=args.output_dir,
                best_model_dir=args.output_dir / "best_model",
                reports_dir=args.reports_dir,
                baseline_config=b_cfg,
                transformer_config=t_cfg,
                eval_config=e_cfg,
                custom_pretrained_model=args.pretrained_model,
                explicit_threshold=args.threshold,
                dataset_version=DEFAULT_DATASET_VERSION,
                version_tag="",
                feature_profile=args.feature_profile,
                update_best_model=not args.no_update_best,
            )
            print(json.dumps(res, indent=2, default=str))
            return 0

        if args.command == "evaluate":
            res = evaluate_models_on_test(
                splits_dir=args.splits_dir,
                models_dir=args.models_dir,
                reports_dir=args.reports_dir,
                predictions_dir=args.predictions_dir,
                model_names=args.models,
                device=args.device,
                target_accuracy=args.target_accuracy,
                min_class_recall=args.min_class_recall,
                threshold_override=args.threshold,
                use_sliding_window=args.sliding_window,
                dataset_version=DEFAULT_DATASET_VERSION,
                validation_comparison_path=args.val_comparison,
            )
            print(json.dumps(res, indent=2, default=str))
            return 0

        if args.command == "predict":
            if args.file is not None:
                if not args.file.exists():
                    raise FileNotFoundError(f"Input C# file not found: {args.file}")
                code = args.file.read_text(encoding="utf-8", errors="replace")
            else:
                code = args.code
            enc_text: Optional[str] = None
            if args.enclosing_file is not None:
                if not args.enclosing_file.exists():
                    raise FileNotFoundError(f"Enclosing C# file not found: {args.enclosing_file}")
                enc_text = args.enclosing_file.read_text(encoding="utf-8", errors="replace")
            res = classify_csharp_code(
                source_code=code,
                model_dir=args.model_dir,
                device=args.device,
                threshold_override=args.threshold,
                project_path=args.project,
                enclosing_file=enc_text,
                target_file_path=str(args.file) if args.file is not None else None,
            )
            print(json.dumps(res, indent=2))
            return 0

        if args.command == "analyze-project":
            res = inspect_csharp_project(
                project_path=args.project,
                target_file=args.target_file,
                target_method=args.target_method,
            )
            print(json.dumps(res, indent=2))
            return 0

        if args.command == "cv-experiments":
            res = run_controlled_context_experiments(
                dataset_version=DEFAULT_DATASET_VERSION,
                profiles=args.profiles,
                model_variants=args.models,
                n_cv_splits=args.n_splits,
                seed=args.seed,
                reports_dir=args.reports_dir,
                save_artifacts=not args.no_save_artifacts,
            )
            summary_out = {
                "dataset_version": res["dataset_version"],
                "pr_curve_plot": res["pr_curve_plot"],
                "runs": {
                    mid: {
                        "oof_pr_auc": r["cv_metrics"]["oof_pr_auc"],
                        "val_pr_auc": r["validation_metrics_p80"]["pr_auc"],
                    }
                    for mid, r in res["runs"].items()
                },
            }
            print(json.dumps(summary_out, indent=2))
            return 0

        if args.command == "learning-curve":
            res = run_learning_curve_experiment(
                model_keys=args.models,
                fractions=args.fractions,
                splits_dir=args.splits_dir,
                reports_dir=args.reports_dir,
                seed=args.seed,
                device=args.device,
            )
            print(json.dumps(res, indent=2, default=str))
            return 0

        if args.command == "app":
            app_path = Path(__file__).resolve().parent / "app.py"
            print(f"Launching C# Bug Detection Classifier at http://{args.address}:{args.port}")
            cmd = [
                sys.executable,
                "-m",
                "streamlit",
                "run",
                str(app_path),
                "--server.port",
                str(args.port),
                "--server.address",
                str(args.address),
            ]
            if args.headless:
                cmd.extend(["--server.headless", "true"])
            return subprocess.call(cmd)

    except Exception as exc:
        print(f"Error [{args.command}]: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
