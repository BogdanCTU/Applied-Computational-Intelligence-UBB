"""Combined textual and structural (Node2Vec) ontology node embeddings."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import networkx as nx
import numpy as np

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
    return n2v.fit(window=window, min_count=min_count)


def get_structural_embeddings(model: Any, node_keys: List[Any]) -> np.ndarray:
    """Extract ordered structural vectors aligned with `node_keys`."""
    vecs = []
    for key in node_keys:
        try:
            vecs.append(model.wv[str(key)])
        except KeyError:
            logger.debug("Node %s missing from Node2Vec vocab; using zero vector", key)
            vecs.append(np.zeros(model.vector_size, dtype=np.float32))
    return np.vstack(vecs)


def combine_embeddings(
    text_embs: np.ndarray,
    struct_embs: np.ndarray,
    method: str = "concat",
    alpha: float = 0.5,
) -> np.ndarray:
    """Fuse textual embeddings with structural Node2Vec embeddings."""
    if method == "concat":
        return np.hstack([text_embs, struct_embs])
    if method == "weighted_sum":
        return alpha * text_embs + (1.0 - alpha) * struct_embs
    raise ValueError(f"Unknown combine method: {method}")


def compute_combined_embeddings(
    adj_dict: Dict[Any, Any],
    node_keys: List[Any],
    text_embs: np.ndarray,
    n2v_kwargs: Optional[Dict[str, Any]] = None,
    combine_method: str = "concat",
    alpha: float = 0.5,
) -> np.ndarray:
    """Compute Node2Vec embeddings on `adj_dict` and combine them with `text_embs`."""
    graph = build_graph(adj_dict)
    n2v_model = train_node2vec(graph, **(n2v_kwargs or {}))
    struct_embs = get_structural_embeddings(n2v_model, node_keys)
    return combine_embeddings(text_embs, struct_embs, method=combine_method, alpha=alpha)
