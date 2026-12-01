"""Tests for Node2Vec fusion, VectorStore dimensionality, refinement, and metrics."""

import numpy as np

from kroma.algorithms.node2vec import compute_combined_embeddings
from kroma.algorithms.refinement import offline_refine, online_refine
from kroma.algorithms.utils import compute_node_ranks
from kroma.metrics.scoring import calculate_metrics, confusion_counts
from kroma.retrieval.vector_store import VectorStore


def test_combined_embeddings_and_vector_store_match_dimensions():
    adj = {
        ("a", "u1"): {("b", "u2")},
        ("b", "u2"): {("c", "u3")},
        ("c", "u3"): set(),
    }
    nodes = [("a", "u1"), ("b", "u2"), ("c", "u3")]
    text_embs = np.random.RandomState(42).randn(3, 768).astype("float32")
    combined = compute_combined_embeddings(
        adj_dict=adj,
        node_keys=nodes,
        text_embs=text_embs,
        n2v_kwargs={"dimensions": 128, "walk_length": 5, "num_walks": 10, "p": 1, "q": 1, "workers": 1, "seed": 42},
        combine_method="concat",
    )
    assert combined.shape == (3, 896)

    store = VectorStore()
    store.add([nodes[0], nodes[1]], [combined[0], combined[1]])
    hits = store.query(combined[2], top_k=2)
    assert len(hits) == 2


def test_online_and_offline_refinement_and_metrics():
    graph = {"root": {"c1", "mid"}, "mid": {"c2"}, "c1": set(), "c2": set()}
    ranks = compute_node_ranks(graph)
    assert ranks["c2"] > ranks["c1"]
    collapsed = offline_refine(graph, ranks)
    assert isinstance(collapsed, dict)

    equiv = {n: n for n in graph}
    equiv, expert_q = online_refine(graph, ranks, equiv, [("c1", "c2")], pred=1)
    assert equiv["c1"] == equiv["c2"]
    assert expert_q == []

    p, r, f1 = calculate_metrics([1, 1, 0, 0], [1, 0, 0, 1])
    assert (p, r, f1) == (0.5, 0.5, 0.5)
    assert confusion_counts([1, 1, 0, 0], [1, 0, 0, 1]) == {"tp": 1, "fp": 1, "fn": 1, "tn": 1}
