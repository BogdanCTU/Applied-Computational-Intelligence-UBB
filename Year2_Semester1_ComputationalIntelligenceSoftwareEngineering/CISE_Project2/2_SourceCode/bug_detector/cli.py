"""Command-line interface for all CISE Bug Detector v5.0.0 workflows."""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from bug_detector.collection import (
    DatasetBuilder,
    GitHubBugFixCollector,
    HardNegativeCollector,
    InferredBugsIngestor,
)
from bug_detector.collection.dataset_audit import run_forensic_dataset_audit
from bug_detector.collection.v6_dataset_builder import V6DatasetBuilder
from bug_detector.collection.v7_dataset_audit import run_forensic_dataset_audit_v6
from bug_detector.collection.v7_dataset_builder import V7DatasetBuilder
from bug_detector.config import EXPERIMENT_DEFINITIONS, V6_EXPERIMENT_DEFINITIONS, V7_EXPERIMENT_DEFINITIONS, load_config
from bug_detector.db import BugDetectorRepository, DatabaseManager, run_migrations
from bug_detector.ml import (
    BugDetectorPredictor,
    ExperimentSuiteRunner,
    build_repository_splits,
    save_model_bundle,
    train_random_forest_with_cv,
)
from bug_detector.ml.evaluator import compute_classification_metrics
from bug_detector.ml.registry import load_model_bundle
from bug_detector.ml.trainer import load_dataset_records_from_db
from bug_detector.ml.v6_experiments import V6ExperimentRunner
from bug_detector.ml.v7_experiments import V7ExperimentRunner


def _cmd_init_db(_: argparse.Namespace) -> int:
    cfg = load_config()
    applied = run_migrations(cfg.db_path)
    print(json.dumps({"db_path": str(cfg.db_path), "applied_migrations": applied}, indent=2))
    return 0


def _cmd_collect_inferredbugs(args: argparse.Namespace) -> int:
    cfg = load_config()
    ingestor = InferredBugsIngestor(cfg)
    samples, exclusions, repos = ingestor.ingest(max_records=args.max_records)
    print(json.dumps({"samples": len(samples), "exclusions": len(exclusions), "repos": len(repos)}, indent=2))
    return 0


def _cmd_collect_github(args: argparse.Namespace) -> int:
    cfg = load_config()
    collector = GitHubBugFixCollector(cfg)
    if args.repos:
        samples, exclusions, repos = collector.collect_from_github_api(
            repo_full_names=args.repos,
            max_commits_per_repo=args.max_commits,
            max_pairs_per_repo=args.max_pairs,
        )
    else:
        samples, exclusions, repos = collector.collect_from_local_mirrors(
            max_repos=args.max_repos,
            max_commits_per_repo=args.max_commits,
            max_pairs_per_repo=args.max_pairs,
            resume=args.resume,
        )
    print(json.dumps({"samples": len(samples), "exclusions": len(exclusions), "repos": len(repos)}, indent=2))
    return 0


def _cmd_collect_hard_negatives(args: argparse.Namespace) -> int:
    cfg = load_config()
    collector = HardNegativeCollector(cfg)
    samples, exclusions, repos = collector.collect(max_repos=args.max_repos, max_per_repo=args.max_per_repo)
    print(json.dumps({"samples": len(samples), "exclusions": len(exclusions), "repos": len(repos)}, indent=2))
    return 0


def _cmd_build_dataset(args: argparse.Namespace) -> int:
    cfg = load_config()
    audit = DatasetBuilder(cfg).build(
        dataset_version=args.dataset_version,
        inferredbugs_max=args.inferredbugs_max,
        github_max_repos=args.github_max_repos,
        hard_negatives_max_repos=args.hard_negatives_max_repos,
        resume_github=args.resume_github,
    )
    print(audit.model_dump_json(indent=2))
    return 0


def _cmd_run_experiments(args: argparse.Namespace) -> int:
    cfg = load_config()
    summary = ExperimentSuiteRunner(cfg).run_all(dataset_version=args.dataset_version)
    print(json.dumps(
        {
            "champion_model_version": summary["champion_model_version"],
            "selected_experiment": summary["selected_champion_experiment"],
            "independent_test": summary["champion_independent_test_metrics"],
            "hard_negative_test": summary["champion_hard_negative_metrics"],
        },
        indent=2,
    ))
    return 0


