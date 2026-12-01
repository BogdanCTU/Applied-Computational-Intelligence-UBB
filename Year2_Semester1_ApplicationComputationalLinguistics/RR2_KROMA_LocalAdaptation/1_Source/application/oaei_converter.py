"""Official OAEI ontology and alignment converter with SHA-256 dataset manifests."""

from __future__ import annotations

import ast
import csv
import hashlib
import json
import random
import re
import xml.etree.ElementTree as ET
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from rdflib import Graph, Literal, OWL, RDF, RDFS, URIRef


# Annotation properties commonly used across OAEI Anatomy, Bio-ML, Biodiv, MSE, and CommonKG
_SYNONYM_PREDICATES = {
    "http://www.geneontology.org/formats/oboInOwl#hasExactSynonym",
    "http://www.geneontology.org/formats/oboInOwl#hasRelatedSynonym",
    "http://www.geneontology.org/formats/oboInOwl#hasNarrowSynonym",
    "http://www.geneontology.org/formats/oboInOwl#hasBroadSynonym",
    "http://www.w3.org/2004/02/skos/core#altLabel",
    "http://ncicb.nci.nih.gov/xml/owl/EVS/Thesaurus.owl#P90",
    "http://ontology.dumontierlab.com/synonym",
}

_LABEL_PREDICATES = {
    str(RDFS.label),
    "http://www.w3.org/2004/02/skos/core#prefLabel",
    "http://ncicb.nci.nih.gov/xml/owl/EVS/Thesaurus.owl#P108",
}

_DEFINITION_PREDICATES = {
    "http://purl.obolibrary.org/obo/IAO_0000115",
    "http://www.geneontology.org/formats/oboInOwl#hasDefinition",
    "http://www.w3.org/2004/02/skos/core#definition",
    "http://ncicb.nci.nih.gov/xml/owl/EVS/Thesaurus.owl#P97",
    str(RDFS.comment),
}

_EQUIVALENCE_RELATIONS = {
    "=",
    "==",
    "http://knowledgeweb.semanticweb.org/heterogeneity/alignment#equivalence",
    "http://www.w3.org/2002/07/owl#equivalentclass",
}


def file_sha256(path: str | Path) -> str:
    """Compute hex SHA-256 checksum of a file."""
    h = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def uri_to_code(uri: str) -> str:
    """Extract canonical concept code/local identifier from a class URI."""
    clean = uri.strip()
    if "#" in clean:
        frag = clean.rsplit("#", 1)[-1]
        if frag:
            return frag
    trimmed = clean.rstrip("/")
    if "/" in trimmed:
        seg = trimmed.rsplit("/", 1)[-1]
        if seg:
            return seg
    return clean


def _dedupe_preserve(items: Iterable[str]) -> List[str]:
    seen: Set[str] = set()
    out: List[str] = []
    for item in items:
        val = item.strip()
        if val and val not in seen:
            seen.add(val)
            out.append(val)
    return out


def _tokens(text: str) -> Set[str]:
    parts = re.split(r"[^a-z0-9]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", text).lower())
    return {p for p in parts if p and len(p) > 1}


@dataclass
class ParsedOntology:
    """Parsed class concepts, metadata, and subClassOf hierarchy from an official OWL/RDF file."""

    class_uris: Set[str]
    edges: List[Tuple[str, str]]  # (parent_uri, child_uri)
    labels: Dict[str, List[str]]
    synonyms: Dict[str, List[str]]
    definitions: Dict[str, List[str]]
    triple_count: int


def parse_owl_ontology(
    owl_path: str | Path,
    extra_seed_uris: Optional[Set[str]] = None,
) -> ParsedOntology:
    """Parse classes, `rdfs:subClassOf` edges, labels, synonyms, and definitions from OWL/RDF."""
    path = Path(owl_path)
    g = Graph()
    g.parse(str(path), format="xml")

    class_nodes: Set[Any] = {
        s
        for s, _, o in g.triples((None, RDF.type, None))
        if isinstance(s, URIRef) and o in (OWL.Class, RDFS.Class)
    }
    class_uris: Set[str] = {str(s) for s in class_nodes}
    if extra_seed_uris:
        for u in extra_seed_uris:
            if (URIRef(u), None, None) in g or (None, None, URIRef(u)) in g:
                class_uris.add(u)

    def _deref_text(obj: Any) -> Optional[str]:
        if isinstance(obj, Literal):
            txt = str(obj).strip()
            return txt or None
        # OAEI Anatomy (mouse.owl/human.owl) stores synonyms & definitions on blank/genid nodes via rdfs:label
        for _, _, lbl_obj in g.triples((obj, RDFS.label, None)):
            if isinstance(lbl_obj, Literal):
                txt = str(lbl_obj).strip()
                if txt:
                    return txt
        return None

    labels: Dict[str, List[str]] = defaultdict(list)
    synonyms: Dict[str, List[str]] = defaultdict(list)
    definitions: Dict[str, List[str]] = defaultdict(list)
    edges_set: Set[Tuple[str, str]] = set()

    for uri in sorted(class_uris):
        node = URIRef(uri)
        for _, pred, obj in g.triples((node, None, None)):
            p_str = str(pred)
            if p_str in _LABEL_PREDICATES:
                if isinstance(obj, Literal):
                    val = str(obj).strip()
                    if val:
                        labels[uri].append(val)
            elif p_str in _SYNONYM_PREDICATES:
                val = _deref_text(obj)
                if val:
                    synonyms[uri].append(val)
            elif p_str in _DEFINITION_PREDICATES:
                val = _deref_text(obj)
                if val:
                    definitions[uri].append(val)
            elif pred == RDFS.subClassOf and isinstance(obj, URIRef):
                parent_uri = str(obj)
                if parent_uri in class_uris and parent_uri != uri:
                    edges_set.add((parent_uri, uri))

    for uri in class_uris:
        if not labels[uri]:
            labels[uri] = [uri_to_code(uri)]
        else:
            labels[uri] = _dedupe_preserve(labels[uri])
        synonyms[uri] = _dedupe_preserve(synonyms[uri])
        definitions[uri] = _dedupe_preserve(definitions[uri])

    return ParsedOntology(
        class_uris=class_uris,
        edges=sorted(edges_set),
        labels=dict(labels),
        synonyms=dict(synonyms),
        definitions=dict(definitions),
        triple_count=len(g),
    )


