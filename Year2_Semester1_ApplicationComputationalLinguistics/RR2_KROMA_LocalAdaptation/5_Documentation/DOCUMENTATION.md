# Technical Documentation — Local LLM Ontology Matching

> **Python 3.13 Reimplementation Using Local Ollama Language Models ($\le 4\text{B}$ Parameters)**

---

## 1. Project Overview and Research Objective

**Ontology matching** identifies pairs of concepts across independently authored schemas or knowledge graphs that denote the same real-world entity (for instance, `heart atrium` in a mammalian anatomy ontology and `Cardiac_Atrium` in a clinical terminology). Combining structural graph embeddings, textual representations, retrieval-augmented neighborhoods, confidence-gated Large Language Model (LLM) inference, and taxonomic refinement allows automated systems to resolve synonyms and cross-branch relations beyond simple string overlap.

This repository provides a compact, self-contained, cross-platform (**macOS, Linux, and Windows 11**) **Python 3.13** local implementation that executes exclusively through local **Ollama** models capped at **at most 4 billion parameters ($\le 4\text{B}$)** (`qwen2.5:3b`, `deepseek-r1:1.5b`). Running locally ensures full data privacy, zero API costs, and deterministic reproducibility across operating systems.

**Central Research Question:**
*How much ontology-matching performance can be achieved and diagnosed using a compact local LLM ($\le 4\text{B}$ parameters) combined with retrieval, structural/textual embeddings, calibrated confidence thresholding, and taxonomic refinement under a strict leakage-free zero-shot protocol?*

---

## 2. Ontology Matching & Applied Computational Linguistics Concepts

| Concept | Definition & Role in This Implementation |
| :--- | :--- |
| **Ontology (`OWL` / `RDF`)** | A formal domain model containing classes/concepts, taxonomic `subClassOf` hierarchies, labels, synonyms, and definitions. |
| **Ontology Alignment** | A set of correspondence tuples $(e_s, e_t, \equiv, c)$ linking source concept $e_s$ and target concept $e_t$ with semantic equivalence $\equiv$ and confidence $c \in [0, 10]$. |
| **Synonymy & Lexical Gap** | Equivalent concepts frequently share zero surface tokens (`Cushing Disease` vs `ACTH-secreting pituitary adenoma`, `Au` vs `Gold Atom`). |
| **Distributional & Structural Embeddings** | Dense vectors (`SciBERT` `768-d` or `nomic-embed-text` `768-d`, fused with `128-d` `Node2Vec`) map grounded concept descriptions and graph positions into a unified similarity space. |
| **Retrieval-Augmented Context (RAG)** | Grounding opaque IDs with 2-hop parent/child neighbors (`subClassOf`), synonyms, definitions, and top-$k$ candidate pruning (`CandRec@k`) before prompting. |
| **Confidence-Gated Classification** | Models output `{"answer": "YES"|"NO", "confidence": 0–10, "reason": ...}`; `answer = YES` with $c \ge \tau$ is `accepted`, $c < \tau$ becomes `uncertain`, and `NO` or unparseable output becomes `rejected`. |
| **Taxonomic Refinement** | Bisimulation-inspired `offline_refine` and `online_refine` ([`refinement.py`](../1_Source/core/refinement.py)) merge compatible equivalence blocks and flag structural conflicts. |
| **Leakage-Free Evaluation** | Strict disjointness (`DataLeakageError`) across any demonstration, held-out calibration (`50` pairs), and blind test (`200` pairs) partitions. |

---

## 3. System Architecture and Execution Pipeline

All implementation logic lives inside [`1_Source/`](../1_Source/), executing cleanly via [`LocalKromaPipeline.execute()`](../1_Source/application/local_pipeline.py):

