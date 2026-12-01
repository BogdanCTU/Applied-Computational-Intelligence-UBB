KROMA Local V2: Comprehensive Study Guide & Technical Report

1. Research Foundation & Project Overview

1.1 What is Ontology Matching?

Ontologies represent formal, structured knowledge domains consisting of entities (classes, concepts, properties) and the relationships between them. In formal terms, an ontology can be represented as a Directed Acyclic Graph (DAG):

O = (C, E)

where C denotes the set of concept nodes (entities with labels, definitions, and code identifiers) and E represents the set of directed structural edges (typically representing subsumption or parent-to-child is-a relationships).

Ontology Matching (also known as ontology alignment) is the process of identifying semantic correspondences (equivalence or subsumption relations) between entities of two distinct ontologies, O_s = (C_s, E_s) (Source Ontology) and O_t = (C_t, E_t) (Target Ontology). Given a candidate concept pair (c_s, c_t) where c_s \in C_s and c_t \in C_t, the goal is to determine a binary equivalence function:

f(c_s, c_t) \in \{0, 1\}

where 1 indicates that c_s and c_t are semantically equivalent ("are related"), and 0 indicates that they are not.

1.2 Scientific Background & Purpose of KROMA

The original research paper, "KROMA: Ontology Matching with Knowledge Retrieval and Large Language Models", was authored by Lam Nguyen, Erika Barcelos, Roger French, and Yinghui Wu, published in The Semantic Web – ISWC 2025 (LNCS 16140, pp. 629–649).

Traditional ontology matching relies heavily on hand-crafted lexical rules, string metrics, or purely structural graph algorithms. While effective in narrow domains, these techniques struggle with complex semantic variations, domain-specific jargon, and structural heterogeneity. Large Language Models (LLMs) possess vast world knowledge, but raw LLM prompting suffers from hallucinations, high operational cost, lack of structural awareness, and unpredictable output formats.

KROMA bridges this gap by proposing a four-pillar hybrid pipeline:

1. Knowledge Retrieval: Enriching concept pairs with external dictionaries, background ontologies, SPARQL knowledge graphs, and ConceptNet snapshots.
2. Hybrid Embeddings & Retrieval-Augmented Generation (RAG): Combining textual semantic embeddings (SciBERT) with graph topological embeddings (Node2Vec) to query vector stores for contextual neighbor retrieval.
3. LLM Decision & Multi-Agent Debate: Prompting LLMs with structured domain context, balanced few-shot demonstrations, and retrieved vector neighbors to judge semantic equivalence under strict confidence gating.
4. Graph Refinement (Bisimilarity & Ranks): Enforcing formal topological consistency over predictions using online incremental graph updates and periodic offline quotient-graph refinement.

1.3 KROMA Local V2 Adaptation & Scientific Integrity Enhancements

KROMA Local V2 is a faithful, fully offline-capable local adaptation of the original KROMA framework. It eliminates dependencies on external cloud APIs (such as OpenAI or TogetherAI) by deploying local models via Ollama under a strict ceiling of 4 billion parameters (\le 4\text{B}).

+-----------------------------------------------------------------------------------+
|                            KROMA Local V2 Architecture                            |
+----------------------------------------+------------------------------------------+
| Original Paper / Upstream Baseline     | Local V2 Adaptation                      |
+----------------------------------------+------------------------------------------+
| • Hosted Cloud APIs (OpenAI/TogetherAI)| • Verified Local Ollama (<= 4B params)   |
| • Live Web Queries (ConceptNet/SPARQL) | • Snapshot-First / Offline Lookup        |
| • Implicit/Unenforced Conf. Threshold  | • Strict Tau = 8.5 Confidence Threshold  |
| • Evaluated Pair Feedback in Demos    | • Strictly Disjoint Few-Shot Demo Pools  |
| • Vector Store Query Dimension Mismatch| • Aligned 896-d Vector Search            |
| • Parent/Child Map Keying Duplications | • Fixed Graph Adjacency & Code Keying    |
+----------------------------------------+------------------------------------------+


Key scientific-integrity corrections and engineering enhancements introduced in KROMA Local V2 include:

* Strict Parameter Verification (\le 4\text{B}): Every Ollama model undergoes pre-execution inspection (POST /api/show). The system verifies the integer general.parameter_count (or architecture prefix) and enforces a strict ceiling of 4,000,000,000 parameters (rejecting models like qwen3.5:4b at 4.53\text{B} or gemma4:12b at 12.38\text{B}, as well as embedding-only models).
* Enforced Confidence Threshold (\tau = 8.5): While upstream code defaulted accept = True, KROMA Local V2 adheres to paper Sections 1, 6.1, and Appendix C, accepting LLM predictions only when self-reported confidence c \ge 8.5. Low-confidence or malformed responses are gated to expert_review = True with prediction value 0.
* Disjoint Few-Shot Demonstration Pools: Upstream pipeline.py sampled demonstrations from evaluated test pairs, introducing feedback leakage and inverted label wording for un-matched pairs. KROMA Local V2 draws demonstrations from an independent, held-out demonstration pool that is completely disjoint from evaluation pair identities, and correctly maps label 1 to "are related."
* Vector Store Dimensionality Alignment: Upstream code indexed 896-dimensional concatenated (SciBERT + Node2Vec) vectors but queried the index using raw 768-dimensional text vectors. Local V2 queries the vector store using the candidate node's full 896-d combined vector while keeping text cosine similarity calculations on 768-d SciBERT vectors.
* Graph Adjacency & Key Alignment: Fixed a structural bug in upstream builder.py that passed {'parent': pm1, 'child': pm1} (duplicating the parent map as the child map), repaired string/tuple keying mismatches, and added string guards to Node2Vec graph initialization.

2. Theoretical Concepts & Implementation Mapping

To provide a complete scientific understanding, the theoretical concepts underpinning KROMA Local V2 are detailed below alongside their exact mathematical formulations and codebase realizations.

Theoretical vs. Implementation Mapping Matrix