def parse_alignment_rdf(rdf_path: str | Path) -> Tuple[List[Tuple[str, str]], Dict[str, int]]:
    """Parse an OAEI Alignment API RDF/XML file and return unique equivalence URI pairs."""
    tree = ET.parse(rdf_path)
    root = tree.getroot()
    raw_cells = 0
    non_equiv = 0
    duplicates = 0
    seen: Set[Tuple[str, str]] = set()
    pairs: List[Tuple[str, str]] = []

    rdf_res_attr = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}resource"
    for elem in root.iter():
        if not elem.tag.endswith("Cell"):
            continue
        raw_cells += 1
        e1 = e2 = rel = ""
        for ch in elem:
            if ch.tag.endswith("entity1"):
                e1 = (ch.attrib.get(rdf_res_attr, "") or (ch.text or "")).strip()
            elif ch.tag.endswith("entity2"):
                e2 = (ch.attrib.get(rdf_res_attr, "") or (ch.text or "")).strip()
            elif ch.tag.endswith("relation"):
                rel = (ch.text or "").strip()
        if not e1 or not e2:
            continue
        if rel and rel.lower() not in _EQUIVALENCE_RELATIONS:
            non_equiv += 1
            continue
        pair = (e1, e2)
        if pair in seen:
            duplicates += 1
            continue
        seen.add(pair)
        pairs.append(pair)

    stats = {
        "raw_cells": raw_cells,
        "unique_equivalence_pairs": len(pairs),
        "duplicate_cells_removed": duplicates,
        "non_equivalence_cells_skipped": non_equiv,
    }
    return pairs, stats


