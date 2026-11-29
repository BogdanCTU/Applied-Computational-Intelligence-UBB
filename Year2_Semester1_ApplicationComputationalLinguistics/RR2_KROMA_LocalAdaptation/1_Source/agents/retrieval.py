"""Two-hop neighborhood sampling and knowledge enrichment for KROMA concepts."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from kroma.tasks.query_engine import DICT_OPTS, DictionaryStrategy, query as kroma_query


@dataclass
class ConceptContext:
    """Enriched structural and external-knowledge representation of a concept."""

    code: str
    uri: str = ""
    labels: List[str] = field(default_factory=list)
    parents: List[str] = field(default_factory=list)
    children: List[str] = field(default_factory=list)
    grandparents: List[str] = field(default_factory=list)
    grandchildren: List[str] = field(default_factory=list)
    siblings: List[str] = field(default_factory=list)
    synonyms: List[str] = field(default_factory=list)
    definitions: List[str] = field(default_factory=list)
    retrieved_sources: List[str] = field(default_factory=list)

    def ground_set_text(self) -> str:
        """Flatten labels, synonyms, and definitions for text embedding."""
        parts = []
        if self.labels:
            parts.append(self.labels[0])
        parts.extend(self.synonyms[:3])
        parts.extend(self.definitions[:1])
        return " | ".join(p for p in parts if p) or self.code


def load_extended_dictionary(filepath: str | Path, key_field: str = "concept_code") -> Dict[str, Dict[str, List[str]]]:
    """Load a JSONL dictionary cache preserving labels, parents, children, synonyms, definitions."""
    path = Path(filepath)
    if not path.exists():
        raise FileNotFoundError(f"Dictionary file not found: {filepath}")
    fields = ("parents", "children", "synonyms", "labels", "definitions")
    cache: Dict[str, Dict[str, List[str]]] = {}
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            key = rec.get(key_field)
            if key is None:
                continue
            entry = cache.setdefault(key, {f: [] for f in fields})
            for f in fields:
                vals = rec.get(f)
                if isinstance(vals, list):
                    for item in vals:
                        if item not in entry[f]:
                            entry[f].append(item)
                elif isinstance(vals, str) and vals.strip() and vals not in entry[f]:
                    entry[f].append(vals.strip())
    return cache


def build_bidirectional_adjacency(
    edges: Iterable[Tuple[str, str]],
) -> Tuple[Dict[str, Set[str]], Dict[str, Set[str]]]:
    """Build parent->children and child->parents maps from directed `(parent, child)` edges."""
    children_map: Dict[str, Set[str]] = defaultdict(set)
    parents_map: Dict[str, Set[str]] = defaultdict(set)
    for parent, child in edges:
        children_map[parent].add(child)
        parents_map[child].add(parent)
        children_map.setdefault(child, set())
        parents_map.setdefault(parent, set())
    return parents_map, children_map


def sample_two_hop_neighborhood(
    parents_map: Dict[str, Set[str]],
    children_map: Dict[str, Set[str]],
    node: str,
    max_per_bucket: int = 5,
) -> Dict[str, List[str]]:
    """Collect 1-hop and 2-hop neighbors (parents, children, grandparents, grandchildren, siblings)."""
    p1 = sorted(parents_map.get(node, set()))
    c1 = sorted(children_map.get(node, set()))

    gp = sorted({g for p in p1 for g in parents_map.get(p, set()) if g != node and g not in p1})
    gc = sorted({ch for c in c1 for ch in children_map.get(c, set()) if ch != node and ch not in c1})
    sibs = sorted({s for p in p1 for s in children_map.get(p, set()) if s != node})

    return {
        "parents": p1[:max_per_bucket],
        "children": c1[:max_per_bucket],
        "grandparents": gp[:max_per_bucket],
        "grandchildren": gc[:max_per_bucket],
        "siblings": sibs[:max_per_bucket],
    }


def _dedup_preserve(items: Iterable[str], limit: int = 8) -> List[str]:
    seen: List[str] = []
    for item in items:
        s = str(item).strip()
        if s and s not in seen:
            seen.append(s)
        if len(seen) >= limit:
            break
    return seen


def enrich_concept_context(
    code: str,
    uri: str,
    parents_map: Dict[str, Set[str]],
    children_map: Dict[str, Set[str]],
    dictionary: Dict[str, Dict[str, Dict[str, List[str]]]],
    query_options: List[str],
    code_to_label: Optional[Dict[str, str]] = None,
    enable_knowledge_retrieval: bool = True,
    max_per_bucket: int = 5,
) -> ConceptContext:
    """Assemble 2-hop structural neighborhood + dictionary/SPARQL/ConceptNet ground set."""
    code_to_label = code_to_label or {}
    nbrs = sample_two_hop_neighborhood(parents_map, children_map, code, max_per_bucket=max_per_bucket)

    def resolve_names(codes: List[str]) -> List[str]:
        return [code_to_label.get(c, c) for c in codes]

    base_label = code_to_label.get(code, "")
    if not base_label and uri:
        base_label = uri.split("#")[-1] if "#" in uri else uri.rstrip("/").split("/")[-1]
    if not base_label:
        base_label = code

    if not enable_knowledge_retrieval:
        return ConceptContext(
            code=code,
            uri=uri,
            labels=[base_label],
            parents=resolve_names(nbrs["parents"]),
            children=resolve_names(nbrs["children"]),
            grandparents=resolve_names(nbrs["grandparents"]),
            grandchildren=resolve_names(nbrs["grandchildren"]),
            siblings=resolve_names(nbrs["siblings"]),
            synonyms=[],
            definitions=[],
            retrieved_sources=["ontology_only"],
        )

    # Query original KROMA query_engine AND any custom local dictionary buckets
    pcmap = {"parent": parents_map, "child": children_map}
    q_parents, q_children, q_synonyms, q_labels = kroma_query(
        code,
        pcmap,
        dictionary,
        query_options,
    )

    dict_strategy = DictionaryStrategy()
    definitions: List[str] = []
    sources_used: List[str] = ["ontology_2hop"]
    for opt in query_options:
        dict_bucket = dictionary.get(opt, {})
        if isinstance(dict_bucket, dict) and code in dict_bucket:
            if opt not in DICT_OPTS:
                dp, dc, ds, dl = dict_strategy.fetch(code, pcmap, dict_bucket)
                q_parents.extend(dp)
                q_children.extend(dc)
                q_synonyms.extend(ds)
                q_labels.extend(dl)
            rec = dict_bucket[code]
            defs = rec.get("definitions", [])
            if defs:
                definitions.extend(defs)
            if opt not in sources_used:
                sources_used.append(opt)

    labels = _dedup_preserve(q_labels + [base_label], limit=5)
    parents = _dedup_preserve(resolve_names(nbrs["parents"]) + q_parents, limit=max_per_bucket)
    children = _dedup_preserve(resolve_names(nbrs["children"]) + q_children, limit=max_per_bucket)
    synonyms = _dedup_preserve(q_synonyms, limit=max_per_bucket)

    return ConceptContext(
        code=code,
        uri=uri,
        labels=labels,
        parents=parents,
        children=children,
        grandparents=resolve_names(nbrs["grandparents"]),
        grandchildren=resolve_names(nbrs["grandchildren"]),
        siblings=resolve_names(nbrs["siblings"]),
        synonyms=synonyms,
        definitions=_dedup_preserve(definitions, limit=3),
        retrieved_sources=sources_used,
    )