Theoretical Concept	Mathematical / Logical Formulation	KROMA Local V2 Implementation Module & Symbol
Ontology DAG & Adjacency	O=(C,E), Parent Map P(c), Child Map C(c)	tasks/loader.py (CsvAlignmentLoader), tasks/builder.py
Root-Based Node Rank	R(u) = \max_{\text{path } r \rightsquigarrow u} \text{dist}(r, u)	algorithms/utils.py (compute_node_ranks)
Textual Embeddings	\vec{v}_{\text{text}} = \text{SciBERT}_{\text{CLS}}(\text{label}(c)) \in \mathbb{R}^{768}	model_providers/embedding_providers.py (HFEmbeddingProvider)
Structural Embeddings	\vec{v}_{\text{struct}} = \text{Node2Vec}(G, d=128, p=1, q=1)	algorithms/node2vec.py (Node2Vec)
Combined Vector Fusion	\vec{v}_{\text{comb}} = [\vec{v}_{\text{text}} \,|\, \vec{v}_{\text{struct}}] \in \mathbb{R}^{896}	pipeline.py (MatchingRun._prepare_embeddings)
Vector Retrieval (RAG)	\cos(\theta) = \frac{\vec{u} \cdot \vec{v}}{|\vec{u}| |\vec{v}|}, Top-k cosine search	retrieval/vector_store.py (VectorStore.search)
Knowledge Retrieval Strategy	Context Fusion: K(c) = \bigcup \text{Strategy}_i(c)	tasks/query_engine.py (QueryEngine, DictionaryStrategy, etc.)
Prompt Assembly	System + Demos (N \le 5) + Metadata + Vector Hits	tasks/prompts/builders.py (build_task_prompt, build_round_prompt)
LLM Inference & Parsing	Extract <ans>Yes|No</ans>, <conf>0-10</conf>, strip <think>	agents/utils.py (parse_llm_decision), agents/inference.py
Confidence Policy	Accept if c \ge 8.5; else gate to Expert Review	agents/utils.py (evaluate_decision)
Online Refinement	Merge equivalence classes I(c_s) = I(c_t), check conflicts	algorithms/refinement.py (online_refine)
Offline Refinement	Bisimilarity quotient partitioning G / \sim, rank update	algorithms/refinement.py (offline_refine)
Evaluation Metrics	P = \frac{TP}{TP+FP}, R = \frac{TP}{TP+FN}, F_1 = \frac{2PR}{P+R}	metrics/scoring.py (calculate_metrics, confusion_counts)

2.1 Detailed Breakdown of Theoretical Concepts

Ontologies, DAGs, and Node Ranks

Ontologies are structured as DAGs. Topological depth is measured using node ranks. Note that while paper Section 2 defines ranks relative to leaf nodes, the executable upstream and local code calculates node ranks based on the longest path distance from a root node:

\text{Rank}(u) = \max_{r \in \text{Roots}, r \rightsquigarrow u} \text{length}(r \rightsquigarrow u)

Root nodes are assigned a rank of 0. Children of roots receive rank 1, and deeper descendants receive higher ranks.

       [ Root Concept ] (Rank 0)
          /         \
         v           v
  [ Sub-class A ]  [ Sub-class B ] (Rank 1)
        |
        v
  [ Leaf Concept C ] (Rank 2)


Textual & Structural Embeddings (SciBERT + Node2Vec)

To capture both natural language semantics and graph topology, KROMA constructs an 896-dimensional dense vector for each concept:

1. Textual Vector (\vec{v}_{\text{text}} \in \mathbb{R}^{768}): Generated using the pre-trained allenai/scibert_scivocab_uncased model. The concept label (and optional description) is passed through the model, and the hidden state of the [CLS] token from the final layer is extracted via PyTorch (with mini-batch size 64).
2. Structural Vector (\vec{v}_{\text{struct}} \in \mathbb{R}^{128}): Generated via Node2Vec random walks on the merged ontology graph. Parameters are set to: dimensions d=128, walk length l=30, number of walks n=200, return parameter p=1, in-out parameter q=1, workers=4, and random seed 42. Edgeless graphs are safely assigned zero-filled vectors.
3. Fusion Vector (\vec{v}_{\text{comb}} \in \mathbb{R}^{896}):

\vec{v}_{\text{comb}} = \vec{v}_{\text{text}} \oplus \vec{v}_{\text{struct}}

Vector Search and RAG

Two separate VectorStore instances (one for the source ontology, one for the target ontology) are populated with the 896-d combined vectors of non-evaluation concepts. For a given candidate concept c_s, vector search retrieves the top-k (k=3) nearest neighbors c_t' \in C_t based on cosine similarity:

\text{Sim}(\vec{u}, \vec{v}) = \frac{\vec{u} \cdot \vec{v}}{\|\vec{u}\|_2 \|\vec{v}\|_2}

Zero-norm vectors are guarded to return 0.0 similarity, preventing \text{NaN} floating-point errors.

Knowledge Retrieval Strategies

KROMA queries four knowledge sources via query_engine.py:

1. DictionaryStrategy: Reads cached local JSONL dictionary files containing synsets, definitions, and cross-references.
2. OntologyStrategy: Extracts structural parents, children, and immediate semantic neighbors directly from graph parent/child maps.
3. SparqlStrategy: Queries pre-computed SPARQL snapshots (ncit_sparql.jsonl, doid_sparql.jsonl) for alternative labels (skos:altLabel) and external identifiers.
4. ConceptNetStrategy: Inspects local ConceptNet snapshot files (conceptnet_snapshot.jsonl) for assertions and commonsense relations.

LLM Agents & Prompt Engineering

KROMA formats the gathered evidence into structured prompts.

* Single-Agent Inference: A single LLM receives a system prompt, up to 5 balanced few-shot demonstrations from the isolated demo pool, concept metadata (parents, children, synonyms), and retrieved top-3 vector context hits.
* Two-Agent Debate (3-Round): Two distinct agents iterate over three rounds. In Round 1, both agents independently evaluate the pair. In Rounds 2 and 3, each agent receives the opponent's previous decision and reasoning, attempting to reach a consensus.
* Reasoning Template: When --reasoning is enabled, build_task_prompt switches to TASK_REASONING_PROMPT, instructing the model to output explicit chain-of-thought tags (<think>...</think>).

Confidence Thresholding (\tau = 8.5) & Decision Gating

Model responses are parsed by parse_llm_decision(), which strips reasoning tags and extracts the binary decision a \in \{\text{Yes}, \text{No}\} and self-reported confidence c \in [0, 10]. evaluate_decision() applies the strict policy:

