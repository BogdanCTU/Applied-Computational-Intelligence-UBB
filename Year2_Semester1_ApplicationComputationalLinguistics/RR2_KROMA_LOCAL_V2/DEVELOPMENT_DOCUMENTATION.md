# KROMA Local implementation documentation

## Purpose and invariants

KROMA Local decides whether source and target ontology concepts correspond. It preserves the KROMA flow—load, retrieve, decide, refine—while using local Ollama chat models. The protected upstream reference is `kroma-main-original/`; all local code is under `1_SourceCode/`.

Core invariants are: verified local chat model at most 4B parameters; default temperature `0.3`; confidence threshold `8.5`; seed `42`; SciBERT text width 768; Node2Vec width 128; and concatenated retrieval width 896.

## Directory model

`1_SourceCode/kroma/` contains the package; `1_SourceCode/gui/` contains the HTTP GUI; `1_SourceCode/configs/` holds method/dataset definitions. `2_Database/` is versioned input data. `3_Tests/` holds regression checks. `4_TemporalCache/` stores disposable models, embeddings, checkpoints, and logs. `5_Build/` receives run artifacts. `kroma-main-original/` is never modified.

## Entry points and execution order

CLI parsing is in `kroma.cli`; GUI requests are accepted by `gui.server.GuiRunManager`. Both construct `MatchingRun`. `MatchingRun.execute()` calls `prepare()`, `score_pairs()`, then `finish()`.

`prepare()` loads method/dataset configs, verifies models, opens checkpoint/review stores, loads candidates and demonstrations, builds graph/rank/equivalence state, replays accepted checkpoint decisions, and builds embedding/vector stores. `score_pairs()` processes each candidate in deterministic sampled order. `finish()` performs final refinement, computes metrics, and writes output paths and provenance.

## Configuration and reproducibility identity

Dataset configs specify CSV files, dictionaries, explicit demo CSVs, query options, and class-balanced sample size. Method configs specify backend/model, retrieval options, debate agents, and rounds. CLI/GUI options override these values.

Run signatures include task/method/model, debate mode, limits, threshold, retrieval/refinement flags, few-shot count, temperature, context length, max tokens, timeout, rounds, agent configurations, and seed. Embedding cache keys include task/side/encoder, labels, graph digest, retrieval state, and Node2Vec defaults. Run IDs add a UTC timestamp. Source checksums and database provenance are written with summaries when a run completes.

## Model policy

`inspect_ollama_model` invokes `/api/show`, finds an integer parameter count, checks completion capability, and rejects embedding-only, unverifiable, or larger-than-4B models. `OllamaProvider` sends `/api/chat` messages with temperature, prediction token limit, context length, and seed. Provider responses supply content and Ollama prompt/evaluation token counts. The local inference path does not need hosted LLM APIs.

## Candidate loading and few-shot isolation

`CsvAlignmentLoader` creates tuple-keyed source/target graphs and candidate triples. NCIT–DOID target candidate lists are expanded with one positive only when the candidate matches the known target. Dictionaries extend graph nodes and hierarchy edges.

`build_ontology_matching_task` samples positive and negative candidates separately, combines and shuffles them with the seeded random generator, and creates an independent `demo_pool`. Explicit demo CSVs are preferred. Without one, every evaluation pair key is excluded from the demonstration pool. Label `1` produces “are related”; all other labels produce “do not appear to be related.”

## Graph and refinement

`merge_graphs` combines source/target edges. `compute_node_ranks` calculates each DAG node’s longest distance from a root. The initial equivalence map is identity. `online_refine` adds accepted edges, updates equivalence classes, and emits conflicts for review. Resume reconstructs online state by replaying accepted persisted rows with complete source/target URIs.

`offline_refine` calculates a quotient graph using rank-based partition refinement. It currently returns a graph that the pipeline does not make active. This mirrors upstream behavior, but prevents asserting that offline quotient collapse affects later retrieval. A future correction must preserve both original-node equivalence classes and representatives; replacing the graph alone is unsafe.

## Embeddings and retrieval

`HFEmbeddingProvider` uses SciBERT CLS pooling in batches. `compute_combined_embeddings` calls Node2Vec using 128 dimensions, 30-length walks, 200 walks, `p=q=1`, four workers, and the configured seed. Local guards stringify tuple graph nodes and yield zero structural vectors for graphs without edges.

