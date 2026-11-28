# KROMA Implementation Assessment

**Assessment Date:** 2026-11-28  
**Target Environment:** macOS `arm64`, Python 3.13.16, project-local `.venv`, local Ollama (`http://localhost:11434`)  
**Reference Paper:** *KROMA: Ontology Matching with Knowledge Retrieval and Large Language Models* (`full.pdf`, ISWC 2025)

---

## 1. Original Architecture Overview

The original KROMA repository is packaged as `src/kroma/` (entry points `main.py` and `kroma.cli:main`) with static HTML documentation in `docs/`, experiment configs in `experiments/configs/`, and two pytest suites in `tests/`.

### Core Package Layout (`src/kroma/`)

- **`cli.py` & `main.py`**: Parses `--method_config`, `--llm`, `--size`, `--reasoning`, `--baseline`, `--active_learning`, `--compare_models`, `--bisim`, and `--debate`, then delegates to `MatchingRun(args).execute()`.
- **`pipeline.py` (`MatchingRun`)**: Template-method orchestrator with `prepare()`, `score_pairs()`, and `finish()`:
  - Loads method config (`experiments/configs/method/<llm>/<method_config>.jsonl`), dataset config (`experiments/configs/datasets/<task>.json`), and all dictionary caches from `experiments/configs/dictionary.json`.
  - Opens resumable `PredictionRepository` (`results/<mode>/<task>/<agent>_<task>.jsonl`) and `ReviewRepository` (`reviews/baseline/<subtask>/expert_queries.csv`).
  - Loads alignments (`CsvAlignmentLoader`), samples pairs (`build_ontology_matching_task`), merges source and target graphs (`merge_graphs`), computes node ranks (`compute_node_ranks`), runs initial `offline_refine`, builds combined SciBERT + Node2Vec vectors (`compute_combined_embeddings`), and populates two `VectorStore` instances.
  - Iterates over sampled pairs, checks resume cache, retrieves RAG neighbors, invokes `agent_inference`, records predictions, calls `online_refine`, triggers periodic `offline_refine` every `OFFLINE_REFINE_EVERY = 5` pairs, and emits `.metrics.json` with `api_cost(...)`.
- **`tasks/`**:
  - `loader.py`: `CsvAlignmentLoader` (handles `ncit-doid` `tgt_cands` format and generic `source,source_uri,target,target_uri,Relation` CSVs) and `OwlOntologyLoader` (RDFLib XML parser, unused by CLI).
  - `builder.py`: `build_ontology_matching_task` and `build_parent_child_map`.
  - `query_engine.py` & `query_templates.py`: Pluggable context enrichment (`DictionaryStrategy`, `SparqlStrategy` for NCIT/DOID/DBpedia, `OntologyStrategy`, `ConceptNetStrategy`, extensible via `register_query_strategy`).
  - `prompts/`: `templates.py` and `builders.py` constructing `<answer>Yes/No</answer>` and `<confidence>0-10</confidence>` prompts (plus shadowed legacy `tasks/prompts.py`).
- **`agents/`**:
  - `factory.py`: `create_agents`, `create_agents_from_config`.
  - `inference.py` & `prompter.py`: `InferenceStrategy` (`SingleModelInference`, `DebateInference`), `_run_rounds`, and `infer()`.
  - `utils.py`: `extract_yes_no`, `extract_confidence`, `majority_vote`, `active_learning_score`, `simple_match`.
- **`inference/` & `model_providers/`**:
  - `inference/factory.py`: `CHAT_BACKENDS` (`openai`, `togetherai`, extensible via `register_chat_backend`) and `EMBED_BACKENDS` (`huggingface`, `sentence-transformers`, extensible via `register_embedding_backend`).
  - `base_model.py`: `BaseModel` (with `@retry` transient error backoff, conversation truncation, token/cost tracking) and `BaseEmbeddingModel`.
  - `chat_providers.py`, `embedding_providers.py`, `providers.py`: `OpenAIProvider`, `TogetherProvider`, `HFEmbeddingProvider` (`[CLS]` pooling), `STEmbeddingProvider` (mean pooling).
- **`algorithms/`**:
  - `utils.py`: `compute_node_ranks`, `merge_graphs`.
  - `node2vec.py`: `build_graph`, `train_node2vec`, `get_structural_embeddings`, `combine_embeddings` (`concat` or `weighted_sum`), `compute_combined_embeddings`.
  - `refinement.py`: `offline_refine` and `online_refine`.