\text{Accepted Prediction} = \begin{cases} 1 & \text{if } a = \text{Yes} \text{ and } c \ge 8.5 \ 0 & \text{if } a = \text{No} \text{ and } c \ge 8.5 \ \text{Uncertain (Expert Review)} & \text{if } c < 8.5 \text{ or response is malformed/ambiguous} \end{cases}

                          [ LLM Raw Response ]
                                   |
                                   v
                      [ parse_llm_decision() ]
                    (Strip <think>, extract answer/conf)
                                   |
                                   v
                       Is response valid JSON/tags?
                          /                 \
                     (Yes)                   (No)
                       /                       \
        Is Confidence >= 8.5?                [ Mark Uncertain ]
           /             \                   (pred=0, accept=False,
        (Yes)           (No)                 expert_review=True)
         /                 \                          |
  [ Accepted ]        [ Mark Uncertain ]              v
(pred=1 or 0,         (pred=0, accept=False,     [ Queue Review ]
 accept=True)         expert_review=True)       (Write to 5_Build/reviews)
      |                    |
      v                    |
[ online_refine() ] <------+


Graph Refinement (Bisimilarity & Ranks)

* Online Refinement (online_refine): Executes immediately after an accepted prediction. If accepted as positive (1), the system merges the equivalence classes I(c_s) and I(c_t). If a structural contradiction is created (e.g., merging nodes creates a cyclic subsumption or violates hierarchy rules), a conflict edge is returned and queued for expert review.
* Offline Refinement (offline_refine): Computes a bisimilarity quotient graph G / \sim, partitioning nodes into maximum bisimulation equivalence classes based on structural rank parity. In MatchingRun, every 5 candidate pairs, _snapshot_refine() executes offline refinement on a copy of the graph to update topological node ranks across the active network.

Evaluation Metrics

Metrics are computed over processed or replayed candidate pairs using calculate_metrics(). Given True Positives (TP), False Positives (FP), False Negatives (FN), and True Negatives (TN):

\text{Precision } (P) = \frac{TP}{TP + FP}

\text{Recall } (R) = \frac{TP}{TP + FN}

F_1 \text{ Score} = \frac{2 \cdot P \cdot R}{P + R}

Crucial Scoring Rule: Scored pair count is defined by the actual processed/reused candidate pool prefix, not the full Cartesian product of concept sets. Uncertain decisions on positive ground-truth pairs count as False Negatives (FN), and uncertain decisions on negative ground-truth pairs count as True Negatives (TN).

3. System Architecture, Technologies & Codebase Breakdown

3.1 Five-Directory Project Layout

The repository is structured into five distinct, isolated top-level directories managed by CWD-independent path resolution (1_SourceCode/kroma/paths.py):

RR2_KROMA_LOCAL_V2/
├── 1_SourceCode/              # Python source, GUI, configs, scripts
│   ├── kroma/                 # Core Python engine package
│   ├── gui/                   # ThreadingHTTPServer web interface & assets
│   ├── configs/               # Dataset JSONs, dictionary maps, method configs
│   └── scripts/               # Platform setup & provisioning scripts
├── 2_Database/                # Input candidate CSVs, ontologies, dictionaries, snapshots
│   ├── candidates/            # Pair candidate CSV files per track
│   ├── dictionaries/          # Local JSONL concept dictionaries
│   ├── knowledge/             # Local SPARQL & ConceptNet JSONL snapshots
│   └── provenance.json        # Data procurement hashes & metadata
├── 3_Tests/                   # Automated test suite (compatibility, unit, integration)
├── 4_TemporalCache/           # Ignored runtime caches (SciBERT/NLTK weights, vectors, checkpoints)
└── 5_Build/                   # Output predictions, metrics JSONs, summaries, review CSVs


3.2 Python Module & Symbol Inventory

Directory / Module	Key Functions & Classes	Principal Responsibilities
1_SourceCode/kroma/cli.py	RunCommand, main()	CLI argument parsing, subcommands (run, check-ollama, list-models).
1_SourceCode/kroma/pipeline.py	MatchingRun	Central execution engine orchestrating Load, Retrieve, Decide, and Refine.
1_SourceCode/kroma/paths.py	get_project_root(), get_path()	Resolves paths across all 5 directories dynamically.
1_SourceCode/kroma/provenance.py	compute_checkpoint_signature()	Generates immutable SHA-256 signatures for run configurations.
1_SourceCode/kroma/model_providers/ollama_provider.py	OllamaProvider, inspect_ollama_model()	Communicates with local Ollama daemon, verifies \le 4\text{B} parameter budget.
1_SourceCode/kroma/model_providers/embedding_providers.py	HFEmbeddingProvider, STEmbeddingProvider	Computes SciBERT 768-d embeddings with PyTorch batching (batch size 64).
1_SourceCode/kroma/retrieval/vector_store.py	VectorStore	Indexes 896-d combined vectors; performs cosine top-k context retrieval.
1_SourceCode/kroma/algorithms/node2vec.py	Node2Vec	Generates 128-d structural graph embeddings using random walks.
1_SourceCode/kroma/algorithms/refinement.py	online_refine(), offline_refine()	Executes online equivalence class updates and offline quotient collapse.
1_SourceCode/kroma/algorithms/utils.py	compute_node_ranks(), merge_graphs()	Computes root-based DAG node ranks and merges source/target ontologies.
1_SourceCode/kroma/tasks/loader.py	CsvAlignmentLoader, OwlOntologyLoader	Loads candidate pair CSVs and parses RDF/OWL structural ontologies.
1_SourceCode/kroma/tasks/builder.py	build_ontology_matching_task()	Constructs graph maps, parent/child links, and isolated demo pools.
1_SourceCode/kroma/tasks/query_engine.py	QueryEngine, *Strategy	Aggregates context from Dictionaries, SPARQL, Ontologies, and ConceptNet.
1_SourceCode/kroma/tasks/prompts/builders.py	build_task_prompt(), build_round_prompt()	Assembles prompts with metadata, RAG context, and few-shot examples.
1_SourceCode/kroma/agents/inference.py	SingleModelInference, DebateInference	Executes LLM inference calls, handles multi-agent multi-round debate.
1_SourceCode/kroma/agents/utils.py	parse_llm_decision(), evaluate_decision()	Enforces \tau=8.5 confidence policy, strips <think> tags, validates JSON.
1_SourceCode/kroma/metrics/scoring.py	calculate_metrics(), confusion_counts()	Computes TP, FP, FN, TN, Precision, Recall, and F_1 score.
1_SourceCode/gui/server.py	ThreadingHTTPServer, GuiRunManager	Hosts local HTTP web interface on 127.0.0.1:8765 with thread locking.

