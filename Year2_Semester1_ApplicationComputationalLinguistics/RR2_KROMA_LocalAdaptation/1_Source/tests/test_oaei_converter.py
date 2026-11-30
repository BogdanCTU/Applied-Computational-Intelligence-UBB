"""Tests for the official OAEI ontology and alignment converter."""

from __future__ import annotations

import csv
import importlib
import json
from pathlib import Path

conv = importlib.import_module("1_Source.application.oaei_converter")


def test_oaei_rdf_conversion_with_blank_node_synonyms(tmp_path):
    src_owl = tmp_path / "src.owl"
    tgt_owl = tmp_path / "tgt.owl"
    ref_rdf = tmp_path / "ref.rdf"

    src_owl.write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
         xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#"
         xmlns:owl="http://www.w3.org/2002/07/owl#"
         xmlns:oboInOwl="http://www.geneontology.org/formats/oboInOwl#">
  <owl:Class rdf:about="http://example.org/src#A">
    <rdfs:label>organ</rdfs:label>
  </owl:Class>
  <owl:Class rdf:about="http://example.org/src#B">
    <rdfs:label>heart</rdfs:label>
    <rdfs:subClassOf rdf:resource="http://example.org/src#A"/>
    <oboInOwl:hasRelatedSynonym rdf:resource="http://example.org/src#synB"/>
  </owl:Class>
  <rdf:Description rdf:about="http://example.org/src#synB">
    <rdfs:label>cardiac organ</rdfs:label>
  </rdf:Description>
</rdf:RDF>""",
        encoding="utf-8",
    )
    tgt_owl.write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
         xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#"
         xmlns:owl="http://www.w3.org/2002/07/owl#">
  <owl:Class rdf:about="http://example.org/tgt#T1">
    <rdfs:label>Heart</rdfs:label>
  </owl:Class>
  <owl:Class rdf:about="http://example.org/tgt#T2">
    <rdfs:label>Liver</rdfs:label>
  </owl:Class>
</rdf:RDF>""",
        encoding="utf-8",
    )
    ref_rdf.write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<rdf:RDF xmlns="http://knowledgeweb.semanticweb.org/heterogeneity/alignment"
         xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <Alignment>
    <map><Cell>
      <entity1 rdf:resource="http://example.org/src#B"/>
      <entity2 rdf:resource="http://example.org/tgt#T1"/>
      <relation>=</relation>
      <measure rdf:datatype="http://www.w3.org/2001/XMLSchema#float">1.0</measure>
    </Cell></map>
    <map><Cell>
      <entity1 rdf:resource="http://example.org/src#B"/>
      <entity2 rdf:resource="http://example.org/tgt#T1"/>
      <relation>=</relation>
    </Cell></map>
  </Alignment>
</rdf:RDF>""",
        encoding="utf-8",
    )

    manifest = conv.build_kroma_track_dataset(
        track_name="toy_track",
        oaei_track="Toy",
        source_urls={"src": "https://example.org/src.owl"},
        raw_source_owl=src_owl,
        raw_target_owl=tgt_owl,
        raw_reference_path=ref_rdf,
        reference_format="rdf",
        max_positives=10,
        negatives_per_pos=1,
        dataset_root=tmp_path / "OAEI",
        dict_root=tmp_path / "dicts",
    )
    assert manifest["reference_alignment_stats"]["raw_cells"] == 2
    assert manifest["reference_alignment_stats"]["duplicate_cells_removed"] == 1
    assert manifest["benchmark_pairs_stats"]["positives"] == 1
    assert manifest["benchmark_pairs_stats"]["negatives"] == 1

    dict_rows = [json.loads(line) for line in (tmp_path / "dicts/toy_track/source_dict.jsonl").read_text(encoding="utf-8").splitlines()]
    by_code = {r["concept_code"]: r for r in dict_rows}
    assert "cardiac organ" in by_code["B"]["synonyms"]
    assert by_code["B"]["parents"] == ["organ"]

    with (tmp_path / "OAEI/toy_track/benchmark_pairs.csv").open(encoding="utf-8") as h:
        rows = list(csv.DictReader(h))
    assert len(rows) == 2
    assert {r["Relation"] for r in rows} == {"0", "1"}