- **`retrieval/vector_store.py`**: In-memory NumPy cosine-similarity `VectorStore`.
- **`metrics/scoring.py`, `costs.py`, `observers.py`, `decorators.py`, `repository.py`**: Precision/Recall/F1, USD cost estimation, `MetricsListener`, `@retry`/`@timed`, JSONL/CSV persistence.

---

## 2. Existing Experimental Capabilities

- **Configured Tracks (6 OAEI pairs):** `mouse_human`, `ncit_doid`, `nell_dbpedia`, `yago_wikidata`, `envo_sweet`, `mi_matonto` (plus method configs referencing `mi_emmo` and `omim_ordo` which have no dataset JSONs in `experiments/configs/datasets/`).
- **Configured Model Families:** Method JSONLs exist under `experiments/configs/method/` for `gpt-4o-mini`, `Llama-3.3-70B-Instruct-Turbo-Free`, `Meta-Llama-3.1-70B-Instruct-Turbo`, `Llama-3.2-3B-Instruct-Turbo`, `meta-llama-llama-2-70b-hf`, `DeepSeek-R1-Distill-Llama-70B-free`, `DeepSeek-R1-Distill-Qwen-1.5B`, `gemma-2b-it`, `Mistral-7B-Instruct-v0.3`, and 16 multi-agent debate configs (`2A/4A` x `3R/5R` on 4 tracks).
- **CLI Modes:** Subset sizing (`xsmall` 20% to `full` 100%), `--reasoning`, `--debate`, `--active_learning`, `--baseline`.

---

## 3. Original Model Backends & Local Host Audit

### Original Backends
- **Chat:** `openai` (`OpenAIProvider`, requires `OPENAI_API_KEY`) and `togetherai` (`TogetherProvider`, requires `TOGETHERAI_API_KEY`). No local LLM provider exists in upstream `src/kroma/`.
- **Embeddings:** `huggingface` (`HFEmbeddingProvider`, default `allenai/scibert_scivocab_uncased`) and `sentence-transformers` (`STEmbeddingProvider`). Both run locally via PyTorch/Transformers.

### Local Ollama Server Audit (Inspected 2026-11-28 at `http://localhost:11434`)
| Model Tag | Format / Runner | Actual Parameter Count (`/api/show`) | `<= 4B` Eligible? | Notes |
| :--- | :--- | :--- | :--- | :--- |
| `qwen2.5:3b` | GGUF (`qwen2`, Q4_K_M) | `3,085,938,688` (3.09B) | **YES** | Context 32,768; primary local `<= 4B` model |
| `deepseek-r1:1.5b` | GGUF (`qwen2`, Q4_K_M) | `1,777,088,000` (1.78B) | **YES** | Context 131,072; thinking capability |
| `qwen3.5:4b` | Safetensors (`qwen3_5`, MLX) | `4,538,986,496` (4.54B) | **NO (> 4.0B)** | Tag says `:4b`, actual count is 4.54B; must be rejected by strict `<= 4B` guard |
| `gemma4:12b` | — | ~12B | **NO (> 4.0B)** | Exceeds 4B limit |
| `nomic-embed-text:latest` | Ollama embedding | N/A (embedding model) | Embedding only | Available for Mode G alternative local embedding tests |
| `mxbai-embed-large:latest` | Ollama embedding | N/A (embedding model) | Embedding only | Available for Mode G alternative local embedding tests |

---

## 4. Missing Datasets, External Dependencies & Configuration Gaps

1. **Missing Benchmark Data (`experiments/dataset/`):** None of the OAEI alignment CSVs or `*_dict.jsonl` dictionary caches are included in the repository (gitignored in upstream). Neither sibling directories nor `experiments/dataset/` contain the 6 OAEI tracks.
2. **Invalid `experiments/configs/dictionary.json`:** Line 13 contains a trailing comma (`"matonto": "...",`), causing `json.load` to fail. Furthermore, `MatchingRun._load_configs` eagerly opens all 12 dictionary caches even when running a single track.
3. **Missing `.env` / `.env.example`:** Cloud backends fail immediately if `OPENAI_API_KEY` or `TOGETHERAI_API_KEY` is absent; `inference/factory.py` unconditionally calls `get_env(..., required=True)` for any backend.
4. **External Network Dependencies:** `SparqlStrategy` queries external SPARQL endpoints (`ncit`, `doid`, `dbpedia`, note `nell` is marked `# (not working)` in `constants.py`), `ConceptNetStrategy` calls `http://api.conceptnet.io/c/en/...` and downloads NLTK `words`, and `HFEmbeddingProvider` downloads `allenai/scibert_scivocab_uncased` on first run unless cached locally.

---