3.3 Core Frameworks, Libraries & Local Execution Setup

KROMA Local V2 is built on Python \ge 3.13, < 3.14 (pinned runtime setuptools \ge 68, < 81).

* PyTorch & Transformers: transformers loads allenai/scibert_scivocab_uncased. The embedder automatically detects hardware acceleration, selecting cuda if available, falling back to Apple Silicon mps, and defaulting to cpu.
* NetworkX & Node2Vec: Graph structures are constructed using networkx.DiGraph. Structural walks are processed via node2vec. Nodes are explicitly stringified (str(u)) to avoid NumPy array casting bugs when nodes are represented as (code, uri) tuples.
* Ollama Local Daemon Integration: Local chat model inference communicates via http://localhost:11434.

Strict \le 4\text{B} Model Parameter Verification Algorithm

Before initiating any matching run, inspect_ollama_model() performs strict qualification checks against the local Ollama daemon:

# Conceptual logic of Ollama model verification in model_providers/ollama_provider.py
def inspect_ollama_model(model_name: str, base_url: str = "http://localhost:11434"):
    response = requests.post(f"{base_url}/api/show", json={"name": model_name})
    if response.status_code != 200:
        return {"eligible": False, "reason": "Model show endpoint failed"}
    
    data = response.json()
    model_info = data.get("model_info", {})
    
    # Rejection Check 1: Reject explicit embedding models
    details = data.get("details", {})
    if details.get("family") == "nomic-bert" or "embed" in model_name:
        return {"eligible": False, "reason": "Embedding-only model rejected"}
        
    # Rejection Check 2: Extract parameter count integer
    param_count = model_info.get("general.parameter_count")
    if not param_count:
        # Search architecture-prefixed parameter keys
        for k, v in model_info.items():
            if k.endswith(".parameter_count") and isinstance(v, int):
                param_count = v
                break
                
    if not param_count or not isinstance(param_count, int):
        return {"eligible": False, "reason": "Unverifiable parameter count"}
        
    # Rejection Check 3: Enforce <= 4,000,000,000 parameter budget
    if param_count > 4_000_000_000:
        return {
            "eligible": False, 
            "reason": f"Parameter count {param_count} exceeds 4B ceiling"
        }
        
    return {"eligible": True, "parameter_count": param_count}


3.4 Web Graphical User Interface Architecture

KROMA Local V2 includes a zero-dependency browser-based GUI powered by Python’s standard library http.server.ThreadingHTTPServer, running by default at http://127.0.0.1:8765.

+-----------------------------------------------------------------------------------+
|                            Local Browser UI (HTML/JS)                             |
+-----------------------------------------------------------------------------------+
        |                                   ^
   REST API Calls                      Polling JSON Updates
(POST /api/runs)                     (GET /api/runs/current)
        v                                   |
+-----------------------------------------------------------------------------------+
|                        ThreadingHTTPServer (gui/server.py)                        |
|                                                                                   |
|  +-----------------------------------------------------------------------------+  |
|  |                GuiRunManager (Thread Safety via RLock)                      |  |
|  |                                                                             |  |
|  |   Active Worker Check ---> [ MatchingRun.execute() ] (Background Thread)    |  |
|  +-----------------------------------------------------------------------------+  |
+-----------------------------------------------------------------------------------+
                                        |
                               Writes Outputs To
                                        v
                           5_Build/ Directory Artifacts


GUI Server REST Endpoints

* GET /: Serves static index.html, styles.css, and app.js.
* GET /api/models: Queries Ollama daemon health and returns eligible (\le 4\text{B}) vs. rejected models.
* GET /api/datasets: Scans 2_Database/ and returns available candidate tracks, dictionary sizes, and knowledge snapshot indicators.
* POST /api/runs: Accepts run parameters (model, dataset, threshold, retrieval, refinement switches), verifies that no run is currently active, and spawns MatchingRun.execute() in a background thread. Returns HTTP 202 Accepted (or HTTP 409 Conflict if a job is running).
* GET /api/runs/current or GET /api/runs/<id>: Returns live execution state (current phase, pair index, real-time metrics, confusion counts, active messages, raw LLM outputs).
* GET /api/runs/<id>/export.csv: Serializes scored results into a 5-column CSV export.
* POST /api/runs/<id>/open-folder: Opens the OS file explorer targeting the output directory under 5_Build/ (using os.startfile on Windows, open on macOS, or xdg-open on Linux).

4. Complete Four-Phase Pipeline Workflow

The execution of KROMA Local V2 is driven by MatchingRun.execute() inside 1_SourceCode/kroma/pipeline.py. The lifecycle flows through three primary orchestrator methods: prepare(), score_pairs(), and finish().

High-Level Architecture Flowchart

flowchart TD
    Start["CLI: kroma run / GUI Launch"] --> Verify["1. Verify Model Parameter Count (<= 4B via /api/show)"]
    Verify --> Prep["2. MatchingRun.prepare()"]
    
    subgraph Phase1 ["PHASE 1: LOAD"]
        Prep --> LoadCSV["Load Candidate CSVs & Independent Demo Pool"]
        LoadCSV --> GraphInit["Merge Ontology DAGs & Compute Initial Ranks"]
        GraphInit --> CheckpointReplay["Replay Accepted Predictions from Checkpoint"]
    end

    subgraph Phase2 ["PHASE 2: RETRIEVE"]
        CheckpointReplay --> EmbedGen["Generate/Cache SciBERT (768d) + Node2Vec (128d)"]
        EmbedGen --> StorePop["Populate Vector Stores (896d Combined Vectors)"]
    end

    StorePop --> LoopStart{"3. MatchingRun.score_pairs()<br>More Pairs in Pool?"}

    subgraph Phase3 ["PHASE 3: DECIDE"]
        LoopStart -- "Yes" --> SnapshotCheck{"Every 5 Pairs?"}
        SnapshotCheck -- "Yes" --> SnapshotRefine["_snapshot_refine(): Update Quotient Ranks"]
        SnapshotCheck -- "No" --> ContextAssem["Assemble Context: Dictionaries, SPARQL, ConceptNet"]
        SnapshotRefine --> ContextAssem
        ContextAssem --> PromptBuild["Build Few-Shot + Metadata + Vector Context Prompt"]
        PromptBuild --> LLMQuery["Query Local Ollama Chat (/api/chat, temp=0.3)"]
        LLMQuery --> ParseEval{"parse_llm_decision()<br>Valid & Conf >= 8.5?"}
    end

    subgraph Phase4 ["PHASE 4: REFINE"]
        ParseEval -- "Yes (Accepted)" --> OnlineRef["online_refine(): Update Equivalence Classes & Check Conflicts"]
        ParseEval -- "No (Uncertain)" --> ExpertQueue["Mark Uncertain (pred=0)<br>Queue Expert Review"]
        OnlineRef --> Persist["Persist Prediction Row & Update Live Metrics"]
        ExpertQueue --> Persist
        Persist --> LoopStart
    end

    LoopStart -- "No" --> Finish["4. MatchingRun.finish()"]
    Finish --> FinalRefine["Final offline_refine Quotient Collapse"]
    FinalRefine --> SaveArtifacts["Save Predictions JSONL, Metrics JSON, Summary JSON to 5_Build/"]
    SaveArtifacts --> End["Execution Complete"]


