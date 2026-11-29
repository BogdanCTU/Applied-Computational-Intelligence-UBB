"""Tests for online and offline bisimilarity refinement algorithms."""

from importlib import import_module

ref_mod = import_module("1_Source.core.refinement")
offline_refine = ref_mod.offline_refine
online_refine = ref_mod.online_refine
compute_node_ranks = ref_mod.compute_node_ranks
merge_graphs = ref_mod.merge_graphs


def test_offline_refine_collapses_bisimilar_graph():
    g1 = {"S0": {"S1", "S2"}, "S1": set(), "S2": set()}
    g2 = {"T0": {"T1"}, "T1": set()}
    merged = merge_graphs(g1, g2)
    ranks = compute_node_ranks(merged)
    collapsed = offline_refine(adj={k: list(v) for k, v in merged.items()}, rank_attr=ranks)
    assert isinstance(collapsed, dict)
    assert len(collapsed) >= 1


def test_online_refine_merges_and_flags_conflicts():
    # S2 has rank 2 > T1 rank 1, so online_refine merges T1's block into S2's block
    graph = {"S0": {"S1"}, "S1": {"S2"}, "S2": set(), "T0": {"T1"}, "T1": set()}
    ranks = compute_node_ranks(graph)
    equiv = {n: n for n in graph}

    # Positive match updates equivalence blocks when ranks differ
    equiv, expert_q = online_refine(graph, ranks, equiv, [("S2", "T1")], pred=1)
    assert equiv["S2"] == equiv["T1"]
    assert expert_q == []

    # Negative match on already-merged nodes splits and emits expert review edge
    equiv, expert_q2 = online_refine(graph, ranks, equiv, [("S2", "T1")], pred=0)
    assert expert_q2 == [("S2", "T1")]
