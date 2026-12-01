"""Python 3.13-compatible Node2Vec implementation (Grover & Leskovec, 2016).

Used as a faithful Python 3.13 replacement when upstream `node2vec` / `gensim`
cannot be installed due to `gensim`'s `numpy<2.0` constraint. Implements
second-order biased random walks (return parameter `p`, in-out parameter `q`)
and Skip-Gram with negative sampling in PyTorch, exposing a `.wv[str(node)]`
and `.vector_size` interface compatible with `gensim`.
"""

from __future__ import annotations

import bisect
import itertools
import random
from collections import Counter
from typing import Dict, List, Tuple

import networkx as nx
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F


class _KeyedVectors:
    """Minimal gensim KeyedVectors-compatible lookup wrapper."""

    def __init__(self, vectors: Dict[str, np.ndarray], vector_size: int) -> None:
        self._vectors = vectors
        self.vector_size = vector_size

    def __getitem__(self, key: str) -> np.ndarray:
        if key not in self._vectors:
            raise KeyError(key)
        return self._vectors[key]

    def __contains__(self, key: str) -> bool:
        return key in self._vectors


class _Node2VecModel:
    def __init__(self, vectors: Dict[str, np.ndarray], vector_size: int) -> None:
        self.wv = _KeyedVectors(vectors, vector_size)
        self.vector_size = vector_size


def _sample_cdf(cdf: List[float], rng: random.Random) -> int:
    idx = bisect.bisect_left(cdf, rng.random())
    return idx if idx < len(cdf) else len(cdf) - 1


def _build_cdf(weights: List[float]) -> List[float]:
    total = sum(weights)
    if total <= 0:
        n = len(weights)
        return list(itertools.accumulate([1.0 / n] * n))
    return list(itertools.accumulate(w / total for w in weights))


class _SkipGramNS(nn.Module):
    def __init__(self, vocab_size: int, dim: int) -> None:
        super().__init__()
        self.in_embed = nn.Embedding(vocab_size, dim)
        self.out_embed = nn.Embedding(vocab_size, dim)
        bound = 0.5 / max(dim, 1)
        nn.init.uniform_(self.in_embed.weight, -bound, bound)
        nn.init.zeros_(self.out_embed.weight)

    def forward(
        self,
        centers: torch.Tensor,
        contexts: torch.Tensor,
        negatives: torch.Tensor,
    ) -> torch.Tensor:
        v = self.in_embed(centers)  # (B, D)
        u = self.out_embed(contexts)  # (B, D)
        neg_u = self.out_embed(negatives)  # (B, K, D)

        pos_score = torch.sum(v * u, dim=1)
        pos_loss = -F.logsigmoid(pos_score)

        neg_score = torch.bmm(neg_u, v.unsqueeze(2)).squeeze(2)
        neg_loss = -torch.sum(F.logsigmoid(-neg_score), dim=1)
        return torch.mean(pos_loss + neg_loss)