Detailed Phase Breakdown

Phase 1: Load (prepare())

1. Configuration Resolution: Loads dataset JSON config, method config, and dictionary path mapping. Resolves --size (downsampling candidate pairs to 20%, 40%, 60%, 80%, or 100%) and optional --max-pairs prefix limits.
2. Data Loading: CsvAlignmentLoader loads evaluation pairs from 2_Database/candidates/<track>/. build_ontology_matching_task() loads the isolated demonstration pool from demo_pool.csv.
3. Graph Initialization: merge_graphs() combines source and target ontology DAGs. Initial node ranks are computed via compute_node_ranks().
4. Checkpoint Replay: If an existing checkpoint JSONL exists in 4_TemporalCache/checkpoints/, accepted prior rows are replayed to restore online graph equivalence classes before scoring new pairs.

Phase 2: Retrieve (prepare())

1. Embedding Generation: HFEmbeddingProvider encodes all non-evaluation concept labels using SciBERT (768-d). Node2Vec computes 128-d structural vectors from the merged graph. Embeddings are concatenated into 896-d vectors.
2. VectorStore Population: Source and target VectorStore instances index non-evaluation 896-d combined vectors.
3. Metadata Retrieval Query Setup: For each candidate pair (c_s, c_t) during scoring, QueryEngine executes active strategies (Dictionary, Ontology, SPARQL snapshots, ConceptNet snapshot) to gather textual context.

Phase 3: Decide (score_pairs())

1. Prompt Construction: build_task_prompt() combines:
  * System guidelines and output tag formatting constraints.
  * Up to 5 balanced few-shot demonstrations from the disjoint demo pool.
  * Retrieved concept metadata (synonyms, definitions, parent/child labels).
  * Top-3 nearest neighbor concepts retrieved from VectorStore.
2. LLM Execution: Sends a non-streamed HTTP POST request to Ollama /api/chat with temperature=0.3, seed=42, context length=4096, and max response tokens=1024. In debate mode, DebateInference coordinates 2 agents across 3 rounds.
3. Decision Parsing & Gating: parse_llm_decision() strips <think> tags and parses response tags. evaluate_decision() applies threshold \tau = 8.5. Valid predictions with c \ge 8.5 are marked accepted (accepted=True). Malformed, ambiguous, or low-confidence responses are assigned pred_relation=0, accepted=False, and expert_review=True.

Phase 4: Refine (score_pairs() & finish())

1. Online Incremental Refinement: Accepted predictions trigger online_refine(), updating equivalence mapping I(c). If positive (1), classes are merged. If structural conflicts arise, a conflict edge is recorded.
2. Periodic Offline Quotient Refinement: Every 5 candidate pairs, _snapshot_refine() copies the active graph, computes bisimilarity quotient classes using offline_refine(), and updates root-based node ranks across the network.
3. Persistence & Metric Export: finish() applies a final offline refinement pass, computes overall metrics via calculate_metrics(), and exports artifacts to 5_Build/ (predictions JSONL, metrics JSON, summary JSON, and expert-review CSV).

Pipeline Execution Pseudocode

# High-Level Pseudocode of MatchingRun Engine (1_SourceCode/kroma/pipeline.py)

class MatchingRun:
    def execute(self):
        self.prepare()
        self.score_pairs()
        return self.finish()

    def prepare(self):
        # Phase 1: Load
        self.verify_ollama_eligibility(self.config.model)
        self.eval_pairs, self.demo_pool = load_dataset_and_demos(self.config)
        self.merged_graph = merge_graphs(self.source_dag, self.target_dag)
        self.node_ranks = compute_node_ranks(self.merged_graph)
        self.replay_checkpoint_if_exists()

        # Phase 2: Retrieve
        self.text_embeds = scibert_provider.encode(self.all_concepts, batch_size=64)
        self.struct_embeds = node2vec.train_and_get_vectors(self.merged_graph, dim=128)
        self.combined_embeds = concatenate(self.text_embeds, self.struct_embeds) # 896d
        self.source_vector_store.build(self.combined_embeds['source'])
        self.target_vector_store.build(self.combined_embeds['target'])

    def score_pairs(self):
        for index, pair in enumerate(self.eval_pairs):
            # Phase 4 Periodic Check: Snapshot refinement every 5 pairs
            if index > 0 and index % 5 == 0 and self.config.refinement_enabled:
                self.node_ranks = self._snapshot_refine(self.merged_graph)

            if self.is_replayed(pair):
                continue

            # Phase 2 Context Query
            context = self.query_engine.query(pair.src, pair.tgt)
            neighbors_src = self.target_vector_store.search(self.combined_embeds[pair.src], top_k=3)
            neighbors_tgt = self.source_vector_store.search(self.combined_embeds[pair.tgt], top_k=3)

            # Phase 3 Decide
            prompt = build_task_prompt(pair, context, neighbors_src, neighbors_tgt, self.demo_pool)
            raw_response = self.ollama_provider.chat(prompt, temp=0.3, seed=42)
            parsed_decision = parse_llm_decision(raw_response)
            eval_result = evaluate_decision(parsed_decision, threshold=8.5)

            # Phase 4 Refine & Log
            if eval_result.accepted and self.config.refinement_enabled:
                conflict = online_refine(self.merged_graph, pair, eval_result.prediction)
                if conflict:
                    self.review_repo.add_conflict(pair, conflict)
            elif not eval_result.accepted:
                self.review_repo.add_uncertain(pair, eval_result.reason)

            self.checkpoint_repo.append(pair, eval_result, raw_response)
            self.metrics_listener.update(pair, eval_result)

    def finish(self):
        if self.config.refinement_enabled:
            offline_refine(self.merged_graph)
        final_metrics = calculate_metrics(self.checkpoint_repo.get_all_rows())
        summary_path = self.export_build_artifacts(final_metrics)
        return summary_path


