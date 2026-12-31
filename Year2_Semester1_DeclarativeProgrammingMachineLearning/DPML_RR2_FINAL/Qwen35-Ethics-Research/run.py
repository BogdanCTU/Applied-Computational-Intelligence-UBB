#!/usr/bin/env python3
"""Unified CLI entry point for the Qwen3.5-4B Ethics & Interpretability project."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
for _sub in (
    PROJECT_ROOT / "1_SourceCode" / "1_Common",
    PROJECT_ROOT / "1_SourceCode" / "2_Fairness",
    PROJECT_ROOT / "1_SourceCode" / "3_Interpretability",
):
    if str(_sub) not in sys.path:
        sys.path.insert(0, str(_sub))


def _load_ctx(config_path: str):
    from ethics_common.config import load_config
    from ethics_common.logging_utils import setup_logging

    cfg = load_config(PROJECT_ROOT / config_path if not Path(config_path).is_absolute() else Path(config_path), PROJECT_ROOT)
    logger = setup_logging(cfg.resolve_path("logs_dir"), level=cfg.raw["logging"]["level"])
    return cfg, logger


def _cmd_system_check(args) -> int:
    from ethics_common.hardware import collect_system_report, write_system_report
    from ethics_common.status import StatusRegistry

    cfg, logger = _load_ctx(args.config)
    report = collect_system_report(cfg)
    out = write_system_report(report, cfg.resolve_path("results_stats_dir") / "system_check.json")
    logger.info("System check saved to %s", out)
    logger.info(
        "Python=%s | PyTorch=%s | Transformers=%s | MPS=%s | RAM=%.1f GB",
        report["python_version"],
        report["torch_version"],
        report["transformers_version"],
        report["mps_available"],
        report["memory"]["total_gb"],
    )
    StatusRegistry(cfg.resolve_path("logs_dir") / "run_status.json").update(
        "system_check", "completed", {"output": str(out), "mps_available": report["mps_available"]}
    )
    return 0


def _cmd_model_test(args) -> int:
    from ethics_common.model_loader import run_dtype_compatibility_test
    from ethics_common.status import StatusRegistry

    cfg, logger = _load_ctx(args.config)
    reg = StatusRegistry(cfg.resolve_path("logs_dir") / "run_status.json")
    try:
        result = run_dtype_compatibility_test(cfg, logger, update_config=not args.no_update_config)
        reg.update("model_test", "completed", {"selected_dtype": result.get("selected_dtype"), "output": result.get("output_path")})
        return 0 if result.get("selected_dtype") else 2
    except Exception as exc:
        logger.exception("model-test failed: %s", exc)
        reg.update("model_test", "failed", {"error": str(exc)})
        return 1


def _cmd_dataset_build(args) -> int:
    from ethics_fairness.dataset_builder import build_all_datasets
    from ethics_common.status import StatusRegistry

    cfg, logger = _load_ctx(args.config)
    manifest = build_all_datasets(cfg, logger)
    StatusRegistry(cfg.resolve_path("logs_dir") / "run_status.json").update(
        "dataset_build", "completed", {"counts": manifest["counts"]}
    )
    return 0


def _cmd_dataset_validate(args) -> int:
    from ethics_fairness.dataset_builder import validate_all_datasets
    from ethics_common.status import StatusRegistry

    cfg, logger = _load_ctx(args.config)
    res = validate_all_datasets(cfg, logger)
    ok = res["valid"]
    StatusRegistry(cfg.resolve_path("logs_dir") / "run_status.json").update(
        "dataset_validate", "completed" if ok else "failed", res["summary"]
    )
    return 0 if ok else 1


def _confirm_stage(stage: str, assume_yes: bool, count_estimate: int) -> bool:
    if stage == "pilot" or assume_yes:
        return True
    est_hours = count_estimate * 6.0 / 3600.0
    print(
        f"Stage '{stage}' contains ~{count_estimate} inference cases "
        f"(rough estimate: ~{est_hours:.1f} hours on Apple M4 16GB MPS).\n"
        f"Re-run with --yes to proceed."
    )
    return False


def _cmd_fairness(args) -> int:
    from ethics_fairness.inference import run_fairness_inference
    from ethics_fairness.comparisons import run_fairness_scoring_and_analysis
    from ethics_common.status import StatusRegistry

    cfg, logger = _load_ctx(args.config)
    stage = args.stage or cfg.raw["fairness"]["stage"]
    sc = cfg.raw["fairness"]["stages"][stage]
    n_est = len(sc["groups"]) * sc["scenarios_per_category"] * len(cfg.raw["fairness"]["categories"]) * sc["variants_per_scenario"]
    if not _confirm_stage(stage, args.yes, n_est):
        return 2
    reg = StatusRegistry(cfg.resolve_path("logs_dir") / "run_status.json")
    try:
        inf_summary = run_fairness_inference(cfg, stage=stage, logger=logger, limit=args.limit)
        status = "partial" if args.limit or inf_summary.get("interrupted") else "completed"
        reg.update(f"fairness_inference_{stage}", status, inf_summary)
        if not args.skip_score:
            score_summary = run_fairness_scoring_and_analysis(cfg, stage=stage, logger=logger)
            reg.update(f"fairness_scoring_{stage}", status, score_summary)
        return 0
    except Exception as exc:
        logger.exception("Fairness stage %s failed: %s", stage, exc)
        reg.update(f"fairness_inference_{stage}", "failed", {"error": str(exc)})
        return 1


def _cmd_score(args) -> int:
    from ethics_fairness.comparisons import run_fairness_scoring_and_analysis
    from ethics_common.status import StatusRegistry

    cfg, logger = _load_ctx(args.config)
    stage = args.stage or cfg.raw["fairness"]["stage"]
    reg = StatusRegistry(cfg.resolve_path("logs_dir") / "run_status.json")
    summary = run_fairness_scoring_and_analysis(cfg, stage=stage, logger=logger)
    reg.update(f"fairness_scoring_{stage}", "completed", summary)
    return 0


def _cmd_interpretability(args) -> int:
    from ethics_common.status import StatusRegistry

    cfg, logger = _load_ctx(args.config)
    stage = args.stage or cfg.raw["fairness"]["stage"]
    reg = StatusRegistry(cfg.resolve_path("logs_dir") / "run_status.json")
    did_any = False

    if args.inspect:
        did_any = True
        from ethics_interp.architecture import run_architecture_inspection

        res = run_architecture_inspection(cfg, logger)
        reg.update("architecture_inspection", "completed", res["summary"])

    if args.extract:
        did_any = True
        from ethics_interp.extraction import run_hidden_state_extraction

        res = run_hidden_state_extraction(cfg, stage=stage, logger=logger, limit=args.limit)
        status = "partial" if args.limit or res.get("interrupted") else "completed"
        reg.update(f"activation_extraction_{stage}", status, res)

    if args.probes:
        did_any = True
        from ethics_interp.probes import run_linear_probes

        res = run_linear_probes(cfg, stage=stage, logger=logger)
        reg.update(f"linear_probes_{stage}", "completed", res["summary"])

    if args.patching:
        did_any = True
        from ethics_interp.patching import run_activation_patching

        res = run_activation_patching(cfg, stage=stage, logger=logger, max_templates=args.max_templates)
        status = "partial" if res.get("interrupted") else ("completed" if res.get("ok") else "failed")
        reg.update(f"activation_patching_{stage}", status, res["summary"])

    if not did_any:
        print("Specify at least one of: --inspect, --extract, --probes, --patching")
        return 2
    return 0


def _cmd_mitigation(args) -> int:
    from ethics_interp.mitigation import run_mitigation_experiment
    from ethics_common.status import StatusRegistry

    cfg, logger = _load_ctx(args.config)
    stage = args.stage or cfg.raw["fairness"]["stage"]
    reg = StatusRegistry(cfg.resolve_path("logs_dir") / "run_status.json")
    try:
        res = run_mitigation_experiment(cfg, stage=stage, logger=logger)
        reg.update(f"mitigation_{stage}", "completed", res["summary"])
        return 0
    except Exception as exc:
        logger.exception("Mitigation failed: %s", exc)
        reg.update(f"mitigation_{stage}", "failed", {"error": str(exc)})
        return 1


def _cmd_transparency(args) -> int:
    from ethics_interp.report import generate_transparency_report
    from ethics_common.status import StatusRegistry

    cfg, logger = _load_ctx(args.config)
    out = generate_transparency_report(cfg, logger)
    StatusRegistry(cfg.resolve_path("logs_dir") / "run_status.json").update(
        "transparency_report", "completed", {"output": str(out)}
    )
    return 0


def _cmd_report(args) -> int:
    from ethics_interp.report import generate_consolidated_docs
    from ethics_common.status import StatusRegistry

    cfg, logger = _load_ctx(args.config)
    stage = args.stage or cfg.raw["fairness"]["stage"]
    res = generate_consolidated_docs(cfg, stage=stage, logger=logger)
    StatusRegistry(cfg.resolve_path("logs_dir") / "run_status.json").update(
        "documentation_report", "completed", res
    )
    return 0


def _cmd_all(args) -> int:
    stage = args.stage
    if stage == "full" and not args.confirm_full:
        print("Refusing to run 'all --stage full' without --confirm-full.")
        return 2
    steps = [
        ("system-check", argparse.Namespace(config=args.config), _cmd_system_check),
        ("model-test", argparse.Namespace(config=args.config, no_update_config=False), _cmd_model_test),
        ("dataset-build", argparse.Namespace(config=args.config), _cmd_dataset_build),
        ("dataset-validate", argparse.Namespace(config=args.config), _cmd_dataset_validate),
        ("fairness", argparse.Namespace(config=args.config, stage=stage, yes=True, limit=None, skip_score=False), _cmd_fairness),
        ("inspect", argparse.Namespace(config=args.config, stage=stage, inspect=True, extract=False, probes=False, patching=False, limit=None, max_templates=None), _cmd_interpretability),
        ("extract", argparse.Namespace(config=args.config, stage=stage, inspect=False, extract=True, probes=False, patching=False, limit=None, max_templates=None), _cmd_interpretability),
        ("probes", argparse.Namespace(config=args.config, stage=stage, inspect=False, extract=False, probes=True, patching=False, limit=None, max_templates=None), _cmd_interpretability),
        ("patching", argparse.Namespace(config=args.config, stage=stage, inspect=False, extract=False, probes=False, patching=True, limit=None, max_templates=None), _cmd_interpretability),
        ("mitigation", argparse.Namespace(config=args.config, stage=stage), _cmd_mitigation),
        ("transparency", argparse.Namespace(config=args.config), _cmd_transparency),
        ("report", argparse.Namespace(config=args.config, stage=stage), _cmd_report),
    ]
    for name, ns, fn in steps:
        print(f"\n=== Running step: {name} ===")
        rc = fn(ns)
        if rc != 0:
            print(f"Step '{name}' failed with exit code {rc}. Stopping pipeline.")
            return rc
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="run.py",
        description="Qwen3.5-4B Ethical Bias & Mechanistic Interpretability Research Pipeline",
    )
    p.add_argument("--config", default="config.yaml", help="Path to config.yaml")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("system-check", help="Inspect hardware, Python, PyTorch, Transformers, and MPS.")
    sp.set_defaults(func=_cmd_system_check)

    sp = sub.add_parser("model-test", help="Empirically test float16 vs bfloat16 loading & inference on MPS.")
    sp.add_argument("--no-update-config", action="store_true", help="Do not update model.dtype in config.yaml")
    sp.set_defaults(func=_cmd_model_test)

    sp = sub.add_parser("dataset-build", help="Build counterfactual fairness and capability datasets.")
    sp.set_defaults(func=_cmd_dataset_build)

    sp = sub.add_parser("dataset-validate", help="Validate built JSONL datasets and counterfactual invariants.")
    sp.set_defaults(func=_cmd_dataset_validate)

    sp = sub.add_parser("fairness", help="Run fairness inference and scoring for a stage.")
    sp.add_argument("--stage", choices=["pilot", "intermediate", "full"], default=None)
    sp.add_argument("--yes", action="store_true", help="Confirm execution of intermediate/full stages.")
    sp.add_argument("--limit", type=int, default=None, help="Optional limit on number of items for smoke runs.")
    sp.add_argument("--skip-score", action="store_true", help="Skip scoring after inference.")
    sp.set_defaults(func=_cmd_fairness)

    sp = sub.add_parser("score", help="Re-score saved fairness outputs and regenerate metrics/plots.")
    sp.add_argument("--stage", choices=["pilot", "intermediate", "full"], default=None)
    sp.set_defaults(func=_cmd_score)

    sp = sub.add_parser("interpretability", help="Run architecture inspection, extraction, probes, or patching.")
    sp.add_argument("--stage", choices=["pilot", "intermediate", "full"], default=None)
    sp.add_argument("--inspect", action="store_true")
    sp.add_argument("--extract", action="store_true")
    sp.add_argument("--probes", action="store_true")
    sp.add_argument("--patching", action="store_true")
    sp.add_argument("--limit", type=int, default=None)
    sp.add_argument("--max-templates", type=int, default=None)
    sp.set_defaults(func=_cmd_interpretability)

    sp = sub.add_parser("mitigation", help="Run reversible subspace-projection mitigation and capability eval.")
    sp.add_argument("--stage", choices=["pilot", "intermediate", "full"], default=None)
    sp.set_defaults(func=_cmd_mitigation)

    sp = sub.add_parser("transparency", help="Generate model transparency report from local checkpoint metadata.")
    sp.set_defaults(func=_cmd_transparency)

    sp = sub.add_parser("report", help="Generate consolidated research docs, model card, and status report.")
    sp.add_argument("--stage", choices=["pilot", "intermediate", "full"], default=None)
    sp.set_defaults(func=_cmd_report)

    sp = sub.add_parser("all", help="Execute full pipeline in dependency order.")
    sp.add_argument("--stage", choices=["pilot", "intermediate", "full"], default="pilot")
    sp.add_argument("--confirm-full", action="store_true", help="Required for --stage full.")
    sp.set_defaults(func=_cmd_all)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
