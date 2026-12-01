# KROMA Local — Faithful Local Adaptation Using Ollama

A faithful, fully offline-capable local adaptation of **KROMA: Ontology Matching with Knowledge Retrieval and Large Language Models** (ISWC 2025), replacing hosted cloud LLM APIs with verified local Ollama inference (`<= 4B` parameters).

## Scientific Attribution

- **Original Paper**: Lam Nguyen, Erika Barcelos, Roger French, and Yinghui Wu. *KROMA: Ontology Matching with Knowledge Retrieval and Large Language Models*. In *The Semantic Web — ISWC 2025*, LNCS, Springer, pp. 629–649. DOI: [10.1007/978-3-032-09527-5_34](https://doi.org/10.1007/978-3-032-09527-5_34) · arXiv: [2507.14032](https://arxiv.org/abs/2507.14032)
- **Original Repository**: [https://github.com/lamng3/kroma](https://github.com/lamng3/kroma) (preserved read-only under [ORIGINAL_KROMA_READONLY/](file:///Users/stefanapopa/Documents/8)%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/ORIGINAL_KROMA_READONLY))
- **License**: [CC BY 4.0](file:///Users/stefanapopa/Documents/8)%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/LICENSE)

## Project Structure

```text
RR2_KROMA_LOCAL_V2/
├── ORIGINAL_KROMA_READONLY/   # Read-only upstream KROMA reference (untouched)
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

## Requirements

- **OS**: macOS, Linux, or Windows 11
- **Python**: `>=3.13,<3.14` (`.venv` provisioned with Python `3.13.16`)
- **Ollama**: Local service at `http://localhost:11434`
- **Model Constraint**: Strict `4,000,000,000` parameter ceiling verified from Ollama `/api/show` `model_info["general.parameter_count"]`

## Supported Verified Local Models

Tested on this host (`Ollama v0.40.19`):

| Model | Verified Parameter Count | Status |
|---|---|---|
| `qwen2.5:3b` (default) | `3,085,938,688` (3.09B) | Eligible |
| `deepseek-r1:1.5b` | `1,777,088,000` (1.78B) | Eligible |
| `qwen3.5:4b` / `qwen3.5:4b-safety*` | `4,538,986,496` (4.54B) | Rejected (`> 4B`) |
| `gemma4:12b` | `12,382,568,756` (12.38B) | Rejected (`> 4B`) |
| `nomic-embed-text:latest` / `mxbai-embed-large:latest` | `136,727,040` / `334,092,288` | Rejected (embedding-only) |

## Quick Start

```bash
# 1. Setup environment (or run 1_SourceCode/scripts/setup_env.sh / .ps1)
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -e ".[dev]"

# 2. Verify Ollama and eligible <=4B models
.venv/bin/kroma check-ollama

# 3. Provision local SciBERT weights, NLTK words, OAEI tracks, and SPARQL snapshots
.venv/bin/python 1_SourceCode/scripts/provision_resources.py

# 4. Run tests
.venv/bin/pytest 3_Tests -v
```

## CLI Execution

```bash
# Fast demonstration dataset (12 pairs, offline mode, default tau=8.5)
.venv/bin/kroma run --dataset demo_small --model qwen2.5:3b

# OAEI benchmark using upstream method config layout
.venv/bin/kroma run --method_config kroma_scibert_mouse_human --llm ollama/qwen2.5-3b --max-pairs 40

# Ablations
.venv/bin/kroma run --method_config kroma_scibert_mouse_human_no_kr --llm ollama/qwen2.5-3b --max-pairs 40
.venv/bin/kroma run --method_config kroma_scibert_mouse_human_no_refinement --llm ollama/qwen2.5-3b --max-pairs 40
```

## GUI Launch

```bash
.venv/bin/kroma-gui
# or via script: ./1_SourceCode/scripts/run_gui.sh  (Windows: .\1_SourceCode\scripts\run_gui.ps1)
```

Open `http://127.0.0.1:8765/` in a browser. All GUI jobs invoke the real `MatchingRun` pipeline in a background worker and export CSV/JSON artifacts to `5_Build/`.
