# Dataset Preparation Guide

## 1. Deterministic Validation Benchmark (`deterministic_bio_mini`)

A self-contained deterministic biomedical ontology matching benchmark is included at `2_Dataset/OAEI/deterministic_bio_mini/`:

- `source_ontology.csv` & `target_ontology.csv`: 21-node, 3-level biomedical DAG hierarchies (`parent_code,parent_uri,child_code,child_uri`).
- `small.csv`: 30 labeled alignment pairs (`source,source_uri,target,target_uri,Relation`) consisting of 10 positive matches (`Relation=1`) and 20 cross-branch / hard negative pairs (`Relation=0`).
- `2_Dataset/dictionaries/bio_src_dict.jsonl` & `bio_tgt_dict.jsonl`: concept caches with `labels`, `parents`, `children`, `synonyms`, and `definitions`.

## 2. Preparing the Six Upstream OAEI Benchmark Tracks

The upstream OAEI datasets are not bundled in the repository. To run the six OAEI tracks prioritized in the KROMA paper, place their alignment CSVs and dictionary JSONL caches under `experiments/dataset/OAEI/`:

| Track | Config File (`1_Source/experiments/configs/oaei_tracks/`) | Expected Alignment CSV | Expected Dictionaries |
| :--- | :--- | :--- | :--- |
| Mouse–Human (MH) | `mouse_human_qwen25_3b.yaml` | `experiments/dataset/OAEI/Anatomy/anatomy-dataset/small.csv` | `mouse_dict.jsonl`, `human_dict.jsonl` |
| NCIT–DOID (ND) | `ncit_doid_qwen25_3b.yaml` | `experiments/dataset/OAEI/BioLLM/ncit-doid/small.csv` | `ncit_dict.jsonl`, `doid_dict.jsonl` |
| Nell–DBpedia (NDB) | `nell_dbpedia_qwen25_3b.yaml` | `experiments/dataset/OAEI/CommonKG/Nell-DBpedia/final.csv` | `nell_dict.jsonl`, `dbpedia_dict.jsonl` |
| YAGO–Wikidata (YW) | `yago_wikidata_qwen25_3b.yaml` | `experiments/dataset/OAEI/CommonKG/YAGO-Wikidata/small.csv` | `yago_dict.jsonl`, `wikidata_dict.jsonl` |
| ENVO–SWEET (ES) | `envo_sweet_qwen25_3b.yaml` | `experiments/dataset/OAEI/Biodiv/small.csv` | `envo_dict.jsonl`, `sweet_dict.jsonl` |
| MI–MatOnto (MM) | `mi_matonto_qwen25_3b.yaml` | `experiments/dataset/OAEI/MSE/MI-MatOnto/small.csv` | `mi_dict.jsonl`, `matonto_dict.jsonl` |
