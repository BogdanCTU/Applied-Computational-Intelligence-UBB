# KROMA Local Adaptation — Project Overview, Architecture, Methodology & Experimental Results

**Date:** 2026-11-29  
**Reference Framework:** L. Nguyen, E. Barcelos, R. French, and Y. Wu, *"KROMA: Ontology Matching with Knowledge Retrieval and Large Language Models"*, ISWC 2025 (`https://arxiv.org/abs/2507.14032`, `https://github.com/lamng3/kroma`)  
**Runtime Environment:** Python `3.13.16`, Ollama `0.40.19` (`<= 4B` parameters), Apple Silicon ARM64 (`16 GB` RAM)

---

## 1. Project Overview

### 1.1 Research Motivation
Modern automated ontology alignment systems increasingly pair graph/textual retrieval with Large Language Models (LLMs). While hosted 70B-parameter models (e.g., Llama-3.3-70B) and commercial APIs (e.g., GPT-4o-mini) deliver strong matching accuracy, they create substantial barriers for academic reproducibility and privacy-sensitive domains (such as healthcare or proprietary engineering schemas): external API endpoints change silently, cloud inference carries financial cost, and sensitive terminologies cannot leave local infrastructure.

### 1.2 Problem Addressed & Objective
This project evaluates whether **KROMA** (ISWC 2025) can be faithfully adapted to **Python 3.13** and executed strictly **locally via Ollama using language models with at most 4 billion parameters** (`<= 4,000,000,000` verified parameters). Specifically, we answer:

> *How much of KROMA's ontology-matching performance can be retained when replacing its hosted LLM with a locally executed model containing no more than 4 billion parameters, while preserving the original retrieval, embedding, and refinement methodology?*

### 1.3 Scope & Limitations
This work is a **scientific reimplementation and empirical evaluation**, not an algorithm-redesign effort to beat KROMA's published F1. Lower F1 from compact local models is an informative scientific outcome documenting the operational limits of sub-4B models under leakage-free evaluation. Key practical bounds include `<= 4B` quantized Ollama models, sequential local CPU/ARM64 execution across `N=250`-pair slices of all six OAEI tracks, and zero external web SPARQL calls at runtime.

---

## 2. Ontology Matching

### 2.1 Ontologies, Entities & Relations
An **ontology** formally models concepts within a domain as a graph $O = (C, E)$ where nodes $C$ are **classes** (e.g., *Heart Atrium* in mouse anatomy `MA_0000072`) and directed edges $E$ represent structural relationships—principally taxonomy inheritance (`rdfs:subClassOf`, linking *child* -> *parent* classes). Concepts additionally carry lexical metadata: canonical labels, alternative synonyms, and textual definitions.

### 2.2 Source, Target & Correspondences
Given a **source ontology** $O_s = (C_s, E_s)$ and a **target ontology** $O_t = (C_t, E_t)$ (for example, Mouse Anatomy vs NCI Human Anatomy, or Environment Ontology ENVO vs Earth-Science SWEET), **ontology matching** seeks the set of valid **correspondences** (an *alignment*) between conceptually identical entities $(c_s \in C_s, c_t \in C_t)$. This study evaluates binary **equivalence** relations ($c_s \equiv c_t$, represented as `1` for match and `0` for non-match).

### 2.3 Matching Evaluation Metrics
Predictions against a curated ground-truth alignment are counted as True Positives (`TP`), False Positives (`FP`), False Negatives (`FN`), and True Negatives (`TN`):
- **Precision** $P = \frac{\text{TP}}{\text{TP} + \text{FP}}$: fraction of predicted matches that are genuinely equivalent.
- **Recall** $R = \frac{\text{TP}}{\text{TP} + \text{FN}}$: fraction of true equivalences recovered by the system.
- **F1 Score** $\text{F1} = \frac{2PR}{P + R}$: harmonic mean of precision and recall.
- **Candidate Recall@K:** fraction of ground-truth positives surviving the fast embedding-based top-$k$ filter before LLM evaluation.
- **Average Precision (AP):** threshold-free ranking metric summarizing precision across all confidence score cutoffs (`0–10`).

---

## 3. Original KROMA

