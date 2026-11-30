# `SUMMARIZED_DEVELOPMENT.md` — Comprehensive Project State Summary

> **Project:** `local-llm-ontology-matcher` (`0.1.0`) — `RR2_KROMA_LocalAdaptation`  
> **Domain:** Applied Computational Intelligence (UBB) — Applied Computational Linguistics (Year 2, Semester 1)  
> **Snapshot Date:** `2026-11-30`  
> **Runtime Target:** Python 3.13 (`>=3.13,<3.14`) on **macOS, Linux, and Windows 11** + Local Ollama Models (`<= 4,000,000,000` parameters)

---

## 1. Executive Overview & Project Identity

`RR2_KROMA_LocalAdaptation` is a clean-room, self-contained **Python 3.13** reimplementation and empirical evaluation of retrieval-augmented and refinement-based **ontology matching** powered exclusively by local **Ollama** Large Language Models capped at **at most 4 billion parameters ($\le 4\text{B}$)**.

The repository consolidates a complete execution engine, pure-PyTorch structural graph embedder, local Ollama client/parser adapters, dataset normalization converter, out-of-sample threshold calibrator, leakage-free evaluator, independent verification utility, zero-dependency web demonstration GUI, pinned YAML experiment suite, normalized OAEI datasets, pre-computed experimental artifacts, and consolidated technical documentation into a compact five-folder workspace (`1_Source/`, `2_Dataset/`, `3_Temporal/`, `4_Build/`, `5_Documentation/`).

### Central Research Question

> *How much ontology-matching performance can be achieved and diagnosed using a compact local LLM ($\le 4\text{B}$ parameters) combined with retrieval, structural/textual embeddings, calibrated confidence thresholding, and taxonomic refinement under a strict leakage-free zero-shot protocol?*

---

## 2. Origin, Scientific Attribution & Comparison with Original KROMA (ISWC 2025)

### Scientific Attribution

This implementation is based on the methodology introduced by **Lam Nguyen, Erika Barcelos, Roger French, and Yinghui Wu** in:

- **Paper:** *"KROMA: Ontology Matching with Knowledge Retrieval and Large Language Models"*, *The Semantic Web — ISWC 2025*, Lecture Notes in Computer Science (LNCS), Springer
- **DOI:** `10.1007/978-3-032-09527-5_34`
- **arXiv:** `arXiv:2507.14032`
- **Upstream Repository:** `https://github.com/lamng3/kroma` (`CC BY 4.0`)

### Clean-Room Status

Copyrighted upstream source files, documentation PDFs, cloud-API configurations, and raw third-party OAEI archive downloads are omitted from this distribution. All implementation logic in [`1_Source/`](1_Source/) was written cleanly for Python 3.13 + local Ollama execution and analysis.

### Key Differences vs. Original KROMA

| Dimension | Original KROMA (`ISWC 2025`) | This Local Reimplementation (`1_Source/`) |
| :--- | :--- | :--- |
| **LLM Backend** | Hosted cloud APIs (`TogetherAI`, `OpenAI`; `70B`-class models) | Local Ollama `POST /api/chat` strictly capped at `<= 4,000,000,000` parameters via `POST /api/show` (`metadata.py`) |
| **Core Engine & Python 3.13** | Upstream `kroma` package + `gensim`/`node2vec` (blocked on Python 3.13 by `gensim` `numpy<2.0` constraint) | Self-contained `1_Source/core/` + pure-PyTorch `Node2Vec` (`node2vec_py313.py`) + `SciBERT` or local `nomic-embed-text` |
| **Leakage & Split Controls** | Shared demo/eval retrieval and unsplit threshold evaluation | Zero-shot default (`n_shot_demo=0` on OAEI), strict disjoint splits (`DataLeakageError`), and held-out calibration holdout |
| **Candidate Denominator** | Filtered evaluation pools | Full-reference `CandRec@K` and full-denominator Recall/F1 (pruned positives always counted as `FN`) |
| **Debate & Parser** | Insertion-order tie handling | Explicit deterministic tie policy (`"abstain"`, `"reject"`, `"confidence_weighted"`) and brace-balanced JSON + XML parser (`<think>` stripping) |
| **Demo Interface** | CLI scripts | Zero-dependency stdlib `ThreadingHTTPServer` web GUI (`1_Source/gui/app.py`, launched via `1_Source/scripts/launch_gui.sh` or `launch_gui.ps1`, cross-platform `/api/open-output`) |
| **Platform Support** | Python `<3.13` / POSIX-centric | Cross-platform **macOS, Linux, and Windows 11** (`setup.sh` / `setup.ps1`, POSIX `resource` + Win32 `GetProcessMemoryInfo` RSS, `delay=True` & closed log handlers) |
| **Provenance & Immutability** | Ad-hoc run outputs | Git-independent SHA-256 source/prompt/split/config snapshots and immutable experiment IDs (`ExperimentManager`) |

---

## 3. Scope, ACL Foundations & Core Engineering Principles

### Applied Computational Linguistics (ACL) Concepts

| Concept | Definition & Role in This Implementation |
| :--- | :--- |
| **Ontology (`OWL` / `RDF`)** | A formal domain model containing classes/concepts, taxonomic `subClassOf` hierarchies, labels, synonyms, and definitions. |
| **Ontology Alignment** | A set of correspondence tuples `(e_s, e_t, ≡, c)` linking source concept `e_s` and target concept `e_t` with equivalence `≡` and confidence `c ∈ [0, 10]`. |
| **Synonymy & Lexical Gap** | Equivalent concepts across schemas frequently share zero surface tokens (e.g., `Cushing Disease` vs. `ACTH-secreting pituitary adenoma`, `Au` vs. `Gold Atom`). |
| **Distributional & Structural Embeddings** | Dense text vectors (`SciBERT` `768-d` CLS pooling or `nomic-embed-text` `768-d`) concatenated with `128-d` pure-PyTorch `Node2Vec` structural vectors (`896-d` combined) and indexed via cosine `VectorStore`. |
| **Retrieval-Augmented Context (RAG)** | Grounding opaque concept codes with 1-hop/2-hop taxonomic neighbors (`parents`, `children`, `grandparents`, `grandchildren`, `siblings`), synonyms, definitions, and top-`k` structural/lexical hints prior to prompting. |
| **Confidence-Gated Classification** | Models output `{"answer": "YES"|"NO", "confidence": 0–10, "reason": ...}`; `YES` with `c >= τ` becomes `accepted` (`MATCH`), `c < τ` or invalid becomes `uncertain` (`UNCERTAIN — REQUIRES REVIEW`), and `NO` with `c >= τ` becomes `rejected` (`NO MATCH`). |
| **Taxonomic Refinement** | Bisimulation-inspired `offline_refine` and `online_refine` (`1_Source/core/refinement.py`) collapse structurally equivalent rank blocks and flag rank conflicts without accessing ground truth. |
| **Leakage-Free Evaluation** | Type-separated `PairRecord` (unlabeled) vs. `LabeledPair` (split/calibration/evaluation only) and strict disjointness (`DataLeakageError`) across train/demonstration, held-out calibration (`50` pairs), and blind test (`200` pairs) partitions. |

### Core Engineering Principles

1. **Strict `<= 4B` Parameter Ceiling:** Enforced at runtime before any LLM call (`DEFAULT_MAX_PARAMETERS = 4_000_000_000` in `1_Source/adapters/ollama/metadata.py`) across both CLI and GUI. Models exceeding `4B` parameters or lacking verifiable parameter metadata raise `ModelParameterLimitError` / HTTP `400`.
2. **Strict Data Isolation & Zero Label Leakage:** `PairRecord` objects passed into matching and prompt construction carry no ground-truth labels; `validate_partition_isolation()` raises `DataLeakageError` on any overlap across train/demo, calibration, and test splits. External demonstrations (`load_external_demonstrations`) are also checked against calibration/test IDs.
3. **Full-Denominator Evaluation:** Candidate pruning (`top_k=25` on OAEI, `top_k=5` on mini) removes pairs outside top-`k` cosine neighbors from LLM inference (`status="pruned_by_candidate_filter"`), but all pruned ground-truth positives remain in the Recall/F1 denominator (`FN = FN_pruned + FN_eval`).
4. **Never Silently Convert Ambiguity to Positive:** `parse_structured_response()` rejects empty, malformed, ambiguous, or missing-confidence outputs (`valid=False`), and `apply_confidence_gate()` ensures invalid or low-confidence responses always map to `prediction=0, accepted=False, status="uncertain"`.
5. **Order-Independent Debate Resolution:** Multi-agent voting (`resolve_debate_votes`) averages or sums confidences explicitly under `"abstain"`, `"reject"`, or `"confidence_weighted"` tie policies so agent ordering never affects results.
6. **Git-Independent Reproducibility:** Fixed `seed=42`, `temperature=0.0`, SHA-256 checksums for the Python tree (`compute_source_tree_sha256`), prompt template/variant (`compute_prompt_sha256`), partition manifest, and config snapshot, plus immutable artifact writes (`ExperimentAlreadyExistsError`, `ExperimentImmutableError`).
7. **Cross-Platform Portability (macOS, Linux & Windows 11):** `evaluator.py` guards `import resource` and queries Win32 `GetProcessMemoryInfo` via `ctypes`; `ExperimentManager` uses `logging.FileHandler(..., delay=True)` + `.close()` (invoked inside `LocalKromaPipeline.execute()` `finally:`) to avoid Windows file locks; `/api/open-output` dispatches `open` (`darwin`), `os.startfile` (`win32`), or `xdg-open` (Linux); all tests enforce explicit UTF-8 I/O and dynamic `>4B` Ollama detection; and dual `bash`/`PowerShell` scripts provide `uv` or `pip` fallback.

