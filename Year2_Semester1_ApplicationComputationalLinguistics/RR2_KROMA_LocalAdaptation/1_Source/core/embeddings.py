"""Combined textual and structural (Node2Vec) ontology node embeddings.

Adapted from upstream KROMA (`kroma-main-original/src/kroma/algorithms/node2vec.py`,
CC BY 4.0, Copyright (c) 2025 Lam Nguyen, Erika Barcelos, Roger French, and Yinghui Wu)
using the Python 3.13 pure-PyTorch `Node2Vec` backend and explicit dimension checks.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

import networkx as nx
import numpy as np

from ..adapters.embeddings.cache import CachedStructuralEmbeddings, compute_graph_cache_key
from ..adapters.embeddings.node2vec_py313 import Node2Vec

logger = logging.getLogger(__name__)


def build_graph(adj_dict: Dict[Any, Any]) -> nx.DiGraph:
    """Build a NetworkX directed graph from a parent -> children adjacency map."""
    graph = nx.DiGraph()
    for parent, children in adj_dict.items():
        for child in children:
            graph.add_edge(parent, child)
    return graph


def train_node2vec(
    graph: nx.DiGraph,
    dimensions: int = 128,
    walk_length: int = 30,
    num_walks: int = 200,
    p: float = 1.0,
    q: float = 1.0,
    workers: int = 1,
    seed: int = 42,
    window: int = 10,
    min_count: int = 1,
    epochs: int = 3,
) -> Any:
    """Train the Python 3.13 Node2Vec embedder on `graph`."""
    n2v = Node2Vec(
        graph,
        dimensions=dimensions,
        walk_length=walk_length,
        num_walks=num_walks,
        p=p,
        q=q,
        workers=workers,
        seed=seed,
    )
    return n2v.fit(window=window, min_count=min_count, epochs=epochs)


def get_structural_embeddings(model: Any, node_keys: List[Any]) -> np.ndarray:
    """Extract ordered structural vectors aligned with `node_keys`."""
    if not node_keys:
        return np.zeros((0, int(model.vector_size)), dtype=np.float32)
    vecs = []
    for key in node_keys:
        try:
            vecs.append(model.wv[str(key)])
        except KeyError:
            logger.debug("Node %s missing from Node2Vec vocab; using zero vector", key)
            vecs.append(np.zeros(model.vector_size, dtype=np.float32))
    return np.vstack(vecs).astype(np.float32)


def combine_embeddings(
    text_embs: np.ndarray,
    struct_embs: np.ndarray,
    method: str = "concat",
    alpha: float = 0.5,
) -> np.ndarray:
    """Fuse textual embeddings with structural Node2Vec embeddings."""
    t_arr = np.asarray(text_embs, dtype=np.float32)
    s_arr = np.asarray(struct_embs, dtype=np.float32)
    if t_arr.shape[0] != s_arr.shape[0]:
        raise ValueError(
            f"Row count mismatch between text ({t_arr.shape[0]}) and structural ({s_arr.shape[0]}) embeddings."
        )
    if method == "concat":
        return np.hstack([t_arr, s_arr])
    if method == "weighted_sum":
        if t_arr.shape[1] != s_arr.shape[1]:
            raise ValueError(
                f"weighted_sum requires equal embedding dimensions, got text={t_arr.shape[1]} and struct={s_arr.shape[1]}."
            )
        return (alpha * t_arr + (1.0 - alpha) * s_arr).astype(np.float32)
    raise ValueError(f"Unknown combine method: {method}")


def compute_combined_embeddings(
    adj_dict: Dict[Any, Any],
    node_keys: List[Any],
    text_embs: np.ndarray,
    n2v_kwargs: Optional[Dict[str, Any]] = None,
    combine_method: str = "concat",
    alpha: float = 0.5,
    struct_cache_dir: Optional[str | Path] = None,
) -> np.ndarray:
    """Compute Node2Vec embeddings on `adj_dict` and combine them with `text_embs`."""
    t_arr = np.asarray(text_embs, dtype=np.float32)
    if t_arr.shape[0] != len(node_keys):
        raise ValueError(
            f"node_keys length ({len(node_keys)}) does not match text_embs rows ({t_arr.shape[0]})."
        )
    kwargs = dict(n2v_kwargs or {})
    dims = int(kwargs.get("dimensions", 128))

    struct_embs: Optional[np.ndarray] = None
    cache: Optional[CachedStructuralEmbeddings] = None
    cache_key: Optional[str] = None
    if struct_cache_dir:
        cache = CachedStructuralEmbeddings(struct_cache_dir)
        cache_key = compute_graph_cache_key(adj_dict, kwargs)
        struct_embs = cache.load(cache_key, node_keys, dims)

    if struct_embs is None:
        graph = build_graph(adj_dict)
        n2v_model = train_node2vec(graph, **kwargs)
        struct_embs = get_structural_embeddings(n2v_model, node_keys)
        if cache is not None and cache_key is not None:
            all_nodes = sorted({str(u) for u in graph.nodes()} | {str(k) for k in node_keys})
            node_vecs: Dict[str, np.ndarray] = {}
            for nk in all_nodes:
                try:
                    node_vecs[nk] = np.asarray(n2v_model.wv[nk], dtype=np.float32)
                except KeyError:
                    pass
            cache.save(cache_key, node_vecs, dims)

    return combine_embeddings(t_arr, struct_embs, method=combine_method, alpha=alpha)