KROMA (*Ontology Matching with Knowledge Retrieval and Large Language Models*, ISWC 2025) contributes a hybrid neuro-symbolic matching pipeline designed to avoid prompting LLMs over every $O(|C_s| \times |C_t|)$ concept pair while enforcing global structural consistency:
1. **Structural Rank Initialization:** Merges source and target taxonomy graphs ($G_O = O_s \cup O_t$) and computes structural hierarchy ranks.
2. **Knowledge Retrieval:** Aggregates 2-hop structural neighborhoods (parents, children, grandparents, grandchildren, siblings) alongside external knowledge-base descriptions (dictionaries, SPARQL endpoints, ConceptNet).
3. **Joint Embeddings & Candidate Filtering:** Encodes concept descriptions with SciBERT (`768`-d `[CLS]` vectors) and taxonomy topology with `Node2Vec` (`128`-d vectors), retrieves top-$k$ candidate targets per source concept via cosine similarity, and supplies nearest RAG neighbors in the prompt.
4. **LLM Verification & Refinement:** Prompts an LLM to judge equivalence with numeric confidence (`0–10`, paper threshold `8.5`), updates structural equivalence blocks dynamically via **online refinement** (`online_refine`) and periodic **offline refinement** (`offline_refine`, bisecting/collapsing rank-consistent blocks), optionally conducts multi-agent debate, and routes low-confidence or rank-conflicting pairs to human/expert review.

---

## 4. Local Reimplementation

### 4.1 Why Local Execution & Strict `<= 4B` Enforcement
Local inference via **Ollama** enables deterministic, air-gapped execution at zero API cost and full model provenance (`digest`, quantization, exact parameter count). To test the boundary of compact consumer models, every generative model must pass `/api/show` verification enforcing `general.parameter_count <= 4,000,000,000`:
- **Eligible Models Verified Locally:** `qwen2.5:3b` (`3,085,938,688` = `3.09B`) and `deepseek-r1:1.5b` (`1,777,088,000` = `1.78B`).
- **Automatically Rejected Models:** `qwen3.5:4b` (`4,538,986,496` = `4.54B` despite `:4b` tag) and `gemma4:12b` (`12,382,568,756` = `12.38B`).

### 4.2 Python 3.13 & Pipeline Adaptations Preserving Original Behavior
- **Node2Vec Python 3.13 Fallback:** Upstream `node2vec` relies on `gensim`, which fails to build on Python 3.13 (`numpy<2.0`). We implemented a faithful Grover & Leskovec (2016) 2nd-order biased random walk + PyTorch Skip-Gram module (`1_Source/adapters/embeddings/node2vec_py313.py`) wired seamlessly via `ImportError` fallback inside `src/kroma/algorithms/node2vec.py`.
- **Upstream Runtime Bug & Leakage Corrections:** Preserving `src/kroma/` intact, `1_Source/application/local_pipeline.py` repairs upstream dimension/key mismatches (`896-d` vs `768-d`), fixes the `builder.py` child-map bug, connects `online_refine` equivalence context & bisimulation conflict deferrals into live matching, and eliminates dynamic test-label leakage (`_build_demos()`) plus test-set threshold tuning identified in our Phase 7 validity audit.

---

## 5. System Architecture

```mermaid
flowchart LR
    A["OAEI OWL/RDF/TSV & Dicts\n(2_Dataset/)"] --> B["Loader & Split Guard\n(PairRecord / LabeledPair)"]
    B --> C["2-Hop & Dict Retrieval\n(ConceptContext)"]
    B --> D["DAG Init & Offline Refine\n(src/kroma/algorithms)"]
    C --> E["SciBERT + Node2Vec (Py3.13)\n& VectorStore Top-K Filter"]
    E --> F["Held-Out Calibration\n(20% disjoint split)"]
    E --> G["Ollama Chat Adapter <=4B\n(JSON/XML Parser + Gate)"]
    F --> G
    D --> G
    G --> H["Online/Offline Refine\n(Equiv. Blocks & Conflicts)"]
    H --> I["Post-Hoc Evaluator & Reports\n(4_Build/ + Minimal Web GUI)"]
```

- **`src/kroma/` (Original Core):** Preserved algorithms (`node2vec.py`, `refinement.py`, `utils.py`), `VectorStore`, loaders, metrics (`calculate_metrics`), and cost/observer classes.
- **`1_Source/adapters/`:** Ollama HTTP chat/metadata/parser (`ollama/`), Python 3.13 Node2Vec, Ollama batch embeddings, and persistent `.npy` disk cache (`embeddings/`).
- **`1_Source/agents/`:** True 2-hop retrieval enrichment, `OntoMapper` single/debate matchers with order-independent `resolve_debate_votes()`, and structured prompt builders.
- **`1_Source/application/`:** YAML/JSON config loader, leakage-free `data_splits.py`, `oaei_converter.py`, `LocalKromaPipeline`, `ExperimentManager` (immutable SHA-256 artifacts), and CLI (`cli.py`).
- **`1_Source/evaluation/`:** Stage-separated `evaluator.py`, out-of-sample `calibration.py`, `independent_verifier.py`, and `phase12_analysis.py`.
- **`1_Source/gui/`:** Stdlib `ThreadingHTTPServer` web application calling `LocalKromaPipeline` cleanly in a background thread for live demonstrations.

