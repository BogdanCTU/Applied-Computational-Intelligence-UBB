# DEVELOPMENT.md — KROMA Local Change Log & Results

## 1. Upstream Comparison (`kroma-main-original/`)

The original KROMA repository is preserved read-only under `kroma-main-original/` (130 files) for comparison and compatibility tests.

### Paper vs. Original Code Differences Fixed in Local Adaptation

1. **Confidence threshold (`tau = 8.5`)**: The paper states that predictions are accepted only when confidence exceeds `8.5` (sending uncertain pairs to expert review), whereas the original `agents/inference.py` set `accept = True` unless `--active_learning` was used. **Fix**: Enforce `tau = 8.5` (`>= 8.5`) by default in both CLI and GUI while keeping `--active_learning`.
2. **Temperature (`0.3`)**: The paper uses `temperature = 0.3`, while the original `ModelArguments.temperature` defaulted to `0.7`. **Fix**: Default to `0.3`.
3. **Few-shot example isolation**: The original `pipeline.py` sampled few-shot examples from `self.predictions.rows` (already scored test pairs) using `true_relation` and inverted `"are related."` onto `true_relation == 0`. **Fix**: Sample few-shot examples from a separate `demo_pool` disjoint from evaluation pairs, and map `"are related."` to label `1`.
4. **VectorStore dimensions**: The original `pipeline.py` stored 896-d concatenated SciBERT + Node2Vec vectors in `VectorStore`, then queried with 768-d SciBERT vectors. **Fix**: Query `VectorStore` with the 896-d combined vector while computing pair text similarity on 768-d SciBERT vectors.
5. **Parent/child maps, tuple keys, and `dictionary.json`**: The original `builder.py` passed `{'parent': pm1, 'child': pm1}` (duplicating `pm1` as the child map) and mixed `(code, uri)` tuples with string codes. The original `dictionary.json` also had a trailing comma, and `node2vec.py` passed tuple keys directly to `nx.DiGraph`, causing `np.random.choice` to fail with `ValueError: a must be 1-dimensional`. **Fix**: Build separate parent/child maps, fix `dictionary.json`, and convert graph nodes with `str(u)` in `node2vec.py`.
6. **API metric keys**: Original `agents/inference.py` used `"api_calls"`, whereas `MetricsListener` and `api_cost` expected `"api_call_cnt"` and `"token_count"`. **Fix**: Emit consistent metric keys.
7. **Reasoning and debate prompts**: Original `build_task_prompt` ignored `reasoning=True`, and debate configs omitted top-level `agent_type`/`agent_name`. **Fix**: Select `TASK_REASONING_PROMPT` when `reasoning=True`, support multi-agent debate configs cleanly, and accept `<output_tag>`/`<ans>` tags during parsing without changing the original prompt wording.

### Summary of Local Additions

- **Local Ollama backend**: Added `OllamaProvider` (`http://localhost:11434`), health checks, `/api/show` strict `<= 4,000,000,000` parameter verification, `<think>`-safe parsing, and safe handling of malformed replies.
- **Offline resources**: Cached SciBERT (`4_TemporalCache/models/scibert/`), NLTK `words` (`4_TemporalCache/models/nltk_data/`), local dictionaries, and SPARQL/ConceptNet snapshots (`2_Database/`), with `KROMA_OFFLINE=1` by default.
- **Python 3.13 & portability**: Added Python `>=3.13,<3.14` support, CWD-independent `paths.py`, CUDA/MPS/CPU device selection, and batched SciBERT encoding (`batch_size=64`).
- **Project structure & provenance**: Organized into 5 directories (`1_SourceCode/`, `2_Database/`, `3_Tests/`, `4_TemporalCache/`, `5_Build/`) with SHA-256 source checksums and run signatures (`provenance.py`).
- **Web GUI**: Added a standard-library `ThreadingHTTPServer` interface under `1_SourceCode/gui/`.

---

## 2. Component Comparison Table

