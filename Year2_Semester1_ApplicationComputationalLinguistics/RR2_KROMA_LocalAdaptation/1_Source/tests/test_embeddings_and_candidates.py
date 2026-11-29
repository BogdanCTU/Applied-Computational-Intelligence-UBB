"""Tests for embedding cache, Ollama embedding adapter, and candidate selection recall."""

from importlib import import_module
from unittest.mock import MagicMock

import numpy as np

core_emb_mod = import_module("1_Source.core.embeddings")
vector_store_mod = import_module("1_Source.core.vector_store")
compute_combined_embeddings = core_emb_mod.compute_combined_embeddings
VectorStore = vector_store_mod.VectorStore

cache_mod = import_module("1_Source.adapters.embeddings.cache")
ollama_emb_mod = import_module("1_Source.adapters.embeddings.ollama_embeddings")
eval_mod = import_module("1_Source.evaluation.evaluator")


class _CountingDummyEmbedder:
    def __init__(self):
        self.calls = 0

    def encode(self, texts):
        self.calls += len(texts)
        return [[float(len(t)), float(sum(ord(c) for c in t) % 97), 1.0, 0.5] for t in texts]


def test_cached_embedding_model_avoids_recomputation(tmp_path):
    inner = _CountingDummyEmbedder()
    cached = cache_mod.CachedEmbeddingModel(inner, model_name="dummy-scibert", cache_dir=tmp_path)
    v1 = cached.encode(["Renal Cortex", "Myocardium"])
    assert inner.calls == 2
    assert len(v1) == 2

    # Reload from disk in a fresh instance
    cached2 = cache_mod.CachedEmbeddingModel(inner, model_name="dummy-scibert", cache_dir=tmp_path)
    v2 = cached2.encode(["Renal Cortex", "Myocardium"])
    assert inner.calls == 2  # zero new calls
    assert np.allclose(v1, v2)


def test_ollama_embedding_provider_mocked():
    session = MagicMock()
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"embeddings": [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]]}
    session.post.return_value = resp

    prov = ollama_emb_mod.OllamaEmbeddingProvider(model_name="nomic-embed-text", session=session)
    vecs = prov.embed(["Erythrocyte", "Red Blood Corpuscle"])
    assert len(vecs) == 2
    assert vecs[0] == [0.1, 0.2, 0.3]

    # Verify batch chunking splits large inputs without dropping order
    session2 = MagicMock()
    r_chunk = MagicMock()
    r_chunk.status_code = 200
    r_chunk.json.side_effect = [
        {"embeddings": [[1.0], [2.0]]},
        {"embeddings": [[3.0]]},
    ]
    session2.post.return_value = r_chunk
    prov_chunk = ollama_emb_mod.OllamaEmbeddingProvider(model_name="nomic-embed-text", batch_size=2, session=session2)
    chunked = prov_chunk.embed(["a", "b", "c"])
    assert chunked == [[1.0], [2.0], [3.0]]
    assert session2.post.call_count == 2


def test_candidate_selection_and_candidate_recall():
    adj = {"S1": {"S2"}, "S2": set(), "T1": {"T2"}, "T2": set()}
    text_s = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]], dtype=np.float32)
    text_t = np.array([[0.99, 0.01, 0.0], [0.0, 0.0, 1.0]], dtype=np.float32)

    s_joint = compute_combined_embeddings(
        adj, ["S1", "S2"], text_s, n2v_kwargs={"dimensions": 4, "walk_length": 4, "num_walks": 4, "workers": 1}
    )
    t_joint = compute_combined_embeddings(
        adj, ["T1", "T2"], text_t, n2v_kwargs={"dimensions": 4, "walk_length": 4, "num_walks": 4, "workers": 1}
    )

    store = VectorStore()
    store.add(["T1", "T2"], t_joint)
    hits = store.query(s_joint[0], top_k=1)
    assert hits[0][0] == "T1"

    cand_metrics = eval_mod.compute_candidate_generation_metrics(
        all_ground_truth_positives={("S1", "T1"), ("S2", "T2")},
        candidate_pairs=[(("S1", ""), ("T1", ""), "1")],
        top_k=1,
    )
    assert cand_metrics.candidate_generation_recall == 0.5


def test_zero_edge_graph_returns_zero_structural_embeddings():
    adj_zero_edges = {"A": set(), "B": set(), "C": set()}
    text_embs = np.eye(3, dtype=np.float32)
    joint = compute_combined_embeddings(
        adj_zero_edges,
        ["A", "B", "C"],
        text_embs,
        n2v_kwargs={"dimensions": 4, "walk_length": 4, "num_walks": 4, "workers": 1, "seed": 42},
        combine_method="concat",
    )
    assert joint.shape == (3, 7)
    assert np.allclose(joint[:, 3:], 0.0)
