# KROMA Local — Technical Reference

## 1. Overview

KROMA Local checks whether pairs of concepts from two ontologies refer to the same entity (`1` for match, `0` for no match). It keeps the original KROMA workflow — loading candidate pairs, retrieving context, asking an LLM, and refining an equivalence graph — while replacing cloud API calls with local **Ollama** inference (`<= 4B` parameters).

Original paper: Lam Nguyen, Erika Barcelos, Roger French, and Yinghui Wu, *KROMA: Ontology Matching with Knowledge Retrieval and Large Language Models* (*The Semantic Web — ISWC 2025*, LNCS 16140, pp. 629–649, DOI `10.1007/978-3-032-09527-5_34`). Both the original code and this local adaptation use the CC BY 4.0 license. [Published chapter](https://link.springer.com/chapter/10.1007/978-3-032-09527-5_34) · [arXiv v2](https://arxiv.org/abs/2507.14032v2) · [Original repo](https://github.com/lamng3/kroma) · [Full paper PDF](kroma-main-original/full.pdf) · [License](LICENSE)

---

## 2. Comparison with Original KROMA & Paper

The read-only upstream reference in [`kroma-main-original/`](kroma-main-original/) contains 130 files (paper PDF, source code, configs, scripts, and tests). Out of 42 shared Python modules between `kroma-main-original/src/kroma/` and `1_SourceCode/kroma/`, 23 match identically (after line-ending normalization) and 19 were updated for local execution and bug fixes. `paths.py`, `provenance.py`, and `model_providers/ollama_provider.py` are new local modules.

| Area | Original KROMA | Local KROMA | Why it changed |
|---|---|---|---|
| Entry points & configs | `main.py` and `cli.py` use `experiments/configs/` presets | `kroma.cli` supports both preset configs and `--dataset` / `--model` flags, plus `check-ollama` | Easier local testing and model checks |
| Candidate pools | Paper describes cross-ontology cosine pruning; public runner reads pre-built CSVs | Keeps class-balanced sampling; `provision_resources.py` builds local CSVs; `--max-pairs` limits run length | Works with downloadable OAEI/Bio-ML data |
| Node rank convention | Paper §2 defines rank from leaves; public `compute_node_ranks` computes longest distance from roots | Kept `compute_node_ranks` identical | Matches upstream code behavior |
| Confidence & temperature | Paper uses `tau = 8.5` and `temperature = 0.3`; upstream code defaulted to `0.7` and `accept = True` | Defaults to `temperature = 0.3` and accepts only valid answers with `confidence >= 8.5` | Matches the paper's threshold setup |
| Few-shot examples | Upstream `pipeline.py` sampled from `self.predictions.rows` (test pairs) and flipped `"are related."` onto label `0` | Uses a separate `demo_pool.csv` with zero pair overlap, and fixes `"are related."` onto label `1` | Avoids leaking test labels into prompts |
| Parent/child maps & keys | Upstream `builder.py` passed `pm1` as both parent and child; `dictionary.json` had a trailing comma; `node2vec.py` failed on tuple keys | Separate parent/child maps, valid `dictionary.json`, and `str(u)` nodes in `node2vec.py` | Fixes runtime crashes and missing children |
| VectorStore query size | Upstream stored 896-d vectors in `VectorStore` but queried with 768-d text vectors | Queries `VectorStore` with 896-d combined vectors; exports 768-d text cosine as `similarity` | Restores neighbor retrieval |
| Prompt templates & debate | Templates existed, but `build_task_prompt` ignored `reasoning=True` | Kept prompt text identical; wired `reasoning=True` to `TASK_REASONING_PROMPT`; supports Ollama debate configs | Enables reasoning and multi-agent debate |
| Knowledge lookup | Relied on live SPARQL and ConceptNet calls | Reads local dictionaries and `2_Database/knowledge/` snapshots first; `KROMA_OFFLINE=1` by default | Supports offline runs |
| Chat backend | Hosted TogetherAI / OpenAI APIs | Local Ollama (`<= 4B` verified via `/api/show`); legacy providers kept for compatibility | Free local inference |
| Parsing & stats | Loose tag extractors; `api_calls` key mismatch | Strict `parse_llm_decision` (`<think>` strip), review routing, and consistent `api_call_cnt`/`token_count` | Safe handling of incomplete replies |
| Graph refinement | `offline_refine` and `online_refine` | Kept algorithm code identical; periodic `offline_refine` updates ranks every 5 pairs | Preserves upstream refinement behavior |
| Checkpoints & GUI | CLI only, basic JSONL output | Run signatures, embedding `.npz` caches, checkpoint replay, `5_Build/` reports, and web GUI | Reproducibility and visual inspection |

---

## 3. Source Structure & Config Defaults

### 3.1 Folder Inventory

| Folder | Contents |
|---|---|
| [`1_SourceCode/kroma/`](1_SourceCode/kroma/) | Core Python package (CLI, pipeline, providers, embeddings, retrieval, tasks, refinement, metrics) |
| [`1_SourceCode/gui/`](1_SourceCode/gui/) | Local HTTP server (`server.py`) and static HTML/CSS/JS frontend |
| [`1_SourceCode/configs/`](1_SourceCode/configs/) | 7 dataset JSONs, `dictionary.json`, and 35 Ollama method JSONL presets |
| [`1_SourceCode/scripts/`](1_SourceCode/scripts/) | `provision_resources.py` plus Bash and PowerShell wrappers |
| [`2_Database/`](2_Database/) | Dataset CSVs, raw OWL/RDF ontologies, 14 JSONL dictionaries, 4 knowledge snapshots, and `provenance.json` |
| [`3_Tests/`](3_Tests/) | 9 test files (25 total tests: unit, integration, upstream compatibility) |
| `4_TemporalCache/` | Local SciBERT/NLTK weights, `.npz` embedding caches, checkpoints, and `kroma.log` |
| `5_Build/` | Saved predictions, metrics JSONs, summaries, and expert-review CSVs |
| [`6_Scripts/`](6_Scripts/) | Machine-specific launcher copies (use `.venv` or `1_SourceCode/scripts/` instead) |
| [`kroma-main-original/`](kroma-main-original/) | Read-only upstream KROMA reference |

### 3.2 Default Settings (`kroma/config/constants.py`)

| Setting | Default Value |
|---|---|
| Backend, model, URL | `ollama`, `qwen2.5:3b`, `http://localhost:11434` |
| Parameter limit | `4,000,000,000` (4B) |
| Confidence threshold, temperature, seed | `8.5`, `0.3`, `42` |
| Context length, max tokens, timeout | `4096`, `1024`, `120` s |
| Few-shot examples, RAG neighbors | `5` demos (`N_SHOT_DEMO`), top `3` neighbors per side |
| Offline mode & refinement | `KROMA_OFFLINE=1`, retrieval and refinement both enabled |
| Evaluation sizes | `xsmall` (20%), `small` (40%), `medium` (60%), `large` (80%), `full` (100%) |

---

## 4. End-to-End Pipeline

### 4.1 Architecture

```mermaid
flowchart LR
    CLI["kroma run"] --> Run["MatchingRun"]
    UI["Browser HTML and JS"] --> Server["ThreadingHTTPServer and GuiRunManager"]
    Server --> Run
    Config["Dataset and method configs"] --> Run
    Inputs["CSVs, demos, dictionaries, snapshots"] --> Run
    Models["SciBERT and Node2Vec"] --> Run
    Run <-->|"model check and /api/chat"| Ollama["Local Ollama service"]
    Run <-->|"cache and checkpoint"| Cache["4_TemporalCache"]
    Run --> Build["5_Build outputs"]
    Run -->|"progress callback"| Server
    Server -->|"status, metrics, CSV"| UI
```

### 4.2 Execution Flow

```mermaid
flowchart TD
    Start["Load configs and check Ollama <=4B"] --> Load["Load CSVs, demo pool, and metadata"]
    Load --> Graph["Merge DAGs, compute ranks, replay checkpoint"]
    Graph --> Ret["Load/compute SciBERT + Node2Vec vectors and VectorStores"]
    Ret --> Limit["Apply --size and --max-pairs"]
    Limit --> Next{"Next candidate pair?"}
    Next -->|"yes"| Snapshot["Every 5th pair: run periodic offline_refine"]
    Snapshot --> Reuse{"Reuse checkpoint row?"}
    Reuse -->|"yes"| Append["Update metrics and progress"]
    Reuse -->|"no"| Decide["Build prompt and query Ollama"]
    Decide --> Gate{"Valid and confidence >= 8.5?"}
    Gate -->|"yes"| Online["Run online_refine"]
    Gate -->|"no"| Review["Mark uncertain and queue review"]
    Online --> Persist["Save row to checkpoint"]
    Review --> Persist
    Persist --> Append
    Append --> Next
    Next -->|"no"| Finish["Final offline_refine, metrics, and 5_Build files"]
```

---

## 5. Key Implementation Details

- **Data loading (`tasks/loader.py`, `tasks/builder.py`)**: `CsvAlignmentLoader` builds `(code, uri)` graph nodes and parent-to-child links. For `ncit_doid`, it expands `tgt_cands` lists into candidate pairs. `build_ontology_matching_task()` samples up to `sample_sz` positives and negatives and keeps `demo_pool` separate from evaluation pairs.
- **Embeddings & retrieval (`embedding_providers.py`, `node2vec.py`, `vector_store.py`)**: `HFEmbeddingProvider` loads local SciBERT (`allenai/scibert_scivocab_uncased`) using CLS token pooling (768-d, `batch_size=64`, `max_length=512`) on CUDA, MPS, or CPU. `compute_combined_embeddings()` trains 128-d Node2Vec (`walk_length=30`, `num_walks=200`, `p=1`, `q=1`, `workers=4`, `seed=42`) on the merged graph and concatenates it to **896-d** vectors (using zeros if the graph has no edges). `VectorStore` normalizes vectors (with a zero-norm guard) and returns top-3 cosine neighbors per side.
- **Knowledge lookup (`tasks/query_engine.py`)**: Queries local dictionaries (`2_Database/dictionaries/`), in-memory ontology parent/child maps, local SPARQL snapshots (`ncit_sparql.jsonl`, `doid_sparql.jsonl`, `dbpedia_sparql.jsonl`), and ConceptNet (`conceptnet_snapshot.jsonl`). When `KROMA_OFFLINE=1`, missing snapshot entries return empty lists instead of making network calls.
- **Ollama verification & parsing (`ollama_provider.py`, `agents/utils.py`, `agents/inference.py`)**: `inspect_ollama_model()` checks `POST /api/show` and rejects embedding-only models, unverifiable parameter counts, or counts above `4,000,000,000`. `parse_llm_decision()` removes `<think>...</think>` blocks and checks `<answer>` and `<confidence>` tags. `evaluate_decision()` routes anything malformed, ambiguous, or `< 8.5` to `uncertain` (`pred_relation=0`, `expert_review=True`). In debate mode, `DebateInference` collects valid votes across rounds and averages confidence on the winning side.
- **Refinement & metrics (`algorithms/refinement.py`, `metrics/scoring.py`)**: `online_refine()` merges or splits equivalence classes on accepted predictions and flags rank conflicts for expert review. `calculate_metrics()` computes binary Precision, Recall, F1, and TP/FP/FN/TN (uncertain positives count as false negatives because `pred_relation=0`).
- **Checkpoints & provenance (`provenance.py`, `repository.py`)**: Run signatures use the first 10 hex characters of a SHA-256 hash over run settings. Note that `--no-resume` skips reusing checkpoint rows in `score_pairs()`, while `_open_outputs()` still opens and replays any existing checkpoint with the same signature — use a clean `KROMA_ROOT` or clear checkpoints for isolated repeats.

---

## 6. Datasets and Knowledge Resources

### 6.1 Dataset Sources

| Dataset | Domain & Ontologies | Source Used by Provisioner | Reference Positives | Default Knowledge Sources |
|---|---|---|---:|---|
| `demo_small` | Synthetic biomedical demo | Built-in fixtures in `provision_resources.py` | — | `demo_src`, `demo_tgt`, `ontology` |
| `mouse_human` | Mouse vs. Human anatomy | OAEI 2019 Anatomy archive | 1,516 | `mouse`, `human`, `ontology`, `conceptnet` |
| `ncit_doid` | NCIT vs. DOID diseases | HuggingFace `OAEI-ML/bio-ml` NCIT–DOID + DOID OWL | 3,792 | `ncit_dict`, `doid_dict`, `ontology`, `ncit`, `doid` |
| `nell_dbpedia` | NELL vs. DBpedia | `KnowledgeGraphsDataSet/SmallTestCase` | 129 | `nell`, `dbpedia`, `ontology` |
| `yago_wikidata` | YAGO vs. Wikidata | `YagoWikiData/smallYWtestCase` | 304 | `yago`, `wikidata`, `ontology` |
| `envo_sweet` | ENVO vs. SWEET environment | OAEI 2018 Biodiv archive | 663 | `envo`, `sweet`, `ontology`, `conceptnet` |
| `mi_matonto` | MI vs. MatOnto materials | `OntoAligner/assets/MI-MatOnto` | 302 | `mi`, `matonto`, `ontology`, `conceptnet` |

### 6.2 Loaded Concept, Edge, and Pair Counts

Counts below come from `CsvAlignmentLoader` with each track's dictionaries before evaluation sampling. All 7 `demo_pool.csv` splits have zero pair overlap with their evaluation CSVs.

| Dataset | Source Dict / Nodes / Edges | Target Dict / Nodes / Edges | Eval Pairs (+ / −) | Demo Pairs (+ / −) |
|---|---:|---:|---:|---:|
| `demo_small` | 15 / 15 / 3 | 16 / 16 / 0 | 12 (6 / 6) | 10 (5 / 5) |
| `mouse_human` | 2,739 / 2,739 / 1,807 | 3,299 / 3,299 / 3,761 | 1,000 (500 / 500) | 16 (8 / 8) |
| `ncit_doid` | 508 / 508 / 0 | 14,741 / 14,741 / 17,222 | 1,000 (500 / 500) | 16 (8 / 8) |
| `nell_dbpedia` | 5,187 / 5,188 / 0 | 4,646 / 4,647 / 0 | 242 (121 / 121) | 16 (8 / 8) |
| `yago_wikidata` | 8,368 / 8,368 / 0 | 9,144 / 9,144 / 0 | 592 (296 / 296) | 16 (8 / 8) |
| `envo_sweet` | 7,057 / 7,057 / 8,719 | 4,587 / 4,604 / 5,742 | 1,000 (500 / 500) | 16 (8 / 8) |
| `mi_matonto` | 544 / 544 / 560 | 1,055 / 1,055 / 857 | 588 (294 / 294) | 16 (8 / 8) |

### 6.3 Knowledge Snapshot Status

- **SciBERT & NLTK**: Stored locally in `4_TemporalCache/models/scibert/` and `4_TemporalCache/models/nltk_data/`.
- **NCIT & DOID SPARQL**: Populated (`508` and `14,741` JSONL rows) under `2_Database/knowledge/`.
- **DBpedia SPARQL & ConceptNet**: Both `dbpedia_sparql.jsonl` and `conceptnet_snapshot.jsonl` are 0 bytes (`ConceptNet` returned HTTP 502 and `DBpedia` returned 0 `skos:altLabel` hits during provisioning).

---

## 7. Browser GUI (`1_SourceCode/gui/`)

`gui/server.py` runs Python's `ThreadingHTTPServer` on `127.0.0.1:8765` by default. `GuiRunManager` uses a `threading.RLock()` so only one matching job runs at a time (a second request gets HTTP `409 Conflict`).

| Endpoint | Purpose |
|---|---|
| `GET /`, `GET /index.html`, `GET /static/{styles.css,app.js}` | Serves the web UI |
| `GET /api/models` | Checks Ollama health and lists eligible (`<=4B`) vs. rejected models |
| `GET /api/datasets` | Lists all 7 datasets, concept/pair counts, and knowledge status |
| `POST /api/runs` | Starts a `MatchingRun` job in a background thread (`HTTP 202`, or `409` if busy) |
| `GET /api/runs/current`, `GET /api/runs/<id>` | Returns live phase, progress, logs, pair results, and final summary |
| `GET /api/runs/<id>/export.csv` | Downloads in-memory `pair_results` as CSV |
| `POST /api/runs/<id>/open-folder` | Opens the run's output folder (restricted to `5_Build/`) |

---

## 8. Automated Tests (`3_Tests/`)

The suite contains **25 tests** (21 unit, 3 integration, 1 compatibility):

| Test File | Tests | What it checks |
|---|---:|---|
| [`compatibility/test_upstream_compatibility.py`](3_Tests/compatibility/test_upstream_compatibility.py) | 1 | Matches `offline_refine`, `online_refine`, `compute_node_ranks`, `merge_graphs`, `calculate_metrics`, `extract_yes_no`, `extract_confidence`, and prompt templates against `kroma-main-original/` |
| [`integration/test_pipeline_and_offline.py`](3_Tests/integration/test_pipeline_and_offline.py) | 2 | Verifies pipeline phase order with non-localhost TCP blocked, `no_kr`/`no_refinement` ablations, and 2-agent 3-round debate call counts |
| [`integration/test_gui_server.py`](3_Tests/integration/test_gui_server.py) | 1 | Starts an ephemeral localhost server and tests HTML, `/api/models`, `/api/datasets`, and CSV export |
| [`unit/test_embeddings_and_refinement.py`](3_Tests/unit/test_embeddings_and_refinement.py) | 2 | Checks 896-d vector fusion, `VectorStore`, refinement, and metrics |
| [`unit/test_ollama_provider.py`](3_Tests/unit/test_ollama_provider.py) | 4 | Checks `>4B` rejection (even with `4b` tag), missing param count rejection, embedding-only rejection, and token parsing |
| [`unit/test_parsing_and_thresholds.py`](3_Tests/unit/test_parsing_and_thresholds.py) | 3 | Checks `<think>` stripping, malformed/ambiguous rejection, and `8.4` vs `8.5` threshold boundaries |
| [`unit/test_paths_and_cache.py`](3_Tests/unit/test_paths_and_cache.py) | 2 | Checks CWD-independent path resolution and config-sensitive run signatures |
| [`unit/test_prompts_and_isolation.py`](3_Tests/unit/test_prompts_and_isolation.py) | 2 | Checks prompt selection (`reasoning=False/True`) and disjoint demo pool |
| [`unit/test_upstream_ported.py`](3_Tests/unit/test_upstream_ported.py) | 8 | Ported unit tests for extractors, voting, metrics, CLI flags, dictionary queries, and `api_cost` |

---

## 9. Experimental Results

### 9.1 Windows Saved Runs in `5_Build/` (`demo_small`, 12 pairs, `KROMA_OFFLINE=1`, `tau = 8.5`)

| Run | Model (Verified Params) | Pairs | P | R | F1 | TP / FP / FN / TN | Expert Reviews | Calls | Tokens (In / Out) | Seconds |
|---|---|---:|---:|---:|---:|---|---:|---:|---|---:|
| CLI Full | `qwen2.5:3b` (3.09B) | 12 | 1.0000 | 0.5000 | 0.6667 | 3 / 0 / 3 / 6 | 1 | 12 | 7,572 / 514 | 18.27 |
| CLI Full | `phi4-mini:latest` (3.84B) | 12 | 0.8571 | 1.0000 | 0.9231 | 6 / 1 / 0 / 5 | 0 | 12 | 7,308 / 175 | 9.64 |

### 9.2 Earlier macOS Development Runs (`demo_small` & 40-pair OAEI slices)

| Run / Track | Model / Variant | Pairs (Pool) | P | R | F1 | TP / FP / FN / TN | Expert Reviews | Calls | Tokens (In / Out) | Seconds |
|---|---|---:|---:|---:|---:|---|---:|---:|---|---:|
| CLI demo | `qwen2.5:3b` | 12 (12) | 1.0000 | 1.0000 | 1.0000 | 6 / 0 / 0 / 6 | 2 | 12 | 7,559 / 328 | 26.91 |
| CLI demo | `deepseek-r1:1.5b` | 12 (12) | 1.0000 | 0.1667 | 0.2857 | 1 / 0 / 5 / 6 | 11 | 12 | 7,442 / 5,483 | 80.25 |
| CLI debate 2A 3R | Qwen + DeepSeek | 4 (12) | 0.0000 | 0.0000 | 0.0000 | 0 / 0 / 2 / 2 | 4 | 24 | 12,096 / 6,270 | 93.47 |
| GUI demo slice | `qwen2.5:3b` | 4 (12) | 1.0000 | 0.5000 | 0.6667 | 1 / 0 / 1 / 2 | 0 | 4 | 2,522 / 61 | 8.48 |
| `mouse_human` | Full (`qwen2.5:3b`) | 40 (1,000) | 0.9444 | 0.7727 | 0.8500 | 17 / 1 / 5 / 17 | 3 | — | 28,197 / 1,578 | 132.61 |
| `mouse_human` | No retrieval | 40 (1,000) | 0.6000 | 0.2727 | 0.3750 | 6 / 4 / 16 / 14 | 18 | — | 23,000 / 1,574 | 121.13 |
| `mouse_human` | No refinement | 40 (1,000) | 0.8462 | 0.5000 | 0.6286 | 11 / 2 / 11 / 16 | 6 | — | 28,086 / 1,982 | 133.46 |
| `ncit_doid` | Full (`qwen2.5:3b`) | 40 (1,000) | 0.9231 | 0.5455 | 0.6857 | 12 / 1 / 10 / 17 | 3 | — | 30,716 / 964 | 153.09 |
| `envo_sweet` | Full (`qwen2.5:3b`) | 40 (1,000) | 0.8421 | 0.7273 | 0.7805 | 16 / 3 / 6 / 15 | 13 | — | 25,980 / 1,885 | 171.00 |
| `mi_matonto` | Full (`qwen2.5:3b`) | 40 (588) | 0.9375 | 0.6250 | 0.7500 | 15 / 1 / 9 / 15 | 13 | — | 24,944 / 1,961 | 131.87 |
| `nell_dbpedia` | Full (`qwen2.5:3b`) | 40 (242) | 0.9375 | 0.8824 | 0.9091 | 15 / 1 / 2 / 22 | 10 | — | 24,559 / 1,092 | 118.82 |
| `yago_wikidata` | Full (`qwen2.5:3b`) | 40 (592) | 1.0000 | 0.7083 | 0.8293 | 17 / 0 / 7 / 16 | 11 | — | 24,570 / 1,006 | 144.50 |

---

## 10. Known Limitations

1. **Checkpoint behavior with `--no-resume`**: `--no-resume` skips reusing rows in `score_pairs()`, but preparation still replays and appends to any matching checkpoint file. Always clear old checkpoints or use a fresh `KROMA_ROOT` between independent experiments.
2. **Empty ConceptNet and DBpedia snapshots**: Both `conceptnet_snapshot.jsonl` and `dbpedia_sparql.jsonl` are empty, so those two lookup strategies return empty results in offline mode.
3. **Node2Vec vs. Python 3.13 metadata**: `node2vec==0.5.0` declares `numpy<2` even though Python 3.13 runs `numpy>=2.1`. See [REPRODUCTION.md](REPRODUCTION.md#33-node2vec-and-numpy-compatibility-on-python-313) for the `--no-deps` install steps.
4. **40-pair OAEI slices**: Due to single-machine local LLM speed (~2–3.5s/pair), the OAEI tracks were run on 40-pair slices rather than full splits.
5. **Reasoning truncation**: Models with long `<think>` chains (such as `deepseek-r1:1.5b`) can hit `max_tokens=1024` before outputting `<answer>` and `<confidence>` tags; those outputs are safely gated to `uncertain`.
6. **Legacy files**: `6_Scripts/` contains launcher copies with machine-specific paths, and `2_Database/ontologies/` retains `__MACOSX/` metadata folders from extracted zip archives. For full documentation, see [README.md](README.md), [DOCUMENTATION.md](DOCUMENTATION.md), [DEVELOPMENT.md](DEVELOPMENT.md), [PIPELINE_SOURCE.md](PIPELINE_SOURCE.md), and [REPRODUCTION.md](REPRODUCTION.md).
