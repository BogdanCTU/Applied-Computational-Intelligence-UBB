#!/usr/bin/env python3
"""Provision local models, OAEI datasets, dictionaries, and knowledge snapshots.

Runs during explicit provisioning (requires internet access). After provisioning,
KROMA Local executes fully offline against 2_Database/ and 4_TemporalCache/.
"""

import argparse
import csv
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import random
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile

import requests

# Ensure 1_SourceCode is importable regardless of CWD
PROJECT_ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = PROJECT_ROOT / "1_SourceCode"
if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))

from kroma.config.constants import DEFAULT_EMBED_MODEL, RANDOM_SEED, SPARQLEndpoints
from kroma.paths import (
    datasets_dir,
    dictionaries_dir,
    knowledge_dir,
    models_cache_dir,
    ontologies_dir,
)
from kroma.provenance import sha256_file

HTTP_TIMEOUT = 60
HEADERS = {"User-Agent": "KROMA-Local-Provisioner/0.1"}


def _download_bytes(url: str, dest: Path | None = None, timeout: int = HTTP_TIMEOUT) -> bytes:
    resp = requests.get(url, headers=HEADERS, timeout=timeout, allow_redirects=True)
    resp.raise_for_status()
    data = resp.content
    if dest is not None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    return data


def _local_name(uri: str) -> str:
    uri = uri.strip()
    if "#" in uri:
        return uri.split("#")[-1]
    return uri.rstrip("/").split("/")[-1]


def _humanize_code(code: str) -> str:
    text = code.replace("_", " ").replace("-", " ")
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    return text.strip()


def _parse_alignment_rdf(xml_bytes: bytes) -> list[tuple[str, str]]:
    """Parse standard OAEI Alignment API XML/RDF Cell pairs."""
    root = ET.fromstring(xml_bytes)
    pairs: list[tuple[str, str]] = []
    seen = set()
    for elem in root.iter():
        tag = elem.tag.split("}")[-1]
        if tag != "Cell":
            continue
        e1 = e2 = rel = None
        for child in elem:
            ctag = child.tag.split("}")[-1]
            if ctag == "entity1":
                e1 = child.attrib.get("{http://www.w3.org/1999/02/22-rdf-syntax-ns#}resource") or (child.text or "").strip()
            elif ctag == "entity2":
                e2 = child.attrib.get("{http://www.w3.org/1999/02/22-rdf-syntax-ns#}resource") or (child.text or "").strip()
            elif ctag == "relation":
                rel = (child.text or "").strip()
        if e1 and e2 and (rel in (None, "=", "http://knowledgeweb.semanticweb.org/heterogeneity/alignment#Equivalence")):
            if (e1, e2) not in seen:
                seen.add((e1, e2))
                pairs.append((e1, e2))
    return pairs


def _is_valid_class_node(node) -> bool:
    from rdflib import OWL, URIRef

    if not isinstance(node, URIRef):
        return False
    s_str = str(node)
    if "genid" in s_str or s_str.startswith("_:"):
        return False
    if node in (OWL.Thing, OWL.Nothing, OWL.Class):
        return False
    if "oboInOwl#" in s_str or "www.w3.org/2002/07/owl#" in s_str or "www.w3.org/2000/01/rdf-schema#" in s_str:
        return False
    return True


def _clean_text_label(raw: str) -> str:
    return re.sub(r"\s+", " ", raw.replace("_", " ")).strip()