5. Practical Execution Walkthrough & Worked Examples

To illustrate how KROMA Local V2 processes candidate concepts, let us step through a concrete example using two ontology concepts from a biomedical dataset (mouse_human track).

Step 1: Candidate Pair & Concept Representations

* Source Concept (c_s): MA_0000004 (Label: "heart", Ontology: Mouse Adult Gross Anatomy)
* Target Concept (c_t): NCI_C12727 (Label: "Heart", Ontology: NCI Thesaurus)
* Ground-Truth Label: 1 ("are related")

Step 2: Context & Vector Retrieval (Phase 2)

1. Metadata Query Engine:
  * DictionaryStrategy returns synonyms: "cardium", "cardiac muscle organ".
  * OntologyStrategy returns structural context: Parent MA_0000003 ("cardiovascular system"), Children MA_0000005 ("right atrium"), MA_0000006 ("left ventricle").
  * SparqlStrategy (NCIT snapshot) retrieves alternate label: "Heart Organ".
  * ConceptNetStrategy returns empty list (local snapshot is empty).
2. Vector Neighbor Retrieval:
  * SciBERT generates 768-d text vector; Node2Vec generates 128-d structural vector (p=1, q=1).
  * Combined 896-d vector queries target_vector_store, returning top-3 nearest target concepts:
    1. NCI_C12727 ("Heart", cosine sim = 0.942)
    2. NCI_C12729 ("Myocardium", cosine sim = 0.815)
    3. NCI_C12730 ("Pericardium", cosine sim = 0.761)

Step 3: Prompt Construction & LLM Query (Phase 3)

build_task_prompt() formats the prompt submitted to Ollama (qwen2.5:3b, temp=0.3):

=== SYSTEM INSTRUCTIONS ===
You are an expert ontology matching system. Determine if Concept A and Concept B refer to the exact same entity.
Provide your reasoning, followed strictly by output tags:
<answer>Yes|No</answer>
<confidence>0-10</confidence>

=== FEW-SHOT DEMONSTRATIONS ===
[Example 1]
Concept A: MA_0000010 (kidney) | Concept B: NCI_C12468 (Kidney)
Decision: <answer>Yes</answer> <confidence>9.5</confidence>
[Example 2]
Concept A: MA_0000010 (kidney) | Concept B: NCI_C12727 (Heart)
Decision: <answer>No</answer> <confidence>9.8</confidence>

=== CANDIDATE PAIR TO EVALUATE ===
Concept A: MA_0000004 (heart)
  - Parents: cardiovascular system
  - Children: right atrium, left ventricle
  - Synonyms: cardium, cardiac muscle organ
Concept B: NCI_C12727 (Heart)
  - Parents: Cardiovascular System Organ
  - Alternate Labels: Heart Organ
  - Similar Target Context Hits: NCI_C12729 (Myocardium), NCI_C12730 (Pericardium)

Are MA_0000004 and NCI_C12727 related?


Step 4: Decision Handling Scenarios

Scenario A: High-Confidence Acceptance (c \ge 8.5)

* Ollama Raw Response:

<think>Both concepts represent the central organ of the cardiovascular system. Synonyms and parents match.</think>
<answer>Yes</answer>
<confidence>9.5</confidence>


* Parsing & Policy: parse_llm_decision() strips <think>, extracts answer="Yes", confidence=9.5. evaluate_decision() sees 9.5 \ge 8.5 \implies Accepted Prediction = 1, expert_review = False.
* Refinement Impact: online_refine() updates graph state, merging equivalence classes I(\text{MA\_0000004}) and I(\text{NCI\_C12727}). No structural conflict is returned.

Scenario B: Low Confidence (c < 8.5) Gated to Expert Review

* Ollama Raw Response:

<answer>Yes</answer>
<confidence>7.8</confidence>


* Parsing & Policy: 7.8 < 8.5 \implies Accepted = False, prediction = 0, expert_review = True.
* Refinement & Metric Impact: online_refine() is bypassed. The pair is queued to 5_Build/reviews/expert_queries_<run_id>.csv. Because ground truth is 1 but prediction is gated to 0, this pair is tallied as a False Negative (FN).

Scenario C: Malformed / Truncated Output

* Ollama Raw Response (DeepSeek reasoning model truncates due to max token ceiling):

<think>The concepts have similar parent labels, but there is some ambiguity regarding whether...</think> [TRUNCATED]


* Parsing & Policy: Missing <answer> tag \implies parse_llm_decision() returns valid=False. evaluate_decision() gates pair to prediction = 0, accepted = False, expert_review = True. Pair is safely routed to expert review.

6. Datasets, Evaluation, Results & Limitations

6.1 Dataset Inventory & Runtime Graph Characteristics

KROMA Local V2 is evaluated across seven candidate datasets (one synthetic biomedical demonstration dataset and six OAEI-derived benchmark tracks).

+-----------------------------------------------------------------------------------+
|                        Dataset Inventory & Runtime Graph Sizes                    |
+---------------+-------------------+-------------------+---------------------------+
| Dataset Track | Source Graph      | Target Graph      | Scored Evaluation Pool    |
|               | (Concepts / Edges)| (Concepts / Edges)| Total (Positives / Negs)  |
+---------------+-------------------+-------------------+---------------------------+
| demo_small    | 15 / 3            | 16 / 0            | 12 (6 / 6)                |
| mouse_human   | 2,739 / 1,807     | 3,299 / 3,761     | 1,000 (500 / 500)         |
| ncit_doid     | 508 / 0           | 14,741 / 17,222   | 1,000 (500 / 500)         |
| nell_dbpedia  | 5,188 / 0         | 4,647 / 0         | 242 (121 / 121)           |
| yago_wikidata | 8,368 / 0         | 9,144 / 0         | 592 (296 / 296)           |
| envo_sweet    | 7,057 / 8,719     | 4,604 / 5,742     | 1,000 (500 / 500)         |
| mi_matonto    | 544 / 560         | 1,055 / 857       | 588 (294 / 294)           |
+---------------+-------------------+-------------------+---------------------------+


