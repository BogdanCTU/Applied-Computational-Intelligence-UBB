"""Query strategies for dictionary, SPARQL, ontology, and ConceptNet context.

Copied and adapted from `kroma-main-original/src/kroma/tasks/query_engine.py`
and `kroma-main-original/src/kroma/config/constants.py`
(CC BY 4.0, Copyright (c) 2025 Lam Nguyen, Erika Barcelos, Roger French, and Yinghui Wu).

Adaptations for local reproducibility and Python 3.13 portability:
- Uses `requests` HTTP SPARQL JSON queries when `SPARQLWrapper` is unavailable.
- Adds persistent disk caches (`JSONL`), timeouts, and circuit-breaker handling
  so unavailable public endpoints (e.g., ConceptNet HTTP 502) fail fast and are
  explicitly reported via `RetrievalStatusTracker`.
- Supports local dictionary bucket aliases (`src`, `tgt`, `bio_src`, `bio_tgt`)
  alongside upstream track names (`mouse`, `human`, `ncit`, `doid`, etc.).
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urlparse

import requests

from .query_templates import (
    dbpedia_query_templates,
    doid_query_templates,
    ncit_query_templates,
)

DICT_QUERY_TOP_K = 3
CONCEPTNET_TOP_K = 5
DEFAULT_EMBED_MODEL = "allenai/scibert_scivocab_uncased"

SPARQLEndpoints = {
    "nell": "http://nell-ld.telecom-st-etienne.fr/sparql",
    "dbpedia": "http://dbpedia.org/sparql",
    "ncit": "https://shared.semantics.cancer.gov/sparql",
    "doid": "https://sparql.disease-ontology.org/",
    "snomed": "http://purl.bioontology.org/ontology/SNOMEDCT/",
    "fma": "http://bioportal.bioontology.org/ontologies/FMA_RadLex",
    "wikidata": "https://query.wikidata.org/bigdata/namespace/wdq/sparql?query={SPARQL}",
}

DICT_OPTS = {
    "omim",
    "ordo",
    "matonto",
    "mi2",
    "envo",
    "sweet",
    "mi",
    "emmo",
    "yago",
    "wikidata",
    "mouse",
    "human",
    "ncit",
    "doid",
    "nell",
    "dbpedia",
    "src",
    "tgt",
    "bio_src",
    "bio_tgt",
}

SPARQL_OPTS = {
    "ncit": ncit_query_templates,
    "doid": doid_query_templates,
    "dbpedia": dbpedia_query_templates,
}


@dataclass
class RetrievalStatusTracker:
    """Tracks retrieval source availability, cache hits, and completeness."""

    requested_options: List[str] = field(default_factory=list)
    registered_options: List[str] = field(default_factory=list)
    unregistered_options: List[str] = field(default_factory=list)
    available_sources: Set[str] = field(default_factory=set)
    unavailable_sources: Set[str] = field(default_factory=set)
    cache_hits: Dict[str, int] = field(default_factory=dict)
    live_fetches: Dict[str, int] = field(default_factory=dict)
    failed_fetches: Dict[str, int] = field(default_factory=dict)
    source_errors: Dict[str, str] = field(default_factory=dict)
    enabled: bool = True
    external_enabled: bool = True

    def record_hit(self, source: str) -> None:
        self.available_sources.add(source)
        self.cache_hits[source] = self.cache_hits.get(source, 0) + 1

    def record_live(self, source: str) -> None:
        self.available_sources.add(source)
        self.live_fetches[source] = self.live_fetches.get(source, 0) + 1

    def record_failure(self, source: str, error: str) -> None:
        self.unavailable_sources.add(source)
        self.failed_fetches[source] = self.failed_fetches.get(source, 0) + 1
        self.source_errors.setdefault(source, error)

    @property
    def coverage_status(self) -> str:
        if not self.enabled:
            return "disabled"
        if self.unavailable_sources or self.unregistered_options or (not self.external_enabled):
            return "degraded"
        return "complete"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "enabled": self.enabled,
            "external_enabled": self.external_enabled,
            "coverage_status": self.coverage_status,
            "requested_options": list(self.requested_options),
            "registered_options": list(self.registered_options),
            "unregistered_options": list(self.unregistered_options),
            "available_sources": sorted(self.available_sources),
            "unavailable_sources": sorted(self.unavailable_sources),
            "cache_hits": dict(sorted(self.cache_hits.items())),
            "live_fetches": dict(sorted(self.live_fetches.items())),
            "failed_fetches": dict(sorted(self.failed_fetches.items())),
            "source_errors": dict(sorted(self.source_errors.items())),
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
            cleaned.append(segment)
    return cleaned


def _truncate(parents, children, synonyms, labels, topk):
    return (
        list(dict.fromkeys(parents))[:topk],
        list(dict.fromkeys(children))[:topk],
        list(dict.fromkeys(synonyms))[:topk],
        list(dict.fromkeys(labels))[:topk],
    )


class _JsonlDiskCache:
    """Append-only JSONL disk cache mapping string key -> (parents, children, synonyms, labels)."""

    def __init__(self, path: Optional[Path]) -> None:
        self.path = path
        self._mem: Dict[str, Tuple[List[str], List[str], List[str], List[str]]] = {}
        if self.path and self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    rec = json.loads(line)
                    k = rec.get("key")
                    if k is not None:
                        self._mem[str(k)] = (
                            list(rec.get("parents", [])),
                            list(rec.get("children", [])),
                            list(rec.get("synonyms", [])),
                            list(rec.get("labels", [])),
                        )
                except Exception:
                    continue

    def get(self, key: str) -> Optional[Tuple[List[str], List[str], List[str], List[str]]]:
        return self._mem.get(key)

    def put(self, key: str, value: Tuple[List[str], List[str], List[str], List[str]]) -> None:
        self._mem[key] = value
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            rec = {
                "key": key,
                "parents": value[0],
                "children": value[1],
                "synonyms": value[2],
                "labels": value[3],
            }
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(rec, ensure_ascii=False) + "\n")


class DictionaryStrategy:
    """Read parents, children, synonyms, and labels from a cached dictionary."""

    def fetch(self, code, pcmap, dictionary, topk=DICT_QUERY_TOP_K):
        record = dictionary.get(code, {}) if isinstance(dictionary, dict) else {}
        parents = [urlparse(uri).path.lstrip("/") for uri in _clean_uri_list(record.get("parents", []))]
        children = [urlparse(uri).path.lstrip("/") for uri in _clean_uri_list(record.get("children", []))]
        return _truncate(parents, children, record.get("synonyms", []), record.get("labels", []), topk)


class SparqlStrategy:
    """Read context from a SPARQL endpoint template with local disk caching and HTTP JSON fallback."""

    _NCIT_CODE_RE = re.compile(r"^(?:NCIT[_:])?(C\d+)$", re.IGNORECASE)
    _DOID_CODE_RE = re.compile(r"^DOID[:_](\d+)$", re.IGNORECASE)

    def __init__(
        self,
        endpoint: str,
        templates,
        cache_path: Optional[Path] = None,
        timeout: float = 4.0,
        max_consecutive_failures: int = 2,
        max_total_seconds: float = 15.0,
    ):
        self.endpoint = endpoint
        self.templates = templates
        self.timeout = timeout
        self.max_consecutive_failures = max_consecutive_failures
        self.max_total_seconds = float(max_total_seconds)
        self._consecutive_failures = 0
        self._elapsed_seconds = 0.0
        self._circuit_open = False
        self._last_error = ""
        self._cache = _JsonlDiskCache(cache_path)

    def configure_cache(self, cache_dir: Optional[str | Path]) -> None:
        if cache_dir is not None:
            self._cache = _JsonlDiskCache(Path(cache_dir) / f"sparql_{self.endpoint}.jsonl")

    def reset_circuit(self) -> None:
        self._consecutive_failures = 0
        self._elapsed_seconds = 0.0
        self._circuit_open = False
        self._last_error = ""

    @classmethod
    def _normalize_sparql_code(cls, endpoint: str, raw_code: str) -> Optional[str]:
        code = str(raw_code).strip()
        if not code:
            return None
        if endpoint == "ncit":
            m = cls._NCIT_CODE_RE.match(code)
            return m.group(1).upper() if m else None
        if endpoint == "doid":
            m = cls._DOID_CODE_RE.match(code)
            return m.group(1) if m else None
        if endpoint == "dbpedia":
            lower = code.lower()
            if lower.startswith(("pred:", "concept:", "nell:")):
                return None
            return code.replace("dbo:", "")
        return code

    def _run_template(self, template: str, code: str) -> List[str]:
        q_str = template.replace("<code>", code)
        try:
            from SPARQLWrapper import SPARQLWrapper2  # type: ignore

            sparql = SPARQLWrapper2(SPARQLEndpoints[self.endpoint])
            sparql.setTimeout(int(self.timeout))
            sparql.setQuery(q_str)
            return [binding.value.lower() for binding in sparql.query().bindings]
        except ImportError:
            resp = requests.get(
                SPARQLEndpoints[self.endpoint],
                params={"query": q_str, "format": "json"},
                headers={"Accept": "application/sparql-results+json"},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            bindings = data.get("results", {}).get("bindings", [])
            vals: List[str] = []
            for row in bindings:
                for val_obj in row.values():
                    if isinstance(val_obj, dict) and "value" in val_obj:
                        vals.append(str(val_obj["value"]).lower())
                        break
            return vals

    def fetch(self, code, pcmap, dictionary, topk=DICT_QUERY_TOP_K, tracker: Optional[RetrievalStatusTracker] = None):
        norm_code = self._normalize_sparql_code(self.endpoint, str(code))
        if norm_code is None:
            return [], [], [], []
        cached = self._cache.get(norm_code)
        if cached is not None:
            if tracker:
                tracker.record_hit(f"sparql:{self.endpoint}")
            return cached
        if self._circuit_open:
            if tracker:
                tracker.record_failure(f"sparql:{self.endpoint}", self._last_error or "circuit_open")
            return [], [], [], []
        t0 = time.perf_counter()
        try:
            res = _truncate(
                self._run_template(self.templates.query_parents_template, norm_code),
                self._run_template(self.templates.query_children_template, norm_code),
                self._run_template(self.templates.query_synonyms_template, norm_code),
                self._run_template(self.templates.query_label_template, norm_code),
                topk,
            )
            self._elapsed_seconds += time.perf_counter() - t0
            self._consecutive_failures = 0
            self._cache.put(norm_code, res)
            if tracker:
                tracker.record_live(f"sparql:{self.endpoint}")
            if self.max_total_seconds > 0 and self._elapsed_seconds >= self.max_total_seconds:
                self._circuit_open = True
                self._last_error = f"sparql_budget_exceeded:{self.max_total_seconds:.1f}s"
            return res
        except Exception as exc:
            self._elapsed_seconds += time.perf_counter() - t0
            self._consecutive_failures += 1
            self._last_error = f"{type(exc).__name__}: {str(exc)[:120]}"
            if self._consecutive_failures >= self.max_consecutive_failures or (
                self.max_total_seconds > 0 and self._elapsed_seconds >= self.max_total_seconds
            ):
                self._circuit_open = True
            if tracker:
                tracker.record_failure(f"sparql:{self.endpoint}", self._last_error)
            return [], [], [], []


class OntologyStrategy:
    """Read parents and children from the in-memory ontology maps."""

    def fetch(self, code, pcmap, dictionary, topk=DICT_QUERY_TOP_K):
        parents = list(pcmap.get("parent", {}).get(code, []))
        children = list(pcmap.get("child", {}).get(code, []))
        return parents, children, [], []


class ConceptNetStrategy:
    """Score ConceptNet neighbors with the run's text embedder and cache results."""

    def __init__(
        self,
        cache_path: Optional[Path] = None,
        timeout: float = 5.0,
        max_consecutive_failures: int = 2,
    ):
        self._embedder = None
        self._words = None
        self.timeout = timeout
        self.max_consecutive_failures = max_consecutive_failures
        self._consecutive_failures = 0
        self._circuit_open = False
        self._last_error = ""
        self._cache = _JsonlDiskCache(cache_path)

    def configure_cache(self, cache_dir: Optional[str | Path]) -> None:
        if cache_dir is not None:
            self._cache = _JsonlDiskCache(Path(cache_dir) / "conceptnet.jsonl")

    def reset_circuit(self) -> None:
        self._consecutive_failures = 0
        self._circuit_open = False
        self._last_error = ""

    def bind(self, embedder) -> None:
        self._embedder = embedder

    def _english_words(self):
        if self._words is None:
            import nltk
            from nltk.corpus import words

            try:
                self._words = set(words.words())
            except LookupError:
                nltk.download("words", quiet=True)
                self._words = set(words.words())
        return self._words

    def _model(self):
        if self._embedder is None:
            from .providers import create_embedding_model

            self._embedder = create_embedding_model("huggingface", DEFAULT_EMBED_MODEL)
        return self._embedder

    def fetch(
        self,
        concept,
        pcmap,
        dictionary,
        topk=CONCEPTNET_TOP_K,
        tracker: Optional[RetrievalStatusTracker] = None,
    ):
        key = str(concept).strip().lower()
        cached = self._cache.get(key)
        if cached is not None:
            if tracker:
                tracker.record_hit("conceptnet")
            return cached

        if self._circuit_open:
            if tracker:
                tracker.record_failure("conceptnet", self._last_error or "circuit_open")
            return [], [], [], []

        try:
            words_set = self._english_words()
        except Exception as exc:
            self._last_error = f"nltk_words_unavailable:{type(exc).__name__}"
            self._circuit_open = True
            if tracker:
                tracker.record_failure("conceptnet", self._last_error)
            return [], [], [], []

        if key not in words_set:
            return [], [], [], []

        from sklearn.metrics.pairwise import cosine_similarity

        try:
            resp = requests.get(f"http://api.conceptnet.io/c/en/{key}", timeout=self.timeout)
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            self._consecutive_failures += 1
            self._last_error = f"{type(exc).__name__}: {str(exc)[:120]}"
            if self._consecutive_failures >= self.max_consecutive_failures:
                self._circuit_open = True
            if tracker:
                tracker.record_failure("conceptnet", self._last_error)
            return [], [], [], []

        self._consecutive_failures = 0
        buckets: Dict[str, List[Tuple[str, float]]] = {"parent": [], "child": [], "synonym": []}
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
            buckets[bucket_key].append((term, float(edge.get("weight", 1.0))))

        def top_terms(items):
            scores: Dict[str, float] = {}
            for term, weight in items:
                scores[term] = max(scores.get(term, 0.0), weight)
            ordered = sorted(scores.items(), key=lambda item: -item[1])
            return [term for term, _ in ordered[:topk]]

        res = (
            top_terms(buckets["parent"]),
            top_terms(buckets["child"]),
            top_terms(buckets["synonym"]),
            [key],
        )
        self._cache.put(key, res)
        if tracker:
            tracker.record_live("conceptnet")
        return res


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


