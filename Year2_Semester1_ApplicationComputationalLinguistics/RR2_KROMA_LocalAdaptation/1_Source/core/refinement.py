"""Taxonomic graph utilities and bisimulation-based online/offline refinement.

Copied and adapted from upstream KROMA:
- `kroma-main-original/src/kroma/algorithms/refinement.py`
- `kroma-main-original/src/kroma/algorithms/utils.py`
(CC BY 4.0, Copyright (c) 2025 Lam Nguyen, Erika Barcelos, Roger French, and Yinghui Wu).

Adaptations & Paper-vs-Code fixes:
- Adds `offline_refine_with_partition()` returning `(collapsed_graph, rep_map)` so callers
  retain the equivalence partition and can propagate ranks across all original nodes.
- Adds `defer_rank_inversion: bool = True` to `online_refine()` implementing Paper
  Algorithm 2 Case 3 (`r([u]) < r([v])` deferred to expert validation queue `Q` instead
  of creating cycles), while keeping `defer_rank_inversion=False` for exact upstream
  code-level parity checks.
"""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Any, Dict, List, Set, Tuple


def compute_node_ranks(graph: Dict[Any, Set[Any]]) -> Dict[Any, int]:
    """Compute longest root-to-node depth (rank) across a parent -> children DAG."""
    indegree: Dict[Any, int] = defaultdict(int)
    for parent, children in graph.items():
        _ = indegree[parent]
        for child in children:
            indegree[child] += 1

    queue = deque([node for node, deg in indegree.items() if deg == 0])
    ranks: Dict[Any, int] = {node: 0 for node in queue}

    while queue:
        node = queue.popleft()
        for child in graph.get(node, set()):
            ranks[child] = max(ranks.get(child, 0), ranks[node] + 1)
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)

    for node in indegree:
        ranks.setdefault(node, 0)
    return ranks


def merge_graphs(*graphs: Dict[Any, Set[Any]]) -> Dict[Any, Set[Any]]:
    """Merge multiple directed adjacency dictionaries into a unified graph."""
    merged: Dict[Any, Set[Any]] = {}
    for g in graphs:
        for u, vs in g.items():
            merged.setdefault(u, set()).update(vs)
    return merged


def offline_refine_with_partition(
    adj: Dict[Any, List[Any]],
    rank_attr: Dict[Any, int],
) -> Tuple[Dict[Any, List[Any]], Dict[Any, Any]]:
    """Collapse structurally bisimilar ontology nodes stratified by rank and return `(collapsed, rep_map)`."""
    rho = max(rank_attr.values(), default=0)
    by_rank: Dict[int, Set[Any]] = {
        i: {c for c, r in rank_attr.items() if r == i} for i in range(rho + 1)
    }
    partition: List[Set[Any]] = [set(by_rank[i]) for i in range(rho + 1)]

    adj_sets: Dict[Any, Set[Any]] = {u: set(children) for u, children in adj.items() if children}
    empty_set: Set[Any] = set()
    downstream_layers: List[Set[Any]] = [set() for _ in range(rho + 1)]
    running_downstream: Set[Any] = set()
    for i in range(rho - 1, -1, -1):
        running_downstream = running_downstream | by_rank[i + 1]
        downstream_layers[i] = running_downstream

    for i in range(rho + 1):
        layer = [c for c in by_rank[i] if c in adj_sets]
        if not layer:
            continue
        downstream = downstream_layers[i]
        if not downstream:
            continue
        next_partition: List[Set[Any]] = []
        for block in partition:
            if len(block) > 1 and block.issubset(downstream):
                split_done = False
                for c in layer:
                    b1 = block & adj_sets.get(c, empty_set)
                    if b1 and len(b1) < len(block):
                        b2 = block - b1
                        next_partition.extend([b1, b2])
                        split_done = True
                        break
                if not split_done:
                    next_partition.append(block)
            else:
                next_partition.append(block)
        partition = next_partition

    rep_map: Dict[Any, Any] = {}
    for block in partition:
        if not block:
            continue
        rep = min(block, key=lambda n: str(n))
        for n in block:
            rep_map[n] = rep

    for u, children in adj.items():
        rep_map.setdefault(u, u)
        for v in children:
            rep_map.setdefault(v, v)

    collapsed: Dict[Any, Set[Any]] = defaultdict(set)
    for u, children in adj.items():
        u_rep = rep_map[u]
        for v in children:
            v_rep = rep_map[v]
            if u_rep != v_rep:
                collapsed[u_rep].add(v_rep)

    return {u: sorted(vs, key=lambda x: str(x)) for u, vs in collapsed.items()}, rep_map