class Node2Vec:
    """Drop-in replacement for `node2vec.Node2Vec` on Python 3.13."""

    def __init__(
        self,
        graph: nx.Graph,
        dimensions: int = 128,
        walk_length: int = 30,
        num_walks: int = 200,
        p: float = 1.0,
        q: float = 1.0,
        workers: int = 1,
        seed: int = 42,
    ) -> None:
        self.graph = graph
        self.dimensions = int(dimensions)
        self.walk_length = int(walk_length)
        self.num_walks = int(num_walks)
        self.p = float(p)
        self.q = float(q)
        self.workers = int(workers)
        self.seed = int(seed)
        self._rng = random.Random(self.seed)
        self._neighbors: Dict[object, List[object]] = {
            n: sorted(self.graph.neighbors(n), key=lambda x: str(x))
            for n in self.graph.nodes()
        }
        self._neighbor_sets: Dict[object, set] = {
            n: set(nbrs) for n, nbrs in self._neighbors.items()
        }
        self._first_cdfs: Dict[object, List[float]] = {}
        for n, nbrs in self._neighbors.items():
            if nbrs:
                weights = [self._edge_weight(n, dst) for dst in nbrs]
                self._first_cdfs[n] = _build_cdf(weights)
        self._second_cdf_cache: Dict[Tuple[object, object], List[float]] = {}
        self.walks = self._generate_walks()

    def _edge_weight(self, u: object, v: object) -> float:
        data = self.graph.get_edge_data(u, v) or {}
        return float(data.get("weight", 1.0))

    def _next_step_cdf(self, prev_node: object, curr_node: object) -> Tuple[List[object], List[float]]:
        nbrs = self._neighbors.get(curr_node, [])
        if not nbrs:
            return [], []
        key = (prev_node, curr_node)
        cached = self._second_cdf_cache.get(key)
        if cached is not None:
            return nbrs, cached

        prev_nbrs = self._neighbor_sets.get(prev_node, set())
        inv_p = 1.0 / max(self.p, 1e-9)
        inv_q = 1.0 / max(self.q, 1e-9)
        weights: List[float] = []
        for dst in nbrs:
            w = self._edge_weight(curr_node, dst)
            if dst == prev_node:
                weights.append(w * inv_p)
            elif dst in prev_nbrs:
                weights.append(w)
            else:
                weights.append(w * inv_q)
        cdf = _build_cdf(weights)
        self._second_cdf_cache[key] = cdf
        return nbrs, cdf

    def _walk_from(self, start: object) -> List[str]:
        if not self._neighbors.get(start):
            return [str(start)]
        walk = [start]
        while len(walk) < self.walk_length:
            curr = walk[-1]
            nbrs = self._neighbors.get(curr)
            if not nbrs:
                break
            if len(walk) == 1:
                walk.append(nbrs[_sample_cdf(self._first_cdfs[curr], self._rng)])
            else:
                cands, cdf = self._next_step_cdf(walk[-2], curr)
                if not cands:
                    break
                walk.append(cands[_sample_cdf(cdf, self._rng)])
        return [str(n) for n in walk]

    def _generate_walks(self) -> List[List[str]]:
        nodes = sorted(self.graph.nodes(), key=lambda x: str(x))
        if not nodes:
            return []
        walks: List[List[str]] = []
        for _ in range(self.num_walks):
            shuffled = list(nodes)
            self._rng.shuffle(shuffled)
            for node in shuffled:
                walks.append(self._walk_from(node))
        return walks

    def fit(
        self,
        window: int = 10,
        min_count: int = 1,
        epochs: int = 3,
        neg_samples: int = 5,
        lr: float = 0.025,
        batch_size: int = 512,
    ) -> _Node2VecModel:
        if not self.walks:
            return _Node2VecModel({}, self.dimensions)

        counts = Counter(tok for walk in self.walks for tok in walk)
        vocab = sorted([tok for tok, cnt in counts.items() if cnt >= min_count])
        if not vocab:
            return _Node2VecModel({}, self.dimensions)

        stoi = {tok: idx for idx, tok in enumerate(vocab)}
        freqs = np.array([counts[tok] for tok in vocab], dtype=np.float64) ** 0.75
        neg_dist = torch.tensor(freqs / freqs.sum(), dtype=torch.float32)

        pairs_center: List[int] = []
        pairs_context: List[int] = []
        for walk in self.walks:
            if len(walk) < 2:
                continue
            ids = [stoi[tok] for tok in walk if tok in stoi]
            n = len(ids)
            if n < 2:
                continue
            for i, c_id in enumerate(ids):
                left = max(0, i - window)
                right = min(n, i + window + 1)
                for j in range(left, right):
                    if i != j:
                        pairs_center.append(c_id)
                        pairs_context.append(ids[j])

        torch.manual_seed(self.seed)
        model = _SkipGramNS(len(vocab), self.dimensions)

        if pairs_center:
            centers_t = torch.tensor(pairs_center, dtype=torch.long)
            contexts_t = torch.tensor(pairs_context, dtype=torch.long)
            optimizer = torch.optim.Adam(model.parameters(), lr=lr)
            total_pairs = centers_t.size(0)
            eff_batch = max(batch_size, min(4096, total_pairs // 16 or batch_size))
            for _ in range(max(1, epochs)):
                perm = torch.randperm(total_pairs)
                for start in range(0, total_pairs, eff_batch):
                    idx = perm[start : start + eff_batch]
                    c_batch = centers_t[idx]
                    ctx_batch = contexts_t[idx]
                    negs = torch.multinomial(
                        neg_dist,
                        num_samples=c_batch.size(0) * neg_samples,
                        replacement=True,
                    ).view(c_batch.size(0), neg_samples)
                    optimizer.zero_grad()
                    loss = model(c_batch, ctx_batch, negs)
                    loss.backward()
                    optimizer.step()

        with torch.no_grad():
            weights = model.in_embed.weight.cpu().numpy().astype(np.float32)
        vectors = {tok: weights[idx] for tok, idx in stoi.items()}
        return _Node2VecModel(vectors, self.dimensions)