def configure_retrieval_caches(
    cache_dir: Optional[str | Path] = None,
    *,
    embedder: Any = None,
    reset_circuits: bool = True,
) -> None:
    """Bind embedder and disk cache directory to external retrieval strategies."""
    if cache_dir is not None:
        _CONCEPTNET.configure_cache(cache_dir)
    if embedder is not None:
        _CONCEPTNET.bind(embedder)
    if reset_circuits:
        _CONCEPTNET.reset_circuit()
    for name in SPARQL_OPTS:
        strat = QUERY_STRATEGIES.get(name)
        if isinstance(strat, SparqlStrategy):
            if cache_dir is not None:
                strat.configure_cache(cache_dir)
            if reset_circuits:
                strat.reset_circuit()


def query(
    concept_code: str,
    pcmap: Dict[str, Any],
    dictionary: Dict[str, Any],
    options: List[str],
    *,
    concept_label: Optional[str] = None,
    allow_external: bool = True,
    tracker: Optional[RetrievalStatusTracker] = None,
) -> Tuple[List[str], List[str], List[str], List[str]]:
    """Merge parents, children, synonyms, and labels from each requested source."""
    parents: List[str] = []
    children: List[str] = []
    synonyms: List[str] = []
    labels: List[str] = []

    if tracker is not None and not tracker.requested_options:
        tracker.requested_options = list(options)
        tracker.external_enabled = allow_external

    for option in options:
        strategy = QUERY_STRATEGIES.get(option)
        if strategy is None:
            # Also handle dynamically passed dictionary buckets not in static DICT_OPTS
            if isinstance(dictionary, dict) and option in dictionary and isinstance(dictionary[option], dict):
                strategy = _DICTIONARY
            else:
                if tracker is not None and option not in tracker.unregistered_options:
                    tracker.unregistered_options.append(option)
                continue

        if tracker is not None and option not in tracker.registered_options:
            tracker.registered_options.append(option)

        is_external = isinstance(strategy, (ConceptNetStrategy, SparqlStrategy))
        if is_external and not allow_external:
            if tracker is not None:
                tracker.unavailable_sources.add(option)
            continue

        lookup_key = concept_code
        if isinstance(strategy, ConceptNetStrategy):
            lookup_key = concept_label or concept_code

        try:
            # Dictionary-first lookup: when local dictionary bucket already has rich metadata
            # for a SPARQL-backed option (ncit/doid/dbpedia), reuse it directly without redundant HTTP SPARQL calls.
            dict_has_metadata = False
            if isinstance(dictionary, dict) and option in dictionary and isinstance(dictionary[option], dict) and strategy is not _DICTIONARY:
                dict_bucket = dictionary.get(option, {})
                dp, dc, dsyn, dlbl = _DICTIONARY.fetch(concept_code, pcmap, dict_bucket)
                parents.extend(dp)
                children.extend(dc)
                synonyms.extend(dsyn)
                labels.extend(dlbl)
                dict_has_metadata = bool(dp or dc or dsyn or dlbl)
                if dict_has_metadata and tracker is not None:
                    tracker.available_sources.add(f"dict:{option}")

            if isinstance(strategy, SparqlStrategy) and dict_has_metadata:
                continue

            if isinstance(strategy, (ConceptNetStrategy, SparqlStrategy)):
                found_parents, found_children, found_synonyms, found_labels = strategy.fetch(
                    lookup_key,
                    pcmap,
                    dictionary,
                    tracker=tracker,
                )
            elif strategy is _DICTIONARY:
                dict_bucket = dictionary.get(option, {}) if isinstance(dictionary, dict) else {}
                found_parents, found_children, found_synonyms, found_labels = strategy.fetch(
                    concept_code,
                    pcmap,
                    dict_bucket,
                )
                if tracker is not None:
                    tracker.available_sources.add(f"dict:{option}")
            else:
                found_parents, found_children, found_synonyms, found_labels = strategy.fetch(
                    concept_code,
                    pcmap,
                    dictionary,
                )
                if tracker is not None:
                    tracker.available_sources.add(option)
        except Exception as exc:
            if tracker is not None:
                tracker.record_failure(option, f"{type(exc).__name__}: {str(exc)[:120]}")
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
