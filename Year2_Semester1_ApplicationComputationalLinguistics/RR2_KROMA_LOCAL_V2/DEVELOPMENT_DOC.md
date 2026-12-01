# KROMA Local technical and scientific reference

## 1. Executive overview and research foundation

KROMA Local evaluates binary semantic equivalence between source and target ontology concepts. It carries forward the original KROMA sequence of loading a matching task, retrieving contextual evidence, judging candidate pairs with a language model, and refining an equivalence graph. Local experiments can vary retrieval, refinement, the chat model, and the number of agents. The software evaluates preconstructed labeled candidate pools. Ontology-scale correspondence discovery, recovery of the paper's candidate set, and replication of its published scores require separate evidence.

Lam Nguyen, Erika Barcelos, Roger French, and Yinghui Wu published *KROMA: Ontology Matching with Knowledge Retrieval and Large Language Models* in *The Semantic Web – ISWC 2025*, LNCS 16140, pp. 629–649, DOI `10.1007/978-3-032-09527-5_34`. The paper combines ontology structure, semantic similarity, contextual retrieval, LLM decisions, and bisimilarity-based refinement. The original implementation and this adaptation are distributed under CC BY 4.0 with attribution. Dataset provenance is recorded separately from the software license. [Published chapter](https://link.springer.com/chapter/10.1007/978-3-032-09527-5_34) · [arXiv v2](https://arxiv.org/abs/2507.14032v2) · [Original repository](https://github.com/lamng3/kroma) · [Bundled full paper](kroma-main-original/full.pdf) · [License](LICENSE)

The local default is Ollama with a verified parameter ceiling of 4 billion. Local changes also include Python 3.13 support, offline resource lookup, independent provided demonstrations, checkpoint and provenance handling, and a loopback browser GUI. The primary evidence for current behavior is the source and local resources inspected on **1 December 2026**. Section 9 records historical results separately.

## 2. Upstream audit and compatibility analysis

### 2.1 Sources and integrity

The audited reference was the local [`kroma-main-original/`](kroma-main-original/) snapshot. It contains the full PDF, upstream README and citation, HTML manual, `src/kroma/`, `main.py`, packaging and setup files, scripts, tests, and `experiments/configs/`. The upstream method directories include hosted single-agent presets and debate configurations with different agent and round counts. The local counterpart of `src/kroma/` is `1_SourceCode/kroma/`. The local configuration tree is under `1_SourceCode/configs/` and the input data under `2_Database/`.

The audit compared all Python files in the two package trees. Of 42 shared paths, 10 matched byte-for-byte, 13 more matched after normalizing line endings, and 19 differed. The local package adds `paths.py`, `provenance.py`, and `model_providers/ollama_provider.py`, and omits the upstream parallel `tasks/prompts.py` module while retaining the `tasks/prompts/` package. The reference directory held 130 files. Its audit digest before and after the documentation work matched. The reference is ignored by the enclosing Git repository and does not carry a local Git commit record, so this check establishes preservation during this audit. The 127-file pre/post manifests described by the older [development log](DEVELOPMENT.md) were absent from the audited cache. [Upstream package](kroma-main-original/src/kroma/) · [Local package](1_SourceCode/kroma/)

### 2.2 Comparison with upstream and the paper

| Component | Original KROMA | Local KROMA | Modification reason | Scientific impact |
|---|---|---|---|---|
| Experiment entry and configuration | `main.py` and `src/kroma/cli.py` use method presets under `experiments/configs`. | `kroma.cli` supports the same method-config style, direct dataset/model selection, and local model diagnostics. | Local adaptation | Input defaults and experiment identity differ by entry point. |
| Candidate selection | The paper describes cross-ontology similarity pruning and a 1,000-pair experimental construction. The public runner class-samples labeled rows from candidate CSVs. | Retains class-wise sampling. A separate provisioner constructs the local candidate files. `--max-pairs` limits the scored prefix. | Adaptation to obtainable inputs | Paper, upstream CSVs, and local candidate pools can yield different denominators and hard negatives. |
| Rank convention | Paper §2 defines rank from leaves. Public `compute_node_ranks` uses longest distance from a root on parent-to-child adjacency. | The graph utility is copied after newline normalization and retains root-based ranking. | Inherited executable behavior | A proof or algorithm stated with leaf-based ranks should be distinguished from runner behavior. |
| Confidence and temperature | Bundled paper §§6.1 and Appendix C describe a confidence cutoff of 8.5 and temperature 0.3. Public model arguments default to 0.7, and single-agent acceptance defaults to true unless active learning is enabled. | Defaults to 0.3 and gates parse-valid answers at confidence **greater than or equal to** 8.5. | Scientific alignment with the reported setup | Changes the accepted-prediction population. Equality at 8.5 is a verified local boundary. |
| Few-shot examples | Public `pipeline.py` samples earlier evaluation predictions and uses their ground truth. Its phrase for “related” is selected for `true_relation == 0`. | Shipped demos have disjoint pair identities. The pipeline renders label 1 as related. An explicitly supplied pool is trusted as loaded. | Scientific-integrity correction | Removes the observed feedback path and label inversion for shipped data. Arbitrary custom demo pools still need overlap checks. |
| Graph identity and context | Public enrichment passes the source parent map as both parent and child. Tuple keys and code strings are used across loader, metadata, and vector paths. | Constructs separate parent/child maps and adds normalization and tuple-safe graph processing. Some metadata/vector lookups still use code only. | Correctness and compatibility | Changes available prompt context. Distinct URIs sharing a code can still collide in code-keyed maps. |
| Configuration and Node2Vec | The supplied upstream dictionary JSON has a trailing comma. The original Node2Vec graph construction passes graph keys directly. | Valid dictionary configuration, stringified graph keys, and zero-vector handling on edgeless graphs. | Configuration and NumPy/Node2Vec compatibility | Enables loading and walk training on local fixtures while retaining the embedding approach. |
| Vector retrieval | The public store indexes concatenated vectors but the pair path queries it with text vectors. | Queries the combined store with combined vectors and guards zero norms. The exported pair cosine remains text-only. | Vector dimension correction | Restores contextual neighbors. It changes prompts and can change scores. |
| Prompting and debate | Original task, reasoning, debate and final-round templates are supplied. The public task builder does not switch to the reasoning template for `reasoning=True`. | Retains the template text, switches templates in the builder, and reads local per-agent debate configurations. | Compatibility and orchestration | The same template text can produce different prompts because the selected template, demonstrations, and retrieved context differ. |
| Knowledge retrieval | Dictionary, ontology, SPARQL and ConceptNet strategies include remote calls. | Snapshot-first strategies, default offline knowledge lookup, repo-local resource provisioning, and optional online retrieval. | Local adaptation | Empty snapshots reduce evidence coverage. Local conditions differ from paper runs with live services. |
| Inference backend | Public shipped matching methods use hosted TogetherAI or OpenAI APIs. | Ollama is the default. The provider verifies model metadata and sends chat requests. Upstream provider abstractions remain. | Local adaptation | Model identity, quantization, costs, and latency are different experiment variables. |
| Response and accounting | Public utility extractors and agent metrics use looser parsing and `api_calls`. | Adds strict answer/confidence parsing, review routing, and the listener's `api_call_cnt` and `token_count` fields. | Correctness and observability | Low-confidence positives can become false negatives. Report metric denominators and uncertainty alongside token and call totals. |
| Graph refinement | Both algorithms are retained. The public runner computes offline quotients without installing their adjacency. | Algorithm definitions match after newline normalization. The periodic quotient supplies ranks while active adjacency is retained. | Inherited integration, with local review and replay handling | The executable path cannot establish the paper's full graph-compression effect. |
| State and UI | Public pipeline writes prediction and review files and can skip previously processed pairs. | Run signatures, embedding caches, checkpoint replay, per-run reports, and a new GUI over the same pipeline. | Engineering and usability | Current artifact integrity depends on checkpoint isolation. GUI behavior follows the same experiment semantics as CLI. |

Code references for the comparison include [upstream pipeline](kroma-main-original/src/kroma/pipeline.py), [upstream builder](kroma-main-original/src/kroma/tasks/builder.py), [upstream model arguments](kroma-main-original/src/kroma/config/arguments.py), [upstream inference](kroma-main-original/src/kroma/agents/inference.py), [upstream dictionary configuration](kroma-main-original/experiments/configs/dictionary.json), and [local pipeline](1_SourceCode/kroma/pipeline.py). See [paper §§2, 4–6](https://arxiv.org/html/2507.14032v2) for the published method and the bundled full version for the temperature setting and confidence appendix.

## 3. Architecture and source inventory

### 3.1 Directory responsibilities

| Location | Contents |
|---|---|
| [`1_SourceCode/kroma/`](1_SourceCode/kroma/) | 45 Python module files including package initializers. CLI, pipeline, domain logic, strategies, providers, and storage. |
| [`1_SourceCode/gui/`](1_SourceCode/gui/) | `server.py`, package initializer, and three static HTML, CSS, and JavaScript assets. |
| [`1_SourceCode/configs/`](1_SourceCode/configs/) | Seven dataset JSON files, a dictionary-path map, and 35 Ollama method records. |
| [`1_SourceCode/scripts/`](1_SourceCode/scripts/) | Six Bash/PowerShell pairs for setup, provisioning, model checks, CLI, GUI, and tests, plus `provision_resources.py`. |
| [`2_Database/`](2_Database/) | Versioned and locally provisioned CSVs, raw ontology resources, 14 dictionary JSONLs, four knowledge snapshots, and provenance. |
| [`3_Tests/`](3_Tests/) | Nine test modules with 25 collected tests. |
| `4_TemporalCache/` | Ignored runtime model directories, embedding caches, checkpoint JSONLs and logs. Paths are created lazily. |
| `5_Build/` | Ignored experiment predictions, metrics, review files, and summaries. |
| [`kroma-main-original/`](kroma-main-original/) | Reference snapshot, full paper, source, manual, configs, and test fixtures used for comparison. |

### 3.2 Module and symbol inventory

All unprefixed Python paths in this table are under [`1_SourceCode/kroma/`](1_SourceCode/kroma/). Package `__init__.py` files establish import boundaries.

| Modules | Responsibilities and principal symbols |
|---|---|
| `cli.py`, `config/arguments.py`, `config/constants.py` | `RunCommand`, parsers, runtime argument classes, retrieval/decoding/refinement defaults and backend metadata. |
| `pipeline.py`, `observers.py`, `decorators.py`, `costs.py` | `MatchingRun`, `MetricsListener`, timing and retry helpers, and `api_cost`. |
| `agents/factory.py`, `agents/prompter.py`, `agents/inference.py`, `agents/utils.py` | Agent creation/invocation, `SingleModelInference`, `DebateInference`, `infer`, parsing, voting, and confidence policy. |
| `inference/factory.py`, `model_providers/base_model.py`, `model_providers/providers.py`, `model_providers/stats.py` | Backend registries, factories, chat and embedding interfaces, wrappers, and token accounting. |
| `model_providers/chat_providers.py`, `model_providers/ollama_provider.py`, `model_providers/embedding_providers.py` | Legacy chat adapters, `OllamaProvider`, discovery and model verification, `HFEmbeddingProvider`, and `STEmbeddingProvider`. |
| `algorithms/utils.py`, `algorithms/refinement.py`, `algorithms/node2vec.py`, `retrieval/vector_store.py` | `merge_graphs`, `compute_node_ranks`, `offline_refine`, `online_refine`, structural embedding training/fusion, and cosine top-k retrieval. |
| `tasks/loader.py`, `tasks/builder.py` | `CsvAlignmentLoader`, `OwlOntologyLoader`, `build_ontology_matching_task`, and metadata/map construction. The matching runner uses the CSV loader. |
| `tasks/query_engine.py`, `tasks/query_templates.py`, `tasks/prompts/builders.py`, `tasks/prompts/templates.py` | Knowledge-source registry, strategy templates, original prompt text, and initial/intermediate/final prompt assembly. |
| `metrics/scoring.py`, `repository.py`, `provenance.py`, `paths.py`, `utils/file.py`, `utils/env.py` | Confusion counts and scoring, prediction/checkpoint and review repositories, hashes and identities, path resolution, config and dictionary reads, and environment loading. |
| `../gui/server.py`, `../gui/static/{index.html,styles.css,app.js}` | HTTP server, background job coordination, native folder opening, and browser presentation/polling. |

### 3.3 Configuration and dependencies

`kroma run` accepts a method name plus `--llm` folder, or a dataset plus a model and optional backend. `MatchingRun._load_configs` switches to the direct/default configuration when the method name and folder are not both present. The CLI also offers `check-ollama` and `list-models`. Dataset JSON specifies task names, source and target display names, CSV folder and stems, format, demo file, dictionaries, retrieval strategy names, and per-class `sample_sz`. Method records add model(s), embedding model, task, method name, query options, and switches or debate parameters. The 35 method files comprise 21 Qwen full/ablation configurations, seven DeepSeek configurations, and seven two-agent, three-round configurations. A configuration can be shipped even when its data or model is absent. [Dataset configs](1_SourceCode/configs/datasets/) · [Method configs](1_SourceCode/configs/method/ollama/) · [CLI](1_SourceCode/kroma/cli.py)

| Default | Value |
|---|---|
| Backend, chat model, and endpoint | `ollama`, `qwen2.5:3b`, `http://localhost:11434` |
| Threshold, temperature, seed | `8.5`, `0.3`, `42` |
| Context length, generated token limit, timeout | `4096`, `1024`, `120` seconds |
| Few-shot count and retrieved neighbors | Up to five demonstrations, top three vector hits per side |
| Retrieval and refinement | Enabled by default. Offline knowledge lookup unless `--online-kb` is set. |
| Evaluation size | `full` by default. `xsmall`, `small`, `medium`, `large`, and `full` correspond to 20%, 40%, 60%, 80%, and 100% of the task pool. |

Packaging uses setuptools and Python `>=3.13,<3.14` with `setuptools>=68,<81` at runtime. NumPy/SciPy/scikit-learn support vectors and metrics, NetworkX and Node2Vec support structural features, PyTorch/Transformers/sentence-transformers provide embeddings, NLTK supports online ConceptNet lexical filtering, and RDFLib/SPARQLWrapper/requests handle data and retrieval. The GUI uses the Python standard library and static browser assets. Windows CPython 3.13.16 was exercised. Bash scripts and the Python implementation support macOS/Linux by design. The Node2Vec NumPy metadata conflict is documented alongside the observed Windows runtime versions and setup recovery. [Packaging](pyproject.toml) · [Dependency list](requirements.txt) · [Platform instructions](REPRODUCTION.md#2-install-platform-prerequisites)

## 4. End-to-end execution

### 4.1 Architecture

```mermaid
flowchart LR
    CLI["kroma run"] --> Run["MatchingRun"]
    UI["Browser HTML and JavaScript"] --> Server["ThreadingHTTPServer and GuiRunManager"]
    Server --> Run
    Config["Dataset, method, and dictionary configs"] --> Run
    Inputs["CSV candidates, demos, dictionaries, snapshots"] --> Run
    Models["SciBERT and Node2Vec"] --> Run
    Run <-->|"model inspection and chat"| Ollama["Local Ollama HTTP service"]
    Run <-->|"cache and checkpoint"| Cache["4_TemporalCache"]
    Run --> Build["5_Build outputs"]
    Run -->|"progress callback"| Server
    Server -->|"status, metrics, and CSV"| UI
```

### 4.2 Execution flow

```mermaid
flowchart TD
    Start["Load configuration and verify model metadata"] --> Load["Open outputs, load CSVs and demos, sample class pools"]
    Load --> Graph["Merge graphs, initialize ranks and identity classes, replay accepted checkpoint rows"]
    Graph --> Ret["Load or generate embeddings and build contextual stores"]
    Ret --> Limit["Apply evaluation size and maximum pair count"]
    Limit --> Next{"Another candidate?"}
    Next -->|"yes"| Snapshot["At each fifth index, compute offline quotient ranks if enabled"]
    Snapshot --> Reuse{"Reuse checkpoint row?"}
    Reuse -->|"yes"| Append["Update current results and metrics"]
    Reuse -->|"no"| Decide["Build context and ask model or debate"]
    Decide --> Gate{"Valid decision meeting confidence policy?"}
    Gate -->|"yes"| Online["Apply online refinement when enabled"]
    Gate -->|"no"| Review["Record uncertain prediction and queue review"]
    Online --> Persist["Queue conflicts and persist new prediction"]
    Review --> Persist
    Persist --> Append
    Append --> Next
    Next -->|"no"| Finish["Compute final offline quotient if enabled, then metrics and artifacts"]
```

`MatchingRun.execute()` calls `prepare()`, `score_pairs()`, and `finish()`. The four research phases are logical operations within this lifecycle:

1. **Load.** Prepare configuration and repositories, load evaluation/demonstration data, construct graph and metadata, and initialize or replay refinement state.
2. **Retrieve.** Build embedding maps and contextual neighbor indices in preparation. Add pair-specific dictionary, hierarchy, snapshot, and demonstration context during scoring.
3. **Decide.** Compute the pair's text cosine, prompt an agent or debate, interpret the response against the confidence policy, and tally provider calls and tokens.
4. **Refine.** Apply accepted decisions to online graph state, run periodic offline refinement, and write predictions, review rows, and aggregates. The periodic step occurs before the candidate at the triggering index. [Execution source](1_SourceCode/kroma/pipeline.py)

## 5. Implementation methodology

### 5.1 Ontologies, candidates, and pruning

`CsvAlignmentLoader.load()` builds `(code, uri)` nodes and directed parent-to-child links. Standard CSV rows carry source, target, URIs, and the binary relation. NCIT–DOID rows can instead carry source/target codes and entity URIs, a serialized candidate-target list, and a score. The loader expands the candidate list and labels the known target positive only when the source row is positive. Dictionary records supply additional concepts, labels, and hierarchy where parent/child references resolve to graph nodes. The independent `OwlOntologyLoader` reads OWL/RDF but is not the normal matching path. [Loaders](1_SourceCode/kroma/tasks/loader.py)

`build_ontology_matching_task()` independently samples up to `sample_sz` from each class, shuffles the combined pool, constructs graph maps, and uses the explicit demo pool when present. Its fallback pool excludes the sampled evaluation code-pair identities. In the packaged datasets explicit demonstration and evaluation pairs were checked independently for overlap. `score_pairs()` applies the configured fraction and then optional prefix limit. The store excludes codes from the prepared evaluation pool before these additional limits. Vector search selects context for each concept. It does not prune labeled pairs out of the scoring loop. [Task builder](1_SourceCode/kroma/tasks/builder.py) · [Scoring loop](1_SourceCode/kroma/pipeline.py)

### 5.2 SciBERT, Node2Vec, and vector retrieval

`HFEmbeddingProvider` loads `allenai/scibert_scivocab_uncased`, uses the first hidden token (CLS), batches by 64, truncates tokenizer input to 512 tokens, and selects CUDA, then MPS, then CPU. The normal pipeline requests this provider; the sentence-transformer provider is an available alternative. SciBERT yields a 768-dimensional label vector. When the embedding provider infers offline mode and local loading fails, its fallback can omit the local-only argument. A mocked cache-miss probe exercised this path without external traffic. [Embedding providers](1_SourceCode/kroma/model_providers/embedding_providers.py) · [Factory](1_SourceCode/kroma/inference/factory.py)

Node2Vec uses a directed graph and stringified tuple keys, with 128 dimensions, walk length 30, 200 walks, `p=q=1`, four workers and seed 42. Edgeless graphs receive zero structural vectors. The pipeline concatenates the label and structural arrays to 896 dimensions. A separate `VectorStore` per side normalizes rows for cosine search, and the scorer queries with a 896-dimensional vector. It records text-only cosine as the pair similarity, with zero returned on a zero norm. The graph and stores are prepared once and are not rebuilt after each accepted prediction. [Node2Vec](1_SourceCode/kroma/algorithms/node2vec.py) · [Vector store](1_SourceCode/kroma/retrieval/vector_store.py) · [Embedding cache and lookup](1_SourceCode/kroma/pipeline.py)

### 5.3 Knowledge and prompts

`query_engine.query()` calls the registered strategies in configuration order and merges parents, children, synonyms and labels with deduplication. Dictionaries read local JSONL, the ontology strategy reads parent and child maps, SPARQL strategies check the matching snapshot before remote queries, and ConceptNet checks a local snapshot before its online API. Offline snapshot misses yield empty context. NLTK words and the shared embedding model support filtering and term selection for online ConceptNet. Retrieval on by default adds both natural-language metadata and vector-neighbor context. The no-retrieval path omits those prompt blocks and uses minimal terms, while embedding setup and independent few-shot examples still run. [Knowledge engine](1_SourceCode/kroma/tasks/query_engine.py) · [Prompt builders](1_SourceCode/kroma/tasks/prompts/builders.py)

`_build_demo_block()` samples up to five examples per fresh pair by default, using ground-truth labels from the demonstration pool. The original task, reasoning, intermediate debate, and final templates are retained. `--reasoning` selects the reasoning task template. The agent rounds prepend the context assembled by the pipeline. [Original template text in the local package](1_SourceCode/kroma/tasks/prompts/templates.py)

### 5.4 Ollama, parsing, and debate

`check_ollama_health()` uses `GET /api/tags` and attempts `GET /api/version`. `inspect_ollama_model()` posts to `/api/show` and prefers integer `model_info["general.parameter_count"]`, with a suffix match for other positive integer parameter-count keys. It rejects counts above `4_000_000_000`, missing/unverifiable counts, and a model explicitly described as embedding-only. A missing capability list can pass if the count is valid. The provider's eligibility check therefore verifies the parameter budget and rejects explicit embedding-only models. Successful generation remains a separate check. CLI backend and URL overrides exist, so the local/default Ollama experiment should keep its Ollama endpoint on loopback. [Ollama provider](1_SourceCode/kroma/model_providers/ollama_provider.py)

`OllamaProvider.create_completion()` sends non-streamed `/api/chat` requests with system/user messages, temperature, prediction token limit, context size, and seed. Response parsing uses the assistant content, optional separate reasoning, and `prompt_eval_count` and `eval_count`. Provider failures are distinguished by error type. A request failure can abort a run, while a successfully delivered malformed model answer enters decision handling. The code does not use Ollama's `done_reason` to classify truncation.

`parse_llm_decision()` removes reasoning tags, requires a coherent yes/no answer, and checks confidence from 0 to 10 when required. Conflicting answer tags are ambiguous. `evaluate_decision()` yields `accepted` with prediction 1 for an accepted yes, `rejected` with prediction 0 and `accepted=True` for a high-confidence no, and `uncertain` with prediction 0, `accepted=False`, and expert review for invalid or below-threshold responses. The optional active-learning score adds a gate. Incomplete reasoning-model content can be malformed if it lacks the required final tags. [Decision policy](1_SourceCode/kroma/agents/utils.py)

Single-agent execution uses one model and one round. The shipped debate uses two Ollama agents over three rounds. Later rounds consume earlier judgments. The runner collects valid votes across rounds, averages confidence on the winning answer, and requires a valid final response status for acceptance. Later round formats may omit confidence, in which case those valid votes enter with zero confidence. A fully executed two-agent, three-round pair can account for six successful generation calls. Each persisted row retains only the last raw response, even when other responses contributed to the vote. [Inference](1_SourceCode/kroma/agents/inference.py) · [Demo debate configuration](1_SourceCode/configs/method/ollama/debate/kroma_scibert_demo_small_debate_2A_3R.jsonl)

### 5.5 Refinement, expert review, and evaluation

`merge_graphs()` combines the two ontologies. `compute_node_ranks()` walks the adjacency from roots and `_prepare_graph()` initializes identity classes. `online_refine()` updates the working graph and classes when the decision is accepted, including accepted negative decisions. It can return conflict edges for review. The flat prediction stored for the pair still comes from the confidence-gated model decision. An accepted yes may be reported as `merged` when no conflict edge was returned, even though that label is not a trace of every internal class mutation. Uncertain decisions bypass online refinement. `ReviewRepository` writes one row per conflict edge or a blank edge for other review reasons. Its rows are review requests, with no integrated human adjudication step. [Refinement algorithms](1_SourceCode/kroma/algorithms/refinement.py) · [Run repositories](1_SourceCode/kroma/repository.py)

`offline_refine()` partitions the graph and returns quotient adjacency. Preparation and finish discard the returned graph. Every five pairs `_snapshot_refine()` computes ranks from the quotient of a copy and assigns the rank map, retaining the active adjacency and equivalence mapping. Retrieval uses the stores built before scoring. The refinement ablation disables both online and offline stages. Consider this distinction when interpreting any effect on automatic predictions or review counts.

`calculate_metrics()` and `confusion_counts()` evaluate the processed or reused rows with positive label 1. P is TP/(TP+FP), R is TP/(TP+FN), and F1 is the harmonic mean. Undefined ratios are zero. The denominator for pair count is the actual scored/reused list after limits, not the Cartesian product or number of ontology concepts. Uncertain positives count as false negatives and uncertain negatives as true negatives. The expert-review count is a count of pairs requiring review, which can differ from the CSV row count. [Metric functions](1_SourceCode/kroma/metrics/scoring.py)

### 5.6 Checkpointing, cache identity, and provenance

`PredictionRepository` reads prediction JSONL into a code-pair index and rows, appends each new decision, flushes it, and calls `fsync`. A resume skips already stored pairs in the score loop. Preparation replays accepted rows with source and target URIs before embedding setup. It does not restore the full state of an interrupted run. Replay groups prior graph effects before the current loop, while few-shot draws, periodic refinements and review CSV creation occur at different points in a fresh run. The listener counts newly executed calls. An experiment resuming stored pairs should report that distinction.

`--no-resume` only bypasses reuse in the scoring loop. The existing checkpoint can still be opened and replayed, and the export copies stored plus freshly appended rows. A two-run mocked probe with forced yes then forced no answers produced four exported predictions for the second run, while its metrics and current results covered two pairs. The GUI also sets `no_resume=True`. Use a separate root or an empty matching checkpoint for independent experiments. [Checkpoint and replay implementation](1_SourceCode/kroma/pipeline.py) · [Checkpoint loader](1_SourceCode/kroma/utils/file.py) · [Run isolation](REPRODUCTION.md#7-run-the-demonstration)

The checkpoint signature is the first 10 hexadecimal characters of SHA-256 over serialized experiment settings, including task, method, chat backend/model, evaluation limits, threshold, relevant flags, decoding values, and agent/round configuration. It omits several input identities, including dataset/snapshot content hashes, Ollama model digest and endpoint, and the embedding model and query options. The run ID adds task, model and a UTC timestamp with second resolution. The embedding cache identity includes task, side, embedding model name, metadata labels, active graph digest, retrieval flag and Node2Vec settings, without hashing the model weights or implementation versions. The current model loads before cache lookup. [Signatures and checksum utilities](1_SourceCode/kroma/provenance.py)

At finish the application exports checkpoint rows to prediction JSONL, writes metrics JSON and a summary JSON with current pair results, and records the expert-review path. Rows include codes/URIs, labels, text similarity, raw and scored decisions, confidence, parse status, review flag, refinement effect, last raw response and API metrics. The aggregate records core Python source file hashes, the track's provisioning record, the run configuration, Ollama eligibility metadata, timings and API statistics. It does not independently hash all configs, input CSVs, snapshots, provider weights, or the Git revision. The results are ordinary files under `5_Build`. Preserve the exact outputs and independent input hashes when reporting findings. [Output paths and verification](REPRODUCTION.md#10-checkpoints-outputs-and-metric-verification)