---

## 6. Project Structure

| Directory | Contents & Responsibility | Upstream vs Adaptation |
| :--- | :--- | :--- |
| `src/kroma/` | Original ISWC 2025 repository source code & `full.pdf` | **Original** (preserved; minimal Py3.13/key fixes only) |
| `1_Source/` | Local Ollama adapters, 14-step leakage-free pipeline, OAEI converter, verifier, GUI, YAML configs, tests | **Adaptation-specific** |
| `2_Dataset/` | Official raw & converted OAEI benchmarks (`6` tracks), `dataset_manifest.json` files, OWL dictionaries, `deterministic_bio_mini` | **Data** (derived strictly from official OAEI downloads) |
| `3_Temporal/` | Persistent embedding cache (`cache/embeddings/`), historical Phase 5 checkpoints, isolated `phase10/`, `phase11/`, `gui_demo/` checkpoints/logs | **Runtime state** |
| `4_Build/` | Historical Phase 5 outputs (`57` untouched files), `phase10_mini_revalidation/`, `phase11_oaei_benchmarks/`, `phase12_analysis/`, `gui_demo/` | **Predictions, Metrics & Analysis** |
| `5_Documentation/` | Verification report, architecture/mapping docs, dataset inventory, Phase 7–12 experiment reports, this report, live demo guide | **Documentation** |
| `scripts/` | Setup scripts and executable GUI launcher (`scripts/launch_gui.sh`) | **Launchers** |

---

## 7. Application Functionalities

1. **Official Dataset Ingestion & Validation (`oaei_converter.py`):** Parses OWL/RDF ontologies and Alignment API `.rdf` / Bio-ML `.tsv` ground truth into canonical CSVs, dereferenced dictionaries, and verified SHA-256 manifests.
2. **Hybrid Embedding & Top-K Filtering:** Combines cached SciBERT (or chunked Ollama `nomic-embed-text`) vectors with Node2Vec structural embeddings to prune candidate pairs before LLM inference while logging full-reference `Candidate Recall@K`.
3. **Strict Local LLM Verification & Debate:** Executes `qwen2.5:3b` or `deepseek-r1:1.5b` in deterministic JSON mode (`temperature=0.0`), rejecting invalid parses safely (`0` never becomes a false match) and resolving multi-agent ties conservatively (`abstain`).
4. **Live Equivalence Refinement:** Runs `offline_refine` every `5` pairs and `online_refine` on confident decisions, surfacing structural peer hints without ever exposing ground-truth labels.
5. **Leakage-Free Calibration & Verification:** Partitions data deterministically into disjoint calibration/test splits (`DataLeakageError` enforced), recomputes all metrics independently (`independent_verifier.py`), and exposes all core workflows through a minimalist GUI (`./scripts/launch_gui.sh`).

---

## 8. Experimental Setup

- **Hardware / Software:** Apple Silicon `arm64`, macOS, `16 GB` unified RAM, Python `3.13.16`, PyTorch `2.15.0`, Transformers `5.24.1`, Ollama `0.40.19`.
- **LLM Models:** Primary `qwen2.5:3b` (`3.09B`); secondary `deepseek-r1:1.5b` (`1.78B`).
- **Embedding Models:** Primary `allenai/scibert_scivocab_uncased` (`768`-d); alternative `nomic-embed-text:latest` (`136.7M`).
- **Benchmarks Acquired & Evaluated (`2_Dataset/OAEI/`):**
  1. `mouse_human` (OAEI 2025 Anatomy — `2,744 / 3,304` full classes, `1,638 / 1,835` 2-hop exported, `1,516` full ref pairs)
  2. `ncit_doid` (OAEI Bio-ML 2024 Zenodo `13119437` — `15,762 / 8,465` full classes, `1,001 / 2,908` 2-hop exported, `4,686` full ref pairs; pairs drawn strictly from `refs_equiv/test.tsv` + `test.cands.tsv`)
  3. `envo_sweet` (MELT Biodiv 2023 — `6,566 / 4,526` full classes, `881 / 1,836` 2-hop exported, `804` unique ref pairs)
  4. `mi_matonto` (MSE-Benchmark `secondTestCase` — `545 / 847` full classes exported, `302` ref pairs)
  5. `yago_wikidata` (MELT CommonKG `yago-wikidata-v1-small` — `304 / 304` full classes exported, `0` `subClassOf` edges, `304` ref pairs)
  6. `nell_dbpedia` (MELT `nell-dbpedia-v1` ref + `SmallTestCase` — `134 / 137` full classes exported, `0` `subClassOf` edges, `129` ref pairs, `1` documented DBpedia typo)