| Component | Original KROMA | Local KROMA | Reason |
|---|---|---|---|
| `algorithms/refinement.py` | `offline_refine`, `online_refine` | Kept identical | Preserve bisimilarity refinement |
| `algorithms/utils.py` | `compute_node_ranks`, `merge_graphs` | Kept identical | Preserve DAG rank & merge behavior |
| `algorithms/node2vec.py` | `Node2Vec` (`128d, 30w, 200n`) | Added `str(u)` node conversion & empty-graph guard | Fix NumPy 2D array error on tuple keys |
| `metrics/scoring.py` | `calculate_metrics` | Added `confusion_counts` helper | Report TP/FP/FN/TN cleanly |
| `retrieval/vector_store.py` | `VectorStore` cosine top-k | Added zero-norm guard | Avoid NaN on zero structural vectors |
| `tasks/prompts/templates.py` | All 5 prompt templates | Kept identical | Preserve original prompt wording |
| `tasks/prompts/builders.py` | `build_task_prompt`, round builders | Wired `reasoning=True` to `TASK_REASONING_PROMPT` | Enable reasoning template properly |
| `tasks/query_engine.py` | Dictionary, SPARQL, Ontology, ConceptNet | Added local `2_Database/knowledge/` snapshots & `KROMA_OFFLINE` | Support offline execution |
| `tasks/builder.py` | `build_ontology_matching_task` | Fixed `pm/cm` child map + separate `demo_pool` | Fix bug & prevent test-label leakage |
| `agents/utils.py` | `extract_yes_no`, `extract_confidence`, `majority_vote` | Added `parse_llm_decision` (`<think>` strip) & `evaluate_decision` (`tau=8.5`) | Enforce confidence cutoff & safe parsing |
| `agents/inference.py` | `SingleModelInference`, `DebateInference` | Fixed metric keys (`api_call_cnt`, `token_count`) & threshold return | Accurate token counts & review routing |
| `model_providers/embedding_providers.py` | `HFEmbeddingProvider` (SciBERT CLS), `STEmbeddingProvider` | Added `4_TemporalCache/models/` offline load, MPS/CPU, `batch_size=64` | Offline loading & lower memory use |
| `model_providers/ollama_provider.py` | *(none — OpenAI/TogetherAI only)* | Added `OllamaProvider` + `inspect_ollama_model` (`<=4B`) | Verified local Ollama inference |
| `pipeline.py` & `cli.py` | `MatchingRun` & `kroma run` | Adapted for Ollama, 5-dir paths, caching, ablations, GUI callbacks | Unified CLI/GUI execution |
| `gui/` | *(none)* | Added stdlib `ThreadingHTTPServer` web GUI (`127.0.0.1:8765`) | Cross-platform browser UI |

---

## 3. Automated Test Results

Running `.\.venv\Scripts\python.exe -m pytest -q` passes **25 tests** (0 failures, 0 skipped):
- `3_Tests/compatibility/test_upstream_compatibility.py` (1 test): Verifies `offline_refine`, `online_refine`, `compute_node_ranks`, `merge_graphs`, `calculate_metrics`, `extract_yes_no`, `extract_confidence`, and prompt templates match `kroma-main-original/src/`.
- `3_Tests/unit/` (21 tests): Covers `<=4B` model enforcement, malformed/ambiguous reply handling, `8.4`/`8.5` threshold boundaries, Node2Vec + `VectorStore` 896-d alignment, separate `demo_pool` isolation, portable paths, and ported upstream tests.
- `3_Tests/integration/` (3 tests): Covers `MatchingRun` phase order with non-localhost TCP blocked, `no_kr`/`no_refinement` ablations, 2-agent debate call counts, and live `ThreadingHTTPServer` GUI endpoints + CSV export.

---

## 4. Execution Results (`KROMA_OFFLINE=1`, `tau = 8.5`)

### Windows `5_Build/` Saved Runs (`demo_small`, 12 evaluation pairs)
These two runs are saved under `5_Build/` and `4_TemporalCache/checkpoints/`:

| Run | Model (Verified Params) | Pairs | Precision | Recall | F1 | TP / FP / FN / TN | Expert Reviews | Calls | Tokens (In / Out) | Time |
|---|---|---:|---:|---:|---:|---|---:|---:|---|---:|
| Full KROMA | `qwen2.5:3b` (3.09B) | 12 | 1.0000 | 0.5000 | **0.6667** | 3 / 0 / 3 / 6 | 1 | 12 | 7,572 / 514 | 18.27s |
| Full KROMA | `phi4-mini:latest` (3.84B) | 12 | 0.8571 | 1.0000 | **0.9231** | 6 / 1 / 0 / 5 | 0 | 12 | 7,308 / 175 | 9.64s |

### Earlier macOS Development Runs (`demo_small` and 40-pair OAEI slices)
Recorded during earlier macOS development (summary logs only; raw artifacts are not in `5_Build/`):

| Dataset | Variant / Model | Pairs (Pool) | Precision | Recall | F1 | TP / FP / FN / TN | Expert Reviews | Tokens (In / Out) | Time |
|---|---|---:|---:|---:|---:|---|---:|---|---:|
| `demo_small` | Full (`qwen2.5:3b`) | 12 (12) | 1.0000 | 1.0000 | **1.0000** | 6 / 0 / 0 / 6 | 2 | 7,559 / 328 | 26.91s |
| `demo_small` | Full (`deepseek-r1:1.5b`) | 12 (12) | 1.0000 | 0.1667 | **0.2857** | 1 / 0 / 5 / 6 | 11 | 7,442 / 5,483 | 80.25s |
| `demo_small` | 2-Agent Debate 3R (`qwen2.5:3b` + `deepseek-r1:1.5b`) | 4 (12) | 0.0000 | 0.0000 | **0.0000** | 0 / 0 / 2 / 2 | 4 | 12,096 / 6,270 | 93.47s |
| `demo_small` | Live GUI (`qwen2.5:3b`) | 4 (12) | 1.0000 | 0.5000 | **0.6667** | 1 / 0 / 1 / 2 | 0 | 2,522 / 61 | 8.48s |
| `mouse_human` | Full (`qwen2.5:3b`) | 40 (1,000) | 0.9444 | 0.7727 | **0.8500** | 17 / 1 / 5 / 17 | 3 | 28,197 / 1,578 | 132.61s |
| `mouse_human` | No Retrieval (`kroma_nkr`) | 40 (1,000) | 0.6000 | 0.2727 | **0.3750** | 6 / 4 / 16 / 14 | 18 | 23,000 / 1,574 | 121.13s |
| `mouse_human` | No Refinement (`kroma_nr`) | 40 (1,000) | 0.8462 | 0.5000 | **0.6286** | 11 / 2 / 11 / 16 | 6 | 28,086 / 1,982 | 133.46s |
| `ncit_doid` | Full (`qwen2.5:3b`) | 40 (1,000) | 0.9231 | 0.5455 | **0.6857** | 12 / 1 / 10 / 17 | 3 | 30,716 / 964 | 153.09s |
| `envo_sweet` | Full (`qwen2.5:3b`) | 40 (1,000) | 0.8421 | 0.7273 | **0.7805** | 16 / 3 / 6 / 15 | 13 | 25,980 / 1,885 | 171.00s |
| `mi_matonto` | Full (`qwen2.5:3b`) | 40 (588) | 0.9375 | 0.6250 | **0.7500** | 15 / 1 / 9 / 15 | 13 | 24,944 / 1,961 | 131.87s |
| `nell_dbpedia` | Full (`qwen2.5:3b`) | 40 (242) | 0.9375 | 0.8824 | **0.9091** | 15 / 1 / 2 / 22 | 10 | 24,559 / 1,092 | 118.82s |
| `yago_wikidata` | Full (`qwen2.5:3b`) | 40 (592) | 1.0000 | 0.7083 | **0.8293** | 17 / 0 / 7 / 16 | 11 | 24,570 / 1,006 | 144.50s |

---

## 5. Known Limitations

1. **Empty ConceptNet snapshot**: `https://api.conceptnet.io` returned `HTTP 502 Bad Gateway` during provisioning, leaving `2_Database/knowledge/conceptnet_snapshot.jsonl` empty.
2. **Empty DBpedia SPARQL snapshot**: Provisioning queries against `https://dbpedia.org/sparql` returned 0 `skos:altLabel` entries for the sampled `nell_dbpedia` classes (`dbpedia_sparql.jsonl` is empty; `dbpedia_dict.jsonl` still supplies labels).
3. **40-pair OAEI slices**: Because local 3B LLM inference takes ~2–3.5s per pair on a single machine, the 6 OAEI tracks and ablations were tested on 40-pair slices (`--max-pairs 40`). Omitting `--max-pairs` runs the full split.
4. **Reasoning model truncation**: On `deepseek-r1:1.5b`, long `<think>` chains exceeded `max_tokens=1024` in 11/12 `demo_small` pairs; those truncated replies were safely marked `uncertain` (`expert_review=True`).
