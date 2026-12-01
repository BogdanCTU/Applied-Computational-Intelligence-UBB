# DEVELOPMENT.md — KROMA Local Implementation Log

## 1. Phase 1: Upstream Audit & Compatibility Analysis

Reference baseline: `ORIGINAL_KROMA_READONLY/` (127 files). Pre- and post-implementation SHA-256 manifests are stored in `4_TemporalCache/logs/original_kroma_sha256_before.txt` and `4_TemporalCache/logs/original_kroma_sha256_after.txt`, verified with `diff -u` returning 0 differences across all 127 files.

### Paper vs. Upstream Code Discrepancies
1. **Confidence threshold (`tau = 8.5`)**: Paper Sections 1, 6.1, and Appendix C state that KROMA accepts predictions only when self-reported confidence exceeds `8.5` (routing uncertain pairs to expert review), whereas upstream `agents/inference.py` set `accept = True` unless `--active_learning` was passed. **Decision**: Enforce `tau = 8.5` by default in CLI and GUI while preserving `--active_learning`.
2. **Temperature (`0.3`)**: Paper Section 6.1 specifies `temperature = 0.3` for reproducibility, whereas upstream `ModelArguments.temperature` defaulted to `0.7`. **Decision**: Default to `0.3`.
3. **Few-shot demonstrations**: Upstream `pipeline.py` sampled from `self.predictions.rows` (evaluated test pairs) using `true_relation` with inverted label wording (`true_relation == 0` -> `"are related."`). **Decision (scientific-integrity fix)**: Sample demonstrations from an independent held-out `demo_pool` disjoint from evaluation pairs, and fix `"are related."` to `label == 1`.
4. **VectorStore dimensionality**: Upstream `pipeline.py` indexed 896-d concatenated SciBERT + Node2Vec vectors in `VectorStore`, then queried with raw 768-d SciBERT vectors. **Decision**: Query `VectorStore` with the candidate node's 896-d combined vector while computing pair text cosine similarity on 768-d SciBERT vectors.
5. **Keying, child-map & `dictionary.json` bugs**: Upstream `builder.py` passed `{'parent': pm1, 'child': pm1}` (duplicating `pm1` as child map) and mixed `(code, uri)` tuples with `code` strings across `loader.py`, `builder.py`, and `pipeline.py`. Upstream `dictionary.json` contained a trailing comma. Upstream `node2vec.py` passed `(code, uri)` tuples directly to `nx.DiGraph`, causing `np.random.choice(walk_options)` to fail with `ValueError: a must be 1-dimensional`. **Decision**: Fix minimally in `1_SourceCode/` while preserving upstream algorithms.
6. **API metrics key mismatch**: Upstream `agents/inference.py` emitted `"api_calls"` whereas `MetricsListener` and `api_cost` expected `"api_call_cnt"` and `"token_count"`. **Decision**: Emit consistent keys.
7. **Debate prompts & reasoning**: Upstream `build_task_prompt` ignored `reasoning=True` instead of selecting `TASK_REASONING_PROMPT`, and debate JSONLs omitted top-level `agent_type`/`agent_name`. **Decision**: Wire `reasoning=True` to `TASK_REASONING_PROMPT`, support debate configs cleanly, and tolerate `<output_tag>`/`<ans>` in response parsing without altering prompt wording.

### Change Classification
1. **Local inference adaptation**: `OllamaProvider` (`http://localhost:11434`), health check, `/api/show` strict `<= 4,000,000,000` parameter verification, `<think>`-safe parsing, malformed-response safety.
2. **Offline resource adaptation**: Cached SciBERT (`4_TemporalCache/models/scibert/`) and NLTK `words` (`4_TemporalCache/models/nltk_data/`), local dictionaries & SPARQL/ConceptNet snapshots (`2_Database/`), `KROMA_OFFLINE=1` default.
3. **Python/platform compatibility**: Python `>=3.13,<3.14`, `setuptools>=68,<81` pin for upstream `node2vec`, CWD-independent `paths.py`, MPS/CUDA/CPU selection, mini-batched SciBERT encoding (`batch_size=64`).
4. **Project restructuring**: 5-directory layout (`1_SourceCode/`, `2_Database/`, `3_Tests/`, `4_TemporalCache/`, `5_Build/`) and immutable run provenance (`provenance.py`).
5. **GUI implementation**: Stdlib `ThreadingHTTPServer` web interface (`1_SourceCode/gui/`).
6. **Minor engineering or correctness improvement**: Fixing `dictionary.json`, `VectorStore` query shape, `pm/cm` child map, tuple/string key alignment, `node2vec` node stringification, independent `demo_pool`, metric keys, `RLock` in `GuiRunManager`, and `sys.dont_write_bytecode = True` in compatibility tests.