Note on Runtime Edges: A value of 0 runtime hierarchy edges indicates that hierarchy references in candidate dictionary files did not resolve to explicit parent-child graph nodes within that specific runtime view.

6.2 Historical Experimental Results & Ablations

The tables below transcribe historical execution logs from single-machine local evaluations (\tau = 8.5, temperature=0.3, offline mode, 5-shot demos).

Demonstration & Model Comparison Runs

Run Description	Chat Model	Evaluated Pairs	Precision	Recall	F_1 Score	Confusion Matrix (TP / FP / FN / TN)	Expert Reviews	Tokens (In / Out)	Runtime (s)
Full KROMA Demo	qwen2.5:3b	12	1.0000	1.0000	1.0000	6 / 0 / 0 / 6	2	7,559 / 328	26.91s
Full KROMA Demo	deepseek-r1:1.5b	12	1.0000	0.1667	0.2857	1 / 0 / 5 / 6	11	7,442 / 5,483	80.25s
2-Agent Debate (3R)	qwen2.5:3b + deepseek-r1:1.5b	4	0.0000	0.0000	0.0000	0 / 0 / 2 / 2	4	12,096 / 6,270	93.47s
Live GUI Run	qwen2.5:3b	4	1.0000	0.5000	0.6667	1 / 0 / 1 / 2	0	2,522 / 61	8.48s

OAEI Benchmark Tracks & Ablation Studies (qwen2.5:3b, \tau = 8.5, --max-pairs 40)

Track Name	Experimental Variant	Scored Pairs (Pool Size)	Precision	Recall	F_1 Score	Confusion Matrix (TP / FP / FN / TN)	Expert Reviews	Tokens (In / Out)	Runtime (s)
mouse_human	Full KROMA	40 (1,000)	0.9444	0.7727	0.8500	17 / 1 / 5 / 17	3	28,197 / 1,578	132.61s
mouse_human	No Knowledge Retrieval (kroma_nkr)	40 (1,000)	0.6000	0.2727	0.3750	6 / 4 / 16 / 14	18	23,000 / 1,574	121.13s
mouse_human	No Refinement (kroma_nr)	40 (1,000)	0.8462	0.5000	0.6286	11 / 2 / 11 / 16	6	28,086 / 1,982	133.46s
ncit_doid	Full KROMA	40 (1,000)	0.9231	0.5455	0.6857	12 / 1 / 10 / 17	3	30,716 / 964	153.09s
envo_sweet	Full KROMA	40 (1,000)	0.8421	0.7273	0.7805	16 / 3 / 6 / 15	13	25,980 / 1,885	171.00s
mi_matonto	Full KROMA	40 (588)	0.9375	0.6250	0.7500	15 / 1 / 9 / 15	13	24,944 / 1,961	131.87s
nell_dbpedia	Full KROMA	40 (242)	0.9375	0.8824	0.9091	15 / 1 / 2 / 22	10	24,559 / 1,092	118.82s
yago_wikidata	Full KROMA	40 (592)	1.0000	0.7083	0.8293	17 / 0 / 7 / 16	11	24,570 / 1,006	144.50s

Scientific Findings from Ablations

1. Impact of Knowledge Retrieval: Disabling knowledge retrieval (kroma_nkr) causes F_1 score on mouse_human to plunge from 0.8500 to 0.3750 (Recall drops from 77.27\% to 27.27\%, and expert reviews surge from 3 to 18). This proves that external domain context is critical for local LLMs to recognize domain-specific semantic equivalences.
2. Impact of Refinement: Disabling graph refinement (kroma_nr) reduces F_1 score from 0.8500 to 0.6286, demonstrating that structural graph constraints help prevent invalid matches and refine rank ordering.

6.3 Automated Test Suite & Correctness Verification

KROMA Local V2 includes an automated test suite under 3_Tests/ containing 25 collected tests. On 1 December 2026, the suite executed in 17.41 seconds with 25 passing tests (0 failures, 0 skipped).

3_Tests/
├── compatibility/
│   └── test_upstream_compatibility.py (1 test: verifies exact algorithm parity with original source)
├── integration/
│   ├── test_pipeline_and_offline.py   (2 tests: phase order, offline guards, ablations, debate)
│   └── test_gui_server.py             (1 test: ephemeral loopback HTTP server, REST endpoints, CSV export)
└── unit/
    ├── test_embeddings_and_refinement.py (2 tests: 896-d vector search, online/offline refine)
    ├── test_ollama_provider.py          (4 tests: <=4B ceiling, parameter parsing, embedding rejection)
    ├── test_parsing_and_thresholds.py    (3 tests: <think> stripping, malformed parsing, tau=8.5 boundary)
    ├── test_paths_and_cache.py           (2 tests: 5-directory resolution, SHA-256 signature sensitivity)
    ├── test_prompts_and_isolation.py     (2 tests: prompt builder formatting, demo pool isolation)
    └── test_upstream_ported.py          (8 tests: ported upstream extractors, metrics, query strategies)


6.4 Known Limitations & Implementation Constraints

1. Reasoning Model Verbosity & Truncation: On reasoning-centric models like deepseek-r1:1.5b, lengthy internal thought chains (<think>...</think>) frequently exceed the 1024 max output token ceiling (observed in 11 out of 12 pairs in demo_small). Truncated responses lack closing tags and are safely gated to expert review (expert_review=True, F_1 = 0.2857).
2. Empty External Knowledge Snapshots:
  * ConceptNet: Provisioning encountered an HTTP 502 Bad Gateway error from https://api.conceptnet.io, leaving 2_Database/knowledge/conceptnet_snapshot.jsonl empty.
  * DBpedia SPARQL: Provisioning queries against DBpedia returned 0 skos:altLabel entries for sampled concepts, rendering dbpedia_sparql.jsonl empty. (Local dictionary files continue to supply basic labels and hierarchy).
