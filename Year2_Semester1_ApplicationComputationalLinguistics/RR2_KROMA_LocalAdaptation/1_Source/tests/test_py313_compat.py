"""Python 3.13 runtime compatibility tests."""

import importlib
import sys

import numpy as np


def test_python_313_runtime():
    assert sys.version_info[:2] == (3, 13)


def test_core_and_adaptation_imports():
    for mod_name in (
        "1_Source",
        "1_Source.core",
        "1_Source.core.providers",
        "1_Source.core.embeddings",
        "1_Source.core.refinement",
        "1_Source.core.vector_store",
        "1_Source.core.loader",
        "1_Source.core.scoring",
        "1_Source.adapters.ollama",
        "1_Source.adapters.embeddings",
        "1_Source.agents.retrieval",
        "1_Source.agents.prompts",
        "1_Source.agents.matcher",
        "1_Source.application.config",
        "1_Source.application.experiment_manager",
        "1_Source.application.local_pipeline",
        "1_Source.application.cli",
        "1_Source.evaluation.evaluator",
        "1_Source.evaluation.comparison",
    ):
        mod = importlib.import_module(mod_name)
        assert mod is not None


def test_node2vec_py313_fallback_produces_expected_dimensions():
    compute_combined_embeddings = importlib.import_module("1_Source.core.embeddings").compute_combined_embeddings

    adj = {"n1": {"n2", "n3"}, "n2": {"n4"}, "n3": set(), "n4": set()}
    keys = ["n1", "n2", "n3", "n4"]
    text_embs = np.ones((4, 16), dtype=np.float32)
    combined = compute_combined_embeddings(
        adj_dict=adj,
        node_keys=keys,
        text_embs=text_embs,
        n2v_kwargs={"dimensions": 12, "walk_length": 6, "num_walks": 8, "workers": 1, "seed": 42},
        combine_method="concat",
    )
    assert combined.shape == (4, 28)
    assert not np.isnan(combined).any()


def test_cross_platform_peak_memory_mb():
    import math

    eval_mod = importlib.import_module("1_Source.evaluation.evaluator")
    mem_mb = eval_mod.get_peak_memory_mb()
    assert isinstance(mem_mb, float)
    assert math.isfinite(mem_mb) and mem_mb >= 0.0
