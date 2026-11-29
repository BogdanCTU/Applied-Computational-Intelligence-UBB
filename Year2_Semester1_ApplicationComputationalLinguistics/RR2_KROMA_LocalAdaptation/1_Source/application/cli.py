"""CLI for local Ollama ontology matching checks, single runs, ablations, and comparisons."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from ..adapters.ollama.metadata import (
    DEFAULT_MAX_PARAMETERS,
    DEFAULT_OLLAMA_ENDPOINT,
    check_ollama_health,
    list_verified_local_models,
)
from ..evaluation.comparison import generate_comparison_outputs
from .config import load_experiment_config
from .local_pipeline import LocalKromaPipeline


def build_cli_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m 1_Source.application.cli",
        description="Local LLM Ontology Matching Experiment Runner (Python 3.13 + Ollama)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_health = sub.add_parser("check-ollama", help="Check local Ollama server connectivity")
    p_health.add_argument("--endpoint", default=DEFAULT_OLLAMA_ENDPOINT)

    p_list = sub.add_parser("list-models", help="List local Ollama models with <=4B parameter verification")
    p_list.add_argument("--endpoint", default=DEFAULT_OLLAMA_ENDPOINT)
    p_list.add_argument("--max-params", type=int, default=DEFAULT_MAX_PARAMETERS)

    p_run = sub.add_parser("run", help="Execute one configured local experiment")
    p_run.add_argument("--config", required=True, help="Path to YAML or JSON experiment config")
    p_run.add_argument("--resume", default=None, help="Existing experiment_id to resume")
    p_run.add_argument("--temporal-root", default=None, help="Override ExperimentConfig.temporal_root")
    p_run.add_argument("--build-root", default=None, help="Override ExperimentConfig.build_root")

    p_abl = sub.add_parser("run-ablations", help="Run a directory of ablation configs sequentially")
    p_abl.add_argument(
        "--configs-dir",
        default="1_Source/experiments/configs/deterministic_bio_mini",
        help="Directory containing YAML/JSON configs",
    )
    p_abl.add_argument("--pattern", default="*.yaml", help="Glob pattern for configs")
    p_abl.add_argument("--temporal-root", default=None, help="Override ExperimentConfig.temporal_root")
    p_abl.add_argument("--build-root", default=None, help="Override ExperimentConfig.build_root")

    p_cmp = sub.add_parser("compare", help="Generate comparison CSV/JSON/Markdown reports")
    p_cmp.add_argument("--metrics-dir", default="4_Build/oaei_benchmarks/metrics")
    p_cmp.add_argument("--comparisons-dir", default="4_Build/analysis")
    p_cmp.add_argument("--reports-dir", default="4_Build/analysis")

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_cli_parser()
    args = parser.parse_args(argv)

    if args.command == "check-ollama":
        ok = check_ollama_health(args.endpoint)
        print(json.dumps({"endpoint": args.endpoint, "healthy": ok}, indent=2))
        return 0 if ok else 1

    if args.command == "list-models":
        models = list_verified_local_models(endpoint=args.endpoint, max_parameters=args.max_params)
        print(json.dumps(models, indent=2))
        return 0

    if args.command == "run":
        cfg = load_experiment_config(args.config)
        if args.temporal_root:
            cfg.temporal_root = args.temporal_root
        if args.build_root:
            cfg.build_root = args.build_root
        report = LocalKromaPipeline(cfg, resume_id=args.resume).execute()
        print(json.dumps(report, indent=2))
        return 0

    if args.command == "run-ablations":
        cfg_dir = Path(args.configs_dir)
        files = sorted(cfg_dir.glob(args.pattern))
        if not files:
            print(f"No configs matching {args.pattern} in {cfg_dir}", file=sys.stderr)
            return 1
        summaries = []
        build_roots = set()
        for cfg_file in files:
            print(f"\n=== Running {cfg_file.name} ===")
            cfg = load_experiment_config(cfg_file)
            if args.temporal_root:
                cfg.temporal_root = args.temporal_root
            if args.build_root:
                cfg.build_root = args.build_root
            build_roots.add(cfg.build_root)
            rep = LocalKromaPipeline(cfg).execute()
            summaries.append(
                {
                    "config": cfg_file.name,
                    "experiment_id": rep["experiment_id"],
                    "mode": rep["mode"],
                    "model": rep["model"],
                    "f1": rep["f1"],
                    "precision": rep["precision"],
                    "recall": rep["recall"],
                }
            )
        target_build = Path(args.build_root or (next(iter(build_roots)) if len(build_roots) == 1 else "4_Build"))
        outputs = generate_comparison_outputs(
            metrics_dir=str(target_build / "metrics"),
            comparisons_dir=str(target_build / "comparisons"),
            reports_dir=str(target_build / "reports"),
        )
        print("\n=== Ablation Summary ===")
        print(json.dumps({"runs": summaries, "comparison_outputs": outputs}, indent=2))
        return 0

    if args.command == "compare":
        outputs = generate_comparison_outputs(
            metrics_dir=args.metrics_dir,
            comparisons_dir=args.comparisons_dir,
            reports_dir=args.reports_dir,
        )
        print(json.dumps(outputs, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