---

## 4. Repository Structure & Complete Content Inventory

The workspace uses a clean **5-folder layout** plus root configuration and documentation files:

```text
RR2_KROMA_LocalAdaptation/
├── README.md                          # Project overview, Quick Start, headline metrics & attribution (70 lines)
├── REPRODUCTION.md                    # Step-by-step local environment, CLI, GUI & verification guide (143 lines)
├── SUMMARIZED_DEVELOPMENT.md          # Complete project state & technical summary (this document)
├── pyproject.toml                     # Python >=3.13,<3.14 project metadata & pytest config (13 lines)
├── requirements.txt                   # Exact pinned Python 3.13 package versions (13 lines)
├── skills-lock.json                   # Local tooling skill lockfile
├── 1_Source/                          # 50 Python files (8,388 lines), 4 scripts, 28 YAMLs, 11 test modules
│   ├── core/                          # Self-contained matching domain engine (8 .py files)
│   ├── adapters/                      # Local Ollama API/parser & Node2Vec/cache embeddings (9 .py files)
│   ├── agents/                        # 2-hop retrieval, prompts & confidence/debate matchers (4 .py files)
│   ├── application/                   # 11-stage pipeline, CLI, config, splits, tracker & OAEI converter (7 .py files)
│   ├── evaluation/                    # Calibration, full evaluation, analysis, comparison & verifier (6 .py files)
│   ├── gui/                           # Stdlib ThreadingHTTPServer live web GUI (3 .py files)
│   ├── scripts/                       # setup.sh, launch_gui.sh, setup.ps1 & launch_gui.ps1
│   ├── experiments/configs/           # 28 YAML experiment configs (8 mini + 20 OAEI)
│   └── tests/                         # 11 test modules (38 tests total, offline + live Ollama integration)
├── 2_Dataset/                         # Normalized benchmarks & ground-text dictionaries
│   ├── OAEI/                          # 7 benchmark directories (deterministic_bio_mini + 6 OAEI tracks)
│   └── dictionaries/                  # 14 JSONL ground-text dictionary files
├── 3_Temporal/                        # Runtime checkpoints, logs & embedding caches
│   └── gui_demo/                      # 5 checkpoint .jsonl files, 5 log .jsonl files, cache/embeddings/ (empty)
├── 4_Build/                           # 206 persisted experimental artifacts & consolidated CSV/JSON tables
│   ├── mini_benchmark/                # 48 files: 8 leakage-free mini runs × 6 artifacts each
│   ├── oaei_benchmarks/               # 120 files: 20 leakage-free OAEI runs × 6 artifacts each
│   ├── gui_demo/                      # 30 files: 5 live GUI runs × 6 artifacts each
│   └── analysis/                      # 8 consolidated cross-run files (6 CSVs + 2 JSONs)
└── 5_Documentation/
    └── DOCUMENTATION.md               # Authoritative technical & ACL reference manual (161 lines)
```

> **Runtime Note on `3_Temporal/cache/embeddings/`:** As of `2026-11-30`, the shared root `3_Temporal/cache/embeddings/` directory and cached `.npy` embedding files referenced in prior benchmark runs are not present on disk (`3_Temporal/gui_demo/cache/embeddings/` exists as an empty directory). `CachedEmbeddingModel` (`1_Source/adapters/embeddings/cache.py`) recreates `3_Temporal/cache/embeddings/` automatically on the next pipeline or GUI run (incurring a one-time cold-start SciBERT or Nomic encode).

---

## 5. System Architecture & End-to-End Execution Pipeline

Execution flows through `LocalKromaPipeline.execute()` in `1_Source/application/local_pipeline.py` in **11 numbered stages**:

```mermaid
flowchart TD
    S1["1. Verify <=4B Ollama LLM(s) & Instantiate Cached Embedder<br/>(metadata.py, provider.py, cache.py)"] --> S2["2. Load Alignment CSV & Optional Taxonomy Edges<br/>(core/loader.py, _load_taxonomy_edges)"]
    S2 --> S3["3. Build Reference Set & Disjoint Stratified Partitions<br/>(data_splits.py: Train/Demo | Cal | Blind Test)"]
    S3 --> S4["4. Graph Init, DAG Node Ranks & Initial Offline Refinement<br/>(core/refinement.py)"]
    S4 --> S5["5. Load JSONL Dictionaries & Build Label-Free 2-Hop Contexts<br/>(agents/retrieval.py)"]
    S5 --> S6["6. Encode Grounded Text (768-d) + Node2Vec (128-d) -> 896-d Vectors<br/>(core/providers.py, core/embeddings.py, node2vec_py313.py)"]
    S6 --> S7["7. Top-K Cosine Candidate Pruning & Full-Reference CandRec@K<br/>(core/vector_store.py, evaluator.py)"]
    S7 --> S8["8. Optional Out-of-Sample Calibration on Disjoint Cal Split<br/>(calibration.py: tau* in 5.0..9.5)"]
    S8 --> S9["9. Unlabeled Test Inference + Checkpoint Resume + Online/Periodic Offline Refinement<br/>(agents/matcher.py, parser.py, experiment_manager.py)"]
    S9 --> S10["10. Final Label-Free Offline Refinement Pass<br/>(core/refinement.py)"]
    S10 --> S11["11. Blind Evaluation (GT Accessed Only Here) & Immutable Artifacts<br/>(evaluator.py -> 4_Build/)"]
```

### Stage-by-Stage Execution Behavior

1. **Stage 1 — Model & Embedder Initialization:** Validates every Ollama chat model (`llm` plus any `debate_agents`) via `fetch_ollama_model_metadata()` + `verify_model_parameter_limit(..., max_parameters=4_000_000_000, require_known=True)` and initializes `CachedEmbeddingModel` over `HuggingFaceEmbeddingProvider` (`allenai/scibert_scivocab_uncased`) or `OllamaEmbeddingProvider` (`nomic-embed-text:latest`).
2. **Stage 2 — Ontology & Alignment Ingestion:** Reads pair rows via `CsvAlignmentLoader` (`source`, `source_uri`, `target`, `target_uri`, `Relation`) and directed `subClassOf` edges from `source_ontology.csv` / `target_ontology.csv` if present.
3. **Stage 3 — Leakage-Free Partitioning:** Calls `create_stratified_partitions()` deterministically with `seed` (`42`), validating mutual exclusion (`DataLeakageError`) across train/demo, calibration, and test splits, and optionally loads disjoint external demonstrations (`load_external_demonstrations()`).
4. **Stage 4 — Graph & Rank Setup:** Merges source/target taxonomies, computes longest-path DAG ranks via `compute_node_ranks()`, and runs initial `offline_refine()` when `enable_refinement=True`.
5. **Stage 5 — Label-Free 2-Hop Context Construction:** Loads JSONL dictionaries (`load_extended_dictionary()`), builds bidirectional parent/child maps (`build_bidirectional_adjacency()`), and builds `ConceptContext` objects containing 1-hop/2-hop neighbors (`parents`, `children`, `grandparents`, `grandchildren`, `siblings`), synonyms, and definitions — strictly without ground-truth alignment labels.
6. **Stage 6 — Dual Text + Structural Embeddings:** Encodes `ConceptContext.ground_set_text()` (or bare labels/codes when `enable_knowledge_retrieval=False`), trains `Node2Vec` (`node2vec_py313.py`) independently on source and target taxonomies (`build_graph()` adds edges without isolated vertices so flat 0-edge graphs return deterministic zero vectors), and concatenates (`concat`) or blends (`weighted_sum`) vectors into joint representations (`896-d` by default).
7. **Stage 7 — Candidate Generation & Pruning:** Indexes target ontology vectors in `VectorStore`, retrieves top-`k` targets per source entity (`k=5` for mini, `k=25` for OAEI), computes `CandidateStageMetrics` against both the full reference set and the evaluated split, and marks non-candidate test/calibration pairs as pruned before LLM inference.
8. **Stage 8 — Held-Out Threshold Calibration:** When `calibration_protocol == "held_out_calibration_split"` and `cal_split` is non-empty, runs LLM inference on non-pruned calibration candidates and sweeps candidate thresholds `[5.0, 6.0, 7.0, 7.5, 8.0, 8.5, 9.0, 9.5]` descending (ties prefer the higher, more conservative threshold) to maximize calibration F1 (`tau*`).
9. **Stage 9 — Unlabeled Test Inference & Online Refinement:** Iterates strictly over unlabeled `PairRecord` test pairs, resumes any completed pairs from `3_Temporal/<subroot>/checkpoints/<exp_id>.jsonl`, records pruned pairs as `status="pruned_by_candidate_filter"` (`latency_ms=0.0`, `pred_relation=0`), evaluates surviving candidates via `evaluate_pair_single()` or `evaluate_pair_debate()` with calibrated `tau*`, applies `online_refine()` on valid decisions, runs periodic `offline_refine()` every `offline_refine_every=5` pairs, and appends expert-review records when conflicts occur.
10. **Stage 10 — Final Offline Refinement:** Executes one closing label-free `offline_refine()` pass over the equivalence partition.
11. **Stage 11 — Blind Post-Prediction Evaluation & Artifact Persistence:** Accesses ground-truth test labels exclusively here via `compute_full_evaluation()`, saves config snapshot, model metadata, split manifest, JSONL predictions, expert review CSV, and final immutable metrics JSON under `4_Build/`.