The source/target stores index only nodes outside the current evaluation pool. Their values are 896D concatenations. Candidate store queries use 896D combined vectors, preventing the upstream 768D/896D mismatch. Reported similarity remains cosine over two 768D text vectors.

## Knowledge retrieval and prompts

`query_engine.query` combines local dictionaries, ontology maps, SPARQL snapshots, and ConceptNet snapshots. `KROMA_OFFLINE=1` is the default. Missing/empty snapshots return no facts; they do not synthesize knowledge or perform remote calls.

For each pair, `_score_pair` builds a context from independent examples, parent/child/synonym/label metadata, and top-k vector neighbours. The upstream task/debate prompt templates receive this context. Disabling retrieval omits metadata/RAG blocks and uses minimal terms.

## Decision, safety, and metrics

`infer` selects single-agent or debate inference. `parse_llm_decision` strips closed/unclosed `<think>` blocks, requires one coherent answer tag, and validates confidence in `[0,10]`. Debate majority-votes valid responses and averages confidence for the winning answer.

`evaluate_decision` converts invalid, ambiguous, malformed, truncated, or below-threshold output to prediction `0`, `accepted=false`, `uncertain`, and expert review. A valid confidence `>=8.5` accepts yes as `1` and no as `0`. Raw and accepted predictions are both stored. Automatic `y_pred` uses the accepted prediction, so uncertain true positives count as false negatives in binary metrics but remain traceable for human review.

Accepted decisions alone reach `online_refine`. Rows record labels, IDs/URIs, similarity, confidence, raw/accepted outputs, decision/parse status, review state, refinement effect, raw model output, and token metrics. `confusion_counts` and `calculate_metrics` derive TP/FP/FN/TN, precision, recall, and F1.

## Artifacts and GUI

Completion copies checkpoint rows to a prediction JSONL, writes metric JSON and a result summary, and writes expert-review CSVs. Current historical artifact directories are empty, so old result tables cannot be independently checked.

The GUI is loopback-only by default. It provides model/dataset endpoints, launches one guarded background run, polls state, and exports in-memory pair results to CSV. Its matching execution is identical to the CLI’s `MatchingRun`.

## Tests and operating checklist

`3_Tests` includes deterministic upstream compatibility tests, parsing/threshold/embedding/cache unit tests, and pipeline/GUI integration tests. Current verified result: 25 passed on Windows Python 3.13.16.

Before a real experiment: preserve the upstream directory; run tests; make Ollama bind loopback; pull and verify `qwen2.5:3b`; verify local models/resources; run `demo_small --no-resume`; inspect `5_Build` JSONL and recompute metrics before reporting; and explicitly disclose absent ENVO–SWEET resources, empty snapshots, missing historic artifacts, and the offline-refinement limitation.

## 15. Complete source-module map

This section identifies the responsibility of every substantive project module. Empty `__init__.py` files provide package boundaries only.

| Area | Files | Responsibility |
|---|---|---|
| Command surface | `kroma/cli.py`, `config/arguments.py`, `config/constants.py` | Argument parsing, command dispatch, defaults, typed configuration structures, constants. |
| Orchestration | `pipeline.py`, `observers.py`, `decorators.py`, `costs.py` | Run lifecycle, progress/metrics collection, retry/timing wrappers, cost reporting. |
| Agents | `agents/factory.py`, `agents/inference.py`, `agents/prompter.py`, `agents/utils.py` | Agent creation, single/debate rounds, prompt invocation compatibility, parsing and decision policy. |
| Models | `inference/factory.py`, `model_providers/*.py` | Backend registry, chat/embedding construction, local Ollama transport, embedding execution, token statistics. |
| Ontology operations | `algorithms/refinement.py`, `algorithms/utils.py`, `algorithms/node2vec.py` | Rank calculation, graph merge, offline/online refinement, structural vector training/fusion. |
| Task construction | `tasks/loader.py`, `tasks/builder.py`, `tasks/query_engine.py`, `tasks/query_templates.py` | CSV/OWL parsing, graph and candidate construction, metadata enrichment, retrieval strategy execution. |
| Prompts | `tasks/prompts/templates.py`, `tasks/prompts/builders.py` | Upstream prompt text and interpolation for initial/debate/final rounds. |
| Storage | `repository.py`, `utils/file.py`, `paths.py`, `provenance.py` | Checkpoints, reviews, JSONL/config loading, portable paths, signatures/checksums. |
| Evaluation | `metrics/scoring.py` | Binary confusion counts, precision, recall, and F1. |
| Web UI | `gui/server.py`, `gui/static/*` | HTTP API, background run coordination, browser display, filtering and CSV export. |
| Operations | `scripts/*.ps1`, `scripts/*.sh`, `scripts/provision_resources.py` | Cross-platform setup, provision, CLI, GUI, test, and Ollama checks. |

