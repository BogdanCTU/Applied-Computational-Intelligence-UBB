"""Taxonomic graph utilities and bisimulation-based online/offline refinement."""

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


def offline_refine(adj: Dict[Any, List[Any]], rank_attr: Dict[Any, int]) -> Dict[Any, List[Any]]:
    """Collapse structurally bisimilar ontology nodes stratified by rank."""
    rho = max(rank_attr.values(), default=0)
    by_rank: Dict[int, Set[Any]] = {
        i: {c for c, r in rank_attr.items() if r == i} for i in range(rho + 1)
    }
    partition: List[Set[Any]] = [set(by_rank[i]) for i in range(rho + 1)]

    incoming: Dict[Any, Set[Any]] = defaultdict(set)
    for u, children in adj.items():
        for v in children:
            incoming[v].add(u)

    for i in range(rho + 1):
        layer = by_rank[i]
        downstream = set().union(*(by_rank[j] for j in range(i + 1, rho + 1)))
        next_partition: List[Set[Any]] = []
        for block in partition:
            if block and block.issubset(downstream):
                split_done = False
                for c in layer:
                    b1 = {n for n in block if (n in adj.get(c, [])) or (c in incoming.get(n, []))}
                    b2 = block - b1
                    if b1 and b2:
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

    return {u: list(vs) for u, vs in collapsed.items()}


def online_refine(
    full_graph: Dict[Any, Set[Any]],
    rank_attr: Dict[Any, int],
    equiv_classes: Dict[Any, Any],
    delta_edges: List[Tuple[Any, Any]],
    pred: int,
) -> Tuple[Dict[Any, Any], List[Tuple[Any, Any]]]:
    """Update equivalence classes online from predicted pairs and flag rank conflicts."""
    for u, v in delta_edges:
        full_graph.setdefault(u, set())
        full_graph.setdefault(v, set())
        rank_attr.setdefault(u, 0)
        rank_attr.setdefault(v, 0)
        equiv_classes.setdefault(u, u)
        equiv_classes.setdefault(v, v)
        rank_attr.setdefault(equiv_classes[u], 0)
        rank_attr.setdefault(equiv_classes[v], 0)

    for u, v in delta_edges:
        full_graph[u].add(v)

    delta_edges.sort(key=lambda e: rank_attr[equiv_classes[e[0]]])

    blocks: Dict[Any, Set[Any]] = defaultdict(set)
    for node, bid in equiv_classes.items():
        blocks[bid].add(node)

    expert_queue: List[Tuple[Any, Any]] = []
    for u, v in delta_edges:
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
                    equiv_classes[w] = bu
                    blocks[bu].add(w)
                for ch in children:
                    equiv_classes[ch] = bv
                    blocks[bv].add(ch)
            else:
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