def _parse_owl_dictionary(owl_path: Path) -> dict[str, dict]:
    """Extract real URIRef classes, readable labels, synonyms, and parent/child labels from an OWL/RDF file."""
    from rdflib import BNode, Graph, Literal, OWL, RDF, RDFS
    from rdflib.namespace import Namespace, SKOS

    g = Graph()
    g.parse(str(owl_path))

    OBOINOWL = Namespace("http://www.geneontology.org/formats/oboInOwl#")
    syn_preds = [
        OBOINOWL.hasExactSynonym,
        OBOINOWL.hasRelatedSynonym,
        OBOINOWL.hasNarrowSynonym,
        OBOINOWL.hasBroadSynonym,
        SKOS.altLabel,
    ]

    classes: dict[str, dict] = {}
    uri_to_code: dict[str, str] = {}
    raw_parents: dict[str, list[str]] = {}
    raw_children: dict[str, list[str]] = {}

    def ensure(node) -> str | None:
        if not _is_valid_class_node(node):
            return None
        uri_str = str(node)
        code = uri_to_code.get(uri_str) or _local_name(uri_str)
        uri_to_code[uri_str] = code
        classes.setdefault(
            code,
            {
                "concept_code": code,
                "uri": uri_str,
                "labels": [],
                "synonyms": [],
                "parents": [],
                "children": [],
            },
        )
        return code

    for s, _, o in g.triples((None, RDF.type, None)):
        if o in (OWL.Class, RDFS.Class):
            ensure(s)

    for s, _, o in g.triples((None, RDFS.label, None)):
        code = ensure(s)
        if not code:
            continue
        val = _clean_text_label(str(o))
        if val and val not in classes[code]["labels"]:
            classes[code]["labels"].append(val)

    for s, _, o in g.triples((None, SKOS.prefLabel, None)):
        code = ensure(s)
        if not code:
            continue
        val = _clean_text_label(str(o))
        if val and val not in classes[code]["labels"]:
            classes[code]["labels"].append(val)

    for pred in syn_preds:
        for s, _, o in g.triples((None, pred, None)):
            code = ensure(s)
            if not code:
                continue
            val = ""
            if isinstance(o, Literal):
                val = _clean_text_label(str(o))
            elif isinstance(o, BNode):
                lbl = g.value(o, RDFS.label)
                if lbl is not None:
                    val = _clean_text_label(str(lbl))
            if val and val not in classes[code]["synonyms"]:
                classes[code]["synonyms"].append(val)

    for s, _, o in g.triples((None, OWL.equivalentClass, None)):
        c_code = ensure(s)
        e_code = ensure(o)
        if c_code and e_code and c_code != e_code:
            raw_parents.setdefault(c_code, [])
            if e_code not in classes[c_code]["synonyms"]:
                classes[c_code]["synonyms"].append(e_code)

    for s, _, o in g.triples((None, RDFS.subClassOf, None)):
        c_code = ensure(s)
        p_code = ensure(o)
        if c_code and p_code and p_code != c_code:
            raw_parents.setdefault(c_code, []).append(p_code)
            raw_children.setdefault(p_code, []).append(c_code)

    for code, rec in classes.items():
        if not rec["labels"]:
            rec["labels"].append(_humanize_code(code))

    # Populate readable parent/child labels (preserving clean text for clean_terms())
    for code, rec in classes.items():
        for p_code in raw_parents.get(code, []):
            p_lbl = classes[p_code]["labels"][0] if p_code in classes else _humanize_code(p_code)
            if p_lbl not in rec["parents"]:
                rec["parents"].append(p_lbl)
        for ch_code in raw_children.get(code, []):
            ch_lbl = classes[ch_code]["labels"][0] if ch_code in classes else _humanize_code(ch_code)
            if ch_lbl not in rec["children"]:
                rec["children"].append(ch_lbl)
        # Resolve equivalentClass code synonyms to readable labels too
        resolved_syns = []
        for syn in rec["synonyms"]:
            resolved_syns.append(classes[syn]["labels"][0] if syn in classes else syn)
        rec["synonyms"] = list(dict.fromkeys(resolved_syns))

    return classes


def _write_dict_jsonl(records: dict[str, dict], dest: Path) -> int:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("w", encoding="utf-8") as handle:
        for code in sorted(records):
            handle.write(json.dumps(records[code], ensure_ascii=False) + "\n")
    return len(records)