---

## 2. Component Comparison Table

| Component | Original KROMA | Local KROMA | Modification reason |
|---|---|---|---|
| `algorithms/refinement.py` | `offline_refine`, `online_refine` | Copied verbatim | Preserve exact bisimilarity refinement |
| `algorithms/utils.py` | `compute_node_ranks`, `merge_graphs` | Copied verbatim | Preserve exact DAG rank & merge semantics |
| `algorithms/node2vec.py` | `Node2Vec` (`128d, 30w, 200n`) | Copied + `str(u)` graph nodes & empty-graph guard | Prevent tuple-node 2D array error in `np.random.choice` |
| `metrics/scoring.py` | `calculate_metrics` | Copied + `confusion_counts` helper | Add TP/FP/FN/TN reporting without altering P/R/F1 |
| `retrieval/vector_store.py` | `VectorStore` cosine top-k | Copied + zero-norm division guard | Prevent NaN on zero structural vectors |
| `tasks/prompts/templates.py` | `SYSTEM_PROMPT`, `TASK_PROMPT`, `TASK_REASONING_PROMPT`, `ROUND_PROMPT`, `LAST_ROUND_PROMPT` | Copied verbatim | Preserve exact upstream prompt wording |
| `tasks/prompts/builders.py` | `build_task_prompt`, `build_round_prompt`, `build_last_round_prompt` | Copied + wire `reasoning=True` to `TASK_REASONING_PROMPT` | Enable reasoning template cleanly |
| `tasks/query_engine.py` | `DictionaryStrategy`, `SparqlStrategy`, `OntologyStrategy`, `ConceptNetStrategy` | Adapted with local `2_Database/knowledge/` snapshots & `KROMA_OFFLINE` | Support offline execution without removing strategies |
| `tasks/builder.py` | `build_ontology_matching_task` | Fixed `pm/cm` child map + added disjoint `demo_pool` | Fix bug & eliminate test-label leakage |
| `agents/utils.py` | `extract_yes_no`, `extract_confidence`, `majority_vote` | Added `parse_llm_decision` (`<think>` strip) & `evaluate_decision` (`tau=8.5`) | Enforce confidence threshold & malformed safety |
| `agents/inference.py` | `SingleModelInference`, `DebateInference` | Fixed metric keys (`api_call_cnt`, `token_count`) & threshold return | Accurate token accounting & expert-review routing |
| `model_providers/embedding_providers.py` | `HFEmbeddingProvider` (SciBERT CLS), `STEmbeddingProvider` | Added `4_TemporalCache/models/` offline load, MPS/CPU, `batch_size=64` | Offline execution & avoid OOM on >10K concepts |
| `model_providers/ollama_provider.py` | *(none — OpenAI/TogetherAI only)* | New `OllamaProvider` + `inspect_ollama_model` (`<=4B` enforcement) | Replace cloud APIs with verified local Ollama inference |
| `pipeline.py` & `cli.py` | `MatchingRun` & `kroma run` | Adapted for Ollama, 5-dir paths, caching, ablations, GUI callbacks | Unified CLI/GUI execution & reproducibility |
| `gui/` | *(none)* | New stdlib `ThreadingHTTPServer` web GUI (`127.0.0.1:8765`) | Minimal cross-platform academic GUI |

---

## 3. Automated Test Results

Command: `.venv/bin/pytest 3_Tests -v`
Result: **25 passed in 4.86s** (0 failures, 0 skipped):
- `3_Tests/compatibility/test_upstream_compatibility.py`: 1 passed (verifies `offline_refine`, `online_refine`, `compute_node_ranks`, `merge_graphs`, `calculate_metrics`, `extract_yes_no`, `extract_confidence`, and prompt templates match `ORIGINAL_KROMA_READONLY/`).
- `3_Tests/unit/`: 21 passed (strict 4B verification, malformed/ambiguous rejection, `8.4`/`8.5` threshold boundaries, Node2Vec+VectorStore 896-d alignment, independent `demo_pool` isolation, portable paths, and ported upstream tests).
- `3_Tests/integration/`: 3 passed (`MatchingRun` 4-phase order with socket guard blocking non-localhost connections, `no_kr`/`no_refinement` ablations, 2-agent debate, and live `ThreadingHTTPServer` GUI API + CSV export).

---

## 4. Actual Execution Results (Live Local Ollama, `KROMA_OFFLINE=1`, `τ = 8.5`)

