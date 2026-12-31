"""Experimental output schema checks (skip cleanly if an experiment has not run yet)."""

from __future__ import annotations

import pytest

from ethics_common.serialization import read_json


def test_fairness_metrics_schema_if_present(default_config):
    path = default_config.resolve_path("results_fairness_dir") / "fairness_metrics_pilot.json"
    if not path.exists():
        pytest.skip("Fairness pilot not yet executed.")
    data = read_json(path)
    for key in ("stage", "n_total", "parse_failure_rate", "disagreement", "friedman", "group_summary"):
        assert key in data


def test_architecture_inventory_schema_if_present(default_config):
    path = default_config.resolve_path("results_interp_dir") / "architecture_inventory.json"
    if not path.exists():
        pytest.skip("Architecture inspection not yet executed.")
    data = read_json(path)
    assert data["num_hidden_layers"] == 32
    assert data["hidden_size"] == 2560
    assert len(data["layers"]) == 32


def test_probe_results_schema_if_present(default_config):
    path = default_config.resolve_path("results_interp_dir") / "probe_results_pilot.json"
    if not path.exists():
        pytest.skip("Linear probes not yet executed.")
    data = read_json(path)
    assert "results" in data and len(data["results"]) > 0
    assert "best_by_position" in data


def test_patching_results_schema_if_present(default_config):
    path = default_config.resolve_path("results_interp_dir") / "patching_results_pilot.json"
    if not path.exists():
        pytest.skip("Activation patching not yet executed.")
    data = read_json(path)
    assert "identity_check" in data
    assert "layer_summary" in data


def test_mitigation_results_schema_if_present(default_config):
    path = default_config.resolve_path("results_mitigation_dir") / "mitigation_results_pilot.json"
    if not path.exists():
        pytest.skip("Mitigation experiment not yet executed.")
    data = read_json(path)
    assert data["verdict"] in ("successful", "not_successful_or_inconclusive")
    assert "capability_summary" in data