def offline_refine(adj: Dict[Any, List[Any]], rank_attr: Dict[Any, int]) -> Dict[Any, List[Any]]:
    """Collapse structurally bisimilar ontology nodes stratified by rank."""
    collapsed, _ = offline_refine_with_partition(adj, rank_attr)
    return collapsed


def propagate_ranks_through_partition(
    collapsed_ranks: Dict[Any, int],
    rep_map: Dict[Any, Any],
    fallback_ranks: Dict[Any, int],
) -> Dict[Any, int]:
    """Propagate collapsed quotient-graph ranks back to all original ontology nodes."""
    out = dict(fallback_ranks)
    for node, rep in rep_map.items():
        if rep in collapsed_ranks:
            out[node] = collapsed_ranks[rep]
        elif node in collapsed_ranks:
            out[node] = collapsed_ranks[node]
    return out


def online_refine(
    full_graph: Dict[Any, Set[Any]],
    rank_attr: Dict[Any, int],
    equiv_classes: Dict[Any, Any],
    delta_edges: List[Tuple[Any, Any]],
    pred: int,
    *,
    defer_rank_inversion: bool = True,
) -> Tuple[Dict[Any, Any], List[Tuple[Any, Any]]]:
    """Update equivalence classes online from predicted pairs and flag rank conflicts."""
    edges_work = list(delta_edges)
    for u, v in edges_work:
        full_graph.setdefault(u, set())
        full_graph.setdefault(v, set())
        rank_attr.setdefault(u, 0)
        rank_attr.setdefault(v, 0)
        equiv_classes.setdefault(u, u)
        equiv_classes.setdefault(v, v)
        rank_attr.setdefault(equiv_classes[u], 0)
        rank_attr.setdefault(equiv_classes[v], 0)

    for u, v in edges_work:
        full_graph[u].add(v)

    edges_work.sort(key=lambda e: rank_attr[equiv_classes[e[0]]])

    blocks: Dict[Any, Set[Any]] = defaultdict(set)
    for node, bid in equiv_classes.items():
        blocks[bid].add(node)

    expert_queue: List[Tuple[Any, Any]] = []
    for u, v in edges_work:
        bu, bv = equiv_classes[u], equiv_classes[v]
        ru, rv = rank_attr[bu], rank_attr[bv]

        if pred == 1 and bu != bv:
            if ru > rv:
                for n in blocks[bv]:
                    equiv_classes[n] = bu
                blocks[bu].update(blocks[bv])
                del blocks[bv]
            elif ru == rv:
                parents = {w for w, cs in full_graph.items() if cs & blocks[bv]}
                children = {ch for m in blocks[bu] for ch in full_graph[m]}
                for w in parents:
                    if w in blocks:
                        # keep block map consistent if w was moved
                        pass
                    old_bw = equiv_classes.get(w, w)
                    if old_bw != bu:
                        if old_bw in blocks:
                            blocks[old_bw].discard(w)
                        equiv_classes[w] = bu
                        blocks[bu].add(w)
                for ch in children:
                    old_bc = equiv_classes.get(ch, ch)
                    if old_bc != bv:
                        if old_bc in blocks:
                            blocks[old_bc].discard(ch)
                        equiv_classes[ch] = bv
                        blocks[bv].add(ch)
            else:
                if defer_rank_inversion:
                    # Paper Algorithm 2 Case 3: r([u]) < r([v]) risks cycles -> defer to expert review queue Q
                    expert_queue.append((u, v))
                else:
                    # Raw upstream code-level behavior (for parity checks)
                    for n in blocks[bu]:
                        equiv_classes[n] = bv
                    blocks[bv].update(blocks[bu])
                    del blocks[bu]

        elif pred == 0 and bu == bv:
            new_block = {
                n
                for n in blocks[bu]
                if not (
                    full_graph[n] == full_graph[v]
                    and {p for p in full_graph if n in full_graph[p]}
                    == {p for p in full_graph if v in full_graph[p]}
                )
            }
            for n in new_block:
                equiv_classes[n] = n
            blocks[bu] -= new_block
            for n in new_block:
                blocks[n] = {n}
            expert_queue.append((u, v))

    return equiv_classes, expert_queue