3. Sampled Candidate Slices: Due to local single-machine inference latency (~2.0s–3.5s per pair on 3B models), evaluation runs in benchmarks were conducted on 40-pair slices (--max-pairs 40) rather than full 1,000-pair splits.
4. Node2Vec / NumPy Package Dependency Exception: node2vec==0.5.0 metadata specifies numpy<2, whereas Python 3.13 requires numpy>=2.1. KROMA Local V2 runs successfully under NumPy 2.5.5, but standard strict dependency resolution flags this metadata conflict.

7. Technical Glossary

* Bisimilarity Refinement: A formal graph-reduction algorithm that partitions graph nodes into equivalence classes based on structural rank parity and bisimulation state, maintaining structural consistency.
* CLS Pooling: Extracting the final hidden state vector of the special [CLS] (Classification) token from a BERT/SciBERT transformer model to represent the semantic content of an input string.
* ConceptNet: A freely available knowledge graph that connects natural language words and phrases with labeled, weighted edges representing commonsense relationships.
* Conflict Edge: A structural edge returned during online refinement when merging two candidate concepts violates acyclicity or topological constraints in the merged ontology DAG.
* Directed Acyclic Graph (DAG): A finite directed graph with no directed cycles, used formally to represent ontology class hierarchies.
* Few-Shot Demonstration: Providing explicit labeled examples within an LLM prompt to guide its reasoning and output formatting without fine-tuning weights.
* Graph Node Rank: Topological distance of a concept node from a root node in an ontology graph, calculated as the longest path distance from any root.
* Node2Vec: An algorithmic framework for learning continuous feature representations (embeddings) for nodes in networks using biased random walks.
* Ollama: An open-source local LLM execution engine and server that runs quantized model weights locally via a RESTful HTTP API.
* Ontology Alignment / Matching: The task of discovering semantic correspondences between entities from two distinct ontologies.
* Retrieval-Augmented Generation (RAG): Enhancing LLM prompts by dynamically retrieving contextually relevant information from vector databases or structured knowledge bases.
* SciBERT: A specialized BERT model pre-trained on a large corpus of scientific literature (Scientific Vocabulary) to generate high-quality domain embeddings.
* SPARQL: A standardized RDF query language used to retrieve and manipulate data stored in Resource Description Framework (RDF) knowledge graphs.
* VectorStore: An in-memory or persistent data structure optimized for fast top-k nearest-neighbor search over high-dimensional vector spaces using distance metrics such as cosine similarity.

8. Self-Assessment Quiz & Answer Key

Self-Assessment Quiz

Question 1 (Multiple Choice)

What is the strict model parameter ceiling enforced by KROMA Local V2 during Ollama model verification (inspect_ollama_model)? A) 1.5 \text{ Billion}
B) 3.0 \text{ Billion}
C) 4.0 \text{ Billion}
D) 7.0 \text{ Billion}

Question 2 (Multiple Choice)

What vector dimensionality is indexed in VectorStore for retrieval context search? A) 128-dimensional
B) 768-dimensional
C) 896-dimensional
D) 1024-dimensional

Question 3 (Multiple Choice)

According to KROMA Local V2's decision policy, what happens to a candidate pair if the LLM returns an answer of "Yes" with a confidence score of 8.2? A) The pair is accepted as a positive match (1) and merges equivalence classes.
B) The pair is marked as uncertain (0), accepted is set to False, and it is queued for expert review.
C) The prompt is automatically retried with temperature 0.7.
D) The model falls back to Node2Vec cosine similarity.

Question 4 (Multiple Choice)

How are uncertain decisions factored into final precision, recall, and F_1 scoring? A) They are completely excluded from metric calculation denominators.
B) Uncertain positives count as False Negatives (FN), and uncertain negatives count as True Negatives (TN).
C) All uncertain decisions count as True Positives (TP).
D) They are given a half-weight (0.5) in the confusion matrix.

Question 5 (Short Answer)

Explain the scientific integrity flaw found in the original upstream code regarding few-shot demonstrations, and how KROMA Local V2 fixed it.

Question 6 (Short Answer)

What are the four execution phases of the MatchingRun pipeline, and what key operation occurs every 5 candidate pairs during Phase 4?

Answer Key

Answer 1

Correct Answer: C) 4.0 \text{ Billion}
Explanation: inspect_ollama_model() in model_providers/ollama_provider.py enforces a strict parameter ceiling of 4,000,0,000 parameters. Models exceeding this threshold (such as qwen3.5:4b at 4.53\text{B}) are rejected as ineligible.

Answer 2

Correct Answer: C) 896-dimensional
Explanation: KROMA Local V2 concatenates a 768-d SciBERT textual CLS vector with a 128-d Node2Vec structural vector (768 + 128 = 896), indexing 896-d combined vectors in VectorStore.

Answer 3

Correct Answer: B) The pair is marked as uncertain (0), accepted is set to False, and it is queued for expert review.
Explanation: The confidence threshold is strictly set to \tau = 8.5. Since 8.2 < 8.5, evaluate_decision() marks the prediction as uncertain (accepted=False, pred_relation=0), triggering an entry in the expert review repository.

Answer 4

Correct Answer: B) Uncertain positives count as False Negatives (FN), and uncertain negatives count as True Negatives (TN).
Explanation: In metrics/scoring.py, metrics are calculated over all scored/reused pairs. Ground-truth positive pairs that are gated to uncertain yield pred_relation=0, counting as False Negatives (FN). Ground-truth negative pairs gated to uncertain yield pred_relation=0, counting as True Negatives (TN).

Answer 5

Explanation: Upstream KROMA sampled few-shot demonstrations directly from evaluated test pairs (causing data leakage) and contained a bug where label 0 (unrelated) was incorrectly formatted in prompt text as "are related." KROMA Local V2 fixed this by supplying an independent, held-out demonstration pool (demo_pool.csv) strictly disjoint from evaluation pairs, and correctly mapping label 1 to "are related."

Answer 6

Explanation: The four phases are:

1. Load: Reading candidate CSVs, loading isolated demo pools, building merged DAGs, and replaying checkpoints.
2. Retrieve: Computing SciBERT + Node2Vec embeddings, populating vector stores, and gathering metadata from query strategies.
3. Decide: Assembling prompts, querying local Ollama LLM(s), parsing responses, and applying the \tau = 8.5 confidence policy.
4. Refine: Applying online_refine() to accepted predictions, persisting outputs, and updating live metrics. Periodic Operation: Every 5 candidate pairs during Phase 4, _snapshot_refine() executes offline bisimilarity quotient refinement on a graph snapshot to update topological node ranks across the network.