## 5. Python 3.13 Compatibility Assessment

- **`pyproject.toml` & `setup.sh`**: Target Python `3.12` (`requires-python = ">=3.12"`, `setup.sh` runs `uv venv --python 3.12`). Core Python syntax in `src/kroma/` uses standard typing, dataclasses, `pathlib`, `re`, and `abc` and is Python 3.13 compatible.
- **`requirements.txt` portability issues**: Contains Linux-specific `nvidia-*-cu12` and `triton==3.3.1` pins (incompatible with macOS `arm64`), includes `faiss-cpu` (unused in `src/`), and omits `openai`, `node2vec`, and `pyyaml`.
- **`node2vec` / `gensim` risk on Python 3.13**: `node2vec` relies on `gensim`, which frequently lacks prebuilt wheels or hits NumPy/SciPy/C-extension build failures on Python 3.13. A faithful Grover & Leskovec (2016) PyTorch Skip-Gram + 2nd-order biased random walk fallback must be prepared if `node2vec` cannot install/import on Python 3.13.

---

## 6. Component Disposition Matrix

### Components That Should Remain Unchanged (or Preserve Exact API/Algorithms)
- `src/kroma/algorithms/refinement.py` (`offline_refine`, `online_refine`) — preserve core bisimilarity refinement implementation.
- `src/kroma/algorithms/utils.py` (`compute_node_ranks`, `merge_graphs`) — preserve original graph utilities.
- `src/kroma/metrics/scoring.py` (`calculate_metrics`) — preserve P/R/F1 definition.
- `src/kroma/costs.py` (`api_cost`, `PRICES`) — preserve cost accounting.
- `src/kroma/retrieval/vector_store.py` (`VectorStore`) — preserve cosine similarity store.
- `src/kroma/tasks/loader.py`, `src/kroma/tasks/query_engine.py`, `src/kroma/tasks/query_templates.py`, `src/kroma/model_providers/providers.py`, `src/kroma/model_providers/chat_providers.py`, `src/kroma/model_providers/embedding_providers.py`, `src/kroma/model_providers/base_model.py`, `src/kroma/agents/utils.py`, `src/kroma/cli.py`, `main.py` — preserve original classes, signatures, and behavior.

### Components Requiring Minimal Compatibility Fixes
- `pyproject.toml`, `requirements.txt`, `setup.sh`: Python 3.13 compatibility, cross-platform dependencies, `pyyaml`, and `1_Source` test/CLI wiring.
- `experiments/configs/dictionary.json`: Fix trailing comma JSON syntax error.
- `src/kroma/config/arguments.py`: Add optional keyword-only/defaulted parameters (`num_ctx`, `timeout`, `max_retries`, `extra_options`) to `ModelArguments` while preserving all existing positional/keyword defaults.
- `src/kroma/inference/factory.py`: Support `requires_api_key = False` on local providers (like Ollama) and optional provider kwargs without changing existing `(backend, model_name)` behavior for `openai` and `togetherai`.
- `src/kroma/observers.py`: Accept both `"api_calls"` and `"api_call_cnt"` and derive `"token_count"` if absent so `MetricsListener` works accurately with `_run_rounds`.
- `src/kroma/algorithms/node2vec.py`: Add clean `ImportError` fallback to Python 3.13 Node2Vec implementation only if upstream `node2vec` cannot be installed/imported on Python 3.13.

### New Modular Extensions (in `1_Source/`, `2_Dataset/`, `3_Temporal/`, `4_Build/`, `5_Documentation/`)
- `1_Source/adapters/ollama/`: Local Ollama `ChatProvider`, `/api/show` parameter-count verification (`<= 4B`), retry/timeout/logging, and strict JSON + fallback XML parser.
- `1_Source/adapters/embeddings/`: Persistent local embedding disk cache and optional Ollama embedding provider (`Mode G`).
- `1_Source/agents/`: 2-hop neighborhood sampler, knowledge enrichment wrapper, strict-schema prompt builder, single-agent & local debate matchers, confidence gating (`8.5` default).
- `1_Source/application/`: Unified YAML/JSON/JSONL config loader, experiment manager (unique IDs, config/model snapshots, checkpoints, resume), full 14-step local KROMA pipeline (preserving original algorithms while fixing candidate-retrieval dimension/key bugs in a clean local runner), and CLI.
- `1_Source/evaluation/`: Candidate-generation vs final-matching evaluator, memory/latency tracker, and paper-vs-local comparison report generator.
- `1_Source/tests/`: Comprehensive unit + mocked + live Ollama integration tests and deterministic mini benchmark validation.