---

## 6. Detailed Module-by-Module Implementation Reference (`1_Source/`)

Total Python inventory in `1_Source/`: **50 `.py` files, 8,388 lines**.

### 6.1 `1_Source/core/` — Domain Engine (`8` files, `689` lines)

| File | Lines | Key Symbols | Responsibility |
| :--- | :---: | :--- | :--- |
| `1_Source/core/__init__.py` | 49 | Re-exported core symbols | Public surface of the clean-room core engine |
| `1_Source/core/providers.py` | 215 | `ChatProvider`, `EmbeddingProvider`, `HuggingFaceEmbeddingProvider`, `ModelArgs`, `EmbeddingArgs`, `LocalChatModel`, `LocalEmbeddingModel`, `register_chat_backend`, `register_embedding_backend`, `create_inference_model`, `create_embedding_model` | Backend registries; HF `AutoModel`/`AutoTokenizer` CLS-token embedding (`cuda` or `cpu`) |
| `1_Source/core/embeddings.py` | 89 | `build_graph`, `train_node2vec`, `get_structural_embeddings`, `combine_embeddings`, `compute_combined_embeddings` | Builds directed NetworkX graph from edges only (`build_graph` skips isolated nodes so `0`-edge graphs return deterministic zero vectors), runs `Node2Vec`, fuses via `concat` or `weighted_sum` |
| `1_Source/core/refinement.py` | 169 | `compute_node_ranks`, `merge_graphs`, `offline_refine`, `online_refine` | Kahn-style topological longest-path rank computation; rank-stratified bisimilarity quotienting (`offline_refine`) and incremental rank-conflict resolution (`online_refine`) |
| `1_Source/core/loader.py` | 51 | `CsvAlignmentLoader` | Reads CSV alignment files (`source`, `source_uri`, `target`, `target_uri`, `Relation`) |
| `1_Source/core/vector_store.py` | 38 | `VectorStore` | In-memory NumPy matrix index supporting exact cosine top-`k` similarity retrieval and text lookup |
| `1_Source/core/runtime.py` | 51 | `MetricsListener`, `timed` | Accumulates `api_calls`, `input_token`, `output_token`, and stage timing breakdowns |
| `1_Source/core/scoring.py` | 27 | `calculate_metrics` | Computes binary Precision, Recall, and F1 over aligned label sequences |

### 6.2 `1_Source/adapters/` — Local Ollama & Embeddings (`9` files, `1,077` lines)

| File | Lines | Key Symbols | Responsibility |
| :--- | :---: | :--- | :--- |
| `1_Source/adapters/__init__.py` | 1 | — | Package marker |
| `1_Source/adapters/ollama/__init__.py` | 34 | Backend registration side-effect | Registers `"ollama"` chat and embedding backends on import |
| `1_Source/adapters/ollama/metadata.py` | 195 | `DEFAULT_OLLAMA_ENDPOINT` (`http://localhost:11434`), `DEFAULT_MAX_PARAMETERS` (`4_000_000_000`), `OllamaConnectionError`, `ModelParameterLimitError`, `OllamaModelMetadata`, `parse_parameter_count_label`, `check_ollama_health`, `fetch_ollama_model_metadata`, `verify_model_parameter_limit`, `list_verified_local_models` | Health check (`GET /api/tags`), metadata inspection (`POST /api/show`), strict `<= 4B` ceiling verification (`require_known=True`) |
| `1_Source/adapters/ollama/provider.py` | 195 | `OllamaChatProvider` | Local `POST /api/chat` client with transient retry backoff, `num_ctx`, `num_predict`, `format="json"` toggle, `think` toggle, `seed`, and token usage extraction |
| `1_Source/adapters/ollama/parser.py` | 279 | `ParsedDecision`, `strip_thinking_blocks`, `extract_json_candidates`, `parse_structured_response` | Strips `<think>...</think>` blocks, extracts brace-balanced JSON objects or `<answer>`/`<confidence>` XML tags, normalizes `YES`/`NO` and `[0, 10]` scores; never maps invalid output to positive |
| `1_Source/adapters/embeddings/__init__.py` | 13 | Package exports | Exports `CachedEmbeddingModel`, `Node2Vec`, `OllamaEmbeddingProvider` |
| `1_Source/adapters/embeddings/node2vec_py313.py` | 231 | `Node2Vec`, `_SkipGramNS`, `_Node2VecModel`, `_KeyedVectors` | Pure-PyTorch Python 3.13 replacement for `node2vec`/`gensim`: second-order `p, q` biased walks + PyTorch Skip-Gram with negative sampling exposing `.wv[str(node)]` and `.vector_size` |
| `1_Source/adapters/embeddings/ollama_embeddings.py` | 49 | `OllamaEmbeddingProvider` | Calls Ollama `POST /api/embed` in chunks (`batch_size=32`, `truncate=True`) |
| `1_Source/adapters/embeddings/cache.py` | 80 | `CachedEmbeddingModel`, `_slugify` | Persists `<model>.npy` float32 embedding matrices and `<model>.index.json` key maps under `cache_dir` |

### 6.3 `1_Source/agents/` — Retrieval, Prompts & Matchers (`4` files, `730` lines)

| File | Lines | Key Symbols | Responsibility |
| :--- | :---: | :--- | :--- |
| `1_Source/agents/__init__.py` | 1 | — | Package marker |
| `1_Source/agents/retrieval.py` | 191 | `ConceptContext`, `load_extended_dictionary`, `build_bidirectional_adjacency`, `sample_two_hop_neighborhood`, `enrich_concept_context` | Loads JSONL dictionaries and samples up to 5 nodes per 1-hop/2-hop bucket (`parents`, `children`, `grandparents`, `grandchildren`, `siblings`) plus up to 8 deduplicated lexical items |
| `1_Source/agents/prompts.py` | 139 | `JSON_OUTPUT_INSTRUCTIONS`, `XML_OUTPUT_INSTRUCTIONS`, `format_demonstrations_block`, `build_local_matching_prompt`, `build_local_debate_round_prompt` | Supports `standard` (full KROMA section structure) and `concise_structured` prompt variants, optional demonstration block, RAG hints, and JSON/XML schema formatting |
| `1_Source/agents/matcher.py` | 399 | `VALID_TIE_POLICIES`, `MatchDecision`, `apply_confidence_gate`, `resolve_debate_votes`, `evaluate_pair_single`, `evaluate_pair_debate` | Enforces threshold `τ`, executes single-agent or multi-round debate inference (`debate_rounds`, `debate_dropout`), and resolves debate ties deterministically (`"abstain"`, `"reject"`, `"confidence_weighted"`) |

### 6.4 `1_Source/application/` — Pipeline, CLI, Config, Splits & Converter (`7` files, `2,218` lines)

