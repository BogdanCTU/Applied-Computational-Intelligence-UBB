# Experimental Methodology & Modes

## 1. Preserved 14-Step KROMA Pipeline

Every run in `LocalKromaPipeline` (`1_Source/application/local_pipeline.py`) follows KROMA's 14-stage scientific workflow:

1. Ontology loading & DAG graph initialization (`CsvAlignmentLoader`, `merge_graphs`).
2. Structural rank calculation (`compute_node_ranks`).
3. Two-hop neighborhood sampling (`parents`, `children`, `grandparents`, `grandchildren`, `siblings`).
4. Dictionary/SPARQL/ConceptNet knowledge retrieval & ground-set construction (toggleable for Mode C/E ablations).
5. Textual embeddings (`allenai/scibert_scivocab_uncased` by default, disk-cached via `CachedEmbeddingModel`).
6. Node2Vec structural graph embeddings (`kroma.algorithms.node2vec`).
7. Joint vector fusion (`concat` or `weighted_sum`) & cosine similarity computation.
8. Top-$k$ candidate filtering & explicit **Candidate Generation Recall** measurement before LLM inference.
9. Prompt construction (labels, 2-hop neighborhood, synonyms, definitions, RAG neighbors, few-shot demonstrations).
10. Binary semantic matching & confidence evaluation (`<= 4B` Ollama LLM, strict JSON schema, threshold `8.5`).
11. Online bisimilarity refinement (`kroma.algorithms.refinement.online_refine`).
12. Periodic and final offline bisimilarity refinement (`kroma.algorithms.refinement.offline_refine`, every 5 pairs).
13. Expert validation queue & active sampling for uncertain (`< 8.5`), malformed, or rank-conflicting pairs.
14. Stage-separated evaluation (TP, FP, FN, Precision, Recall, F1, candidate recall, latency, tokens, peak memory).

## 2. Experimental Modes (A–H)

| Mode | Identifier | Knowledge Retrieval | Bisimilarity Refinement | Prompt / Embedder / Agents |
| :--- | :--- | :---: | :---: | :--- |
| **A** | Original KROMA | Enabled | Enabled | Original `src/kroma/` (`openai` / `togetherai`) |
| **B** | `B_local_kroma` | Enabled | Enabled | Local Ollama (`<=4B`), SciBERT + Node2Vec, standard prompt |
| **C** | `C_local_no_retrieval` | **Disabled** | Enabled | Local Ollama, ontology labels + 2-hop structure only |
| **D** | `D_local_no_refinement` | Enabled | **Disabled** | Local Ollama, no `online_refine` / `offline_refine` |
| **E** | `E_local_no_retrieval_no_refinement` | **Disabled** | **Disabled** | Local Ollama, bare matching without retrieval or refinement |
| **F** | `F_local_alt_prompt` | Enabled | Enabled | `concise_structured` prompt variant |
| **G** | `G_local_alt_embeddings` | Enabled | Enabled | Alternative local embedding (`ollama:nomic-embed-text:latest`) |
| **H** | `H_local_debate_2A_2R` | Enabled | Enabled | 2 verified `<=4B` Ollama agents (`qwen2.5:3b` + `deepseek-r1:1.5b`), 2 rounds |

## 3. Reproduction Classification Discipline

All outputs explicitly record a `reproduction_classification`:
- `code_level_reproduction`: Code and algorithms reproduce original KROMA definitions.
- `experimental_reproduction`: Executed on exact upstream OAEI datasets with original LLMs.
- `results_consistent_with_paper`: Executed on upstream OAEI datasets within expected metric variance.
- `adapted_local_model_experiment`: Executed with local `<= 4B` Ollama models (and/or `deterministic_bio_mini`).
