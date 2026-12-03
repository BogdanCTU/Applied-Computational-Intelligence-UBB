from collections import defaultdict, deque
from typing import Dict, Iterable, Any, Tuple, List, Set

def compute_node_ranks(
    graph: Dict[Any, Set[Any]]
) -> Dict[Any, int]:
    """Compute each node's rank in a DAG as its longest distance from a root (roots have rank 0)."""
    indegree = defaultdict(int)
    for parent, children in graph.items():
        indegree[parent]
        for c in children:
            indegree[c] += 1

    queue = deque([n for n, deg in indegree.items() if deg == 0])
    ranks = {n: 0 for n in queue}

    while queue:
        node = queue.popleft()
        for child in graph.get(node, set()):
            ranks[child] = max(ranks.get(child, 0), ranks[node] + 1)
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)

    return ranks


def merge_graphs(*graphs: Dict[Any, Set[Any]]) -> Dict[Any, Set[Any]]:
    merged: Dict[Any, Set[Any]] = {}
    for G in graphs:
        for u, vs in G.items():
            merged.setdefault(u, set()).update(vs)
    return merged