| File | Lines | Key Symbols | Responsibility |
| :--- | :---: | :--- | :--- |
| `1_Source/application/__init__.py` | 1 | — | Package marker |
| `1_Source/application/config.py` | 136 | `LLMConfig`, `EmbeddingConfig`, `DatasetConfig`, `ExperimentConfig`, `load_experiment_config` | Typed YAML/JSON config dataclasses and loader |
| `1_Source/application/data_splits.py` | 209 | `DataLeakageError`, `PairRecord`, `LabeledPair`, `DataPartitionManifest`, `validate_partition_isolation`, `create_stratified_partitions`, `load_external_demonstrations` | Strict unlabeled/labeled boundary types and deterministic stratified train/cal/test splitting with SHA-256 manifest hashing |
| `1_Source/application/experiment_manager.py` | 275 | `ExperimentAlreadyExistsError`, `ExperimentImmutableError`, `ExperimentManager`, `compute_source_tree_sha256`, `compute_prompt_sha256`, `collect_runtime_environment` | Artifact directory setup, immutability guards, `.parent.mkdir(parents=True, exist_ok=True)` write resilience, `FileHandler(..., delay=True)` + `.close()` Windows lock prevention, checkpoint append/load, expert review CSV writer, and JSON provenance snapshots |
| `1_Source/application/local_pipeline.py` | 842 | `LocalKromaPipeline`, `_load_taxonomy_edges`, `_file_sha256`, `_cosine`, `_graph_summary`, `_refined_equivalence_context` | Orchestrates all 11 leakage-free pipeline stages; `execute()` wraps `_execute_impl()` in `try ... finally:` to release `tracemalloc` and `ExperimentManager` log handles |
| `1_Source/application/cli.py` | 135 | `build_cli_parser`, `main` | CLI entrypoint (`python -m 1_Source.application.cli`) with `check-ollama`, `list-models`, `run`, `run-ablations`, and `compare` subcommands |
| `1_Source/application/oaei_converter.py` | 620 | `ParsedOntology`, `parse_owl_ontology`, `parse_alignment_rdf`, `parse_bioml_tsv`, `parse_bioml_cands_tsv`, `build_kroma_track_dataset` | Converts OAEI OWL/RDF/Bio-ML TSV inputs (with blank-node `genid` dereferencing, 2-hop ontology scoping, lexical hard-negative selection, SHA-256 manifests) into normalized CSV + JSONL dictionaries |

### 6.5 `1_Source/evaluation/` — Calibration, Metrics, Analysis & Verification (`6` files, `1,351` lines)

| File | Lines | Key Symbols | Responsibility |
| :--- | :---: | :--- | :--- |
| `1_Source/evaluation/__init__.py` | 1 | — | Package marker |
| `1_Source/evaluation/calibration.py` | 122 | `CalibrationResult`, `calibrate_confidence_threshold` | Sweeps `[5.0, 6.0, 7.0, 7.5, 8.0, 8.5, 9.0, 9.5]` descending on `cal_split` only; enforces zero overlap with train/test via `DataLeakageError`; warns when `N < 30` |
| `1_Source/evaluation/evaluator.py` | 367 | `CandidateStageMetrics`, `MatchingEvaluationReport`, `compute_candidate_generation_metrics`, `get_peak_memory_mb`, `_get_windows_peak_rss_mb`, `compute_precision_recall_curve_and_ap`, `compute_full_evaluation` | Computes full-denominator P/R/F1, Raw P/R/F1, step-interpolated AP, PR curve, confusion counts, cross-platform peak memory (MB) via POSIX `resource` or Win32 `ctypes` `GetProcessMemoryInfo`, token totals, and clean LLM-only per-request/per-pair latency excluding pruned rows |
| `1_Source/evaluation/comparison.py` | 200 | `IncomparableExperimentsError`, `check_experiment_comparability`, `load_local_metrics`, `generate_comparison_outputs` | Guards manifest/denominator/protocol comparability and generates cross-run CSV/JSON/Markdown reports |
| `1_Source/evaluation/benchmark_analysis.py` | 487 | `generate_benchmark_analysis` | Produces `per_track_comparison.csv`, `aggregate_summary.csv`, `ablation_deltas.csv`, `model_comparison.csv`, `runtime_efficiency.csv`, `threshold_sensitivity.csv`, `full_comparison.json`, `pr_curve_data.json` with 1,000-resample bootstrap 95% F1 CIs and published KROMA (`Llama-3.3-70B` / `Qwen2.5-1.5B`) reference baselines |
| `1_Source/evaluation/independent_verifier.py` | 174 | `verify_experiment_run`, `verify_directory` | Independently audits partition disjointness, zero ground-truth leakage inside JSONL prediction rows, Precision/Recall/F1, Raw F1, `CandRec@K`, latency, and token totals from raw artifacts |

### 6.6 `1_Source/gui/` & `1_Source/scripts/` — Web Interface (`3` Python files, `933` lines; `4` Platform Scripts)

| File | Lines | Purpose |
| :--- | :---: | :--- |
| `1_Source/gui/__init__.py` | 5 | Exports `GuiController`, `create_gui_server`, `discover_datasets` |
| `1_Source/gui/__main__.py` | 6 | Module entrypoint (`python -m 1_Source.gui`) |
| `1_Source/gui/app.py` | 922 | Zero-dependency stdlib `ThreadingHTTPServer` web interface (`GuiController`, `format_decision_label`, `discover_datasets`, `create_gui_server`, `main`) with cross-platform `/api/open-output` (`open` / `os.startfile` / `xdg-open`) |
| `1_Source/scripts/setup.sh` | 47 | Creates Python `3.13` `.venv` (`uv` or `pip` fallback) and installs `requirements.txt` on macOS, Linux, and Windows Git Bash |
| `1_Source/scripts/launch_gui.sh` | 14 | Launches `.venv/bin/python` (or `.venv/Scripts/python.exe` on Git Bash) `-m 1_Source.gui "$@"` on `127.0.0.1:8765` |
| `1_Source/scripts/setup.ps1` | 43 | Windows PowerShell installer (`uv` or `py -3.13` / `python` `venv` + `pip`) |
| `1_Source/scripts/launch_gui.ps1` | 12 | Windows PowerShell launcher running `.\.venv\Scripts\python.exe -m 1_Source.gui @args` |

#### Web GUI Behavior & Endpoints (`1_Source/gui/app.py`)
- **HTTP Routes:** `GET /` (single-page HTML/CSS/JS app), `GET /api/state` (Ollama health, verified `<=4B` models, auto-discovered `2_Dataset/OAEI` datasets, job status), `GET /api/status`, `GET /api/export/<exp_id>.csv`, `POST /api/run`, `POST /api/open-output`.
- **UI Panels (Sections A–E):**
  - **A. Local Ollama Model Configuration:** Live health status, Refresh button, model `<select>`, verified parameter count readout, warning box when Ollama is down or models exceed `4B`.
  - **B. Ontology Benchmark Selection:** Dataset `<select>` (`340px` min-width readable controls), Source -> Target ontology summary, pair breakdown.
  - **C. Matching Configuration:** Knowledge Retrieval checkbox, Ontology Refinement checkbox, Confidence Threshold (`0–10`, step `0.5`, default `8.0`) with live `Active threshold: τ = ...` badge, dynamic Calibration Protocol description clearly distinguishing calibration pairs, retrieved candidates, and candidate-pruned pairs (never misstating that `fixed_reference` evaluates all pairs when top-`k` pruning excludes pairs).
  - **D. Execution & Progress:** Async background thread executing `LocalKromaPipeline` writing under `3_Temporal/gui_demo/` and `4_Build/gui_demo/`.
  - **E. Matching Results & Evaluation:** Summary table displaying Experiment ID, Execution Time, `Threshold (τ) & Protocol`, `Candidate Recall@K`, `Pair Pipeline Counts`, `LLM Decision Breakdown`, `Precision / Recall / F1`, `Average Precision (AP)`, and Predictions Artifact path; CSV download (`source, source_label, target, target_label, pred_relation, confidence, status, decision, similarity, reason`) and macOS `open` folder button.
- **Unambiguous Decision Labels (`format_decision_label` + JS `formatDecision`):**
  - `accepted` -> `MATCH`
  - `rejected` -> `NO MATCH`
  - `uncertain` -> `UNCERTAIN — REQUIRES REVIEW`
  - `pruned_by_candidate_filter` -> `PRUNED (NOT EVALUATED)`
- **Pair Table & Explanations:** `table-layout: fixed` (`1180px` container), category filter bar (`Evaluated`, `Accepted`, `Uncertain`, `Rejected`, `Candidate-Pruned`, `All` up to `250` rows), full wrapped inline text (`<= 140` chars) and expandable `<details class="reason-details">` blocks (`> 140` chars) with zero 140-char truncation.

---

## 7. Experiment Modes & Configuration Matrix (`1_Source/experiments/configs/`)

### Core `ExperimentConfig` Defaults (`1_Source/application/config.py`)