def parse_bioml_tsv(tsv_path: str | Path) -> List[Tuple[str, str, int]]:
    """Parse OAEI Bio-ML equivalence TSV (`SrcEntity`, `TgtEntity`, `Score`)."""
    out: List[Tuple[str, str, int]] = []
    seen: Set[Tuple[str, str]] = set()
    with Path(tsv_path).open("r", encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        for row in reader:
            s_uri = row["SrcEntity"].strip()
            t_uri = row["TgtEntity"].strip()
            rel = 1 if float(row.get("Score", "1.0")) > 0.5 else 0
            if (s_uri, t_uri) not in seen:
                seen.add((s_uri, t_uri))
                out.append((s_uri, t_uri, rel))
    return out


def parse_bioml_cands_tsv(cands_path: str | Path) -> List[Tuple[str, str, List[str]]]:
    """Parse Bio-ML `test.cands.tsv` (`SrcEntity`, `TgtEntity`, `TgtCandidates`)."""
    out: List[Tuple[str, str, List[str]]] = []
    with Path(cands_path).open("r", encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        for row in reader:
            s_uri = row["SrcEntity"].strip()
            t_uri = row["TgtEntity"].strip()
            raw_cands = row["TgtCandidates"].strip()
            cands = list(ast.literal_eval(raw_cands)) if raw_cands else []
            out.append((s_uri, t_uri, cands))
    return out


def _two_hop_scope(
    seed_uris: Set[str],
    edges: Sequence[Tuple[str, str]],
    max_hops: int = 2,
) -> Set[str]:
    adj: Dict[str, Set[str]] = defaultdict(set)
    for p, c in edges:
        adj[p].add(c)
        adj[c].add(p)
    visited = set(seed_uris)
    q = deque((u, 0) for u in seed_uris)
    while q:
        node, depth = q.popleft()
        if depth >= max_hops:
            continue
        for nbr in adj.get(node, ()):
            if nbr not in visited:
                visited.add(nbr)
                q.append((nbr, depth + 1))
    return visited


def _disambiguate_codes(uris: Sequence[str]) -> Dict[str, str]:
    """Map every URI to a unique code string without collisions."""
    raw = {u: uri_to_code(u) for u in uris}
    counts: Dict[str, int] = defaultdict(int)
    for code in raw.values():
        counts[code] += 1
    out: Dict[str, str] = {}
    used: Set[str] = set()
    for u in sorted(uris):
        base = raw[u]
        if counts[base] == 1 and base not in used:
            out[u] = base
            used.add(base)
        else:
            digest = hashlib.md5(u.encode("utf-8")).hexdigest()[:6]
            cand = f"{base}__{digest}"
            out[u] = cand
            used.add(cand)
    return out


def _select_hard_negatives(
    selected_positives: Sequence[Tuple[str, str]],
    all_positive_pairs: Set[Tuple[str, str]],
    target_uris: Sequence[str],
    src_ont: ParsedOntology,
    tgt_ont: ParsedOntology,
    negatives_per_pos: int = 4,
    seed: int = 42,
) -> List[Tuple[str, str, int]]:
    """Build deterministic hard negatives using lexical token similarity over valid targets."""
    rng = random.Random(seed)
    tgt_list = sorted(set(target_uris))
    tgt_tok_map = {
        tu: _tokens(" ".join(tgt_ont.labels.get(tu, [uri_to_code(tu)]) + tgt_ont.synonyms.get(tu, [])))
        for tu in tgt_list
    }

    rows: List[Tuple[str, str, int]] = []
    seen_pairs: Set[Tuple[str, str]] = set()
    for su, tu in selected_positives:
        rows.append((su, tu, 1))
        seen_pairs.add((su, tu))

        s_toks = _tokens(" ".join(src_ont.labels.get(su, [uri_to_code(su)]) + src_ont.synonyms.get(su, [])))
        scored: List[Tuple[float, str]] = []
        for cand_t in tgt_list:
            if (su, cand_t) in all_positive_pairs or (su, cand_t) in seen_pairs:
                continue
            t_toks = tgt_tok_map[cand_t]
            inter = len(s_toks & t_toks)
            union = len(s_toks | t_toks) or 1
            jacc = inter / union
            scored.append((jacc, cand_t))
        scored.sort(key=lambda x: (-x[0], x[1]))

        picked = 0
        # Take top lexically similar candidates plus 1 random fallback if needed
        top_band = scored[: max(negatives_per_pos * 2, negatives_per_pos)]
        if top_band:
            for _, cand_t in top_band[:negatives_per_pos]:
                if (su, cand_t) not in seen_pairs:
                    rows.append((su, cand_t, 0))
                    seen_pairs.add((su, cand_t))
                    picked += 1
        if picked < negatives_per_pos and len(scored) > picked:
            rem = [c for _, c in scored[picked:]]
            rng.shuffle(rem)
            for cand_t in rem[: negatives_per_pos - picked]:
                rows.append((su, cand_t, 0))
                seen_pairs.add((su, cand_t))
    return rows


def build_kroma_track_dataset(
    *,
    track_name: str,
    oaei_track: str,
    source_urls: Dict[str, str],
    raw_source_owl: str | Path,
    raw_target_owl: str | Path,
    raw_reference_path: str | Path,
    reference_format: str,  # "rdf" or "bioml_tsv"
    raw_archive_paths: Sequence[str | Path] = (),
    bioml_test_tsv: Optional[str | Path] = None,
    bioml_test_cands_tsv: Optional[str | Path] = None,
    max_positives: int = 50,
    negatives_per_pos: int = 4,
    scope_two_hop_large: bool = True,
    large_threshold: int = 2000,
    seed: int = 42,
    dataset_root: str | Path = "2_Dataset/OAEI",
    dict_root: str | Path = "2_Dataset/dictionaries",
    notes: str = "",
) -> Dict[str, Any]:
    """Convert one official OAEI benchmark into KROMA CSVs, JSONL dictionaries, and manifest."""
    out_dir = Path(dataset_root) / track_name
    out_dict_dir = Path(dict_root) / track_name
    out_dir.mkdir(parents=True, exist_ok=True)
    out_dict_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load complete official reference alignment
    if reference_format == "rdf":
        ref_pairs, ref_stats = parse_alignment_rdf(raw_reference_path)
    elif reference_format == "bioml_tsv":
        all_rows = parse_bioml_tsv(raw_reference_path)
        ref_pairs = [(s, t) for s, t, r in all_rows if r == 1]
        ref_stats = {
            "raw_cells": len(all_rows),
            "unique_equivalence_pairs": len(ref_pairs),
            "duplicate_cells_removed": 0,
            "non_equivalence_cells_skipped": sum(1 for _, _, r in all_rows if r != 1),
        }
    else:
        raise ValueError(f"Unsupported reference_format: {reference_format}")

    all_pos_set: Set[Tuple[str, str]] = set(ref_pairs)
    ref_src_uris = {s for s, _ in ref_pairs}
    ref_tgt_uris = {t for _, t in ref_pairs}

    # 2. Parse ontologies cleanly
    src_ont = parse_owl_ontology(raw_source_owl)
    tgt_ont = parse_owl_ontology(raw_target_owl)

    unresolved_src = sorted(ref_src_uris - src_ont.class_uris)
    unresolved_tgt = sorted(ref_tgt_uris - tgt_ont.class_uris)

    # Record fallback URI labels only if an official alignment references an external/typo URI
    for u in unresolved_src:
        src_ont.labels.setdefault(u, [uri_to_code(u)])
        src_ont.synonyms.setdefault(u, [])
        src_ont.definitions.setdefault(u, [])
    for u in unresolved_tgt:
        tgt_ont.labels.setdefault(u, [uri_to_code(u)])
        tgt_ont.synonyms.setdefault(u, [])
        tgt_ont.definitions.setdefault(u, [])

    # 3. Select benchmark pairs deterministically
    rng = random.Random(seed)
    if reference_format == "bioml_tsv" and bioml_test_tsv and bioml_test_cands_tsv:
        test_rows = [p for p in parse_bioml_tsv(bioml_test_tsv) if p[2] == 1]
        cands_map = {(s, t): cands for s, t, cands in parse_bioml_cands_tsv(bioml_test_cands_tsv)}
        eligible = sorted([(s, t) for s, t, _ in test_rows if (s, t) in cands_map])
        chosen_pos = sorted(rng.sample(eligible, min(max_positives, len(eligible))))
        bench_uri_rows: List[Tuple[str, str, int]] = []
        seen_b: Set[Tuple[str, str]] = set()
        for su, tu in chosen_pos:
            bench_uri_rows.append((su, tu, 1))
            seen_b.add((su, tu))
            neg_cands = [
                c
                for c in cands_map[(su, tu)]
                if c != tu and (su, c) not in all_pos_set and (su, c) not in seen_b
            ]
            # Guarantee target concepts are resolved in tgt_ont
            neg_cands = [c for c in neg_cands if c in tgt_ont.class_uris]
            for nc in neg_cands[:negatives_per_pos]:
                bench_uri_rows.append((su, nc, 0))
                seen_b.add((su, nc))
        benchmark_origin = f"Bio-ML official test.tsv + test.cands.tsv (n_pos={len(chosen_pos)}, hard_neg_per_pos={negatives_per_pos})"
    else:
        eligible = sorted([(s, t) for s, t in ref_pairs if s in src_ont.class_uris and t in tgt_ont.class_uris])
        chosen_pos = sorted(rng.sample(eligible, min(max_positives, len(eligible))))
        bench_uri_rows = _select_hard_negatives(
            chosen_pos,
            all_pos_set,
            sorted(tgt_ont.class_uris),
            src_ont,
            tgt_ont,
            negatives_per_pos=negatives_per_pos,
            seed=seed,
        )
        benchmark_origin = f"Stratified deterministic sample from official alignment (n_pos={len(chosen_pos)}, lexical_hard_neg_per_pos={negatives_per_pos})"

    bench_src_uris = {s for s, _, _ in bench_uri_rows}
    bench_tgt_uris = {t for _, t, _ in bench_uri_rows}

    # 4. Scope ontology exports cleanly (2-hop around benchmark entities for large graphs)
    if scope_two_hop_large and (len(src_ont.class_uris) > large_threshold or len(tgt_ont.class_uris) > large_threshold):
        active_src_uris = _two_hop_scope(bench_src_uris, src_ont.edges, max_hops=2)
        active_tgt_uris = _two_hop_scope(bench_tgt_uris, tgt_ont.edges, max_hops=2)
        scoping_mode = "two_hop_benchmark_neighborhood"
    else:
        active_src_uris = set(src_ont.class_uris) | bench_src_uris
        active_tgt_uris = set(tgt_ont.class_uris) | bench_tgt_uris
        scoping_mode = "full_ontology"

    src_codes = _disambiguate_codes(sorted(active_src_uris | ref_src_uris))
    tgt_codes = _disambiguate_codes(sorted(active_tgt_uris | ref_tgt_uris))

    # 5. Write reference_alignments.csv (complete official positives)
    ref_csv = out_dir / "reference_alignments.csv"
    with ref_csv.open("w", newline="", encoding="utf-8") as h:
        w = csv.writer(h)
        w.writerow(["source", "source_uri", "target", "target_uri", "Relation"])
        for su, tu in sorted(ref_pairs):
            w.writerow([src_codes[su], su, tgt_codes[tu], tu, 1])

    # 6. Write benchmark_pairs.csv (KROMA Generic CsvAlignmentLoader compatible)
    bench_csv = out_dir / "benchmark_pairs.csv"
    with bench_csv.open("w", newline="", encoding="utf-8") as h:
        w = csv.writer(h)
        w.writerow(["source", "source_uri", "target", "target_uri", "Relation"])
        for su, tu, rel in bench_uri_rows:
            w.writerow([src_codes[su], su, tgt_codes[tu], tu, rel])

    # 7. Write source_ontology.csv and target_ontology.csv (`parent_code,parent_uri,child_code,child_uri`)
    src_edges_scoped = [(p, c) for p, c in src_ont.edges if p in active_src_uris and c in active_src_uris]
    tgt_edges_scoped = [(p, c) for p, c in tgt_ont.edges if p in active_tgt_uris and c in active_tgt_uris]

    src_ont_csv = out_dir / "source_ontology.csv"
    with src_ont_csv.open("w", newline="", encoding="utf-8") as h:
        w = csv.writer(h)
        w.writerow(["parent_code", "parent_uri", "child_code", "child_uri"])
        for pu, cu in src_edges_scoped:
            w.writerow([src_codes[pu], pu, src_codes[cu], cu])

    tgt_ont_csv = out_dir / "target_ontology.csv"
    with tgt_ont_csv.open("w", newline="", encoding="utf-8") as h:
        w = csv.writer(h)
        w.writerow(["parent_code", "parent_uri", "child_code", "child_uri"])
        for pu, cu in tgt_edges_scoped:
            w.writerow([tgt_codes[pu], pu, tgt_codes[cu], cu])

    # 8. Write KROMA JSONL dictionaries derived strictly from official OWL files
    src_parents_map: Dict[str, List[str]] = defaultdict(list)
    src_children_map: Dict[str, List[str]] = defaultdict(list)
    for pu, cu in src_edges_scoped:
        src_children_map[pu].append(src_ont.labels[cu][0])
        src_parents_map[cu].append(src_ont.labels[pu][0])

    tgt_parents_map: Dict[str, List[str]] = defaultdict(list)
    tgt_children_map: Dict[str, List[str]] = defaultdict(list)
    for pu, cu in tgt_edges_scoped:
        tgt_children_map[pu].append(tgt_ont.labels[cu][0])
        tgt_parents_map[cu].append(tgt_ont.labels[pu][0])

    src_dict_path = out_dict_dir / "source_dict.jsonl"
    with src_dict_path.open("w", encoding="utf-8") as h:
        for u in sorted(active_src_uris):
            entry = {
                "concept_code": src_codes[u],
                "uri": u,
                "labels": src_ont.labels.get(u, [uri_to_code(u)]),
                "parents": _dedupe_preserve(src_parents_map.get(u, [])),
                "children": _dedupe_preserve(src_children_map.get(u, [])),
                "synonyms": src_ont.synonyms.get(u, []),
                "definitions": src_ont.definitions.get(u, []),
            }
            h.write(json.dumps(entry, ensure_ascii=False) + "\n")

    tgt_dict_path = out_dict_dir / "target_dict.jsonl"
    with tgt_dict_path.open("w", encoding="utf-8") as h:
        for u in sorted(active_tgt_uris):
            entry = {
                "concept_code": tgt_codes[u],
                "uri": u,
                "labels": tgt_ont.labels.get(u, [uri_to_code(u)]),
                "parents": _dedupe_preserve(tgt_parents_map.get(u, [])),
                "children": _dedupe_preserve(tgt_children_map.get(u, [])),
                "synonyms": tgt_ont.synonyms.get(u, []),
                "definitions": tgt_ont.definitions.get(u, []),
            }
            h.write(json.dumps(entry, ensure_ascii=False) + "\n")

    # 9. Build SHA-256 dataset_manifest.json
    raw_paths = [Path(raw_source_owl), Path(raw_target_owl), Path(raw_reference_path)]
    for extra in list(raw_archive_paths) + [bioml_test_tsv, bioml_test_cands_tsv]:
        if extra:
            raw_paths.append(Path(extra))

    raw_files_meta = []
    seen_raw: Set[str] = set()
    for rp in raw_paths:
        rp_str = str(rp)
        if rp_str in seen_raw or not rp.exists():
            continue
        seen_raw.add(rp_str)
        raw_files_meta.append(
            {"path": rp_str, "size_bytes": rp.stat().st_size, "sha256": file_sha256(rp)}
        )

    processed_paths = [
        ref_csv,
        bench_csv,
        src_ont_csv,
        tgt_ont_csv,
        src_dict_path,
        tgt_dict_path,
    ]
    processed_files_meta = [
        {"path": str(pp), "size_bytes": pp.stat().st_size, "sha256": file_sha256(pp)}
        for pp in processed_paths
    ]

    pos_in_bench = sum(1 for _, _, r in bench_uri_rows if r == 1)
    neg_in_bench = sum(1 for _, _, r in bench_uri_rows if r == 0)

    manifest = {
        "track_name": track_name,
        "oaei_track": oaei_track,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_urls": source_urls,
        "reference_format": reference_format,
        "benchmark_origin": benchmark_origin,
        "scoping_mode": scoping_mode,
        "seed": seed,
        "full_ontology_stats": {
            "source_classes": len(src_ont.class_uris),
            "target_classes": len(tgt_ont.class_uris),
            "source_subclass_edges": len(src_ont.edges),
            "target_subclass_edges": len(tgt_ont.edges),
            "source_triples": src_ont.triple_count,
            "target_triples": tgt_ont.triple_count,
        },
        "scoped_export_stats": {
            "source_classes_exported": len(active_src_uris),
            "target_classes_exported": len(active_tgt_uris),
            "source_edges_exported": len(src_edges_scoped),
            "target_edges_exported": len(tgt_edges_scoped),
        },
        "reference_alignment_stats": {
            **ref_stats,
            "unresolved_source_uris_count": len(unresolved_src),
            "unresolved_target_uris_count": len(unresolved_tgt),
            "unresolved_source_uris": unresolved_src[:20],
            "unresolved_target_uris": unresolved_tgt[:20],
        },
        "benchmark_pairs_stats": {
            "total_pairs": len(bench_uri_rows),
            "positives": pos_in_bench,
            "negatives": neg_in_bench,
            "unique_pairs": len({(s, t) for s, t, _ in bench_uri_rows}),
        },
        "raw_files": raw_files_meta,
        "processed_files": processed_files_meta,
        "notes": notes,
    }

    manifest_path = out_dir / "dataset_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def _load_pre_exported_ontology(
    ont_csv: Path,
    dict_jsonl: Path,
) -> Tuple[Set[str], List[Tuple[str, str]], Dict[str, str], Dict[str, Dict[str, Any]]]:
    """Load an already-exported full-ontology CSV + JSONL dictionary keyed by concept_code."""
    records: Dict[str, Dict[str, Any]] = {}
    code_to_uri: Dict[str, str] = {}
    with dict_jsonl.open("r", encoding="utf-8") as h:
        for line in h:
            if not line.strip():
                continue
            rec = json.loads(line)
            code = str(rec["concept_code"])
            uri = str(rec.get("uri", code))
            records[code] = rec
            code_to_uri[code] = uri

    edges: List[Tuple[str, str]] = []
    if ont_csv.exists():
        with ont_csv.open("r", encoding="utf-8") as h:
            for row in csv.DictReader(h):
                p = row["parent_code"].strip()
                c = row["child_code"].strip()
                pu = row.get("parent_uri", p).strip()
                cu = row.get("child_uri", c).strip()
                code_to_uri.setdefault(p, pu)
                code_to_uri.setdefault(c, cu)
                edges.append((p, c))
    return set(records.keys()), edges, code_to_uri, records


def build_kroma_original_1000_benchmark(
    *,
    track_name: str,
    oaei_track: str,
    source_urls: Dict[str, str],
    raw_source_owl: Optional[str | Path] = None,
    raw_target_owl: Optional[str | Path] = None,
    raw_reference_path: Optional[str | Path] = None,
    reference_format: str = "rdf",
    preexported_dir: Optional[str | Path] = None,
    preexported_dict_dir: Optional[str | Path] = None,
    n_matched_sources: int = 20,
    n_unmatched_sources: int = 20,
    candidates_per_source: int = 25,
    demo_pool_target_size: int = 40,
    seed: int = 42,
    dataset_root: str | Path = "2_Dataset/OAEI_KROMA",
    dict_root: str | Path = "2_Dataset/dictionaries_kroma",
    embedding_cache_dir: str | Path = "3_Temporal/kroma_restored/cache/embeddings",
    embedder: Any = None,
    notes: str = "",
) -> Dict[str, Any]:
    """Build full-ontology KROMA dataset and 1,000-pair benchmark per Paper §6.1.

    Paper §6.1 protocol:
    - Full ontology graphs (no 2-hop benchmark truncation).
    - 20 randomly sampled matched source concepts × 25 candidates (1 GT + 24 top cosine-similar unmatched targets).
    - 20 randomly sampled unmatched source concepts × 25 top cosine-similar targets.
    - Separates a strictly disjoint `demonstration_pool.csv` from remaining reference pairs.
    """
    import numpy as np
    from ..adapters.embeddings.cache import CachedEmbeddingModel
    from ..core.providers import create_embedding_model

    out_dir = Path(dataset_root) / track_name
    out_dict_dir = Path(dict_root) / track_name
    out_dir.mkdir(parents=True, exist_ok=True)
    out_dict_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load full source & target ontologies + full reference positives
    if preexported_dir and preexported_dict_dir:
        p_dir = Path(preexported_dir)
        d_dir = Path(preexported_dict_dir)
        src_codes_set, src_edges, src_code_to_uri, src_records = _load_pre_exported_ontology(
            p_dir / "source_ontology.csv", d_dir / "source_dict.jsonl"
        )
        tgt_codes_set, tgt_edges, tgt_code_to_uri, tgt_records = _load_pre_exported_ontology(
            p_dir / "target_ontology.csv", d_dir / "target_dict.jsonl"
        )
        ref_pairs_codes: List[Tuple[str, str]] = []
        seen_ref: Set[Tuple[str, str]] = set()
        with (p_dir / "reference_alignments.csv").open("r", encoding="utf-8") as h:
            for row in csv.DictReader(h):
                sc = row["source"].strip()
                tc = row["target"].strip()
                su = row.get("source_uri", sc).strip()
                tu = row.get("target_uri", tc).strip()
                src_code_to_uri.setdefault(sc, su)
                tgt_code_to_uri.setdefault(tc, tu)
                if (sc, tc) not in seen_ref:
                    seen_ref.add((sc, tc))
                    ref_pairs_codes.append((sc, tc))
        ref_stats = {
            "raw_cells": len(ref_pairs_codes),
            "unique_equivalence_pairs": len(ref_pairs_codes),
            "duplicate_cells_removed": 0,
            "non_equivalence_cells_skipped": 0,
        }
        src_labels = {c: (src_records[c].get("labels") or [c])[0] for c in src_codes_set}
        tgt_labels = {c: (tgt_records[c].get("labels") or [c])[0] for c in tgt_codes_set}
        full_src_classes = len(src_codes_set)
        full_tgt_classes = len(tgt_codes_set)
        src_triples = 0
        tgt_triples = 0
        raw_files_meta: List[Dict[str, Any]] = []
        prior_man = p_dir / "dataset_manifest.json"
        if prior_man.exists():
            try:
                pm = json.loads(prior_man.read_text(encoding="utf-8"))
                raw_files_meta = pm.get("raw_files", [])
                src_triples = pm.get("full_ontology_stats", {}).get("source_triples", 0)
                tgt_triples = pm.get("full_ontology_stats", {}).get("target_triples", 0)
            except Exception:
                pass
    else:
        assert raw_source_owl and raw_target_owl and raw_reference_path
        if reference_format == "rdf":
            ref_uri_pairs, ref_stats = parse_alignment_rdf(raw_reference_path)
        elif reference_format == "bioml_tsv":
            all_rows = parse_bioml_tsv(raw_reference_path)
            ref_uri_pairs = [(s, t) for s, t, r in all_rows if r == 1]
            ref_stats = {
                "raw_cells": len(all_rows),
                "unique_equivalence_pairs": len(ref_uri_pairs),
                "duplicate_cells_removed": 0,
                "non_equivalence_cells_skipped": sum(1 for _, _, r in all_rows if r != 1),
            }
        else:
            raise ValueError(f"Unsupported reference_format: {reference_format}")

        src_ont = parse_owl_ontology(raw_source_owl)
        tgt_ont = parse_owl_ontology(raw_target_owl)
        ref_src_uris = {s for s, _ in ref_uri_pairs}
        ref_tgt_uris = {t for _, t in ref_uri_pairs}

        for u in sorted(ref_src_uris - src_ont.class_uris):
            src_ont.labels.setdefault(u, [uri_to_code(u)])
            src_ont.synonyms.setdefault(u, [])
            src_ont.definitions.setdefault(u, [])
        for u in sorted(ref_tgt_uris - tgt_ont.class_uris):
            tgt_ont.labels.setdefault(u, [uri_to_code(u)])
            tgt_ont.synonyms.setdefault(u, [])
            tgt_ont.definitions.setdefault(u, [])

        all_src_uris = sorted(src_ont.class_uris | ref_src_uris)
        all_tgt_uris = sorted(tgt_ont.class_uris | ref_tgt_uris)
        src_uri_to_code = _disambiguate_codes(all_src_uris)
        tgt_uri_to_code = _disambiguate_codes(all_tgt_uris)
        src_code_to_uri = {c: u for u, c in src_uri_to_code.items()}
        tgt_code_to_uri = {c: u for u, c in tgt_uri_to_code.items()}

        src_codes_set = set(src_uri_to_code[u] for u in src_ont.class_uris)
        tgt_codes_set = set(tgt_uri_to_code[u] for u in tgt_ont.class_uris)
        src_edges = [(src_uri_to_code[pu], src_uri_to_code[cu]) for pu, cu in src_ont.edges]
        tgt_edges = [(tgt_uri_to_code[pu], tgt_uri_to_code[cu]) for pu, cu in tgt_ont.edges]

        src_p_map: Dict[str, List[str]] = defaultdict(list)
        src_c_map: Dict[str, List[str]] = defaultdict(list)
        for pu, cu in src_ont.edges:
            src_c_map[pu].append(src_ont.labels[cu][0])
            src_p_map[cu].append(src_ont.labels[pu][0])
        tgt_p_map: Dict[str, List[str]] = defaultdict(list)
        tgt_c_map: Dict[str, List[str]] = defaultdict(list)
        for pu, cu in tgt_ont.edges:
            tgt_c_map[pu].append(tgt_ont.labels[cu][0])
            tgt_p_map[cu].append(tgt_ont.labels[pu][0])

        src_records = {}
        for u in all_src_uris:
            c = src_uri_to_code[u]
            src_records[c] = {
                "concept_code": c,
                "uri": u,
                "labels": src_ont.labels.get(u, [uri_to_code(u)]),
                "parents": _dedupe_preserve(src_p_map.get(u, [])),
                "children": _dedupe_preserve(src_c_map.get(u, [])),
                "synonyms": src_ont.synonyms.get(u, []),
                "definitions": src_ont.definitions.get(u, []),
            }
        tgt_records = {}
        for u in all_tgt_uris:
            c = tgt_uri_to_code[u]
            tgt_records[c] = {
                "concept_code": c,
                "uri": u,
                "labels": tgt_ont.labels.get(u, [uri_to_code(u)]),
                "parents": _dedupe_preserve(tgt_p_map.get(u, [])),
                "children": _dedupe_preserve(tgt_c_map.get(u, [])),
                "synonyms": tgt_ont.synonyms.get(u, []),
                "definitions": tgt_ont.definitions.get(u, []),
            }
        ref_pairs_codes = [(src_uri_to_code[su], tgt_uri_to_code[tu]) for su, tu in sorted(ref_uri_pairs)]
        src_labels = {c: (src_records[c]["labels"] or [c])[0] for c in src_records}
        tgt_labels = {c: (tgt_records[c]["labels"] or [c])[0] for c in tgt_records}
        full_src_classes = len(src_ont.class_uris)
        full_tgt_classes = len(tgt_ont.class_uris)
        src_triples = src_ont.triple_count
        tgt_triples = tgt_ont.triple_count
        raw_files_meta = [
            {"path": str(rp), "size_bytes": Path(rp).stat().st_size, "sha256": file_sha256(rp)}
            for rp in (raw_source_owl, raw_target_owl, raw_reference_path)
            if rp and Path(rp).exists()
        ]

    # 2. Compute SciBERT primary-label embeddings for full-ontology cosine candidate ranking
    if embedder is None:
        raw_emb = create_embedding_model("huggingface", "allenai/scibert_scivocab_uncased")
        embedder = CachedEmbeddingModel(
            raw_emb,
            model_name="huggingface__allenai/scibert_scivocab_uncased",
            cache_dir=embedding_cache_dir,
            metadata={"text_input_mode": "upstream_label"},
        )

    ordered_src = sorted(src_records.keys())
    ordered_tgt = sorted(tgt_records.keys())
    src_vecs = np.asarray(embedder.encode([src_labels[c] for c in ordered_src]), dtype=np.float32)
    tgt_vecs = np.asarray(embedder.encode([tgt_labels[c] for c in ordered_tgt]), dtype=np.float32)
    src_norms = np.linalg.norm(src_vecs, axis=1, keepdims=True)
    tgt_norms = np.linalg.norm(tgt_vecs, axis=1, keepdims=True)
    src_unit = src_vecs / np.where(src_norms == 0, 1.0, src_norms)
    tgt_unit = tgt_vecs / np.where(tgt_norms == 0, 1.0, tgt_norms)
    src_idx_map = {c: i for i, c in enumerate(ordered_src)}

    # 3. Sample 20 matched + 20 unmatched source concepts × 25 candidates (Paper §6.1)
    rng = random.Random(seed)
    all_pos_set = set(ref_pairs_codes)
    ref_by_src: Dict[str, List[str]] = defaultdict(list)
    for sc, tc in ref_pairs_codes:
        if sc in src_records and tc in tgt_records:
            ref_by_src[sc].append(tc)

    matched_src_pool = sorted(ref_by_src.keys())
    unmatched_src_pool = sorted(c for c in src_codes_set if c not in ref_by_src)

    rng.shuffle(matched_src_pool)
    rng.shuffle(unmatched_src_pool)

    actual_unmatched = unmatched_src_pool[:n_unmatched_sources]
    unmatched_shortfall = max(0, n_unmatched_sources - len(actual_unmatched))
    target_matched_count = min(len(matched_src_pool), n_matched_sources + unmatched_shortfall)
    actual_matched = matched_src_pool[:target_matched_count]

    bench_rows: List[Tuple[str, str, int]] = []
    seen_bench: Set[Tuple[str, str]] = set()

    def _top_unmatched_targets(sc: str, count: int, exclude_targets: Set[str]) -> List[str]:
        s_vec = src_unit[src_idx_map[sc]]
        sims = tgt_unit @ s_vec
        ranked_idxs = np.argsort(-sims)
        picked: List[str] = []
        for idx in ranked_idxs:
            tc = ordered_tgt[int(idx)]
            if tc in exclude_targets or (sc, tc) in all_pos_set or (sc, tc) in seen_bench:
                continue
            picked.append(tc)
            if len(picked) >= count:
                break
        return picked

    for sc in actual_matched:
        gt_targets = sorted(ref_by_src[sc])
        chosen_gt = gt_targets[0]
        bench_rows.append((sc, chosen_gt, 1))
        seen_bench.add((sc, chosen_gt))
        negs = _top_unmatched_targets(sc, candidates_per_source - 1, exclude_targets={chosen_gt})
        for nt in negs:
            bench_rows.append((sc, nt, 0))
            seen_bench.add((sc, nt))

    for sc in actual_unmatched:
        negs = _top_unmatched_targets(sc, candidates_per_source, exclude_targets=set())
        for nt in negs:
            bench_rows.append((sc, nt, 0))
            seen_bench.add((sc, nt))

    rng.shuffle(bench_rows)

    # 4. Build strictly disjoint demonstration_pool.csv from non-benchmark pairs
    bench_src_used = {s for s, _, _ in bench_rows}
    bench_tgt_used = {t for _, t, _ in bench_rows}
    remaining_pos_entity_disjoint = [
        (sc, tc) for sc, tc in ref_pairs_codes if sc not in bench_src_used and tc not in bench_tgt_used
    ]
    remaining_pos_pair_disjoint = [
        (sc, tc) for sc, tc in ref_pairs_codes if (sc, tc) not in seen_bench
    ]
    demo_pos_pool = remaining_pos_entity_disjoint or remaining_pos_pair_disjoint
    rng_demo = random.Random(seed + 101)
    demo_pos_sorted = sorted(set(demo_pos_pool))
    rng_demo.shuffle(demo_pos_sorted)
    n_demo_pos = min(len(demo_pos_sorted), max(5, demo_pool_target_size // 2))
    demo_rows: List[Tuple[str, str, int]] = []
    seen_demo: Set[Tuple[str, str]] = set()
    for sc, tc in demo_pos_sorted[:n_demo_pos]:
        demo_rows.append((sc, tc, 1))
        seen_demo.add((sc, tc))
        # Pick 1 cosine-ranked negative not in benchmark or positives
        s_vec = src_unit[src_idx_map[sc]]
        sims = tgt_unit @ s_vec
        for idx in np.argsort(-sims):
            nt = ordered_tgt[int(idx)]
            if (sc, nt) not in all_pos_set and (sc, nt) not in seen_bench and (sc, nt) not in seen_demo:
                if remaining_pos_entity_disjoint and nt in bench_tgt_used:
                    continue
                demo_rows.append((sc, nt, 0))
                seen_demo.add((sc, nt))
                break

    # 5. Write full ontologies, reference alignments, 1000-pair benchmark, demo pool, and dicts
    ref_csv = out_dir / "reference_alignments.csv"
    with ref_csv.open("w", newline="", encoding="utf-8") as h:
        w = csv.writer(h)
        w.writerow(["source", "source_uri", "target", "target_uri", "Relation"])
        for sc, tc in sorted(ref_pairs_codes):
            w.writerow([sc, src_code_to_uri.get(sc, sc), tc, tgt_code_to_uri.get(tc, tc), 1])

    bench_csv = out_dir / "benchmark_pairs_1000.csv"
    with bench_csv.open("w", newline="", encoding="utf-8") as h:
        w = csv.writer(h)
        w.writerow(["source", "source_uri", "target", "target_uri", "Relation"])
        for sc, tc, rel in bench_rows:
            w.writerow([sc, src_code_to_uri.get(sc, sc), tc, tgt_code_to_uri.get(tc, tc), rel])

    demo_csv = out_dir / "demonstration_pool.csv"
    with demo_csv.open("w", newline="", encoding="utf-8") as h:
        w = csv.writer(h)
        w.writerow(["source", "source_label", "source_uri", "target", "target_label", "target_uri", "Relation"])
        for sc, tc, rel in demo_rows:
            w.writerow(
                [
                    sc,
                    src_labels.get(sc, sc),
                    src_code_to_uri.get(sc, sc),
                    tc,
                    tgt_labels.get(tc, tc),
                    tgt_code_to_uri.get(tc, tc),
                    rel,
                ]
            )

    src_ont_csv = out_dir / "source_ontology.csv"
    with src_ont_csv.open("w", newline="", encoding="utf-8") as h:
        w = csv.writer(h)
        w.writerow(["parent_code", "parent_uri", "child_code", "child_uri"])
        for pc, cc in sorted(set(src_edges)):
            w.writerow([pc, src_code_to_uri.get(pc, pc), cc, src_code_to_uri.get(cc, cc)])

    tgt_ont_csv = out_dir / "target_ontology.csv"
    with tgt_ont_csv.open("w", newline="", encoding="utf-8") as h:
        w = csv.writer(h)
        w.writerow(["parent_code", "parent_uri", "child_code", "child_uri"])
        for pc, cc in sorted(set(tgt_edges)):
            w.writerow([pc, tgt_code_to_uri.get(pc, pc), cc, tgt_code_to_uri.get(cc, cc)])

    src_dict_path = out_dict_dir / "source_dict.jsonl"
    with src_dict_path.open("w", encoding="utf-8") as h:
        for c in ordered_src:
            h.write(json.dumps(src_records[c], ensure_ascii=False) + "\n")

    tgt_dict_path = out_dict_dir / "target_dict.jsonl"
    with tgt_dict_path.open("w", encoding="utf-8") as h:
        for c in ordered_tgt:
            h.write(json.dumps(tgt_records[c], ensure_ascii=False) + "\n")

    processed_paths = [ref_csv, bench_csv, demo_csv, src_ont_csv, tgt_ont_csv, src_dict_path, tgt_dict_path]
    processed_meta = [
        {"path": str(pp), "size_bytes": pp.stat().st_size, "sha256": file_sha256(pp)}
        for pp in processed_paths
    ]

    pos_cnt = sum(1 for _, _, r in bench_rows if r == 1)
    neg_cnt = sum(1 for _, _, r in bench_rows if r == 0)
    shortfall_note = (
        f" Only {len(actual_unmatched)} unmatched source classes exist in full ontology; "
        f"supplemented with {unmatched_shortfall} additional matched sources to reach {len(bench_rows)} pairs."
        if unmatched_shortfall > 0
        else ""
    )

    manifest = {
        "track_name": track_name,
        "oaei_track": oaei_track,
        "benchmark_protocol": "kroma_original_1000",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_urls": source_urls,
        "reference_format": reference_format,
        "scoping_mode": "full_ontology",
        "seed": seed,
        "full_ontology_stats": {
            "source_classes": full_src_classes,
            "target_classes": full_tgt_classes,
            "source_subclass_edges": len(set(src_edges)),
            "target_subclass_edges": len(set(tgt_edges)),
            "source_triples": src_triples,
            "target_triples": tgt_triples,
        },
        "reference_alignment_stats": ref_stats,
        "benchmark_pairs_stats": {
            "total_pairs": len(bench_rows),
            "positives": pos_cnt,
            "negatives": neg_cnt,
            "unique_pairs": len(seen_bench),
            "matched_sources_sampled": len(actual_matched),
            "unmatched_sources_sampled": len(actual_unmatched),
            "unmatched_source_shortfall": unmatched_shortfall,
            "candidates_per_source": candidates_per_source,
        },
        "demonstration_pool_stats": {
            "total_pairs": len(demo_rows),
            "positives": sum(1 for _, _, r in demo_rows if r == 1),
            "negatives": sum(1 for _, _, r in demo_rows if r == 0),
            "pair_overlap_with_benchmark": len(seen_demo & seen_bench),
            "entity_disjoint_positives": len(remaining_pos_entity_disjoint) > 0,
        },
        "raw_files": raw_files_meta,
        "processed_files": processed_meta,
        "notes": (notes + shortfall_note).strip(),
    }
    manifest_path = out_dir / "dataset_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest
