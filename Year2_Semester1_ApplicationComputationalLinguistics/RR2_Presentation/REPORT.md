KROMA Local Implementation & Architecture: Comprehensive Study Guide

This study guide provides a detailed synthesis of the KROMA Local system—an offline-capable, local adaptation of the paper KROMA: Ontology Matching with Knowledge Retrieval and Large Language Models (published in The Semantic Web – ISWC 2025 by Lam Nguyen, Erika Barcelos, Roger French, and Yinghui Wu).

1. System Overview and Research Foundation

1.1 Core Mission & Attribution

KROMA Local evaluates binary semantic equivalence between source (O_s) and target (O_t) ontology concepts. It determines whether candidate concept pairs refer to the exact same real-world entity or class.

* Original Publication: ISWC 2025 (LNCS 16140, pp. 629–649).
* Adaptation Goal: Replace cloud-based hosted LLM APIs (OpenAI, TogetherAI) with verified, local Ollama LLM inference (parameter ceiling \le 4,000,000,000), while fixing scientific integrity bugs, enforcing reproducible parameters, supporting Python 3.13, and enabling fully offline execution.
* License: Creative Commons Attribution 4.0 International (CC BY 4.0).

1.2 Upstream Audit & Correctness Fixes

An audit comparing the upstream baseline (ORIGINAL_KROMA_READONLY/, 127 files) with KROMA Local identified several paper-to-code discrepancies and engineering defects that were corrected in the local adaptation:

Component / Issue	Original Upstream Baseline	KROMA Local Corrective Action	Scientific & Engineering Impact
Confidence Threshold (\tau)	Paper specified \tau = 8.5. Code accepted predictions by default unless --active_learning was passed.	Enforces \tau = 8.5 by default in CLI/GUI. Gated at confidence \ge 8.5.	Restores routing of uncertain predictions to expert review.
Temperature	Paper specified T = 0.3. Upstream default was T = 0.7.	Defaulted strictly to T = 0.3.	Restores deterministic reproducibility.
Few-Shot Demonstrations	Upstream sampled demonstrations directly from evaluated test rows and inverted labels (true_relation == 0 mapped to "are related.").	Demonstrations are sampled from an independent held-out demo_pool disjoint from evaluation pairs. Corrected label 1 to "are related.".	Eliminates test-label leakage, feedback loops, and semantic label inversion.
VectorStore Dimensionality	Indexed 896-d concatenated vectors (768-d SciBERT + 128-d Node2Vec), but queried using raw 768-d text vectors.	Queries VectorStore using the candidate node's full 896-d vector; text-only cosine similarity is evaluated on 768-d SciBERT vectors.	Restores dimensional alignment for structural + semantic neighbor retrieval.
Parent/Child Graph Mapping	Upstream builder.py passed {'parent': pm1, 'child': pm1}, duplicating the parent map as the child map.	Built separate, distinct parent and child ontology maps.	Provides accurate directional parent/child context in prompts.
Node2Vec Graph Keying	Passed (code, uri) tuples directly to nx.DiGraph, causing np.random.choice to fail with a 1D array ValueError.	Stringified graph nodes (str(u)) and added empty-graph zero-vector guards.	Prevents runtime crashes during structural embedding generation.
API Metric Keys	Upstream inference emitted "api_calls" while listeners expected "api_call_cnt" and "token_count".	Aligned backend key generation across single-agent and debate inference wrappers.	Accurate token accounting and call auditing.
Reasoning Template Selection	Upstream ignored reasoning=True in prompt building instead of using TASK_REASONING_PROMPT.	Explicitly wired reasoning=True to select TASK_REASONING_PROMPT.	Enables full chain-of-thought prompt rendering.

2. Technical Architecture and Pipeline Mechanics

2.1 Project Directory Structure

KROMA Local organizes codebase responsibilities into a rigid 5-directory layout:

1. 1_SourceCode/: Contains the kroma Python package, Ollama provider, CLI (kroma.cli), web GUI (gui/server.py), system configuration files (configs/), and setup/provisioning scripts (scripts/).
2. 2_Database/: Holds alignment candidate CSVs, raw ontology files, 14 JSONL dictionaries, knowledge snapshots (SPARQL, ConceptNet), and provenance metadata.
3. 3_Tests/: Automated unit, integration, and upstream compatibility tests (25 passing tests).
4. 4_TemporalCache/: Runtime storage for SciBERT/NLTK offline weights (models/), vector embeddings (embeddings/), execution checkpoints (checkpoints/), and logs.
5. 5_Build/: Persistent outputs including prediction JSONLs (predictions/), metric aggregates (metrics/), run summaries (results/), and expert-review CSVs (reviews/).

2.2 End-to-End Execution Lifecycle

The core pipeline (MatchingRun.execute()) operates in four distinct phases across candidate concept pairs:

+-----------------------------------------------------------------------------------+
| 1. LOAD                                                                           |
|    - Verify model metadata via Ollama /api/show (<= 4B parameter budget).        |
|    - Parse alignment CSVs and load disjoint demo_pool.                            |
|    - Merge source/target DAGs, compute node ranks, initialize identity classes.   |
|    - Replay previous accepted checkpoint rows if resuming.                        |
+-----------------------------------------------------------------------------------+
                                          |
                                          v
+-----------------------------------------------------------------------------------+
| 2. RETRIEVE                                                                       |
|    - SciBERT (768-d CLS) + Node2Vec (128-d) -> 896-d combined concept vectors.    |
|    - Build top-3 top-k VectorStore index over non-evaluation concepts.             |
|    - Fetch natural language context (dictionaries, hierarchy, knowledge snapshots)|
|      and sample up to 5 few-shot demonstrations per pair.                         |
+-----------------------------------------------------------------------------------+
                                          |
                                          v
+-----------------------------------------------------------------------------------+
| 3. DECIDE                                                                         |
|    - Prompt Ollama LLM (single model or multi-agent debate; T=0.3, max_tokens=1024).  |
|    - Parse output: extract <answer> (Yes/No) and <confidence> (0-10).              |
|    - Confidence Policy (tau = 8.5):                                               |
|      * Accepted Yes (pred=1, conf >= 8.5) -> Forward to Refinement                |
|      * Accepted No  (pred=0, conf >= 8.5) -> Forward to Refinement                |
|      * Below threshold / Malformed -> Uncertain (pred=0, route to Expert Review)  |
+-----------------------------------------------------------------------------------+
                                          |
                                          v
+-----------------------------------------------------------------------------------+
| 4. REFINE & PERSIST                                                               |
|    - online_refine: Mutate working graph & equivalence classes for accepted pairs.|
|    - Every 5 pairs: Run snapshot offline_refine quotient graph calculation.       |
|    - Persist predictions, metrics JSON, summary JSON, and expert review queries.   |
+-----------------------------------------------------------------------------------+


3. Knowledge Sources, Benchmark Datasets, and System Bounds

3.1 Datasets and Graph Statistics

KROMA Local evaluates seven candidate pool datasets. Runtime graph edges are populated from alignment CSVs and accompanying dictionary records:

Dataset / Track	Domain / Description	Source Concepts / Edges	Target Concepts / Edges	Candidate Pool Size (+ / -)	Shipped Demo Pool (+ / -)
demo_small	Synthetic biomedical demonstration	15 / 3	16 / 0	12 (6 / 6)	10 (5 / 5)
mouse_human	Anatomy (Mouse Adult Gross / NCI Human)	2,739 / 1,807	3,299 / 3,761	1,000 (500 / 500)	16 (8 / 8)
ncit_doid	Disease (NCI Thesaurus / Human Disease)	508 / 0	14,741 / 17,222	1,000 (500 / 500)	16 (8 / 8)
nell_dbpedia	General Knowledge Graphs	5,188 / 0	4,647 / 0	242 (121 / 121)	16 (8 / 8)
yago_wikidata	General Knowledge Graphs	8,368 / 0	9,144 / 0	592 (296 / 296)	16 (8 / 8)
envo_sweet	Biodiversity & Environment	7,057 / 8,719	4,604 / 5,742	1,000 (500 / 500)	16 (8 / 8)
mi_matonto	Materials Science	544 / 560	1,055 / 857	588 (294 / 294)	16 (8 / 8)

Note: Every shipped demonstration pool has zero pair-identity overlap with its corresponding evaluation dataset.

3.2 Knowledge Retrieval Snapshots and Limitations

* Dictionaries: Pre-built JSONL files supply concept labels, synonyms, and subClassOf relationships offline under 2_Database/dictionaries/.
* NCIT / DOID SPARQL Snapshots: Offline JSONL snapshots contain 508 and 14,741 non-blank records respectively.
* DBpedia SPARQL Snapshot: dbpedia_sparql.jsonl is empty because provisioning queries against DBpedia returned 0 skos:altLabel entries for sampled classes.
* ConceptNet Snapshot: conceptnet_snapshot.jsonl is empty due to upstream https://api.conceptnet.io returning HTTP 502 Bad Gateway during provisioning. Lookups safely yield empty lists offline.