def _cmd_train(args: argparse.Namespace) -> int:
    cfg = load_config()
    dver = args.dataset_version or cfg.dataset_version
    records, ds_meta = load_dataset_records_from_db(dver, cfg)
    splits = build_repository_splits(
        records,
        independent_test_fraction=cfg.validation.independent_test_repo_fraction,
        temporal_test_fraction=cfg.validation.temporal_test_fraction,
        random_state=cfg.validation.random_state,
    )
    exp_code = args.experiment
    groups = EXPERIMENT_DEFINITIONS[exp_code]
    if args.n_estimators:
        cfg.random_forest.n_estimators = args.n_estimators
    if args.max_depth is not None:
        cfg.random_forest.max_depth = args.max_depth

    bundle = train_random_forest_with_cv(
        dev_records=splits["dev"],
        dataset_version=dver,
        dataset_sha256=ds_meta.get("dataset_sha256"),
        experiment_code=exp_code,
        feature_groups=groups,
        config=cfg,
        tune_hyperparameters=not args.no_tune,
        tune_calibration=not args.no_tune,
    )
    X_test, _ = bundle["feature_pipeline"].transform(splits["independent_test"])
    y_test = [int(r["label"]) for r in splits["independent_test"]]
    probs_test = bundle["estimator"].predict_proba(X_test)[:, 1]
    import numpy as np

    test_m = compute_classification_metrics(
        np.array(y_test),
        probs_test,
        bundle["threshold_low"],
        bundle["threshold_center"],
        bundle["threshold_high"],
        repository_ids=[str(r["repository_id"]) for r in splits["independent_test"]],
    )
    mver = f"rf_{exp_code}_{dver}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
    bundle["model_version"] = mver
    bundle["experiment_id"] = f"train_{uuid.uuid4().hex[:8]}"
    bundle["independent_test_metrics"] = test_m
    save_model_bundle(mver, bundle, config=cfg, activate=args.activate)
    print(json.dumps({"model_version": mver, "cv_metrics": bundle["cv_metrics"], "test_metrics": test_m}, indent=2))
    return 0


def _cmd_evaluate(args: argparse.Namespace) -> int:
    cfg = load_config()
    bundle = load_model_bundle(args.model, cfg)
    dver = args.dataset_version or bundle["dataset_version"]
    records, _ = load_dataset_records_from_db(dver, cfg)
    splits = build_repository_splits(records, random_state=cfg.validation.random_state)
    target_recs = splits.get(args.split, splits["independent_test"])
    X, _ = bundle["feature_pipeline"].transform(target_recs)
    import numpy as np

    y = np.array([int(r["label"]) for r in target_recs], dtype=int)
    probs = bundle["estimator"].predict_proba(X)[:, 1]
    metrics = compute_classification_metrics(
        y,
        probs,
        bundle["threshold_low"],
        bundle["threshold_center"],
        bundle["threshold_high"],
        repository_ids=[str(r["repository_id"]) for r in target_recs],
    )
    print(json.dumps(metrics, indent=2))
    return 0


