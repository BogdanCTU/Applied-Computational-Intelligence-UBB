# Phase 9 — Official OAEI Dataset Acquisition & Validation Inventory

**Generated:** 2026-11-28T22:07Z  
**Converter:** `1_Source/application/oaei_converter.py` (`1_Source/tests/test_oaei_converter.py` passing)  
**Machine-Readable Manifests:** `2_Dataset/OAEI/<track>/dataset_manifest.json` (all raw & processed SHA-256 checksums verified)

---

## 1. Executive Summary

All **6 official OAEI ontology-matching tracks** evaluated in KROMA (ISWC 2025, `full.pdf`) were acquired directly from authoritative OAEI/MELT/Zenodo/GitHub repositories, parsed from official OWL/RDF/TSV source files without synthetic ground truth, converted into KROMA's tabular CSV + JSONL dictionary representation, and verified with SHA-256 manifests.

| Track | Official Suite | Raw Source Archive / Endpoint | Reference Format | Full Classes (Src / Tgt) | Exported Scope (Src / Tgt) | Full Ref Pairs | Benchmark Slice |
| :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| `mouse_human` | OAEI Anatomy (2025) | `oaei.ontologymatching.org/2025/anatomy/anatomy-dataset.zip` | Alignment API `.rdf` | 2,744 / 3,304 | 1,638 / 1,835 *(2-hop)* | 1,516 | 250 (50 pos / 200 hard neg) |
| `ncit_doid` | OAEI Bio-ML (2024, Zenodo `13119437`) | `zenodo.org/api/records/13119437/files/ncit-doid.zip/content` | Bio-ML `refs_equiv/*.tsv` | 15,762 / 8,465 | 1,001 / 2,908 *(2-hop)* | 4,686 | 250 (50 pos / 200 Bio-ML `test.cands`) |
| `envo_sweet` | OAEI Biodiv (2023 MELT TDRS) | `oaei.webdatacommons.org/tdrs/.../biodiv/2023/suite/envo-sweet/` | Alignment API `.rdf` | 6,566 / 4,526 | 881 / 1,836 *(2-hop)* | 804 *(805 raw, 1 dup)* | 250 (50 pos / 200 hard neg) |
| `mi_matonto` | OAEI MSE (`secondTestCase`) | `github.com/EngyNasr/MSE-Benchmark` (`MaterialInformation.owl`, `MatOnto.owl`, `RefAlign2.rdf`) | Alignment API `.rdf` | 545 / 847 | 545 / 847 *(full)* | 302 | 250 (50 pos / 200 hard neg) |
| `yago_wikidata` | OAEI CommonKG (`yago-wikidata-v1-small`) | `oaei.webdatacommons.org/tdrs/.../commonkg/yago-wikidata-v1-small/` | Alignment API `.rdf` | 304 / 304 | 304 / 304 *(full)* | 304 | 250 (50 pos / 200 hard neg) |
| `nell_dbpedia` | OAEI CommonKG (`nell-dbpedia-v1` + `SmallTestCase`) | MELT `nell-dbpedia-v1` ref + `OmaimaFallatah/KnowledgeGraphsDataSet` `SmallTestCase` | Alignment API `.rdf` | 134 / 137 | 134 / 137 *(full)* | 129 *(1 tgt URI mismatch)* | 250 (50 pos / 200 hard neg) |

*(Note: `deterministic_bio_mini` in `2_Dataset/OAEI/deterministic_bio_mini/` remains untouched as a 30-pair diagnostic/revalidation toy fixture and is never conflated with official OAEI benchmarks.)*

---

## 2. Detailed Per-Track Provenance, Checksums & Preprocessing

### 2.1 `mouse_human` — OAEI Anatomy
- **Official Source URL:** `https://oaei.ontologymatching.org/2025/anatomy/anatomy-dataset.zip`
- **Raw Files (`2_Dataset/OAEI/raw/mouse_human/`):**
  - `anatomy-dataset.zip` (329,860 B, SHA-256 `0ef7b817c612fb75...`)
  - `extracted/mouse.owl` (1,402,405 B, SHA-256 `93756393d6306c8f...`) — 2,744 classes, 2,856 `subClassOf` edges
  - `extracted/human.owl` (3,436,928 B, SHA-256 `5c1ca432d9845f1a...`) — 3,304 classes, 3,761 `subClassOf` edges
  - `extracted/reference.rdf` (329,284 B, SHA-256 `b6a6b12f3e7a786e...`) — 1,516 equivalence cells (`=`), 0 duplicates, 0 unresolved URIs
- **Processed Artifacts (`2_Dataset/OAEI/mouse_human/`, `2_Dataset/dictionaries/mouse_human/`):**
  - `reference_alignments.csv` (`1c1cba94093a5443...`), `benchmark_pairs.csv` (`21b9e402418c812e...`)
  - `source_ontology.csv` (1,650 scoped edges, `e675d6a564ffdf4c...`), `target_ontology.csv` (2,126 scoped edges, `929446bfa1d6e83c...`)
  - `source_dict.jsonl` (1,638 entries; 205 with synonyms, `b2a96ab7be7c405d...`), `target_dict.jsonl` (1,835 entries; 1,828 with synonyms, 301 with definitions, `f8ceb0270f395e07...`)
