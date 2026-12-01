"""Query strategies for local dictionaries, SPARQL snapshots, ontology maps, and ConceptNet."""

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import requests

from kroma.config.constants import (
    CONCEPTNET_TOP_K,
    DEFAULT_EMBED_MODEL,
    DICT_QUERY_TOP_K,
    SPARQLEndpoints,
)
from kroma.paths import knowledge_dir, models_cache_dir
from kroma.tasks.query_templates import (
    dbpedia_query_templates,
    doid_query_templates,
    ncit_query_templates,
)

DICT_OPTS = {
    "omim", "ordo", "matonto", "mi2", "envo", "sweet", "mi", "emmo",
    "yago", "wikidata", "mouse", "human", "nell", "dbpedia",
    "ncit_dict", "doid_dict", "demo_src", "demo_tgt",
}
SPARQL_OPTS = {
    "ncit": ncit_query_templates,
    "doid": doid_query_templates,
    "dbpedia": dbpedia_query_templates,
}


def _clean_uri_list(uri_list: List[str]) -> List[str]:
    """Extract the final path or fragment segment from each URI."""
    cleaned = []
    for uri in uri_list:
        for part in str(uri).split("|"):
            parsed = urlparse(part)
            segment = parsed.path.rstrip("/").split("/")[-1] if parsed.path else part
            if "#" in segment:
                segment = segment.split("#")[-1]
            if segment:
                cleaned.append(segment)
    return cleaned


def _truncate(parents, children, synonyms, labels, topk):
    return (
        list(dict.fromkeys(parents))[:topk],
        list(dict.fromkeys(children))[:topk],
        list(dict.fromkeys(synonyms))[:topk],
        list(dict.fromkeys(labels))[:topk],
    )


def _is_offline_mode() -> bool:
    return os.environ.get("KROMA_OFFLINE", "1").lower() not in ("0", "false", "no")


def _load_snapshot_map(path: Path) -> Dict[str, Dict[str, List[str]]]:
    data: Dict[str, Dict[str, List[str]]] = {}
    if not path.exists():
        return data
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            key = str(rec.get("concept_code", "")).strip()
            if key:
                data[key] = {
                    "parents": list(rec.get("parents", [])),
                    "children": list(rec.get("children", [])),
                    "synonyms": list(rec.get("synonyms", [])),
                    "labels": list(rec.get("labels", [])),
                }
    return data


class DictionaryStrategy:
    """Read parents, children, synonyms, and labels from a cached dictionary."""

    def fetch(self, code, pcmap, dictionary, topk=DICT_QUERY_TOP_K):
        record = dictionary.get(code) or dictionary.get(str(code).lower()) or {}
        parents = [urlparse(uri).path.lstrip("/") for uri in _clean_uri_list(record.get("parents", []))]
        children = [urlparse(uri).path.lstrip("/") for uri in _clean_uri_list(record.get("children", []))]
        return _truncate(parents, children, record.get("synonyms", []), record.get("labels", []), topk)


class SparqlStrategy:
    """Read context from a local SPARQL snapshot first, or live endpoint when online."""

    def __init__(self, endpoint: str, templates, snapshot_path: Optional[Path] = None):
        self.endpoint = endpoint
        self.templates = templates
        self.snapshot_path = snapshot_path or (knowledge_dir() / f"{endpoint}_sparql.jsonl")
        self._cache: Optional[Dict[str, Dict[str, List[str]]]] = None

    def _snapshot(self) -> Dict[str, Dict[str, List[str]]]:
        if self._cache is None:
            self._cache = _load_snapshot_map(self.snapshot_path)
        return self._cache

    def fetch(self, code, pcmap, dictionary, topk=DICT_QUERY_TOP_K):
        snap = self._snapshot()
        rec = snap.get(code) or snap.get(str(code).lower())
        if rec:
            return _truncate(
                rec.get("parents", []),
                rec.get("children", []),
                rec.get("synonyms", []),
                rec.get("labels", []),
                topk,
            )

        if _is_offline_mode():
            return [], [], [], []

        from SPARQLWrapper import SPARQLWrapper2

        sparql = SPARQLWrapper2(SPARQLEndpoints[self.endpoint])

        def run(template: str) -> List[str]:
            sparql.setQuery(template.replace("<code>", code))
            return [binding.value.lower() for binding in sparql.query().bindings]

        return _truncate(
            run(self.templates.query_parents_template),
            run(self.templates.query_children_template),
            run(self.templates.query_synonyms_template),
            run(self.templates.query_label_template),
            topk,
        )


class OntologyStrategy:
    """Read parents and children from the in-memory ontology maps."""

    def fetch(self, code, pcmap, dictionary, topk=DICT_QUERY_TOP_K):
        parents = list(pcmap.get("parent", {}).get(code, []))
        children = list(pcmap.get("child", {}).get(code, []))
        return parents[:topk], children[:topk], [], []