def _token_overlap_score(a: str, b: str) -> float:
    ta = set(re.findall(r"[a-z0-9]+", a.lower()))
    tb = set(re.findall(r"[a-z0-9]+", b.lower()))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def _build_pair_splits(
    pos_pairs: list[tuple[str, str]],
    src_dict: dict[str, dict],
    tgt_dict: dict[str, dict],
    out_dir: Path,
    eval_filename: str = "small.csv",
    max_eval_pos: int = 500,
    demo_pos_count: int = 8,
) -> dict:
    """Create balanced evaluation CSV and independent held-out demo_pool.csv."""
    rng = random.Random(RANDOM_SEED)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Filter to valid non-empty pairs
    clean_pos = [(s, t) for s, t in pos_pairs if s and t]
    rng.shuffle(clean_pos)

    demo_n = min(demo_pos_count, max(1, len(clean_pos) // 5)) if len(clean_pos) > 4 else 1
    demo_pos = clean_pos[:demo_n]
    eval_pos = clean_pos[demo_n : demo_n + max_eval_pos]

    pos_set = {( _local_name(s), _local_name(t) ) for s, t in clean_pos}
    tgt_codes = list(tgt_dict.keys()) or [_local_name(t) for _, t in clean_pos]
    tgt_uri_map = {code: rec.get("uri", code) for code, rec in tgt_dict.items()}
    for _, t_uri in clean_pos:
        tgt_uri_map.setdefault(_local_name(t_uri), t_uri)

    def label_of(code: str, d: dict) -> str:
        rec = d.get(code)
        if rec and rec.get("labels"):
            return rec["labels"][0]
        return _humanize_code(code)

    def pick_hard_negative(s_code: str) -> tuple[str, str]:
        s_lbl = label_of(s_code, src_dict)
        sample_pool = rng.sample(tgt_codes, min(len(tgt_codes), 80))
        scored = []
        for t_code in sample_pool:
            if (s_code, t_code) in pos_set:
                continue
            scored.append((_token_overlap_score(s_lbl, label_of(t_code, tgt_dict)), t_code))
        if scored:
            scored.sort(key=lambda x: -x[0])
            chosen = scored[0][1]
            return chosen, tgt_uri_map.get(chosen, chosen)
        for t_code in tgt_codes:
            if (s_code, t_code) not in pos_set:
                return t_code, tgt_uri_map.get(t_code, t_code)
        return tgt_codes[0], tgt_uri_map.get(tgt_codes[0], tgt_codes[0])

    def build_rows(pos_list):
        rows = []
        for s_uri, t_uri in pos_list:
            s_code = _local_name(s_uri)
            t_code = _local_name(t_uri)
            rows.append((s_code, s_uri, t_code, t_uri, "1"))
            neg_code, neg_uri = pick_hard_negative(s_code)
            rows.append((s_code, s_uri, neg_code, neg_uri, "0"))
        rng.shuffle(rows)
        return rows

    eval_rows = build_rows(eval_pos)
    demo_rows = build_rows(demo_pos)

    def write_csv(path: Path, rows):
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["source", "source_uri", "target", "target_uri", "relation"])
            writer.writerows(rows)

    write_csv(out_dir / eval_filename, eval_rows)
    write_csv(out_dir / "demo_pool.csv", demo_rows)
    return {
        "total_reference_positives": len(clean_pos),
        "eval_pairs": len(eval_rows),
        "demo_pool_pairs": len(demo_rows),
        "eval_csv": str(out_dir / eval_filename),
        "demo_csv": str(out_dir / "demo_pool.csv"),
    }


def provision_models() -> dict:
    from huggingface_hub import snapshot_download
    import nltk

    scibert_dir = models_cache_dir() / "scibert"
    if not (scibert_dir / "config.json").exists():
        print(f"Downloading {DEFAULT_EMBED_MODEL} to {scibert_dir}...")
        snapshot_download(
            repo_id=DEFAULT_EMBED_MODEL,
            local_dir=str(scibert_dir),
            ignore_patterns=["*.msgpack", "*.h5", "*.ot"],
        )
    else:
        print(f"SciBERT already cached at {scibert_dir}")

    nltk_dir = models_cache_dir() / "nltk_data"
    nltk_dir.mkdir(parents=True, exist_ok=True)
    if not (nltk_dir / "corpora" / "words").exists():
        print(f"Downloading NLTK 'words' corpus to {nltk_dir}...")
        nltk.download("words", download_dir=str(nltk_dir), quiet=True)
    else:
        print(f"NLTK 'words' already cached at {nltk_dir}")

    return {
        "scibert_dir": str(scibert_dir),
        "scibert_config_sha256": sha256_file(scibert_dir / "config.json"),
        "nltk_dir": str(nltk_dir),
    }


def provision_demo_small() -> dict:
    """Create a deterministic demonstration ontology-matching dataset (distinct from OAEI)."""
    demo_dir = datasets_dir() / "demo_small"
    demo_dir.mkdir(parents=True, exist_ok=True)

    src_concepts = [
        ("cardiac_muscle", "http://demo.local/src#cardiac_muscle", ["cardiac muscle"], ["heart muscle", "myocardium"], ["muscle_tissue"], ["myocyte"]),
        ("cerebrum", "http://demo.local/src#cerebrum", ["cerebrum"], ["telencephalon"], ["brain"], ["cerebral_cortex"]),
        ("hepatic_duct", "http://demo.local/src#hepatic_duct", ["hepatic duct"], ["liver bile duct"], ["biliary_tract"], []),
        ("renal_cortex", "http://demo.local/src#renal_cortex", ["renal cortex"], ["kidney cortex"], ["kidney"], ["nephron"]),
        ("pulmonary_vein", "http://demo.local/src#pulmonary_vein", ["pulmonary vein"], ["lung vein"], ["blood_vessel"], []),
        ("femur", "http://demo.local/src#femur", ["femur"], ["thigh bone"], ["long_bone"], []),
        ("alveolus", "http://demo.local/src#alveolus", ["pulmonary alveolus"], ["lung air sac"], ["respiratory_system"], []),
        ("cornea", "http://demo.local/src#cornea", ["cornea"], ["ocular anterior tunic"], ["eye"], []),
        ("pancreas", "http://demo.local/src#pancreas", ["pancreas"], ["pancreatic gland"], ["digestive_organ"], ["islet_of_langerhans"]),
        ("trachea", "http://demo.local/src#trachea", ["trachea"], ["windpipe"], ["airway"], ["bronchus"]),
        ("erythrocyte", "http://demo.local/src#erythrocyte", ["erythrocyte"], ["red blood cell"], ["blood_cell"], []),
        ("osteoblast", "http://demo.local/src#osteoblast", ["osteoblast"], ["bone forming cell"], ["bone_cell"], []),
        ("myocyte", "http://demo.local/src#myocyte", ["myocyte"], ["muscle fiber"], ["cardiac_muscle"], []),
        ("nephron", "http://demo.local/src#nephron", ["nephron"], ["renal functional unit"], ["renal_cortex"], []),
        ("bronchus", "http://demo.local/src#bronchus", ["bronchus"], ["bronchial tube"], ["trachea"], []),
    ]
    tgt_concepts = [
        ("myocardium", "http://demo.local/tgt#myocardium", ["myocardium"], ["heart muscle tissue"], ["muscular_layer"], ["cardiomyocyte"]),
        ("telencephalon", "http://demo.local/tgt#telencephalon", ["telencephalon"], ["cerebrum"], ["encephalon"], ["neocortex"]),
        ("common_hepatic_duct", "http://demo.local/tgt#common_hepatic_duct", ["hepatic bile duct"], ["liver duct"], ["biliary_system"], []),
        ("kidney_cortex", "http://demo.local/tgt#kidney_cortex", ["kidney cortex"], ["outer renal region"], ["renal_organ"], ["renal_tubule"]),
        ("lung_vein", "http://demo.local/tgt#lung_vein", ["pulmonary venous vessel"], ["lung vein"], ["vascular_structure"], []),
        ("thigh_bone", "http://demo.local/tgt#thigh_bone", ["thigh bone"], ["femoral bone"], ["skeletal_bone"], []),
        ("lung_alveolus", "http://demo.local/tgt#lung_alveolus", ["lung alveolus"], ["pulmonary air sac"], ["pulmonary_parenchyma"], []),
        ("eye_cornea", "http://demo.local/tgt#eye_cornea", ["corneal layer"], ["cornea"], ["ocular_segment"], []),
        ("pancreatic_organ", "http://demo.local/tgt#pancreatic_organ", ["pancreas"], ["pancreatic organ"], ["endocrine_exocrine_gland"], []),
        ("windpipe", "http://demo.local/tgt#windpipe", ["trachea"], ["windpipe"], ["respiratory_tract"], []),
        ("red_blood_cell", "http://demo.local/tgt#red_blood_cell", ["red blood cell"], ["erythrocyte"], ["hematopoietic_cell"], []),
        ("bone_forming_cell", "http://demo.local/tgt#bone_forming_cell", ["osteoblast"], ["bone-forming cell"], ["osseous_cell"], []),
        ("pulmonary_artery", "http://demo.local/tgt#pulmonary_artery", ["pulmonary artery"], ["lung artery"], ["vascular_structure"], []),
        ("renal_medulla", "http://demo.local/tgt#renal_medulla", ["renal medulla"], ["inner kidney region"], ["renal_organ"], []),
        ("cerebellum", "http://demo.local/tgt#cerebellum", ["cerebellum"], ["hindbrain structure"], ["encephalon"], []),
        ("skeletal_muscle", "http://demo.local/tgt#skeletal_muscle", ["skeletal muscle"], ["striated voluntary muscle"], ["muscular_layer"], []),
    ]

    src_dict = {
        c: {"concept_code": c, "uri": u, "labels": l, "synonyms": s, "parents": p, "children": ch}
        for c, u, l, s, p, ch in src_concepts
    }
    tgt_dict = {
        c: {"concept_code": c, "uri": u, "labels": l, "synonyms": s, "parents": p, "children": ch}
        for c, u, l, s, p, ch in tgt_concepts
    }
    _write_dict_jsonl(src_dict, dictionaries_dir() / "demo_src_dict.jsonl")
    _write_dict_jsonl(tgt_dict, dictionaries_dir() / "demo_tgt_dict.jsonl")

    # 10 held-out independent demonstrations (5 pos, 5 neg)
    demo_rows = [
        ("alveolus", "http://demo.local/src#alveolus", "lung_alveolus", "http://demo.local/tgt#lung_alveolus", "1"),
        ("cornea", "http://demo.local/src#cornea", "eye_cornea", "http://demo.local/tgt#eye_cornea", "1"),
        ("pancreas", "http://demo.local/src#pancreas", "pancreatic_organ", "http://demo.local/tgt#pancreatic_organ", "1"),
        ("trachea", "http://demo.local/src#trachea", "windpipe", "http://demo.local/tgt#windpipe", "1"),
        ("erythrocyte", "http://demo.local/src#erythrocyte", "red_blood_cell", "http://demo.local/tgt#red_blood_cell", "1"),
        ("alveolus", "http://demo.local/src#alveolus", "cerebellum", "http://demo.local/tgt#cerebellum", "0"),
        ("cornea", "http://demo.local/src#cornea", "thigh_bone", "http://demo.local/tgt#thigh_bone", "0"),
        ("pancreas", "http://demo.local/src#pancreas", "pulmonary_artery", "http://demo.local/tgt#pulmonary_artery", "0"),
        ("trachea", "http://demo.local/src#trachea", "renal_medulla", "http://demo.local/tgt#renal_medulla", "0"),
        ("erythrocyte", "http://demo.local/src#erythrocyte", "skeletal_muscle", "http://demo.local/tgt#skeletal_muscle", "0"),
    ]
    # 12 evaluation pairs (6 pos, 6 near-miss hard negatives)
    eval_rows = [
        ("cardiac_muscle", "http://demo.local/src#cardiac_muscle", "myocardium", "http://demo.local/tgt#myocardium", "1"),
        ("cardiac_muscle", "http://demo.local/src#cardiac_muscle", "skeletal_muscle", "http://demo.local/tgt#skeletal_muscle", "0"),
        ("cerebrum", "http://demo.local/src#cerebrum", "telencephalon", "http://demo.local/tgt#telencephalon", "1"),
        ("cerebrum", "http://demo.local/src#cerebrum", "cerebellum", "http://demo.local/tgt#cerebellum", "0"),
        ("hepatic_duct", "http://demo.local/src#hepatic_duct", "common_hepatic_duct", "http://demo.local/tgt#common_hepatic_duct", "1"),
        ("hepatic_duct", "http://demo.local/src#hepatic_duct", "renal_medulla", "http://demo.local/tgt#renal_medulla", "0"),
        ("renal_cortex", "http://demo.local/src#renal_cortex", "kidney_cortex", "http://demo.local/tgt#kidney_cortex", "1"),
        ("renal_cortex", "http://demo.local/src#renal_cortex", "renal_medulla", "http://demo.local/tgt#renal_medulla", "0"),
        ("pulmonary_vein", "http://demo.local/src#pulmonary_vein", "lung_vein", "http://demo.local/tgt#lung_vein", "1"),
        ("pulmonary_vein", "http://demo.local/src#pulmonary_vein", "pulmonary_artery", "http://demo.local/tgt#pulmonary_artery", "0"),
        ("femur", "http://demo.local/src#femur", "thigh_bone", "http://demo.local/tgt#thigh_bone", "1"),
        ("osteoblast", "http://demo.local/src#osteoblast", "red_blood_cell", "http://demo.local/tgt#red_blood_cell", "0"),
    ]

    for fname, rows in [("eval.csv", eval_rows), ("demo_pool.csv", demo_rows)]:
        with (demo_dir / fname).open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["source", "source_uri", "target", "target_uri", "relation"])
            writer.writerows(rows)

    return {
        "status": "provisioned",
        "is_demo": True,
        "eval_pairs": len(eval_rows),
        "demo_pool_pairs": len(demo_rows),
        "source_concepts": len(src_dict),
        "target_concepts": len(tgt_dict),
    }