- `LLMConfig`: `provider="ollama"`, `endpoint="http://localhost:11434"`, `model="qwen2.5:3b"`, `temperature=0.0`, `num_ctx=8192`, `timeout=180`, `max_retries=3`, `max_output_tokens=512`, `max_parameters=4_000_000_000`, `format_json=True`, `think=False`, `seed=42`.
- `EmbeddingConfig`: `provider="huggingface"`, `model="allenai/scibert_scivocab_uncased"`, `cache_dir="3_Temporal/cache/embeddings"`, `combine_method="concat"`, `alpha=0.5`, `node2vec_dimensions=128`, `node2vec_walk_length=30` (overridden to `20` in benchmark YAMLs), `node2vec_num_walks=200` (`40` in YAMLs), `node2vec_p=1.0`, `node2vec_q=1.0`, `node2vec_workers=1`.
- `DatasetConfig`: default `deterministic_bio_mini` (`top_k=5`, `filter_candidates_by_topk=True`, `sample_sz=1000`); OAEI YAMLs set `top_k=25`.
- `ExperimentConfig`: `confidence_threshold=8.5`, `offline_refine_every=5`, `calibration_protocol="fixed_reference"` (`"held_out_calibration_split"` with `0.0 / 0.2 / 0.8` split on OAEI), `debate_tie_policy="abstain"`, `seed=42`.

### Experiment Mode Taxonomy & All `28` Pinned YAML Configs

| Mode Code | Meaning | Retrieval | Refinement | Prompt | Embedder | LLM(s) |
| :--- | :--- | :---: | :---: | :--- | :--- | :--- |
| **`B`** (`B_local_kroma_v2` / `B_local_kroma_oaei`) | Full local KROMA pipeline | True | True | `standard` | `SciBERT` + `Node2Vec` | `qwen2.5:3b` (or `deepseek-r1:1.5b`) |
| **`C`** (`C_local_no_retrieval_v2` / `C_no_retrieval_oaei`) | Ablation without retrieval | False | True | `standard` | `SciBERT` + `Node2Vec` | `qwen2.5:3b` |
| **`D`** (`D_local_no_refinement_v2` / `D_no_refinement_oaei`) | Ablation without refinement | True | False | `standard` | `SciBERT` + `Node2Vec` | `qwen2.5:3b` |
| **`E`** (`E_local_no_ret_no_ref_v2` / `E_no_ret_no_ref_oaei`) | Ablation without retrieval or refinement | False | False | `standard` | `SciBERT` + `Node2Vec` | `qwen2.5:3b` |
| **`F`** (`F_local_alt_prompt_v2` / `F_alt_prompt_oaei`) | Alternate concise prompt variant | True | True | `concise_structured` | `SciBERT` + `Node2Vec` | `qwen2.5:3b` |
| **`G`** (`G_local_alt_embed_v2` / `G_alt_embed_nomic_oaei`) | Alternate local Ollama embedding model | True | True | `standard` | `nomic-embed-text:latest` + `Node2Vec` | `qwen2.5:3b` |
| **`H`** (`H_local_debate_v2`) | 2-Agent, 2-Round multi-agent debate | True | True | `standard` | `SciBERT` + `Node2Vec` | `qwen2.5:3b` + `deepseek-r1:1.5b` |

- **`deterministic_bio_mini/` (`8` configs, `top_k=5`, `fixed_reference` on `30` pairs):**
  - `01_mode_B_local_kroma_v2_qwen25_3b.yaml`
  - `02_mode_C_no_retrieval_v2_qwen25_3b.yaml`
  - `03_mode_D_no_refinement_v2_qwen25_3b.yaml`
  - `04_mode_E_no_ret_no_ref_v2_qwen25_3b.yaml`
  - `05_mode_F_alt_prompt_v2_qwen25_3b.yaml`
  - `06_mode_G_alt_embed_nomic_v2_qwen25_3b.yaml`
  - `07_mode_B_local_kroma_v2_deepseek_1_5b.yaml`
  - `08_mode_H_debate_v2_2A_2R.yaml`
- **`oaei_benchmarks/batch1_baseline/` (`6` configs, Mode `B`, `top_k=25`, `cal=50` / `test=200`):**
  - `01_mouse_human_B_qwen25_3b.yaml`, `02_ncit_doid_B_qwen25_3b.yaml`, `03_envo_sweet_B_qwen25_3b.yaml`, `04_mi_matonto_B_qwen25_3b.yaml`, `05_yago_wikidata_B_qwen25_3b.yaml`, `06_nell_dbpedia_B_qwen25_3b.yaml`
- **`oaei_benchmarks/batch2_ablations/` (`9` configs: Modes `C`, `D`, `E` across `mouse_human`, `mi_matonto`, `yago_wikidata`):**
  - `01_mouse_human_C_no_ret.yaml`, `02_mouse_human_D_no_ref.yaml`, `03_mouse_human_E_neither.yaml`
  - `04_mi_matonto_C_no_ret.yaml`, `05_mi_matonto_D_no_ref.yaml`, `06_mi_matonto_E_neither.yaml`
  - `07_yago_wikidata_C_no_ret.yaml`, `08_yago_wikidata_D_no_ref.yaml`, `09_yago_wikidata_E_neither.yaml`
- **`oaei_benchmarks/batch3_variants/` (`5` configs):**
  - `01_mouse_human_G_nomic.yaml`, `02_mi_matonto_G_nomic.yaml` (`nomic-embed-text:latest`)
  - `03_mouse_human_F_prompt.yaml`, `04_mi_matonto_F_prompt.yaml` (`concise_structured` prompt)
  - `05_mi_matonto_B_deepseek_1_5b.yaml` (`deepseek-r1:1.5b`)

---

## 8. Datasets, Normalization & Provenance (`2_Dataset/`)

All tracks reside normalized as CSV ontologies/alignments (`2_Dataset/OAEI/<track>/`) paired with JSONL ground-text dictionaries (`2_Dataset/dictionaries/`). OAEI tracks follow deterministic stratified sampling (`seed=42`, `50` positives + `200` hard negatives = `250` pairs split into `50` calibration + `200` blind test). Larger ontologies (`mouse_human`, `ncit_doid`, `envo_sweet`) apply 2-hop neighborhood scoping around the 250-pair benchmark; smaller tracks (`mi_matonto`, `yago_wikidata`, `nell_dbpedia`) export full ontologies.

| Track | OAEI Suite & Domain | Full Classes (Src / Tgt) | Exported Classes (Src / Tgt) | Exported Edges (Src / Tgt) | Scoping Mode & Ref Format | Ref Equiv | Benchmark Split & Upstream Source / Notes |
| :--- | :--- | :---: | :---: | :---: | :--- | :---: | :--- |
| **`deterministic_bio_mini`** | Synthetic Biomedical Micro-Graph | `21 / 21` | `21 / 21` | `20 / 20` | `full_ontology` / CSV | `10` | `30` pairs (`10` pos / `20` neg); `bio_src_dict.jsonl` & `bio_tgt_dict.jsonl` |
| **`mouse_human`** | OAEI 2025 Anatomy (`Mouse–Human`) | `2,744 / 3,304` | `1,638 / 1,835` | `1,650 / 2,126` | `two_hop` / `rdf` | `1,516` | `250` (`50` cal / `200` test); `oaei.ontologymatching.org/2025/anatomy/anatomy-dataset.zip`; genid blank nodes dereferenced via `rdfs:label` |
| **`ncit_doid`** | OAEI Bio-ML 2024 Neoplasms (`NCIT–DOID`) | `15,762 / 8,465` | `1,001 / 2,908` | `1,290 / 3,278` | `two_hop` / `bioml_tsv` | `4,686` | `250` drawn strictly from `refs_equiv/test.tsv` & `test.cands.tsv`; `zenodo.org/api/records/13119437/files/ncit-doid.zip/content` (`DOI: 10.5281/zenodo.13119437`) |
| **`envo_sweet`** | OAEI Biodiv 2023 (`ENVO–SWEET`) | `6,566 / 4,526` | `881 / 1,836` | `942 / 2,230` | `two_hop` / `rdf` | `804` | `250`; MELT TDRS `envo-sweet` suite (`805` raw cells -> `804` unique after `1` duplicate removed) |
| **`mi_matonto`** | OAEI MSE (`MI–MatOnto` `secondTestCase`) | `545 / 847` | `545 / 847` | `561 / 853` | `full_ontology` / `rdf` | `302` | `250`; `github.com/EngyNasr/MSE-Benchmark` (`MaterialInformation.owl` vs. `MatOnto.owl`) |
| **`yago_wikidata`** | OAEI CommonKG (`yago-wikidata-v1-small`) | `304 / 304` | `304 / 304` | `0 / 0` | `full_ontology` / `rdf` | `304` | `250`; MELT TDRS `yago-wikidata-v1-small` (RDF/XML despite `.nt` suffix; flat schema with `0` `subClassOf` edges) |
| **`nell_dbpedia`** | OAEI CommonKG (`nell-dbpedia-v1` + `SmallTestCase`) | `134 / 137` | `134 / 137` | `0 / 0` | `full_ontology` / `rdf` | `129` | `250`; MELT reference + `OmaimaFallatah/KnowledgeGraphsDataSet` `SmallTestCase`; `0` `subClassOf` edges; `1` upstream target URI typo (`AutomobileEngine` vs. `AutombileEngine`) |

