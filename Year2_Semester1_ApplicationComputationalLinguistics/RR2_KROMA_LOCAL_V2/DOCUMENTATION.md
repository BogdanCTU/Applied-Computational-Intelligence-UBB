# DOCUMENTATION.md — Architecture & Methodology

## 1. Original KROMA Methodology

KROMA (*Ontology Matching with Knowledge Retrieval and Large Language Models*, ISWC 2025) aligns two directed acyclic ontology graphs $O_s = (C_s, E_s)$ and $O_t = (C_t, E_t)$ by combining:

1. **Knowledge Retrieval**: Enriches each concept with parent, child, synonym, and label context from ontology graphs, cached dictionaries, SPARQL endpoints, and ConceptNet.
2. **Textual + Structural Embeddings**: Encodes concept labels with SciBERT (`allenai/scibert_scivocab_uncased`, CLS token pooling, 768-d) concatenated with 128-d Node2Vec graph embeddings (`dimensions=128`, `walk_length=30`, `num_walks=200`, `p=1`, `q=1`, `workers=4`, `seed=42`) to form 896-d concept vectors indexed in `VectorStore` (`top_k=3`).
3. **LLM Inference with Few-Shot Context**: Prompts the LLM with system/task instructions, balanced positive/negative demonstrations (`N_SHOT_DEMO=5`), retrieved metadata, and top-k similar context neighbors, parsing `<answer>Yes|No</answer>` and `<confidence>0-10</confidence>`.
4. **Confidence Threshold & Bisimilarity Refinement**: Accepts high-confidence decisions (`confidence >= 8.5`), updates equivalence classes incrementally via `online_refine`, executes periodic `offline_refine` quotient collapse every 5 pairs, and routes uncertain or rank-conflicting pairs for expert review.

## 2. System Pipeline

```mermaid
flowchart TD
    Cfg["1. Load Method, Dataset & Dictionary Configs"] --> Verify["2. Verify Ollama <=4B Parameter Count (/api/show)"]
    Verify --> Load["3. Load CSV Alignments & Independent Demo Pool"]
    Load --> Graph["4. Merge DAGs, Compute Ranks & Initial offline_refine"]
    Graph --> Embed["5. Compute/Cache SciBERT (768-d) + Node2Vec (128-d) Vectors"]
    Embed --> Store["6. Populate Non-Eval VectorStore Indices"]
    Store --> Loop["7. Next Candidate Pair (src, tgt)"]
    Loop --> Prompt["8. Build Few-Shot + Metadata + RAG Context Prompt"]
    Prompt --> Ollama["9. Query Local Ollama (/api/chat, temp=0.3)"]
    Ollama --> Parse{"10. Valid & conf >= 8.5?"}
    Parse -- "Yes" --> OnlineRef["11a. online_refine (merge/split + conflict check)"]
    Parse -- "No / Malformed" --> Expert["11b. Mark Uncertain & Queue Expert Review"]
    OnlineRef --> Snap{"12. Every 5 pairs?"}
    Expert --> Snap
    Snap -- "Yes" --> OffRef["13. Snapshot offline_refine"]
    Snap -- "No" --> More{"14. More pairs?"}
    OffRef --> More
    More -- "Yes" --> Loop
    More -- "No" --> Finish["15. Final offline_refine, Metrics & 5_Build Artifacts"]
```

## 3. Module Responsibilities (`1_SourceCode/`)

- [kroma/paths.py](file:///Users/stefanapopa/Documents/8)%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/paths.py): CWD-independent resolution for the 5 top-level directories.
- [kroma/provenance.py](file:///Users/stefanapopa/Documents/8)%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/provenance.py): Run IDs, SHA-256 config/source checksums, and dataset provenance lookups.
- [kroma/pipeline.py](file:///Users/stefanapopa/Documents/8)%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/pipeline.py): `MatchingRun` single source of truth invoked by both CLI and GUI.
- [kroma/model_providers/ollama_provider.py](file:///Users/stefanapopa/Documents/8)%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/model_providers/ollama_provider.py): Local Ollama health check, model discovery, strict `<= 4,000,000,000` parameter verification via `/api/show`, and `/api/chat` completion without forcing JSON.
- [kroma/model_providers/embedding_providers.py](file:///Users/stefanapopa/Documents/8)%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/model_providers/embedding_providers.py): Mini-batched offline SciBERT CLS-pooling embedder with MPS/CUDA/CPU support.
- [kroma/algorithms/](file:///Users/stefanapopa/Documents/8)%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/algorithms): Upstream `offline_refine`, `online_refine`, `compute_node_ranks`, `merge_graphs`, and `node2vec`.
- [kroma/tasks/](file:///Users/stefanapopa/Documents/8)%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/tasks): `CsvAlignmentLoader`, `OwlOntologyLoader`, `build_ontology_matching_task` (with independent `demo_pool`), original prompt templates/builders, and local/offline query strategies.
- [kroma/agents/](file:///Users/stefanapopa/Documents/8)%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/agents): `SingleModelInference`, `DebateInference`, strict `<think>`-safe parsing (`parse_llm_decision`), and `evaluate_decision` (`τ = 8.5`).
- [gui/server.py](file:///Users/stefanapopa/Documents/8)%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/gui/server.py) & [gui/static/](file:///Users/stefanapopa/Documents/8)%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/gui/static): Stdlib `ThreadingHTTPServer` web interface on `127.0.0.1:8765`.

## 4. Ollama Integration & Parameter Enforcement

Every local model must pass `verify_eligible_model()` before inference:
- Calls `POST /api/show` on `http://localhost:11434`.
- Extracts integer `model_info["general.parameter_count"]` (or architecture-prefixed `*.parameter_count`).
- Rejects embedding-only models, models with missing/unverifiable counts, and models with `parameter_count > 4_000_000_000` (e.g., `qwen3.5:4b` is rejected because its verified count is `4,538,986,496`).

## 5. Local Knowledge Retrieval & Offline Limitations

- **Dictionaries**: Pre-built JSONL dictionaries for all 12 OAEI ontologies + 2 demo ontologies under `2_Database/dictionaries/`.
- **SPARQL**: NCIT (`ncit_sparql.jsonl`) and DOID (`doid_sparql.jsonl`) snapshots under `2_Database/knowledge/` are queried offline at runtime. DBpedia SPARQL returned 0 `skos:altLabel` entries for the sampled `nell_dbpedia` terms during provisioning (`dbpedia_sparql.jsonl`).
- **ConceptNet Limitation**: `https://api.conceptnet.io` returned `HTTP 502 Bad Gateway` during provisioning (`2026-12-01`). `conceptnet_snapshot.jsonl` is empty, so ConceptNet lookups return empty lists offline rather than fabricating external facts.

## 6. GUI Behavior & Evaluation

- Runs `MatchingRun` on a background thread protected by `threading.RLock()` (returning HTTP `409 Conflict` if a job is already active).
- Displays sections A–F: Local Model, Dataset, Matching Configuration, Live Execution, Detailed Results (filterable, expandable raw model responses), and Evaluation Summary (Precision, Recall, F1, TP/FP/FN, runtime, LLM calls, input/output tokens, expert reviews, artifact path, CSV export, and OS folder launcher restricted to `5_Build/`).
- Evaluation computes standard binary `Precision`, `Recall`, and `F1` (`positive_label=1`) alongside confusion counts (`tp`, `fp`, `fn`, `tn`). Valid negative predictions with `confidence >= 8.5` are recorded as `rejected`; responses that are malformed, ambiguous, or below `8.5` are recorded as `uncertain` (`pred=0`, routed to `5_Build/reviews/`).