```mermaid
flowchart TD
    A["1. Config & <=4B Model Check<br/>(config.py, metadata.py)"] --> B["2. Leakage-Free Split Isolation<br/>(data_splits.py: Cal / Blind Test)"]
    B --> C["3. Load Ontologies & 2-Hop Context<br/>(retrieval.py, oaei_converter.py)"]
    C --> D["4. Text + Node2Vec Embeddings & Cache<br/>(core/providers.py, node2vec_py313.py)"]
    D --> E["5. Top-k Cosine Candidate Pruning<br/>(core/vector_store.py)"]
    E --> F["6. Zero-Shot Local Ollama Inference<br/>(ollama/provider.py + parser.py)"]
    F --> G["7. Confidence Gate & Debate Tie Policy<br/>(matcher.py, calibration.py)"]
    G --> H["8. Online & Offline Refinement<br/>(core/refinement.py)"]
    H --> I["9. Blind Evaluation & Verification<br/>(evaluator.py, independent_verifier.py)"]
```

### Package Layout (`1_Source/`)
- **`1_Source/core/`:** Self-contained domain engine (`providers.py` for HuggingFace CLS pooling and backend registry; `embeddings.py` for `Node2Vec` fusion; `refinement.py` for DAG rank & bisimilarity refinement; `vector_store.py`, `loader.py`, `scoring.py`, `runtime.py`).
- **`1_Source/adapters/`:** Local Ollama `/api/chat` client, strict parameter verification (`/api/show`), brace-balanced JSON/XML parser (`<think>` stripping), batched Ollama embeddings (`batch_size=32`, `truncate=True`), Python 3.13 pure-PyTorch `Node2Vec`, and `.npy` disk caching.
- **`1_Source/agents/`:** 2-hop structural + dictionary grounding (`retrieval.py`), `standard` / `concise_structured` prompt templates (`prompts.py`), threshold gating, and order-independent debate resolution (`"abstain"`, `"reject"`, `"confidence_weighted"`).
- **`1_Source/application/`:** `LocalKromaPipeline` (with `execute()` `try ... finally:` cleanup releasing `tracemalloc` and file handles), YAML/JSON config loader, `cli.py`, split isolation (`data_splits.py`), experiment/checkpoint tracker (`ExperimentManager` using `logging.FileHandler(..., delay=True)` and `.close()` to prevent Windows file locks), and OAEI OWL/RDF/TSV normalizer (`oaei_converter.py`).
- **`1_Source/evaluation/`:** Held-out threshold calibration (`calibration.py`), full-denominator metrics, PR curves & cross-platform peak RSS memory (`evaluator.py`, using POSIX `resource` on macOS/Linux and Win32 `ctypes` `GetProcessMemoryInfo` on Windows), comparison/ablation/bootstrap scripts (`comparison.py`, `benchmark_analysis.py`), and metric recomputation verifier (`independent_verifier.py`).
- **`1_Source/gui/`:** Zero-dependency stdlib `ThreadingHTTPServer` web interface (`app.py`) with cross-platform `/api/open-output` support (`open` on macOS, `os.startfile` on Windows, `xdg-open` on Linux).
- **`1_Source/scripts/`:** Cross-platform environment installers (`setup.sh` for macOS/Linux/Git Bash, `setup.ps1` for Windows PowerShell with `uv` + `pip` fallback) and GUI launchers (`launch_gui.sh`, `launch_gui.ps1`).
- **`1_Source/experiments/configs/`:** Pinned YAML configs under `deterministic_bio_mini/` and `oaei_benchmarks/`.
- **`1_Source/tests/`:** `38` automated unit, converter, protocol-integrity, cross-platform memory (`test_cross_platform_peak_memory_mb`), dynamic `>4B` live Ollama integration, and GUI workflow tests (`utf-8` explicit I/O).

---

## 4. Compact 5-Folder Repository Structure