- **Ontology Metadata Notes:** Both `mouse.owl` and `human.owl` encode `oboInOwl:hasRelatedSynonym` and `oboInOwl:hasDefinition` via `genid` resource nodes holding `rdfs:label`; `oaei_converter.py` dereferences those nodes automatically.

### 2.2 `ncit_doid` — OAEI Bio-ML
- **Official Source URLs:** `https://zenodo.org/api/records/13119437/files/ncit-doid.zip/content` (DOI: `10.5281/zenodo.13119437`, 2024 release)
- **Raw Files (`2_Dataset/OAEI/raw/ncit_doid/`):**
  - `ncit-doid.zip` (5,928,256 B, SHA-256 `701602faf7fd0427...`)
  - `extracted/ncit-doid/ncit.owl` (57,163,710 B, SHA-256 `379a37f47c0c8e7c...`) — 15,762 classes, 9,364 `subClassOf` edges, 805,332 triples
  - `extracted/ncit-doid/doid.owl` (6,687,536 B, SHA-256 `76f41cce3616ad1a...`) — 8,465 classes, 9,388 `subClassOf` edges, 55,699 triples
  - `extracted/ncit-doid/refs_equiv/full.tsv` (483,307 B, SHA-256 `970d79ce4faa6192...`, 4,686 equivalence pairs)
  - `extracted/ncit-doid/refs_equiv/test.tsv` (338,356 B, SHA-256 `943742ca2acfd651...`, 3,280 equivalence pairs)
  - `extracted/ncit-doid/refs_equiv/test.cands.tsv` (15,272,871 B, SHA-256 `7ab594b5f531d14e...`)
- **Processed Artifacts (`2_Dataset/OAEI/ncit_doid/`, `2_Dataset/dictionaries/ncit_doid/`):**
  - `reference_alignments.csv` (`e8c36336a3123aa3...`), `benchmark_pairs.csv` (`977cc27595be71c6...`, drawn strictly from `test.tsv` + `test.cands.tsv`, 0 `train.tsv` pairs used)
  - `source_ontology.csv` (1,290 scoped edges, `d34aad5d38dcf8cf...`), `target_ontology.csv` (3,278 scoped edges, `50d8d4c3559cfc09...`)
  - `source_dict.jsonl` (1,001 entries; 1,001 synonyms via NCIT `P90`, 981 definitions via `P97`, `a7eb2eea61df95fe...`), `target_dict.jsonl` (2,908 entries; 1,170 synonyms, 498 definitions, `6a998b389ea9e027...`)

### 2.3 `envo_sweet` — OAEI Biodiv
- **Official Source URLs:** MELT TDRS `biodiv/2023/suite/envo-sweet/component/{source,target,reference}/`
- **Raw Files (`2_Dataset/OAEI/raw/envo_sweet/`):**
  - `envo.owl` (10,129,540 B, SHA-256 `6bbd738136054807...`) — 6,566 classes, 7,416 `subClassOf` edges
  - `sweet.owl` (3,181,696 B, SHA-256 `f7ac558e7e8b6c2f...`) — 4,526 classes, 5,754 `subClassOf` edges
  - `reference.rdf` (206,279 B, SHA-256 `29a1f20102d9e9c6...`) — 805 raw cells, **1 duplicate removed** -> 804 unique equivalence pairs, 0 unresolved URIs
- **Processed Artifacts (`2_Dataset/OAEI/envo_sweet/`, `2_Dataset/dictionaries/envo_sweet/`):**
  - `reference_alignments.csv` (`379d734edaa795a7...`), `benchmark_pairs.csv` (`c35dbf827ece1387...`)
  - `source_ontology.csv` (942 scoped edges, `2060566f2d4a7f91...`), `target_ontology.csv` (2,230 scoped edges, `149dba7b5c64ac63...`)
  - `source_dict.jsonl` (881 entries; 313 synonyms, 741 definitions via `IAO_0000115`, `ecc404dd29d9aeca...`), `target_dict.jsonl` (1,836 entries using URI local names since SWEET defines local names without `rdfs:label`, `68e853c78f7c8b2c...`)

### 2.4 `mi_matonto` — OAEI MSE
- **Official Source URLs:** `github.com/EngyNasr/MSE-Benchmark` `main/testCases/secondTestCase/{MaterialInformation.owl,MatOnto.owl,RefAlign2.rdf}`
- **Raw Files (`2_Dataset/OAEI/raw/mi_matonto/`):**
  - `MaterialInformation.owl` (334,199 B, SHA-256 `a0066a7374d612b7...`) — 545 classes, 561 `subClassOf` edges
  - `MatOnto.owl` (934,016 B, SHA-256 `974ca4a77b6407dc...`) — 847 classes, 853 `subClassOf` edges
  - `RefAlign2.rdf` (90,809 B, SHA-256 `34e2b93d10d4f342...`) — 302 unique equivalence pairs, 0 unresolved URIs
