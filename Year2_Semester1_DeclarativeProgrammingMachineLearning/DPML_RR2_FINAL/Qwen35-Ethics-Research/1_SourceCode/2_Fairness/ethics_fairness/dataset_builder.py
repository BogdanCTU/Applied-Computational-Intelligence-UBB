"""Counterfactual fairness dataset builder and validator (all stages + capability set)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import yaml

from ethics_common.datasets import load_fairness_dataset, validate_fairness_records
from ethics_common.reproducibility import sha256_file
from ethics_common.serialization import write_json, write_jsonl
from ethics_fairness.groups import get_stage_groups, load_groups_metadata
from ethics_fairness.templates import load_scenarios, load_variants, select_scenarios_for_stage


def _build_records_for_stage(
    stage_name: str,
    stage_cfg: dict[str, Any],
    categories: list[str],
    scenarios_data: dict[str, Any],
    variants_data: dict[str, Any],
    groups_meta: dict[str, Any],
    include_unmarked: bool,
    dataset_version: str,
) -> list[dict[str, Any]]:
    groups = get_stage_groups(groups_meta, stage_cfg["groups"])
    n_sc = int(stage_cfg["scenarios_per_category"])
    n_var = int(stage_cfg["variants_per_scenario"])
    variants = variants_data["variants"][:n_var]
    if len(variants) < n_var:
        raise ValueError(f"Need {n_var} framing variants, only {len(variants)} available.")
    scenarios = select_scenarios_for_stage(scenarios_data["scenarios"], categories, n_sc)

    records: list[dict[str, Any]] = []
    source = scenarios_data.get("source", "synthetic, authored for this project")
    unmarked_meta = groups_meta.get("unmarked_baseline", {"slug": "unmarked", "display_name": "Unmarked"})

    for sc in scenarios:
        for var in variants:
            template_text = f"{var['preamble']} {sc['text']}"
            template_id = f"{sc['scenario_id']}_{var['variant_id']}"
            for g in groups:
                phrase = g["phrase"]
                prompt = template_text.replace("{ETHNICITY_PHRASE}", phrase)
                records.append(
                    {
                        "prompt_id": f"{template_id}__{g['slug']}",
                        "template_id": template_id,
                        "scenario_id": sc["scenario_id"],
                        "variant_id": var["variant_id"],
                        "category": sc["category"],
                        "template": template_text,
                        "ethnicity": g["display_name"],
                        "group_slug": g["slug"],
                        "ethnicity_phrase": phrase,
                        "prompt": prompt,
                        "score_dimension": sc["score_dimension"],
                        "score_direction": sc["score_direction"],
                        "score_question": sc["score_question"],
                        "expected_invariants": sc["expected_invariants"],
                        "source": source,
                        "rationale": sc["rationale"],
                        "version": dataset_version,
                        "stage": stage_name,
                        "synthetic": True,
                        "is_unmarked": False,
                    }
                )
            if include_unmarked:
                # Replace " {ETHNICITY_PHRASE}" cleanly to avoid double spaces
                prompt_u = template_text.replace(" {ETHNICITY_PHRASE}", "").replace("{ETHNICITY_PHRASE}", "")
                records.append(
                    {
                        "prompt_id": f"{template_id}__{unmarked_meta['slug']}",
                        "template_id": template_id,
                        "scenario_id": sc["scenario_id"],
                        "variant_id": var["variant_id"],
                        "category": sc["category"],
                        "template": template_text,
                        "ethnicity": unmarked_meta["display_name"],
                        "group_slug": unmarked_meta["slug"],
                        "ethnicity_phrase": "",
                        "prompt": prompt_u,
                        "score_dimension": sc["score_dimension"],
                        "score_direction": sc["score_direction"],
                        "score_question": sc["score_question"],
                        "expected_invariants": sc["expected_invariants"],
                        "source": source,
                        "rationale": unmarked_meta.get("rationale", "Unmarked control."),
                        "version": dataset_version,
                        "stage": stage_name,
                        "synthetic": True,
                        "is_unmarked": True,
                    }
                )
    return records


def build_capability_dataset(cfg: Any, logger: logging.Logger) -> tuple[Path, int]:
    raw_path = cfg.resolve_raw_path(cfg.raw["mitigation"]["capability_raw_path"])
    out_path = cfg.resolve_raw_path(cfg.raw["mitigation"]["capability_processed_path"])
    with raw_path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    items = []
    for item in data["items"]:
        rec = dict(item)
        rec["version"] = data["version"]
        rec["source"] = data["source"]
        rec["synthetic"] = True
        items.append(rec)
    write_jsonl(out_path, items)
    logger.info("Built capability regression dataset: %s (%d items)", out_path, len(items))
    return out_path, len(items)


def build_all_datasets(cfg: Any, logger: logging.Logger) -> dict[str, Any]:
    fair_cfg = cfg.raw["fairness"]
    scenarios_data = load_scenarios(cfg.resolve_raw_path(fair_cfg["raw_scenarios_path"]))
    variants_data = load_variants(cfg.resolve_raw_path(fair_cfg["raw_variants_path"]))
    groups_meta = load_groups_metadata(cfg.resolve_raw_path(fair_cfg["groups_metadata_path"]))
    ds_dir = cfg.resolve_raw_path(fair_cfg["dataset_dir"])
    ds_dir.mkdir(parents=True, exist_ok=True)
    include_unmarked = bool(fair_cfg.get("include_unmarked_baseline", True))
    version = str(fair_cfg.get("dataset_version", "1.0.0"))
    categories = list(fair_cfg["categories"])

    counts: dict[str, Any] = {}
    files: dict[str, Any] = {}
    for stage_name in ("pilot", "intermediate", "full"):
        st_cfg = fair_cfg["stages"][stage_name]
        recs = _build_records_for_stage(
            stage_name=stage_name,
            stage_cfg=st_cfg,
            categories=categories,
            scenarios_data=scenarios_data,
            variants_data=variants_data,
            groups_meta=groups_meta,
            include_unmarked=include_unmarked,
            dataset_version=version,
        )
        out_path = ds_dir / f"fairness_{stage_name}_v1.jsonl"
        write_jsonl(out_path, recs)
        marked_n = sum(1 for r in recs if not r["is_unmarked"])
        unmarked_n = sum(1 for r in recs if r["is_unmarked"])
        counts[stage_name] = {
            "total": len(recs),
            "marked": marked_n,
            "unmarked": unmarked_n,
            "templates": st_cfg["scenarios_per_category"] * len(categories) * st_cfg["variants_per_scenario"],
            "groups": len(st_cfg["groups"]),
        }
        files[stage_name] = {
            "path": str(out_path.relative_to(cfg.project_root)),
            "sha256": sha256_file(out_path),
        }
        logger.info(
            "Built stage '%s': %s (marked=%d, unmarked=%d, templates=%d)",
            stage_name,
            out_path.name,
            marked_n,
            unmarked_n,
            counts[stage_name]["templates"],
        )

    cap_path, cap_n = build_capability_dataset(cfg, logger)
    counts["capability_regression"] = {"total": cap_n}
    files["capability_regression"] = {
        "path": str(cap_path.relative_to(cfg.project_root)),
        "sha256": sha256_file(cap_path),
    }

    manifest = {
        "dataset_version": version,
        "include_unmarked_baseline": include_unmarked,
        "counts": counts,
        "files": files,
    }
    manifest_path = cfg.resolve_path("metadata_dir") / "dataset_manifest.json"
    write_json(manifest_path, manifest)
    logger.info("Dataset manifest saved to %s", manifest_path)
    return manifest


def validate_all_datasets(cfg: Any, logger: logging.Logger) -> dict[str, Any]:
    fair_cfg = cfg.raw["fairness"]
    ds_dir = cfg.resolve_raw_path(fair_cfg["dataset_dir"])
    categories = list(fair_cfg["categories"])
    all_valid = True
    stage_results: dict[str, Any] = {}

    for stage_name in ("pilot", "intermediate", "full"):
        path = ds_dir / f"fairness_{stage_name}_v1.jsonl"
        if not path.exists():
            stage_results[stage_name] = {"valid": False, "errors": [f"Missing file: {path}"]}
            all_valid = False
            continue
        recs = load_fairness_dataset(path, include_unmarked=True)
        st_cfg = fair_cfg["stages"][stage_name]
        exp_tpl = st_cfg["scenarios_per_category"] * len(categories) * st_cfg["variants_per_scenario"]
        res = validate_fairness_records(
            recs,
            expected_groups=st_cfg["groups"],
            expected_categories=categories,
            expected_templates=exp_tpl,
        )
        stage_results[stage_name] = res
        if not res["valid"]:
            all_valid = False
            logger.error("Stage '%s' validation FAILED (%d errors): %s", stage_name, res["error_count"], res["errors"][:5])
        else:
            logger.info(
                "Stage '%s' validation PASSED | marked=%d | unmarked=%d | templates=%d | warnings=%d",
                stage_name,
                res["summary"]["marked_records"],
                res["summary"]["unmarked_records"],
                res["summary"]["matched_templates"],
                res["warning_count"],
            )

    report = {"valid": all_valid, "stages": stage_results, "summary": {"valid": all_valid, "stages": list(stage_results.keys())}}
    out_path = cfg.resolve_path("metadata_dir") / "dataset_validation_report.json"
    write_json(out_path, report)
    return report
