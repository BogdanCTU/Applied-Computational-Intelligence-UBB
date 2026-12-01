from collections import defaultdict
import itertools
import random
from typing import Any, Dict, List, Optional, Tuple

from kroma.tasks.query_engine import query


def build_ontology_expansion_task(
    G: Dict[Any, List[Any]],
    keep_ratio: float = 0.5,
) -> Tuple[Dict[Any, set], Dict[Any, set], Dict[Any, List[Any]]]:
    """
    G_keep: a subset to retain in the prompt
    G_expand: the remainder to use for expansion context
    """
    G_keep, G_expand = defaultdict(set), defaultdict(set)
    for node, neighbors in G.items():
        n = len(neighbors)
        k = max(1, int(n * keep_ratio)) if n else 0
        kept = set(random.sample(neighbors, k)) if k else set()
        G_keep[node] = kept
        G_expand[node] = set(neighbors) - kept
    return G_keep, G_expand, G


def build_parent_child_map(
    G: Dict[Tuple[str, str], Any],
) -> Tuple[Dict[str, set], Dict[str, set]]:
    parent_map, child_map = defaultdict(set), defaultdict(set)
    for (label, _), children in G.items():
        child_map[label] = {c[0] for c in children}
        for c in children:
            parent_map[c[0]].add(label)
    return parent_map, child_map


def _enrich_metadata(
    graph: Dict[Tuple[str, str], Any],
    pm: Dict[str, set],
    cm: Dict[str, set],
    dictionary: Optional[Dict[str, Any]],
    query_opts: Optional[List[str]],
    enable_knowledge_retrieval: bool = True,
) -> Dict[str, Dict[str, List[str]]]:
    meta: Dict[str, Dict[str, List[str]]] = {}
    pcmap = {"parent": pm, "child": cm}
    for key in graph:
        code = key[0]
        if code in meta:
            continue
        if enable_knowledge_retrieval and dictionary and query_opts:
            p, c, s, l = query(code, pcmap, dictionary, query_opts)
            if not l:
                l = [code]
            meta[code] = {"parents": p, "children": c, "synonyms": s, "labels": l}
        else:
            # Without knowledge retrieval, retain only minimal surface concept name + direct ontology edges
            meta[code] = {
                "parents": sorted(pm.get(code, set())) if enable_knowledge_retrieval else [],
                "children": sorted(cm.get(code, set())) if enable_knowledge_retrieval else [],
                "synonyms": [],
                "labels": [code],
            }
    return meta


def build_ontology_matching_task(
    G1: Dict[Tuple[str, str], Any],
    G2: Dict[Tuple[str, str], Any],
    alignments: List[Tuple[Any, Any, str]],
    sample_sz: int = 50,
    dictionary: Dict[str, Any] = None,
    query_opts: List[str] = None,
    enable_knowledge_retrieval: bool = True,
    demo_pool_size: int = 10,
    explicit_demo_alignments: Optional[List[Tuple[Any, Any, str]]] = None,
) -> Tuple[
    Dict[Tuple[str, str], Any],
    Dict[Tuple[str, str], Any],
    List[Tuple[Any, Any, str]],
    Dict[str, Dict[str, List[str]]],
    Dict[str, Dict[str, List[str]]],
    Dict[str, set],
    Dict[str, set],
    List[Tuple[Any, Any, str]],
]:
    """Build sampled evaluation alignments and an isolated few-shot demonstration pool."""
    positives = [m for m in alignments if str(m[2]) == "1"]
    negatives = [m for m in alignments if str(m[2]) != "1"]

    if not negatives:
        seen = {(s[0], t[0]) for s, t, _ in alignments}
        negatives = [
            (s, t, "0")
            for s, t in itertools.product(G1, G2)
            if (s[0], t[0]) not in seen
        ]

    pos_sel = random.sample(positives, min(len(positives), sample_sz))
    neg_sel = random.sample(negatives, min(len(negatives), sample_sz))
    sampled = pos_sel + neg_sel
    random.shuffle(sampled)

    # Independent few-shot demonstration pool (scientific-integrity fix: never leak test labels)
    if explicit_demo_alignments is not None:
        demo_pool = list(explicit_demo_alignments)
    else:
        eval_keys = {(s[0], t[0]) for s, t, _ in sampled}
        rem_pos = [m for m in positives if (m[0][0], m[1][0]) not in eval_keys]
        rem_neg = [m for m in negatives if (m[0][0], m[1][0]) not in eval_keys]
        half = max(1, demo_pool_size // 2)
        demo_pool = (
            random.sample(rem_pos, min(len(rem_pos), half))
            + random.sample(rem_neg, min(len(rem_neg), half))
        )
        random.shuffle(demo_pool)

    # Build parent/child maps (fixed upstream pm1/pm1 -> pm1/cm1)
    pm1, cm1 = build_parent_child_map(G1)
    pm2, cm2 = build_parent_child_map(G2)

    OS_meta = _enrich_metadata(
        G1, pm1, cm1, dictionary, query_opts, enable_knowledge_retrieval=enable_knowledge_retrieval
    )
    OT_meta = _enrich_metadata(
        G2, pm2, cm2, dictionary, query_opts, enable_knowledge_retrieval=enable_knowledge_retrieval
    )

    return (
        G1,
        G2,
        sampled,
        OS_meta,
        OT_meta,
        {"parent": pm1, "child": cm1},
        {"parent": pm2, "child": cm2},
        demo_pool,
    )