- **Evaluation Protocol:** Zero-shot (`train_ratio=0.0`, `n_shot_demo=0`). Each OAEI track evaluates a deterministic (`seed=42`) `250`-pair benchmark (`50` official positives + `200` hard lexical/Bio-ML negatives), split `20%` (`50` pairs) for held-out confidence threshold selection (`{5.0..9.5}`) and `80%` (`200` pairs) for blind testing (`top_k=25`). Phase 10 additionally validates `8` comparable zero-shot runs on `deterministic_bio_mini` (`30` pairs, `top_k=5`, `tau=8.5`). All `57` pre-audit Phase 5 runs remain quarantined as `historical_invalid_diagnostic`.

---

## 9. Experimental Results

### 9.1 Phase 11 Official OAEI Benchmarks vs Original Paper Reference

> **Protocol Distinction:** Paper results (`full.pdf`) evaluate hosted 70B/GPT-4o-mini/3B/1.5B models on `1,000`-pair preprocessed CSVs with author candidate pools; local results evaluate verified `<= 4B` models under strict zero-shot `top_k=25` filtering and `200`-pair blind test splits. They are **not** numerically equivalent protocols.

| Track (Domain) | Local Cal. $\tau$ | Local Cand. Recall@25 | Local P | Local R | **Local F1** [95% CI] | Local Raw F1 | Local AP | Paper Llama-70B F1 | Paper Qwen-1.5B F1 | Local Retention vs 70B |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `mouse_human` (Anatomy) | 8.0 | 0.340 | 0.833 | 0.125 | **0.217** [0.050, 0.368] | 0.217 | 0.427 | 0.9494 | 0.8360 | 22.9% |
| `ncit_doid` (Biomed Disease) | 9.5 | 0.060 | 0.000 | 0.000 | **0.000** [0.000, 0.000] | 0.095 | 0.270 | 0.9863 | 0.9740 | 0.0% |
| `envo_sweet` (Biodiversity) | 9.5 | 0.160 | 0.000 | 0.000 | **0.000** [0.000, 0.000] | 0.049 | 0.332 | 0.9200 | 0.7980 | 0.0% |
| `mi_matonto` (Materials MSE) | 9.5 | 0.260 | 1.000 | 0.175 | **0.298** [0.130, 0.455] | 0.320 | 0.448 | 0.6125 | 0.6130 | 48.6% |
| `yago_wikidata` (CommonKG) | 8.0 | 0.700 | 0.903 | 0.700 | **0.789** [0.667, 0.886] | 0.789 | 0.757 | 0.9554 | 0.9550 | **82.6%** |
| `nell_dbpedia` (CommonKG) | 8.0 | 0.780 | 1.000 | 0.475 | **0.644** [0.473, 0.772] | 0.644 | 0.758 | 0.9708 | 0.9500 | **66.3%** |
| **Macro Avg (`6` Tracks)** | — | **0.383** | **0.623** | **0.246** | **0.325** | **0.352** | **0.499** | **0.8991** | **0.8543** | **36.1%** |
| **Micro Avg (`1,200` Test Pairs)** | — | — | **0.937** | **0.246** | **0.389** | — | — | — | — | — |

### 9.2 Controlled Ablations, Model Variants & Phase 10 Mini Revalidation
- **Retrieval Ablation (Phase 11):** Removing retrieval (`C_no_retrieval_oaei`) dropped `mouse_human` from `F1=0.217` -> `0.000` (`Cand. Recall: 0.340 -> 0.040`) and `mi_matonto` from `F1=0.298` -> `0.140`, while leaving `yago_wikidata` unchanged (`0.789 -> 0.789`, zero OWL definitions/synonyms/edges in CommonKG).
- **Refinement Ablation (Phase 11 & Phase 10):** Disabling refinement (`D_no_refinement`) gave `ΔF1 = 0.000` across every tested track (`mouse_human`, `mi_matonto`, `yago_wikidata`, mini) with `0` bisimulation conflict deferrals.
- **Model Capacity (`mi_matonto`, Phase 11):** `qwen2.5:3b` (`F1=0.298`, `AP=0.448`, `0/27` invalid JSON, `1.69 s/req`) outperformed `deepseek-r1:1.5b` (`F1=0.049`, `AP=0.320`, `10/27` invalid JSON, `15.25 s/req`).
- **Embeddings & Prompts:** `nomic-embed-text` nearly doubled `mi_matonto` candidate recall (`0.500` vs `0.260`, `AP: 0.696 vs 0.448`, `F1=0.298`) but hurt biomedical `mouse_human` (`0.000` vs `0.217` SciBERT). On zero-shot Phase 10 mini (`tau=8.5`), `concise_structured` lifted `F1@8.5` from `0.000 -> 0.333` (`AP=0.935`), whereas multi-agent debate (`3B + 1.5B`) cost `9.6x` wall time (`488.0s`) and lowered `AP` (`0.680` vs `0.768`).

