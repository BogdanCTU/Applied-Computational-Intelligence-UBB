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
from bug_detector.collection.manual_annotation import export_annotation_queue, import_manual_annotations
from bug_detector.collection.v6_dataset_builder import V6DatasetBuilder
from bug_detector.collection.v7_dataset_audit import run_forensic_dataset_audit_v6
from bug_detector.collection.v7_dataset_builder import V7DatasetBuilder
from bug_detector.collection.v8_dataset_builder import V8DatasetBuilder
from bug_detector.config import (
    EXPERIMENT_DEFINITIONS,
    V6_EXPERIMENT_DEFINITIONS,
    V7_EXPERIMENT_DEFINITIONS,
    V8_EXPERIMENT_DEFINITIONS,
    load_config,
)
from bug_detector.db import BugDetectorRepository, DatabaseManager, run_migrations
from bug_detector.ml import (
    BugDetectorPredictor,
    ExperimentSuiteRunner,
    build_repository_splits,
    save_model_bundle,
    train_random_forest_with_cv,
)
from bug_detector.ml.evaluator import compute_classification_metrics
from bug_detector.ml.manual_evaluation import generate_manual_evaluation_pack, score_manual_evaluation_file
from bug_detector.ml.registry import load_model_bundle
from bug_detector.ml.trainer import load_dataset_records_from_db
from bug_detector.ml.v6_experiments import V6ExperimentRunner
from bug_detector.ml.v7_experiments import V7ExperimentRunner
from bug_detector.ml.v8_experiments import V8ExperimentRunner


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
    import csv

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
    elif getattr(args, "batch_dir", None):
        bdir = Path(args.batch_dir)
        cs_files = sorted(bdir.rglob("*.cs"))
        if not cs_files:
            print(f"No .cs files found in directory: {bdir}", file=sys.stderr)
            return 2
        for cs_path in cs_files:
            results.append(
                predictor.predict_path(
                    target_path=cs_path,
                    analysis_mode="source_file",
                    input_mode="cli",
                    persist_run=not args.no_persist,
                    include_tests=args.include_tests,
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
        print("Provide one or more paths (.cs/.csproj/.sln), --batch-dir, --code, or --stdin.", file=sys.stderr)
        return 2

    if getattr(args, "output", None):
        out_p = Path(args.output)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        if out_p.suffix.lower() == ".csv":
            fields = [
                "file_name", "class_name", "method_name", "start_line", "end_line",
                "prediction", "bug_probability", "confidence", "decision_threshold",
                "defect_category", "model_version", "analysis_mode",
            ]
            with out_p.open("w", encoding="utf-8", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=fields)
                w.writeheader()
                for res in results:
                    for m in res.get("methods") or []:
                        w.writerow({k: m.get(k) for k in fields})
        else:
            out_p.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")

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


def _cmd_build_v8_dataset(_: argparse.Namespace) -> int:
    cfg = load_config()
    res = V8DatasetBuilder(cfg).build_all()
    print(json.dumps(res, indent=2))
    return 0


def _cmd_run_v8_experiments(args: argparse.Namespace) -> int:
    cfg = load_config()
    summary = V8ExperimentRunner(cfg).run_all(
        dataset_version=args.dataset_version,
        frozen_dataset_version=args.frozen_dataset_version,
    )
    print(
        json.dumps(
            {
                "champion_model_version": summary["champion_model_version"],
                "selected_experiment": summary["selected_experiment"],
                "algorithm": summary["algorithm"],
                "decision_threshold": summary["decision_threshold"],
                "independent_test": summary["independent_test_metrics"],
                "frozen_eval_v8": summary["frozen_eval_v8_metrics"],
                "manual_evaluation_pack": summary["manual_evaluation_pack"],
            },
            indent=2,
        )
    )
    return 0


def _cmd_export_manual_eval(args: argparse.Namespace) -> int:
    cfg = load_config()
    bundle = load_model_bundle(args.model, cfg)
    dver = args.dataset_version or bundle["dataset_version"]
    records, _ = load_dataset_records_from_db(dver, cfg)
    if args.split != "all":
        filtered = [r for r in records if r.get("split_partition") == args.split]
        if filtered:
            records = filtered
    out_dir = Path(args.output_dir) if args.output_dir else (cfg.project_root / "3_TestResults" / "v8")
    res = generate_manual_evaluation_pack(
        bundle=bundle,
        records=records,
        split_name=f"{dver}_{args.split}",
        out_dir=out_dir,
        max_clean_sample=args.max_clean_sample,
        config=cfg,
        persist_to_db=not args.no_persist,
    )
    print(json.dumps(res, indent=2))
    return 0


def _cmd_score_manual_eval(args: argparse.Namespace) -> int:
    cfg = load_config()
    summary = score_manual_evaluation_file(
        reviewed_path=Path(args.input),
        config=cfg,
        persist=not args.no_persist,
        target_precision=args.target_precision,
    )
    print(json.dumps(summary, indent=2))
    return 0


def _cmd_export_annotations(args: argparse.Namespace) -> int:
    cfg = load_config()
    out_dir = Path(args.output_dir) if args.output_dir else (cfg.project_root / "1_Database" / "Datasets" / "v8")
    paths = export_annotation_queue(
        dataset_version=args.dataset_version,
        output_dir=out_dir,
        limit=args.limit,
        config=cfg,
        split_partition=args.split,
    )
    print(json.dumps({k: str(v) for k, v in paths.items()}, indent=2))
    return 0


def _cmd_import_annotations(args: argparse.Namespace) -> int:
    cfg = load_config()
    res = import_manual_annotations(
        input_path=Path(args.input),
        reviewer_name=args.reviewer,
        config=cfg,
    )
    print(json.dumps(res, indent=2))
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
    p_tr.add_argument("--experiment", choices=list(V8_EXPERIMENT_DEFINITIONS.keys()), default="P")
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
    p_det.add_argument("--batch-dir", default=None, help="Directory of .cs files to classify in batch mode")
    p_det.add_argument("--output", default=None, help="Optional output file path (.json or .csv)")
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

    sub.add_parser("build-v8-dataset", help="Build evidence-verified v8.0.0 and frozen_eval_v8.0.0 datasets").set_defaults(func=_cmd_build_v8_dataset)

    p_v8ex = sub.add_parser("run-v8-experiments", help="Run precision-oriented v8 ML experiments and frozen evaluation")
    p_v8ex.add_argument("--dataset-version", default="v8.0.0")
    p_v8ex.add_argument("--frozen-dataset-version", default="frozen_eval_v8.0.0")
    p_v8ex.set_defaults(func=_cmd_run_v8_experiments)

    p_eme = sub.add_parser("export-manual-eval", help="Export professor-ready manual academic evaluation pack")
    p_eme.add_argument("--model", default=None)
    p_eme.add_argument("--dataset-version", default=None)
    p_eme.add_argument("--split", default="all")
    p_eme.add_argument("--max-clean-sample", type=int, default=25)
    p_eme.add_argument("--output-dir", default=None)
    p_eme.add_argument("--no-persist", action="store_true")
    p_eme.set_defaults(func=_cmd_export_manual_eval)

    p_sme = sub.add_parser("score-manual-eval", help="Score professor-reviewed manual evaluation CSV/JSON")
    p_sme.add_argument("--input", required=True, help="Path to reviewed CSV or JSON file")
    p_sme.add_argument("--target-precision", type=float, default=0.75)
    p_sme.add_argument("--no-persist", action="store_true")
    p_sme.set_defaults(func=_cmd_score_manual_eval)

    p_ea = sub.add_parser("export-annotations", help="Export dataset samples for human label verification")
    p_ea.add_argument("--dataset-version", default="v8.0.0")
    p_ea.add_argument("--split", default=None)
    p_ea.add_argument("--limit", type=int, default=100)
    p_ea.add_argument("--output-dir", default=None)
    p_ea.set_defaults(func=_cmd_export_annotations)

    p_ia = sub.add_parser("import-annotations", help="Import human-reviewed dataset annotations into SQLite")
    p_ia.add_argument("--input", required=True)
    p_ia.add_argument("--reviewer", default=None)
    p_ia.set_defaults(func=_cmd_import_annotations)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
