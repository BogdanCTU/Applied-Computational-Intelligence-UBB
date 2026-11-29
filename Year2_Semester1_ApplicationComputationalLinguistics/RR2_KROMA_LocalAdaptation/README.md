<div align="center">

# 🧭 KROMA (Python 3.13 + Local Ollama Adaptation)

**Ontology Matching with Knowledge Retrieval and Large Language Models**

[![ISWC 2025](https://img.shields.io/badge/ISWC-2025-b31b1b)](https://doi.org/10.1007/978-3-032-09527-5_34)
[![arXiv](https://img.shields.io/badge/arXiv-2507.14032-b31b1b)](https://arxiv.org/abs/2507.14032)
[![Manual](https://img.shields.io/badge/docs-manual-8b5cf6)](https://lamng3.com/kroma/)
[![Python](https://img.shields.io/badge/python-3.13-3b82f6)](pyproject.toml)
[![License: CC BY 4.0](https://img.shields.io/badge/license-CC%20BY%204.0-green.svg)](https://creativecommons.org/licenses/by/4.0/)

[📖 Full ACL Documentation](DOCUMENTATION.md) · [⚡ Quick start (Local Ollama)](#-local-ollama--python-313-quick-start) · [✨ What it is](#-what-it-is) · [📊 Local Results](#-local-experimental-results-deterministic_bio_mini) · [🔧 Usage](#-usage) · [📝 Citation](#-citation)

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

### 6. Run an individual experiment with isolated output roots
```bash
.venv/bin/python -m 1_Source.application.cli run \
  --config 1_Source/experiments/configs/phase11_oaei_benchmarks/batch1_baseline/05_yago_wikidata_B_qwen25_3b.yaml \
  --temporal-root 3_Temporal/phase11 --build-root 4_Build/phase11_oaei_benchmarks
```

### 7. Run leakage-free ablation suites (Modes B–H / Batch 1–3)
```bash
.venv/bin/python -m 1_Source.application.cli run-ablations \
  --configs-dir 1_Source/experiments/configs/phase10_mini_revalidation \
  --pattern "0[1-6]_*.yaml"
```

### 8. Generate Phase 12 structured comparison reports & independent audit
```bash
.venv/bin/python -m 1_Source.application.cli compare \
  --metrics-dir 4_Build/phase11_oaei_benchmarks/metrics \
  --comparisons-dir 4_Build/phase11_oaei_benchmarks/comparisons \
  --reports-dir 4_Build/phase11_oaei_benchmarks/reports
.venv/bin/python -m 1_Source.evaluation.phase12_analysis
```

Isolated Phase 10, Phase 11, and Phase 12 outputs are written to `4_Build/phase10_mini_revalidation/`, `4_Build/phase11_oaei_benchmarks/`, and `4_Build/phase12_analysis/` (historical Phase 5 files in `4_Build/{metrics,predictions,comparisons,reports}/` remain strictly untouched).

---

## ✨ What it is

KROMA matches concepts across two ontologies using a 14-step retrieval-augmented and bisimilarity-refined pipeline:

1. **Load & Graph Init.** Official OAEI OWL/RDF/TSV ontologies (`1_Source/application/oaei_converter.py`) and taxonomy edges form merged DAGs $G_O = (C_s \cup C_t, E_s \cup E_t)$ with topological ranks (`compute_node_ranks`).
2. **Retrieve & Embed.** 2-hop neighborhoods and OWL-derived dictionary ground sets enrich concepts; SciBERT text vectors (or chunked local Ollama `nomic-embed-text` embeddings in Mode G) are fused with Python 3.13 Node2Vec vectors and filtered by top-$k$ cosine similarity (separately reporting **Candidate Generation Recall@K** before LLM inference).
3. **Decide (Leakage-Free).** Unlabeled `PairRecord` objects are evaluated by a verified `<= 4B` local Ollama LLM (or order-independent debate in Mode H with `tie_policy="abstain"`) into strict JSON `{"answer": "YES"|"NO", "confidence": 0-10, "reason": "..."}` gated by a fixed reference or strictly disjoint held-out calibrated threshold.
4. **Refine & Verify.** Accepted/rejected decisions update equivalence classes via `online_refine` and periodic `offline_refine` without ground-truth access; metrics, bootstrap CIs, threshold-free `average_precision`, PR curves, SHA-256 manifests, and checkpoints are persisted and independently verified (`1_Source/evaluation/independent_verifier.py`).

---

## 📊 Experimental Results Overview

All result provenance categories remain strictly separated (`paper_reported` vs `historical_invalid_diagnostic` vs `phase10_leakage_free_mini` vs `phase11_oaei_benchmark`).

### A. Phase 11 Official OAEI Benchmarks (`qwen2.5:3b`, 200 blind test pairs/track, held-out 50-pair calibration)

| Track | Held-Out $\tau$ | Cand. Recall@25 | P | R | **F1** [95% CI] | Raw F1 | AP | Paper Llama-70B F1 | Retention |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `mouse_human` | 8.0 | 0.340 | 0.833 | 0.125 | **0.217** [0.050, 0.368] | 0.217 | 0.427 | 0.9494 | 22.9% |
| `ncit_doid` | 9.5 | 0.060 | 0.000 | 0.000 | **0.000** [0.000, 0.000] | 0.095 | 0.270 | 0.9863 | 0.0% |
| `envo_sweet` | 9.5 | 0.160 | 0.000 | 0.000 | **0.000** [0.000, 0.000] | 0.049 | 0.332 | 0.9200 | 0.0% |
| `mi_matonto` | 9.5 | 0.260 | 1.000 | 0.175 | **0.298** [0.130, 0.455] | 0.320 | 0.448 | 0.6125 | 48.6% |
| `yago_wikidata` | 8.0 | 0.700 | 0.903 | 0.700 | **0.789** [0.667, 0.886] | 0.789 | 0.757 | 0.9554 | **82.6%** |
| `nell_dbpedia` | 8.0 | 0.780 | 1.000 | 0.475 | **0.644** [0.473, 0.772] | 0.644 | 0.758 | 0.9708 | **66.3%** |
| **Macro Avg (6 Tracks)** | — | **0.383** | **0.623** | **0.246** | **0.325** | **0.352** | **0.499** | **0.8991** | **36.1%** |

### B. Phase 10 Leakage-Free Revalidation (`deterministic_bio_mini`, 30 pairs, zero-shot `@8.5`)
- `B_local_kroma_v2` (`qwen2.5:3b`): `Cand. Recall=1.000, AP=0.768, Raw F1=0.571, F1@8.5=0.000` (vs `C_no_retrieval_v2`: `Cand. Recall=0.300, AP=0.485, Raw F1=0.000`)
- `F_local_alt_prompt_v2` (`concise_structured`): `Cand. Recall=1.000, AP=0.935, F1@8.5=0.333` (`P=1.0, R=0.2`)
- `deepseek-r1:1.5b`: `AP=0.285, Raw F1=0.000, 5/23 invalid responses`; `H_debate_v2`: `AP=0.680, Raw F1=0.571, 488.0s`
- Historical pre-audit Phase 5 runs remain strictly quarantined under `4_Build/` (`historical_invalid_diagnostic`).

See [Final Research Report](5_Documentation/research/final_research_report.md), [Phase 12 Scientific Analysis](5_Documentation/experiments/phase12_scientific_analysis.md), and [OAEI Dataset Inventory](5_Documentation/datasets/oaei_dataset_inventory.md).

---

## 🔧 Usage & Documentation

- **Original KROMA CLI:** `.venv/bin/kroma --help` / `.venv/bin/python -m main --help`
- **Minimal Live-Demo GUI:** `./scripts/launch_gui.sh` (or `.venv/bin/python -m 1_Source.gui`, opens `http://127.0.0.1:8765/`) — see [Live Demo Guide](5_Documentation/user_guide/live_demo_guide.md)
- **Automated Tests:** `.venv/bin/pytest tests/ 1_Source/tests/ -v` (`46 passed`, including unit, converter, Phase 8 protocol, live Ollama, and GUI workflow tests)
- **Architecture & Research Docs:**
  - [Full Applied Computational Linguistics Documentation (25 Sections)](DOCUMENTATION.md)
  - [Project Overview & Results Report](5_Documentation/research/project_overview_and_results.md)
  - [Original Reimplementation Verification](5_Documentation/research/original_reimplementation_verification.md)
  - [Live Demo Guide](5_Documentation/user_guide/live_demo_guide.md)
  - [Final Research Report (28 Sections)](5_Documentation/research/final_research_report.md)
  - [Phase 12 Scientific Analysis](5_Documentation/experiments/phase12_scientific_analysis.md)
  - [Phase 10 Leakage-Free Mini Revalidation](5_Documentation/experiments/phase10_mini_revalidation.md)
  - [OAEI Dataset Inventory](5_Documentation/datasets/oaei_dataset_inventory.md)
  - [Phase 7 Audit](5_Documentation/experiments/phase7_experimental_validity_audit.md) & [Phase 8 Protocol Corrections](5_Documentation/experiments/phase8_protocol_correction.md)
  - [Implementation Assessment](5_Documentation/architecture/implementation_assessment.md) & [Local Adaptation Architecture](5_Documentation/architecture/local_adaptation_architecture.md)
  - [Paper-to-Code Mapping](5_Documentation/research/paper_to_code_mapping.md) & [Ollama Setup](5_Documentation/experiments/ollama_setup.md)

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
