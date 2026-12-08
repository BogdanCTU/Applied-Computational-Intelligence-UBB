"""Command-line interface for dataset collection, building, training, evaluation, inference, and GUI."""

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
    BEST_MODEL_DIR,
    METADATA_PATH,
    MODELS_DIR,
    PREDICTIONS_DIR,
    PROCESSED_DATA_DIR,
    RAW_DATA_DIR,
    REPORTS_DIR,
    SPLITS_DATA_DIR,
    BaselineConfig,
    DatasetConfig,
    EvaluationConfig,
    SplitConfig,
    TransformerConfig,
)
from application.inference import classify_csharp_code
from dataset.dataset_builder import (
    AVAILABLE_SOURCES,
    run_collection,
    run_preprocess_and_build,
    run_split,
)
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

    # build-dataset
    p_build = sub.add_parser("build-dataset", help="Build unified dataset and generate leakage-free splits.")
    p_build.add_argument("--sources", nargs="+", default=list(AVAILABLE_SOURCES), help="Sources to include.")
    p_build.add_argument("--min-confidence", choices=["low", "medium", "high"], default="low")
    p_build.add_argument("--seed", type=int, default=42)
    p_build.add_argument("--raw-dir", type=Path, default=RAW_DATA_DIR)
    p_build.add_argument("--processed-dir", type=Path, default=PROCESSED_DATA_DIR)
    p_build.add_argument("--splits-dir", type=Path, default=SPLITS_DATA_DIR)
    p_build.add_argument("--skip-split", action="store_true", help="Only build unified dataset without splitting.")

    # split
    p_split = sub.add_parser("split", help="Create deterministic leakage-free train/val/test splits.")
    p_split.add_argument("--seed", type=int, default=42)
    p_split.add_argument("--train-ratio", type=float, default=0.70)
    p_split.add_argument("--val-ratio", type=float, default=0.15)
    p_split.add_argument("--test-ratio", type=float, default=0.15)
    p_split.add_argument("--group-by", choices=["repository", "commit_pair"], default="repository")
    p_split.add_argument("--processed-dir", type=Path, default=PROCESSED_DATA_DIR)
    p_split.add_argument("--output-dir", type=Path, default=SPLITS_DATA_DIR)

    # train
    p_train = sub.add_parser("train", help="Train models and select the best model on validation split.")
    p_train.add_argument(
        "--models",
        nargs="+",
        default=list(SUPPORTED_TRAIN_MODELS),
        help=f"Models to train ({', '.join(SUPPORTED_TRAIN_MODELS)}).",
    )
    p_train.add_argument("--pretrained-model", type=str, default=None, help="Override HF pretrained model ID.")
    p_train.add_argument("--epochs", type=int, default=3)
    p_train.add_argument("--batch-size", type=int, default=8)
    p_train.add_argument("--learning-rate", type=float, default=3e-5)
    p_train.add_argument("--max-length", type=int, default=256)
    p_train.add_argument("--freeze-layers", type=int, default=6, help="Freeze embeddings + bottom N transformer layers.")
    p_train.add_argument("--seed", type=int, default=42)
    p_train.add_argument("--device", choices=["auto", "cpu", "cuda", "mps"], default="auto")
    p_train.add_argument("--target-precision", type=float, default=0.80)
    p_train.add_argument("--threshold", type=float, default=None, help="Optional fixed threshold.")
    p_train.add_argument("--splits-dir", type=Path, default=SPLITS_DATA_DIR)
    p_train.add_argument("--output-dir", type=Path, default=MODELS_DIR)
    p_train.add_argument("--reports-dir", type=Path, default=REPORTS_DIR)

    # evaluate
    p_eval = sub.add_parser("evaluate", help="Evaluate trained models on the held-out test split.")
    p_eval.add_argument("--models", nargs="+", default=None, help="Specific trained model folder names.")
    p_eval.add_argument("--device", choices=["auto", "cpu", "cuda", "mps"], default="auto")
    p_eval.add_argument("--target-precision", type=float, default=0.80)
    p_eval.add_argument("--threshold", type=float, default=None, help="Optional override threshold.")
    p_eval.add_argument("--sliding-window", action="store_true", help="Enable sliding-window inference for long files.")
    p_eval.add_argument("--splits-dir", type=Path, default=SPLITS_DATA_DIR)
    p_eval.add_argument("--models-dir", type=Path, default=MODELS_DIR)
    p_eval.add_argument("--reports-dir", type=Path, default=REPORTS_DIR)
    p_eval.add_argument("--predictions-dir", type=Path, default=PREDICTIONS_DIR)

    # predict
    p_pred = sub.add_parser("predict", help="Run real-time local inference on C# source code.")
    src_group = p_pred.add_mutually_exclusive_group(required=True)
    src_group.add_argument("--file", type=Path, help="Path to a .cs file to classify.")
    src_group.add_argument("--code", type=str, help="Inline C# source code string.")
    p_pred.add_argument("--model-dir", type=Path, default=BEST_MODEL_DIR)
    p_pred.add_argument("--device", choices=["auto", "cpu", "cuda", "mps"], default="auto")
    p_pred.add_argument("--threshold", type=float, default=None)

    # app
    p_app = sub.add_parser("app", help="Launch the local Streamlit web interface.")
    p_app.add_argument("--port", type=int, default=8501)
    p_app.add_argument("--address", type=str, default="127.0.0.1")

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

        if args.command == "build-dataset":
            _, meta = run_preprocess_and_build(
                sources=args.sources,
                min_confidence=args.min_confidence,
                raw_dir=args.raw_dir,
                processed_dir=args.processed_dir,
            )
            if not args.skip_split:
                split_meta = run_split(
                    processed_dir=args.processed_dir,
                    splits_dir=args.splits_dir,
                    metadata_path=METADATA_PATH,
                    split_config=SplitConfig(seed=args.seed),
                )
                meta["split_metadata"] = split_meta
            print(json.dumps(meta, indent=2, default=str))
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

        if args.command == "train":
            b_cfg = BaselineConfig(seed=args.seed)
            t_cfg = TransformerConfig(
                epochs=args.epochs,
                batch_size=args.batch_size,
                learning_rate=args.learning_rate,
                max_length=args.max_length,
                freeze_bottom_layers=args.freeze_layers,
                seed=args.seed,
                device=args.device,
            )
            e_cfg = EvaluationConfig(target_precision=args.target_precision)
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
                target_precision=args.target_precision,
                threshold_override=args.threshold,
                use_sliding_window=args.sliding_window,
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
            res = classify_csharp_code(
                source_code=code,
                model_dir=args.model_dir,
                device=args.device,
                threshold_override=args.threshold,
            )
            print(json.dumps(res, indent=2))
            return 0

        if args.command == "app":
            app_path = Path(__file__).resolve().parent / "app.py"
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
                "--server.headless",
                "true",
            ]
            return subprocess.call(cmd)

    except Exception as exc:
        print(f"Error [{args.command}]: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