def provision_mouse_human() -> dict:
    url = "https://oaei.ontologymatching.org/2019/anatomy/anatomy-dataset.zip"
    ont_dir = ontologies_dir() / "mouse_human"
    ont_dir.mkdir(parents=True, exist_ok=True)
    zip_path = ont_dir / "anatomy-dataset.zip"
    if not zip_path.exists():
        print("Downloading OAEI Anatomy (mouse_human)...")
        _download_bytes(url, zip_path)
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(ont_dir)

    mouse_owl = next(p for p in ont_dir.rglob("mouse.owl") if "__MACOSX" not in str(p))
    human_owl = next(p for p in ont_dir.rglob("human.owl") if "__MACOSX" not in str(p))
    ref_rdf = next(p for p in ont_dir.rglob("reference.rdf") if "__MACOSX" not in str(p))

    mouse_dict = _parse_owl_dictionary(mouse_owl)
    human_dict = _parse_owl_dictionary(human_owl)
    _write_dict_jsonl(mouse_dict, dictionaries_dir() / "mouse_dict.jsonl")
    _write_dict_jsonl(human_dict, dictionaries_dir() / "human_dict.jsonl")
    pos_pairs = _parse_alignment_rdf(ref_rdf.read_bytes())
    splits = _build_pair_splits(pos_pairs, mouse_dict, human_dict, datasets_dir() / "mouse_human", "small.csv")
    return {"status": "provisioned", "source_url": url, "source_concepts": len(mouse_dict), "target_concepts": len(human_dict), **splits}