def _cmd_detect(args: argparse.Namespace) -> int:
    cfg = load_config()
    predictor = BugDetectorPredictor(model_path_or_version=args.model, config=cfg)
    results = []
    if args.code is not None:
        results.append(
            predictor.predict_source(
                source_code=args.code,
                file_name=args.name or "Snippet.cs",
                input_mode="cli",
                analysis_mode=args.mode,
                persist_run=not args.no_persist,
            )
        )
    elif args.stdin:
        src = sys.stdin.read()
        results.append(
            predictor.predict_source(
                source_code=src,
                file_name=args.name or "Stdin.cs",
                input_mode="cli",
                analysis_mode=args.mode,
                persist_run=not args.no_persist,
            )
        )
    elif args.files:
        for fpath_str in args.files:
            results.append(
                predictor.predict_path(
                    target_path=Path(fpath_str),
                    analysis_mode=args.mode,
                    input_mode="cli",
                    persist_run=not args.no_persist,
                    include_tests=args.include_tests,
                )
            )
    else:
        print("Provide one or more paths (.cs/.csproj/.sln), --code, or --stdin.", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for res in results:
            ctx = res.get("analysis_context") or {}
            print(
                f"Target: {res['file_name']} | Mode: {res.get('analysis_mode')} | "
                f"Semantic: {ctx.get('semantic_level', 'unknown')} | Status: {res['analysis_status']} | "
                f"Model: {res['model_version']} | Analyzer: {res.get('analyzer_version')}"
            )
            if res.get("error_message"):
                print(f"  Error: {res['error_message']}")
            for cls_rec in res.get("classes") or []:
                for cf in cls_rec.get("class_findings") or []:
                    print(
                        f"  [CLASS FINDING] {cls_rec['class_name']} L{cf.get('line')}: "
                        f"{cf.get('rule_id')} ({cf.get('category')}) - {cf.get('message')}"
                    )
            for m in res["methods"]:
                pred = m.get("prediction", m["classification"])
                prob_str = f"{m['bug_probability']:.4f}" if m.get("bug_probability") is not None else "N/A"
                conf_str = f"{m['confidence']:.4f}" if m.get("confidence") is not None else "N/A"
                thr_str = f"{m['decision_threshold']:.4f}" if m.get("decision_threshold") is not None else "N/A"
                ev = m.get("evidence") or {}
                det_cnt = len(ev.get("deterministic_findings") or [])
                cand_cnt = len(ev.get("candidate_pattern_findings") or [])
                cat_str = m.get("defect_category") or "-"
                loc = m.get("source_location") or {}
                print(
                    f"  L{m['start_line']}-{m['end_line']} {m['class_name']}.{m['method_name']} ({m.get('member_kind', 'method')}): "
                    f"{pred} [cat={cat_str}] (p={prob_str}, conf={conf_str}, thr={thr_str}, det={det_cnt}, cand={cand_cnt}, "
                    f"file={Path(str(loc.get('file_path', res['file_name']))).name}, rank={m['suspicious_rank']})"
                )
    return 0


def _cmd_audit_v5(_: argparse.Namespace) -> int:
    cfg = load_config()
    report = run_forensic_dataset_audit(cfg)
    print(json.dumps({"v5_summary": report["v5_summary"], "inferredbugs_raw_corpus_audit": report["inferredbugs_raw_corpus_audit"]}, indent=2))
    return 0


def _cmd_build_v6_dataset(_: argparse.Namespace) -> int:
    cfg = load_config()
    res = V6DatasetBuilder(cfg).build_all()
    print(json.dumps(res, indent=2))
    return 0


def _cmd_run_v6_experiments(args: argparse.Namespace) -> int:
    cfg = load_config()
    summary = V6ExperimentRunner(cfg).run_all(
        dataset_version=args.dataset_version,
        real_world_dataset_version=args.real_world_dataset_version,
    )
    print(json.dumps(
        {
            "champion_model_version": summary["champion_model_version"],
            "selected_experiment": summary["selected_experiment"],
            "real_world_evaluation": summary["real_world_evaluation"]["acceptance_targets"],
        },
        indent=2,
    ))
    return 0


def _cmd_audit_v6(_: argparse.Namespace) -> int:
    cfg = load_config()
    report = run_forensic_dataset_audit_v6(cfg)
    print(
        json.dumps(
            {
                "v6_summary": report["v6_summary"],
                "v6_label_noise_findings": report["v6_label_noise_findings"],
                "v6_defect_category_specialist_readiness": report["v6_defect_category_specialist_readiness"],
            },
            indent=2,
        )
    )
    return 0


def _cmd_build_v7_dataset(_: argparse.Namespace) -> int:
    cfg = load_config()
    res = V7DatasetBuilder(cfg).build_all()
    print(json.dumps(res, indent=2))
    return 0


def _cmd_run_v7_experiments(args: argparse.Namespace) -> int:
    cfg = load_config()
    summary = V7ExperimentRunner(cfg).run_all(
        dataset_version=args.dataset_version,
        real_world_dataset_version=args.real_world_dataset_version,
    )
    print(
        json.dumps(
            {
                "champion_model_version": summary["champion_model_version"],
                "selected_experiment": summary["selected_experiment"],
                "real_world_evaluation": summary["real_world_evaluation"]["acceptance_targets"],
            },
            indent=2,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="bug_detector", description="CISE v5.0.0 C# Source-Code Bug Detector CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init-db", help="Initialize SQLite database and apply migrations").set_defaults(func=_cmd_init_db)

    p_ib = sub.add_parser("collect-inferredbugs", help="Clone/ingest Microsoft InferredBugs C# pairs")
    p_ib.add_argument("--max-records", type=int, default=None)
    p_ib.set_defaults(func=_cmd_collect_inferredbugs)

    p_gh = sub.add_parser("collect-github", help="Collect verified GitHub bug-fix pairs")
    p_gh.add_argument("--repos", nargs="*", help="Optional owner/repo list to query via GitHub REST API")
    p_gh.add_argument("--max-repos", type=int, default=None)
    p_gh.add_argument("--max-commits", type=int, default=300)
    p_gh.add_argument("--max-pairs", type=int, default=20)
    p_gh.add_argument("--resume", action="store_true")
    p_gh.set_defaults(func=_cmd_collect_github)

    p_hn = sub.add_parser("collect-hard-negatives", help="Collect complex test-backed correct C# methods")
    p_hn.add_argument("--max-repos", type=int, default=None)
    p_hn.add_argument("--max-per-repo", type=int, default=None)
    p_hn.set_defaults(func=_cmd_collect_hard_negatives)

    p_bd = sub.add_parser("build-dataset", help="Build, validate, deduplicate, audit, and export dataset")
    p_bd.add_argument("--dataset-version", default=None)
    p_bd.add_argument("--inferredbugs-max", type=int, default=None)
    p_bd.add_argument("--github-max-repos", type=int, default=None)
    p_bd.add_argument("--hard-negatives-max-repos", type=int, default=None)
    p_bd.add_argument("--resume-github", action="store_true")
    p_bd.set_defaults(func=_cmd_build_dataset)

    p_ex = sub.add_parser("run-experiments", help="Run Experiments A-I, ablation, baselines, and independent evaluation")
    p_ex.add_argument("--dataset-version", default=None)
    p_ex.set_defaults(func=_cmd_run_experiments)

    p_tr = sub.add_parser("train", help="Train a Random Forest model on a chosen experiment configuration")
    p_tr.add_argument("--dataset-version", default=None)
    p_tr.add_argument("--experiment", choices=list(V7_EXPERIMENT_DEFINITIONS.keys()), default="I")
    p_tr.add_argument("--n-estimators", type=int, default=None)
    p_tr.add_argument("--max-depth", type=int, default=None)
    p_tr.add_argument("--no-tune", action="store_true")
    p_tr.add_argument("--activate", action="store_true")
    p_tr.set_defaults(func=_cmd_train)

    p_ev = sub.add_parser("evaluate", help="Evaluate a saved model version on a split")
    p_ev.add_argument("--model", default=None)
    p_ev.add_argument("--dataset-version", default=None)
    p_ev.add_argument("--split", choices=["dev", "independent_test", "hard_negative_test", "temporal_test"], default="independent_test")
    p_ev.set_defaults(func=_cmd_evaluate)

    p_det = sub.add_parser("detect", help="Analyze standalone methods, classes, .cs files, .csproj projects, or .sln solutions")
    p_det.add_argument("files", nargs="*", help="Paths to .cs, .csproj, or .sln targets")
    p_det.add_argument("--mode", choices=["auto", "standalone_method", "full_class", "source_file", "csproj", "sln"], default="auto")
    p_det.add_argument("--code", default=None, help="Inline C# method or class snippet to analyze")
    p_det.add_argument("--stdin", action="store_true", help="Read C# source snippet from stdin")
    p_det.add_argument("--name", default=None, help="Optional display file name for --code or --stdin")
    p_det.add_argument("--include-tests", action="store_true", help="Include test projects/files during .csproj/.sln analysis")
    p_det.add_argument("--model", default=None)
    p_det.add_argument("--json", action="store_true")
    p_det.add_argument("--no-persist", action="store_true")
    p_det.set_defaults(func=_cmd_detect)

    sub.add_parser("audit-v5", help="Run reproducible forensic dataset audit on v5.0.0").set_defaults(func=_cmd_audit_v5)
    sub.add_parser("build-v6-dataset", help="Build cleaned v6.0.0 and locked real_world_eval_v6.0.0 datasets").set_defaults(func=_cmd_build_v6_dataset)

    p_v6ex = sub.add_parser("run-v6-experiments", help="Run precision-oriented v6 binary experiments and real-world eval")
    p_v6ex.add_argument("--dataset-version", default="v6.0.0")
    p_v6ex.add_argument("--real-world-dataset-version", default="real_world_eval_v6.0.0")
    p_v6ex.set_defaults(func=_cmd_run_v6_experiments)

    sub.add_parser("audit-v6", help="Run reproducible forensic dataset audit on v6.0.0").set_defaults(func=_cmd_audit_v6)
    sub.add_parser("build-v7-dataset", help="Build cleaned v7.0.0 and locked real_world_eval_v7.0.0 datasets").set_defaults(func=_cmd_build_v7_dataset)

    p_v7ex = sub.add_parser("run-v7-experiments", help="Run semantic-aware hybrid v7 experiments and real-world eval")
    p_v7ex.add_argument("--dataset-version", default="v7.0.0")
    p_v7ex.add_argument("--real-world-dataset-version", default="real_world_eval_v7.0.0")
    p_v7ex.set_defaults(func=_cmd_run_v7_experiments)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
