"""Compatibility tests comparing 1_SourceCode/kroma against ORIGINAL_KROMA_READONLY/src/kroma."""

import importlib.util
from pathlib import Path
import sys

ORIG_SRC = Path(__file__).resolve().parents[2] / "ORIGINAL_KROMA_READONLY" / "src"


def _load_orig_module(rel_path: str, mod_name: str):
    prev = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location(mod_name, ORIG_SRC / rel_path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.dont_write_bytecode = prev


def test_refinement_and_graph_utils_match_upstream_on_deterministic_fixtures():
    orig_ref = _load_orig_module("kroma/algorithms/refinement.py", "_orig_refinement")
    orig_utils = _load_orig_module("kroma/algorithms/utils.py", "_orig_utils")
    orig_scoring = _load_orig_module("kroma/metrics/scoring.py", "_orig_scoring")
    orig_agent_utils = _load_orig_module("kroma/agents/utils.py", "_orig_agent_utils")
    orig_templates = _load_orig_module("kroma/tasks/prompts/templates.py", "_orig_templates")

    from kroma.algorithms import refinement as local_ref
    from kroma.algorithms import utils as local_utils
    from kroma.metrics import scoring as local_scoring
    from kroma.agents import utils as local_agent_utils
    from kroma.tasks.prompts import templates as local_templates

    g1 = {"animal": {"mammal"}, "mammal": {"dog"}, "dog": set()}
    g2 = {"organism": {"vertebrate"}, "vertebrate": {"canine"}, "canine": set()}

    assert local_utils.merge_graphs(g1, g2) == orig_utils.merge_graphs(g1, g2)
    merged = local_utils.merge_graphs(g1, g2)
    ranks_local = local_utils.compute_node_ranks(merged)
    ranks_orig = orig_utils.compute_node_ranks(merged)
    assert ranks_local == ranks_orig

    assert {k: set(v) for k, v in local_ref.offline_refine(merged, ranks_local).items()} == {
        k: set(v) for k, v in orig_ref.offline_refine(merged, ranks_orig).items()
    }

    eq_local, q_local = local_ref.online_refine(
        {k: set(v) for k, v in merged.items()},
        dict(ranks_local),
        {n: n for n in merged},
        [("dog", "canine")],
        pred=1,
    )
    eq_orig, q_orig = orig_ref.online_refine(
        {k: set(v) for k, v in merged.items()},
        dict(ranks_orig),
        {n: n for n in merged},
        [("dog", "canine")],
        pred=1,
    )
    assert eq_local == eq_orig
    assert q_local == q_orig

    y_true = [1, 1, 0, 1, 0, 0]
    y_pred = [1, 0, 0, 1, 1, 0]
    assert local_scoring.calculate_metrics(y_true, y_pred) == orig_scoring.calculate_metrics(y_true, y_pred)

    for text in ["<answer>Yes</answer><confidence>9</confidence>", "<answer>No</answer><confidence>4</confidence>"]:
        assert local_agent_utils.extract_yes_no(text) == orig_agent_utils.extract_yes_no(text)
        assert local_agent_utils.extract_confidence(text) == orig_agent_utils.extract_confidence(text)

    assert local_templates.SYSTEM_PROMPT == orig_templates.SYSTEM_PROMPT
    assert local_templates.TASK_PROMPT == orig_templates.TASK_PROMPT
    assert local_templates.TASK_REASONING_PROMPT == orig_templates.TASK_REASONING_PROMPT