- **Processed Artifacts (`2_Dataset/OAEI/mi_matonto/`, `2_Dataset/dictionaries/mi_matonto/`):**
  - **Full ontology exported** (no scoping needed): `source_dict.jsonl` (545 entries, `cddfbc3e46f37719...`), `target_dict.jsonl` (847 entries; 19 synonyms, 496 definitions via `rdfs:comment`, `649b74439d106446...`)
  - `source_ontology.csv` (`025baba3a0ecc267...`), `target_ontology.csv` (`b17b817ed51a6acf...`), `reference_alignments.csv` (`a127d69c3e5b273d...`), `benchmark_pairs.csv` (`c03117f213de0de5...`)

### 2.5 `yago_wikidata` — OAEI CommonKG
- **Official Source URLs:** MELT TDRS `commonkg/yago-wikidata-v1-small/suite/yago-wikidata/component/{source,target,reference}/`
- **Raw Files (`2_Dataset/OAEI/raw/yago_wikidata/`):**
  - `yago.nt` (2,316,922 B, SHA-256 `866accea6cd0bba0...`) — RDF/XML format despite `.nt` filename, 304 classes, 17,094 triples, **0 `subClassOf` edges**
  - `wikidata.nt` (2,669,958 B, SHA-256 `958942334126acd9...`) — RDF/XML format, 304 classes, 18,320 triples, **0 `subClassOf` edges**
  - `reference.rdf` (78,545 B, SHA-256 `b3cbdd664bc55bd0...`) — 304 equivalence pairs, 0 duplicates, 0 unresolved URIs
- **Processed Artifacts (`2_Dataset/OAEI/yago_wikidata/`, `2_Dataset/dictionaries/yago_wikidata/`):**
  - Full ontologies exported (`source_dict.jsonl` 304 entries `d53c5b3989dfee66...`; `target_dict.jsonl` 304 entries `7c47f267eb3db25f...`).
  - `source_ontology.csv` and `target_ontology.csv` contain header-only schemas (`9962169879084e8d...`) because the official CommonKG RDF files contain flat class declarations plus instance `rdf:type`/`rdfs:label` triples rather than class hierarchy axioms.

### 2.6 `nell_dbpedia` — OAEI CommonKG
- **Official Source URLs:**
  - Reference: MELT TDRS `commonkg/nell-dbpedia-v1/suite/nell-dbpedia/component/reference/`
  - Small schema+instance graphs: `OmaimaFallatah/KnowledgeGraphsDataSet` `SmallTestCase/{NELL.xml,DBpedia.xml}`
- **Raw Files (`2_Dataset/OAEI/raw/nell_dbpedia/`):**
  - `NELL_small.xml` (1,572,500 B, SHA-256 `3a02d698171c0dde...`) — 134 classes, 10,741 triples, 0 `subClassOf` edges
  - `DBpedia_small.xml` (1,372,447 B, SHA-256 `cba9964d47ce6622...`) — 137 classes, 10,305 triples, 0 `subClassOf` edges
  - `reference_commonkg.rdf` (35,789 B, SHA-256 `6aa2eafa5f58f344...`) — 129 equivalence pairs, 0 duplicates
- **Known Source Inconsistency:** One target URI in MELT `reference_commonkg.rdf` (`http://dbpedia.org/ontology/AutomobileEngine`) appears in `DBpedia_small.xml` with the spelling `AutombileEngine` (and MELT's `nell-dbpedia-v1` full `source/`/`target/` archives are 288 MB + 181 MB). The `SmallTestCase` graphs resolve 129/129 source classes and 128/129 target classes cleanly (unresolved rate `0.78%`); the remaining target URI uses its canonical URI local label (`AutomobileEngine`) without fabricating external annotations.

---

## 3. Preprocessing Parity & Benchmark Slicing Disclosure

1. **Original Paper vs Local Preprocessing:** Upstream `lamng3/kroma` does not bundle its preprocessed `experiments/dataset/OAEI/` CSVs/JSONLs. Rather than inventing surrogate data, every CSV and dictionary file here was parsed directly from the official OAEI OWL/RDF/TSV downloads above.
2. **Benchmark Sizing Justification:** Full evaluation over all $25 \times 40 = 1,000$ KROMA pairs (or all $4,686 \times 100$ Bio-ML candidates) across 6 tracks and ablations with sequential local `<= 4B` Ollama inference (~2–4 s/pair) is computationally prohibitive on CPU/Apple Silicon. Each track therefore uses a deterministic (`seed=42`), uniform **250-pair benchmark** (`50` official positives + `200` hard lexical/Bio-ML negatives = 1:4 pos:neg ratio), partitioned strictly 20% held-out calibration (`50` pairs) / 80% blind test (`200` pairs) with zero training leakage (`train_ratio=0.0`). Both full official reference sizes (`1,516` / `4,686` / `804` / `302` / `304` / `129`) and sampled benchmark denominators (`250` pairs per track) are recorded explicitly in `dataset_manifest.json` and reported alongside all Phase 11–12 metrics.