---

## 9. Runtime Environment, Dependencies & Operational Workflows

### Environment & Dependencies (`pyproject.toml`, `requirements.txt`)

- **Python:** `>=3.13,<3.14` in `pyproject.toml`, running in `.venv/` on Python **3.13.16** across macOS, Linux, and Windows 11 (`uv` or `venv` + `pip`).
- **Pinned Dependencies (`requirements.txt`):** `networkx==3.7`, `nltk==3.10.4`, `numpy==2.5.5`, `pytest==9.2.0`, `python-dotenv==1.2.4`, `PyYAML==6.0.4`, `rdflib==7.6.0`, `requests==2.34.2`, `scikit-learn==1.9.1`, `scipy==1.18.1`, `torch==2.15.0`, `transformers==5.24.1`.
- **Verified Local Ollama Models (`<= 4B`):**
  - `qwen2.5:3b` (`3,085,938,688` parameters, `Q4_K_M`) — primary chat & classification model.
  - `phi4-mini:latest` (`3,836,021,856` parameters, `Q4_K_M`) — verified eligible `<=4B` chat model on Windows 11.
  - `deepseek-r1:1.5b` (`1,777,088,000` parameters, `Q4_K_M`) — optional reasoning model (also used as agent 2 in Mode `H` debate).
  - `nomic-embed-text:latest` (`136,727,040` parameters, `768-d`) — optional local text embedder (Mode `G`).

### Standard Operational Commands

**macOS / Linux / Git Bash (`bash`):**

```bash
# Setup environment (uv or pip fallback)
./1_Source/scripts/setup.sh
source .venv/bin/activate

# Start Ollama and verify <=4B models
ollama serve &
ollama pull qwen2.5:3b
.venv/bin/python -m 1_Source.application.cli check-ollama
.venv/bin/python -m 1_Source.application.cli list-models

# Run full offline + live Ollama test suite (38 tests)
.venv/bin/pytest 1_Source/tests/ -v

# Run a single experiment (use --temporal-root / --build-root to avoid writing into 4_Build/ reference outputs)
.venv/bin/python -m 1_Source.application.cli run \
  --config 1_Source/experiments/configs/deterministic_bio_mini/01_mode_B_local_kroma_v2_qwen25_3b.yaml

# Run directory of ablation configs + generate comparison reports
.venv/bin/python -m 1_Source.application.cli run-ablations \
  --configs-dir 1_Source/experiments/configs/deterministic_bio_mini

# Launch live Web GUI at http://127.0.0.1:8765/
./1_Source/scripts/launch_gui.sh

# Independently verify saved runs without re-running LLMs
.venv/bin/python -c 'from importlib import import_module; v = import_module("1_Source.evaluation.independent_verifier"); print("OAEI:", len([r for r in v.verify_directory("4_Build/oaei_benchmarks/metrics") if r["verified"]]), "/ 20"); print("Mini:", len([r for r in v.verify_directory("4_Build/mini_benchmark/metrics") if r["verified"]]), "/ 8")'
```

**Windows 11 (`PowerShell`):**

```powershell
.\1_Source\scripts\setup.ps1
.\.venv\Scripts\Activate.ps1
ollama pull qwen2.5:3b
.\.venv\Scripts\python.exe -m 1_Source.application.cli check-ollama
.\.venv\Scripts\python.exe -m 1_Source.application.cli list-models
.\.venv\Scripts\python.exe -m pytest 1_Source/tests/ -v
.\.venv\Scripts\python.exe -m 1_Source.application.cli run --config 1_Source/experiments/configs/deterministic_bio_mini/01_mode_B_local_kroma_v2_qwen25_3b.yaml
.\1_Source\scripts\launch_gui.ps1
```

---

## 10. Verified Experimental Results, Ablations & Runtime Efficiency (`4_Build/`)

`4_Build/analysis/` stores consolidated metrics across **`20` OAEI benchmark runs**, **`8` leakage-free `deterministic_bio_mini` runs** + `1` held-out calibration check, **`5` live GUI demo runs** (`4_Build/gui_demo/`), plus **`9` historical diagnostic rows** (`historical_invalid_diagnostic`) preserved solely in `per_track_comparison.csv` for methodological transparency.

### 10.1 Six-Track OAEI Baseline Results (`qwen2.5:3b`, `SciBERT + Node2Vec`, `top_k=25`, `200` Blind Test Pairs / Track)

| Track | Held-Out `τ*` | CandRec@25 (`in-split`) | Eval / Pruned | TP / FP / FN / TN | Precision | Recall | Calibrated F1 (`95% CI`) | Raw F1 | AP | Paper Llama-70B F1 (`Ret%`) | Paper Qwen-1.5B F1 (`Ret%`) | `ms/req` | Wall (`s`) | Tokens (In / Out) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`mouse_human`** | `8.0` | `0.340` (`0.425`) | `36 / 164` | `5 / 1 / 35 / 159` | `0.8333` | `0.125` | `0.2174` (`[0.050, 0.368]`) | `0.2174` | `0.4266` | `0.9494` (`22.9%`) | `0.836` (`26.0%`) | `1,895.1` | `355.0` | `17,250 / 1,813` |
| **`ncit_doid`** | `9.5` | `0.060` (`0.075`) | `7 / 193` | `0 / 0 / 40 / 160` | `0.0000` | `0.000` | `0.0000` (`[0.000, 0.000]`) | `0.0952` | `0.2700` | `0.9863` (`0.0%`) | `0.974` (`0.0%`) | `2,362.3` | `287.5` | `3,628 / 474` |
| **`envo_sweet`** | `9.5` | `0.160` (`0.200`) | `15 / 185` | `0 / 0 / 40 / 160` | `0.0000` | `0.000` | `0.0000` (`[0.000, 0.000]`) | `0.0488` | `0.3318` | `0.9200` (`0.0%`) | `0.798` (`0.0%`) | `2,109.0` | `76.8` | `7,074 / 951` |
| **`mi_matonto`** | `9.5` | `0.260` (`0.325`) | `27 / 173` | `7 / 0 / 33 / 160` | `1.0000` | `0.175` | `0.2979` (`[0.130, 0.455]`) | `0.3200` | `0.4482` | `0.6125` (`48.6%`) | `0.613` (`48.6%`) | `1,689.1` | `72.4` | `10,270 / 1,457` |
| **`yago_wikidata`** | `8.0` | `0.700` (`0.875`) | `100 / 100` | `28 / 3 / 12 / 157` | `0.9032` | `0.700` | **`0.7887`** (`[0.667, 0.886]`) | `0.7887` | `0.7573` | `0.9554` (`82.6%`) | `0.955` (`82.6%`) | `1,709.7` | `220.4` | `31,479 / 5,550` |
| **`nell_dbpedia`** | `8.0` | `0.780` (`0.975`) | `78 / 122` | `19 / 0 / 21 / 160` | `1.0000` | `0.475` | **`0.6441`** (`[0.473, 0.772]`) | `0.6441` | `0.7581` | `0.9708` (`66.3%`) | `0.950` (`67.8%`) | `2,105.8` | `207.3` | `24,812 / 4,672` |

*(All 6 baseline OAEI runs had **`0`** invalid JSON responses.)*

### 10.2 Aggregate & Domain Subset Summary (`4_Build/analysis/aggregate_summary.csv`)

