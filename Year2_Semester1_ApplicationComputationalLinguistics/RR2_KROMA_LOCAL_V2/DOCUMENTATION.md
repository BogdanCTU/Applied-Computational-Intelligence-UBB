# DOCUMENTATION.md — Architecture & How KROMA Local Works

## 1. Original KROMA Method

KROMA (*Ontology Matching with Knowledge Retrieval and Large Language Models*, ISWC 2025) aligns two directed acyclic ontology graphs $O_s = (C_s, E_s)$ and $O_t = (C_t, E_t)$ by combining four ideas:

1. **Knowledge Retrieval**: Adds parent, child, synonym, and label context for each concept from ontology graphs, local JSONL dictionaries, SPARQL snapshots, and ConceptNet.
2. **Text + Graph Embeddings**: Encodes concept labels with SciBERT (`allenai/scibert_scivocab_uncased`, CLS token pooling, 768-d) and concatenates a 128-d Node2Vec graph embedding (`dimensions=128`, `walk_length=30`, `num_walks=200`, `p=1`, `q=1`, `workers=4`, `seed=42`). Each concept gets an 896-d vector stored in `VectorStore` (`top_k=3`).
3. **LLM Inference with Few-Shot Examples**: Sends a prompt containing system instructions, up to 5 balanced `Yes`/`No` examples (`N_SHOT_DEMO=5`), retrieved concept metadata, and top-3 similar neighbor concepts. The model replies with `<answer>Yes|No</answer>` and `<confidence>0-10</confidence>`.
4. **Confidence Threshold & Bisimilarity Refinement**: Accepts valid replies when `confidence >= 8.5`. Accepted decisions update equivalence classes with `online_refine`, and `offline_refine` runs every 5 pairs. Replies below `8.5`, malformed outputs, or rank conflicts are queued for expert review.

## 2. System Pipeline

```mermaid
flowchart TD
    Cfg["1. Load Method, Dataset & Dictionary Configs"] --> Verify["2. Check Ollama <=4B Parameter Limit (/api/show)"]
    Verify --> Load["3. Load CSV Alignments & Separate Demo Pool"]
    Load --> Graph["4. Merge DAGs, Compute Ranks & Initial offline_refine"]
    Graph --> Embed["5. Load/Compute SciBERT (768-d) + Node2Vec (128-d) Vectors"]
    Embed --> Store["6. Build Source & Target VectorStores"]
    Store --> Loop["7. Next Candidate Pair (src, tgt)"]
    Loop --> Prompt["8. Build Few-Shot + Metadata + Neighbor Prompt"]
    Prompt --> Ollama["9. Call Local Ollama (/api/chat, temp=0.3)"]
    Ollama --> Parse{"10. Valid & conf >= 8.5?"}
    Parse -- "Yes" --> OnlineRef["11a. online_refine (merge/split + conflict check)"]
    Parse -- "No / Malformed" --> Expert["11b. Mark Uncertain & Queue Expert Review"]
    OnlineRef --> Snap{"12. Every 5 pairs?"}
    Expert --> Snap
    Snap -- "Yes" --> OffRef["13. Periodic offline_refine"]
    Snap -- "No" --> More{"14. More pairs?"}
    OffRef --> More
    More -- "Yes" --> Loop
    More -- "No" --> Finish["15. Final offline_refine, Metrics & 5_Build Files"]
```

## 3. Main Modules (`1_SourceCode/`)

- [kroma/paths.py](1_SourceCode/kroma/paths.py): Finds the five top-level project folders (`1_SourceCode/`, `2_Database/`, `3_Tests/`, `4_TemporalCache/`, `5_Build/`) regardless of the current working directory (or uses `KROMA_ROOT`).
- [kroma/provenance.py](1_SourceCode/kroma/provenance.py): Generates run IDs, short config signatures, SHA-256 checksums of core Python files, and dataset metadata lookups.
- [kroma/pipeline.py](1_SourceCode/kroma/pipeline.py): `MatchingRun`, the shared pipeline used by both the CLI and the GUI.
- [kroma/model_providers/ollama_provider.py](1_SourceCode/kroma/model_providers/ollama_provider.py): Health checks, model listing, strict `<= 4,000,000,000` parameter verification via `/api/show`, and `/api/chat` requests.
- [kroma/model_providers/embedding_providers.py](1_SourceCode/kroma/model_providers/embedding_providers.py): Batched offline SciBERT embedder (`batch_size=64`) with CUDA, Apple MPS, and CPU support.
- [kroma/algorithms/](1_SourceCode/kroma/algorithms): `offline_refine`, `online_refine`, `compute_node_ranks`, `merge_graphs`, and `node2vec`.
- [kroma/tasks/](1_SourceCode/kroma/tasks): `CsvAlignmentLoader`, `OwlOntologyLoader`, `build_ontology_matching_task` (with separate `demo_pool`), prompt templates/builders, and local/offline query strategies.
- [kroma/agents/](1_SourceCode/kroma/agents): `SingleModelInference`, `DebateInference`, `<think>`-safe response parsing (`parse_llm_decision`), and `evaluate_decision` (`tau = 8.5`).
- [gui/server.py](1_SourceCode/gui/server.py) and [gui/static/](1_SourceCode/gui/static): Standard-library `ThreadingHTTPServer` web interface on `127.0.0.1:8765`.

## 4. Ollama Model Verification (`<= 4B`)

Before running inference, `verify_eligible_model()` checks the selected model against local Ollama:

- Sends `POST /api/show` to `http://localhost:11434`.
- Reads the integer parameter count from `model_info["general.parameter_count"]` (or an architecture-specific `*.parameter_count` field).
- Rejects embedding-only models, models with missing parameter counts, and models above `4,000,000,000` parameters (for example, `qwen3.5:4b` is rejected because its real parameter count is `4,538,986,496`).

## 5. Offline Knowledge Resources & Limitations

- **Dictionaries**: Pre-built JSONL dictionaries for all 12 OAEI ontologies and both demo ontologies live under [2_Database/dictionaries/](2_Database/dictionaries/).
- **SPARQL Snapshots**: NCIT (`ncit_sparql.jsonl`) and DOID (`doid_sparql.jsonl`) snapshots under [2_Database/knowledge/](2_Database/knowledge/) are queried locally offline. DBpedia SPARQL returned 0 `skos:altLabel` entries for the sampled `nell_dbpedia` classes during provisioning, so `dbpedia_sparql.jsonl` is empty (though `dbpedia_dict.jsonl` still supplies labels).
- **ConceptNet**: `https://api.conceptnet.io` returned `HTTP 502 Bad Gateway` during provisioning (`2026-12-01`). `conceptnet_snapshot.jsonl` is empty, so offline ConceptNet lookups return empty lists.

## 6. Web GUI & Evaluation

- The GUI server runs `MatchingRun` on a background thread guarded by `threading.RLock()` and returns HTTP `409 Conflict` if a job is already running.
- It shows sections A–F: Local Model, Dataset, Matching Configuration, Live Execution, Detailed Results (filterable table with expandable raw model replies), and Evaluation Summary (Precision, Recall, F1, TP/FP/FN, runtime, LLM calls, input/output tokens, expert reviews, artifact path, CSV export, and an output folder button restricted to `5_Build/`).
- Evaluation computes binary `Precision`, `Recall`, and `F1` (`positive_label=1`) plus confusion counts (`tp`, `fp`, `fn`, `tn`). Valid `No` answers with `confidence >= 8.5` are marked `rejected`; malformed, ambiguous, or low-confidence (`< 8.5`) answers are marked `uncertain` (`pred_relation=0`) and saved to `5_Build/reviews/`.
