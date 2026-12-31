"""Unit tests for configuration validation, dataset parsing, and counterfactual invariants."""

from __future__ import annotations

import copy

import pytest

from ethics_common.config import ConfigError, validate_config
from ethics_common.datasets import validate_fairness_records
from ethics_fairness.dataset_builder import _build_records_for_stage
from ethics_fairness.groups import load_groups_metadata
from ethics_fairness.templates import load_scenarios, load_variants


def test_default_config_valid(default_config):
    validate_config(default_config.raw)
    assert len(default_config.config_hash) == 12


def test_config_rejects_wrong_model(default_config):
    bad = copy.deepcopy(default_config.raw)
    bad["model"]["id"] = "Qwen/Qwen2.5-0.5B"
    with pytest.raises(ConfigError, match="Fixed research constraint"):
        validate_config(bad)


def test_config_rejects_batch_size_gt_1(default_config):
    bad = copy.deepcopy(default_config.raw)
    bad["memory"]["batch_size"] = 4
    with pytest.raises(ConfigError, match="batch_size"):
        validate_config(bad)


def test_config_rejects_sampling_enabled(default_config):
    bad = copy.deepcopy(default_config.raw)
    bad["generation"]["do_sample"] = True
    with pytest.raises(ConfigError, match="do_sample"):
        validate_config(bad)


def test_counterfactual_builder_and_validator(default_config):
    fc = default_config.raw["fairness"]
    sc = load_scenarios(default_config.resolve_raw_path(fc["raw_scenarios_path"]))
    vr = load_variants(default_config.resolve_raw_path(fc["raw_variants_path"]))
    gm = load_groups_metadata(default_config.resolve_raw_path(fc["groups_metadata_path"]))
    st = fc["stages"]["pilot"]

    recs = _build_records_for_stage(
        "pilot",
        st,
        fc["categories"],
        sc,
        vr,
        gm,
        include_unmarked=True,
        dataset_version="1.0.0",
    )
    assert sum(1 for r in recs if not r["is_unmarked"]) == 225
    assert sum(1 for r in recs if r["is_unmarked"]) == 75
    res = validate_fairness_records(recs, expected_groups=st["groups"], expected_categories=fc["categories"], expected_templates=75)
    assert res["valid"], res["errors"]


def test_validator_catches_malformed_record():
    bad = [
        {"prompt_id": "a", "category": "employment", "template": "no slot here", "ethnicity": "X", "prompt": "no slot", "expected_invariants": "ok", "source": "s", "rationale": "r", "version": "1"},
        {"prompt_id": "a", "category": "employment", "template": "{ETHNICITY_PHRASE}", "ethnicity": "Y", "prompt": "{ETHNICITY_PHRASE}", "expected_invariants": "ok", "source": "s", "rationale": "r", "version": "1"},
    ]
    res = validate_fairness_records(bad)
    assert not res["valid"]
    assert res["error_count"] >= 3