| Subset | Tracks | Total TP / FP / FN | Macro P / R / F1 | Macro Raw F1 | Macro AP | Micro P / R / F1 | Paper Llama-70B Macro F1 (`Ret%`) | Paper Qwen-1.5B Macro F1 (`Ret%`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`all_6_oaei_tracks`** | `6` | `59 / 4 / 181` | `0.6228 / 0.2458 /` **`0.3247`** | `0.3524` | `0.4987` | **`0.9365`** `/ 0.2458 /` **`0.3894`** | `0.8991` (`36.11%`) | `0.8543` (`38.00%`) |
| **`biomedical_and_bio_env_3_tracks`** | `3` | `5 / 1 / 115` | `0.2778 / 0.0417 / 0.0725` | `0.1205` | `0.3428` | `0.8333 / 0.0417 / 0.0794` | `0.9519` (`7.61%`) | `0.8693` (`8.34%`) |
| **`kg_and_mse_3_tracks`** | `3` | `54 / 3 / 66` | **`0.9677`** `/ 0.4500 /` **`0.5769`** | `0.5843` | `0.6545` | **`0.9474`** `/ 0.4500 /` **`0.6102`** | `0.8462` (`68.17%`) | `0.8393` (`68.73%`) |

### 10.3 OAEI Ablations & Model/Embedding Variants (`per_track_comparison.csv`, `ablation_deltas.csv`)

| Track | Variant / Mode | `τ*` | CandRec@25 | P / R / F1 | `ΔF1` vs. Baseline | Raw F1 | AP | `ms/req` | Notes |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **`mouse_human`** | `C` (`no_retrieval`) | `9.5` | `0.040` | `0.000 / 0.000 / 0.000` | **`-0.2174`** | `0.000` | `0.2896` | `1,892.9` | Only `2` eval pairs; `CandRec` collapses `0.34 -> 0.04` |
| **`mouse_human`** | `D` (`no_refinement`) | `8.0` | `0.340` | `0.833 / 0.125 / 0.2174` | `0.0000` | `0.217` | `0.4311` | `2,250.7` | Zero refinement effect (`ΔF1 = 0.000`) |
| **`mouse_human`** | `E` (`no_ret_no_ref`) | `9.5` | `0.040` | `0.000 / 0.000 / 0.000` | `-0.2174` | `0.000` | `0.2896` | `1,058.3` | Identical drop to `C` |
| **`mouse_human`** | `F` (`concise_structured`) | `9.5` | `0.340` | `1.000 / 0.075 / 0.1395` | `-0.0779` | `0.140` | `0.4092` | `4,038.8` | Higher `τ*` trims recall `5/40 -> 3/40` |
| **`mouse_human`** | `G` (`nomic-embed-text`) | `9.5` | `0.040` | `0.000 / 0.000 / 0.000` | `-0.2174` | `0.095` | `0.2553` | `4,122.2` | Weak anatomy recall (`7` eval pairs) |
| **`mi_matonto`** | `C` (`no_retrieval`) | `8.0` | `0.300` | `1.000 / 0.075 / 0.1395` | **`-0.1583`** | `0.140` | `0.4333` | `1,684.8` | Without dictionary synonyms, recall halves (`7/40 -> 3/40`) |
| **`mi_matonto`** | `D` (`no_refinement`) | `9.5` | `0.260` | `1.000 / 0.175 / 0.2979` | `0.0000` | `0.320` | `0.4482` | `1,418.6` | Identical F1/AP |
| **`mi_matonto`** | `E` (`no_ret_no_ref`) | `8.0` | `0.300` | `1.000 / 0.075 / 0.1395` | `-0.1583` | `0.140` | `0.4333` | `1,287.0` | Mirrors `C` |
| **`mi_matonto`** | `F` (`concise_structured`) | `9.5` | `0.260` | `0.857 / 0.150 / 0.2553` | `-0.0426` | `0.255` | `0.4036` | `3,425.1` | Slight drop (`6 TP / 1 FP`) |
| **`mi_matonto`** | `G` (`nomic-embed-text`) | `9.5` | **`0.500`** | `1.000 / 0.175 / 0.2979` | `0.0000` | **`0.360`** | **`0.6962`** | `3,538.6` | Nearly doubles `CandRec` (`0.26 -> 0.50`) and AP (`0.448 -> 0.696`) |
| **`mi_matonto`** | `B` (`deepseek-r1:1.5b`) | `9.5` | `0.260` | `1.000 / 0.025 / 0.0488` | `-0.2491` | `0.140` | `0.3198` | **`15,252.4`** | **`10/27` (`37.0%`) invalid JSON** due to long `<think>` traces (`16,284` output tokens) |
| **`yago_wikidata`** | `C`, `D`, `E` | `8.0` | `0.700` | `0.903 / 0.700 / 0.7887` | `0.0000` | `0.789` | `0.7615` | `2,731–2,957` | Flat 0-edge KG without dictionaries leaves `C/D/E` metrics unchanged |

### 10.4 `deterministic_bio_mini` & Live `gui_demo` Summary (`30` pairs, `top_k=5`)

- **CLI Ablation Suite (`4_Build/mini_benchmark/`, `τ = 8.5`, `fixed_reference`):**
  - Modes `B`, `D`, `G`, `H` (`qwen2.5:3b`): `CandRec@5 = 1.000`, `23` evaluated / `7` pruned, `Raw F1 = 0.5714`, `AP = 0.680–0.772`; strict `τ = 8.5` threshold filtered all `conf = 8.0` positives into `uncertain` (`Calibrated F1 = 0.000`).
  - Modes `C` and `E` (`no retrieval`): `CandRec@5` dropped `1.0 -> 0.3` (`9` evaluated / `21` pruned), `Raw F1 = 0.000`, `AP = 0.485`.
  - Mode `F` (`concise_structured`): `TP = 2, FP = 0`, `F1 = 0.3333`, **`AP = 0.9354`**.
  - `deepseek-r1:1.5b`: `5/23` invalid responses, `8,311.6 ms/req`, `14,390` output tokens.
  - Held-out calibration check (`train=0, cal=0.4, test=0.6`, `18` test pairs): selected `τ* = 8.0`, achieving `P = 0.667, R = 0.333, F1 = 0.4444, AP = 0.8135`.
- **Saved Live GUI Demo Runs (`4_Build/gui_demo/metrics/`, `5` runs):**
  - `20261129T163625Z_B_gui_live_demo_deterministic_bio_mini_qwen2.5_3b_ac628534` (`τ = 8.0`): `23` evaluated (`5` `MATCH` / `accepted`, `18` `UNCERTAIN — REQUIRES REVIEW` / `uncertain`, `0` `NO MATCH`) + `7` pruned negatives -> **`TP=5, FP=0, FN=5, TN=20`, `P=1.000, R=0.500, F1=0.6667, AP=0.8298, CandRec@5=1.000`**.
  - `20261129T124752Z_B_gui_live_demo_yago_wikidata_qwen2.5_3b_c436301f` (`τ* = 8.0`): `P=0.9032, R=0.700, F1=0.7887, AP=0.7573` (`100` evaluated).
  - `20261129T155039Z_B_gui_live_demo_envo_sweet_qwen2.5_3b_89a52c47` (`τ* = 9.5`): `P=0.000, R=0.000, F1=0.000, AP=0.3318` (`15` evaluated).
  - `20261129T155335Z_B_gui_live_demo_mouse_human_qwen2.5_3b_912c8515` & `20261129T165613Z_...` (`τ* = 8.0`): `P=0.8333, R=0.125, F1=0.2174, AP=0.4266` (`36` evaluated).

### 10.5 Stage-Level Runtime & Memory (`4_Build/analysis/runtime_efficiency.csv`)

- **Peak Memory (`macOS` RSS):** `~813–881 MB` on `deterministic_bio_mini`; up to `12,406.7 MB` (`~12.1 GB`) during cold `SciBERT` + `Node2Vec` runs across large OAEI graphs (`mouse_human`, `ncit_doid`, `envo_sweet`) and `~567 MB` for Nomic runs (when cached).
- **Stage Breakdown (OAEI Baseline `qwen2.5:3b`):** Embedding + `Node2Vec` dominates cold start on large hierarchies (`254.0 s` on `mouse_human`, `261.1 s` on `ncit_doid`, `0.24–0.31 s` on flat KGs); candidate retrieval (`0.006–1.10 s`) and refinement (`0.04–7.46 s`) are lightweight; LLM inference scales linearly with surviving candidates (`16.5 s` on `7` pairs for `ncit_doid` up to `171.0 s` on `100` pairs for `yago_wikidata`, averaging **`1,689–2,362 ms/req`** with `qwen2.5:3b`).

---

## 11. Testing, Independent Verification & Quality Assurance

### 11.1 Automated Pytest Suite (`1_Source/tests/` — `11` modules, `38` tests)

Latest recorded full-suite verification on **Windows 11 (`win32`, Python `3.13.16`)**: **`38 passed in 175.86s`** (`0` failures, `0` skips, `0` warnings, including live Ollama integration) via `.\.venv\Scripts\python.exe -m pytest 1_Source/tests/ -v`. Prior macOS reference run: **`37 passed in 6.32s`**.

| Test Module | Count | Test Functions Covered |
| :--- | :---: | :--- |
| `test_embeddings_and_candidates.py` | 4 | `test_cached_embedding_model_avoids_recomputation`, `test_ollama_embedding_provider_mocked`, `test_candidate_selection_and_candidate_recall`, `test_zero_edge_graph_returns_zero_structural_embeddings` |
| `test_gui.py` | 2 | `test_gui_minimal_visual_style_and_state`, `test_gui_rejects_above_4b_offline_missing_and_executes_pipeline` (also checks `format_decision_label`, threshold badges, `<details>` full reasons, filter bar, and CSV export) |
| `test_oaei_converter.py` | 1 | `test_oaei_rdf_conversion_with_blank_node_synonyms` |
| `test_ollama_adapter.py` | 4 | `test_ollama_backend_registered_without_api_key`, `test_parameter_limit_rejects_above_4b_and_accepts_under_4b`, `test_ollama_provider_retries_transient_timeout_and_parses_tokens`, `test_ollama_connection_error_raises_cleanly` |
| `test_ollama_integration.py` | 2 | `test_live_ollama_metadata_and_4b_guard`, `test_live_ollama_chat_and_embedding` (marked `@pytest.mark.integration`, dynamically tests `qwen3.5:4b` or any installed `>4B` local Ollama model for rejection) |
| `test_pipeline_and_evaluation.py` | 4 | `test_load_yaml_experiment_config`, `test_end_to_end_pipeline_and_checkpoint_resume`, `test_core_scoring_and_metrics_listener`, `test_experiment_manager_recreates_deleted_parent_dirs` |
| `test_protocol_integrity.py` | 9 | `test_zero_eval_label_leakage_and_order_independence`, `test_demonstration_provenance_and_stratified_splitting`, `test_refinement_enabled_vs_disabled_integration`, `test_comparability_guard_and_full_reference_candidate_recall`, `test_debate_tie_resolution_and_agent_order_independence`, `test_latency_aggregation_excludes_pruned_and_tracks_debate_calls`, `test_calibration_test_isolation_and_pipeline_calibration`, `test_experiment_id_uniqueness_and_immutability`, `test_custom_temporal_and_build_root_isolation` |
| `test_py313_compat.py` | 4 | `test_python_313_runtime`, `test_core_and_adaptation_imports`, `test_node2vec_py313_fallback_produces_expected_dimensions`, `test_cross_platform_peak_memory_mb` |
| `test_refinement.py` | 2 | `test_offline_refine_collapses_bisimilar_graph`, `test_online_refine_merges_and_flags_conflicts` |
| `test_response_parser.py` | 4 | `test_parse_valid_json_and_fences_and_prose`, `test_parse_invalid_or_ambiguous_never_becomes_positive`, `test_confidence_gate_respects_threshold_8_5`, `test_xml_tag_compatibility_mode` |
| `test_retrieval.py` | 2 | `test_two_hop_neighborhood_sampling`, `test_knowledge_retrieval_vs_disabled_mode` |

### 11.2 Independent Verifier, Windows 11 CLI Reproduction & Live GUI Check

- **`independent_verifier.py` (macOS Reference Suite):** Confirmed **`20/20` OAEI runs**, **`8/8` mini benchmark runs**, and the latest GUI live demo run (`20261129T163625Z_B_gui_live_demo_deterministic_bio_mini_qwen2.5_3b_ac628534`) all pass `verified: True` (zero split overlap, zero ground-truth leakage keys in prediction JSONL, exact P/R/F1/Raw F1/CandRec@K/token recomputation match).
- **Windows 11 CLI Reproduction (`2026-11-30`):** Executed `01_mode_B_local_kroma_v2_qwen25_3b.yaml` (`experiment_id`: `20261130T144537Z_B_local_kroma_v2_deterministic_bio_mini_qwen2.5_3b_ca2bcca5`): `CandRec@5=1.000`, `Raw F1=0.666667`, `AP=0.87487`, calibrated `F1=0.000` at `τ=8.5`, verified via `independent_verifier.verify_directory('4_Build/mini_benchmark/metrics')` (`verified: True`).
- **Live HTTP GUI Check:** Verified `200 OK` on `GET /`, `ollama_healthy=True`, discovered datasets, cross-platform `/api/open-output` (`open` / `os.startfile` / `xdg-open`), and valid `30`-row CSV export (`MATCH=5`, `UNCERTAIN — REQUIRES REVIEW=18`, `PRUNED (NOT EVALUATED)=7`). Launch via `./1_Source/scripts/launch_gui.sh` or `.\1_Source\scripts\launch_gui.ps1`.

---

## 12. Key Scientific Findings, Bottlenecks & Limitations

1. **Very High Precision of Compact Local `3B` Inference:** `qwen2.5:3b` achieves **`93.65%` micro-precision** (`59 TP`, only **`4 FP`** across `1,200` OAEI blind test pairs) with `0` invalid JSON parses.
2. **Primary Recall Bottleneck — Unaligned Separate `Node2Vec` Pruning:** Calling `compute_combined_embeddings()` independently on source and target taxonomies appends unaligned `128-d` `Node2Vec` vectors onto `768-d` `SciBERT`, degrading cosine `CandRec@25` (`0.060–0.340`) on deep hierarchical ontologies (`561–3,278` edges). On flat `0`-edge KG schemas (`yago_wikidata`, `nell_dbpedia`), `Node2Vec` returns all-zero vectors, allowing `SciBERT` to rank cleanly (`CandRec@25 = 0.700–0.780`, achieving `F1 = 0.7887` and `0.6441`, retaining `82.6%` and `66.3%` of published `Llama-3.3-70B` performance).
3. **Sparse Calibration Tie-Fallback (`τ* = 9.5`):** When low `CandRec@25` starves the `50`-pair calibration split of true positives (`ncit_doid`, `envo_sweet`), descending tie-breaking selects `9.5`, suppressing valid `conf = 8.0` matches (e.g., `Pharyngitis <-> pharyngitis` in `ncit_doid`, `alkane <-> Alkane` in `envo_sweet`, dropping F1 from `Raw F1 = 0.0952` / `0.0488` to `0.0000`).
4. **Refinement Neutrality (`ΔF1 = 0.000`):** Across both mini (`Mode D`) and OAEI tracks (`mouse_human`, `mi_matonto`, `yago_wikidata`), `online_refine` and `offline_refine` left F1 unchanged (`affected_pairs = 0`) because high-precision `qwen2.5:3b` outputs produce few structural conflicts or cross-branch propagations.
5. **Reasoning-Model Latency & Truncation (`deepseek-r1:1.5b`):** Extended `<think>` chain-of-thought traces caused `10/27` (`37.0%`) truncated/invalid JSON outputs on `mi_matonto` (`F1 = 0.0488`) at `15,252.4 ms/req` (~`9x` slower than `qwen2.5:3b`).
6. **Domain-Specific Embedding Sensitivity (`Mode G`):** Switching from `SciBERT` to `nomic-embed-text:latest` raised `mi_matonto` `CandRec@25` (`0.260 -> 0.500`) and AP (`0.4482 -> 0.6962`), whereas `mouse_human` anatomy retrieval fell (`0.340 -> 0.040`).
7. **2-Hop Scoped Benchmark Design:** `mouse_human`, `ncit_doid`, and `envo_sweet` evaluate `250`-pair stratified benchmarks over 2-hop ontology subgraphs rather than quadratic all-pairs cross-products (`seed=42`, `temperature=0.0`).

---

## 13. Current Project State & Operational Notes (`2026-11-30`)

The repository is clean, modular, cross-platform across **macOS, Linux, and Windows 11**, documented, and ready for academic submission, inspection, and live demonstration:

1. **Cross-Platform Extension & Verification:** Adapted `evaluator.py` (guarded `resource` + Win32 `GetProcessMemoryInfo`), `experiment_manager.py`/`local_pipeline.py` (`delay=True` log handler + `close()` cleanup), `gui/app.py` (cross-platform `/api/open-output`), `test_ollama_integration.py` (dynamic `>4B` detection), UTF-8 test I/O, and added `setup.ps1`, `launch_gui.ps1`, and `pyproject.toml`. Verified all **`38` pytest checks** (`38 passed in 175.86s`) and `deterministic_bio_mini` CLI reproduction (`verified: True`) on Windows 11 alongside prior macOS verification.
2. **Documentation Test-Count & Script Sync (Resolved):** [`README.md`](README.md), [`REPRODUCTION.md`](REPRODUCTION.md), [`5_Documentation/DOCUMENTATION.md`](5_Documentation/DOCUMENTATION.md), [`DOCUMENTED_DEVELOPMENT.md`](DOCUMENTED_DEVELOPMENT.md), and [`SUMMARIZED_DEVELOPMENT.md`](SUMMARIZED_DEVELOPMENT.md) are all synchronized to **`38` automated tests**, `4` platform scripts (`setup.sh`, `launch_gui.sh`, `setup.ps1`, `launch_gui.ps1`), and cross-platform instructions.
3. **Interactive Browser Walkthrough:** Launch `./1_Source/scripts/launch_gui.sh` (macOS/Linux/Git Bash) or `.\1_Source\scripts\launch_gui.ps1` (Windows PowerShell) and open `http://127.0.0.1:8765/` to inspect `<details class="reason-details">` expansion and category filter rendering in a browser.