---

## 10. Interpretation of Results

1. **Candidate Pruning Dominates Cross-Track Divergence:** Whenever candidates reached `qwen2.5:3b`, precision was consistently `0.833–1.000` (micro `0.937`, `59 TP, 4 FP`). The steep drop on `ncit_doid` (`Cand. Recall=0.06`), `envo_sweet` (`0.16`), and `mouse_human` (`0.34`) stems directly from concatenating unaligned `Node2Vec` embeddings trained independently on separate source/target DAGs onto SciBERT vectors before `top_k=25` selection. On flat CommonKG graphs (`0` edges -> zero Node2Vec noise), SciBERT alone yields `0.70–0.78` candidate recall and `0.644–0.789` F1 (`66%–83%` of 70B F1).
2. **Confidence Scale & Sparse Calibration:** `qwen2.5:3b` frequently assigns `conf = 8.0` to valid matches; held-out calibration unlocked `8.0` on `yago_wikidata` (`+0.456 F1` over `8.5`) and `nell_dbpedia` (`+0.311 F1`), whereas extreme pruning on `ncit_doid`/`envo_sweet` starved the 50-pair calibration fold of positives, causing tie-breaking to default to `9.5` and suppress valid `conf=8.0` matches (`Pharyngitis`, `alkane`).
3. **Sub-4B Semantic Limits:** Real prediction logs reveal expected small-model errors: rejecting `(Ar <-> Argon)` or `(sensory organ <-> Organ_of_the_Special_Sense)`, conflating `(trigeminal V nerve ophthalmic division <-> Trigeminal_Nerve)` or `(BusStation <-> bus_stop)`, and `deepseek-r1:1.5b` exhausting `1,024`-token limits inside `<think>` reasoning traces.

---

## 11. Limitations

- **Local Model Capacity:** Strict `<= 4B` ceiling restricts reasoning depth and structured JSON reliability (`1.5B` model failed 37% of `mi_matonto` JSON outputs).
- **Hardware & Runtime:** Sequential CPU/ARM64 evaluation (~1.7–4.1 s/req for 3B, ~15 s/req for 1.5B) required `250`-pair benchmark subsets and 2-hop scoping on large OWL graphs rather than full `1,000`-pair sweeps.
- **Candidate Alignment:** Upstream unaligned `Node2Vec` concatenation strongly limits Stage-7 recall on hierarchical ontologies.
- **No External KB Endpoints & Zero-Shot Only:** Live DBpedia/ConceptNet APIs and in-domain `train` demonstrations were excluded to enforce strict determinism and zero leakage.

---

## 12. Conclusion

We successfully verified, adapted, and executed KROMA's complete 14-stage ontology matching pipeline under Python 3.13 and local `<= 4B` Ollama models across all six official OAEI benchmark domains. Under strict leakage-free protocols, `qwen2.5:3b` achieves **`0.937` micro precision** (`0.389` micro F1, `0.325` macro F1), retaining **`66.3%–82.6%`** of Llama-3.3-70B performance on flat CommonKG schemas while exposing Stage-7 unaligned graph-embedding pruning and sparse calibration tie-breaking as the primary mechanisms governing local matching retention.

---

## 13. Live Demonstration

For academic presentations, run `./scripts/launch_gui.sh` (or `.venv/bin/python -m 1_Source.gui`) and open `http://127.0.0.1:8765/`. As detailed in [live_demo_guide.md](file:///Users/stefanapopa/Documents/8%29%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LocalAdaptation/5_Documentation/user_guide/live_demo_guide.md), an audience observes live Ollama health & `<= 4B` parameter enforcement (`qwen3.5:4b` rejected vs `qwen2.5:3b` accepted), dataset selection, non-blocking execution of `LocalKromaPipeline` (`deterministic_bio_mini` completes in ~35 s), evaluation metrics, matched pair reasons, and one-click CSV export saved to `4_Build/gui_demo/`.
