from abc import ABC, abstractmethod
import ast
from collections import defaultdict
import csv
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from rdflib import Graph, OWL, RDF, RDFS

from kroma.paths import resolve_project_path


class OntologyLoader(ABC):
    """Abstract base for ontology data loaders."""

    @abstractmethod
    def load(
        self,
    ) -> Tuple[
        Dict[Tuple[str, str], Any],  # source graph
        Dict[Tuple[str, str], Any],  # target graph
        List[Tuple[Tuple[str, str], Tuple[str, str], str]],  # alignments
    ]:
        pass


class CsvAlignmentLoader(OntologyLoader):
    """Loads pairwise alignments from CSV benchmark files."""

    def __init__(
        self,
        csv_paths: List[str | Path],
        dataset: str = "ncit-doid",
        dictionary: Optional[Dict[str, Dict[str, Any]]] = None,
        source_dict_key: Optional[str] = None,
        target_dict_key: Optional[str] = None,
    ):
        self.csv_paths = [resolve_project_path(p) for p in csv_paths]
        self.dataset = dataset
        self.dictionary = dictionary or {}
        self.source_dict_key = source_dict_key
        self.target_dict_key = target_dict_key

    def _populate_dict_nodes_and_edges(
        self,
        graph: Dict[Tuple[str, str], List[Tuple[str, str]]],
        dict_key: Optional[str],
    ) -> None:
        if not dict_key or dict_key not in self.dictionary:
            return
        records = self.dictionary[dict_key]
        code_to_node: Dict[str, Tuple[str, str]] = {k[0]: k for k in graph}
        label_to_code: Dict[str, str] = {}
        for code, rec in records.items():
            uri = rec.get("uri") or code
            node = code_to_node.setdefault(code, (code, uri))
            graph.setdefault(node, [])
            for lbl in rec.get("labels", []):
                label_to_code.setdefault(lbl, code)

        for code, rec in records.items():
            node = code_to_node[code]
            for child in rec.get("children", []):
                child_code = child.split("#")[-1].rstrip("/").split("/")[-1]
                child_code = label_to_code.get(child, child_code)
                if child_code in code_to_node:
                    child_node = code_to_node[child_code]
                    if child_node not in graph[node]:
                        graph[node].append(child_node)
            for parent in rec.get("parents", []):
                parent_code = parent.split("#")[-1].rstrip("/").split("/")[-1]
                parent_code = label_to_code.get(parent, parent_code)
                if parent_code in code_to_node:
                    parent_node = code_to_node[parent_code]
                    if node not in graph[parent_node]:
                        graph[parent_node].append(node)

    def load(
        self,
    ) -> Tuple[
        Dict[Tuple[str, str], Any],
        Dict[Tuple[str, str], Any],
        List[Tuple[Tuple[str, str], Tuple[str, str], str]],
    ]:
        G1: Dict[Tuple[str, str], List[Any]] = defaultdict(list)
        G2: Dict[Tuple[str, str], List[Any]] = defaultdict(list)
        alignments: List[Tuple[Tuple[str, str], Tuple[str, str], str]] = []

        for path in self.csv_paths:
            with Path(path).open(encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                for row in reader:
                    if self.dataset == "ncit-doid" and "src_code" in row:
                        s_lbl, s_uri = row["src_code"].strip(), row["src_ety"].strip()
                        t_lbl, t_uri = row["tgt_code"].strip(), row["tgt_ety"].strip()
                        candidates = ast.literal_eval(row.get("tgt_cands", "[]"))
                        truth = row.get("score", "0").strip()
                        for cand in candidates or [t_uri]:
                            lbl = "1" if (cand == t_uri and truth == "1") else "0"
                            cand_lbl = cand.split("#")[-1].rstrip("/").split("/")[-1] if ("#" in cand or "/" in cand) else cand
                            alignments.append(((s_lbl, s_uri), (cand_lbl, cand), lbl))
                            G2.setdefault((cand_lbl, cand), [])
                    else:
                        s_lbl = row.get("source", "").strip()
                        s_uri = row.get("source_uri", s_lbl).strip()
                        t_lbl = row.get("target", "").strip()
                        t_uri = row.get("target_uri", t_lbl).strip()
                        lbl = row.get("Relation", row.get("relation", "1")).strip()
                        alignments.append(((s_lbl, s_uri), (t_lbl, t_uri), lbl))

                    G1.setdefault((s_lbl, s_uri), [])
                    G2.setdefault((t_lbl, t_uri), [])

        self._populate_dict_nodes_and_edges(G1, self.source_dict_key)
        self._populate_dict_nodes_and_edges(G2, self.target_dict_key)
        return G1, G2, alignments


class OwlOntologyLoader(OntologyLoader):
    """Loads class hierarchy and synonyms from an OWL/RDF file."""

    def __init__(self, owl_path: str | Path):
        self.owl_path = resolve_project_path(owl_path)

    def load(
        self,
    ) -> Tuple[
        Dict[Tuple[str, str], Any],
        Dict[Tuple[str, str], Any],
        List[Tuple[Tuple[str, str], Tuple[str, str], str]],
    ]:
        g = Graph()
        g.parse(str(self.owl_path), format="xml")

        classes = {}
        for s, _, o in g.triples((None, RDF.type, None)):
            if o in (OWL.Class, RDFS.Class):
                classes[s] = _get_uri_name(str(s))

        G1 = defaultdict(set)
        for s, _, o in g.triples((None, RDFS.subClassOf, None)):
            if s in classes and o in classes:
                G1[(classes[o], str(o))].add((classes[s], str(s)))

        synonyms = defaultdict(set)
        for s, _, o in g.triples((None, OWL.equivalentClass, None)):
            if s in classes and o in classes:
                synonyms[classes[s]].add(classes[o])
                synonyms[classes[o]].add(classes[s])

        return G1, synonyms, []


def _get_uri_name(uri: str) -> str:
    if "#" in uri:
        return uri.split("#")[-1]
    return uri.rstrip("/").split("/")[-1].lower()
