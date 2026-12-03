# KROMA Local — Pipeline Code Walkthrough

The matching pipeline checks pairs of concepts from two ontologies. **SciBERT builds label vectors, Node2Vec builds graph vectors, `VectorStore` retrieves similar neighbor concepts, and the local Ollama model decides whether the two concepts match.** Everything runs through [`MatchingRun.execute()`](1_SourceCode/kroma/pipeline.py#L90), which runs `prepare()`, `score_pairs()`, and `finish()` in order. This guide follows the default Ollama path and notes where the CLI, GUI, and debate modes differ.

```mermaid
flowchart TD
    CLI["CLI run command"] --> Run["MatchingRun.execute"]
    GUI["GUI POST /api/runs"] --> Run
    Run --> P["prepare: configs, Ollama check, CSVs, graphs, checkpoint replay"]
    P --> E["SciBERT label vectors + Node2Vec graph vectors"]
    E --> V["Build separate source and target VectorStores"]
    V --> L["score_pairs: pick evaluation pairs and loop"]
    L --> More{"Next pair?"}
    More -->|"yes"| Saved{"Reuse saved row?"}
    Saved -->|"yes"| Update["Update metrics and progress"]
    Saved -->|"no"| R["Retrieve neighbors and build prompt"]
    R --> O["Call Ollama /api/chat"]
    O --> D["Parse answer and apply confidence threshold"]
    D --> F["Refine graph and queue expert review if needed"]
    F --> W["Write pair to checkpoint"]
    W --> Update
    Update --> More
    More -->|"no"| Out["finish: final refinement, metrics, and 5_Build files"]
```

When refinement is enabled, `score_pairs()` also runs a periodic `offline_refine` step before every fifth pair (before checking if the pair was already in the checkpoint).

## 1. CLI and GUI Entry Points

| Entry | How it starts the pipeline |
|---|---|
| CLI | [`cli.main()`](1_SourceCode/kroma/cli.py#L110) parses `kroma run` (or `python -m kroma.cli run`). [`RunCommand.execute()`](1_SourceCode/kroma/cli.py#L81) creates `MatchingRun(args)`, calls `execute()`, and prints the metrics and summary path. |
| GUI | [`app.js`](1_SourceCode/gui/static/app.js#L191) sends `POST /api/runs`. The [HTTP handler](1_SourceCode/gui/server.py#L385) calls [`GuiRunManager.start_run()`](1_SourceCode/gui/server.py#L141), which builds arguments and starts a [background thread](1_SourceCode/gui/server.py#L224) running `MatchingRun.execute()` with a progress callback. |

`check-ollama` and `GET /api/models` are separate helper commands; `MatchingRun` always checks the chosen model itself during `prepare()`. The GUI uses single-agent Ollama, offline knowledge lookup, and `no_resume=True`. The CLI also supports method preset files and `--debate` mode. [CLI check command](1_SourceCode/kroma/cli.py#L92) · [GUI run args](1_SourceCode/gui/server.py#L181)

## 2. Prepare: Configs, Candidates, and Graphs

[`MatchingRun.prepare()`](1_SourceCode/kroma/pipeline.py#L95) sets the random seed (`42`) for Python and NumPy, sets `KROMA_OFFLINE` based on `--online-kb`, and runs these steps:

1. **Load configs.** [`_load_configs()`](1_SourceCode/kroma/pipeline.py#L271) reads a method preset if `--method_config` and `--llm` are given, or builds default settings directly. It loads the dataset JSON and `dictionary.json` (relative to the project root or `KROMA_ROOT`). [Demo dataset config](1_SourceCode/configs/datasets/demo_small.json) · [Dictionary map](1_SourceCode/configs/dictionary.json) · [Project root helper](1_SourceCode/kroma/paths.py#L7)
2. **Verify model and open output files.** [`_verify_models()`](1_SourceCode/kroma/pipeline.py#L366) calls `POST /api/show` on Ollama to make sure the model (or each debate agent) supports completion and has `<= 4,000,000,000` parameters. [`_open_outputs()`](1_SourceCode/kroma/pipeline.py#L380) creates the run ID, opens the checkpoint JSONL, and prepares the review CSV. [Ollama model check](1_SourceCode/kroma/model_providers/ollama_provider.py#L121)
3. **Load ontologies and pairs.** [`_build_task()`](1_SourceCode/kroma/pipeline.py#L422) calls [`CsvAlignmentLoader.load()`](1_SourceCode/kroma/tasks/loader.py#L78) to build source and target graphs and `(source_key, target_key, label)` pairs, where each key is `(code, uri)`. Dictionaries add extra nodes and parent/child edges. If a `demo_csv` is configured, it is loaded separately.
4. **Sample pairs and gather metadata.** [`build_ontology_matching_task()`](1_SourceCode/kroma/tasks/builder.py#L65) samples up to `sample_sz` positives and negatives, shuffles them, builds separate parent/child maps, and uses the separate `demo_pool` (or builds a disjoint fallback pool). It then enriches metadata for both ontologies. [Metadata helper](1_SourceCode/kroma/tasks/builder.py#L35)
5. **Initialize refinement state.** [`_prepare_graph()`](1_SourceCode/kroma/pipeline.py#L462) merges both graphs, computes node ranks from roots, sets up identity equivalence classes, and runs initial `offline_refine` if enabled. Then [`_replay_checkpoint_refinement()`](1_SourceCode/kroma/pipeline.py#L564) replays any accepted rows already in the checkpoint.

## 3. SciBERT, Node2Vec, and Context Retrieval

### 3.1 Building Concept Embeddings and Vector Stores

During `_build_task()`, [`_enrich_metadata()`](1_SourceCode/kroma/tasks/builder.py#L35) calls [`query_engine.query()`](1_SourceCode/kroma/tasks/query_engine.py#L273) (when knowledge retrieval is enabled) to collect parents, children, synonyms, and labels from dictionaries, ontology maps, SPARQL snapshots, and ConceptNet. Offline snapshot misses simply return empty lists. [Dictionary](1_SourceCode/kroma/tasks/query_engine.py#L87) · [SPARQL](1_SourceCode/kroma/tasks/query_engine.py#L97) · [Ontology](1_SourceCode/kroma/tasks/query_engine.py#L143) · [ConceptNet](1_SourceCode/kroma/tasks/query_engine.py#L152)

| Step | Where it runs | Output |
|---|---|---|
| Load SciBERT | [`_build_stores()`](1_SourceCode/kroma/pipeline.py#L475) calls [`create_embedding_model()`](1_SourceCode/kroma/inference/factory.py#L103), which creates [`HFEmbeddingProvider`](1_SourceCode/kroma/model_providers/embedding_providers.py#L30). | Loads `allenai/scibert_scivocab_uncased` (using `4_TemporalCache/models/scibert/` when present) on CUDA, MPS, or CPU. |
| Encode labels | [`_combined_with_cache()`](1_SourceCode/kroma/pipeline.py#L508) picks the first label per concept (falling back to code) and calls [`BaseEmbeddingModel.encode()`](1_SourceCode/kroma/model_providers/base_model.py#L116) -> [`HFEmbeddingProvider.embed()`](1_SourceCode/kroma/model_providers/embedding_providers.py#L59) on cache miss. | **768-d** text vector per concept (batches of 64, max length 512, CLS token pooling). |
| Add graph features | [`compute_combined_embeddings()`](1_SourceCode/kroma/algorithms/node2vec.py#L66) runs Node2Vec on the merged directed graph and concatenates the vectors. | **128-d graph + 768-d text = 896-d** vector per concept (zero-padded if the graph has no edges). [Node2Vec defaults](1_SourceCode/kroma/config/constants.py#L37) |
| Cache and index | [`_combined_with_cache()`](1_SourceCode/kroma/pipeline.py#L561) caches `text` and `combined` arrays in `4_TemporalCache/embeddings/*.npz`. `_build_stores()` loads them into two `VectorStore` objects. | One cosine-similarity `VectorStore` per side, excluding concepts that belong to the evaluation pool on that side. |

### 3.2 Retrieving Context for Each Pair

[`score_pairs()`](1_SourceCode/kroma/pipeline.py#L149) applies `--size` and `--max-pairs`, then sends each candidate pair to [`_score_pair()`](1_SourceCode/kroma/pipeline.py#L604):

1. **Pair text similarity**: Computes cosine similarity between the source and target **768-d** SciBERT vectors and saves it as `similarity`.
2. **Neighbor retrieval**: Queries each side's `VectorStore` with the concept's **896-d** vector via [`VectorStore.query()`](1_SourceCode/kroma/retrieval/vector_store.py#L21) (`top_k=3`) and formats the neighbor labels into `rag_block`. [Vector queries](1_SourceCode/kroma/pipeline.py#L634)
3. **Examples and metadata**: [`_build_demo_block()`](1_SourceCode/kroma/pipeline.py#L591) samples up to 5 few-shot examples from `demo_pool`, formats parent/child/synonym/label metadata as `meta_block`, and passes `demo_block + meta_block + rag_block` as `context`. [Inference call](1_SourceCode/kroma/pipeline.py#L654)
4. **Prompt term expansion**: [`InferenceStrategy.run()`](1_SourceCode/kroma/agents/inference.py#L124) expands both concepts for the prompt template.

When `--no-knowledge-retrieval` is set, `meta_block` and `rag_block` are left empty and prompt terms stay minimal, while few-shot examples and text similarity still run.

## 4. Ollama Call and Decision Parsing

The HTTP request to Ollama happens at [`requests.post(.../api/chat)`](1_SourceCode/kroma/model_providers/ollama_provider.py#L290) inside `OllamaProvider.create_completion()`. The full path is:

1. [`_score_pair()` calls `agent_inference(..., return_details=True)`](1_SourceCode/kroma/pipeline.py#L654), which is [`agents.inference.infer()`](1_SourceCode/kroma/agents/inference.py#L225). It picks [`SingleModelInference`](1_SourceCode/kroma/agents/inference.py#L208) or `DebateInference` and builds the provider with [`create_inference_model()`](1_SourceCode/kroma/inference/factory.py#L43).
2. [`_run_rounds()`](1_SourceCode/kroma/agents/inference.py#L34) builds the prompt with [`build_task_prompt()`](1_SourceCode/kroma/tasks/prompts/builders.py#L40) (or [`build_round_prompt()`](1_SourceCode/kroma/tasks/prompts/builders.py#L88) for later debate rounds), prepends `context`, and calls [`agent.generate()`](1_SourceCode/kroma/agents/inference.py#L60).
3. [`BaseModel.generate()`](1_SourceCode/kroma/model_providers/base_model.py#L34) calls [`_complete()`](1_SourceCode/kroma/model_providers/base_model.py#L56) with retries. [`OllamaProvider.create_completion()`](1_SourceCode/kroma/model_providers/ollama_provider.py#L257) sends the non-streaming request, and [`parse_response()`](1_SourceCode/kroma/model_providers/ollama_provider.py#L309) extracts the reply text and token counts.
4. [`parse_llm_decision()`](1_SourceCode/kroma/agents/utils.py#L60) strips `<think>` blocks and parses `<answer>` and `<confidence>`. [`evaluate_decision()`](1_SourceCode/kroma/agents/utils.py#L125) applies the confidence threshold (`8.5` by default):
   - Valid `Yes` with `confidence >= 8.5` -> `pred_relation = 1`, `accepted = True`, `decision_status = "accepted"`
   - Valid `No` with `confidence >= 8.5` -> `pred_relation = 0`, `accepted = True`, `decision_status = "rejected"`
   - Below `8.5`, ambiguous, or malformed -> `pred_relation = 0`, `accepted = False`, `decision_status = "uncertain"`, `expert_review = True`

In debate mode, [`majority_vote()`](1_SourceCode/kroma/agents/utils.py#L100) aggregates valid votes across rounds and averages confidence on the winning side. [Default constants](1_SourceCode/kroma/config/constants.py#L1) · [Demo debate config](1_SourceCode/configs/method/ollama/debate/kroma_scibert_demo_small_debate_2A_3R.jsonl) · [GUI error handling](1_SourceCode/gui/server.py#L235)

## 5. Refinement, Outputs, and Checkpoints

| Stage | Where in code | What it does |
|---|---|---|
| Accepted pair refinement | [`_score_pair()`](1_SourceCode/kroma/pipeline.py#L697) -> [`online_refine()`](1_SourceCode/kroma/algorithms/refinement.py#L63) | Merges or splits equivalence classes when `accepted` is true and refinement is enabled. Rank conflicts queue expert-review rows. |
| Periodic & final refinement | [`_prepare_graph()`](1_SourceCode/kroma/pipeline.py#L462), [`_snapshot_refine()`](1_SourceCode/kroma/pipeline.py#L583), [`finish()`](1_SourceCode/kroma/pipeline.py#L187) -> [`offline_refine()`](1_SourceCode/kroma/algorithms/refinement.py#L4) | Builds a quotient graph. `_snapshot_refine()` updates `rank_attr_map` every 5 pairs while keeping the working graph. |
| Saving each pair | [`row = dict(...)`](1_SourceCode/kroma/pipeline.py#L715) -> [`PredictionRepository.append()`](1_SourceCode/kroma/repository.py#L33) and [`ReviewRepository.append()`](1_SourceCode/kroma/repository.py#L70) | Writes and flushes each scored pair to the checkpoint JSONL and writes expert-review rows to CSV when flagged. |
| Finishing the run | [`finish()`](1_SourceCode/kroma/pipeline.py#L187) -> [`calculate_metrics()`](1_SourceCode/kroma/metrics/scoring.py#L25) and [`confusion_counts()`](1_SourceCode/kroma/metrics/scoring.py#L4) | Computes precision, recall, F1, TP/FP/FN/TN, timings, token totals, and source SHA-256 hashes, then writes `5_Build/` files. |

During execution, [`_emit()`](1_SourceCode/kroma/pipeline.py#L78) sends live updates to the GUI's [`on_progress`](1_SourceCode/gui/server.py#L210) callback, which the browser reads via [`pollRun()`](1_SourceCode/gui/static/app.js#L180). The GUI's [`build_csv()`](1_SourceCode/gui/server.py#L246) exports the run's in-memory `pair_results`.

### Output Files

| Path (relative to project root or `KROMA_ROOT`) | Contents |
|---|---|
| `4_TemporalCache/checkpoints/<mode>/<task>/*.jsonl` | Checkpoint JSONL opened by [`get_predicted_pairs_and_file()`](1_SourceCode/kroma/utils/file.py#L49) |
| `5_Build/predictions/<mode>/<task>/<run-id>.jsonl` | Final predictions copied by [`PredictionRepository.copy_to_build()`](1_SourceCode/kroma/repository.py#L40) |
| `5_Build/metrics/<mode>/<task>/<run-id>.metrics.json` | Metrics, config, model info, and source checksums |
| `5_Build/results/<mode>/<task>/<run-id>.summary.json` | Full run summary including `pair_results` |
| `5_Build/reviews/<mode>/<subtask>/expert_queries_<run-id>.csv` | Flagged pairs for expert review |

`<mode>` is `results` by default, or `baseline` with `--baseline`. Note that `--no-resume` skips reusing checkpoint rows during `score_pairs()`, but `_open_outputs()` and `_replay_checkpoint_refinement()` still open an existing matching checkpoint if one exists under that [run signature](1_SourceCode/kroma/provenance.py#L43). For completely clean repeat runs, use a fresh `KROMA_ROOT` or clear `4_TemporalCache/checkpoints/`. [Resume check](1_SourceCode/kroma/pipeline.py#L169) · [Isolation guide](REPRODUCTION.md#7-run-the-demonstration)

## 6. Tracing One Pair (`cardiac_muscle` <-> `myocardium`)

The first row in [`demo_small/eval.csv`](2_Database/datasets/demo_small/eval.csv#L2) pairs `cardiac_muscle` with `myocardium` (`label = 1`). To trace it in a debugger, set a conditional breakpoint at [`_score_pair()`](1_SourceCode/kroma/pipeline.py#L604) with `src_key[0] == "cardiac_muscle" and tgt_key[0] == "myocardium"`:

| Breakpoint | What to check |
|---|---|
| [Embedding cache save](1_SourceCode/kroma/pipeline.py#L561) | `side`, `labels`, `text` shape `(N, 768)`, and `combined` shape `(N, 896)` |
| [Vector neighbor lookup](1_SourceCode/kroma/pipeline.py#L634) | `src_qvec`, `tgt_qvec`, and top-3 hits returned by `VectorStore.query()` |
| [LLM generation](1_SourceCode/kroma/agents/inference.py#L60) | `system_prompt`, `user_prompt`, raw reply text, and token counts |
| [Threshold check](1_SourceCode/kroma/agents/inference.py#L185) | Parsed answer, confidence, `parse_status`, and `decision_status` |
| [Saved prediction row](1_SourceCode/kroma/pipeline.py#L715) | `true_relation`, `raw_prediction`, `pred_relation`, `decision_status`, and `expert_review` |

For automated tests covering these steps, see [test_pipeline_and_offline.py](3_Tests/integration/test_pipeline_and_offline.py#L95), [test_embeddings_and_refinement.py](3_Tests/unit/test_embeddings_and_refinement.py#L12), and [test_parsing_and_thresholds.py](3_Tests/unit/test_parsing_and_thresholds.py#L34).
