# `DOCUMENTED_DEVELOPMENT.md` — Complete Technical & Architectural Specification

> **Package:** `local-llm-ontology-matcher` (`v0.1.0`) — `RR2_KROMA_LocalAdaptation`  
> **Academic Context:** Applied Computational Intelligence (UBB) — Year 2, Semester 1 — Applied Computational Linguistics  
> **Snapshot Timestamp:** `2026-11-30T17:10+02:00`  
> **Runtime Target:** Python `3.13` (`>=3.13,<3.14`) on **macOS ARM64 (`arm64`) / Linux / Windows 11 (`x86_64`/`ARM64`)** + Local Ollama (`<= 4,000,000,000` parameters)  
> **Scope:** Exhaustive single-file engineering, algorithmic, experimental, dataset, UI, and repository-state reference.

---

## Table of Contents

1. [Project Identity, Executive Summary & Live Snapshot (`2026-11-30`)](#1-project-identity-executive-summary--live-snapshot-2026-11-30)
2. [Origin, Scientific Lineage, Copyright & Clean-Room Boundary](#2-origin-scientific-lineage-copyright--clean-room-boundary)
3. [Scope, ACL Foundations & Formal Mathematical Formulation](#3-scope-acl-foundations--formal-mathematical-formulation)
4. [Core Engineering Principles & Safety Invariants](#4-core-engineering-principles--safety-invariants)
5. [Complete Repository Structure & File-by-File Inventory](#5-complete-repository-structure--file-by-file-inventory)
6. [System Architecture & Visual Data-Flow Diagrams](#6-system-architecture--visual-data-flow-diagrams)
7. [Complete 11-Stage Execution Pipeline Walkthrough](#7-complete-11-stage-execution-pipeline-walkthrough)
8. [Exhaustive Module-by-Module Implementation Reference (`1_Source/` — All `50` Python Files)](#8-exhaustive-module-by-module-implementation-reference-1_source--all-50-python-files)
9. [Data & Artifact Schemas (JSON, JSONL & CSV Formats)](#9-data--artifact-schemas-json-jsonl--csv-formats)
10. [Experiment Modes & Complete `28`-Config YAML Matrix](#10-experiment-modes--complete-28-config-yaml-matrix)
11. [Datasets, Normalization, Dictionaries & Provenance (`2_Dataset/`)](#11-datasets-normalization-dictionaries--provenance-2_dataset)
12. [Runtime Environment, Dependencies, CLI & GUI Operational Guide](#12-runtime-environment-dependencies-cli--gui-operational-guide)
13. [Comprehensive Experimental Results (`4_Build/` — All Verified Runs)](#13-comprehensive-experimental-results-4_build--all-verified-runs)
14. [Testing, Independent Verification & Quality Assurance (`1_Source/tests/`)](#14-testing-independent-verification--quality-assurance-1_sourcetests)
15. [Deep Scientific Analysis, Architectural Bottlenecks & Limitations](#15-deep-scientific-analysis-architectural-bottlenecks--limitations)
16. [Key Engineering Milestones Reflected in Current Code](#16-key-engineering-milestones-reflected-in-current-code)
17. [Current Project State & Operational Checklist (`2026-11-30`)](#17-current-project-state--operational-checklist-2026-11-30)

---

## 1. Project Identity, Executive Summary & Live Snapshot (`2026-11-30`)

`RR2_KROMA_LocalAdaptation` (`local-llm-ontology-matcher == 0.1.0`) is a clean-room, self-contained **Python 3.13** reimplementation and empirical evaluation of retrieval-augmented and refinement-based **ontology matching** executed strictly on **local Ollama Large Language Models with at most 4 billion parameters ($\le 4\text{B}$)**.

Unlike cloud-reliant alignment systems that depend on external APIs (`70B`-class proprietary or hosted inference) or older Python ecosystems (`gensim` requiring `numpy<2.0`), this repository implements every stage natively on Python 3.13:

- **Self-contained matching engine (`1_Source/core/`)** with abstract provider registries, HuggingFace CLS text embeddings (`SciBERT`), pure-PyTorch second-order biased `Node2Vec` structural embeddings (`128-d`), cosine `VectorStore`, CSV alignment loader, scoring, runtime instrumentation, and bisimulation-inspired taxonomic refinement.
- **Hardwired `<= 4B` Ollama verification (`1_Source/adapters/ollama/`)** querying `POST /api/show` and `GET /api/tags` before execution and rejecting any model exceeding `4,000,000,000` parameters or missing parameter metadata across both CLI and Web GUI.
- **Leakage-free split and evaluation boundary (`1_Source/application/data_splits.py`, `1_Source/evaluation/`)** enforcing type-separated unlabeled `PairRecord` objects, stratified deterministic splitting (`DataLeakageError`), out-of-sample confidence threshold calibration, full-denominator Recall/F1, full-reference `CandRec@K`, and independent post-hoc metric auditing (`independent_verifier.py`).
- **Dual execution surfaces:** Reproducible YAML-driven CLI runner (`python -m 1_Source.application.cli`) and zero-dependency stdlib `ThreadingHTTPServer` live Web GUI (`./1_Source/scripts/launch_gui.sh` on macOS/Linux/Git Bash or `.\1_Source\scripts\launch_gui.ps1` on Windows 11).

### Central Research Question

> *How much ontology-matching performance can be achieved and diagnosed using a compact local LLM ($\le 4\text{B}$ parameters) combined with retrieval, structural/textual embeddings, calibrated confidence thresholding, and taxonomic refinement under a strict leakage-free zero-shot protocol?*

### Live Quantitative Snapshot (`2026-11-30`)

| Dimension | Live Count / Value |
| :--- | :--- |
| **Python Implementation (`1_Source/`)** | `50` `.py` files totaling `8,388` lines (`core/`, `adapters/`, `agents/`, `application/`, `evaluation/`, `gui/`, `tests/`) |
| **Platform Scripts & Configs (`1_Source/`)** | `4` scripts (`setup.sh`, `launch_gui.sh`, `setup.ps1`, `launch_gui.ps1`), `28` pinned YAML configs (`8` mini + `20` OAEI across `3` batches) |
| **Normalized Datasets (`2_Dataset/`)** | `6` active dataset directories in current Windows checkout (`deterministic_bio_mini` + `5` OAEI tracks; full `7`-directory reference table includes `envo_sweet`), `14` JSONL ground-text dictionaries |
| **Verified Test Suite (`1_Source/tests/`)** | `11` test modules, **`38` collected tests** (`38 passed in 175.86s` on Windows 11 `win32` incl. live Ollama; `37 passed in 6.32s` prior macOS baseline; `0` warnings) |
| **Verified Runtime Platforms** | **macOS ARM64** (`macOS-27.0.1-arm64`) and **Windows 11** (`Windows-11-10.0.26300-SP0`, `AMD64`, `Python 3.13.16`); Linux x86_64/ARM64 supported via `setup.sh` / `xdg-open` |
| **Verified Local Ollama Models ($\le 4\text{B}$)** | `qwen2.5:3b` (`3,085,938,688` params, `Q4_K_M`), `phi4-mini:latest` (`3,836,021,856` params, `Q4_K_M`), `deepseek-r1:1.5b` (`1,777,088,000` params, `Q4_K_M`), `nomic-embed-text:latest` (`768-d`) |
| **Headline OAEI Result (`qwen2.5:3b`, `200` test pairs/track)** | **Micro Precision `0.9365`** (`59 TP / 4 FP`), Micro F1 `0.3894`, Macro F1 `0.3247`; **`yago_wikidata` F1 `0.7887`**, **`nell_dbpedia` F1 `0.6441`** |

---

## 2. Origin, Scientific Lineage, Copyright & Clean-Room Boundary

### Scientific Attribution

This local reimplementation is grounded in the ontology-matching methodology introduced by **Lam Nguyen, Erika Barcelos, Roger French, and Yinghui Wu**:

- **Title:** *"KROMA: Ontology Matching with Knowledge Retrieval and Large Language Models"*
- **Venue:** *The Semantic Web — ISWC 2025*, Lecture Notes in Computer Science (LNCS), Springer
- **DOI:** `10.1007/978-3-032-09527-5_34`
- **Preprint:** `arXiv:2507.14032`
- **Upstream Repository:** `https://github.com/lamng3/kroma` (`CC BY 4.0`)

### Clean-Room Boundary & Copyright Hygiene

To avoid distributing copyrighted third-party source code or raw upstream archives while preserving full academic attribution:

1. Upstream `kroma` package files, original repository scripts, cloud-LLM API wrappers, PDF documentation (`full.pdf`), `CITATION.cff`, `LICENSE`, and raw third-party OAEI archives (`2_Dataset/OAEI/raw/`) were omitted from the final repository.
2. Zero `from kroma` or `import kroma` statements exist anywhere in `1_Source/`; all domain logic lives natively inside `1_Source/core/`, `1_Source/adapters/`, `1_Source/agents/`, `1_Source/application/`, `1_Source/evaluation/`, and `1_Source/gui/`.
3. Derived benchmark CSVs and JSONL dictionaries in `2_Dataset/` retain full URL/DOI provenance metadata (`dataset_manifest.json`) pointing directly to official OAEI 2023/2024/2025, Bio-ML (Zenodo `13119437`), MELT TDRS, MSE-Benchmark, and CommonKG sources.

### Architectural Comparison: Original KROMA (`ISWC 2025`) vs. Local Reimplementation (`1_Source/`)

| Dimension | Original KROMA (`ISWC 2025`) | Local Reimplementation (`1_Source/`) |
| :--- | :--- | :--- |
| **Inference Backend** | Cloud APIs (`TogetherAI`, `OpenAI`; `Llama-3.3-70B-Instruct`, etc.) | Strictly local Ollama `POST /api/chat` (`127.0.0.1:11434`) |
| **Model Size Governance** | Unconstrained cloud/HF model sizes | Strict runtime ceiling `<= 4,000,000,000` params enforced via `/api/show` (`metadata.py`) |
| **Runtime & Graph Embeddings** | Python `<3.13` + `gensim` / `node2vec` (no Python 3.13 wheels due to `numpy<2.0`) | Python `3.13` native + pure-PyTorch `Node2Vec` (`node2vec_py313.py`) |
| **Text Representations** | `SciBERT` text embeddings | Cached `SciBERT` (`allenai/scibert_scivocab_uncased`) or batched Ollama `nomic-embed-text:latest` |
| **Output Parsing & Failure Safety** | `<answer>` / `<confidence>` XML tags | Dual brace-balanced JSON schema + `<think>` block stripping + XML compatibility; invalid outputs never coerce to positive |
| **Split & Leakage Isolation** | Shared demonstration/evaluation retrieval; unsplit threshold tuning | Disjoint `train` / `cal` / `test` splits (`DataLeakageError`); zero-shot OAEI default (`n_shot_demo=0`); unlabeled `PairRecord` boundary |
| **Threshold Calibration** | Heuristic / manual thresholds | Automated out-of-sample F1 sweep on disjoint `50`-pair calibration split (`calibration.py`) |
| **Candidate Recall Denominator** | Filtered evaluation candidate subset | Full reference alignment denominator (`CandRec@K`, full `FN = FN_pruned + FN_eval`) |
| **Multi-Agent Debate** | Insertion-order sensitive voting | Canonical sorted agent ordering, pair/round-hashed dropout RNG, explicit tie policies (`abstain`, `reject`, `confidence_weighted`) |
| **User Interface & Tracking** | Command-line scripts | Stdlib `ThreadingHTTPServer` live Web GUI (`launch_gui.sh` / `launch_gui.ps1`, cross-platform output open) + immutable SHA-256 JSON/JSONL provenance snapshots |
| **OS Compatibility** | Python `<3.13` scripts | Cross-platform **macOS ARM64, Linux, and Windows 11** (`setup.sh` / `setup.ps1`, POSIX `resource` + Win32 `GetProcessMemoryInfo` RSS, `delay=True`/closed log handlers) |

---

## 3. Scope, ACL Foundations & Formal Mathematical Formulation

### Applied Computational Linguistics (ACL) Concepts

| Concept | Definition & Concrete Operationalization in `1_Source/` |
| :--- | :--- |
| **Formal Ontology (`OWL` / `RDF`)** | Directed concept taxonomy `G = (V, E)` where vertices carry canonical codes, URIs, `rdfs:label`/`prefLabel` names, `oboInOwl`/`skos:altLabel` synonyms, `IAO_0000115`/`skos:definition` glosses, and directed `rdfs:subClassOf` `(parent, child)` edges. |
| **Ontology Alignment** | Correspondence tuples `(e_s, e_t, ≡, c)` asserting semantic equivalence (`Relation = 1`) or non-equivalence (`0`) with model confidence `c ∈ [0, 10]`. |
| **Lexical Gap & Synonymy** | Cross-ontology equivalence frequently exhibits zero surface lexical overlap (e.g., `Cushing Disease` vs. `ACTH-secreting pituitary adenoma`, or `Au` vs. `Gold Atom`), requiring grounded synonyms, definitions, dense embeddings, and taxonomic context. |
| **Distributional & Structural Spaces** | Text embeddings (`SciBERT` CLS or `nomic-embed-text`, `768-d`) capture lexical semantics; `Node2Vec` (`128-d`) encodes structural graph topology; concatenated vectors (`896-d`) feed cosine retrieval. |
| **Retrieval-Augmented Grounding (RAG)** | Each concept receives 1-hop (`parents`, `children`), 2-hop (`grandparents`, `grandchildren`, `siblings`), synonym/definition fields, and top-`k` lexical/structural neighbor hints (`_refined_equivalence_context`, RAG neighbors). |
| **Confidence-Gated Classification** | Structured LLM outputs separate raw semantic judgment (`YES`/`NO`) from thresholded acceptance (`c >= tau`), yielding ternary operational states (`accepted`, `rejected`, `uncertain`). |
| **Bisimulation Taxonomic Refinement** | Iterative rank-stratified block refinement (`offline_refine`, `online_refine`) preserves taxonomic hierarchy consistency without touching ground-truth alignment labels. |
| **Leakage-Free Zero-Shot Protocol** | Complete isolation between external/few-shot examples, calibration selection, and blind test pairs. |

### Formal Mathematical Definitions

1. **Concept Ground-Set Text Serialization (`ConceptContext.ground_set_text`):**
   When retrieval is enabled, concept `v` is serialized for dense text embedding as:
   $$\text{text}(v) = \text{concat}_{\text{" | "}}\big(\text{label}_0(v),\; \text{synonyms}_{0:3}(v),\; \text{definition}_0(v)\big)$$
   When retrieval is disabled (`enable_knowledge_retrieval = False`), only the bare primary label (or code) is embedded.

2. **Second-Order Biased Random Walks (`node2vec_py313.py`):**
   Given current edge $(t \to v)$ and next candidate neighbor $x \in \mathcal{N}(v)$ with edge weight $w_{vx}$:
   $$\alpha_{pq}(t, x) = \begin{cases} 1/p & \text{if } x = t \\ 1 & \text{if } (t, x) \in E \\ 1/q & \text{otherwise} \end{cases}, \qquad \pi_{vx} = \alpha_{pq}(t, x) \cdot w_{vx}$$
   Skip-Gram Negative Sampling minimizes over center $v$, positive context $u$, and $K=5$ noise samples $n_k \sim P_n(w) \propto f(w)^{0.75}$:
   $$\mathcal{L}(v, u) = -\log \sigma(\mathbf{z}_v^\top \mathbf{z}'_u) - \sum_{k=1}^{K} \log \sigma(-\mathbf{z}_v^\top \mathbf{z}'_{n_k})$$

3. **Multi-Modal Vector Fusion (`1_Source/core/embeddings.py`):**
   $$\mathbf{h}_{\text{concat}}(v) = \big[\,\mathbf{e}_{\text{text}}(v) \;\Vert\; \mathbf{e}_{\text{struct}}(v)\,\big] \in \mathbb{R}^{768 + 128} = \mathbb{R}^{896}$$
   Or, under equal-dimension `weighted_sum` mode:
   $$\mathbf{h}_{\text{sum}}(v) = \alpha \cdot \mathbf{e}_{\text{text}}(v) + (1 - \alpha) \cdot \mathbf{e}_{\text{struct}}(v), \quad \alpha = 0.5$$

4. **Cosine Candidate Retrieval & Pruning (`VectorStore.query`):**
   $$\text{sim}(s, t) = \frac{\mathbf{h}_s \cdot \mathbf{h}_t}{\max(\|\mathbf{h}_s\|_2, 1.0)\,\max(\|\mathbf{h}_t\|_2, 1.0)}$$
   For each source node $s$, top-$k$ targets $\text{Top}_k(s)$ are retrieved (`k=5` on `deterministic_bio_mini`, `k=25` on OAEI). A test pair `(s, t)` is evaluated by the LLM iff $t \in \text{Top}_k(s)$ (or `filter_candidates_by_topk = False`); otherwise it is marked `status = "pruned_by_candidate_filter"` with `pred_relation = 0`, `latency_ms = 0.0`.

5. **Confidence Gate (`apply_confidence_gate`):**
   Given parsed decision `(valid, answer, confidence)` and threshold $\tau$:
   $$(\hat{y}, \text{accepted}, \text{status}) = \begin{cases} (0, \text{False}, \text{"uncertain"}) & \text{if } \neg\text{valid} \lor \text{confidence is None} \lor \text{confidence} < \tau \\ (1, \text{True}, \text{"accepted"}) & \text{if } \text{answer} = 1 \land \text{confidence} \ge \tau \\ (0, \text{True}, \text{"rejected"}) & \text{if } \text{answer} = 0 \land \text{confidence} \ge \tau \end{cases}$$

6. **Out-of-Sample Calibration (`calibrate_confidence_threshold`):**
   Evaluating $\tau \in \{9.5, 9.0, 8.5, 8.0, 7.5, 7.0, 6.0, 5.0\}$ in strictly **descending** order over the disjoint calibration split $D_{\text{cal}}$:
   $$\tau^* = \arg\max_{\tau} F_1\big(D_{\text{cal}}; \tau\big)$$
   Descending iteration breaks exact F1 ties in favor of the higher (more conservative) confidence threshold.

7. **Full-Denominator Evaluation, Ranking Score & Average Precision (`evaluator.py`):**
   With $\text{FN} = \text{FN}_{\text{pruned}} + \text{FN}_{\text{eval}}$ and full-reference positive set $P_{\text{full}}$ vs. split positive set $P_{\text{split}}$:
   $$P = \frac{\text{TP}}{\text{TP}+\text{FP}}, \quad R = \frac{\text{TP}}{\text{TP}+\text{FN}}, \quad F_1 = \frac{2PR}{P+R}, \quad \text{CandRec}@k = \frac{|C_{\text{surviving}} \cap P_{\text{full}}|}{|P_{\text{full}}|}$$
   Continuous ranking score `_continuous_match_score(row)` $\in [0, 1]$ for Precision-Recall curves and step-interpolated Average Precision (AP):
   $$s(r) = \begin{cases} 0.0 & \text{if pruned or } \neg\text{valid or } c = \text{None} \\ \text{clip}(c, 0, 10) / 10 & \text{if raw\_prediction} = 1 \\ (1 - \text{clip}(c, 0, 10) / 10) \times 0.49 & \text{if raw\_prediction} = 0 \end{cases}$$
   $$\text{AP} = \sum_{i : R_i > R_{i-1}} (R_i - R_{i-1}) \cdot P_i$$
   95% Confidence Intervals on F1 (`_bootstrap_f1_ci`) use `1,000` paired bootstrap resamples (`seed=42`) taking the `2.5%` and `97.5%` quantiles.

---

## 4. Core Engineering Principles & Safety Invariants

1. **Strict `<= 4B` Local Parameter Enforcement:**
   - `DEFAULT_MAX_PARAMETERS = 4_000_000_000`. Before any chat inference runs, `fetch_ollama_model_metadata()` inspects Ollama `/api/show` (`model_info["general.parameter_count"]` or fallback `details["parameter_size"]` parsed via `parse_parameter_count_label`) and `verify_model_parameter_limit(..., require_known=True)` blocks unknown-size or $>4\text{B}$ models.
   - The GUI (`GuiController.start_run`) additionally blocks embedding-only models (`"embed" in name and "completion" not in capabilities`) and returns structured HTTP `400` / `503` errors cleanly.

2. **Leakage-Free Data Boundary:**
   - Unlabeled `PairRecord` instances flow into matching, retrieval, and prompts; `LabeledPair` instances exist only during split partitioning, held-out calibration, and Stage 11 post-prediction evaluation.
   - `validate_partition_isolation()` raises `DataLeakageError` if $(\text{train} \cap \text{cal})$, $(\text{train} \cap \text{test})$, or $(\text{cal} \cap \text{test})$ is non-empty.
   - `independent_verifier.py` explicitly asserts `"true_relation" not in row and "relation" not in row` for every persisted JSONL prediction row.

3. **Zero-Tolerance Failure Safety in Parsing:**
   - `parse_structured_response()` strips `<think>...</think>` blocks (including unclosed `<think>` streams from truncated reasoning outputs), extracts fenced or brace-balanced JSON objects (or XML tags when `schema_mode="xml_tags"` / `"auto"`), and rejects booleans, non-`"YES"`/`"NO"` strings, `NaN`/`Inf`, or out-of-range confidences (`<0` or `>10`). Any failure yields `valid=False, answer=0`, which `apply_confidence_gate()` turns into `uncertain` (`pred_relation=0`).

4. **Order-Independent Debate Resolution:**
   - `evaluate_pair_debate()` sorts peer opinions canonically by `agent_name`, seeds history dropout deterministically per `(seed, source.code, target.code, round_idx)` using SHA-256, sorts recorded votes by `(round, agent)`, and resolves ties strictly via `"abstain"`, `"reject"`, or `"confidence_weighted"` (`resolve_debate_votes`) so agent insertion order cannot alter outputs.

5. **Artifact Immutability & Directory Resilience:**
   - `ExperimentManager` generates collision-safe experiment IDs (`<YYYYMMDDTHHMMSSZ>_<mode>_<dataset>_<model>_<cfg_sha8>`), raises `ExperimentAlreadyExistsError` on new-run collisions and `ExperimentImmutableError` if attempting to overwrite/resume a completed run, and executes `.parent.mkdir(parents=True, exist_ok=True)` before every write/append (`record_prediction`, `record_expert_review`, `save_config_snapshot`, `save_model_metadata`, `save_split_manifest`, `save_metrics`) so mid-run temporary directory removal cannot crash long jobs.

6. **Git-Independent Provenance:**
   - Because Git is never assumed or invoked, reproducibility relies on `compute_source_tree_sha256("1_Source")`, `compute_prompt_sha256(prompt_variant, schema_mode)`, `config_sha256`, `manifest_sha256`, `evaluation_manifest_sha256`, and runtime hardware/library metadata captured into every metrics bundle.

7. **Cross-Platform Portability (macOS, Linux & Windows 11):**
   - **Memory Profiling Without POSIX-Only Imports:** `1_Source/evaluation/evaluator.py` guards `import resource` (`resource = None` on Windows) and queries `PeakWorkingSetSize` via Win32 `ctypes` (`psapi.GetProcessMemoryInfo` / `kernel32.GetCurrentProcess`) inside `_get_windows_peak_rss_mb()`.
   - **Windows File-Lock Hygiene:** `ExperimentManager._setup_logger()` passes `delay=True` to `logging.FileHandler(..., encoding="utf-8", delay=True)` and exposes `close()`, while `LocalKromaPipeline.execute()` wraps `_execute_impl()` in `try ... finally:` so `tracemalloc` and log file handles are always released before directory cleanup (`WinError 32` prevention).
   - **Cross-Platform GUI & Scripts:** `/api/open-output` dispatches `open` (`darwin`), `os.startfile` (`win32`), or `xdg-open` (Linux); `setup.sh`/`launch_gui.sh` support `uv` or `pip` fallback plus Windows Git Bash (`.venv/Scripts/python.exe`), paired with native `setup.ps1`/`launch_gui.ps1`.
   - **UTF-8 & Portable Integration Tests:** All test file reads/writes pass `encoding="utf-8"` explicitly, and `test_ollama_integration.py` detects installed `>4B` local models dynamically (`qwen3.5:4b` preferred, else any installed `>4B` tag).

---

## 5. Complete Repository Structure & File-by-File Inventory

### Top-Level Layout (`2026-11-30`)

```text
RR2_KROMA_LocalAdaptation/
├── README.md                          # Concise project overview, Quick Start, headline metrics & attribution (70 lines, 3,874 B)
├── REPRODUCTION.md                    # Complete setup, CLI, GUI & offline verification guide (143 lines, 6,678 B)
├── SUMMARIZED_DEVELOPMENT.md          # High-level project state summary (452 lines, 54,198 B)
├── DOCUMENTED_DEVELOPMENT.md          # Exhaustive project & code reference manual (this file)
├── pyproject.toml                     # Python >=3.13,<3.14 project definition & pytest settings (13 lines)
├── requirements.txt                   # Pinned Python 3.13 dependency versions (13 lines)
├── skills-lock.json                   # Local tooling skill manifest
├── .venv/                             # Local Python 3.13 virtual environment (uv or python -m venv)
├── .pytest_cache/                     # Pytest local cache directory (present from verification runs)
├── 1_Source/                          # 50 Python files (8,388 lines), 4 scripts, 28 YAML configs, 11 test modules
├── 2_Dataset/                         # 7 OAEI/mini directories + 14 JSONL ground-text dictionaries
├── 3_Temporal/                        # SciBERT embedding cache + GUI demo checkpoints & logs
├── 4_Build/                           # 222 build/benchmark/GUI/analysis artifact files
└── 5_Documentation/
    └── DOCUMENTATION.md               # Authoritative technical & ACL manual (161 lines)
```

### Subdirectory & Artifact Inventory

1. **`1_Source/` (`50` `.py` files, `8,388` lines):**
   - `1_Source/__init__.py` (`1` line)
   - `1_Source/core/` (`8` files, `689` lines): `__init__.py`, `providers.py`, `embeddings.py`, `refinement.py`, `loader.py`, `vector_store.py`, `runtime.py`, `scoring.py`
   - `1_Source/adapters/` (`9` files, `1,077` lines): `__init__.py`, `ollama/{__init__.py, metadata.py, provider.py, parser.py}`, `embeddings/{__init__.py, node2vec_py313.py, ollama_embeddings.py, cache.py}`
   - `1_Source/agents/` (`4` files, `730` lines): `__init__.py`, `retrieval.py`, `prompts.py`, `matcher.py`
   - `1_Source/application/` (`7` files, `2,218` lines): `__init__.py`, `config.py`, `data_splits.py`, `experiment_manager.py`, `local_pipeline.py`, `cli.py`, `oaei_converter.py`
   - `1_Source/evaluation/` (`6` files, `1,351` lines): `__init__.py`, `calibration.py`, `evaluator.py`, `comparison.py`, `benchmark_analysis.py`, `independent_verifier.py`
   - `1_Source/gui/` (`3` files, `933` lines): `__init__.py`, `__main__.py`, `app.py`
   - `1_Source/scripts/` (`4` scripts): `setup.sh`, `launch_gui.sh`, `setup.ps1`, `launch_gui.ps1`
   - `1_Source/experiments/configs/` (`28` YAML files): `deterministic_bio_mini/` (`8`), `oaei_benchmarks/batch1_baseline/` (`6`), `batch2_ablations/` (`9`), `batch3_variants/` (`5`)
   - `1_Source/tests/` (`12` `.py` files including `__init__.py`, `1,389` lines total, `38` test functions)
2. **`2_Dataset/` (`47` files):**
   - `2_Dataset/OAEI/deterministic_bio_mini/`: `small.csv` (`2,856 B`), `source_ontology.csv` (`1,867 B`), `target_ontology.csv` (`1,928 B`)
   - `2_Dataset/OAEI/{mouse_human, ncit_doid, envo_sweet, mi_matonto, yago_wikidata, nell_dbpedia}/`: each contains `benchmark_pairs.csv`, `dataset_manifest.json`, `reference_alignments.csv`, `source_ontology.csv`, `target_ontology.csv` (`6 * 5 = 30` files)
   - `2_Dataset/dictionaries/`: `bio_src_dict.jsonl` (`4,988 B`), `bio_tgt_dict.jsonl` (`5,140 B`), plus `source_dict.jsonl` and `target_dict.jsonl` inside each of the `6` OAEI subdirectories (`14` `.jsonl` files total)
3. **`3_Temporal/` (`18` files):**
   - `3_Temporal/cache/embeddings/`: `huggingface__allenai_scibert_scivocab_uncased.npy` (`10,669,184 B`) and `huggingface__allenai_scibert_scivocab_uncased.index.json` (`213,363 B`)
   - `3_Temporal/gui_demo/cache/embeddings/`: empty directory
   - `3_Temporal/gui_demo/checkpoints/`: `8` checkpoint `.jsonl` files (`5` from `2026-11-29` + `3` from `2026-11-30`)
   - `3_Temporal/gui_demo/logs/`: `8` log `.jsonl` files (`5` from `2026-11-29` + `3` from `2026-11-30`)
4. **`4_Build/` (`222` files):**
   - `4_Build/mini_benchmark/` (`48` files = `8` completed runs × `6` per-run artifacts across `metrics/` & `predictions/`)
   - `4_Build/oaei_benchmarks/` (`120` files = `20` completed runs × `6` per-run artifacts across `metrics/` & `predictions/`)
   - `4_Build/gui_demo/` (`46` files = `6` completed runs × `6` artifacts + `2` incomplete `2026-11-30` `deepseek-r1:1.5b` partial runs × `5` artifacts + empty `comparisons/`)
   - `4_Build/analysis/` (`8` files): `per_track_comparison.csv` (`13,293 B`), `aggregate_summary.csv` (`683 B`), `ablation_deltas.csv` (`2,499 B`), `model_comparison.csv` (`10,488 B`), `runtime_efficiency.csv` (`8,061 B`), `threshold_sensitivity.csv` (`38,504 B`), `full_comparison.json` (`78,003 B`), `pr_curve_data.json` (`546,463 B`)

---

## 6. System Architecture & Visual Data-Flow Diagrams

### 6.1 Modular Package Dependency Architecture

```mermaid
flowchart LR
    CLI["CLI<br/>(application/cli.py)"] --> PIPE["LocalKromaPipeline<br/>(application/local_pipeline.py)"]
    GUI["Web GUI<br/>(gui/app.py)"] --> PIPE
    CONF["Config & Splits<br/>(config.py, data_splits.py)"] --> PIPE
    EM["ExperimentManager<br/>(experiment_manager.py)"] <--> PIPE

    PIPE --> CORE["1_Source/core/<br/>(providers, embeddings, refinement,<br/>vector_store, loader, scoring, runtime)"]
    PIPE --> ADAP["1_Source/adapters/<br/>(ollama/*, embeddings/*)"]
    PIPE --> AGT["1_Source/agents/<br/>(retrieval, prompts, matcher)"]
    PIPE --> EVAL["1_Source/evaluation/<br/>(calibration, evaluator, comparison,<br/>benchmark_analysis, independent_verifier)"]

    ADAP --> CORE
    AGT --> ADAP
    EVAL --> CORE
```

### 6.2 End-to-End 11-Stage Execution Pipeline

```mermaid
flowchart TD
    S1["Stage 1: Verify <=4B Ollama Model(s) & Cached Embedder<br/>(metadata.py, provider.py, cache.py)"] --> S2["Stage 2: Load Alignment CSV & Optional Taxonomy Edges<br/>(CsvAlignmentLoader, _load_taxonomy_edges)"]
    S2 --> S3["Stage 3: Build Reference Set & Stratified Train/Cal/Test Splits<br/>(create_stratified_partitions, validate_partition_isolation)"]
    S3 --> S4["Stage 4: Merge Taxonomies, DAG Node Ranks & Initial offline_refine<br/>(compute_node_ranks, offline_refine)"]
    S4 --> S5["Stage 5: Load JSONL Dictionaries & Label-Free 2-Hop Grounding<br/>(load_extended_dictionary, enrich_concept_context)"]
    S5 --> S6["Stage 6: Text Vectors (768-d) + Node2Vec (128-d) -> 896-d Joint Vectors<br/>(SciBERT / Nomic + node2vec_py313)"]
    S6 --> S7["Stage 7: Top-K Cosine Pruning & Full-Reference CandRec@K<br/>(VectorStore.query, compute_candidate_generation_metrics)"]
    S7 --> S8["Stage 8: Optional Out-of-Sample Calibration on Disjoint Cal Split<br/>(calibrate_confidence_threshold: tau* in 5.0..9.5)"]
    S8 --> S9["Stage 9: Unlabeled Test Inference + Checkpoint Resume + Online/Offline Refine<br/>(evaluate_pair_single / debate, online_refine, expert_reviews)"]
    S9 --> S10["Stage 10: Final Label-Free offline_refine Pass<br/>(refinement.py)"]
    S10 --> S11["Stage 11: Blind Post-Prediction Evaluation & Immutable Artifacts<br/>(compute_full_evaluation -> 4_Build/*/metrics & predictions)"]
```

### 6.3 Leakage-Free Data Boundary

```mermaid
flowchart TD
    RAW["CSV Alignments (Relation 0/1)"] --> PART["create_stratified_partitions(seed)"]
    PART -->|"train_split (n_shot=0 on OAEI)"| EXT["Optional Disjoint External Demos"]
    PART -->|"cal_split (50 OAEI pairs)"| CAL["Calibration Phase (tau* sweep, labels used ONLY inside calibration.py)"]
    PART -->|"test_split (200 OAEI pairs)"| UNLAB["Strip Labels -> PairRecord(source, source_uri, target, target_uri)"]
    UNLAB -->|"Top-K Candidate Filter"| MATCH["LLM Matcher + Structural Refinement (zero access to ground truth)"]
    MATCH -->|"JSONL Predictions (status, confidence, pred_relation)"| EVAL["Stage 11: compute_full_evaluation(ground_truth_map)"]
    PART -->|"Test GT lookup ONLY in Stage 11"| EVAL
```

### 6.4 Live Web GUI Request Sequence

```mermaid
sequenceDiagram
    participant U as Browser UI (http://127.0.0.1:8765/)
    participant H as ThreadingHTTPServer (_Handler)
    participant C as GuiController
    participant O as Ollama (/api/tags, /api/show, /api/chat)
    participant P as LocalKromaPipeline

    U->>H: GET /api/state
    H->>C: get_state()
    C->>O: check_ollama_health() & list_verified_local_models(<=4B)
    C->>C: discover_datasets("2_Dataset/OAEI", "2_Dataset/dictionaries")
    C-->>U: JSON {ollama_healthy, models, datasets, job}

    U->>H: POST /api/run {model, dataset, enable_knowledge_retrieval, enable_refinement, confidence_threshold}
    H->>C: start_run(payload)
    C->>O: Verify <=4B + completion capability
    C-->>U: HTTP 202 Accepted (background worker thread started)

    loop Every poll tick
        U->>H: GET /api/status
        H-->>U: {running, stage, current, total, result, sample_rows}
    end

    C->>P: pipeline.execute() -> writes 3_Temporal/gui_demo & 4_Build/gui_demo
    U->>H: GET /api/export/<exp_id>.csv
    H-->>U: text/csv (10 columns incl. unambiguous decision label)
```

---

## 7. Complete 11-Stage Execution Pipeline Walkthrough

Execution is coordinated end-to-end by `LocalKromaPipeline.execute()` (wrapping `_execute_impl()` in `try ... finally:` so `tracemalloc.stop()` and `self.manager.close()` always release resources on all OSes) in `1_Source/application/local_pipeline.py` (`842` lines). Below are the exact 11 numbered stages observed in the source:

1. **Stage 1 — Verify and Instantiate LLM(s) and Embedder (`L248`):**
   - Instantiates the primary local chat LLM (or accepts `llm_model_override` in tests) via `_build_llm()`, enforcing `fetch_ollama_model_metadata()` + `verify_model_parameter_limit(..., max_parameters=4_000_000_000, require_known=True)`.
   - Instantiates every configured `debate_agents` entry (Mode `H`) with identical `<= 4B` verification.
   - Builds the embedder via `_build_embedder()`, wrapping `HuggingFaceEmbeddingProvider` (`SciBERT`) or `OllamaEmbeddingProvider` (`nomic-embed-text:latest`) inside `CachedEmbeddingModel(cache_dir=emb_cfg.cache_dir)`.

2. **Stage 2 — Load Alignment CSV and Optional Ontology DAG Taxonomies (`L272`):**
   - Invokes `CsvAlignmentLoader([dataset.alignment_csv], dataset=dataset.dataset_type).load()` to load source nodes, target nodes, and pairwise alignment tuples `((s_code, s_uri), (t_code, t_uri), rel_str)`.
   - Loads directed `(parent_code, child_code)` `subClassOf` edge sets from `source_ontology.csv` and `target_ontology.csv` via `_load_taxonomy_edges()` (creating `0`-edge sets on flat KGs like `yago_wikidata` and `nell_dbpedia`).

3. **Stage 3 — Construct Full Reference Set & Deterministic Train/Cal/Test Partitions (`L304`):**
   - Converts all alignment rows into immutable `LabeledPair(pair=PairRecord(...), relation=0|1)` instances and calls `create_stratified_partitions(seed=config.seed, train_ratio=..., calibration_ratio=..., test_ratio=...)`.
   - Enforces `validate_partition_isolation()` (`DataLeakageError` on any intersection).
   - Saves `dataset_fingerprint`, `config_snapshot.json`, `model_metadata.json`, and `split_manifest.json` via `ExperimentManager`.
   - Loads external few-shot demonstrations only if `demonstrations_csv` is configured (passing forbidden calibration+test pair IDs to block overlap); defaults to `demo_provenance = "zero_shot"` (`n_shot_demo = 0` across all OAEI configs).

4. **Stage 4 — Graph Initialization, Structural Rank Calculation & Initial Offline Refinement (`L347`):**
   - Merges `src_graph` and `tgt_graph` via `merge_graphs()`.
   - Computes DAG topological longest-path depths (`compute_node_ranks(full_graph)`).
   - Initializes quotient equivalence classes (`equiv_classes = {node: node}`) and, if `enable_refinement=True`, executes an initial `offline_refine()` pass timed onto `MetricsListener`.

5. **Stage 5 — Load Dictionaries and Enrich 2-Hop + External Context (Label-Free) (`L367`):**
   - Loads JSONL ground-text caches via `load_extended_dictionary()` (`bio_src`/`bio_tgt` or `src`/`tgt`).
   - Builds bidirectional parent/child maps (`build_bidirectional_adjacency`) separately for source and target ontologies.
   - Enriches every source and target class into `ConceptContext` (`labels`, `parents`, `children`, `grandparents`, `grandchildren`, `siblings`, `synonyms`, `definitions`) using `enrich_concept_context()` without reading any alignment label.

6. **Stage 6 — Textual Embeddings + `Node2Vec` Structural Embeddings -> Joint Vectors (`L469`):**
   - Extracts dense text vectors (`768-d`) for all source and target `ConceptContext` objects (`ground_set_text()` when `enable_knowledge_retrieval=True`; bare label/code when `False`).
   - Independently computes `compute_combined_embeddings()` (`128-d` pure-PyTorch `Node2Vec` trained on `src_adj` and `tgt_adj` respectively + text embeddings) via `concat` (`896-d`) or `weighted_sum`. Zero-edge taxonomies emit exact `0.0` `128-d` structural vectors.

7. **Stage 7 — Candidate Generation & Full-Reference `CandRec@K` (`L513`):**
   - Indexes all target entity vectors into `VectorStore`.
   - Queries `top_k` (`5` on mini, `25` on OAEI) nearest targets per source concept, computing cosine similarities for every `(source, target)` pair and `CandidateStageMetrics` (`candidate_generation_recall` against `all_ground_truth_positives`, plus `candidate_generation_recall_in_split`).
   - Records per-source RAG similarity neighbors for prompt grounding when retrieval is enabled.

8. **Stage 8 — Optional Held-Out Calibration (`L597`):**
   - When `calibration_protocol == "held_out_calibration_split"` and `cal_split` is non-empty, runs the configured LLM matcher on non-pruned `cal_split` candidate pairs (strictly isolated from `test_split`), then executes `calibrate_confidence_threshold()` over `[5.0, 6.0, 7.0, 7.5, 8.0, 8.5, 9.0, 9.5]` descending to select `tau*`.
   - When `cal_split` is empty (`fixed_reference`), uses the configured `confidence_threshold` (`8.5` CLI mini, `8.0` GUI default).

9. **Stage 9 — Unlabeled Test Prediction Generation with Checkpoint Resume (`L630`):**
   - Loads any prior completed rows from `3_Temporal/<subroot>/checkpoints/<exp_id>.jsonl` (`manager.load_checkpoint()`).
   - Iterates over unlabeled `PairRecord` test pairs:
     - If pruned by top-`k` (`filter_candidates_by_topk=True` and pair not in top-`k`), appends a zero-latency `status="pruned_by_candidate_filter"` row immediately.
     - Otherwise, optionally appends `_refined_equivalence_context()` hints (strictly label-free peer block labels when `enable_refinement=True`) + RAG context, runs `evaluate_pair_single()` or `evaluate_pair_debate()` using calibrated threshold `tau*`, invokes `online_refine()` + logs `expert_reviews.csv` rows if rank conflicts occur, and periodically executes `offline_refine()` every `offline_refine_every=5` evaluated pairs.
     - Flushes each row synchronously to both checkpoint JSONL and `4_Build/<subroot>/predictions/<exp_id>.jsonl`.

10. **Stage 10 — Final Offline Refinement Pass (`L773`):**
    - Executes a final label-free `offline_refine()` pass when `enable_refinement=True` and summarizes `pre_refinement_state`, `post_refinement_state`, invocation counts, and `affected_pairs`.

11. **Stage 11 — Post-Prediction Blind Evaluation (`L786`):**
    - Constructs `ground_truth_map` exclusively at this final step and computes `MatchingEvaluationReport` via `compute_full_evaluation()`, persisting immutable `<exp_id>.json` metrics alongside full provenance metadata.

---

## 8. Exhaustive Module-by-Module Implementation Reference (`1_Source/` — All `50` Python Files)

Total verified Python codebase: **`50` `.py` files, `8,388` lines** (excludes `__pycache__`).

### 8.1 `1_Source/__init__.py` & `1_Source/core/` (`9` files, `690` lines)

| File | LOC | Classes / Dataclasses | Functions / Methods | Detailed Behavior & Constants |
| :--- | :---: | :--- | :--- | :--- |
| `1_Source/__init__.py` | 1 | — | — | Package root marker |
| `1_Source/core/__init__.py` | 49 | — | Re-exports all core symbols | Exposes `ChatProvider`, `EmbeddingProvider`, `HuggingFaceEmbeddingProvider`, `ModelArgs`, `EmbeddingArgs`, `LocalChatModel`, `LocalEmbeddingModel`, backend factory helpers, `CsvAlignmentLoader`, `MetricsListener`, `timed`, `VectorStore`, `calculate_metrics`, `build_graph`, `train_node2vec`, `get_structural_embeddings`, `combine_embeddings`, `compute_combined_embeddings`, `compute_node_ranks`, `merge_graphs`, `offline_refine`, `online_refine` |
| `1_Source/core/providers.py` | 215 | `ChatProvider` (`requires_api_key=False`), `EmbeddingProvider`, `HuggingFaceEmbeddingProvider`, `ModelArgs`, `EmbeddingArgs`, `LocalChatModel`, `LocalEmbeddingModel` | `register_chat_backend`, `register_embedding_backend`, `_init_provider`, `create_inference_model`, `create_embedding_model` | Abstract provider interfaces and registry dicts `CHAT_BACKENDS`, `EMBEDDING_BACKENDS={"huggingface": HuggingFaceEmbeddingProvider}`. `HuggingFaceEmbeddingProvider` loads HF tokenizer+model on `cuda`/`cpu`, extracts CLS hidden state `last_hidden[:, 0, :]`. `LocalChatModel.generate` delegates to `provider.create_completion` + `parse_response` |
| `1_Source/core/embeddings.py` | 89 | — | `build_graph(adj_dict)`, `train_node2vec(...)`, `get_structural_embeddings(model, node_keys)`, `combine_embeddings(text_embs, struct_embs, method="concat", alpha=0.5)`, `compute_combined_embeddings(...)` | `build_graph` iterates `for parent, children` and calls `graph.add_edge(parent, child)` **without** calling `graph.add_node(parent)` for empty children — preserving `0`-node graphs -> `0`-vector structural embeddings when `len(edges) == 0`. Defaults: `dimensions=128`, `walk_length=30`, `num_walks=200`, `p=1.0`, `q=1.0`, `workers=1`, `seed=42`, `window=10`, `min_count=1` |
| `1_Source/core/refinement.py` | 169 | — | `compute_node_ranks(graph)`, `merge_graphs(*graphs)`, `offline_refine(adj, rank_attr)`, `online_refine(full_graph, rank_attr, equiv_classes, delta_edges, pred)` | Kahn BFS topological longest-path rank computation (`0` for roots). `offline_refine` stratifies nodes by rank `0..rho`, splits blocks downstream when parents/incoming edges distinguish members, picks lexicographically minimal representative `min(block, key=str)`, returns collapsed DAG. `online_refine` merges blocks when `pred==1` (`ru>rv`, `ru==rv` propagation, or `rv>ru`) and splits conflicting identical blocks when `pred==0`, appending `(u, v)` to `expert_queue` |
| `1_Source/core/loader.py` | 51 | `CsvAlignmentLoader(csv_paths, dataset="generic")` | `load()` | Supports standard CSVs (`source`, `source_uri`, `target`, `target_uri`, `Relation`/`relation`/`label`) and Bio-ML `ncit-doid` candidate-list format (`src_code`, `src_ety`, `tgt_code`, `tgt_ety`, `tgt_cands`, `score`) |
| `1_Source/core/vector_store.py` | 38 | `VectorStore` | `__init__`, `add(ext_ids, embeddings)`, `query(query_emb, top_k=5)`, `get_text(ext_id)` | Stores `float32` embedding matrix in memory; normalizes query and rows with zero-norm safeguard (`np.where(norm == 0, 1.0, norm)`); sorts descending `-sims` for `top_k` candidates |
| `1_Source/core/runtime.py` | 51 | `MetricsListener` | `add_api(metrics)`, `add_timing(bucket, seconds)`, `timed(listener, bucket)` | Tracks `input_token`, `output_token`, `token_count`, `api_call_cnt`, `offline_refinement`, `online_refinement` |
| `1_Source/core/scoring.py` | 27 | — | `calculate_metrics(y_true, y_pred, positive_label=1)` | Computes `(precision, recall, f1)` cleanly in one pass with `0.0` safe division |

### 8.2 `1_Source/adapters/` (`9` files, `1,077` lines)

#### Ollama Adapters (`1_Source/adapters/ollama/`)

| File | LOC | Classes / Exceptions | Functions / Constants | Exact Implementation Details |
| :--- | :---: | :--- | :--- | :--- |
| `1_Source/adapters/__init__.py` | 1 | — | — | Package marker |
| `1_Source/adapters/ollama/__init__.py` | 34 | — | — | Registers `"ollama"` in `CHAT_BACKENDS` (`OllamaChatProvider`) and `EMBEDDING_BACKENDS` (`OllamaEmbeddingProvider`); exports metadata, parser, and provider symbols |
| `1_Source/adapters/ollama/metadata.py` | 195 | `OllamaConnectionError`, `ModelParameterLimitError`, `OllamaModelMetadata` (`name`, `parameter_count`, `parameter_size_label`, `family`, `quantization`, `context_length`, `format`, `digest`, `capabilities`, `endpoint`, `verified_at`) | `DEFAULT_OLLAMA_ENDPOINT="http://localhost:11434"`, `DEFAULT_MAX_PARAMETERS=4_000_000_000`, `parse_parameter_count_label`, `check_ollama_health`, `fetch_ollama_model_metadata`, `verify_model_parameter_limit`, `list_verified_local_models` | Calls `POST /api/show` (`model_info["general.parameter_count"]`, fallback `details["parameter_size"]`) and `GET /api/tags` (for model `digest`). `verify_model_parameter_limit(..., require_known=True)` rejects missing parameter counts or `parameter_count > max_parameters`. `list_verified_local_models` annotates every local model with `eligible: bool` |
| `1_Source/adapters/ollama/provider.py` | 195 | `OllamaChatProvider(ChatProvider)` | `__init__`, `verify_model`, `create_completion`, `parse_response` | Default `num_ctx=8192`, `timeout=180`, `max_retries=3`, `max_output_tokens=512`, `format_json=True`, `think=False`, `seed=42`, `backoff_seconds=0.5`. Sends `POST /api/chat` (`stream=False`, `format="json"` unless `response_format` or `think=True`). Exponential/linear retry `(attempt+1) * backoff_seconds` on `RequestException`/5xx. Extracts `prompt_eval_count` & `eval_count` |
| `1_Source/adapters/ollama/parser.py` | 279 | `ParsedDecision` (`answer`, `raw_answer`, `confidence`, `reason`, `valid`, `error`, `raw_text`) | `strip_thinking_blocks`, `extract_json_candidates`, `_normalize_binary_answer`, `_normalize_confidence`, `_parse_json_object`, `_parse_xml_tags`, `parse_structured_response` | Regexes: `_THINK_RE` (`<think>.*?</think>`), `_UNCLOSED_THINK_RE` (`<think>.*$`), `_CODE_FENCE_RE`, `_XML_ANSWER_RE` (`<(?:answer|ans)>\s*(yes|no)\s*</(?:answer|ans)>`), `_XML_CONF_RE` (`<(?:confidence|conf)>\s*([0-9]+(?:\.[0-9]+)?)\s*</(?:confidence|conf)>`). JSON extraction scans code fences, whole-string `{...}`, and string-aware brace-balanced `{...}` substrings. Every invalid branch (`empty_response`, `empty_after_stripping_think`, `invalid_json`, `json_not_object`, `invalid_or_ambiguous_answer`, `invalid_or_missing_confidence`, `missing_xml_answer_tag`, `ambiguous_multiple_answers`, `missing_xml_confidence_tag`, `invalid_confidence_range`) strictly enforces `valid=False, answer=0` |

#### Embedding Adapters (`1_Source/adapters/embeddings/`)

| File | LOC | Classes | Functions / Details |
| :--- | :---: | :--- | :--- |
| `1_Source/adapters/embeddings/__init__.py` | 13 | — | Exports `CachedEmbeddingModel`, `Node2Vec`, `OllamaEmbeddingProvider` |
| `1_Source/adapters/embeddings/node2vec_py313.py` | 231 | `_KeyedVectors`, `_Node2VecModel`, `_SkipGramNS`, `Node2Vec` | Grover & Leskovec (2016) in pure Python + PyTorch for Python 3.13 (`dims=128`, `walk_length=30`, `num_walks=200`, `p=1.0`, `q=1.0`, `seed=42`). Sorted deterministic node/neighbor iteration; `fit(window=10, min_count=1, epochs=3, neg_samples=5, lr=0.025, batch_size=512)` using `Adam` optimizer, `freqs**0.75` negative distribution, `torch.float32` `in_embed` table exposed via `.wv[str(key)]` |
| `1_Source/adapters/embeddings/ollama_embeddings.py` | 49 | `OllamaEmbeddingProvider(EmbeddingProvider)` | Default `model_name="nomic-embed-text"`, `batch_size=32`, `timeout=60`; sends `POST /api/embed` with `{"model": ..., "input": chunk, "truncate": True}` (replaces blank strings with `" "`) |
| `1_Source/adapters/embeddings/cache.py` | 80 | `CachedEmbeddingModel` | Slugs `model_name`, stores `<slug>.npy` (`float32` stacked matrix) and `<slug>.index.json` (`text -> row_index`) inside `cache_dir` (`3_Temporal/cache/embeddings`). Tracks `cache_hits` and `cache_misses` |

### 8.3 `1_Source/agents/` (`4` files, `730` lines)

| File | LOC | Classes / Dataclasses | Functions / Details |
| :--- | :---: | :--- | :--- |
| `1_Source/agents/__init__.py` | 1 | — | Package marker |
| `1_Source/agents/retrieval.py` | 191 | `ConceptContext` (`code`, `uri`, `labels`, `parents`, `children`, `grandparents`, `grandchildren`, `siblings`, `synonyms`, `definitions`, `retrieved_sources`) | `ground_set_text()` joins `labels[0] + synonyms[:3] + definitions[:1]` with `" | "` (fallback `code`). `load_extended_dictionary()` loads JSONL keyed by `concept_code`. `build_bidirectional_adjacency()` builds `(parents_map, children_map)`. `sample_two_hop_neighborhood(max_per_bucket=5)` extracts sorted `parents`, `children`, `grandparents`, `grandchildren`, `siblings`. `_dedup_preserve(limit=8)` caps enriched lists |
| `1_Source/agents/prompts.py` | 139 | — | Constants `JSON_OUTPUT_INSTRUCTIONS` (`{"answer": "YES" or "NO", "confidence": <0..10>, "reason": "<one concise sentence>"}`) and `XML_OUTPUT_INSTRUCTIONS` (`<answer>Yes</answer>`/`<confidence>0-10</confidence>`). `build_local_matching_prompt()` supports `prompt_variant="standard"` (full 8-field `_concept_block` per side) and `"concise_structured"` (`[SOURCE]`/`[TARGET]` `Lineage:` + `Lexical:`). `build_local_debate_round_prompt()` formats peer opinions for debate rounds |
| `1_Source/agents/matcher.py` | 399 | `MatchDecision` (`prediction`, `raw_prediction`, `confidence`, `reason`, `accepted`, `status`, `valid`, `parse_error`, `api_metrics`, `latency_ms`, `raw_responses`, `per_call_latencies_ms`, `debate_details`) | `VALID_TIE_POLICIES = ("abstain", "reject", "confidence_weighted")`. `apply_confidence_gate(parsed, confidence_threshold=8.5)`. `resolve_debate_votes()` averages confidences on clear majority and applies deterministic tie policies when `yes_votes == no_votes`. `evaluate_pair_single()` and `evaluate_pair_debate()` run local LLM calls and record exact per-call latencies and token metrics |

### 8.4 `1_Source/application/` (`7` files, `2,218` lines)

| File | LOC | Classes / Dataclasses / Exceptions | Functions & Key Details |
| :--- | :---: | :--- | :--- |
| `1_Source/application/__init__.py` | 1 | — | Package marker |
| `1_Source/application/config.py` | 136 | `LLMConfig`, `EmbeddingConfig`, `DatasetConfig`, `ExperimentConfig` | Dataclass defaults (`qwen2.5:3b`, `temperature=0.0`, `num_ctx=8192`, `timeout=180`, `max_retries=3`, `max_output_tokens=512`, `max_parameters=4_000_000_000`, `format_json=True`, `think=False`, `seed=42`; `allenai/scibert_scivocab_uncased`, `concat`, `128-d` `Node2Vec`; `deterministic_bio_mini`, `top_k=5`; `confidence_threshold=8.5`, `offline_refine_every=5`, `calibration_protocol="fixed_reference"`, `debate_tie_policy="abstain"`, `temporal_root="3_Temporal"`, `build_root="4_Build"`). `load_experiment_config()` parses `.yaml`/`.yml`/`.json` |
| `1_Source/application/data_splits.py` | 209 | `DataLeakageError`, `PairRecord` (frozen, unlabeled), `LabeledPair` (frozen), `DataPartitionManifest` | `validate_partition_isolation()`, `_compute_manifest_hash()`, `create_stratified_partitions()` (deduplicates sorted `pair_id`, shuffles positives & negatives with `random.Random(seed)`, slices proportional `train`/`cal`/`test`, guarantees minimum 1 item when `ratio > 0` and `n >= 3`, adds low-power warning if `n < 100`), `load_external_demonstrations()` (raises `DataLeakageError` if demo overlaps forbidden cal/test IDs) |
| `1_Source/application/experiment_manager.py` | 275 | `ExperimentAlreadyExistsError`, `ExperimentImmutableError`, `ExperimentManager` | Deterministic Git-independent fingerprints (`compute_source_tree_sha256`, `compute_prompt_sha256`, `collect_runtime_environment`); manages `checkpoints/`, `logs/`, `cache/embeddings/`, `predictions/`, `metrics/`, `comparisons/`, `reports/`; sub-second suffix disambiguation; immutability enforcement; `.parent.mkdir(parents=True, exist_ok=True)` resilience before all writes (including `log_event()`); `logging.FileHandler(..., delay=True)` and `.close()` to release file locks cleanly on Windows |
| `1_Source/application/local_pipeline.py` | 842 | `LocalKromaPipeline` | `execute()` wraps `_execute_impl()` in `try ... finally:` to guarantee `tracemalloc.stop()` and `self.manager.close()`; orchestrates all 11 stages (Section 7); helpers `_load_taxonomy_edges`, `_file_sha256`, `_cosine`, `_graph_summary`, `_refined_equivalence_context` |
| `1_Source/application/cli.py` | 135 | — | `build_cli_parser()`, `main()` exposing `check-ollama`, `list-models`, `run` (`--config`, `--resume`, `--temporal-root`, `--build-root`), `run-ablations` (`--configs-dir`, `--pattern`, `--temporal-root`, `--build-root`), `compare` (`--metrics-dir`, `--comparisons-dir`, `--reports-dir`) |
| `1_Source/application/oaei_converter.py` | 620 | `ParsedOntology` | Parses OWL/RDFxml via `rdflib` (plus `ElementTree` for OAEI `reference.rdf` and TSVs for Bio-ML `test.tsv` / `test.cands.tsv`). Dereferences blank nodes (`BNode`) for OBO/Anatomy synonym/definition labels (`_SYNONYM_PREDICATES`, `_LABEL_PREDICATES`, `_DEFINITION_PREDICATES`, `_EQUIVALENCE_RELATIONS`). Scopes >threshold graphs via 2-hop BFS (`_two_hop_scope`), disambiguates short code collisions (`_disambiguate_codes`), samples hard lexical negatives (`_select_hard_negatives` combining Jaccard/prefix token overlap + near-miss fillers), writes CSVs + JSONLs + SHA-256 `dataset_manifest.json` |

### 8.5 `1_Source/evaluation/` (`6` files, `1,351` lines)

| File | LOC | Classes / Exceptions | Functions & Key Details |
| :--- | :---: | :--- | :--- |
| `1_Source/evaluation/__init__.py` | 1 | — | Package marker |
| `1_Source/evaluation/calibration.py` | 122 | `CalibrationResult` | `calibrate_confidence_threshold()` asserts zero overlap against `test_pair_ids` and `train_pair_ids` (`DataLeakageError`); sweeps `[5.0, 6.0, 7.0, 7.5, 8.0, 8.5, 9.0, 9.5]` descending so ties pick the highest threshold; warns if calibration count `< 30` |
| `1_Source/evaluation/evaluator.py` | 367 | `CandidateStageMetrics`, `MatchingEvaluationReport` | `compute_candidate_generation_metrics()` tracks full-reference vs. in-split candidate recall; `get_peak_memory_mb()` guards `import resource` (`ru_maxrss` divided by `1024^2` on `darwin`, `1024` on Linux) and falls back to `_get_windows_peak_rss_mb()` via Win32 `ctypes` (`psapi.GetProcessMemoryInfo` / `kernel32.GetCurrentProcess`) on Windows, taking max with `tracemalloc` peak; `_continuous_match_score()`; `compute_precision_recall_curve_and_ap()`; `compute_full_evaluation()` excludes `0.0 ms` pruned pairs from LLM latency averages |
| `1_Source/evaluation/comparison.py` | 200 | `IncomparableExperimentsError` | `check_experiment_comparability()` checks matching dataset, `evaluation_manifest_sha256`, `total_ground_truth_positives`, and `calibration_protocol`; `load_local_metrics()` skips sidecar `.config_snapshot.json` / `.model_metadata.json` / `.split_manifest.json`; `generate_comparison_outputs()` emits CSV, JSON, and Markdown summaries |
| `1_Source/evaluation/benchmark_analysis.py` | 487 | — | `_bootstrap_f1_ci(n_resamples=1000, seed=42)`, `_threshold_sweep()`, `generate_benchmark_analysis()` writing the `8` consolidated CSV/JSON files inside `4_Build/analysis/` |
| `1_Source/evaluation/independent_verifier.py` | 174 | — | `verify_experiment_run(tol=1e-5)` and `verify_directory()` recomputing TP/FP/FN/TN, P/R/F1, Raw P/R/F1, accepted/rejected/uncertain/invalid/evaluated/pruned counts from raw prediction JSONL + CSV + split manifest; verifies zero split overlap, zero leaked ground-truth fields, and `parameter_count <= 4_000_000_000` |

### 8.6 `1_Source/gui/` & `1_Source/scripts/` (`3` Python files, `933` lines; `4` Platform Scripts)

| File | LOC | Symbols / Purpose | Detailed Behavior |
| :--- | :---: | :--- | :--- |
| `1_Source/gui/__init__.py` | 5 | — | Exports `GuiController`, `create_gui_server`, `discover_datasets` |
| `1_Source/gui/__main__.py` | 6 | — | Module launcher calling `raise SystemExit(main())` |
| `1_Source/gui/app.py` | 922 | `format_decision_label`, `discover_datasets`, `GuiController`, `create_gui_server`, `main` | Zero-dependency stdlib `ThreadingHTTPServer` (`127.0.0.1:8765` default). Auto-discovers datasets under `2_Dataset/OAEI` + `2_Dataset/dictionaries`. Runs pipeline asynchronously with `top_k=5` (`deterministic_bio_mini`) or `top_k=25` (OAEI), `calibration_protocol="fixed_reference"` (`mini`) vs. `"held_out_calibration_split"` (`0.0/0.2/0.8` OAEI), `temperature=0.0`, `think="deepseek" in model.lower()`, `max_output_tokens=1024` (DeepSeek) / `512` (others). Serves up to `250` prioritized rows (`accepted + uncertain + rejected + pruned`). Exposes category filter buttons, fixed-layout `1180px` table, full wrapped / expandable `<details class="reason-details">` reasons, live `Active threshold: τ` badge, unambiguous labels (`MATCH`, `NO MATCH`, `UNCERTAIN — REQUIRES REVIEW`, `PRUNED (NOT EVALUATED)`), cross-platform `/api/open-output` (`open` on macOS, `os.startfile` on Windows, `xdg-open` on Linux), and 10-column CSV download |
| `1_Source/scripts/setup.sh` | 47 | Bash installer (`macOS` / `Linux` / `Git Bash`) | Uses `uv venv --python 3.13` when available, else locates Python `3.13` (`python3.13`/`python3`/`python`) and installs `requirements.txt` via `pip`; auto-detects `.venv/bin/python` vs. `.venv/Scripts/python.exe` |
| `1_Source/scripts/launch_gui.sh` | 14 | Bash GUI launcher | Resolves repo root, detects `.venv/bin/python` or `.venv/Scripts/python.exe`, and executes `-m 1_Source.gui "$@"` |
| `1_Source/scripts/setup.ps1` | 43 | PowerShell installer (`Windows 11`) | Uses `uv` if installed, else locates `py -3.13` (or `python` 3.13), creates `.venv`, and installs `requirements.txt` via `pip` |
| `1_Source/scripts/launch_gui.ps1` | 12 | PowerShell GUI launcher | Resolves repo root and executes `.\.venv\Scripts\python.exe -m 1_Source.gui @args` |

---

## 9. Data & Artifact Schemas (JSON, JSONL & CSV Formats)

### 9.1 Prediction & Checkpoint Row Schema (`*.jsonl` in `4_Build/*/predictions/` & `3_Temporal/*/checkpoints/`)

Every line is one self-contained JSON object (checked by `independent_verifier.py` to never contain `true_relation` or `relation`):

```json
{
  "source": "Airport",
  "source_uri": "http://schema.org/Airport",
  "source_label": "Airport",
  "target": "Answer",
  "target_uri": "http://www.wikidata.org/wiki/Answer",
  "target_label": "Answer",
  "similarity": 0.778504,
  "confidence": 0.0,
  "reason": "Pruned before LLM inference by top-k candidate filter.",
  "pred_relation": 0,
  "raw_prediction": 0,
  "confidence_threshold": 8.0,
  "accepted": false,
  "status": "pruned_by_candidate_filter",
  "valid": true,
  "parse_error": null,
  "refinement_affected": false,
  "refinement_action": null,
  "latency_ms": 0.0,
  "per_call_latencies_ms": [],
  "api_metrics": {"input_token": 0, "output_token": 0, "token_count": 0, "api_calls": 0}
}
```

Possible values of `status`: `"accepted"` (`MATCH`), `"rejected"` (`NO MATCH`), `"uncertain"` (`UNCERTAIN — REQUIRES REVIEW`), `"pruned_by_candidate_filter"` (`PRUNED (NOT EVALUATED)`). Note: Mode `H` debate rows also include `debate_details` (`n_agents`, `n_rounds`, `calls_per_pair`, `yes_votes`, `no_votes`, `tie_occurred`, `tie_policy`, `tie_resolution`, `agent_votes`).

### 9.2 Immutable Run Artifacts (`4_Build/<suite>/metrics/<exp_id>.*`)

Each completed run writes `4` JSON files in `metrics/` and `2` files in `predictions/`:
1. `<exp_id>.json`: Top-level evaluation report (`52` keys observed): identity (`experiment_id`, `mode`, `dataset`, `model`, `embedding_model`, `reproduction_classification`), threshold/calibration (`confidence_threshold`, `calibration_protocol`, `calibration_result`), candidate stats (`candidate_stage`), confusion/metrics (`true_positives`, `false_positives`, `false_negatives`, `true_negatives`, `precision`, `recall`, `f1`, `raw_precision`, `raw_recall`, `raw_f1`, `average_precision`, `precision_recall_curve`), execution/usage (`llm_calls`, `llm_request_count`, `evaluated_pair_count`, `pruned_pair_count`, `accepted_matches`, `rejected_matches`, `uncertain_matches`, `invalid_responses`, `average_inference_latency_ms`, `average_llm_time_per_request_ms`, `average_llm_time_per_evaluated_pair_ms`, `total_llm_inference_time_s`, `total_execution_time_s`, `debate_n_agents`, `debate_n_rounds`, `debate_calls_per_pair`, `input_tokens`, `output_tokens`, `total_tokens`, `peak_memory_mb`, `timings`), audit (`evaluated_pair_ids`, `evaluation_manifest_sha256`, `demo_provenance`, `split_manifest`, `refinement_summary`, `started_at`, `completed_at`, `provenance`, `artifacts`).
2. `<exp_id>.config_snapshot.json`: `experiment_id`, `started_at`, `config_sha256`, full serialized `config`, `dataset_fingerprint` (`alignment_csv`, `alignment_sha256`, `total_raw_alignments`, `full_reference_positives`, `source_nodes`, `target_nodes`), `provenance`.
3. `<exp_id>.model_metadata.json`: List of `OllamaModelMetadata` dicts verified via `/api/show` (`name`, `parameter_count`, `parameter_size_label`, `family`, `quantization`, `context_length`, `format`, `digest`, `capabilities`, `endpoint`, `verified_at`).
4. `<exp_id>.split_manifest.json`: `split_id`, `dataset_name`, `strategy`, `seed`, `train_pair_ids`, `calibration_pair_ids`, `test_pair_ids`, `train_positives`, `calibration_positives`, `test_positives`, `statistical_note`, `manifest_sha256`.
5. `predictions/<exp_id>.jsonl` and `predictions/<exp_id>_expert_reviews.csv` (`source,target,reason,expert_edge`).

### 9.3 Dictionary JSONL & GUI CSV Export Schemas

- **Dictionary JSONL (`2_Dataset/dictionaries/*.jsonl`):**
  `{"concept_code": "MA_0000002", "uri": "http://mouse.owl#MA_0000002", "labels": ["spinal cord grey matter"], "parents": ["grey matter"], "children": [], "synonyms": [], "definitions": []}`
- **GUI Export CSV (`GET /api/export/<exp_id>.csv`):**
  Columns: `source`, `source_label`, `target`, `target_label`, `pred_relation`, `confidence`, `status`, `decision`, `similarity`, `reason`.

---

## 10. Experiment Modes & Complete `28`-Config YAML Matrix

### 10.1 Experiment Mode Taxonomy

| Mode Code | Modes in YAML Configs | Retrieval | Refinement | Prompt Variant | Embedder | Inference Model(s) |
| :--- | :--- | :---: | :---: | :--- | :--- | :--- |
| **`B`** | `B_local_kroma_v2`, `B_local_kroma_oaei`, `B_gui_live_demo` | True | True | `standard` | `SciBERT` + `Node2Vec` | `qwen2.5:3b` (or `deepseek-r1:1.5b`) |
| **`C`** | `C_local_no_retrieval_v2`, `C_no_retrieval_oaei` | False | True | `standard` | `SciBERT` + `Node2Vec` | `qwen2.5:3b` |
| **`D`** | `D_local_no_refinement_v2`, `D_no_refinement_oaei` | True | False | `standard` | `SciBERT` + `Node2Vec` | `qwen2.5:3b` |
| **`E`** | `E_local_no_ret_no_ref_v2`, `E_no_ret_no_ref_oaei` | False | False | `standard` | `SciBERT` + `Node2Vec` | `qwen2.5:3b` |
| **`F`** | `F_local_alt_prompt_v2`, `F_alt_prompt_oaei` | True | True | `concise_structured` | `SciBERT` + `Node2Vec` | `qwen2.5:3b` |
| **`G`** | `G_local_alt_embed_v2`, `G_alt_embed_nomic_oaei` | True | True | `standard` | `nomic-embed-text:latest` + `Node2Vec` | `qwen2.5:3b` |
| **`H`** | `H_local_debate_v2` | True | True | `standard` | `SciBERT` + `Node2Vec` | `qwen2.5:3b` + `deepseek-r1:1.5b` (`2` rounds, `abstain`) |

### 10.2 All `28` Pinned YAML Configuration Files (`1_Source/experiments/configs/`)

#### Suite 1 — `deterministic_bio_mini/` (`8` YAML files, `top_k=5`, `fixed_reference`, `confidence_threshold=8.5`, `30` pairs)

| Config File | Mode | LLM(s) | Embedder | Ret / Ref | Prompt |
| :--- | :--- | :--- | :--- | :---: | :--- |
| `01_mode_B_local_kroma_v2_qwen25_3b.yaml` | `B_local_kroma_v2` | `qwen2.5:3b` | `allenai/scibert_scivocab_uncased` | `True / True` | `standard` |
| `02_mode_C_no_retrieval_v2_qwen25_3b.yaml` | `C_local_no_retrieval_v2` | `qwen2.5:3b` | `allenai/scibert_scivocab_uncased` | `False / True` | `standard` |
| `03_mode_D_no_refinement_v2_qwen25_3b.yaml` | `D_local_no_refinement_v2` | `qwen2.5:3b` | `allenai/scibert_scivocab_uncased` | `True / False` | `standard` |
| `04_mode_E_no_ret_no_ref_v2_qwen25_3b.yaml` | `E_local_no_ret_no_ref_v2` | `qwen2.5:3b` | `allenai/scibert_scivocab_uncased` | `False / False` | `standard` |
| `05_mode_F_alt_prompt_v2_qwen25_3b.yaml` | `F_local_alt_prompt_v2` | `qwen2.5:3b` | `allenai/scibert_scivocab_uncased` | `True / True` | `concise_structured` |
| `06_mode_G_alt_embed_nomic_v2_qwen25_3b.yaml` | `G_local_alt_embed_v2` | `qwen2.5:3b` | `nomic-embed-text:latest` | `True / True` | `standard` |
| `07_mode_B_local_kroma_v2_deepseek_1_5b.yaml` | `B_local_kroma_v2` | `deepseek-r1:1.5b` | `allenai/scibert_scivocab_uncased` | `True / True` | `standard` |
| `08_mode_H_debate_v2_2A_2R.yaml` | `H_local_debate_v2` | `qwen2.5:3b` + `deepseek-r1:1.5b` | `allenai/scibert_scivocab_uncased` | `True / True` | `standard` |

#### Suite 2 — `oaei_benchmarks/batch1_baseline/` (`6` YAML files, `top_k=25`, `cal=0.2 / test=0.8`, `held_out_calibration_split`, `node2vec_walk_length=20`, `node2vec_num_walks=40`)

| Config File | Mode | Dataset | LLM | Embedder | Ret / Ref |
| :--- | :--- | :--- | :--- | :--- | :---: |
| `01_mouse_human_B_qwen25_3b.yaml` | `B_local_kroma_oaei` | `mouse_human` | `qwen2.5:3b` | `allenai/scibert_scivocab_uncased` | `True / True` |
| `02_ncit_doid_B_qwen25_3b.yaml` | `B_local_kroma_oaei` | `ncit_doid` | `qwen2.5:3b` | `allenai/scibert_scivocab_uncased` | `True / True` |
| `03_envo_sweet_B_qwen25_3b.yaml` | `B_local_kroma_oaei` | `envo_sweet` | `qwen2.5:3b` | `allenai/scibert_scivocab_uncased` | `True / True` |
| `04_mi_matonto_B_qwen25_3b.yaml` | `B_local_kroma_oaei` | `mi_matonto` | `qwen2.5:3b` | `allenai/scibert_scivocab_uncased` | `True / True` |
| `05_yago_wikidata_B_qwen25_3b.yaml` | `B_local_kroma_oaei` | `yago_wikidata` | `qwen2.5:3b` | `allenai/scibert_scivocab_uncased` | `True / True` |
| `06_nell_dbpedia_B_qwen25_3b.yaml` | `B_local_kroma_oaei` | `nell_dbpedia` | `qwen2.5:3b` | `allenai/scibert_scivocab_uncased` | `True / True` |

#### Suite 3 — `oaei_benchmarks/batch2_ablations/` (`9` YAML files, `qwen2.5:3b`, `SciBERT`, `top_k=25`)

| Config File | Mode | Dataset | Ret / Ref |
| :--- | :--- | :--- | :---: |
| `01_mouse_human_C_no_ret.yaml` | `C_no_retrieval_oaei` | `mouse_human` | `False / True` |
| `02_mouse_human_D_no_ref.yaml` | `D_no_refinement_oaei` | `mouse_human` | `True / False` |
| `03_mouse_human_E_neither.yaml` | `E_no_ret_no_ref_oaei` | `mouse_human` | `False / False` |
| `04_mi_matonto_C_no_ret.yaml` | `C_no_retrieval_oaei` | `mi_matonto` | `False / True` |
| `05_mi_matonto_D_no_ref.yaml` | `D_no_refinement_oaei` | `mi_matonto` | `True / False` |
| `06_mi_matonto_E_neither.yaml` | `E_no_ret_no_ref_oaei` | `mi_matonto` | `False / False` |
| `07_yago_wikidata_C_no_ret.yaml` | `C_no_retrieval_oaei` | `yago_wikidata` | `False / True` |
| `08_yago_wikidata_D_no_ref.yaml` | `D_no_refinement_oaei` | `yago_wikidata` | `True / False` |
| `09_yago_wikidata_E_neither.yaml` | `E_no_ret_no_ref_oaei` | `yago_wikidata` | `False / False` |

#### Suite 4 — `oaei_benchmarks/batch3_variants/` (`5` YAML files, `top_k=25`)

| Config File | Mode | Dataset | LLM | Embedder | Prompt |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `01_mouse_human_G_nomic.yaml` | `G_alt_embed_nomic_oaei` | `mouse_human` | `qwen2.5:3b` | `nomic-embed-text:latest` | `standard` |
| `02_mi_matonto_G_nomic.yaml` | `G_alt_embed_nomic_oaei` | `mi_matonto` | `qwen2.5:3b` | `nomic-embed-text:latest` | `standard` |
| `03_mouse_human_F_prompt.yaml` | `F_alt_prompt_oaei` | `mouse_human` | `qwen2.5:3b` | `allenai/scibert_scivocab_uncased` | `concise_structured` |
| `04_mi_matonto_F_prompt.yaml` | `F_alt_prompt_oaei` | `mi_matonto` | `qwen2.5:3b` | `allenai/scibert_scivocab_uncased` | `concise_structured` |
| `05_mi_matonto_B_deepseek_1_5b.yaml` | `B_local_kroma_oaei` | `mi_matonto` | `deepseek-r1:1.5b` | `allenai/scibert_scivocab_uncased` | `standard` |

---

## 11. Datasets, Normalization, Dictionaries & Provenance (`2_Dataset/`)

### 11.1 Normalized Ontology Benchmark Tracks (`2_Dataset/OAEI/`)

Each OAEI track uses stratified deterministic sampling (`seed=42`, `50` positives + `200` hard negatives = `250` pairs -> `50` calibration / `200` blind test). Ontologies exceeding `large_threshold` (`mouse_human`, `ncit_doid`, `envo_sweet`) use 2-hop neighborhood scoping around the 250-pair entities (`_two_hop_scope`); smaller tracks export complete ontologies.

| Track | Official Suite & Format | Full Classes (Src / Tgt) | Full SubClass Edges | Full RDF Triples | Exported Classes (Src / Tgt) | Exported Edges | Scoping Mode | Ref Positives | Provenance URLs & Normalization Notes |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- | :---: | :--- |
| **`deterministic_bio_mini`** | Synthetic Bio Micro-Graph (CSV) | `21 / 21` | `20 / 20` | — | `21 / 21` | `20 / 20` | `full_ontology` | `10` | `30` pairs (`10` pos / `20` neg) in `small.csv`; fast offline/live validation fixture |
| **`mouse_human`** | OAEI 2025 Anatomy (`rdf`) | `2,744 / 3,304` | `2,856 / 3,761` | `15,958 / 35,354` | `1,638 / 1,835` | `1,650 / 2,126` | `two_hop` | `1,516` | `oaei.ontologymatching.org/2025/anatomy/anatomy-dataset.zip`; OBO `genid` synonym/definition blank nodes dereferenced via `rdfs:label` |
| **`ncit_doid`** | OAEI Bio-ML 2024 Neoplasms (`bioml_tsv`) | `15,762 / 8,465` | `9,364 / 9,388` | `805,332 / 55,699` | `1,001 / 2,908` | `1,290 / 3,278` | `two_hop` | `4,686` | `zenodo.org/api/records/13119437/files/ncit-doid.zip/content` (`DOI: 10.5281/zenodo.13119437`); sampled strictly from `refs_equiv/test.tsv` & `test.cands.tsv` |
| **`envo_sweet`** | OAEI Biodiv 2023 (`rdf`) | `6,566 / 4,526` | `7,416 / 5,754` | `99,351 / 27,799` | `881 / 1,836` | `942 / 2,230` | `two_hop` | `804` | MELT TDRS `biodiv/2023/suite/envo-sweet`; `1` duplicate cell removed (`805` raw -> `804` unique) |
| **`mi_matonto`** | OAEI MSE `secondTestCase` (`rdf`) | `545 / 847` | `561 / 853` | `2,350 / 11,362` | `545 / 847` | `561 / 853` | `full_ontology` | `302` | `github.com/EngyNasr/MSE-Benchmark` (`MaterialInformation.owl` vs. `MatOnto.owl`) |
| **`yago_wikidata`** | OAEI CommonKG `yago-wikidata-v1-small` (`rdf`) | `304 / 304` | `0 / 0` | `17,094 / 18,320` | `304 / 304` | `0 / 0` | `full_ontology` | `304` | MELT TDRS `yago-wikidata-v1-small`; RDF/XML despite `.nt` upstream suffix; flat `0`-edge schema |
| **`nell_dbpedia`** | OAEI CommonKG `nell-dbpedia-v1` + `SmallTestCase` (`rdf`) | `134 / 137` | `0 / 0` | `10,741 / 10,305` | `134 / 137` | `0 / 0` | `full_ontology` | `129` | MELT `nell-dbpedia-v1` reference + `OmaimaFallatah/KnowledgeGraphsDataSet` `SmallTestCase`; `0` `subClassOf` edges; `1` target typo (`AutomobileEngine` vs. `AutombileEngine`) |

### 11.2 Pre-Normalized Dictionary Ground-Text Files (`2_Dataset/dictionaries/`)

All `14` JSONL dictionaries match the exported class counts exactly:

| Dictionary File | Entries (Lines) | Size (Bytes) |
| :--- | :---: | :---: |
| `2_Dataset/dictionaries/bio_src_dict.jsonl` | 21 | 4,988 |
| `2_Dataset/dictionaries/bio_tgt_dict.jsonl` | 21 | 5,140 |
| `2_Dataset/dictionaries/mouse_human/source_dict.jsonl` | 1,638 | 335,052 |
| `2_Dataset/dictionaries/mouse_human/target_dict.jsonl` | 1,835 | 504,728 |
| `2_Dataset/dictionaries/ncit_doid/source_dict.jsonl` | 1,001 | 560,540 |
| `2_Dataset/dictionaries/ncit_doid/target_dict.jsonl` | 2,908 | 842,993 |
| `2_Dataset/dictionaries/envo_sweet/source_dict.jsonl` | 881 | 360,791 |
| `2_Dataset/dictionaries/envo_sweet/target_dict.jsonl` | 1,836 | 407,222 |
| `2_Dataset/dictionaries/mi_matonto/source_dict.jsonl` | 545 | 124,359 |
| `2_Dataset/dictionaries/mi_matonto/target_dict.jsonl` | 847 | 235,541 |
| `2_Dataset/dictionaries/yago_wikidata/source_dict.jsonl` | 304 | 49,602 |
| `2_Dataset/dictionaries/yago_wikidata/target_dict.jsonl` | 304 | 53,420 |
| `2_Dataset/dictionaries/nell_dbpedia/source_dict.jsonl` | 134 | 24,917 |
| `2_Dataset/dictionaries/nell_dbpedia/target_dict.jsonl` | 137 | 22,889 |

---

## 12. Runtime Environment, Dependencies, CLI & GUI Operational Guide

### 12.1 Observed Execution Environments & Pinned Packages

- **Original macOS Reference Host:** `macOS-27.0.1-arm64-arm-64bit-Mach-O` (`arm64`, 10 CPU cores), Python `3.13.16`
- **Verified Windows 11 Host:** `Windows-11-10.0.26300-SP0` (`AMD64`, 16 CPU cores), Python `3.13.16` (`torch==2.15.0+cpu`, `transformers==5.24.1`)
- **Python Constraint:** `>=3.13,<3.14` in `pyproject.toml`
- **Pinned `requirements.txt` Dependencies (`12` packages):**
  `networkx==3.7`, `nltk==3.10.4`, `numpy==2.5.5`, `pytest==9.2.0`, `python-dotenv==1.2.4`, `PyYAML==6.0.4`, `rdflib==7.6.0`, `requests==2.34.2`, `scikit-learn==1.9.1`, `scipy==1.18.1`, `torch==2.15.0`, `transformers==5.24.1`

### 12.2 Verified Local Ollama Models (`<= 4B`)

| Model Name | Exact Parameter Count | Label | Family | Quantization | Context Length | Format | Digest (Prefix) | Capabilities | Role |
| :--- | :---: | :---: | :--- | :--- | :---: | :--- | :--- | :--- | :--- |
| **`qwen2.5:3b`** | `3,085,938,688` | `3.1B` | `qwen2` | `Q4_K_M` | `32,768` | `gguf` | `357c53fb659c` | `completion`, `tools` | Primary matching LLM |
| **`phi4-mini:latest`** | `3,836,021,856` | `3.8B` | `phi3` | `Q4_K_M` | `131,072` | `gguf` | `78fad5d182a7` | `completion`, `tools` | Verified eligible `<=4B` local LLM (Windows 11) |
| **`deepseek-r1:1.5b`** | `1,777,088,000` | `1.8B` | `qwen2` | `Q4_K_M` | `131,072` | `gguf` | `e0979632db5a` | `tools`, `thinking`, `completion` | Reasoning comparison & Mode `H` peer |
| **`nomic-embed-text:latest`** | `136,727,040` | `137M` | `nomic-bert` | `F16` | `2,048` | `gguf` | `0a109f422b47` | `embedding` | Optional local Mode `G` text embedder (`768-d`; blocked as chat LLM) |

### 12.3 Setup, CLI, GUI & Verification Commands

**macOS / Linux / Git Bash (`bash`):**

```bash
# 1. Create Python 3.13 venv & install dependencies (uv or pip fallback)
./1_Source/scripts/setup.sh
source .venv/bin/activate

# 2. Start Ollama & inspect local models
ollama serve &
ollama pull qwen2.5:3b
.venv/bin/python -m 1_Source.application.cli check-ollama
.venv/bin/python -m 1_Source.application.cli list-models

# 3. Execute single benchmark (isolating outputs into custom dirs so 4_Build reference runs remain untouched)
.venv/bin/python -m 1_Source.application.cli run \
  --config 1_Source/experiments/configs/deterministic_bio_mini/01_mode_B_local_kroma_v2_qwen25_3b.yaml \
  --temporal-root 3_Temporal/custom_run \
  --build-root 4_Build/custom_run

# 4. Run full batch of ablations + generate comparison reports
.venv/bin/python -m 1_Source.application.cli run-ablations \
  --configs-dir 1_Source/experiments/configs/deterministic_bio_mini \
  --temporal-root 3_Temporal/custom_suite \
  --build-root 4_Build/custom_suite

# 5. Recompute consolidated comparison bundle from saved metrics
.venv/bin/python -m 1_Source.application.cli compare \
  --metrics-dir 4_Build/oaei_benchmarks/metrics \
  --comparisons-dir 4_Build/analysis \
  --reports-dir 4_Build/analysis

# 6. Launch Web GUI (http://127.0.0.1:8765/)
./1_Source/scripts/launch_gui.sh

# 7. Run pytest & independent metric verifier
.venv/bin/pytest 1_Source/tests/ -v
.venv/bin/python -c 'from importlib import import_module; v = import_module("1_Source.evaluation.independent_verifier"); print("OAEI:", len([r for r in v.verify_directory("4_Build/oaei_benchmarks/metrics") if r["verified"]]), "/ 20"); print("Mini:", len([r for r in v.verify_directory("4_Build/mini_benchmark/metrics") if r["verified"]]), "/ 8")'
```

**Windows 11 (`PowerShell`):**

```powershell
# 1. Create Python 3.13 venv & install dependencies
.\1_Source\scripts\setup.ps1
.\.venv\Scripts\Activate.ps1

# 2. Verify Ollama service & local <=4B models
ollama pull qwen2.5:3b
.\.venv\Scripts\python.exe -m 1_Source.application.cli check-ollama
.\.venv\Scripts\python.exe -m 1_Source.application.cli list-models

# 3. Run full 38-test suite (offline + live Ollama)
.\.venv\Scripts\python.exe -m pytest 1_Source/tests/ -v

# 4. Run fast validation CLI benchmark & independently verify
.\.venv\Scripts\python.exe -m 1_Source.application.cli run `
  --config 1_Source/experiments/configs/deterministic_bio_mini/01_mode_B_local_kroma_v2_qwen25_3b.yaml
.\.venv\Scripts\python.exe -c "from importlib import import_module; v = import_module('1_Source.evaluation.independent_verifier'); print(v.verify_directory('4_Build/mini_benchmark/metrics'))"

# 5. Launch Web GUI (http://127.0.0.1:8765/)
.\1_Source\scripts\launch_gui.ps1
```

---

## 13. Comprehensive Experimental Results (`4_Build/` — All Verified Runs)

`4_Build/` holds **`222`** artifacts spanning **`20`** OAEI benchmark runs, **`8` + `1`** leakage-free `deterministic_bio_mini` runs, **`6`** completed live GUI demo runs (+ **`2`** partial `2026-11-30` runs), and **`8`** consolidated CSV/JSON analysis files under `4_Build/analysis/`.

### 13.1 Six-Track OAEI Baseline Results (`qwen2.5:3b`, `SciBERT + Node2Vec`, `top_k=25`, `200` Blind Test Pairs / Track)

| Track | Held-Out `τ*` | CandRec@25 (`in-split`) | Eval / Pruned | TP / FP / FN / TN | Precision | Recall | Calibrated F1 (`95% CI`) | Raw F1 | AP | Paper Llama-70B F1 (`Ret%`) | Paper Qwen-1.5B F1 (`Ret%`) | `ms/req` | Wall (`s`) | Tokens (In / Out) | Inv |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`mouse_human`** | `8.0` | `0.340` (`0.425`) | `36 / 164` | `5 / 1 / 35 / 159` | `0.8333` | `0.125` | `0.2174` (`[0.050, 0.368]`) | `0.2174` | `0.4266` | `0.9494` (`22.90%`) | `0.836` (`26.00%`) | `1,895.1` | `355.02` | `17,250 / 1,813` | `0` |
| **`ncit_doid`** | `9.5` | `0.060` (`0.075`) | `7 / 193` | `0 / 0 / 40 / 160` | `0.0000` | `0.000` | `0.0000` (`[0.000, 0.000]`) | `0.0952` | `0.2700` | `0.9863` (`0.00%`) | `0.974` (`0.00%`) | `2,362.3` | `287.51` | `3,628 / 474` | `0` |
| **`envo_sweet`** | `9.5` | `0.160` (`0.200`) | `15 / 185` | `0 / 0 / 40 / 160` | `0.0000` | `0.000` | `0.0000` (`[0.000, 0.000]`) | `0.0488` | `0.3318` | `0.9200` (`0.00%`) | `0.798` (`0.00%`) | `2,109.0` | `76.76` | `7,074 / 951` | `0` |
| **`mi_matonto`** | `9.5` | `0.260` (`0.325`) | `27 / 173` | `7 / 0 / 33 / 160` | `1.0000` | `0.175` | `0.2979` (`[0.130, 0.455]`) | `0.3200` | `0.4482` | `0.6125` (`48.63%`) | `0.613` (`48.59%`) | `1,689.1` | `72.43` | `10,270 / 1,457` | `0` |
| **`yago_wikidata`** | `8.0` | `0.700` (`0.875`) | `100 / 100` | `28 / 3 / 12 / 157` | `0.9032` | `0.700` | **`0.7887`** (`[0.667, 0.886]`) | `0.7887` | `0.7573` | `0.9554` (`82.56%`) | `0.955` (`82.59%`) | `1,709.7` | `220.43` | `31,479 / 5,550` | `0` |
| **`nell_dbpedia`** | `8.0` | `0.780` (`0.975`) | `78 / 122` | `19 / 0 / 21 / 160` | `1.0000` | `0.475` | **`0.6441`** (`[0.473, 0.772]`) | `0.6441` | `0.7581` | `0.9708` (`66.34%`) | `0.950` (`67.80%`) | `2,105.8` | `207.35` | `24,812 / 4,672` | `0` |

### 13.2 Aggregate & Domain-Subset Metrics (`4_Build/analysis/aggregate_summary.csv`)

| Subset | Tracks | Total TP / FP / FN | Macro Precision | Macro Recall | Macro Calibrated F1 | Macro Raw F1 | Macro AP | Micro Precision | Micro Recall | Micro F1 | Paper Llama-70B Macro F1 (`Ret%`) | Paper Qwen-1.5B Macro F1 (`Ret%`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`all_6_oaei_tracks`** | `6` | `59 / 4 / 181` | `0.6228` | `0.2458` | **`0.3247`** | `0.3524` | `0.4987` | **`0.9365`** | `0.2458` | **`0.3894`** | `0.8991` (`36.11%`) | `0.8543` (`38.00%`) |
| **`biomedical_and_bio_env_3_tracks`** | `3` | `5 / 1 / 115` | `0.2778` | `0.0417` | `0.0725` | `0.1205` | `0.3428` | `0.8333` | `0.0417` | `0.0794` | `0.9519` (`7.61%`) | `0.8693` (`8.34%`) |
| **`kg_and_mse_3_tracks`** | `3` | `54 / 3 / 66` | **`0.9677`** | `0.4500` | **`0.5769`** | `0.5843` | `0.6545` | **`0.9474`** | `0.4500` | **`0.6102`** | `0.8462` (`68.17%`) | `0.8393` (`68.73%`) |

### 13.3 Complete OAEI Ablations & Model/Embedding Variants (`per_track_comparison.csv` & `ablation_deltas.csv`)

| Track | Mode & Model / Embedder | `τ*` | CandRec@25 | Eval / Pruned | TP / FP / FN | P / R / F1 | `ΔF1` vs. Baseline | Raw F1 | AP | `ms/req` | Wall (`s`) | Tokens (In / Out) | Inv |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `mouse_human` | `C` (`no_retrieval`, `qwen2.5:3b`) | `9.5` | `0.040` | `2 / 198` | `0 / 0 / 40` | `0.000 / 0.000 / 0.0000` | **`-0.2174`** | `0.0000` | `0.2896` | `1,892.9` | `17.95` | `938 / 87` | `0` |
| `mouse_human` | `D` (`no_refinement`, `qwen2.5:3b`) | `8.0` | `0.340` | `36 / 164` | `5 / 1 / 35` | `0.833 / 0.125 / 0.2174` | `0.0000` | `0.2174` | `0.4311` | `2,250.7` | `104.11` | `17,227 / 1,816` | `0` |
| `mouse_human` | `E` (`no_ret_no_ref`, `qwen2.5:3b`) | `9.5` | `0.040` | `2 / 198` | `0 / 0 / 40` | `0.000 / 0.000 / 0.0000` | `-0.2174` | `0.0000` | `0.2896` | `1,058.3` | `10.14` | `938 / 87` | `0` |
| `mouse_human` | `G` (`nomic-embed-text`, `qwen2.5:3b`) | `9.5` | `0.040` | `7 / 193` | `0 / 0 / 40` | `0.000 / 0.000 / 0.0000` | `-0.2174` | `0.0952` | `0.2553` | `4,122.2` | `90.52` | `3,359 / 371` | `0` |
| `mouse_human` | `F` (`concise_structured`, `qwen2.5:3b`) | `9.5` | `0.340` | `36 / 164` | `3 / 0 / 37` | `1.000 / 0.075 / 0.1395` | `-0.0779` | `0.1395` | `0.4092` | `4,038.8` | `202.12` | `12,867 / 1,989` | `0` |
| `mi_matonto` | `C` (`no_retrieval`, `qwen2.5:3b`) | `8.0` | `0.300` | `34 / 166` | `3 / 0 / 37` | `1.000 / 0.075 / 0.1395` | **`-0.1583`** | `0.1395` | `0.4333` | `1,684.8` | `77.28` | `12,149 / 1,822` | `0` |
| `mi_matonto` | `D` (`no_refinement`, `qwen2.5:3b`) | `9.5` | `0.260` | `27 / 173` | `7 / 0 / 33` | `1.000 / 0.175 / 0.2979` | `0.0000` | `0.3200` | `0.4482` | `1,418.6` | `47.06` | `10,270 / 1,457` | `0` |
| `mi_matonto` | `E` (`no_ret_no_ref`, `qwen2.5:3b`) | `8.0` | `0.300` | `34 / 166` | `3 / 0 / 37` | `1.000 / 0.075 / 0.1395` | `-0.1583` | `0.1395` | `0.4333` | `1,287.0` | `57.79` | `12,149 / 1,824` | `0` |
| `mi_matonto` | `G` (`nomic-embed-text`, `qwen2.5:3b`) | `9.5` | **`0.500`** | `34 / 166` | `7 / 0 / 33` | `1.000 / 0.175 / 0.2979` | `0.0000` | **`0.3600`** | **`0.6962`** | `3,538.6` | `161.43` | `12,552 / 1,796` | `0` |
| `mi_matonto` | `F` (`concise_structured`, `qwen2.5:3b`) | `9.5` | `0.260` | `27 / 173` | `6 / 1 / 34` | `0.857 / 0.150 / 0.2553` | `-0.0426` | `0.2553` | `0.4036` | `3,425.1` | `108.64` | `7,688 / 1,363` | `0` |
| `mi_matonto` | `B` (`deepseek-r1:1.5b`, `SciBERT`) | `9.5` | `0.260` | `27 / 173` | `1 / 0 / 39` | `1.000 / 0.025 / 0.0488` | `-0.2491` | `0.1395` | `0.3198` | `15,252.4` | `477.20` | `10,000 / 16,284` | **`10`** |
| `yago_wikidata` | `C` (`no_retrieval`, `qwen2.5:3b`) | `8.0` | `0.700` | `100 / 100` | `28 / 3 / 12` | `0.903 / 0.700 / 0.7887` | `0.0000` | `0.7887` | `0.7615` | `2,731.2` | `317.81` | `31,479 / 5,552` | `0` |
| `yago_wikidata` | `D` (`no_refinement`, `qwen2.5:3b`) | `8.0` | `0.700` | `100 / 100` | `28 / 3 / 12` | `0.903 / 0.700 / 0.7887` | `0.0000` | `0.7887` | `0.7615` | `2,957.3` | `387.90` | `31,479 / 5,552` | `0` |
| `yago_wikidata` | `E` (`no_ret_no_ref`, `qwen2.5:3b`) | `8.0` | `0.700` | `100 / 100` | `28 / 3 / 12` | `0.903 / 0.700 / 0.7887` | `0.0000` | `0.7887` | `0.7615` | `2,828.2` | `366.36` | `31,479 / 5,552` | `0` |

### 13.4 Threshold Sensitivity Analysis on OAEI Baselines (`4_Build/analysis/threshold_sensitivity.csv`)

Sweeping $\tau \in [5.0, 9.5]$ reveals strong discrete confidence quantization from `qwen2.5:3b` (`8.0` vs. `8.5` cliff):

| Track (`B_local_kroma_oaei`) | F1 @ `τ = 5.0..8.0` (`acc / rej / unc`) | F1 @ `τ = 8.5..9.5` (`acc / rej / unc`) | Held-Out `τ*` | Effect |
| :--- | :--- | :--- | :---: | :--- |
| **`mouse_human`** (`36` eval) | `0.217` (`P=0.833, R=0.125`, `acc=6`) | `0.000` (`acc=0`, `unc=36`) | `8.0` | Optimal regime captured cleanly at `τ*=8.0` |
| **`ncit_doid`** (`7` eval) | **`0.095`** (`P=1.000, R=0.050`, `acc=2`) | `0.000` (`acc=0`, `unc=7`) | `9.5` | Calibration picked `9.5` on tie -> `0.095 -> 0.000` loss |
| **`envo_sweet`** (`15` eval) | **`0.049`** (`P=1.000, R=0.025`, `acc=1`) | `0.000` (`acc=0`, `unc=15`) | `9.5` | Calibration picked `9.5` on tie -> `0.049 -> 0.000` loss |
| **`mi_matonto`** (`27` eval) | `0.320` (`P=0.800, R=0.200`, `acc=10`) | `0.298` (`P=1.000, R=0.175`, `acc=7`) | `9.5` | Higher precision (`0.80 -> 1.00`) at slight recall cost |
| **`yago_wikidata`** (`100` eval) | **`0.789`** (`P=0.903, R=0.700`, `acc=31`) | `0.333` (`P=1.000, R=0.200`, `acc=8`) | `8.0` | Optimal regime captured cleanly at `τ*=8.0` |
| **`nell_dbpedia`** (`78` eval) | **`0.644`** (`P=1.000, R=0.475`, `acc=19`) | `0.333` (`P=1.000, R=0.200`, `acc=8`) | `8.0` | Optimal regime captured cleanly at `τ*=8.0` |

### 13.5 Leakage-Free `deterministic_bio_mini` Suite (`4_Build/mini_benchmark/`, `30` pairs, `top_k=5`)

| Run Mode | Model / Embedder | Protocol / `τ` | Test Pairs | CandRec@5 | Eval / Pruned | TP / FP / FN | Calibrated P / R / F1 | Raw F1 | AP | `ms/req` | Wall (`s`) | Tokens (In / Out) | Inv |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `B_local_kroma_v2` | `qwen2.5:3b` / `SciBERT` | `fixed_ref` / `8.5` | `30` | `1.000` | `23 / 7` | `0 / 0 / 10` | `0.0 / 0.0 / 0.0000` | `0.5714` | `0.7677` | `2,117.9` | `50.81` | `9,622 / 1,440` | `0` |
| `C_local_no_retrieval_v2` | `qwen2.5:3b` / `SciBERT` | `fixed_ref` / `8.5` | `30` | `0.300` | `9 / 21` | `0 / 0 / 10` | `0.0 / 0.0 / 0.0000` | `0.0000` | `0.4850` | `1,707.7` | `16.85` | `3,305 / 450` | `0` |
| `D_local_no_refinement_v2` | `qwen2.5:3b` / `SciBERT` | `fixed_ref` / `8.5` | `30` | `1.000` | `23 / 7` | `0 / 0 / 10` | `0.0 / 0.0 / 0.0000` | `0.5714` | `0.7677` | `1,397.3` | `33.47` | `9,622 / 1,440` | `0` |
| `E_local_no_ret_no_ref_v2` | `qwen2.5:3b` / `SciBERT` | `fixed_ref` / `8.5` | `30` | `0.300` | `9 / 21` | `0 / 0 / 10` | `0.0 / 0.0 / 0.0000` | `0.0000` | `0.4850` | `1,202.1` | `12.14` | `3,305 / 482` | `0` |
| `F_local_alt_prompt_v2` | `qwen2.5:3b` / `SciBERT` | `fixed_ref` / `8.5` | `30` | `1.000` | `23 / 7` | `2 / 0 / 8` | `1.0 / 0.2 /` **`0.3333`** | `0.3333` | **`0.9354`** | `1,793.9` | `42.56` | `7,365 / 1,284` | `0` |
| `G_local_alt_embed_v2` | `qwen2.5:3b` / `nomic` | `fixed_ref` / `8.5` | `30` | `1.000` | `21 / 9` | `0 / 0 / 10` | `0.0 / 0.0 / 0.0000` | `0.5714` | `0.7722` | `1,599.4` | `33.79` | `8,776 / 1,261` | `0` |
| `B_local_kroma_v2` | `deepseek-r1:1.5b` / `SciBERT` | `fixed_ref` / `8.5` | `30` | `1.000` | `23 / 7` | `0 / 0 / 10` | `0.0 / 0.0 / 0.0000` | `0.0000` | `0.2847` | `8,311.6` | `192.99` | `9,392 / 14,390` | **`5`** |
| `H_local_debate_v2` | `qwen2.5:3b + deepseek-r1:1.5b` | `fixed_ref` / `8.5` | `30` | `1.000` | `23 / 7` (`92` calls) | `0 / 0 / 10` | `0.0 / 0.0 / 0.0000` | `0.5714` | `0.6800` | `5,280.5` | `487.99` | `37,098 / 30,421` | `0` |
| `B_local_kroma_held_out_cal_check` | `qwen2.5:3b` / `SciBERT` | `held_out` / `8.0` | `18` | `0.600` | `15 / 3` | `2 / 1 / 4` | `0.667 / 0.333 /` **`0.4444`** | `0.4444` | `0.8135` | `2,038.0` | `43.14` | `7,634 / 893` | `0` |

### 13.6 Live GUI Demo Executions (`4_Build/gui_demo/`)

Six completed live Web GUI demonstrations exist on disk (`2026-11-29` and `2026-11-30`), plus two partial `deepseek-r1:1.5b` runs from `2026-11-30` (`130500Z` and `135049Z`) with checkpoints/snapshots without a final metrics `.json`:

| Experiment ID | Dataset | Model | `τ` | CandRec | Eval / Pruned | TP / FP / FN | P / R / F1 | Raw F1 | AP | Inv |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `20261129T124752Z_B_gui_live_demo_yago_wikidata_qwen2.5_3b_c436301f` | `yago_wikidata` | `qwen2.5:3b` | `8.0` | `0.700` | `100 / 100` | `28 / 3 / 12` | `0.9032 / 0.700 / 0.7887` | `0.7887` | `0.7573` | `0` |
| `20261129T155039Z_B_gui_live_demo_envo_sweet_qwen2.5_3b_89a52c47` | `envo_sweet` | `qwen2.5:3b` | `9.5` | `0.160` | `15 / 185` | `0 / 0 / 40` | `0.0000 / 0.000 / 0.0000` | `0.0488` | `0.3318` | `0` |
| `20261129T155335Z_B_gui_live_demo_mouse_human_qwen2.5_3b_912c8515` | `mouse_human` | `qwen2.5:3b` | `8.0` | `0.340` | `36 / 164` | `5 / 1 / 35` | `0.8333 / 0.125 / 0.2174` | `0.2174` | `0.4266` | `0` |
| `20261129T163625Z_B_gui_live_demo_deterministic_bio_mini_qwen2.5_3b_ac628534` | `deterministic_bio_mini` | `qwen2.5:3b` | `8.0` | `1.000` | `23 / 7` (`5` acc, `18` unc, `0` rej) | `5 / 0 / 5` | `1.0000 / 0.500 /` **`0.6667`** | `0.6667` | `0.8298` | `0` |
| `20261129T165613Z_B_gui_live_demo_mouse_human_qwen2.5_3b_912c8515` | `mouse_human` | `qwen2.5:3b` | `8.0` | `0.340` | `36 / 164` | `5 / 1 / 35` | `0.8333 / 0.125 / 0.2174` | `0.2174` | `0.4266` | `0` |
| `20261130T131737Z_B_gui_live_demo_mouse_human_deepseek-r1_1.5b_046efd45` | `mouse_human` | `deepseek-r1:1.5b` | `9.5` | `0.340` | `36 / 164` (`3` acc, `33` unc, `0` rej) | `3 / 0 / 37` | `1.0000 / 0.075 / 0.1395` | `0.1364` | `0.3374` | **`10`** |

### 13.7 Stage-Level Runtime & Memory Profile (`4_Build/analysis/runtime_efficiency.csv`)

- **Peak Resident Memory (`macOS` RSS):** `813–881 MB` on `deterministic_bio_mini`; `1,117.2 MB` on cached `mouse_human` (`deepseek-r1:1.5b` GUI run); `4,275.1 MB` on `mi_matonto`–`nell_dbpedia`; up to `12,406.7 MB` (`~12.1 GB`) during initial uncached `SciBERT + Node2Vec` embedding builds across `mouse_human`, `ncit_doid`, and `envo_sweet`.
- **Cold vs. Warm Embedding Latency:** Cold uncached runs spend `254.0 s` (`mouse_human`), `261.1 s` (`ncit_doid`), and `32.7 s` (`envo_sweet`) in Stage 6, whereas warm cache hits drop Stage 6 embedding time to `0.07–9.08 s`.
- **LLM Throughput:** `qwen2.5:3b` averages `1,689–2,362 ms/req` (`335–586 tokens/pair`); `deepseek-r1:1.5b` averages `8,312 ms/req` (`mini`), `12,191 ms/req` (`mouse_human` GUI), and `15,252 ms/req` (`mi_matonto`) due to heavy chain-of-thought token emission (`25,277` output tokens on `36` `mouse_human` pairs).

### 13.8 Historical Diagnostic Rows (`historical_invalid_diagnostic`)

`4_Build/analysis/per_track_comparison.csv` also preserves `9` early diagnostic rows (`rows 2–10`, `2026-11-28T17:45–18:02`) prior to full leakage-free zero-shot standardization cleanly labeled `result_category = "historical_invalid_diagnostic"`. All official metrics in `README.md`, `REPRODUCTION.md`, `5_Documentation/DOCUMENTATION.md`, and `aggregate_summary.csv` exclude them.

---

## 14. Testing, Independent Verification & Quality Assurance (`1_Source/tests/`)

### 14.1 Complete Test Suite Inventory (`11` Modules, `38` Collected Tests)

Latest recorded full execution on **Windows 11 (`win32`, Python `3.13.16`)**: `.\.venv\Scripts\python.exe -m pytest 1_Source/tests/ -v` -> **`38 passed in 175.86s`** (`0` failures, `0` skips, `0` warnings, including live Ollama integration checks). Prior **macOS ARM64** verification: **`37 passed in 6.32s`**.

| Module (`1_Source/tests/`) | LOC | Tests | Test Function Names & Coverage |
| :--- | :---: | :---: | :--- |
| `test_embeddings_and_candidates.py` | 104 | 4 | `test_cached_embedding_model_avoids_recomputation`, `test_ollama_embedding_provider_mocked`, `test_candidate_selection_and_candidate_recall`, `test_zero_edge_graph_returns_zero_structural_embeddings` |
| `test_gui.py` | 194 | 2 | `test_gui_minimal_visual_style_and_state`, `test_gui_rejects_above_4b_offline_missing_and_executes_pipeline` (verifies minimal UI style, `format_decision_label`, threshold badges, full `<details>` reasons, filter tabs, `<=4B`/offline/missing dataset validation, live pipeline execution, and CSV export) |
| `test_oaei_converter.py` | 99 | 1 | `test_oaei_rdf_conversion_with_blank_node_synonyms` (tests OWL + OBO blank-node synonym dereferencing & RDF alignment normalization with explicit UTF-8 I/O) |
| `test_ollama_adapter.py` | 120 | 4 | `test_ollama_backend_registered_without_api_key`, `test_parameter_limit_rejects_above_4b_and_accepts_under_4b`, `test_ollama_provider_retries_transient_timeout_and_parses_tokens`, `test_ollama_connection_error_raises_cleanly` |
| `test_ollama_integration.py` | 81 | 2 | `test_live_ollama_metadata_and_4b_guard`, `test_live_ollama_chat_and_embedding` (live `@pytest.mark.integration` checks against local Ollama `127.0.0.1:11434`; dynamically picks `qwen3.5:4b` or any installed `>4B` model for parameter-limit rejection and gives clear skip hints if `qwen2.5:3b` / `nomic-embed-text:latest` are missing) |
| `test_pipeline_and_evaluation.py` | 172 | 4 | `test_load_yaml_experiment_config`, `test_end_to_end_pipeline_and_checkpoint_resume`, `test_core_scoring_and_metrics_listener`, `test_experiment_manager_recreates_deleted_parent_dirs` |
| `test_protocol_integrity.py` | 403 | 9 | `test_zero_eval_label_leakage_and_order_independence`, `test_demonstration_provenance_and_stratified_splitting`, `test_refinement_enabled_vs_disabled_integration`, `test_comparability_guard_and_full_reference_candidate_recall`, `test_debate_tie_resolution_and_agent_order_independence`, `test_latency_aggregation_excludes_pruned_and_tracks_debate_calls`, `test_calibration_test_isolation_and_pipeline_calibration`, `test_experiment_id_uniqueness_and_immutability`, `test_custom_temporal_and_build_root_isolation` |
| `test_py313_compat.py` | 62 | 4 | `test_python_313_runtime`, `test_core_and_adaptation_imports`, `test_node2vec_py313_fallback_produces_expected_dimensions`, `test_cross_platform_peak_memory_mb` |
| `test_refinement.py` | 35 | 2 | `test_offline_refine_collapses_bisimilar_graph`, `test_online_refine_merges_and_flags_conflicts` |
| `test_response_parser.py` | 62 | 4 | `test_parse_valid_json_and_fences_and_prose`, `test_parse_invalid_or_ambiguous_never_becomes_positive`, `test_confidence_gate_respects_threshold_8_5`, `test_xml_tag_compatibility_mode` |
| `test_retrieval.py` | 56 | 2 | `test_two_hop_neighborhood_sampling`, `test_knowledge_retrieval_vs_disabled_mode` |

### 14.2 Independent Verification, Windows 11 CLI Reproduction & Live GUI Check

- **`independent_verifier.py` (macOS Reference Suite):** Confirmed **`20/20` OAEI runs**, **`8/8` mini benchmark runs**, and **`20261129T163625Z_B_gui_live_demo_deterministic_bio_mini_qwen2.5_3b_ac628534`** (`TP=5, FP=0, FN=5, TN=20`, `P=1.000, R=0.500, F1=0.667, CandRec@5=1.000`) all satisfy `verified: True` with zero split overlap, zero label leakage, exact metric parity, and `<= 4B` parameter compliance.
- **Windows 11 Baseline CLI Reproduction (`2026-11-30`):** Executed `01_mode_B_local_kroma_v2_qwen25_3b.yaml` (`experiment_id`: `20261130T144537Z_B_local_kroma_v2_deterministic_bio_mini_qwen2.5_3b_ca2bcca5`): `CandRec@5 = 1.0`, `23` evaluated / `7` pruned, `Raw F1 = 0.666667`, `AP = 0.87487`, calibrated `F1 = 0.0` at `τ = 8.5`, verified with `independent_verifier.verify_directory('4_Build/mini_benchmark/metrics')` (`verified: True`).
- **Live HTTP GUI Check:** Verified `200 OK` on `GET /` (`20,489 B`), healthy Ollama state, dataset discovery, cross-platform `/api/open-output` (`open` / `os.startfile` / `xdg-open`), and `30`-row CSV export matching HTML decision labels (`MATCH`, `UNCERTAIN — REQUIRES REVIEW`, `PRUNED (NOT EVALUATED)`). On Windows 11, `.\1_Source\scripts\launch_gui.ps1 --no-browser` serves the GUI on `http://127.0.0.1:8765/`.

---

## 15. Deep Scientific Analysis, Architectural Bottlenecks & Limitations

1. **Ultra-High Precision of `3B` Instruction-Tuned Inference (`93.65%` Micro-Precision):** Across `1,200` OAEI blind test pairs (`263` surviving LLM evaluations), `qwen2.5:3b` emits only **`4` false positives** while maintaining `0` invalid JSON responses.
2. **Primary Bottleneck — Unaligned Separate `Node2Vec` Structural Concatenation:** `LocalKromaPipeline` calls `compute_combined_embeddings()` separately on source (`src_adj`) and target (`tgt_adj`) graphs. Each independent Skip-Gram embedding optimizes into an unaligned `128-d` coordinate system (`concat` -> `896-d`), adding orthogonal noise onto `768-d` `SciBERT` cosine comparisons across deep hierarchies (`CandRec@25 = 0.060` on `ncit_doid`, `0.160` on `envo_sweet`, `0.340` on `mouse_human`). Conversely, `0`-edge flat KGs (`yago_wikidata`, `nell_dbpedia`) produce all-zero structural vectors, leaving `SciBERT` geometry intact (`CandRec@25 = 0.700–0.780`; `F1 = 0.7887` and `0.6441`).
3. **Calibration Sensitivity Under Sparse Positives (`τ* = 9.5`):** When low candidate recall starves the `50`-pair calibration holdout of positives (`ncit_doid`, `envo_sweet`), descending tie-breaking selects `τ* = 9.5`, filtering valid `conf = 8.0` true positives into `uncertain` (`Raw F1 = 0.0952 -> Calibrated F1 = 0.0000` on `ncit_doid`, `0.0488 -> 0.0000` on `envo_sweet`).
4. **Refinement Neutrality (`ΔF1 = 0.000`):** Disabling taxonomic refinement (`Mode D`) yields zero F1 delta (`affected_pairs = 0`) because high-precision sparse predictions rarely trigger rank conflicts or cross-branch block propagations.
5. **Reasoning-Model Latency & Format Fragility (`deepseek-r1:1.5b`):** Unbounded `<think>` rationales blow up output tokens (`16,284` on `27` `mi_matonto` pairs; `25,277` on `36` `mouse_human` pairs) and latency (`12.2–15.3 s/req`), frequently exhausting `max_output_tokens` before closing JSON (`10/27` = `37.0%` invalid on `mi_matonto`; `10/36` = `27.8%` invalid on `mouse_human`).
6. **Domain-Dependent Text Embedder Tradeoffs (`SciBERT` vs. `nomic-embed-text`):** Switching to `nomic-embed-text:latest` boosted `mi_matonto` (`CandRec@25` `0.260 -> 0.500`, `AP` `0.448 -> 0.696`), yet severely hurt `mouse_human` (`0.340 -> 0.040`).
7. **2-Hop Scoped Evaluation Scope:** `mouse_human`, `ncit_doid`, and `envo_sweet` benchmark stratified `250`-pair slices inside 2-hop ontology neighborhoods rather than full quadratic cross-products.

---

## 16. Key Engineering Milestones Reflected in Current Code

- **Clean-Room Refactor & 5-Folder Consolidation:** Extracted all `core/` primitives locally (`0` `from/import kroma` statements), purged intermediate scratch files/logs/raw archives, and standardized onto `1_Source/`..`5_Documentation/`.
- **Python 3.13 Pure-PyTorch `Node2Vec` (`node2vec_py313.py`):** Bypassed `gensim`/`numpy<2.0` incompatibility with deterministic second-order biased walks and Skip-Gram Negative Sampling.
- **Zero-Edge `build_graph()` Parity (`1_Source/core/embeddings.py`):** Removed isolated node insertion so flat `0`-edge graphs reliably return exact zero structural vectors (`max_abs = 0.0`), resolving random-walk drift (`0.1237`).
- **Write-Path & Crash Resilience (`1_Source/application/experiment_manager.py`):** Added `.parent.mkdir(parents=True, exist_ok=True)` before every write/append and regression-tested deleted temporal/build parent recovery.
- **Final Web GUI Corrections (`1_Source/gui/app.py` & `test_gui.py`):** Replaced misleading binary labels (`uncertain` previously shown as `NO MATCH`) with `MATCH`, `NO MATCH`, `UNCERTAIN — REQUIRES REVIEW`, and `PRUNED (NOT EVALUATED)` across HTML + CSV export; removed `.slice(0, 140)` truncation in favor of full wrapped/expandable `<details class="reason-details">` blocks in a `1180px` fixed table with category filters, live `Active threshold: τ` badge, explicit pipeline/decision breakdown rows, and accurate `fixed_reference` candidate-pruning wording.
- **Cross-Platform Extension (Windows 11 + macOS/Linux Parity):** Guarded POSIX-only `resource` in `evaluator.py` with Win32 `ctypes` (`psapi.GetProcessMemoryInfo` / `kernel32.GetCurrentProcess`) peak RSS lookup (`test_cross_platform_peak_memory_mb`); added `delay=True` + `ExperimentManager.close()` and `LocalKromaPipeline.execute()` `try ... finally:` cleanup to prevent Windows `WinError 32` file locks; made GUI `/api/open-output` cross-platform (`open` / `os.startfile` / `xdg-open`); updated `test_ollama_integration.py` for dynamic `>4B` local model detection and enforced UTF-8 I/O across tests; added `setup.ps1`, `launch_gui.ps1`, and `pyproject.toml`, plus `pip` fallback and Windows Git Bash detection in `setup.sh` / `launch_gui.sh`.

---

## 17. Current Project State & Operational Checklist (`2026-11-30`)

As of **`2026-11-30T17:10+02:00`**, the repository is complete, self-contained, cross-platform across **macOS, Linux, and Windows 11**, and ready for academic submission, evaluation, and live demonstration. Observed live workspace notes:

1. **Populated Local Embedding Cache:** `3_Temporal/cache/embeddings/` caches `SciBERT` vectors automatically on first execution (`CachedEmbeddingModel`), avoiding cold-start HF SciBERT latency on subsequent `SciBERT` runs.
2. **Documentation & Test-Count Sync (Resolved):** All 5 project documentation files (`README.md`, `REPRODUCTION.md`, `5_Documentation/DOCUMENTATION.md`, `DOCUMENTED_DEVELOPMENT.md`, `SUMMARIZED_DEVELOPMENT.md`) now consistently report **`38` automated tests**, `4` platform scripts (`setup.sh`, `launch_gui.sh`, `setup.ps1`, `launch_gui.ps1`), and cross-platform Windows 11 + macOS/Linux behavior.
3. **Windows 11 End-to-End Verification:** Verified `setup.ps1`, `check-ollama`, `list-models`, all **`38` pytest checks** (`38 passed in 175.86s`), and the `deterministic_bio_mini` CLI baseline run (`20261130T144537Z_B_local_kroma_v2_deterministic_bio_mini_qwen2.5_3b_ca2bcca5`, `verified: True` via `independent_verifier.py`). Note that this Windows checkout contains `deterministic_bio_mini` plus 5 OAEI tracks (`mi_matonto`, `mouse_human`, `ncit_doid`, `nell_dbpedia`, `yago_wikidata`; `envo_sweet` and precomputed `4_Build/` reference runs from the original macOS run are excluded from this checkout).
4. **Interactive Browser Walkthrough:** Launch `./1_Source/scripts/launch_gui.sh` (macOS/Linux/Git Bash) or `.\1_Source\scripts\launch_gui.ps1` (Windows PowerShell) and open `http://127.0.0.1:8765/` to inspect the live interface, CSS wrapping, and `<details class="reason-details">` toggles interactively.