`model_providers/base_model.py` defines the common chat/embedding model interfaces. `chat_providers.py`, `providers.py`, and `stats.py` preserve provider abstractions and counters; their cloud-oriented upstream capability is not selected by the local default. `utils/env.py` loads environment settings. `tasks/query_templates.py` holds SPARQL templates used only when the corresponding retrieval strategy is enabled.

## 16. Exact `MatchingRun` lifecycle and mutable state

The instance is created with parsed CLI or GUI arguments and an optional `MetricsListener`. It owns the following important state: selected method/dataset/model fields; dictionaries; CSV/demo paths; `source`, `target`, and `task_aligns`; source/target metadata and parent/child maps; `compressed_graph`, `rank_attr_map`, and `equiv_classes`; embedder/vector maps/stores; repositories; result arrays; output summary; and model provenance.

### 16.1 `prepare()`

1. Starts timing, seeds `random` with the project seed, and configures logging.
2. Loads method configuration or creates a direct CLI default, then loads the selected dataset JSON and configured dictionaries.
3. Resolves retrieval/refinement ablations and decoding/threshold values from CLI/GUI overrides and configuration defaults.
4. Calls `_verify_models`. Single-model Ollama runs verify `agent_name`; debate runs verify every configured Ollama agent.
5. Calls `_open_outputs`, building a checkpoint identity and repositories.
6. Calls `_build_task`, loading evaluation rows and the optional independent demo CSV, then creates graphs, candidates, metadata, maps, and `demo_pool`.
7. Calls `_prepare_graph`, merging graphs, retaining isolated evaluation nodes, calculating ranks, creating identity equivalence classes, and invoking initial offline refinement.
8. Calls `_replay_checkpoint_refinement`, adding only accepted stored decisions to online graph/equivalence state for a resumed run.
9. Calls `_build_stores`, loads/encodes embeddings, and indexes only non-evaluation ontology nodes.
10. Initializes `y_true`, `y_pred`, pair results, counters, and an output dictionary.

### 16.2 `score_pairs()`

The method computes the configured evaluation limit, preserves the seeded candidate ordering, and iterates `(src_key, tgt_key, label)`. It records current partial metrics before each pair. If refinement is enabled, every `OFFLINE_REFINE_EVERY` pairs triggers `_snapshot_refine`. Existing checkpoint rows are reused for metrics/result display; their accepted graph effects have already been replayed during preparation. Otherwise `_score_pair` executes full inference.

### 16.3 `_score_pair()` data path

1. Resolve labels and metadata for both tuple keys.
2. Fetch cached 768D text vectors, falling back to one-label encode only if absent.
3. Compute safe cosine similarity; a zero norm yields `0.0`, not NaN.
4. Build independent demonstrations. Each pair samples at most `n_shot_demo` rows from `demo_pool`.
5. If retrieval is enabled, build ontology metadata and query source/target 896D vector stores for top-k labels. If disabled, omit those blocks.
6. Call `agents.inference.infer(..., return_details=True)` with the original source/target, parent/child maps, dictionaries, query options, debate configuration, context, and decoding settings.
7. Add returned token/call counters to the listener.
8. If the decision was accepted and refinement is enabled, call `online_refine`; any conflict marks expert review. Uncertain decisions never modify semantic graph state.
9. Persist the complete per-pair row, append the ground truth and accepted prediction to metric arrays, append reviews when required, and emit progress.

### 16.4 `finish()`

The final phase invokes offline refinement if enabled, calculates final confusion counts and P/R/F1, copies all checkpoint rows into a timestamped build prediction artifact, writes metric/summary data, closes the checkpoint, and reports timings, API counters, source checksums, dataset provenance, model metadata, artifact paths, and run identity.

## 17. Command-line interface