def provision_mi_matonto() -> dict:
    base = "https://raw.githubusercontent.com/sciknoworg/OntoAligner/main/assets/MI-MatOnto"
    ont_dir = ontologies_dir() / "mi_matonto"
    ont_dir.mkdir(parents=True, exist_ok=True)
    for fname in ["mi_ontology.xml", "matonto_ontology.xml", "matchings.xml"]:
        dest = ont_dir / fname
        if not dest.exists():
            print(f"Downloading MI-MatOnto {fname}...")
            _download_bytes(f"{base}/{fname}", dest)

    mi_dict = _parse_owl_dictionary(ont_dir / "mi_ontology.xml")
    mat_dict = _parse_owl_dictionary(ont_dir / "matonto_ontology.xml")
    _write_dict_jsonl(mi_dict, dictionaries_dir() / "mi_dict.jsonl")
    _write_dict_jsonl(mat_dict, dictionaries_dir() / "matonto_dict.jsonl")
    pos_pairs = _parse_alignment_rdf((ont_dir / "matchings.xml").read_bytes())
    splits = _build_pair_splits(pos_pairs, mi_dict, mat_dict, datasets_dir() / "mi_matonto", "small.csv")
    return {"status": "provisioned", "source_url": base, "source_concepts": len(mi_dict), "target_concepts": len(mat_dict), **splits}


def provision_nell_dbpedia() -> dict:
    base = "https://raw.githubusercontent.com/OmaimaFallatah/KnowledgeGraphsDataSet/master/SmallTestCase"
    ont_dir = ontologies_dir() / "nell_dbpedia"
    ont_dir.mkdir(parents=True, exist_ok=True)
    for fname in ["NELL.xml", "DBpedia.xml", "reference.xml"]:
        dest = ont_dir / fname
        if not dest.exists():
            print(f"Downloading NELL-DBpedia {fname}...")
            _download_bytes(f"{base}/{fname}", dest)

    nell_dict = _parse_owl_dictionary(ont_dir / "NELL.xml")
    dbp_dict = _parse_owl_dictionary(ont_dir / "DBpedia.xml")
    _write_dict_jsonl(nell_dict, dictionaries_dir() / "nell_dict.jsonl")
    _write_dict_jsonl(dbp_dict, dictionaries_dir() / "dbpedia_dict.jsonl")
    pos_pairs = _parse_alignment_rdf((ont_dir / "reference.xml").read_bytes())
    splits = _build_pair_splits(pos_pairs, nell_dict, dbp_dict, datasets_dir() / "nell_dbpedia", "final.csv")
    return {"status": "provisioned", "source_url": base, "source_concepts": len(nell_dict), "target_concepts": len(dbp_dict), **splits}


