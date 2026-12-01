"""Upstream KROMA algorithm compatibility tests (strictly read-only via tmp_path copy)."""

from __future__ import annotations

import importlib
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest


@pytest.fixture(scope="module")
def upstream_kroma(tmp_path_factory):
    """Load upstream `kroma` from an isolated temp copy with bytecode disabled."""
    src_pkg = Path("kroma-main-original/src/kroma")
    assert src_pkg.exists(), "Read-only upstream reference kroma-main-original/src/kroma missing"
    tmp_root = tmp_path_factory.mktemp("upstream_kroma_copy")
    dst_pkg = tmp_root / "kroma"
    shutil.copytree(src_pkg, dst_pkg)

    prev_dont_write = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(tmp_root))
    try:
        # Import lightweight pure-Python/numpy/networkx modules directly without hosted API clients
        mods = {
            "constants": importlib.import_module("kroma.config.constants"),
            "scoring": importlib.import_module("kroma.metrics.scoring"),
            "utils": importlib.import_module("kroma.algorithms.utils"),
            "refinement": importlib.import_module("kroma.algorithms.refinement"),
            "vector_store": importlib.import_module("kroma.retrieval.vector_store"),
            "query_engine": importlib.import_module("kroma.tasks.query_engine"),
            "prompt_templates": importlib.import_module("kroma.tasks.prompts.templates"),
            "prompt_builders": importlib.import_module("kroma.tasks.prompts.builders"),
            "agent_utils": importlib.import_module("kroma.agents.utils"),
        }
        yield mods
    finally:
        if str(tmp_root) in sys.path:
            sys.path.remove(str(tmp_root))
        sys.dont_write_bytecode = prev_dont_write


def test_upstream_graph_and_rank_compatibility(upstream_kroma):
    local_ref = importlib.import_module("1_Source.core.refinement")
    g1 = {"S0": {"S1", "S2"}, "S1": {"S3"}, "S2": set(), "S3": set()}
    g2 = {"T0": {"T1"}, "T1": set()}

    up_merged = upstream_kroma["utils"].merge_graphs(g1, g2)
    lo_merged = local_ref.merge_graphs(g1, g2)
    assert up_merged == lo_merged

    up_ranks = upstream_kroma["utils"].compute_node_ranks(up_merged)
    lo_ranks = local_ref.compute_node_ranks(lo_merged)
    assert up_ranks == lo_ranks


def test_upstream_vector_store_and_scoring_compatibility(upstream_kroma):
    local_vs = importlib.import_module("1_Source.core.vector_store").VectorStore()
    up_vs = upstream_kroma["vector_store"].VectorStore()

    vecs = np.array([[1.0, 0.0, 0.0], [0.8, 0.2, 0.0], [0.0, 1.0, 0.0]], dtype=np.float32)
    ids = ["C1", "C2", "C3"]
    up_vs.add(ids, vecs)
    local_vs.add(ids, vecs)

    q = np.array([0.9, 0.1, 0.0], dtype=np.float32)
    up_hits = up_vs.query(q, top_k=2)
    lo_hits = local_vs.query(q, top_k=2)
    assert [x[0] for x in up_hits] == [x[0] for x in lo_hits]
    for (_, s1), (_, s2) in zip(up_hits, lo_hits):
        assert abs(s1 - s2) < 1e-5

    local_calc = importlib.import_module("1_Source.core.scoring").calculate_metrics
    up_calc = upstream_kroma["scoring"].calculate_metrics
    assert up_calc([1, 0, 1, 1, 0], [1, 1, 1, 0, 0]) == local_calc([1, 0, 1, 1, 0], [1, 1, 1, 0, 0])


def test_upstream_query_engine_dictionary_and_ontology_compatibility(upstream_kroma):
    local_qe = importlib.import_module("1_Source.core.query_engine")
    dictionary = {
        "mouse": {
            "MA_01": {
                "parents": ["http://mouse.owl#organ"],
                "children": ["http://mouse.owl#ventricle"],
                "synonyms": ["cardiac muscle"],
                "labels": ["heart"],
            }
        }
    }
    pcmap = {"parent": {"MA_01": {"viscus"}}, "child": {"MA_01": {"atrium"}}}
    up_res = upstream_kroma["query_engine"].query("MA_01", pcmap, dictionary, ["mouse", "ontology"])
    lo_res = local_qe.query("MA_01", pcmap, dictionary, ["mouse", "ontology"], allow_external=False)
    assert up_res == lo_res


def test_upstream_prompt_and_xml_parsing_compatibility(upstream_kroma):
    local_prompts = importlib.import_module("1_Source.agents.prompts")
    local_parser = importlib.import_module("1_Source.adapters.ollama.parser")
    ConceptContext = importlib.import_module("1_Source.agents.retrieval").ConceptContext

    assert local_prompts.clean_terms(["A", "MA_01", "heart2", "heart", "cardiac muscle"]) == (
        upstream_kroma["prompt_builders"].clean_terms(["A", "MA_01", "heart2", "heart", "cardiac muscle"])
    )
    assert local_prompts.UPSTREAM_SYSTEM_PROMPT.strip() == upstream_kroma["prompt_templates"].SYSTEM_PROMPT.strip()

    src = ConceptContext(code="MA_01", labels=["heart"], parents=["organ"], children=["atrium"], synonyms=["cardiac"])
    tgt = ConceptContext(code="NCIT_01", labels=["heart"], parents=["organ"], children=["ventricle"], synonyms=["cor"])
    sys_p, usr_p = local_prompts.build_local_matching_prompt(
        src, tgt, prompt_variant="kroma_original", schema_mode="xml_tags"
    )
    assert "Only output <answer>Yes</answer> or <answer>No</answer>" in usr_p
    assert "<confidence>0-10</confidence>" in usr_p

    raw = "<answer>Yes</answer>\n<confidence>9</confidence>"
    assert local_parser.parse_structured_response(raw, schema_mode="xml_tags").answer == (
        upstream_kroma["agent_utils"].extract_yes_no(raw)
    )
    assert local_parser.parse_structured_response(raw, schema_mode="xml_tags").confidence == (
        float(upstream_kroma["agent_utils"].extract_confidence(raw))
    )


def test_upstream_refinement_compatibility(upstream_kroma):
    local_ref = importlib.import_module("1_Source.core.refinement")
    adj = {"S0": ["S1", "S2"], "S1": [], "S2": [], "T0": ["T1"], "T1": []}
    ranks = local_ref.compute_node_ranks({k: set(v) for k, v in adj.items()})

    up_col = upstream_kroma["refinement"].offline_refine(adj, ranks)
    lo_col = local_ref.offline_refine(adj, ranks)
    assert {k: set(v) for k, v in up_col.items()} == {k: set(v) for k, v in lo_col.items()}

    # Raw online_refine parity when defer_rank_inversion=False
    g_up = {"S0": {"S1"}, "S1": set(), "T0": {"T1"}, "T1": set()}
    g_lo = {"S0": {"S1"}, "S1": set(), "T0": {"T1"}, "T1": set()}
    r_up = upstream_kroma["utils"].compute_node_ranks(g_up)
    r_lo = local_ref.compute_node_ranks(g_lo)
    eq_up, q_up = upstream_kroma["refinement"].online_refine(g_up, r_up, {n: n for n in g_up}, [("S1", "T1")], pred=1)
    eq_lo, q_lo = local_ref.online_refine(
        g_lo, r_lo, {n: n for n in g_lo}, [("S1", "T1")], pred=1, defer_rank_inversion=False
    )
    assert eq_up == eq_lo and q_up == q_lo