`kroma` exposes `run` and `check-ollama`. The run command supports direct dataset/model invocation or a method-config selection. Relevant options include:

| Option | Effect |
|---|---|
| `--dataset`, `--method_config`, `--llm`, `--model`, `--backend` | Select task/method/backend/model. |
| `--ollama-url` | Override local provider URL. |
| `--size`, `--max-pairs` | Control sampled evaluation size. |
| `--confidence-threshold`, `--n-shot`, `--temperature`, `--context-length`, `--max-tokens`, `--timeout` | Set decision and generation controls. |
| `--no-knowledge-retrieval`, `--no-refinement` | Select documented ablations. |
| `--debate`, `--reasoning`, `--active-learning`, `--baseline`, `--no-resume` | Select supported inference/experiment behaviors. |

`check-ollama` invokes the provider’s health/model discovery routines and displays eligible/rejected models. It must not be interpreted as model validation while the Ollama service is unavailable.

## 18. GUI HTTP contract

The GUI server uses `ThreadingHTTPServer`; default host is `127.0.0.1` and default port is `8765`. It intentionally limits normal operation to local access. `GuiRunManager` owns an `RLock`, a run-state dictionary, and the current job ID. Only one matching job may execute; another request receives a conflict response.

| Route | Method | Result |
|---|---|---|
| `/` | GET | Static HTML application. |
| `/api/models` | GET | Ollama health plus eligible/rejected models. |
| `/api/datasets` | GET | Dataset configuration availability summary. |
| `/api/runs` | POST | Creates a background `MatchingRun`; accepts dataset, model, threshold, retrieval/refinement, few-shot, size, and max-pairs controls. |
| `/api/runs/current` | GET | Current job state. |
| `/api/runs/<id>` | GET | Requested run state/summary. |
| `/api/runs/<id>/export.csv` | GET | CSV serialization of the run’s pair results. |
| `/api/runs/<id>/open-folder` | POST | Opens only a validated build-directory target. |

The browser assets contain presentation/filtering code only. They do not select a model, calculate alignments, or bypass server-side validation.

## 19. Input-data contracts

### 19.1 Dataset configuration

Each file in `configs/datasets/` declares `subtask`, task name, human-readable ontology names, `datasets`, optional `demo_csv`, dataset type, `csv_folder`, source/target dictionary keys, default retrieval options, and class sample size. Config presence does not prove resource availability; `envo_sweet.json` is present but its referenced resources are not.

### 19.2 Method configuration

Single-model method JSONL records set `agent_type`, `agent_name`, embedding model, task, method name, query options, and retrieval/refinement switches. No-knowledge-retrieval methods use `method_name=kroma_nkr`, empty query options, and `enable_knowledge_retrieval=false`; no-refinement methods use `method_name=kroma_nr` and `enable_refinement=false`. Debate configs carry two `agent_configs`, a task, method name, query options, `n_agents=2`, and `n_rounds=3`.

### 19.3 CSV and dictionary rows

Normal alignment rows supply source/target labels, source/target URIs, and relation labels. NCIT–DOID uses codes, entity URIs, a candidate list, and score; the loader expands candidate targets. Dictionary JSONL records supply URI, labels, parents, children, and other label-level context. Tuple keys `(code, uri)` protect identity when labels collide, while metadata maps use code strings.

### 19.4 Available and unavailable inputs

The repository contains demo, Mouse–Human, NCIT–DOID, MI–MatOnto, NELL–DBpedia, and YAGO–Wikidata candidate/demo data. It contains dictionaries for ENVO/SWEET but no configured ENVO–SWEET CSV/demo folder or ontology files. Empty `conceptnet_snapshot.jsonl` and `dbpedia_sparql.jsonl` are valid empty files, not populated snapshots.

## 20. Output and artifact contracts

### 20.1 Prediction rows

Each JSONL row contains source/target display labels, codes, URIs, text similarity, confidence, `true_relation`, accepted `pred_relation`, `raw_prediction`, `decision_status`, `parse_status`, `accepted`, `expert_review`, `refinement_effect`, raw response, and provider API metrics. `PredictionRepository` flushes and fsyncs every appended row so a partial run can resume.

### 20.2 Metrics and reviews

Metric output contains method/task/model/configuration, run/checkpoint identity, precision/recall/F1, TP/FP/FN/TN, API counters, timing buckets, cost estimate, artifact paths, source checksums, provenance, and model metadata when it was verified. `ReviewRepository` writes source/target, reason, confidence, and conflicting expert edges. A no-response uncertainty still creates a review row with an empty edge.