def provision_yago_wikidata() -> dict:
    base = "https://raw.githubusercontent.com/OmaimaFallatah/YagoWikiData/master/smallYWtestCase"
    ont_dir = ontologies_dir() / "yago_wikidata"
    ont_dir.mkdir(parents=True, exist_ok=True)
    for fname in ["source.rdf", "target.rdf", "reference.rdf"]:
        dest = ont_dir / fname
        if not dest.exists():
            print(f"Downloading YAGO-Wikidata {fname}...")
            _download_bytes(f"{base}/{fname}", dest)

    yago_dict = _parse_owl_dictionary(ont_dir / "source.rdf")
    wiki_dict = _parse_owl_dictionary(ont_dir / "target.rdf")
    _write_dict_jsonl(yago_dict, dictionaries_dir() / "yago_dict.jsonl")
    _write_dict_jsonl(wiki_dict, dictionaries_dir() / "wikidata_dict.jsonl")
    pos_pairs = _parse_alignment_rdf((ont_dir / "reference.rdf").read_bytes())
    splits = _build_pair_splits(pos_pairs, yago_dict, wiki_dict, datasets_dir() / "yago_wikidata", "small.csv")
    return {"status": "provisioned", "source_url": base, "source_concepts": len(yago_dict), "target_concepts": len(wiki_dict), **splits}


def provision_envo_sweet() -> dict:
    """Attempt official OAEI Biodiv ENVO-SWEET download; report clearly if incomplete."""
    url = "https://oaei.ontologymatching.org/2018/biodiv/data/biodiv.zip"
    ont_dir = ontologies_dir() / "envo_sweet"
    ont_dir.mkdir(parents=True, exist_ok=True)
    zip_path = ont_dir / "biodiv_2018.zip"
    try:
        if not zip_path.exists():
            print("Downloading OAEI 2018 Biodiv archive...")
            _download_bytes(url, zip_path)
        with zipfile.ZipFile(zip_path, "r") as zf:
            names = zf.namelist()
            zf.extractall(ont_dir)
    except Exception as exc:
        return {"status": "unavailable", "source_url": url, "error": str(exc)}

    envo_files = [p for p in ont_dir.rglob("envo.owl") if "__MACOSX" not in str(p)]
    sweet_files = [p for p in ont_dir.rglob("sweet.owl") if "__MACOSX" not in str(p)]
    ref_files = [p for p in ont_dir.rglob("envo-sweet.rdf") if "__MACOSX" not in str(p)]

    if not envo_files or not sweet_files:
        # Check what pairs ARE in biodiv.zip (OAEI 2018 biodiv contains flopo-pto and envo-sweet or agrold)
        return {
            "status": "incomplete_upstream",
            "source_url": url,
            "archive_entries": names[:30],
            "note": "OAEI 2018 biodiv.zip does not contain ENVO-SWEET; newer 2021-2024 OwnCloud mirrors timed out.",
        }

    envo_dict = _parse_owl_dictionary(envo_files[0])
    sweet_dict = _parse_owl_dictionary(sweet_files[0])
    _write_dict_jsonl(envo_dict, dictionaries_dir() / "envo_dict.jsonl")
    _write_dict_jsonl(sweet_dict, dictionaries_dir() / "sweet_dict.jsonl")
    pos_pairs = _parse_alignment_rdf(ref_files[0].read_bytes()) if ref_files else []
    if not pos_pairs:
        return {"status": "incomplete_upstream", "source_url": url, "note": "ENVO/SWEET ontologies found without reference alignment."}
    splits = _build_pair_splits(pos_pairs, envo_dict, sweet_dict, datasets_dir() / "envo_sweet", "small.csv")
    return {"status": "provisioned", "source_url": url, "source_concepts": len(envo_dict), "target_concepts": len(sweet_dict), **splits}


