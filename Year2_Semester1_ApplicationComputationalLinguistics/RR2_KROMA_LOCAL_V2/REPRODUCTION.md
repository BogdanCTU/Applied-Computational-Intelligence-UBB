# REPRODUCTION.md — Exact Reproduction Guide

## 1. Environment Setup

**macOS / Linux (Bash)**:
```bash
./1_SourceCode/scripts/setup_env.sh
```

**Windows 11 (PowerShell)**:
```powershell
.\1_SourceCode\scripts\setup_env.ps1
```

This creates `.venv/` on Python 3.13 and installs `kroma-local` in editable mode along with `pytest` (`setuptools>=68,<81` is pinned so upstream `node2vec` operates cleanly on Python 3.13).

## 2. Ollama Installation & Model Provisioning

Install Ollama from [https://ollama.com](https://ollama.com), ensure the daemon is listening on `http://localhost:11434`, and pull the verified `<= 4B` models:

```bash
ollama pull qwen2.5:3b
ollama pull deepseek-r1:1.5b
.venv/bin/kroma check-ollama
```

`qwen2.5:3b` (`3,085,938,688` parameters) is the default model. Models exceeding `4,000,000,000` parameters (such as `qwen3.5:4b` at `4,538,986,496`) or lacking verifiable `general.parameter_count` metadata are rejected automatically.

## 3. Dataset, Model & Knowledge Provisioning

Run once with internet access to download SciBERT (`allenai/scibert_scivocab_uncased`), NLTK `words`, all six OAEI benchmark tracks, and local knowledge snapshots:

```bash
./1_SourceCode/scripts/provision.sh
# Windows: .\1_SourceCode\scripts\provision.ps1
```

Provisioned provenance is recorded in [2_Database/provenance.json](file:///Users/stefanapopa/Documents/8)%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/2_Database/provenance.json):

- `mouse_human`: OAEI 2019 Anatomy (`anatomy-dataset.zip`) — 2,739 / 3,299 classes, 1,000 eval pairs, 16 demo pairs
- `ncit_doid`: HuggingFace `OAEI-ML/bio-ml` `NCIT-DOID` + DOID OWL + NCIT SPARQL labels — 508 / 14,741 classes, 1,000 eval pairs, 16 demo pairs
- `envo_sweet`: OAEI 2018 Biodiv (`biodiv.zip`) — 7,057 / 4,587 classes, 1,000 eval pairs, 16 demo pairs
- `mi_matonto`: `sciknoworg/OntoAligner` `assets/MI-MatOnto` — 544 / 1,055 classes, 588 eval pairs, 16 demo pairs
- `nell_dbpedia`: `OmaimaFallatah/KnowledgeGraphsDataSet/SmallTestCase` — 5,187 / 4,646 classes, 242 eval pairs, 16 demo pairs
- `yago_wikidata`: `OmaimaFallatah/YagoWikiData/smallYWtestCase` — 8,368 / 9,144 classes, 592 eval pairs, 16 demo pairs
- `demo_small`: Deterministic local biomedical demonstration dataset (15 / 16 classes, 12 eval pairs, 10 demo pairs)

## 4. Offline Execution

After provisioning, matching defaults to `KROMA_OFFLINE=1`, loading SciBERT from `4_TemporalCache/models/scibert/`, NLTK `words` from `4_TemporalCache/models/nltk_data/`, dictionaries from `2_Database/dictionaries/`, and SPARQL/ConceptNet snapshots from `2_Database/knowledge/`. Only localhost Ollama HTTP calls (`127.0.0.1:11434`) occur at runtime.

## 5. Automated Testing

```bash
./1_SourceCode/scripts/run_tests.sh
# or: .venv/bin/pytest 3_Tests -v
```

## 6. Benchmark & Ablation Reproduction

All experiments below use the KROMA paper defaults (`τ = 8.5`, `temperature = 0.3`, `seed = 42`, `n_shot = 5`):

```bash
# Demo dataset
KROMA_OFFLINE=1 .venv/bin/kroma run --dataset demo_small --model qwen2.5:3b --no-resume
KROMA_OFFLINE=1 .venv/bin/kroma run --dataset demo_small --model deepseek-r1:1.5b --no-resume
KROMA_OFFLINE=1 .venv/bin/kroma run --method_config kroma_scibert_demo_small_debate_2A_3R --llm ollama/debate --debate --max-pairs 4 --no-resume

# Six OAEI benchmark tracks (40-pair evaluation slice)
for track in mouse_human mi_matonto nell_dbpedia yago_wikidata envo_sweet ncit_doid; do
  KROMA_OFFLINE=1 .venv/bin/kroma run --method_config "kroma_scibert_${track}" --llm ollama/qwen2.5-3b --max-pairs 40 --no-resume
done

# Ablation experiments on Mouse-Human (40 pairs)
KROMA_OFFLINE=1 .venv/bin/kroma run --method_config kroma_scibert_mouse_human_no_kr --llm ollama/qwen2.5-3b --max-pairs 40 --no-resume
KROMA_OFFLINE=1 .venv/bin/kroma run --method_config kroma_scibert_mouse_human_no_refinement --llm ollama/qwen2.5-3b --max-pairs 40 --no-resume
```

Omit `--max-pairs 40` to run the full candidate split (`--size full`, up to 1,000 pairs).

## 7. GUI Execution

```bash
.venv/bin/kroma-gui --host 127.0.0.1 --port 8765
```