### 20.3 Cache and checkpoint behavior

Checkpoints are append-only JSONL. Embedding arrays are compressed NPZ files under `4_TemporalCache/embeddings`. Caches and build directories are created lazily by `paths.py`. They are runtime data, not source-of-truth dataset material. A user must retain successful `5_Build` output to substantiate published metrics.

## 21. Failure handling and safety behavior

`retry` retries transient local provider errors using configured attempts/backoff. Ollama timeouts, connection failures, and 5xx/429 responses are represented by provider-specific errors. The model gate fails closed: inability to read parameters rejects the model. The response parser fails closed: invalid output never becomes a positive accepted correspondence. Vector cosine and vector-store normalization guard zero norms. Edgeless structural graphs get zero Node2Vec components instead of invoking invalid random walks.

Offline mode is a safety boundary for external retrieval, not for localhost Ollama. It avoids remote strategy calls but still requires a running local Ollama service for LLM decisions. GUI directory opening is constrained to build output to avoid arbitrary path launch.

## 22. Cross-platform operational behavior

All project paths derive from `KROMA_ROOT` when supplied or from the package location, not the shell’s working directory. Bash and PowerShell counterparts exist for setup, provision, tests, CLI, GUI, and model checks. Python code avoids platform-specific paths. macOS/Linux support is design-supported; the current session verified Windows 11 only. Windows validation exposed two environment-specific facts: Python 3.13 was installed but not registered with `py.exe`, and the current Ollama service cannot bind its default loopback port.

## 23. Test architecture and coverage

`compatibility/test_upstream_compatibility.py` loads protected-source modules directly and compares deterministic refinement, graph, metric, parser, and prompt behavior. Unit tests cover strict model eligibility, malformed/ambiguous parsing, 8.4/8.5 threshold boundaries, vector alignment, demo isolation, cache/path behavior, and ported upstream tests. Integration tests cover `MatchingRun` phase order, offline socket protections, retrieval/refinement ablations, debate setup, GUI API state, concurrency rejection, and CSV export.

The verified result is **25 passed**. Tests do not prove a live Ollama model run, full benchmark integrity, or external knowledge coverage; those need actual retained artifacts and a working local service.

## 24. Known limitations, non-claims, and maintenance rules

1. Do not claim that the current checkout reproduced published KROMA performance: model identity, knowledge coverage, data availability, and artifacts differ or are incomplete.
2. Do not claim current real local inference until Ollama can bind and a newly produced `5_Build` artifact exists.
3. Do not represent historical tables as verified results without corresponding per-pair JSONL data.
4. Do not edit `kroma-main-original/`; retain a manifest before and after substantial work.
5. Do not manufacture ENVO–SWEET resources or external knowledge. Restore only legitimate versioned sources and record hashes/provenance.
6. Do not alter prompt wording, threshold, candidate sampling, or refinement semantics to improve scores without an explicit scientific-methodology change record.
7. Treat offline-refinement quotient integration as an unresolved, high-impact design/validation task.

## 25. End-to-end operational workflow

1. Confirm protected upstream integrity and inspect `git status` for user work.
2. Create/use Python 3.13 `.venv`; install declared requirements; run `pytest 3_Tests -q`.
3. Ensure no process/policy blocks `127.0.0.1:11434`; start Ollama and pull `qwen2.5:3b`.
4. Run `kroma check-ollama`; retain displayed model metadata.
5. Verify required dataset/demo/dictionary/cache files before selecting a task.
6. Export `KROMA_OFFLINE=1` for offline-resource execution, understanding that localhost Ollama remains required.
7. Execute a fresh `demo_small` run with `--no-resume`.
8. Inspect the prediction JSONL: confirm raw versus accepted decisions, confidence distribution, reviews, and calls.
9. Independently recompute confusion counts and P/R/F1 from `true_relation`/`pred_relation` before reporting.
10. Start GUI, make an equivalent small run, verify polling and CSV export, and compare summary/artifacts with the CLI configuration.
11. Run only fully provisioned benchmark tracks; record exact config, model metadata, dataset/source checksums, and outputs.
12. Keep every generated build artifact with the report and state unresolved limitations explicitly.