### Demonstration Dataset (`demo_small`, 12 evaluation pairs)
| Run | Model | Pairs | Precision | Recall | F1 | TP / FP / FN / TN | Expert Reviews | Calls | Tokens (In / Out) | Time |
|---|---|---:|---:|---:|---:|---|---:|---:|---|---:|
| Full KROMA | `qwen2.5:3b` | 12 | 1.0000 | 1.0000 | **1.0000** | 6 / 0 / 0 / 6 | 2 | 12 | 7,559 / 328 | 26.91s |
| Full KROMA | `deepseek-r1:1.5b` | 12 | 1.0000 | 0.1667 | **0.2857** | 1 / 0 / 5 / 6 | 11 | 12 | 7,442 / 5,483 | 80.25s |
| 2-Agent Debate (3R) | `qwen2.5:3b` + `deepseek-r1:1.5b` | 4 | 0.0000 | 0.0000 | **0.0000** | 0 / 0 / 2 / 2 | 4 | 24 | 12,096 / 6,270 | 93.47s |
| Live GUI Run | `qwen2.5:3b` | 4 | 1.0000 | 0.5000 | **0.6667** | 1 / 0 / 1 / 2 | 0 | 4 | 2,522 / 61 | 8.48s |

### Six OAEI Benchmark Tracks (`qwen2.5:3b`, `τ = 8.5`, `--max-pairs 40`)
| Track | Variant | Eval Pairs (Total Pool) | Precision | Recall | F1 | TP / FP / FN / TN | Expert Reviews | Tokens (In / Out) | Time |
|---|---|---|---:|---:|---:|---|---:|---|---:|
| `mouse_human` | Full KROMA | 40 (1,000) | 0.9444 | 0.7727 | **0.8500** | 17 / 1 / 5 / 17 | 3 | 28,197 / 1,578 | 132.61s |
| `mouse_human` | No Knowledge Retrieval (`kroma_nkr`) | 40 (1,000) | 0.6000 | 0.2727 | **0.3750** | 6 / 4 / 16 / 14 | 18 | 23,000 / 1,574 | 121.13s |
| `mouse_human` | No Ontology Refinement (`kroma_nr`) | 40 (1,000) | 0.8462 | 0.5000 | **0.6286** | 11 / 2 / 11 / 16 | 6 | 28,086 / 1,982 | 133.46s |
| `ncit_doid` | Full KROMA | 40 (1,000) | 0.9231 | 0.5455 | **0.6857** | 12 / 1 / 10 / 17 | 3 | 30,716 / 964 | 153.09s |
| `envo_sweet` | Full KROMA | 40 (1,000) | 0.8421 | 0.7273 | **0.7805** | 16 / 3 / 6 / 15 | 13 | 25,980 / 1,885 | 171.00s |
| `mi_matonto` | Full KROMA | 40 (588) | 0.9375 | 0.6250 | **0.7500** | 15 / 1 / 9 / 15 | 13 | 24,944 / 1,961 | 131.87s |
| `nell_dbpedia` | Full KROMA | 40 (242) | 0.9375 | 0.8824 | **0.9091** | 15 / 1 / 2 / 22 | 10 | 24,559 / 1,092 | 118.82s |
| `yago_wikidata` | Full KROMA | 40 (592) | 1.0000 | 0.7083 | **0.8293** | 17 / 0 / 7 / 16 | 11 | 24,570 / 1,006 | 144.50s |

### Live GUI Verification
- Launched `gui.server` on `127.0.0.1:8766`, verified `GET /`, `GET /api/models` (`qwen2.5:3b` & `deepseek-r1:1.5b` eligible; `qwen3.5:4b*`, `gemma4:12b`, and embedding models excluded), `GET /api/datasets` (all 7 datasets ready), `POST /api/runs` (`demo_small`, 4 pairs), concurrent-job HTTP `409` rejection, polling to `completed`, and `GET /api/runs/<id>/export.csv` (5 CSV rows including header).

---

## 5. Remaining Limitations

1. **ConceptNet HTTP 502**: Upstream `https://api.conceptnet.io` returned `HTTP 502 Bad Gateway` during provisioning, leaving `2_Database/knowledge/conceptnet_snapshot.jsonl` empty.
2. **DBpedia SPARQL `skos:altLabel`**: Provisioning queries against `https://dbpedia.org/sparql` returned 0 `skos:altLabel` entries for the sampled `nell_dbpedia` classes (`dbpedia_sparql.jsonl` is empty; local `dbpedia_dict.jsonl` still supplies labels and hierarchy).
3. **Sampled OAEI slices**: Due to local single-machine LLM inference latency (~2–3.5s/pair on 3B models), all 6 OAEI tracks and ablations were evaluated on 40-pair slices (`--max-pairs 40`) rather than full 1,000-pair splits. Full-split execution is supported by omitting `--max-pairs`.
4. **Reasoning model truncation**: On `deepseek-r1:1.5b`, verbose `<think>` chains exceeded `max_tokens=1024` in 11/12 `demo_small` cases; those truncated responses were safely gated to `uncertain` (`expert_review=True`).