def _query_ncit_sparql_batch(codes: list[str]) -> dict[str, dict]:
    """Fetch labels from NCIT SPARQL endpoint in fast batches for offline cache."""
    endpoint = SPARQLEndpoints["ncit"]
    results: dict[str, dict] = {}
    batch_size = 150
    for i in range(0, len(codes), batch_size):
        chunk = [c for c in codes[i : i + batch_size] if re.match(r"^[A-Za-z0-9_]+$", c)]
        if not chunk:
            continue
        values = " ".join(f"ncit:{c}" for c in chunk)
        q = (
            "PREFIX ncit: <http://ncicb.nci.nih.gov/xml/owl/EVS/Thesaurus.owl#> "
            "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#> "
            f"SELECT ?s ?label WHERE {{ VALUES ?s {{ {values} }} ?s rdfs:label ?label . }}"
        )
        try:
            resp = requests.get(
                endpoint,
                params={"query": q, "format": "application/sparql-results+json"},
                headers={"Accept": "application/sparql-results+json", **HEADERS},
                timeout=30,
            )
            if not resp.ok:
                continue
            for row in resp.json().get("results", {}).get("bindings", []):
                s_uri = row.get("s", {}).get("value", "")
                code = _local_name(s_uri)
                rec = results.setdefault(
                    code,
                    {"concept_code": code, "uri": s_uri, "labels": [], "synonyms": [], "parents": [], "children": []},
                )
                lbl = row.get("label", {}).get("value", "").strip()
                if lbl and lbl not in rec["labels"]:
                    rec["labels"].append(lbl)
        except Exception:
            continue
    return results


def provision_ncit_doid() -> dict:
    base = "https://huggingface.co/datasets/OAEI-ML/bio-ml/resolve/main"
    ont_dir = ontologies_dir() / "ncit_doid"
    ont_dir.mkdir(parents=True, exist_ok=True)
    ds_dir = datasets_dir() / "ncit_doid"
    ds_dir.mkdir(parents=True, exist_ok=True)

    train_path = ont_dir / "train.tsv"
    valid_path = ont_dir / "valid.tsv"
    cands_path = ont_dir / "local.test.cands.tsv"
    doid_owl = ont_dir / "doid.owl"

    for remote, local in [
        ("NCIT-DOID/refs_equiv/train.tsv", train_path),
        ("NCIT-DOID/refs_equiv/valid.tsv", valid_path),
        ("NCIT-DOID/local.test.cands.tsv", cands_path),
        ("ontologies/DOID-611355c44553-doid.owl", doid_owl),
    ]:
        if not local.exists():
            print(f"Downloading Bio-ML {remote}...")
            _download_bytes(f"{base}/{remote}", local, timeout=120)

    doid_dict = _parse_owl_dictionary(doid_owl)
    _write_dict_jsonl(doid_dict, dictionaries_dir() / "doid_dict.jsonl")

    # Parse positive pairs from valid.tsv + train.tsv and build KROMA ncit-doid schema CSV
    pos_pairs: list[tuple[str, str]] = []
    for tsv_path in (valid_path, train_path):
        with tsv_path.open("r", encoding="utf-8") as handle:
            reader = csv.DictReader(handle, delimiter="\t")
            for row in reader:
                s_uri = row["SrcEntity"].strip()
                t_uri = row["TgtEntity"].strip()
                pos_pairs.append((s_uri, t_uri))

    cands_map: dict[str, list[str]] = {}
    with cands_path.open("r", encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        for row in reader:
            import ast
            cands_map[row["SrcEntity"].strip()] = ast.literal_eval(row["TgtCandidates"])

    rng = random.Random(RANDOM_SEED)
    rng.shuffle(pos_pairs)
    demo_pos = pos_pairs[:8]
    eval_pos = pos_pairs[8:508]
    all_doid_uris = [rec["uri"] for rec in doid_dict.values()]

    def make_ncit_rows(pairs_list):
        rows = []
        for s_uri, t_uri in pairs_list:
            s_code = _local_name(s_uri)
            t_code = _local_name(t_uri)
            cand_pool = [c for c in cands_map.get(s_uri, []) if c != t_uri]
            neg_uri = cand_pool[0] if cand_pool else rng.choice(all_doid_uris)
            rows.append((s_code, s_uri, t_code, t_uri, repr([t_uri, neg_uri]), "1"))
        return rows

    def write_ncit_csv(path: Path, rows):
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["src_code", "src_ety", "tgt_code", "tgt_ety", "tgt_cands", "score"])
            writer.writerows(rows)

    eval_rows = make_ncit_rows(eval_pos)
    demo_rows = make_ncit_rows(demo_pos)
    write_ncit_csv(ds_dir / "small.csv", eval_rows)
    write_ncit_csv(ds_dir / "demo_pool.csv", demo_rows)

    # Preserve order: demo_pos first, then eval_pos so first 300 codes cover demo + initial eval
    ordered_codes = list(dict.fromkeys(_local_name(s) for s, _ in (demo_pos + eval_pos)))
    print(f"Querying NCIT SPARQL endpoint for {len(ordered_codes)} NCIT codes (first 300 batched)...")
    ncit_dict = _query_ncit_sparql_batch(ordered_codes)
    for code in ordered_codes:
        ncit_dict.setdefault(
            code,
            {
                "concept_code": code,
                "uri": f"http://ncicb.nci.nih.gov/xml/owl/EVS/Thesaurus.owl#{code}",
                "labels": [code],
                "synonyms": [],
                "parents": [],
                "children": [],
            },
        )
    _write_dict_jsonl(ncit_dict, dictionaries_dir() / "ncit_dict.jsonl")

    # Save NCIT & DOID SPARQL snapshots under 2_Database/knowledge/
    kdir = knowledge_dir()
    kdir.mkdir(parents=True, exist_ok=True)
    _write_dict_jsonl(ncit_dict, kdir / "ncit_sparql.jsonl")
    _write_dict_jsonl(doid_dict, kdir / "doid_sparql.jsonl")

    return {
        "status": "provisioned",
        "source_url": f"{base}/NCIT-DOID",
        "source_concepts": len(ncit_dict),
        "target_concepts": len(doid_dict),
        "total_reference_positives": len(pos_pairs),
        "eval_pairs": len(eval_rows) * 2,
        "demo_pool_pairs": len(demo_rows) * 2,
    }


