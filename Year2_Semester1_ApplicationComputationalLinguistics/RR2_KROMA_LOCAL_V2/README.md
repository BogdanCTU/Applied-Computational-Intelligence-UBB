# KROMA Local — Faithful Local Adaptation Using Ollama

A faithful, fully offline-capable local adaptation of **KROMA: Ontology Matching with Knowledge Retrieval and Large Language Models** (ISWC 2025), replacing hosted cloud LLM APIs with verified local Ollama inference (`<= 4B` parameters).

## Scientific Attribution

- **Original Paper**: Lam Nguyen, Erika Barcelos, Roger French, and Yinghui Wu. *KROMA: Ontology Matching with Knowledge Retrieval and Large Language Models*. In *The Semantic Web — ISWC 2025*, LNCS, Springer, pp. 629–649. DOI: [10.1007/978-3-032-09527-5_34](https://doi.org/10.1007/978-3-032-09527-5_34) · arXiv: [2507.14032](https://arxiv.org/abs/2507.14032)
- **Original Repository**: [https://github.com/lamng3/kroma](https://github.com/lamng3/kroma) (preserved read-only under `kroma-main-original/`)
- **License**: [CC BY 4.0](LICENSE)

## Project Structure

```text
RR2_KROMA_LOCAL_V2/
├── kroma-main-original/       # Read-only upstream KROMA reference (untouched)
├── 1_SourceCode/              # Adapted KROMA package, Ollama provider, GUI, configs, scripts
├── 2_Database/                # Provisioned OAEI ontologies, datasets, dictionaries, knowledge snapshots
├── 3_Tests/                   # Automated unit, compatibility, and integration tests
├── 4_TemporalCache/           # Local SciBERT/NLTK weights, embedding caches, checkpoints, logs
├── 5_Build/                   # Persistent predictions, metrics, summaries, and expert-review CSVs
├── README.md
├── REPRODUCTION.md
├── DOCUMENTATION.md
├── DEVELOPMENT.md
├── pyproject.toml
├── requirements.txt
├── LICENSE
└── .gitignore
```
# KROMA Local

## 1. Research objective and attribution

KROMA Local evaluates whether pairs of concepts in two ontologies refer to the same entity or class. It adapts the original KROMA source for local Ollama inference and supports experiments on contextual retrieval, confidence-based decisions, and graph refinement.

The original work is *KROMA: Ontology Matching with Knowledge Retrieval and Large Language Models* by Lam Nguyen, Erika Barcelos, Roger French, and Yinghui Wu. It appears in *The Semantic Web – ISWC 2025*, LNCS 16140, pp. 629–649, DOI `10.1007/978-3-032-09527-5_34`. The adaptation retains the original attribution and CC BY 4.0 license. [Published chapter](https://link.springer.com/chapter/10.1007/978-3-032-09527-5_34) · [Preprint](https://arxiv.org/abs/2507.14032) · [Original repository](https://github.com/lamng3/kroma) · [License](LICENSE)

## 2. How matching works

1. **Load.** Read configured alignment CSVs, build source and target ontology graphs, and select labeled evaluation pairs and few-shot examples.
2. **Retrieve.** Combine SciBERT label embeddings and Node2Vec graph embeddings. Add context from ontology neighborhoods, dictionaries, and available knowledge snapshots.
3. **Decide.** Ask one chat model or a multi-agent debate to judge equivalence. The default acceptance threshold is `8.5` on a 0–10 scale. The pipeline queues uncertain decisions for expert review.
4. **Refine.** Apply accepted decisions to online graph refinement, compute periodic offline quotients, and persist predictions, metrics, and review records. Periodic refinement updates ranks while retaining the active adjacency.

The local adaptation uses Ollama by default, prepares resources for offline knowledge lookup, uses separate demonstration pools for the supplied datasets, and provides a browser GUI. The implemented benchmark evaluates the supplied labeled pairs. The published paper describes additional candidate selection and pruning semantics. [Technical reference](DEVELOPMENT_DOC.md#4-end-to-end-execution)

## 3. Project layout

| Directory | Contents |
|---|---|
| [`1_SourceCode/`](1_SourceCode/) | Python package, browser GUI, configuration, and Bash and PowerShell scripts |
| [`2_Database/`](2_Database/) | Alignment CSVs, ontologies, dictionaries, knowledge snapshots, and provenance |
| [`3_Tests/`](3_Tests/) | Unit, integration, and upstream compatibility tests |
| `4_TemporalCache/` | Provisioned model resources, embedding caches, checkpoints, and logs |
| `5_Build/` | Predictions, metric summaries, and expert-review CSVs |

The local upstream reference is normally at `kroma-main-original/`. Git ignores that directory, so a fresh clone may need a separate upstream checkout to run the compatibility test. The additional [`6_Scripts/`](6_Scripts/) folder contains launcher copies tied to the machine that generated them. Use the entry points installed into your own virtual environment.

## 4. Requirements, models, and datasets

Use CPython `>=3.13,<3.14`, a virtual environment, a local Ollama daemon, and enough disk space for the Python stack, Ollama model weights, and SciBERT. The stack includes PyTorch, Transformers, sentence-transformers, NumPy, SciPy, NetworkX, Node2Vec, NLTK, RDFLib, and SPARQLWrapper. The reproduction guide records the Python 3.13 dependency conflict and the tested Windows package versions. [Package metadata](pyproject.toml) · [Installation](REPRODUCTION.md#3-install-the-python-environment)

The shipped configurations use `qwen2.5:3b` by default and also support `deepseek-r1:1.5b`. KROMA checks the installed model's Ollama metadata at runtime. It requires a positive parameter count at or below **4,000,000,000** and rejects models explicitly identified as embedding-only. A tag containing `4b` does not establish eligibility. [Model setup](REPRODUCTION.md#4-install-start-and-verify-ollama)

The audited workspace contains the demonstration dataset (`demo_small`, 12 pairs) and six benchmark configurations with local inputs: Mouse–Human (1,000 pairs), NCIT–DOID (1,000), NELL–DBpedia (242), YAGO–Wikidata (592), ENVO–SWEET (1,000), and MI–MatOnto (588). ENVO–SWEET is present in the audited workspace but its CSVs and raw ontologies are absent from Git, so provision it in a fresh checkout. [Dataset inventory](DEVELOPMENT_DOC.md#6-datasets-and-knowledge-resources)

## 5. Quick start

Install and start Ollama, then run `ollama pull qwen2.5:3b` if that model is missing. Run the following from the project directory. Provisioning can regenerate datasets and provenance, so use a fresh research checkout when generating those resources. [Reproduction guide](REPRODUCTION.md)

**macOS and Linux**

Install `uv` to use the Bash setup script.

```bash
bash 1_SourceCode/scripts/setup_env.sh
source .venv/bin/activate
kroma check-ollama
python 1_SourceCode/scripts/provision_resources.py --tracks demo_small
kroma run --dataset demo_small --model qwen2.5:3b --offline --size full --no-resume
kroma-gui --host 127.0.0.1 --port 8765
```

**Windows 11 PowerShell with Python and pip**

Use your existing Python 3.13 `.venv`. If it is empty, install the runtime dependencies using the pip-only steps in the reproduction guide. The module commands work without activation or a `kroma-gui.exe` launcher. [Windows setup without uv](REPRODUCTION.md#32-windows-11-with-venv-and-pip)

```powershell
$env:PYTHONPATH = (Resolve-Path .\1_SourceCode).Path
.\.venv\Scripts\python.exe -m kroma.cli check-ollama --ollama-url http://127.0.0.1:11434
.\.venv\Scripts\python.exe -m gui.server --host 127.0.0.1 --port 8765 --ollama-url http://127.0.0.1:11434
```

The GUI opens at [http://127.0.0.1:8765/](http://127.0.0.1:8765/). It offers model and dataset selection, matching controls, live progress, detailed decisions, evaluation metrics, and CSV export. If the demo CSVs or SciBERT resources are missing, provision them before scoring. Start each independent CLI or GUI experiment with an empty matching checkpoint. [Provisioning](REPRODUCTION.md#5-provision-models-datasets-and-knowledge) · [Run isolation](REPRODUCTION.md#7-run-the-demonstration)

## 6. Validation status

On 1 December 2026 the suite passed **25 tests on Windows 11 with Python 3.13.16**. It uses test doubles for SciBERT and Ollama in the matching integration tests. A separate smoke check loaded real SciBERT and NLTK resources offline. Live Ollama was unreachable on the audited Windows host, so current CLI and GUI model execution remains unverified. The ConceptNet and DBpedia snapshots are empty, and the historical performance tables have no corresponding run files under `5_Build/`. [Reproduction guide](REPRODUCTION.md) · [Technical reference and results](DEVELOPMENT_DOC.md)