```text
RR2_KROMA_LocalAdaptation/
├── README.md                          # Project summary and Quick Start
├── REPRODUCTION.md                    # Complete reproduction guide
├── pyproject.toml / requirements.txt  # Python 3.13 project spec and dependencies
├── 1_Source/                          # Implementation, scripts, YAML configs & test suite
├── 2_Dataset/                         # Normalized benchmarks & JSONL ground-text dictionaries
├── 3_Temporal/cache/embeddings/       # Precomputed SciBERT & Nomic embedding caches
├── 4_Build/
│   ├── mini_benchmark/                # Mini benchmark metrics & predictions
│   ├── oaei_benchmarks/               # 6-track OAEI baseline, ablation & variant outputs
│   └── analysis/                      # Consolidated CSV/JSON metrics & CI tables
└── 5_Documentation/DOCUMENTATION.md   # This technical manual
```

---

## 5. Local Models, Embeddings, Retrieval & Refinement

- **Strict $\le 4\text{B}$ Verification ([`metadata.py`](../1_Source/adapters/ollama/metadata.py)):** Queries Ollama `POST /api/show` before running prompts and rejects any model exceeding `DEFAULT_MAX_PARAMETERS = 4_000_000_000` (or lacking verifiable size metadata).
- **Local Chat LLMs:**
  - `qwen2.5:3b` (`~3.09B` parameters, `Q4_K_M`): reliable structured JSON adherence (`0` invalid parses on `deterministic_bio_mini`, `~1.7–2.4 s/req`).
  - `deepseek-r1:1.5b` (`~1.78B` parameters, `Q4_K_M`): `<think>` chain-of-thought inflates runtime (`8.3–15.3 s/req`) and causes JSON truncation (`37%` invalid responses on `mi_matonto`).
- **Text & Graph Embeddings:**
  - `allenai/scibert_scivocab_uncased` (`768-d`, CLS pooling) or optional local `nomic-embed-text:latest` (`768-d`, Ollama `/api/embed` chunks of `32`).
  - Pure-PyTorch 2nd-order biased `Node2Vec` (`128-d`, $p, q$, Skip-Gram Negative Sampling) concatenated onto text embeddings (`896-d` combined vector) and indexed via `VectorStore`.
- **2-Hop Retrieval & Taxonomic Refinement:** Expands parents, children, grandparents, grandchildren, and siblings per class; `online_refine` and `offline_refine` track `affected_pairs` without ground-truth exposure.

---

## 6. Datasets (`2_Dataset/`)

The three largest ontologies use deterministic 2-hop neighborhood scoping around stratified `250`-pair benchmarks (`50` calibration / `200` blind test); the smaller tracks export full ontologies. Normalized files reside in `2_Dataset/OAEI/` alongside JSONL caches in `2_Dataset/dictionaries/` and provenance manifests (`dataset_manifest.json`).

| Track | Domain | Full Classes (Src / Tgt) | Exported Classes (Src / Tgt) | Taxonomic Edges (Src / Tgt) | Ref Positives | Eval Split |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **`deterministic_bio_mini`** | Synthetic Biomedical Micro-Graph | `21 / 21` | `21 / 21` | `20 / 20` | `10` | `30` pairs (`10` pos / `20` neg) |
| **`mouse_human`** | OAEI Anatomy | `2,744 / 3,304` | `1,638 / 1,835` | `1,650 / 2,126` | `1,516` | `50` cal + `200` blind test |
| **`ncit_doid`** | Bio-ML Neoplasms | `15,762 / 8,465` | `1,001 / 2,908` | `1,290 / 3,278` | `4,686` | `50` cal + `200` test (`refs_equiv/test`) |
| **`envo_sweet`** | Biodiv Environment | `6,566 / 4,526` | `881 / 1,836` | `942 / 2,230` | `804` | `50` cal + `200` blind test |
| **`mi_matonto`** | Materials Science | `545 / 847` | `545 / 847` | `561 / 853` | `302` | `50` cal + `200` blind test |
| **`yago_wikidata`** | CommonKG | `304 / 304` | `304 / 304` | `0 / 0` | `304` | `50` cal + `200` blind test |
| **`nell_dbpedia`** | CommonKG (`SmallTestCase`) | `134 / 137` | `134 / 137` | `0 / 0` | `129` | `50` cal + `200` blind test |

---

## 7. Evaluation Metrics & Experimental Results

