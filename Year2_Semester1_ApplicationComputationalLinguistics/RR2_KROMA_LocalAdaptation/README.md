<div align="center">

# 🧭 KROMA (Python 3.13 + Local Ollama Adaptation)

**Ontology Matching with Knowledge Retrieval and Large Language Models**

[![ISWC 2025](https://img.shields.io/badge/ISWC-2025-b31b1b)](https://doi.org/10.1007/978-3-032-09527-5_34)
[![arXiv](https://img.shields.io/badge/arXiv-2507.14032-b31b1b)](https://arxiv.org/abs/2507.14032)
[![Manual](https://img.shields.io/badge/docs-manual-8b5cf6)](https://lamng3.com/kroma/)
[![Python](https://img.shields.io/badge/python-3.13-3b82f6)](pyproject.toml)
[![License: CC BY 4.0](https://img.shields.io/badge/license-CC%20BY%204.0-green.svg)](https://creativecommons.org/licenses/by/4.0/)

[⚡ Quick start (Local Ollama)](#-local-ollama--python-313-quick-start) · [✨ What it is](#-what-it-is) · [📊 Local Results](#-local-experimental-results-deterministic_bio_mini) · [🔧 Usage](#-usage) · [📝 Citation](#-citation)

</div>

<p align="center">
  <b>Lam Nguyen</b><sup>1</sup> &nbsp;&nbsp;&nbsp; <b>Erika Barcelos</b><sup>1</sup> &nbsp;&nbsp;&nbsp; <b>Roger French</b><sup>1</sup> &nbsp;&nbsp;&nbsp; <b>Yinghui Wu</b><sup>1</sup>
  <br>
  <sub><sup>1</sup>&nbsp;Case Western Reserve University · Original ISWC 2025 Framework, adapted for Python 3.13 &amp; local ≤4B Ollama inference</sub>
</p>

> [!NOTE]
> **Original Paper & Preserved Package:** The original `src/kroma/` package and [full.pdf](full.pdf) remain intact. All local Ollama adapters, Python 3.13 Node2Vec fallback, experiment manager, ablations, and documentation live under `1_Source/`, `2_Dataset/`, `3_Temporal/`, `4_Build/`, and `5_Documentation/`. See [VERSION_SUMMARY.md](VERSION_SUMMARY.md).

---

## ⚡ Local Ollama & Python 3.13 Quick Start

### 1. Create the virtual environment (Python 3.13)
```bash
uv venv --python 3.13 .venv
source .venv/bin/activate
```

### 2. Install dependencies
```bash
uv pip install -e ".[dev,models]"
```

### 3. Start Ollama
```bash
ollama serve
```

### 4. Download supported local models (verified ≤ 4B parameters)
```bash
ollama pull qwen2.5:3b         # 3.09B parameters (verified)
ollama pull deepseek-r1:1.5b   # 1.78B parameters (verified)
ollama pull nomic-embed-text   # Optional local embedding model (Mode G)
```

> [!IMPORTANT]
> **Strict ≤ 4B Parameter Verification:** KROMA verifies `general.parameter_count` via Ollama `/api/show` before inference. Models such as `qwen3.5:4b` (actual count: `4.54B`) and `gemma4:12b` (`12.38B`) are automatically rejected by `verify_model_parameter_limit`.

### 5. Check Ollama connectivity and model eligibility
```bash
.venv/bin/python -m 1_Source.application.cli check-ollama
.venv/bin/python -m 1_Source.application.cli list-models
```

### 6. Run an individual benchmark (Mode B on `deterministic_bio_mini`)
```bash
.venv/bin/python -m 1_Source.application.cli run \
  --config 1_Source/experiments/configs/deterministic_bio_mini/mode_B_calibrated_t75_qwen25_3b.yaml
```

### 7. Run ablation experiments (Modes B–H)
```bash
.venv/bin/python -m 1_Source.application.cli run-ablations \
  --configs-dir 1_Source/experiments/configs/deterministic_bio_mini \
  --pattern "mode_*.yaml"
```

### 8. Compare experimental results
```bash
.venv/bin/python -m 1_Source.application.cli compare
```

Comparison outputs are written to `4_Build/comparisons/local_experiments_comparison.csv`, `4_Build/comparisons/comparison_bundle.json`, and `4_Build/reports/experiment_comparison_report.md`.

---

## ✨ What it is

KROMA matches concepts across two ontologies using a 14-step retrieval-augmented and bisimilarity-refined pipeline:

1. **Load & Graph Init.** Alignment CSVs and taxonomy edges form merged DAGs $G_O = (C_s \cup C_t, E_s \cup E_t)$ with topological ranks (`compute_node_ranks`).
2. **Retrieve & Embed.** 2-hop neighborhoods and dictionary/SPARQL/ConceptNet ground sets enrich concepts; SciBERT text vectors (or local Ollama embeddings in Mode G) are fused with Node2Vec graph vectors and filtered by top-$k$ cosine similarity (measuring **Candidate Generation Recall** before LLM inference).
3. **Decide.** A verified `<= 4B` local Ollama LLM (or multi-agent debate in Mode H) outputs a strict JSON decision `{"answer": "YES"|"NO", "confidence": 0-10, "reason": "..."}` gated by a configurable confidence threshold.
4. **Refine & Evaluate.** Accepted decisions update equivalence classes via `online_refine` and periodic `offline_refine`; uncertain/low-confidence/conflicting pairs route to expert review; metrics, checkpoints, config snapshots, and model metadata are persisted for resume and comparison.

---

## 📊 Local Experimental Results (`deterministic_bio_mini`)

All runs below are real, locally executed `adapted_local_model_experiment` runs (not upstream OAEI numbers):

| Mode | Model | Embedder | Thresh | Cand. Recall | P | R | F1 | Time (s) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `B_local_kroma` | `qwen2.5:3b` (3.09B) | `huggingface:scibert` | 8.5 | 1.000 | 0.000 | 0.000 | 0.000 | 128.49 |
| `B_local_kroma_calibrated` | `qwen2.5:3b` (3.09B) | `huggingface:scibert` | 7.5 | 1.000 | 0.875 | 0.700 | **0.778** | 123.09 |
| `C_local_no_retrieval` | `qwen2.5:3b` (3.09B) | `huggingface:scibert` | 7.5 | 0.400 | 1.000 | 0.100 | 0.182 | 60.57 |
| `D_local_no_refinement` | `qwen2.5:3b` (3.09B) | `huggingface:scibert` | 7.5 | 1.000 | 0.875 | 0.700 | 0.778 | 96.16 |
| `E_local_no_retrieval_no_refinement` | `qwen2.5:3b` (3.09B) | `huggingface:scibert` | 7.5 | 0.400 | 1.000 | 0.100 | 0.182 | 49.23 |
| `F_local_alt_prompt` | `qwen2.5:3b` (3.09B) | `huggingface:scibert` | 7.5 | 1.000 | 0.000 | 0.000 | 0.000 | 114.93 |
| `G_local_alt_embeddings` | `qwen2.5:3b` (3.09B) | `ollama:nomic-embed-text` | 7.5 | 1.000 | 0.875 | 0.700 | **0.778** | 94.55 |
| `B_local_kroma` (`10 pairs`) | `deepseek-r1:1.5b` (1.78B) | `huggingface:scibert` | 8.5 | 1.000 | 0.000 | 0.000 | 0.000 | 183.71 |
| `H_local_debate_2A_2R` (`10 pairs`) | `qwen2.5:3b` + `deepseek-r1:1.5b` | `huggingface:scibert` | 7.5 | 1.000 | 1.000 | 0.800 | **0.889** | 292.74 |

See [5_Documentation/research/results_interpretation.md](5_Documentation/research/results_interpretation.md) and [4_Build/reports/experiment_comparison_report.md](4_Build/reports/experiment_comparison_report.md) for detailed analysis and paper-reported reference tables.

---

## 🔧 Usage & Documentation

- **Original KROMA CLI:** `.venv/bin/kroma --help` / `.venv/bin/python -m main --help`
- **Automated Tests:** `.venv/bin/pytest tests/ 1_Source/tests/ -v` (`34 passed`, including unit + live Ollama integration tests)
- **Architecture & Research Docs:**
  - [Implementation Assessment](5_Documentation/architecture/implementation_assessment.md)
  - [Local Adaptation Architecture](5_Documentation/architecture/local_adaptation_architecture.md)
  - [Paper-to-Code Mapping](5_Documentation/research/paper_to_code_mapping.md)
  - [Ollama Setup](5_Documentation/experiments/ollama_setup.md)
  - [Dataset Preparation](5_Documentation/experiments/dataset_preparation.md)
  - [Methodology](5_Documentation/experiments/methodology.md)
  - [Results Interpretation](5_Documentation/research/results_interpretation.md)

---

## 📝 Citation

```bibtex
@inproceedings{nguyen_2025_kroma,
    title={KROMA: Ontology Matching with Knowledge Retrieval and Large Language Models},
    author={Lam Nguyen and Erika Barcelos and Roger French and Yinghui Wu},
    booktitle={The Semantic Web -- ISWC 2025: 24th International Semantic Web Conference, Proceedings, Part I},
    series={Lecture Notes in Computer Science},
    publisher={Springer},
    pages={629--649},
    year={2025},
    doi={10.1007/978-3-032-09527-5_34},
}
```

## License

[CC BY 4.0](LICENSE). Copyright (c) 2025 Lam Nguyen, Erika Barcelos, Roger French, and Yinghui Wu.