def provision_knowledge_snapshots() -> dict:
    """Capture available SPARQL (DBpedia) and ConceptNet snapshots under 2_Database/knowledge/."""
    kdir = knowledge_dir()
    kdir.mkdir(parents=True, exist_ok=True)
    summary = {}

    # DBpedia SPARQL snapshot from nell_dbpedia dictionary keys
    dbp_dict_path = dictionaries_dir() / "dbpedia_dict.jsonl"
    dbp_snap_path = kdir / "dbpedia_sparql.jsonl"
    if dbp_dict_path.exists() and not dbp_snap_path.exists():
        codes = []
        with dbp_dict_path.open("r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    codes.append(json.loads(line)["concept_code"])
        snap: dict[str, dict] = {}
        for code in codes[:50]:
            if not re.match(r"^[A-Za-z0-9_]+$", code):
                continue
            q = (
                "PREFIX skos: <http://www.w3.org/2004/02/skos/core#> "
                "PREFIX dbo: <http://dbpedia.org/ontology/> "
                f"SELECT DISTINCT ?altLabel WHERE {{ dbo:{code} skos:altLabel ?altLabel . FILTER (LANG(?altLabel) = 'en') }} LIMIT 5"
            )
            try:
                r = requests.get(
                    SPARQLEndpoints["dbpedia"],
                    params={"query": q, "format": "application/sparql-results+json"},
                    headers={"Accept": "application/sparql-results+json", **HEADERS},
                    timeout=10,
                )
                if r.ok:
                    labels = [b["altLabel"]["value"] for b in r.json().get("results", {}).get("bindings", []) if "altLabel" in b]
                    if labels:
                        snap[code] = {"concept_code": code, "parents": [], "children": [], "synonyms": [], "labels": labels}
            except Exception:
                continue
        _write_dict_jsonl(snap, dbp_snap_path)
        summary["dbpedia_sparql"] = {"status": "provisioned", "entries": len(snap)}
    else:
        summary["dbpedia_sparql"] = {"status": "cached_or_skipped"}

    # Check ConceptNet API availability
    cn_path = kdir / "conceptnet_snapshot.jsonl"
    try:
        r = requests.get("https://api.conceptnet.io/c/en/water?limit=5", timeout=6)
        if r.ok:
            summary["conceptnet"] = {"status": "reachable"}
        else:
            summary["conceptnet"] = {"status": "upstream_unavailable", "http_status": r.status_code}
            if not cn_path.exists():
                cn_path.write_text("", encoding="utf-8")
    except Exception as exc:
        summary["conceptnet"] = {"status": "upstream_unavailable", "error": str(exc)}
        if not cn_path.exists():
            cn_path.write_text("", encoding="utf-8")

    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Provision local KROMA models, datasets, and knowledge snapshots.")
    parser.add_argument("--skip-models", action="store_true")
    parser.add_argument("--tracks", nargs="*", default=["demo_small", "mouse_human", "mi_matonto", "nell_dbpedia", "yago_wikidata", "envo_sweet", "ncit_doid"])
    args = parser.parse_args()

    prov_path = PROJECT_ROOT / "2_Database" / "provenance.json"
    existing = {}
    if prov_path.exists():
        try:
            existing = json.loads(prov_path.read_text(encoding="utf-8"))
        except Exception:
            existing = {}

    provenance: dict = {
        "provisioned_at": datetime.now(timezone.utc).isoformat(),
        "models": existing.get("models", {}),
        "tracks": existing.get("tracks", {}),
        "knowledge": existing.get("knowledge", {}),
    }

    if not args.skip_models:
        provenance["models"] = provision_models()

    handlers = {
        "demo_small": provision_demo_small,
        "mouse_human": provision_mouse_human,
        "mi_matonto": provision_mi_matonto,
        "nell_dbpedia": provision_nell_dbpedia,
        "yago_wikidata": provision_yago_wikidata,
        "envo_sweet": provision_envo_sweet,
        "ncit_doid": provision_ncit_doid,
    }
    for track in args.tracks:
        fn = handlers.get(track)
        if fn is None:
            continue
        try:
            print(f"=== Provisioning {track} ===")
            provenance["tracks"][track] = fn()
        except Exception as exc:
            print(f"ERROR provisioning {track}: {exc}")
            provenance["tracks"][track] = {"status": "error", "error": str(exc)}

    kn = provision_knowledge_snapshots()
    provenance["knowledge"].update(kn)

    prov_path.parent.mkdir(parents=True, exist_ok=True)
    prov_path.write_text(json.dumps(provenance, indent=2), encoding="utf-8")
    print(f"Saved provenance to {prov_path}")
    print(json.dumps(provenance, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