### Metrics Definition ([`evaluator.py`](../1_Source/evaluation/evaluator.py))
- **Precision ($P = \frac{\text{TP}}{\text{TP}+\text{FP}}$), Recall ($R = \frac{\text{TP}}{\text{TP}+\text{FN}}$), F1 ($F_1 = \frac{2PR}{P+R}$):** Recall and F1 count **all** blind test positives in the denominator ($\text{FN} = \text{FN}_{\text{pruned}} + \text{FN}_{\text{eval}}$).
- **Candidate Recall ($\text{CandRec}@k$):** Share of test positives surviving Stage-5 pruning (`top_k`), bounding maximum achievable Recall.
- **Raw F1 vs. Calibrated F1 ($\tau^*$):** Pre-threshold accuracy vs post-threshold accuracy at $\tau^* \in [5.0, 9.5]$ selected on the disjoint `50`-pair calibration split (ties broken descending).
- **Average Precision (AP) & Bootstrap 95% CI:** Threshold-free ranking metric and `1,000`-resample F1 confidence bounds.

### Local OAEI Benchmark Results (`qwen2.5:3b`, `top_k=25`, [`per_track_comparison.csv`](../4_Build/analysis/per_track_comparison.csv))

| OAEI Track | Held-Out $\tau^*$ | CandRec@25 | TP / FP / FN | Precision | Recall | Calibrated F1 (`95% CI`) | Raw F1 | AP | Latency (`ms/req`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`mouse_human`** | `8.0` | `0.340` | `5 / 1 / 35` | `0.833` | `0.125` | `0.217` (`[0.050, 0.368]`) | `0.217` | `0.427` | `1,895.1` |
| **`ncit_doid`** | `9.5` | `0.060` | `0 / 0 / 40` | `0.000` | `0.000` | `0.000` (`[0.000, 0.000]`) | `0.095` | `0.270` | `2,362.3` |
| **`envo_sweet`** | `9.5` | `0.160` | `0 / 0 / 40` | `0.000` | `0.000` | `0.000` (`[0.000, 0.000]`) | `0.049` | `0.332` | `2,109.0` |
| **`mi_matonto`** | `9.5` | `0.260` | `7 / 0 / 33` | `1.000` | `0.175` | `0.298` (`[0.130, 0.455]`) | `0.320` | `0.448` | `1,689.1` |
| **`yago_wikidata`** | `8.0` | `0.700` | `28 / 3 / 12` | `0.903` | `0.700` | **`0.789`** (`[0.667, 0.886]`) | `0.789` | `0.757` | `1,709.7` |
| **`nell_dbpedia`** | `8.0` | `0.780` | `19 / 0 / 21` | `1.000` | `0.475` | **`0.644`** (`[0.473, 0.772]`) | `0.644` | `0.758` | `2,105.8` |

### Aggregates & Ablations ([`aggregate_summary.csv`](../4_Build/analysis/aggregate_summary.csv))
- **Macro Average (`6` OAEI Tracks):** `P = 0.623`, `R = 0.246`, **`F1 = 0.325`**, `Raw F1 = 0.352`, `AP = 0.499`.
- **Micro Average (`6` OAEI Tracks, `59 TP / 4 FP / 181 FN`):** **`P = 0.937`**, `R = 0.246`, **`F1 = 0.389`**.
- **KG & Materials Subset (`mi_matonto`, `yago_wikidata`, `nell_dbpedia`):** Macro `P = 0.968`, `R = 0.450`, **`F1 = 0.577`**.
- **No Retrieval (`C`):** `mouse_human` drops `0.217 -> 0.000` (`CandRec 0.34 -> 0.04`); `mi_matonto` drops `0.298 -> 0.140`; `yago_wikidata` stays `0.789`.
- **No Refinement (`D`):** `ΔF1 = 0.000` (`affected_pairs = 0`) across `mouse_human`, `mi_matonto`, and `yago_wikidata`.
- **Nomic Embeddings (`G`):** `mi_matonto` `CandRec` jumps `0.260 -> 0.500` (`AP 0.448 -> 0.696`), while `mouse_human` drops `0.340 -> 0.040`.
- **`deepseek-r1:1.5b` (`mi_matonto`):** F1 drops to `0.049` with `10/27` (`37.0%`) invalid JSON responses and `15,252.4 ms/req` latency.

### Interpretation & Limitations
1. **High Local Precision (`93.7%` micro-precision):** Compact `3B` instruction-tuned inference emits very few false positives (`4` across `1,200` OAEI test pairs).
2. **Unaligned Separate `Node2Vec` Pruning:** Calling `compute_combined_embeddings()` independently on source and target node sets appends unaligned `128-d` DAG vectors onto `768-d` `SciBERT`, degrading candidate recall (`0.060–0.340`) on hierarchical ontologies (`561–3,278` edges) while flat `0`-edge KG schemas (`yago_wikidata`, `nell_dbpedia`) produce all-zero structural embeddings and let `SciBERT` rank cleanly (`0.700–0.780` `CandRec`).
3. **Sparse Calibration Tie-Fallback (`τ* = 9.5`):** When low candidate recall starves calibration positives (`ncit_doid`, `envo_sweet`), descending tie resolution selects `9.5`, suppressing valid `conf = 8.0` matches (`Pharyngitis <-> pharyngitis`, `alkane <-> Alkane`).
4. **Scoped Local Evaluation:** Largest three ontologies use 2-hop subgraphs and `250`-pair benchmarks rather than full quadratic cross-products (`seed=42`, `temperature=0.0`). See [`REPRODUCTION.md`](../REPRODUCTION.md) for setup and execution steps.

---

## 8. Differences from the Original KROMA Implementation

| Dimension | Original KROMA (`ISWC 2025`) | This Local Reimplementation (`1_Source/`) |
| :--- | :--- | :--- |
| **LLM Backend** | Hosted cloud APIs (`TogetherAI`, `OpenAI`; `70B` models) | Local Ollama `/api/chat` strictly capped at `<= 4B` parameters (`metadata.py`) |
| **Core & Python 3.13 Engine** | Upstream `kroma` package + `gensim`/`node2vec` (no Python 3.13 wheels) | Clean-room `1_Source/core/` + pure-PyTorch `Node2Vec` + optional local `nomic-embed-text` |
| **Leakage & Split Controls** | Shared demo/eval retrieval and unsplit threshold evaluation | Zero-shot default, strict disjoint splits (`DataLeakageError`), and held-out calibration holdout |
| **Debate & Parser** | Insertion-order tie handling | Explicit deterministic tie policy (`"abstain"`, `"reject"`, `"confidence_weighted"`) and safe JSON/XML parser |
| **Runtime & Portability** | Python `<3.13`, macOS/Linux oriented | Python `3.13` across **macOS, Linux, and Windows 11** (`setup.sh` / `setup.ps1`, POSIX + Win32 RSS, delayed/closed log handles) |
| **Demo Interface** | CLI scripts | Zero-dependency stdlib `ThreadingHTTPServer` web GUI (`launch_gui.sh` / `launch_gui.ps1`, cross-platform output-folder open) |

---

## 9. Scientific Attribution & Clean-Room Status

- **Original KROMA Method & Repository:** Based on the methodology introduced by Lam Nguyen, Erika Barcelos, Roger French, and Yinghui Wu in *"KROMA: Ontology Matching with Knowledge Retrieval and Large Language Models"*, *The Semantic Web — ISWC 2025*, Lecture Notes in Computer Science, Springer (`DOI: 10.1007/978-3-032-09527-5_34`, `arXiv:2507.14032`, upstream repository: `https://github.com/lamng3/kroma`, licensed under `CC BY 4.0`).
- **Clean-Room Local Repository:** Copyrighted upstream source code files, documentation PDFs, and cloud-API configurations are omitted from this distribution; `1_Source/` provides a self-contained clean-room local Python 3.13 + Ollama implementation focused strictly on reproducible local execution and `<= 4B` model analysis.
