# KROMA Local pipeline source walkthrough

The matching pipeline evaluates labeled concept pairs from two ontologies. **SciBERT produces text embeddings, Node2Vec adds graph features, the vector store retrieves context, and the Ollama chat model decides whether a candidate pair matches.** The pipeline orchestrates these operations in [`MatchingRun.execute()`](1_SourceCode/kroma/pipeline.py#L96), which calls `prepare()`, `score_pairs()`, and `finish()` in order. This walkthrough follows the default local Ollama path and shows where the CLI, GUI, and debate paths differ.

```mermaid
flowchart TD
    CLI["CLI run command"] --> Run["MatchingRun.execute"]
    GUI["GUI POST /api/runs"] --> Run
    Run --> P["prepare: configuration, model check, CSVs, graphs, checkpoint replay"]
    P --> E["SciBERT label vectors + Node2Vec graph vectors"]
    E --> V["Build separate source and target vector stores"]
    V --> L["score_pairs: select pairs and iterate"]
    L --> More{"Pair available?"}
    More -->|"yes"| Saved{"Reuse saved prediction?"}
    Saved -->|"yes"| Update["Accumulate evaluation and send progress"]
    Saved -->|"no"| R["Retrieve neighbors and assemble the prompt"]
    R --> O["Call Ollama /api/chat"]
    O --> D["Parse answer, apply confidence policy"]
    D --> F["Refine accepted decisions and queue expert review when needed"]
    F --> W["Write pair to checkpoint"]
    W --> Update
    Update --> More
    More -->|"no"| Out["finish: final refinement, metrics, and artifacts"]
```

The scoring loop also runs periodic offline refinement before every fifth candidate when refinement is enabled. That call occurs before the checkpoint reuse check.

## 1. CLI and GUI entry points

| Entry | Source path and handoff |
|---|---|
| CLI | [`cli.main()`](1_SourceCode/kroma/cli.py#L110) parses `kroma run` or `python -m kroma.cli run`. [`RunCommand.execute()`](1_SourceCode/kroma/cli.py#L81) constructs `MatchingRun(args)`, calls `execute()`, and prints the final metrics and summary path. |
| GUI | [`app.js` starts the run](1_SourceCode/gui/static/app.js#L191) with `POST /api/runs`. The [HTTP handler](1_SourceCode/gui/server.py#L385) calls [`GuiRunManager.start_run()`](1_SourceCode/gui/server.py#L141), which prepares pipeline arguments and starts a [worker thread](1_SourceCode/gui/server.py#L224). The worker calls the same `MatchingRun.execute()` and passes a progress callback. |

`check-ollama` and the GUI model-discovery route are separate from a matching run. The matching pipeline performs its own eligibility check during preparation. The GUI selects the Ollama backend and single-agent mode, disables online knowledge lookup, and sets `no_resume=True`. The CLI also accepts method configurations and debate options. [CLI diagnostics](1_SourceCode/kroma/cli.py#L92) · [GUI run arguments](1_SourceCode/gui/server.py#L181)

## 2. Load configuration, candidates, and graphs

[`MatchingRun.prepare()`](1_SourceCode/kroma/pipeline.py#L101) seeds Python and NumPy with the project seed (`42`), sets `KROMA_OFFLINE` according to `--online-kb`, and performs the following work in order.

1. **Resolve configuration.** [`_load_configs()`](1_SourceCode/kroma/pipeline.py#L278) reads a method preset when given both `--method_config` and `--llm`, or assembles defaults for a direct run. It reads the selected dataset configuration and the dictionary-path map. These determine the candidate CSVs, demo CSV, dictionary files, and retrieval strategy names. Project paths are relative to the project root or the `KROMA_ROOT` override. [Dataset example](1_SourceCode/configs/datasets/demo_small.json) · [Dictionary map](1_SourceCode/configs/dictionary.json) · [Root resolution](1_SourceCode/kroma/paths.py#L12)
2. **Verify the chat model and open run outputs.** [`_verify_models()`](1_SourceCode/kroma/pipeline.py#L374) checks the selected Ollama model or configured Ollama debate agents. The provider reads `POST /api/show` metadata and rejects unverifiable parameter counts, counts greater than `4_000_000_000`, and models identified as embedding-only. [`_open_outputs()`](1_SourceCode/kroma/pipeline.py#L388) creates the run ID, opens the prediction checkpoint, and initializes the review CSV. [Ollama model inspection](1_SourceCode/kroma/model_providers/ollama_provider.py#L124)
3. **Load the task.** [`_build_task()`](1_SourceCode/kroma/pipeline.py#L430) calls [`CsvAlignmentLoader.load()`](1_SourceCode/kroma/tasks/loader.py#L78) to produce source/target adjacency and labeled `(source_key, target_key, relation)` triples. A key is a `(code, uri)` tuple. Dictionaries supply additional nodes and parent-to-child edges. The NCIT–DOID loader can expand a CSV row with a list of candidate targets into multiple pairs. A configured demo CSV is read separately when present.
4. **Select candidates and build concept context.** [`build_ontology_matching_task()`](1_SourceCode/kroma/tasks/builder.py#L68) samples up to `sample_sz` from each class and shuffles the combined list. If the input contains no negatives, its fallback constructs unlisted source–target pairs as negatives. The builder uses the explicit demo pool as loaded or selects fallback demonstrations outside the sampled evaluation code-pair identities. It builds parent/child maps and enriches metadata for both ontology sides. [Metadata enrichment](1_SourceCode/kroma/tasks/builder.py#L38)
5. **Initialize refinement state.** [`_prepare_graph()`](1_SourceCode/kroma/pipeline.py#L470) merges the two graphs, keeps isolated candidate nodes, computes root-based ranks, and initializes an identity equivalence map. It calls offline refinement when enabled. Then [`_replay_checkpoint_refinement()`](1_SourceCode/kroma/pipeline.py#L572) reapplies accepted checkpoint decisions whose rows contain both concept keys. This happens before embedding and vector-store setup.

The graphs retain tuple identities. Metadata, embedding maps, and checkpoint lookups use concept codes in some places. When tracing custom data with duplicate codes, inspect both the code and URI in the source and output rows.

## 3. Where SciBERT and retrieval run

### 3.1 Prepare concept metadata and embeddings

Metadata retrieval begins inside `_build_task()`. For each concept, `_enrich_metadata()` calls [`query_engine.query()`](1_SourceCode/kroma/tasks/query_engine.py#L273) when knowledge retrieval is enabled and its inputs are available. The query engine combines configured dictionary, ontology, SPARQL, and ConceptNet strategy results into parents, children, synonyms, and labels. SPARQL and ConceptNet check local snapshots first. In offline mode, snapshot misses contribute empty results. [Dictionary strategy](1_SourceCode/kroma/tasks/query_engine.py#L87) · [SPARQL strategy](1_SourceCode/kroma/tasks/query_engine.py#L111) · [Ontology strategy](1_SourceCode/kroma/tasks/query_engine.py#L143) · [ConceptNet strategy](1_SourceCode/kroma/tasks/query_engine.py#L194)

| Step | Where it runs | Result |
|---|---|---|
| Load the embedder | [`_build_stores()`](1_SourceCode/kroma/pipeline.py#L483) calls [`create_embedding_model("huggingface", …)`](1_SourceCode/kroma/inference/factory.py#L105). [`HFEmbeddingProvider`](1_SourceCode/kroma/model_providers/embedding_providers.py#L30) loads the tokenizer and encoder, preferring the provisioned SciBERT directory when available. | A local Transformers encoder, normally `allenai/scibert_scivocab_uncased`. It selects CUDA, then MPS, then CPU. The model loads before the NumPy cache lookup. |
| Encode labels | [`_combined_with_cache()`](1_SourceCode/kroma/pipeline.py#L516) selects the first metadata label for each node, falling back to its code when label metadata is absent. On a cache miss, [`BaseEmbeddingModel.encode()`](1_SourceCode/kroma/model_providers/base_model.py#L138) delegates to [`HFEmbeddingProvider.embed()`](1_SourceCode/kroma/model_providers/embedding_providers.py#L59). | For default SciBERT, one **768-dimensional** vector per label. The provider runs batches of 64, truncates tokenizer input to 512 tokens, and takes the last hidden state of the first token (CLS). |
| Add structural features | [`compute_combined_embeddings()`](1_SourceCode/kroma/algorithms/node2vec.py#L66) builds a directed NetworkX graph from the merged adjacency, trains Node2Vec when edges exist, and concatenates its output with the text vectors. | **128 structural dimensions + 768 text dimensions = 896 dimensions** per concept. Edgeless graphs receive zero structural vectors. [Node2Vec defaults](1_SourceCode/kroma/config/constants.py#L40) |
| Cache and index | [`_combined_with_cache()` loads or saves the arrays](1_SourceCode/kroma/pipeline.py#L552) as `text` and `combined` entries in `4_TemporalCache/embeddings/*.npz`. [`_build_stores()` populates the indices](1_SourceCode/kroma/pipeline.py#L487). | Two in-memory NumPy cosine stores, one per ontology. The arrays include candidate concepts so they can be used as queries. The stores exclude concepts from the prepared evaluation pool on their respective sides. |

The cache key includes the task and side, embedding model name, selected labels, merged graph digest, retrieval flag, and Node2Vec settings. A cache hit skips encoding and Node2Vec for that side. The current retrieval path builds stores before `score_pairs()` applies the final evaluation limits and keeps them throughout the scoring loop. [Cache identity](1_SourceCode/kroma/pipeline.py#L516) · [Where limits are applied](1_SourceCode/kroma/pipeline.py#L155)

### 3.2 Retrieve context for one candidate pair

[`score_pairs()`](1_SourceCode/kroma/pipeline.py#L155) applies `--size` to the prepared candidate list and then applies a positive `--max-pairs` limit. Each new pair reaches [`_score_pair()`](1_SourceCode/kroma/pipeline.py#L617).

1. **Compute the reported pair similarity.** The scorer takes the source and target **768-dimensional text vectors** and computes their cosine similarity. This becomes the prediction row's `similarity` field. If a node has no stored text vector, the scorer encodes its displayed label.
2. **Retrieve prompt neighbors.** The scorer queries each ontology's store with that side's **896-dimensional combined vector**. [`VectorStore.query()`](1_SourceCode/kroma/retrieval/vector_store.py#L23) computes cosine scores and returns up to three neighbors per side under the default pipeline configuration. The scorer puts their labels into `rag_block`. This search augments the prompt. The pairs to evaluate have already been selected from the task pool. [Vector query call sites](1_SourceCode/kroma/pipeline.py#L647)
3. **Assemble demonstrations and metadata.** [`_build_demo_block()`](1_SourceCode/kroma/pipeline.py#L604) samples up to five examples by default from the demo pool. The scorer formats the candidate concepts' parents, children, synonyms, and labels as `meta_block`. It passes `demo_block + meta_block + rag_block` to the inference layer as `context`. [Context and inference call](1_SourceCode/kroma/pipeline.py#L667)
4. **Expand the prompt terms.** [`InferenceStrategy.run()`](1_SourceCode/kroma/agents/inference.py#L124) uses [`expand_term()`](1_SourceCode/kroma/agents/inference.py#L27), which can query the configured metadata strategies again for the candidate concepts. These structured terms are passed to the template builder alongside the assembled context.

With `--no-knowledge-retrieval`, the scorer omits the metadata and vector-neighbor blocks and the inference layer uses minimal terms. Few-shot demonstrations and text similarity remain available. Preparation still loads the embedder and runs vector-store setup. [Retrieval flag in the scorer](1_SourceCode/kroma/pipeline.py#L635) · [Store setup](1_SourceCode/kroma/pipeline.py#L483)

## 4. Where the LLM runs and how its response becomes a prediction

The actual chat HTTP request is the [`requests.post(.../api/chat)` call](1_SourceCode/kroma/model_providers/ollama_provider.py#L294) in `OllamaProvider.create_completion()`. The path from a scored pair to that request is:

1. [`_score_pair()` calls `agent_inference(..., return_details=True)`](1_SourceCode/kroma/pipeline.py#L667). This is an alias for [`agents.inference.infer()`](1_SourceCode/kroma/agents/inference.py#L225), which selects [`SingleModelInference` or `DebateInference`](1_SourceCode/kroma/agents/inference.py#L208). Agent factories call [`create_inference_model()`](1_SourceCode/kroma/inference/factory.py#L45) to construct the backend-specific provider and model wrapper.
2. [`_run_rounds()`](1_SourceCode/kroma/agents/inference.py#L34) builds the system and user prompts, prepends the context, and calls [`agent.generate()`](1_SourceCode/kroma/agents/inference.py#L60). [`build_task_prompt()`](1_SourceCode/kroma/tasks/prompts/builders.py#L40) chooses the normal or reasoning template. Debate uses subsequent [round and final templates](1_SourceCode/kroma/tasks/prompts/builders.py#L88) with previous judgments.
3. [`BaseModel.generate()`](1_SourceCode/kroma/model_providers/base_model.py#L38) passes the messages through [`_complete()`](1_SourceCode/kroma/model_providers/base_model.py#L87), which retries transient provider failures. [`OllamaProvider.create_completion()`](1_SourceCode/kroma/model_providers/ollama_provider.py#L260) sends the non-streaming request with model name, messages, temperature, token limit, context length, and seed. [`parse_response()`](1_SourceCode/kroma/model_providers/ollama_provider.py#L313) returns assistant text and Ollama's prompt and completion token counts.
4. [`parse_llm_decision()`](1_SourceCode/kroma/agents/utils.py#L60) strips reasoning blocks and parses answer and confidence tags. [`evaluate_decision()`](1_SourceCode/kroma/agents/utils.py#L129) applies the confidence policy after the generation or vote. The default threshold is **8.5**, inclusive. Accepted `Yes` gives prediction `1`. A valid `No` at or above the threshold gives prediction `0` with `accepted=True` and status `rejected`. Malformed, ambiguous, or below-threshold answers become `uncertain` with prediction `0`, `accepted=False`, and a review flag. The optional active-learning gate is applied after the threshold check.

The default model is `qwen2.5:3b`. Single-agent mode uses one agent in one round. The supplied two-agent, three-round demo configuration can make six generation calls per fresh pair. Debate aggregates valid votes across rounds and uses the mean confidence of the winning answer. Acceptance also depends on the final parsed response status. An unhandled request failure can fail the run rather than produce an uncertain prediction. [Default settings](1_SourceCode/kroma/config/constants.py#L2) · [Demo debate configuration](1_SourceCode/configs/method/ollama/debate/kroma_scibert_demo_small_debate_2A_3R.jsonl) · [Voting](1_SourceCode/kroma/agents/utils.py#L104) · [GUI worker failure handling](1_SourceCode/gui/server.py#L235)

## 5. Refine the graph, persist rows, and finish the run

| When | Source | What happens |
|---|---|---|
| After an accepted decision | [`_score_pair()` refinement branch](1_SourceCode/kroma/pipeline.py#L707) → [`online_refine()`](1_SourceCode/kroma/algorithms/refinement.py#L64) | If refinement is enabled, update graph/equivalence state for accepted positive and negative decisions. Conflicting edges can add an expert-review request. The stored `pred_relation` remains the confidence-gated model decision. |
| During preparation, before each fifth pair, and at finish | [`_prepare_graph()`](1_SourceCode/kroma/pipeline.py#L470), [`_snapshot_refine()`](1_SourceCode/kroma/pipeline.py#L596), and [`finish()`](1_SourceCode/kroma/pipeline.py#L193) → [`offline_refine()`](1_SourceCode/kroma/algorithms/refinement.py#L4) | Compute a quotient graph. Preparation and finish discard the returned adjacency. The periodic call uses the quotient to recompute the rank map while retaining the active adjacency. The pipeline does not rebuild the retrieval stores here. |
| After a new pair is scored | [Row assembly](1_SourceCode/kroma/pipeline.py#L728) → [`PredictionRepository.append()`](1_SourceCode/kroma/repository.py#L33) and [`ReviewRepository.append()`](1_SourceCode/kroma/repository.py#L70) | Append and flush the checkpoint row and write review CSV rows when needed. The checkpoint row records code/URI, text cosine, ground truth, raw and scored predictions, parse and decision status, confidence, review flag, API counts, and the last raw model response. For debate, earlier responses contribute to the decision without being written as separate raw-response fields. |
| At completion | [`finish()`](1_SourceCode/kroma/pipeline.py#L193) → [`calculate_metrics()`](1_SourceCode/kroma/metrics/scoring.py#L25) and [`confusion_counts()`](1_SourceCode/kroma/metrics/scoring.py#L4) | Calculate precision, recall, F1, and confusion counts from the selected rows. Ground truth `1` is positive. An uncertain positive becomes a false negative because its scored prediction is `0`. Results include expert-review counts, token and call totals, timing, configuration, model metadata, and source checksums. |

`--no-refinement` disables the refinement calls. The merged input graph still supplies structure for Node2Vec, and uncertain model decisions can still go to review. [Graph and embedding setup](1_SourceCode/kroma/pipeline.py#L470) · [Review branch](1_SourceCode/kroma/pipeline.py#L723)

After each scored or reused row, [`_emit()`](1_SourceCode/kroma/pipeline.py#L78) passes the phase, processed count, and pair results to the GUI's [progress callback](1_SourceCode/gui/server.py#L210). The browser [polls the run endpoint](1_SourceCode/gui/static/app.js#L180). The CLI receives the returned summary directly. The GUI's [CSV export](1_SourceCode/gui/server.py#L246) serializes the run's in-memory pair results.

### 5.1 Output files and checkpoint reuse

| File location relative to the project or experiment root | Writer and content |
|---|---|
| `4_TemporalCache/checkpoints/<mode>/<task>/*.jsonl` | [Checkpoint loader](1_SourceCode/kroma/utils/file.py#L58) and prediction repository. One new JSONL row is appended for each fresh scored pair. |
| `5_Build/predictions/<mode>/<task>/<run-id>.jsonl` | [`PredictionRepository.copy_to_build()`](1_SourceCode/kroma/repository.py#L40) exports the rows in the open prediction repository. |
| `5_Build/metrics/<mode>/<task>/<run-id>.metrics.json` | Aggregate metrics and run metadata written by `finish()`. |
| `5_Build/results/<mode>/<task>/<run-id>.summary.json` | The run summary including the current `pair_results`. |
| `5_Build/reviews/<mode>/<subtask>/expert_queries_<run-id>.csv` | Requests for expert review, with the reason and any conflicting edge. |

`<mode>` is `results` by default and `baseline` with `--baseline`. With resume enabled, the scoring loop can reuse a saved row by source and target code, update aggregate metrics, and skip retrieval and LLM inference for that pair. The API counters summarize generation performed in the current execution. `--no-resume` bypasses scoring-loop reuse, but preparation can still open and replay the matching checkpoint. A repeat can therefore export old rows together with the new rows. Use a fresh experiment root or an empty matching checkpoint for independent runs. [Resume condition](1_SourceCode/kroma/pipeline.py#L174) · [Run signature and ID](1_SourceCode/kroma/provenance.py#L43) · [Experiment isolation](REPRODUCTION.md#7-run-the-demonstration)

## 6. Trace one real input row through the code

The first data row in [`demo_small/eval.csv`](2_Database/datasets/demo_small/eval.csv#L2) associates `cardiac_muscle` with `myocardium` and has ground truth `1`. The builder shuffles the task pool, so it may be scored at a different index. To inspect that pair, set a conditional breakpoint at [`_score_pair()` entry](1_SourceCode/kroma/pipeline.py#L617) with `src_key[0] == "cardiac_muscle" and tgt_key[0] == "myocardium"`. Use a fresh checkpoint and an evaluation size that includes the pair.

| Breakpoint | What to inspect |
|---|---|
| [Embedding cache or encoder](1_SourceCode/kroma/pipeline.py#L552) | `side`, `labels`, and the loaded or computed array shapes. The default text array has 768 columns and the combined array has 896. This breakpoint runs during preparation. |
| [Neighbor lookup](1_SourceCode/kroma/pipeline.py#L645) | `src_qvec`, `tgt_qvec`, and the store hits after the two queries. An empty store yields no retrieved neighbors. |
| [Agent generation](1_SourceCode/kroma/agents/inference.py#L60) | `system_prompt`, `user_prompt`, and the returned text and token counts. The candidate's own `true_relation` is used when recording and evaluating the result. The shown example labels come from the separate demo pool. |
| [Decision evaluation](1_SourceCode/kroma/agents/inference.py#L185) | The parsed answer, confidence, parse status, and resulting decision. For example, a hypothetical reply of `<answer>Yes</answer><confidence>9</confidence>` would produce `pred_relation=1` under the default policy. |
| [Prediction row](1_SourceCode/kroma/pipeline.py#L728) | Compare `true_relation`, `raw_prediction`, `pred_relation`, `decision_status`, and `expert_review`. These fields explain how the row contributes to evaluation and whether it needs review. |

For runnable commands see [`REPRODUCTION.md`](REPRODUCTION.md). The [pipeline integration tests](3_Tests/integration/test_pipeline_and_offline.py#L95) trace phase order and artifact creation with substitute embedding and chat providers. The [vector/refinement](3_Tests/unit/test_embeddings_and_refinement.py#L12) and [decision threshold](3_Tests/unit/test_parsing_and_thresholds.py#L34) tests exercise the boundaries between these stages.
