# Benchmark Datasets for KROMA

## 1. Included Deterministic Validation Benchmark
`2_Dataset/OAEI/deterministic_bio_mini/` is included in this repository so the complete 14-step KROMA pipeline, ablations, and automated end-to-end validation can be executed deterministically without external downloads.
- `source_ontology.csv` / `target_ontology.csv`: 21-node (3-level) biomedical DAG taxonomies.
- `small.csv`: 30 labeled `(source, target)` alignment pairs (10 positive equivalents, 20 hard/cross-branch negatives).
- `2_Dataset/dictionaries/bio_src_dict.jsonl` & `bio_tgt_dict.jsonl`: concept metadata caches (`labels`, `parents`, `children`, `synonyms`, `definitions`).

## 2. Upstream OAEI Benchmark Tracks (Not Bundled)
The six OAEI tracks evaluated in the KROMA paper (`full.pdf`) are gitignored and not included in the upstream repository. To run them, download the OAEI alignment CSVs and dictionary JSONL caches and place them in either `experiments/dataset/OAEI/...` (original paths) or `2_Dataset/OAEI/...`:

| Track | Config Key | Expected Upstream Path | Dictionary Keys |
| :--- | :--- | :--- | :--- |
| Mouse–Human (MH) | `mouse_human` | `experiments/dataset/OAEI/Anatomy/anatomy-dataset/small.csv` | `mouse`, `human` |
| NCIT–DOID (ND) | `ncit_doid` | `experiments/dataset/OAEI/BioLLM/ncit-doid/small.csv` | `ncit`, `doid` |
| Nell–DBpedia (NDB) | `nell_dbpedia` | `experiments/dataset/OAEI/CommonKG/Nell-DBpedia/final.csv` | `nell`, `dbpedia` |
| YAGO–Wikidata (YW) | `yago_wikidata` | `experiments/dataset/OAEI/CommonKG/YAGO-Wikidata/small.csv` | `yago`, `wikidata` |
| ENVO–SWEET (ES) | `envo_sweet` | `experiments/dataset/OAEI/Biodiv/small.csv` | `envo`, `sweet` |
| MI–MatOnto (MM) | `mi_matonto` | `experiments/dataset/OAEI/MSE/MI-MatOnto/small.csv` | `mi2`, `matonto` |
