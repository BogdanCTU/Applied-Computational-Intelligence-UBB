# `WORK_DOCUMENTATION.md` — Execution Walkthrough & Phase-to-Code Reference

> **Repository:** `RR2_KROMA_LocalAdaptation` (`local-llm-ontology-matcher == 0.1.0`)  
> **Runtime:** Python `3.13` (`macOS`, `Linux`, `Windows 11`) + Local Ollama (`<= 4,000,000,000` parameters)  
> **Purpose:** Maps every logical phase of the ontology-matching workflow to what it does conceptually, how data transforms across stages, and the exact files, classes, methods, and line numbers in [`1_Source/`](1_Source/).

---

## 1. End-to-End Architecture & Execution Flow

The Local KROMA implementation can be understood as **seven logical phases** executed end-to-end by [`LocalKromaPipeline`](1_Source/application/local_pipeline.py#L153-L842) (whose [`execute()`](1_Source/application/local_pipeline.py#L242-L251) wraps [`_execute_impl()`](1_Source/application/local_pipeline.py#L253-L842) in a `try ... finally:` block so `tracemalloc` stops and [`ExperimentManager.close()`](1_Source/application/experiment_manager.py#L164-L175) releases log file handles cleanly).

```mermaid
flowchart TD
    P1["Phase 1: Input Ontologies & Knowledge Preparation<br/>(oaei_converter.py, config.py, loader.py, data_splits.py)"] --> P2["Phase 2: Knowledge Retrieval & Context Construction<br/>(agents/retrieval.py, local_pipeline.py)"]
    P2 --> P3["Phase 3: Embedding Generation (768-d Text + 128-d Node2Vec)<br/>(providers.py, cache.py, node2vec_py313.py, embeddings.py)"]
    P3 --> P4["Phase 4: Candidate Generation, Top-K & Pruning<br/>(vector_store.py, local_pipeline.py, evaluator.py)"]
    P4 --> P5["Phase 5: Local LLM Matching, Parsing & Confidence Gate<br/>(metadata.py, provider.py, prompts.py, parser.py, matcher.py)"]
    P5 --> P6["Phase 6: Taxonomic Refinement (Offline & Online)<br/>(core/refinement.py, local_pipeline.py)"]
    P6 --> P7["Phase 7: Calibration, Blind Evaluation & Auditing<br/>(calibration.py, evaluator.py, experiment_manager.py, independent_verifier.py)"]
```

### Execution Entrypoints

| Interface | Entrypoint | Key Functions / Methods | What It Triggers |
| :--- | :--- | :--- | :--- |
| **CLI Runner** | [`1_Source/application/cli.py`](1_Source/application/cli.py) | [`build_cli_parser()`](1_Source/application/cli.py#L22-L57), [`main()`](1_Source/application/cli.py#L60-L135) | Subcommands `check-ollama`, `list-models`, `run`, `run-ablations`, `compare`; loads YAML via [`load_experiment_config()`](1_Source/application/config.py#L106-L136) and calls `LocalKromaPipeline(cfg).execute()` |
| **Web GUI** | [`1_Source/gui/app.py`](1_Source/gui/app.py) | [`create_gui_server()`](1_Source/gui/app.py#L821-L896), [`GuiController.start_run()`](1_Source/gui/app.py#L679-L800), [`_worker()`](1_Source/gui/app.py#L774-L798) | Serves `http://127.0.0.1:8765/`, verifies `<=4B` model & dataset, runs `LocalKromaPipeline(cfg).execute()` in a daemon thread, exposes [`export_predictions_csv()`](1_Source/gui/app.py#L802-L818) & cross-platform `/api/open-output` |
| **Pipeline Core** | [`1_Source/application/local_pipeline.py`](1_Source/application/local_pipeline.py) | [`LocalKromaPipeline.execute()`](1_Source/application/local_pipeline.py#L242-L251), [`_execute_impl()`](1_Source/application/local_pipeline.py#L253-L842) | Runs all 11 numbered pipeline stages (`#1`–`#11`) with checkpointing and leakage isolation |

---

## 2. Master Phase-to-Code Quick Reference

| Logical Phase | Pipeline Stage(s) in `LocalKromaPipeline` | Primary Code File(s) | Key Classes / Functions |
| :--- | :--- | :--- | :--- |
| **1. Input Ontologies & Knowledge Preparation** | Offline preprocessing + Stages `2` & `3` | [`oaei_converter.py`](1_Source/application/oaei_converter.py), [`config.py`](1_Source/application/config.py), [`loader.py`](1_Source/core/loader.py), [`data_splits.py`](1_Source/application/data_splits.py), [`local_pipeline.py`](1_Source/application/local_pipeline.py) | `build_kroma_track_dataset`, `CsvAlignmentLoader.load`, `_load_taxonomy_edges`, `PairRecord`, `LabeledPair`, `create_stratified_partitions`, `validate_partition_isolation` |
| **2. Knowledge Retrieval & Context (RAG)** | Stage `5` + per-pair context in Stages `8` & `9` | [`retrieval.py`](1_Source/agents/retrieval.py), [`local_pipeline.py`](1_Source/application/local_pipeline.py) | `ConceptContext`, `load_extended_dictionary`, `build_bidirectional_adjacency`, `sample_two_hop_neighborhood`, `enrich_concept_context`, `_refined_equivalence_context` |
| **3. Embedding Generation** | Stage `6` | [`providers.py`](1_Source/core/providers.py), [`ollama_embeddings.py`](1_Source/adapters/embeddings/ollama_embeddings.py), [`cache.py`](1_Source/adapters/embeddings/cache.py), [`node2vec_py313.py`](1_Source/adapters/embeddings/node2vec_py313.py), [`core/embeddings.py`](1_Source/core/embeddings.py) | `HuggingFaceEmbeddingProvider`, `OllamaEmbeddingProvider`, `CachedEmbeddingModel`, `Node2Vec`, `build_graph`, `compute_combined_embeddings` |
| **4. Candidate Generation & Pruning** | Stage `7` + filter in Stages `8` & `9` | [`vector_store.py`](1_Source/core/vector_store.py), [`local_pipeline.py`](1_Source/application/local_pipeline.py), [`evaluator.py`](1_Source/evaluation/evaluator.py) | `VectorStore.add`, `VectorStore.query`, `_cosine`, `compute_candidate_generation_metrics`, `CandidateStageMetrics` |
| **5. Local LLM Matching & Confidence Gate** | Stages `1`, `8` & `9` | [`metadata.py`](1_Source/adapters/ollama/metadata.py), [`provider.py`](1_Source/adapters/ollama/provider.py), [`prompts.py`](1_Source/agents/prompts.py), [`parser.py`](1_Source/adapters/ollama/parser.py), [`matcher.py`](1_Source/agents/matcher.py) | `verify_model_parameter_limit`, `OllamaChatProvider`, `build_local_matching_prompt`, `parse_structured_response`, `apply_confidence_gate`, `evaluate_pair_single`, `evaluate_pair_debate`, `resolve_debate_votes` |
| **6. Taxonomic Refinement** | Stages `4`, `9` & `10` | [`refinement.py`](1_Source/core/refinement.py), [`local_pipeline.py`](1_Source/application/local_pipeline.py), [`experiment_manager.py`](1_Source/application/experiment_manager.py) | `compute_node_ranks`, `merge_graphs`, `offline_refine`, `online_refine`, `ExperimentManager.record_expert_review` |
| **7. Calibration, Evaluation & Verification** | Stages `8` & `11` + post-hoc CLI | [`calibration.py`](1_Source/evaluation/calibration.py), [`evaluator.py`](1_Source/evaluation/evaluator.py), [`scoring.py`](1_Source/core/scoring.py), [`experiment_manager.py`](1_Source/application/experiment_manager.py), [`independent_verifier.py`](1_Source/evaluation/independent_verifier.py) | `calibrate_confidence_threshold`, `compute_full_evaluation`, `get_peak_memory_mb`, `calculate_metrics`, `ExperimentManager`, `verify_experiment_run` |

---

## 3. Phase 1 — Input Ontologies & Knowledge Preparation

### What It Does
1. **Offline OAEI Normalization (Pre-Runtime):** Transforms raw OAEI archives (`OWL`/RDF ontologies, RDF alignment cells, or Bio-ML TSVs) into normalized CSV ontologies (`source_ontology.csv`, `target_ontology.csv`), reference/benchmark CSVs (`benchmark_pairs.csv`), and JSONL dictionaries (`source_dict.jsonl`, `target_dict.jsonl`) under `2_Dataset/`. For large ontologies (such as `mouse_human`), it scopes the graph to a 2-hop neighborhood around benchmark entities and selects hard lexical negatives.
2. **Runtime Ingestion:** Loads experiment YAML configs, reads alignment pairs and directed `subClassOf` `(parent_code, child_code)` taxonomy edges.
3. **Strict Ontology vs. Reference-Label Isolation:** Separates ontology structure/text from reference alignment labels (`Relation` `0`/`1`). Matching, retrieval, and LLM prompts only ever receive unlabeled `PairRecord` objects (`source`, `source_uri`, `target`, `target_uri`), while `LabeledPair` objects are restricted to stratified splitting, held-out calibration, and Stage 11 final evaluation.

### Where to Find It in Code

| Responsibility | File | Exact Symbol / Lines | Behavior |
| :--- | :--- | :--- | :--- |
| **OAEI OWL/RDF/TSV Normalization** | [`oaei_converter.py`](1_Source/application/oaei_converter.py) | [`parse_owl_ontology()`](1_Source/application/oaei_converter.py#L106-L180), [`parse_alignment_rdf()`](1_Source/application/oaei_converter.py#L183-L224), [`parse_bioml_tsv()`](1_Source/application/oaei_converter.py#L227-L240), [`parse_bioml_cands_tsv()`](1_Source/application/oaei_converter.py#L243-L254) | Parses OWL classes, `rdfs:label`, synonyms, definitions (including blank-node dereferencing), `subClassOf` edges, and reference alignment equivalences |
| **Graph Scoping & Hard Negatives** | [`oaei_converter.py`](1_Source/application/oaei_converter.py) | [`_two_hop_scope()`](1_Source/application/oaei_converter.py#L257-L276), [`_disambiguate_codes()`](1_Source/application/oaei_converter.py#L279-L297), [`_select_hard_negatives()`](1_Source/application/oaei_converter.py#L300-L350), [`build_kroma_track_dataset()`](1_Source/application/oaei_converter.py#L353-L570) | Applies 2-hop scoping on large ontologies, selects lexically similar hard negatives, and writes CSVs, JSONLs, and `dataset_manifest.json` |
| **Config Loading** | [`config.py`](1_Source/application/config.py) | [`LLMConfig`](1_Source/application/config.py#L14-L27), [`EmbeddingConfig`](1_Source/application/config.py#L30-L43), [`DatasetConfig`](1_Source/application/config.py#L46-L62), [`ExperimentConfig`](1_Source/application/config.py#L65-L96), [`load_experiment_config()`](1_Source/application/config.py#L106-L136) | Loads YAML/JSON experiment settings (`top_k`, `seed`, split ratios, model limits, `temporal_root`, `build_root`) |
| **Alignment CSV Loader** | [`loader.py`](1_Source/core/loader.py) | [`CsvAlignmentLoader.load()`](1_Source/core/loader.py#L19-L51) | Reads standard (`source`, `source_uri`, `target`, `target_uri`, `Relation`) and `ncit-doid` candidate-list CSV rows |
| **Taxonomy Edge Loader** | [`local_pipeline.py`](1_Source/application/local_pipeline.py) | [`_load_taxonomy_edges()`](1_Source/application/local_pipeline.py#L59-L87), Stage 2 ([`L280-L310`](1_Source/application/local_pipeline.py#L280-L310)) | Loads `parent_code,parent_uri,child_code,child_uri` into directed adjacency sets (`src_tax_adj`, `tgt_tax_adj`) and extracts fallback URI labels |
| **Leakage-Free Data Boundary** | [`data_splits.py`](1_Source/application/data_splits.py) | [`DataLeakageError`](1_Source/application/data_splits.py#L14-L16), [`PairRecord`](1_Source/application/data_splits.py#L18-L29), [`LabeledPair`](1_Source/application/data_splits.py#L32-L42), [`validate_partition_isolation()`](1_Source/application/data_splits.py#L66-L78), [`create_stratified_partitions()`](1_Source/application/data_splits.py#L96-L178), [`load_external_demonstrations()`](1_Source/application/data_splits.py#L181-L209) | Deterministically stratifies (`seed`) into disjoint `train_split`, `cal_split`, `test_split`, writes `DataPartitionManifest`, and strips labels into `cal_unlabeled` / `test_unlabeled` (`local_pipeline.py` Stage 3, [`L312-L353`](1_Source/application/local_pipeline.py#L312-L353)) |

---

## 4. Phase 2 — Knowledge Retrieval & Context Construction (RAG)

### What It Does
Ontology concepts often carry opaque IDs (e.g., `MA_0000123`) or brief labels that lack context. When `enable_knowledge_retrieval=True`, the retrieval module enriches every source and target concept into a `ConceptContext` without touching any alignment labels:

| Context Field | Meaning in Code |
| :--- | :--- |
| `parents` | Direct broader concepts (1 hop up) + dictionary `parents` |
| `children` | Direct narrower concepts (1 hop down) + dictionary `children` |
| `grandparents` | Concepts 2 levels above (`parents` of `parents`, excluding self and direct parents) |
| `grandchildren` | Concepts 2 levels below (`children` of `children`, excluding self and direct children) |
| `siblings` | Other concepts sharing a direct parent |
| `synonyms` | Alternative names loaded from JSONL dictionaries |
| `definitions` | Textual descriptions loaded from JSONL dictionaries (up to 3 kept) |

When `enable_knowledge_retrieval=False`, `synonyms` and `definitions` are kept empty (`[]`) and `retrieved_sources=["ontology_only"]`, isolating the impact of dictionary retrieval in ablations (Modes `C` and `E`). Later, per candidate pair during inference, the pipeline also retrieves top-`rag_top_k` (`3`) similar source/target concepts from `VectorStore` and optional structural equivalence peers from refinement.

### Where to Find It in Code

| Responsibility | File | Exact Symbol / Lines | Behavior |
| :--- | :--- | :--- | :--- |
| **Concept Representation** | [`retrieval.py`](1_Source/agents/retrieval.py) | [`ConceptContext`](1_Source/agents/retrieval.py#L12-L35), [`ground_set_text()`](1_Source/agents/retrieval.py#L28-L35) | Holds code, URI, labels, 1-hop/2-hop neighbors, synonyms, definitions; serializes `labels[0] \| synonyms[:3] \| definitions[:1]` for text embedding |
| **Dictionary Loading** | [`retrieval.py`](1_Source/agents/retrieval.py) | [`load_extended_dictionary()`](1_Source/agents/retrieval.py#L38-L63) | Reads JSONL dictionary files (`bio_src`, `bio_tgt`, `src`, `tgt`) keyed by `concept_code` |
| **2-Hop Graph Sampling** | [`retrieval.py`](1_Source/agents/retrieval.py) | [`build_bidirectional_adjacency()`](1_Source/agents/retrieval.py#L66-L77), [`sample_two_hop_neighborhood()`](1_Source/agents/retrieval.py#L80-L100) | Builds `parents_map` / `children_map` and extracts up to `max_per_bucket=5` sorted neighbors per bucket |
| **Context Assembly** | [`retrieval.py`](1_Source/agents/retrieval.py) | [`enrich_concept_context()`](1_Source/agents/retrieval.py#L114-L191), [`_dedup_preserve()`](1_Source/agents/retrieval.py#L103-L111) | Merges taxonomy neighbors + dictionary records into `ConceptContext` (`src_contexts`, `tgt_contexts` built in Stage 5, [`local_pipeline.py:L375-L419`](1_Source/application/local_pipeline.py#L375-L419)) |
| **Per-Pair RAG & Peer Context** | [`local_pipeline.py`](1_Source/application/local_pipeline.py) | [`_evaluate_unlabeled_pair()`](1_Source/application/local_pipeline.py#L547-L575), [`_refined_equivalence_context()`](1_Source/application/local_pipeline.py#L114-L150) | Queries `src_store` / `tgt_store` for top `rag_top_k` (`3`) neighbors and appends label-free refined equivalence peers when `enable_refinement=True` |

---

## 5. Phase 3 — Embedding Generation (Semantic + Structural Fusion)

### What It Does
Transforms each ontology concept into a dense numeric vector combining lexical semantics and graph topology:

1. **Semantic Embeddings (`768-d`):**
   - **Default (`huggingface`):** Encodes `ConceptContext.ground_set_text()` (`label | up to 3 synonyms | 1 definition`) via `allenai/scibert_scivocab_uncased` and extracts `[CLS]` token embeddings (`last_hidden[:, 0, :]`).
   - **Optional Local Alternative (`ollama`, Mode `G`):** Calls Ollama `POST /api/embed` in chunks (`batch_size=32`) using `nomic-embed-text:latest`.
   - **Disk Cache:** Persists embeddings under `3_Temporal/cache/embeddings/` as `<slug>.npy` (`float32`) + `<slug>.index.json` to skip recomputing already-seen strings.
2. **Structural Embeddings (`128-d` Node2Vec):**
   - Pure-PyTorch implementation of Grover & Leskovec (2016) (`node2vec_py313.py`) compatible with Python 3.13 (avoiding `gensim`'s `numpy<2.0` constraint).
   - Performs second-order biased random walks (`p=1.0`, `q=1.0`, `walk_length=20` in benchmark YAMLs, `num_walks=40`) and trains a Skip-Gram Negative Sampling (`_SkipGramNS`) table with `Adam`.
   - On `0`-edge ontologies (e.g., `yago_wikidata`, `nell_dbpedia`), `build_graph()` yields an empty graph so `get_structural_embeddings()` emits exact `0.0` `128-d` vectors.
3. **Vector Fusion (`896-d`) & Architectural Limitation:**
   - Default `combine_method="concat"` stacks `[E_semantic(c) || E_structural(c)]` (`768 + 128 = 896` dimensions).
   - **Crucial implementation detail (`local_pipeline.py:L495-L510`):** `compute_combined_embeddings()` is called **separately** for `src_ids` and `tgt_ids` on `compressed_graph` (which is the disjoint union of source and target DAGs). Because `Node2Vec` runs two independent Skip-Gram optimizations, the resulting source and target `128-d` structural subspaces are unaligned, injecting orthogonal noise into cross-ontology cosine similarity on deep hierarchical tracks.

### Where to Find It in Code

| Responsibility | File | Exact Symbol / Lines | Behavior |
| :--- | :--- | :--- | :--- |
| **SciBERT CLS Encoder** | [`providers.py`](1_Source/core/providers.py) | [`HuggingFaceEmbeddingProvider`](1_Source/core/providers.py#L36-L57), [`LocalEmbeddingModel.encode()`](1_Source/core/providers.py#L135-L143), [`create_embedding_model()`](1_Source/core/providers.py#L195-L215) | Loads HF tokenizer + model (`cuda`/`cpu`) and returns `last_hidden[:, 0, :]` vectors |
| **Ollama Nomic Encoder** | [`ollama_embeddings.py`](1_Source/adapters/embeddings/ollama_embeddings.py) | [`OllamaEmbeddingProvider.embed()`](1_Source/adapters/embeddings/ollama_embeddings.py#L29-L49) | Batched (`batch_size=32`) `POST /api/embed` calls against local Ollama |
| **Embedding Disk Cache** | [`cache.py`](1_Source/adapters/embeddings/cache.py) | [`CachedEmbeddingModel`](1_Source/adapters/embeddings/cache.py#L17-L80) | Caches string -> row index in `.index.json` and float32 matrix in `.npy` (`3_Temporal/cache/embeddings`) |
| **Pure-PyTorch Node2Vec** | [`node2vec_py313.py`](1_Source/adapters/embeddings/node2vec_py313.py) | [`_SkipGramNS`](1_Source/adapters/embeddings/node2vec_py313.py#L56-L80), [`Node2Vec`](1_Source/adapters/embeddings/node2vec_py313.py#L83-L231), [`_next_step_probs()`](1_Source/adapters/embeddings/node2vec_py313.py#L119-L138), [`_generate_walks()`](1_Source/adapters/embeddings/node2vec_py313.py#L160-L168), [`fit()`](1_Source/adapters/embeddings/node2vec_py313.py#L170-L231) | Biased second-order random walks and PyTorch Skip-Gram negative sampling returning `.wv[str(node)]` |
| **Graph & Vector Fusion** | [`embeddings.py`](1_Source/core/embeddings.py) | [`build_graph()`](1_Source/core/embeddings.py#L16-L22), [`train_node2vec()`](1_Source/core/embeddings.py#L25-L48), [`get_structural_embeddings()`](1_Source/core/embeddings.py#L51-L60), [`combine_embeddings()`](1_Source/core/embeddings.py#L63-L74), [`compute_combined_embeddings()`](1_Source/core/embeddings.py#L77-L89) | Builds directed graph from edges only, trains `Node2Vec`, extracts vectors (zero fallback for isolated/zero-edge nodes), and fuses via `concat` or `weighted_sum` |
| **Pipeline Stage 6** | [`local_pipeline.py`](1_Source/application/local_pipeline.py) | [`_build_embedder()`](1_Source/application/local_pipeline.py#L227-L240), Stage 6 ([`L477-L519`](1_Source/application/local_pipeline.py#L477-L519)) | Encodes `src_texts` / `tgt_texts`, calls `compute_combined_embeddings()` independently for `src_ids` (`L495-L502`) and `tgt_ids` (`L503-L510`), and populates `src_store` / `tgt_store` |

---

## 6. Phase 4 — Candidate Generation, Top-K Retrieval & Pruning

### What It Does
Evaluating all $|O_s| \times |O_t|$ concept pairs with an LLM (e.g., $2{,}744 \times 3{,}304 = 9{,}063{,}776$ pairs on full Mouse–Human) is intractable locally. Instead:
1. All target concept embeddings are indexed in an in-memory cosine `VectorStore`.
2. For each source concept $s$, the top-$k$ nearest targets $\text{Top}_k(s)$ are retrieved (`top_k=25` on OAEI tracks, `top_k=5` on `deterministic_bio_mini`).
3. Any pair $(s, t)$ where $t \notin \text{Top}_k(s)$ (when `filter_candidates_by_topk=True`) is marked `status="pruned_by_candidate_filter"` with `pred_relation=0`, `latency_ms=0.0`, and never sent to the LLM.
4. **Candidate Recall (`CandRec@K`):** Measures the fraction of **all** reference positives surviving top-$k$ pruning. Because pruned pairs are never scored by the LLM, `CandRec@K` acts as a hard upper bound on downstream Recall.

### Where to Find It in Code

| Responsibility | File | Exact Symbol / Lines | Behavior |
| :--- | :--- | :--- | :--- |
| **Cosine Vector Index** | [`vector_store.py`](1_Source/core/vector_store.py) | [`VectorStore.add()`](1_Source/core/vector_store.py#L17-L23), [`VectorStore.query()`](1_Source/core/vector_store.py#L25-L35) | Normalizes rows and query with zero-norm safeguard (`np.where(norm == 0, 1.0, norm)`), computes cosine matrix product, and returns top-`k` `(id, similarity)` pairs |
| **Pair Cosine Helper** | [`local_pipeline.py`](1_Source/application/local_pipeline.py) | [`_cosine()`](1_Source/application/local_pipeline.py#L98-L103) | Computes exact pair cosine similarity logged into prediction JSONL rows |
| **Top-K Filtering & Pruning** | [`local_pipeline.py`](1_Source/application/local_pipeline.py) | Stage 7 ([`L521-L544`](1_Source/application/local_pipeline.py#L521-L544)), Stage 8 prune ([`L612-L616`](1_Source/application/local_pipeline.py#L612-L616)), Stage 9 prune ([`L650-L676`](1_Source/application/local_pipeline.py#L650-L676)) | Builds `top_targets_by_src`, computes surviving test pairs, and emits zero-latency `pruned_by_candidate_filter` rows |
| **Candidate Recall Metric** | [`evaluator.py`](1_Source/evaluation/evaluator.py) | [`CandidateStageMetrics`](1_Source/evaluation/evaluator.py#L21-L34), [`compute_candidate_generation_metrics()`](1_Source/evaluation/evaluator.py#L88-L123) | Computes `candidate_generation_recall` against `all_ground_truth_positives` (`P_full`) and `candidate_generation_recall_in_split` (`P_split`) |

---

## 7. Phase 5 — Local LLM Matching, Parsing, Confidence Gating & Debate

### What It Does
1. **Strict $\le 4\text{B}$ Verification:** Before inference starts, Ollama `/api/show` and `/api/tags` are queried to enforce `parameter_count <= 4,000,000,000` (blocking unknown-size or $>4\text{B}$ models and embedding-only models).
2. **Prompt Construction & Local Inference:** Formats source & target `ConceptContext` blocks (labels, parents, children, grandparents, grandchildren, siblings, synonyms, definitions), optional few-shot demonstrations (zero-shot by default on OAEI), RAG neighbor hints, and JSON/XML output schema instructions, then calls local Ollama `/api/chat` (default `qwen2.5:3b`, `temperature=0.0`).
3. **Fault-Tolerant Structured Parsing:** Strips `<think>...</think>` blocks (including unclosed streams), extracts JSON from code fences or surrounding prose (or XML tags in `xml_tags`/`auto` mode), validates `"YES"`/`"NO"` and `[0, 10]` confidence, and **never** converts invalid/malformed output to a positive match (`valid=False, answer=0`).
4. **Confidence Gating:** Separates raw semantic decision from thresholded acceptance using threshold $\tau$:
   - `YES` with `confidence >= tau` $\to$ `pred_relation=1`, `accepted=True`, `status="accepted"` (**`MATCH`**)
   - `NO` with `confidence >= tau` $\to$ `pred_relation=0`, `accepted=True`, `status="rejected"` (**`NO MATCH`**)
   - `confidence < tau` or `not valid` $\to$ `pred_relation=0`, `accepted=False`, `status="uncertain"` (**`UNCERTAIN — REQUIRES REVIEW`**)
5. **Optional Multi-Agent Debate (Mode `H`):** Runs multiple models (e.g., `qwen2.5:3b` + `deepseek-r1:1.5b`) over `n_rounds=2` with deterministic SHA-256 history dropout and order-independent tie resolution (`"abstain"`, `"reject"`, or `"confidence_weighted"`).

### Where to Find It in Code

| Responsibility | File | Exact Symbol / Lines | Behavior |
| :--- | :--- | :--- | :--- |
| **<=4B Model Verification** | [`metadata.py`](1_Source/adapters/ollama/metadata.py) | [`DEFAULT_MAX_PARAMETERS`](1_Source/adapters/ollama/metadata.py#L13), [`check_ollama_health()`](1_Source/adapters/ollama/metadata.py#L59-L66), [`fetch_ollama_model_metadata()`](1_Source/adapters/ollama/metadata.py#L69-L135), [`verify_model_parameter_limit()`](1_Source/adapters/ollama/metadata.py#L138-L156), [`list_verified_local_models()`](1_Source/adapters/ollama/metadata.py#L159-L195) | Inspects `/api/show` (`general.parameter_count` / `parameter_size`) and raises `ModelParameterLimitError` above `4B` |
| **Ollama Chat Client** | [`provider.py`](1_Source/adapters/ollama/provider.py) | [`OllamaChatProvider`](1_Source/adapters/ollama/provider.py#L23-L195): [`verify_model()`](1_Source/adapters/ollama/provider.py#L61-L78), [`create_completion()`](1_Source/adapters/ollama/provider.py#L80-L168), [`parse_response()`](1_Source/adapters/ollama/provider.py#L170-L195) | Calls `POST /api/chat` (`stream=False`, `format="json"`, `seed`, `think`, exponential retry backoff) and extracts `prompt_eval_count` / `eval_count` |
| **Prompt Builders** | [`prompts.py`](1_Source/agents/prompts.py) | [`JSON_OUTPUT_INSTRUCTIONS`](1_Source/agents/prompts.py#L14-L19), [`_concept_block()`](1_Source/agents/prompts.py#L39-L50), [`build_local_matching_prompt()`](1_Source/agents/prompts.py#L53-L103), [`build_local_debate_round_prompt()`](1_Source/agents/prompts.py#L106-L139) | Renders `standard` or `concise_structured` prompts and Mode `H` debate history prompts |
| **Structured Response Parser** | [`parser.py`](1_Source/adapters/ollama/parser.py) | [`ParsedDecision`](1_Source/adapters/ollama/parser.py#L13-L27), [`strip_thinking_blocks()`](1_Source/adapters/ollama/parser.py#L37-L42), [`extract_json_candidates()`](1_Source/adapters/ollama/parser.py#L45-L85), [`_parse_json_object()`](1_Source/adapters/ollama/parser.py#L112-L157), [`_parse_xml_tags()`](1_Source/adapters/ollama/parser.py#L160-L216), [`parse_structured_response()`](1_Source/adapters/ollama/parser.py#L219-L279) | Extracts brace-balanced JSON / fenced blocks / XML tags and enforces `valid=False, answer=0` on malformed/ambiguous outputs |
| **Confidence Gate & Debate** | [`matcher.py`](1_Source/agents/matcher.py) | [`VALID_TIE_POLICIES`](1_Source/agents/matcher.py#L15), [`MatchDecision`](1_Source/agents/matcher.py#L19-L34), [`apply_confidence_gate()`](1_Source/agents/matcher.py#L37-L55), [`resolve_debate_votes()`](1_Source/agents/matcher.py#L58-L218), [`evaluate_pair_single()`](1_Source/agents/matcher.py#L221-L272), [`evaluate_pair_debate()`](1_Source/agents/matcher.py#L275-L399) | Executes single or multi-round debate LLM inference, applies threshold `tau`, and computes per-call latencies & token usage |
| **Pipeline LLM Setup & Loop** | [`local_pipeline.py`](1_Source/application/local_pipeline.py) | [`_build_llm()`](1_Source/application/local_pipeline.py#L187-L225), Stage 1 ([`L256-L278`](1_Source/application/local_pipeline.py#L256-L278)), [`_evaluate_unlabeled_pair()`](1_Source/application/local_pipeline.py#L547-L603), Stage 9 ([`L638-L779`](1_Source/application/local_pipeline.py#L638-L779)) | Instantiates verified model(s) and runs sequential or `ThreadPoolExecutor` matching over `to_evaluate` pairs with checkpoint resume |

---

## 8. Phase 6 — Taxonomic Refinement (Offline & Online)

### What It Does
Applies bisimulation-inspired structural consistency checks over the merged source + target DAG (`compressed_graph`) without accessing ground-truth labels:
1. **DAG Rank Computation:** Computes longest root-to-node topological depth (`rank_attr_map`) via Kahn-style BFS (`0` for roots).
2. **Offline Refinement (`offline_refine`):** Stratifies nodes by rank and iteratively splits/collapses structurally bisimilar equivalence blocks into representative DAGs. Executed at initialization (Stage 4), periodically every `offline_refine_every=5` evaluated pairs (Stage 9), and as a closing pass (Stage 10).
3. **Online Refinement (`online_refine`):** Triggered after `accepted` (`pred=1`) or `rejected` (`pred=0`) LLM decisions (`_process_decision`). Merges equivalence blocks on accepted matches (according to node ranks `ru` vs `rv`) and splits blocks + emits `expert_queue` entries when a `NO MATCH` prediction conflicts with already-merged nodes. Conflicting pairs are deferred to `status="uncertain"` (`refinement_action="deferred_bisim_conflict"`) and logged to `*_expert_reviews.csv`.

*(Empirically, disabling refinement in Mode `D` produced `ΔF1 = 0.000` / `affected_pairs = 0` across tested OAEI tracks because high-precision `qwen2.5:3b` outputs rarely trigger structural block conflicts.)*

### Where to Find It in Code

| Responsibility | File | Exact Symbol / Lines | Behavior |
| :--- | :--- | :--- | :--- |
| **Graph Merging & Rank Calc** | [`refinement.py`](1_Source/core/refinement.py) | [`compute_node_ranks()`](1_Source/core/refinement.py#L9-L30), [`merge_graphs()`](1_Source/core/refinement.py#L33-L39) | Merges `src_tax_adj` and `tgt_tax_adj` and computes longest-path DAG depths |
| **Offline Bisimulation Pass** | [`refinement.py`](1_Source/core/refinement.py) | [`offline_refine()`](1_Source/core/refinement.py#L42-L96) | Rank-stratified partition splitting and representative DAG collapse |
| **Online Incremental Refinement** | [`refinement.py`](1_Source/core/refinement.py) | [`online_refine()`](1_Source/core/refinement.py#L99-L169) | Merges blocks on `pred==1` and splits blocks + appends `(u, v)` to `expert_queue` on `pred==0` conflicts |
| **Pipeline Integration** | [`local_pipeline.py`](1_Source/application/local_pipeline.py) | Stage 4 ([`L355-L373`](1_Source/application/local_pipeline.py#L355-L373)), [`_process_decision()`](1_Source/application/local_pipeline.py#L680-L726), Stage 10 ([`L781-L788`](1_Source/application/local_pipeline.py#L781-L788)), [`_refined_equivalence_context()`](1_Source/application/local_pipeline.py#L114-L150) | Invokes `offline_refine` / `online_refine` wrapped in `timed(self.listener, ...)`, logs conflicts via [`ExperimentManager.record_expert_review()`](1_Source/application/experiment_manager.py#L246-L250), and feeds label-free peer block hints into prompts |

---

## 9. Phase 7 — Calibration, Blind Evaluation, Leakage Prevention & Auditing

### What It Does
1. **Out-of-Sample Calibration (Stage 8):** On OAEI tracks (`calibration_protocol="held_out_calibration_split"`), the `50`-pair `cal_split` is evaluated first. `calibrate_confidence_threshold()` verifies zero overlap with `test_pair_ids` / `train_pair_ids` (`DataLeakageError`) and sweeps $\tau \in \{9.5, 9.0, 8.5, 8.0, 7.5, 7.0, 6.0, 5.0\}$ **in descending order**, picking $\tau^* = \arg\max_\tau F_1(D_{\text{cal}}; \tau)$ (ties favor the higher, more conservative threshold). $\tau^*$ is then frozen for blind test inference.
2. **Blind Test & Stage-11 Evaluation:** During Stage 9, test predictions are written incrementally to checkpoint/prediction JSONL files **without** ground-truth fields (`true_relation` / `relation` are never written). Only in Stage 11 (`local_pipeline.py:L794`) does `compute_full_evaluation()` receive `test_gt_map` to compute:
   - **Calibrated Precision, Recall, F1 (`f1`):** Evaluated on `pred_relation` (after applying confidence gate $\tau^*$), counting all test positives (including pruned pairs) in Recall's denominator ($\text{FN} = \text{FN}_{\text{pruned}} + \text{FN}_{\text{eval}}$).
   - **Raw Precision, Raw Recall, Raw F1 (`raw_f1`):** Evaluated on `raw_prediction` (`matcher.py:L255` = `parsed.answer` before applying confidence threshold $\tau^*$). Comparing `raw_f1` vs. `f1` isolates whether a drop comes from the LLM's raw judgment or from an overly strict calibrated threshold (e.g., `ncit_doid`: `Raw F1 = 0.0952` vs. `Calibrated F1 = 0.000` at $\tau^* = 9.5$).
   - **Average Precision (`AP`) & PR Curve:** Threshold-free ranking quality via `_continuous_match_score()`.
   - **Clean Runtime & Cross-Platform Memory:** Computes LLM-only per-request and per-pair latencies (excluding `0.0 ms` pruned rows) and peak RSS memory across macOS, Linux, and Windows 11.
3. **Immutable Provenance & Independent Auditing:** `ExperimentManager` enforces collision-free experiment IDs, directory auto-creation before writes, delayed/closed log handlers (`delay=True`, `.close()`), and SHA-256 snapshots. `independent_verifier.py` recomputes all metrics directly from saved JSONL predictions, CSV ground truth, and split manifests.

### Where to Find It in Code

| Responsibility | File | Exact Symbol / Lines | Behavior |
| :--- | :--- | :--- | :--- |
| **Held-Out Calibration** | [`calibration.py`](1_Source/evaluation/calibration.py) | [`CalibrationResult`](1_Source/evaluation/calibration.py#L14-L30), [`calibrate_confidence_threshold()`](1_Source/evaluation/calibration.py#L33-L122) | Enforces `DataLeakageError` isolation and sweeps `[9.5 .. 5.0]` descending on `cal_split` (`Stage 8`, [`local_pipeline.py:L605-L636`](1_Source/application/local_pipeline.py#L605-L636)) |
| **Scoring Primitive** | [`scoring.py`](1_Source/core/scoring.py) | [`calculate_metrics()`](1_Source/core/scoring.py#L8-L27) | Computes `(precision, recall, f1)` cleanly in one pass |
| **Full Evaluation & AP** | [`evaluator.py`](1_Source/evaluation/evaluator.py) | [`MatchingEvaluationReport`](1_Source/evaluation/evaluator.py#L38-L84), [`_continuous_match_score()`](1_Source/evaluation/evaluator.py#L174-L183), [`compute_precision_recall_curve_and_ap()`](1_Source/evaluation/evaluator.py#L186-L221), [`compute_full_evaluation()`](1_Source/evaluation/evaluator.py#L224-L367) | Computes calibrated P/R/F1, raw P/R/F1, step-interpolated AP, PR curve, token sums, and LLM-only latencies (`Stage 11`, [`local_pipeline.py:L794-L842`](1_Source/application/local_pipeline.py#L794-L842)) |
| **Cross-Platform Peak RSS** | [`evaluator.py`](1_Source/evaluation/evaluator.py) | [`_get_windows_peak_rss_mb()`](1_Source/evaluation/evaluator.py#L126-L150), [`get_peak_memory_mb()`](1_Source/evaluation/evaluator.py#L153-L169) | Uses `resource.getrusage` on macOS/Linux (`darwin` bytes vs. Linux KB) and Win32 `ctypes` `psapi.GetProcessMemoryInfo` on Windows, merged with `tracemalloc` peak |
| **Timings & Token Listener** | [`runtime.py`](1_Source/core/runtime.py) | [`MetricsListener`](1_Source/core/runtime.py#L10-L35), [`timed()`](1_Source/core/runtime.py#L37-L51) | Accumulates `input_token`, `output_token`, `api_call_cnt`, and stage durations |
| **Artifacts & Checkpoints** | [`experiment_manager.py`](1_Source/application/experiment_manager.py) | [`ExperimentManager`](1_Source/application/experiment_manager.py#L79-L275): [`_setup_logger()`](1_Source/application/experiment_manager.py#L153-L162), [`close()`](1_Source/application/experiment_manager.py#L164-L175), [`load_checkpoint()`](1_Source/application/experiment_manager.py#L215-L233), [`record_prediction()`](1_Source/application/experiment_manager.py#L235-L244), [`save_metrics()`](1_Source/application/experiment_manager.py#L252-L275) | Manages immutable JSON/JSONL artifacts, SHA-256 source/prompt/config provenance, checkpoint resume, and Windows-safe `delay=True` log cleanup |
| **Independent Auditing** | [`independent_verifier.py`](1_Source/evaluation/independent_verifier.py) | [`verify_experiment_run()`](1_Source/evaluation/independent_verifier.py#L30-L158), [`verify_directory()`](1_Source/evaluation/independent_verifier.py#L161-L174) | Independently verifies split disjointness, zero leaked ground-truth keys in predictions, `<=4B` parameter compliance, and exact metric parity |
| **Comparison & Analysis** | [`comparison.py`](1_Source/evaluation/comparison.py), [`benchmark_analysis.py`](1_Source/evaluation/benchmark_analysis.py) | [`check_experiment_comparability()`](1_Source/evaluation/comparison.py#L16-L55), [`generate_comparison_outputs()`](1_Source/evaluation/comparison.py#L82-L200), [`_bootstrap_f1_ci()`](1_Source/evaluation/benchmark_analysis.py#L17-L76), [`generate_benchmark_analysis()`](1_Source/evaluation/benchmark_analysis.py#L159-L487) | Guards against comparing mismatched manifests/denominators and computes cross-track CSVs + `1,000`-resample bootstrap 95% F1 CIs |

---

## 10. Experimental Results & Root-Cause Mapping to Code

### Headline 6-Track OAEI Results (`qwen2.5:3b`, `seed=42`, `top_k=25`, `200` Blind Test Pairs / Track)

| Track | Domain | $\tau^*$ | CandRec@25 | Precision | Recall | Calibrated F1 | Raw F1 | AP |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `mouse_human` | Anatomy | `8.0` | `0.340` | `0.833` | `0.125` | `0.217` | `0.217` | `0.427` |
| `ncit_doid` | Neoplasms | `9.5` | `0.060` | `0.000` | `0.000` | `0.000` | `0.095` | `0.270` |
| `envo_sweet` | Biodiversity | `9.5` | `0.160` | `0.000` | `0.000` | `0.000` | `0.049` | `0.332` |
| `mi_matonto` | Materials Science | `9.5` | `0.260` | `1.000` | `0.175` | `0.298` | `0.320` | `0.448` |
| `yago_wikidata` | CommonKG | `8.0` | `0.700` | `0.903` | `0.700` | **`0.789`** | `0.789` | `0.757` |
| `nell_dbpedia` | CommonKG | `8.0` | `0.780` | `1.000` | `0.475` | **`0.644`** | `0.644` | `0.758` |
| **Macro Avg (`6` Tracks)** | — | — | `0.383` | `0.623` | `0.246` | **`0.325`** | `0.352` | `0.499` |
| **Micro Avg (`6` Tracks)** | — | — | — | **`0.937`** | `0.246` | **`0.389`** | — | — |

### Why These Results Occur (Linked Directly to Source Code)

1. **High Precision, Conservative Recall (`Micro P = 0.937`, `Micro R = 0.246`):**
   [`build_local_matching_prompt()`](1_Source/agents/prompts.py#L53-L103) explicitly forbids marking parent/child or sibling concepts as equivalent, and [`apply_confidence_gate()`](1_Source/agents/matcher.py#L37-L55) turns any confidence below $\tau^*$ (or invalid parse) into `uncertain` (`pred_relation=0`) rather than forcing a guess.
2. **Candidate Retrieval Bottleneck (`CandRec@25 = 0.060` on `ncit_doid` vs. `0.780` on `nell_dbpedia`):**
   [`VectorStore.query()`](1_Source/core/vector_store.py#L25-L35) and Stage 7/9 pruning ([`local_pipeline.py:L521-L544`](1_Source/application/local_pipeline.py#L521-L544), [`L650-L676`](1_Source/application/local_pipeline.py#L650-L676)) discard every pair outside `top_k=25`. On `ncit_doid`, `94%` of true positives never reach the LLM.
3. **Unaligned Independent `Node2Vec` Subspaces:**
   In Stage 6 ([`local_pipeline.py:L495-L510`](1_Source/application/local_pipeline.py#L495-L510)), [`compute_combined_embeddings()`](1_Source/core/embeddings.py#L77-L89) trains [`Node2Vec.fit()`](1_Source/adapters/embeddings/node2vec_py313.py#L170-L231) independently for `src_ids` and `tgt_ids`. On hierarchical biomedical graphs (`mouse_human`, `ncit_doid`, `envo_sweet`), those unaligned `128-d` vectors distort `896-d` cosine ranking; on flat `0`-edge KG tracks (`yago_wikidata`, `nell_dbpedia`), `Node2Vec` emits exact zeros, leaving `768-d` `SciBERT` cosine geometry clean.
4. **Calibration Tie-Fallback (`τ* = 9.5`) & Refinement Neutrality (`ΔF1 = 0.000`):**
   - In [`calibrate_confidence_threshold()`](1_Source/evaluation/calibration.py#L84-L101), descending iteration over thresholds means zero/tied calibration F1 defaults to `9.5`, suppressing valid `conf = 8.0` matches (`Raw F1 = 0.0952` -> `Calibrated F1 = 0.000` on `ncit_doid`).
   - [`offline_refine()`](1_Source/core/refinement.py#L42-L96) and [`online_refine()`](1_Source/core/refinement.py#L99-L169) (invoked in [`local_pipeline.py:L695-L726`](1_Source/application/local_pipeline.py#L695-L726)) act as structural consistency guards rather than semantic matchers, yielding `ΔF1 = 0.000` in Mode `D` ablations.