class ConceptNetStrategy:
    """Score ConceptNet neighbors from local snapshot or live ConceptNet API."""

    def __init__(self, snapshot_path: Optional[Path] = None):
        self._embedder = None
        self._words = None
        self.snapshot_path = snapshot_path or (knowledge_dir() / "conceptnet_snapshot.jsonl")
        self._cache: Optional[Dict[str, Dict[str, List[str]]]] = None

    def bind(self, embedder) -> None:
        self._embedder = embedder

    def _snapshot(self) -> Dict[str, Dict[str, List[str]]]:
        if self._cache is None:
            self._cache = _load_snapshot_map(self.snapshot_path)
        return self._cache

    def _english_words(self):
        if self._words is None:
            import nltk
            from nltk.corpus import words

            nltk_dir = str(models_cache_dir() / "nltk_data")
            if nltk_dir not in nltk.data.path:
                nltk.data.path.insert(0, nltk_dir)
            try:
                self._words = set(words.words())
            except LookupError:
                if _is_offline_mode():
                    self._words = set()
                else:
                    nltk.download("words", download_dir=nltk_dir, quiet=True)
                    self._words = set(words.words())
        return self._words

    def _model(self):
        if self._embedder is None:
            from kroma.inference.factory import create_embedding_model

            self._embedder = create_embedding_model("huggingface", DEFAULT_EMBED_MODEL)
        return self._embedder

    def fetch(self, concept, pcmap, dictionary, topk=CONCEPTNET_TOP_K):
        key = str(concept).strip()
        snap = self._snapshot()
        rec = snap.get(key) or snap.get(key.lower())
        if rec:
            return (
                rec.get("parents", [])[:topk],
                rec.get("children", [])[:topk],
                rec.get("synonyms", [])[:topk],
                rec.get("labels", [key])[:topk],
            )

        if _is_offline_mode():
            return [], [], [], []

        eng_words = self._english_words()
        if eng_words and key.lower() not in eng_words:
            return [], [], [], []

        from sklearn.metrics.pairwise import cosine_similarity

        data = requests.get(f"https://api.conceptnet.io/c/en/{key}", timeout=8).json()
        buckets = {"parent": [], "child": [], "synonym": []}
        embedder = self._model()
        embedding = embedder.encode([key])[0]

        for edge in data.get("edges", []):
            start = edge["start"]["label"].lower()
            end = edge["end"]["label"].lower()
            relation = edge["rel"]["label"].lower()
            if "syn" in relation:
                bucket_key = "synonym"
            elif "classof" in relation or "subclassof" in relation:
                bucket_key = "parent"
            else:
                bucket_key = "child"
            start_score = cosine_similarity([embedder.encode([start])[0]], [embedding])[0][0]
            end_score = cosine_similarity([embedder.encode([end])[0]], [embedding])[0][0]
            term = start if start_score > end_score else end
            buckets[bucket_key].append((term, edge.get("weight", 1.0)))

        def top_terms(items):
            scores = {}
            for term, weight in items:
                scores[term] = max(scores.get(term, 0.0), weight)
            ordered = sorted(scores.items(), key=lambda item: -item[1])
            return [term for term, _ in ordered[:topk]]

        return (
            top_terms(buckets["parent"]),
            top_terms(buckets["child"]),
            top_terms(buckets["synonym"]),
            [key],
        )


QUERY_STRATEGIES: Dict[str, Any] = {}
_DICTIONARY = DictionaryStrategy()
_ONTOLOGY = OntologyStrategy()
_CONCEPTNET = ConceptNetStrategy()

for _name in DICT_OPTS:
    QUERY_STRATEGIES[_name] = _DICTIONARY
for _name, _templates in SPARQL_OPTS.items():
    QUERY_STRATEGIES[_name] = SparqlStrategy(_name, _templates)
QUERY_STRATEGIES["ontology"] = _ONTOLOGY
QUERY_STRATEGIES["conceptnet"] = _CONCEPTNET


def register_query_strategy(name: str, strategy) -> None:
    """Register a named context source used by query()."""
    QUERY_STRATEGIES[name] = strategy


def bind_conceptnet_embedder(embedder) -> None:
    """Share an already-loaded SciBERT embedder with ConceptNetStrategy."""
    _CONCEPTNET.bind(embedder)


def query(
    concept_code: str,
    pcmap: Dict[str, set],
    dictionary: Dict[str, Any],
    options: List[str],
) -> Tuple[List[str], List[str], List[str], List[str]]:
    """Merge parents, children, synonyms, and labels from each requested source."""
    parents, children, synonyms, labels = [], [], [], []
    for option in options:
        strategy = QUERY_STRATEGIES.get(option)
        if strategy is None:
            continue
        try:
            found_parents, found_children, found_synonyms, found_labels = strategy.fetch(
                concept_code,
                pcmap,
                dictionary.get(option, {}) if option in DICT_OPTS else dictionary,
            )
        except Exception:
            continue
        parents.extend(found_parents)
        children.extend(found_children)
        synonyms.extend(found_synonyms)
        labels.extend(found_labels)
    return (
        [*dict.fromkeys(parents)],
        [*dict.fromkeys(children)],
        [*dict.fromkeys(synonyms)],
        [*dict.fromkeys(labels)],
    )
