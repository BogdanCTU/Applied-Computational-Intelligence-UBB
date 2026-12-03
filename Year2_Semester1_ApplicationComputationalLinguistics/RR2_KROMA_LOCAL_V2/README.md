# KROMA Local

Local adaptation of **KROMA: Ontology Matching with Knowledge Retrieval and Large Language Models** (ISWC 2025). Instead of calling cloud LLM APIs (OpenAI / TogetherAI), it runs locally with **Ollama** using verified models with at most **4B parameters**.

## Paper Attribution

- **Original Paper**: Lam Nguyen, Erika Barcelos, Roger French, and Yinghui Wu. *KROMA: Ontology Matching with Knowledge Retrieval and Large Language Models*. In *The Semantic Web — ISWC 2025*, LNCS 16140, Springer, pp. 629–649. DOI: [10.1007/978-3-032-09527-5_34](https://doi.org/10.1007/978-3-032-09527-5_34) · arXiv: [2507.14032](https://arxiv.org/abs/2507.14032)
- **Original Repository**: [https://github.com/lamng3/kroma](https://github.com/lamng3/kroma) (kept read-only in `kroma-main-original/`)
- **License**: [CC BY 4.0](LICENSE)

## How Matching Works

KROMA Local checks whether pairs of concepts from two ontologies refer to the same thing. Each run follows four main steps:

1. **Load**: Read the candidate CSV files, build source and target ontology graphs, and load separate few-shot examples from `demo_pool.csv`.
2. **Retrieve**: Combine 768-d **SciBERT** label embeddings with 128-d **Node2Vec** graph embeddings into 896-d vectors, then retrieve similar neighbor concepts from `VectorStore` along with parents, children, synonyms, and labels from local dictionaries and knowledge snapshots.
3. **Decide**: Ask a local Ollama chat model (or a multi-agent debate) to answer `Yes` or `No` with a confidence score from 0 to 10. Answers below the default threshold (`8.5`) or malformed replies are marked `uncertain` and queued for expert review.
4. **Refine**: Update equivalence classes with `online_refine`, run periodic `offline_refine` every 5 pairs, and save predictions, metrics, summaries, and expert-review CSVs.

## Project Layout

```text
RR2_KROMA_LOCAL_V2/
├── 1_SourceCode/              # Python package (kroma/), web GUI (gui/), configs, and scripts
├── 2_Database/                # Provisioned OAEI ontologies, dataset CSVs, dictionaries, and snapshots
├── 3_Tests/                   # Unit, compatibility, and integration tests
├── 4_TemporalCache/           # Local SciBERT/NLTK files, embedding caches, checkpoints, and logs
├── 5_Build/                   # Saved predictions, metrics, run summaries, and expert-review CSVs
├── 6_Scripts/                 # Launcher copies generated on an earlier machine
├── kroma-main-original/       # Read-only upstream KROMA reference (kept untouched)
├── README.md                  # Project overview and quick start
├── DOCUMENTATION.md           # Architecture, modules, and Ollama rules
├── PIPELINE_SOURCE.md         # File-by-file code walkthrough
├── REPRODUCTION.md            # Step-by-step setup and experiment guide
├── DEVELOPMENT.md             # Changelog, test summary, and run results
├── DEVELOPMENT_DOC.md         # Detailed technical reference
├── pyproject.toml
├── requirements.txt
└── LICENSE
```

> **Note on `6_Scripts/` and `kroma-main-original/`**: `6_Scripts/` contains wrapper copies pointing to an older `.venv` path from another machine, so run commands using your own `.venv` or the portable scripts in `1_SourceCode/scripts/`. `kroma-main-original/` is ignored by Git and kept only as a read-only reference for compatibility tests.

## Requirements, Models, and Datasets

- **Python**: CPython `3.13` (`>=3.13,<3.14`) in a virtual environment (`.venv`).
- **Key libraries**: PyTorch, Transformers, `sentence-transformers`, NumPy, SciPy, scikit-learn, NetworkX, Node2Vec, NLTK, RDFLib, and SPARQLWrapper. See [REPRODUCTION.md](REPRODUCTION.md#3-python-environment-setup) for the Python 3.13 Node2Vec/NumPy setup note.
- **Local LLM**: Ollama running locally (`http://127.0.0.1:11434`). Before running, KROMA checks `/api/show` to confirm the model is not embedding-only and has `<= 4,000,000,000` parameters (for example `qwen2.5:3b`, `deepseek-r1:1.5b`, or `phi4-mini:latest`). It never trusts the tag name alone (`qwen3.5:4b` is rejected because it actually has 4.54B parameters).
- **Datasets**:
  - `demo_small`: built-in 12-pair biomedical demo (plus 10 separate demo examples)
  - 6 OAEI-derived tracks: `mouse_human` (1,000 pairs), `ncit_doid` (1,000), `envo_sweet` (1,000), `mi_matonto` (588), `yago_wikidata` (592), and `nell_dbpedia` (242).

## Quick Start

Make sure Ollama is installed and running, and pull the default model with `ollama pull qwen2.5:3b`.

**macOS / Linux (Bash with `uv`)**

```bash
bash 1_SourceCode/scripts/setup_env.sh
source .venv/bin/activate
kroma check-ollama
python 1_SourceCode/scripts/provision_resources.py --tracks demo_small
kroma run --dataset demo_small --model qwen2.5:3b --offline --size full --no-resume
kroma-gui --host 127.0.0.1 --port 8765
```

**Windows 11 PowerShell (existing `.venv`)**

```powershell
$env:PYTHONPATH = (Resolve-Path .\1_SourceCode).Path
.\.venv\Scripts\python.exe -m kroma.cli check-ollama --ollama-url http://127.0.0.1:11434
.\.venv\Scripts\python.exe -m kroma.cli run --dataset demo_small --model qwen2.5:3b --offline --size full --no-resume
.\.venv\Scripts\python.exe -m gui.server --host 127.0.0.1 --port 8765 --ollama-url http://127.0.0.1:11434
```

Open [http://127.0.0.1:8765/](http://127.0.0.1:8765/) to use the browser GUI (model and dataset selection, run controls, live progress, decision table, metrics, and CSV export).

## Current Status

- **Automated tests**: All **25 tests** in `3_Tests/` pass on Windows 11 with Python 3.13 (unit, integration, and upstream compatibility tests; pipeline/Ollama integration tests use mocks so they run without a live Ollama server).
- **Saved local runs**: `5_Build/` holds two completed Windows `demo_small` runs (`qwen2.5:3b` with F1 = `0.6667`, and `phi4-mini:latest` with F1 = `0.9231`), along with local SciBERT weights and embedding caches in `4_TemporalCache/`.
- **Known gaps**: `conceptnet_snapshot.jsonl` and `dbpedia_sparql.jsonl` in `2_Database/knowledge/` are empty because the ConceptNet API returned HTTP 502 and DBpedia returned no sampled `skos:altLabel` entries during provisioning. Earlier 40-pair OAEI benchmark results were recorded on macOS and are summarized in [DEVELOPMENT.md](DEVELOPMENT.md) and [DEVELOPMENT_DOC.md](DEVELOPMENT_DOC.md).

## Documentation Guide

- [REPRODUCTION.md](REPRODUCTION.md) — Installation, Ollama setup, provisioning, CLI/GUI commands, and troubleshooting
- [DOCUMENTATION.md](DOCUMENTATION.md) — System architecture, pipeline diagram, and module overview
- [PIPELINE_SOURCE.md](PIPELINE_SOURCE.md) — Line-by-line walkthrough of how the code runs
- [DEVELOPMENT.md](DEVELOPMENT.md) — Changes from original KROMA, test summary, and run results
- [DEVELOPMENT_DOC.md](DEVELOPMENT_DOC.md) — Full technical and dataset reference