3.3 Backend Model Verification Rules

To run locally under Ollama (http://localhost:11434), a language model must pass strict eligibility checks via inspect_ollama_model():

1. Sends POST to /api/show.
2. Extracts integer parameter count from model_info["general.parameter_count"] (or architecture prefix).
3. Rejection Rules:
  * Parameter count > 4,000,000,000 (e.g., qwen3.5:4b has 4,538,986,496 parameters and is rejected; gemma4:12b is rejected).
  * Models explicitly identified as embedding-only (e.g., nomic-embed-text, mxbai-embed-large).
  * Missing or unverifiable parameter counts.
4. Eligible Standard Models: qwen2.5:3b (3,085,938,688 parameters) and deepseek-r1:1.5b (1,777,088,000 parameters).

4. Historical Experimental Execution Results

The table below transcribes historical local execution records run with local Ollama, KROMA_OFFLINE=1, and \tau = 8.5:

Track / Method	Model / Setup	Scored Pairs	Precision	Recall	F1 Score	TP / FP / FN / TN	Expert Reviews	Tokens (In / Out)	Time (s)
demo_small (Full)	qwen2.5:3b	12	1.0000	1.0000	1.0000	6 / 0 / 0 / 6	2	7,559 / 328	26.91
demo_small (Full)	deepseek-r1:1.5b	12	1.0000	0.1667	0.2857	1 / 0 / 5 / 6	11	7,442 / 5,483	80.25
demo_small (Debate)	2-Agent 3-Round (Qwen+DeepSeek)	4	0.0000	0.0000	0.0000	0 / 0 / 2 / 2	4	12,096 / 6,270	93.47
mouse_human (Full)	qwen2.5:3b	40	0.9444	0.7727	0.8500	17 / 1 / 5 / 17	3	28,197 / 1,578	132.61
mouse_human (No KR)	qwen2.5:3b (kroma_nkr)	40	0.6000	0.2727	0.3750	6 / 4 / 16 / 14	18	23,000 / 1,574	121.13
mouse_human (No Ref)	qwen2.5:3b (kroma_nr)	40	0.8462	0.5000	0.6286	11 / 2 / 11 / 16	6	28,086 / 1,982	133.46
ncit_doid (Full)	qwen2.5:3b	40	0.9231	0.5455	0.6857	12 / 1 / 10 / 17	3	30,716 / 964	153.09
envo_sweet (Full)	qwen2.5:3b	40	0.8421	0.7273	0.7805	16 / 3 / 6 / 15	13	25,980 / 1,885	171.00
mi_matonto (Full)	qwen2.5:3b	40	0.9375	0.6250	0.7500	15 / 1 / 9 / 15	13	24,944 / 1,961	131.87
nell_dbpedia (Full)	qwen2.5:3b	40	0.9375	0.8824	0.9091	15 / 1 / 2 / 22	10	24,559 / 1,092	118.82
yago_wikidata (Full)	qwen2.5:3b	40	1.0000	0.7083	0.8293	17 / 0 / 7 / 16	11	24,570 / 1,006	144.50

5. Short-Answer Quiz

Test your understanding of KROMA Local's architecture, modifications, and execution rules.

Questions

1. What parameter ceiling is strictly enforced for local chat models in KROMA Local, and how is it verified prior to execution?
2. How did KROMA Local fix the data leakage and label wording issues found in the upstream few-shot demonstration sampling pipeline?
3. Describe the vector dimensions used for SciBERT embeddings, Node2Vec structural embeddings, VectorStore queries, and text similarity calculations.
4. Explain how KROMA Local handles an LLM response that has a confidence score below 8.5 or contains malformed output tags.
5. What caused the upstream Node2Vec graph walk implementation to fail with ValueError: a must be 1-dimensional, and how was it corrected?
6. Distinguish between the roles of online_refine and periodic offline_refine during a matching run.
7. What defect was identified in the upstream builder.py module regarding directional parent and child mapping?
8. Name the five top-level directories comprising the KROMA Local workspace layout and state the primary responsibility of each.
9. What are the current status and contents of the offline SPARQL/ConceptNet knowledge snapshots for DBpedia and ConceptNet?
10. How are uncertain model predictions categorized during binary precision, recall, and F1 metric evaluations?

6. Quiz Answer Key

1. Parameter Ceiling Enforcement: KROMA Local enforces a strict parameter limit of \le 4,000,000,000 (4 billion) parameters. It verifies this prior to execution by issuing a POST request to Ollama's /api/show endpoint and inspecting the integer general.parameter_count value. Models exceeding this limit (such as qwen3.5:4b at ~4.54B) or models marked explicitly as embedding-only are automatically rejected.
2. Few-Shot Demonstration Fix: Upstream sampled demonstrations directly from evaluated test pairs and mapped true_relation == 0 to "are related.". KROMA Local resolved this by sampling demonstrations from an independent, held-out demo_pool disjoint from evaluation pairs, and correctly rendering label == 1 as "are related." and label == 0 as "are not related.".
3. Embedding Vector Dimensions: Concept label text is encoded into 768-dimensional vectors using SciBERT (CLS pooling). Graph structure is encoded into 128-dimensional vectors using Node2Vec. Concept vectors are concatenated to 896 dimensions to query the VectorStore, while pair-level text similarity is computed strictly on the 768-dimensional SciBERT vectors.
4. Handling Low-Confidence/Malformed Responses: LLM responses with confidence scores below \tau = 8.5 or with missing/ambiguous decision tags are marked as accepted=False and classified as uncertain (pred_relation = 0). These candidate pairs bypass online graph refinement and are routed to 5_Build/reviews/ as CSV rows for human expert review.
5. Node2Vec Tuple Key Fix: The upstream implementation passed raw (code, uri) tuples directly to nx.DiGraph, causing NumPy's np.random.choice(walk_options) to throw a 1D array error when selecting random walk steps. KROMA Local fixed this by stringifying graph keys (str(u)) and adding guards against zero-vector operations on edgeless graphs.
6. Online vs. Offline Refinement: online_refine dynamically updates the working graph adjacency and merges equivalence classes immediately after each accepted model decision (confidence \ge 8.5). Periodic offline_refine runs every 5 pairs to compute quotient graph collapse and leaf/root rank partitions from a graph snapshot, updating node ranks while preserving active working adjacency.
7. Parent/Child Mapping Defect: Upstream builder.py duplicated the source parent map as both parent and child ({'parent': pm1, 'child': pm1}). KROMA Local corrected this by constructing separate parent and child maps, ensuring that directional hierarchy prompts accurately reflect parent and child concepts.
8. Workspace Layout Directories: The workspace consists of: 1_SourceCode/ (adapted package, CLI, GUI, configs, scripts); 2_Database/ (CSVs, ontologies, dictionaries, snapshots); 3_Tests/ (unit, integration, and compatibility tests); 4_TemporalCache/ (model weights, embedding caches, checkpoints); and 5_Build/ (exported predictions, metrics, summaries, and review CSVs).
9. Snapshot Status for DBpedia and ConceptNet: conceptnet_snapshot.jsonl is completely empty because the upstream ConceptNet API returned HTTP 502 Bad Gateway during provisioning. dbpedia_sparql.jsonl is also empty because queries against DBpedia returned zero skos:altLabel entries for sampled terms. Both strategies safely return empty lists offline.
10. Metric Evaluation of Uncertain Predictions: When computing standard binary metrics (P, R, F1 with positive label 1), candidate pairs labeled positive in ground truth that yield an uncertain prediction are evaluated as False Negatives (FN). Ground-truth negative pairs yielding an uncertain prediction are evaluated as True Negatives (TN).

7. Essay Format Questions

Use these open-ended prompts for deeper conceptual analysis and discussion. (Answers are omitted per directive).

1. Comparative Architectural Analysis: Compare the design of the original published KROMA framework with KROMA Local. Analyze how transitioning from hosted API providers (OpenAI/TogetherAI) to local Ollama execution affects model context handling, parameter boundaries, reasoning model behavior (e.g., DeepSeek-R1 <think> truncation), and scientific reproducibility.
2. Impact of Retrieval and Refinement Mechanisms: Using historical ablation results from the mouse_human track (Full F1: 0.8500, No Knowledge Retrieval F1: 0.3750, No Ontology Refinement F1: 0.6286), evaluate the relative scientific contributions of contextual knowledge retrieval versus bisimilarity-based graph refinement in LLM-driven ontology matching.
3. Methodological Rigor and Integrity in AI Artifacts: Discuss the scientific integrity risks introduced by evaluation defects such as test-set demonstration leakage, label inversion, and array dimension mismatches in benchmark codebases. Explain how KROMA Local's isolation strategy guarantees valid evaluation splits.
4. Uncertainty Management and Expert-in-the-Loop Workflow: Analyze KROMA Local’s threshold-gating mechanism (\tau = 8.5) and expert review pipeline. Discuss how confidence gating protects graph integrity during online_refine, and detail the mathematical impact of expert routing on system Precision and Recall metrics.
5. State Governance, Provenance, and Replay Integrity: Examine the checkpointing, cache key signature, and provenance tracking mechanisms in KROMA Local. Discuss how SHA-256 hashing of configuration settings ensures experiment traceability, and identify potential pitfalls when resuming interrupted runs or using flags like --no-resume.

8. Comprehensive Glossary

* 0-10 Confidence Scale: A self-reported numeric score (0.0 to 10.0) generated by the LLM alongside its binary decision. It is parsed from <confidence> tags and compared against threshold \tau = 8.5.
* 896-Dimensional Vector: The concatenated concept embedding formed by combining a 768-d SciBERT label vector and a 128-d Node2Vec graph structural vector. Used to index and query VectorStore.
* Bisimilarity Refinement: An algorithmic process (refinement.py) that maintains graph equivalence classes. It merges concepts deemed equivalent by high-confidence decisions and splits classes when structural or rank conflicts occur.
* CsvAlignmentLoader: A task loading component that reads alignment CSV files, extracts candidate (source, target) pairs and ground-truth relations, and builds runtime directed adjacency graphs.
* DebateInference: A multi-agent inference mode where two LLM agents interact over multiple rounds (e.g., 2 agents, 3 rounds). Votes are aggregated, confidence is averaged across winning votes, and the consensus decision is parsed.
* demo_pool: An explicitly isolated, held-out dataset of candidate pairs used exclusively for sampling balanced positive and negative few-shot demonstrations, guaranteed to be disjoint from evaluation pairs.
* evaluate_decision(): The decision policy function that evaluates parsed LLM output against threshold \tau = 8.5. It outputs accepted (prediction 1 or 0) or uncertain (prediction 0, triggering expert review).
* Expert Review Routing: The process of capturing malformed, ambiguous, or low-confidence (\tau < 8.5) candidate predictions and exporting them as CSV queries to 5_Build/reviews/ for human adjudication.
* HFEmbeddingProvider: Embedding module that loads allenai/scibert_scivocab_uncased locally, applies CLS-token pooling, processes inputs in mini-batches of 64, and targets CUDA, MPS, or CPU backends.
* inspect_ollama_model(): The local verification function that posts to Ollama's /api/show endpoint to check integer parameter counts and enforce the \le 4\text{B} ceiling before allowing execution.
* KROMA_OFFLINE: An environment variable flag (KROMA_OFFLINE=1) that forces the pipeline to rely strictly on local SciBERT weights, NLTK corpora, dictionaries, and pre-provisioned SPARQL/ConceptNet JSONL snapshots.
* MatchingRun: The central orchestration pipeline class (pipeline.py) that manages lifecycle phases: verification, data loading, embedding generation, scoring loop execution, refinement, and artifact persistence.
* Node2Vec: A graph-embedding algorithm (node2vec.py) executed on directed ontology graphs (128-d, walk length 30, 200 walks, p=q=1) to encode structural graph hierarchy into dense vectors.
* offline_refine(): An algorithm that computes graph quotient partitions and longest-path node ranks from roots to leaves on a frozen graph snapshot. Runs initially and periodically every 5 pairs.
* online_refine(): An algorithm that dynamically mutates active working graph equivalence classes and adjacency matrices immediately after each high-confidence LLM prediction.
* OllamaProvider: The backend model provider (ollama_provider.py) enabling non-streamed HTTP communication with a local Ollama daemon (/api/chat) at http://localhost:11434.
* parse_llm_decision(): A strict text-parsing function that strips reasoning tags (such as DeepSeek <think> chains), enforces single unambiguous <answer> values (Yes/No), and extracts numeric confidence.
* Provenance Signature: A 10-character hexadecimal hash derived from SHA-256 over serialized run settings, ensuring unique run identification and tracking configuration state across builds.
* TASK_REASONING_PROMPT: A prompt template specifically structured to instruct reasoning models (e.g., DeepSeek-R1) to generate step-by-step reasoning chains before outputting final answer and confidence tags.
* VectorStore: A normalized cosine-similarity vector index (vector_store.py) used to perform top-k nearest-neighbor retrieval over candidate concept embeddings, enriching prompt contexts with semantic neighbors.
