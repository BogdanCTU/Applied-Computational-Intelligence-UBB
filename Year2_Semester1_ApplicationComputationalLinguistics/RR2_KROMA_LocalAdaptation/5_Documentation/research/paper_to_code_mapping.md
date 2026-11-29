# Mapping the KROMA Paper (`full.pdf`) to Original Source Code (`src/kroma/`)

This document traces every algorithm, pipeline stage, hyperparameter, and experimental protocol described in *KROMA: Ontology Matching with Knowledge Retrieval and Large Language Models* (`full.pdf`, ISWC 2025) to its exact implementation in `src/kroma/`, noting where the upstream repository already diverges from the paper.

---

## 1. Pipeline Stage Mapping

| Paper Stage (`full.pdf`) | Mathematical / Algorithmic Definition | Original Code Location | Observed Paper vs Code Discrepancy |
| :--- | :--- | :--- | :--- |
| **1. Ontology Loading & Graph Init** | $O_s = (C_s, E_s), O_t = (C_t, E_t)$, union $G_O = (C_s \cup C_t, E_s \cup E_t)$ | `src/kroma/tasks/loader.py` (`CsvAlignmentLoader`, `OwlOntologyLoader`), `src/kroma/algorithms/utils.py` (`merge_graphs`) | `CsvAlignmentLoader` builds empty adjacency lists (`G1[(s_lbl, s_uri)] = []`) from alignment CSVs rather than loading full OWL hierarchies; `OwlOntologyLoader` is not wired into `MatchingRun`. |
| **2. Structural Rank Calculation** | $r(c) = 0$ if $c$ has no child; else $\max(r(c') + 1)$ over children $c'$ | `src/kroma/algorithms/utils.py` (`compute_node_ranks`) | Paper defines **bottom-up** rank ($r(\text{leaf}) = 0$); `compute_node_ranks` computes **top-down** topological distance from roots ($r(\text{root}) = 0$). |
| **3. Two-Hop Neighborhood Sampling** | Up to 2 hops in $G_O$ collecting parents, children, and siblings | `src/kroma/tasks/query_engine.py` (`OntologyStrategy`) | `OntologyStrategy` only fetches 1-hop `parent` and `child` maps. Furthermore, `src/kroma/tasks/builder.py` lines 82 & 92 pass `{'parent': pm1, 'child': pm1}` (duplicating parent map instead of `cm1`/`cm2`). |
| **4. Knowledge Retrieval & Ground Set Curation** | Star-shaped SPARQL queries + external KBs (DBpedia, WordNet, ConceptNet, dictionaries) to build ground set $c.\mathcal{I}$ | `src/kroma/tasks/query_engine.py`, `src/kroma/tasks/query_templates.py` | Supports `DictionaryStrategy` (12 dict keys), `SparqlStrategy` (`ncit`, `doid`, `dbpedia`), `OntologyStrategy`, and `ConceptNetStrategy`. Method configs include `"wordnet"` in `query_options`, which has no strategy registered in `query_engine.py`. |
| **5. Textual Embeddings** | $\text{embd}_{\text{text}}(c)$ using SciBERT | `src/kroma/model_providers/embedding_providers.py` (`HFEmbeddingProvider`) | `MatchingRun._build_stores` hardcodes `"allenai/scibert_scivocab_uncased"`, ignoring `embedding_model` in method configs. Uses `[CLS]` token vector (768-d). |
| **6. Graph Embeddings** | $\text{embd}_{\text{graph}}(c)$ using Node2Vec | `src/kroma/algorithms/node2vec.py` (`train_node2vec`, `get_structural_embeddings`) | Defaults (`dimensions=128`, `walk_length=30`, `num_walks=200`, `p=1`, `q=1`, `workers=4`, `seed=42`) match `NODE2VEC_DEFAULTS` in `constants.py`. |
| **7. Joint Embedding & Candidate Filtering** | $z_c = \alpha\,\text{embd}_{\text{graph}}(c) + (1-\alpha)\,\text{embd}_{\text{text}}(c)$; rank $C_S \times C_T$ by $\text{sim}(z_{c_s}, z_{c_t})$ and select top-$k$ pairs $\mathbb{C}$ | `src/kroma/algorithms/node2vec.py` (`combine_embeddings`), `src/kroma/retrieval/vector_store.py` (`VectorStore`), `src/kroma/pipeline.py` (`_build_stores`, `_score_pair`) | **Critical upstream bugs in `pipeline.py`:** (a) `_build_stores` uses `combine_method="concat"` (896-d) while `_score_pair` queries `VectorStore` with 768-d text-only `src_emb`; (b) `self.source` is keyed by `(code, uri)` tuples while `_score_pair` indexes `self.source[src_code]` (string); (c) `_combined` indexes `meta[key]` with tuple keys while `source_meta` is keyed by string `code`. Also `VectorStore` stores non-eval concepts (`pool_src`, `pool_tgt`) for RAG label context rather than filtering candidate pairs in `pipeline.py`. |
| **8. Test Set Construction (Paper §6.1)** | 20 matched source concepts + 24 cosine-top unmatched targets each + 20 unmatched source concepts × 25 candidates = 1,000 pairs | `src/kroma/tasks/builder.py` (`build_ontology_matching_task`) | `builder.py` randomly samples `sample_sz` positives and `sample_sz` negatives from `alignments` (or Cartesian product if no negatives). `ncit-doid` loader expands `tgt_cands` lists per row. |
| **9. Prompt Construction** | Task description $\mathcal{T}$, in-context examples $\mathcal{D}$, query context $Q$ (parents, children, synonyms, definitions, ground set), output `<ans>` & `<conf>` | `src/kroma/tasks/prompts/templates.py`, `src/kroma/tasks/prompts/builders.py`, `src/kroma/pipeline.py` (`_score_pair`) | `pipeline.py` prepends `demo_block + meta_block + rag_block` as `context` to `build_task_prompt`. `builders.py` accepts `reasoning=True` but never switches to `TASK_REASONING_PROMPT`. Debate templates (`ROUND_PROMPT`, `LAST_ROUND_PROMPT`) write `<output_tag>` instead of `<answer>`. |
| **10. LLM Inference & Confidence Evaluation** | Deterministic calls (`temperature=0.3`, `seed=42`); threshold `8.5` for accepting output | `src/kroma/config/arguments.py`, `src/kroma/agents/inference.py`, `src/kroma/agents/utils.py` | `ModelArguments.temperature` defaults to `0.7` (paper says `0.3`). `active_learning_score` implements `(gamma + delta) * confidence - 11 * delta + N(0,1)*epsilon*f1` (at `gamma=1, delta=1, noise=0`, threshold is `5.5`; paper calibrates `8.5`). |
| **11. Offline Refinement (Algorithm 1)** | Rank-ordered bottom-up bucket splitting & graph collapse | `src/kroma/algorithms/refinement.py` (`offline_refine`), `src/kroma/pipeline.py` (`_prepare_graph`, `_snapshot_refine`, `finish`) | Runs at graph init, every `OFFLINE_REFINE_EVERY = 5` pairs, and at `finish()`. In `pipeline.py`, `_snapshot_refine` passes a copy of `self.compressed_graph` and discards the returned graph, keeping only updated `rank_attr_map`. |
| **12. Online Refinement (Algorithm 2)** | Incremental union-find style block merge/split + expert queue $Q$ on rank conflicts | `src/kroma/algorithms/refinement.py` (`online_refine`), `src/kroma/repository.py` (`ReviewRepository`) | Preserved closely: handles `ru > rv`, `ru == rv`, and `ru < rv` / split conflicts, returning `expert_q` logged to `reviews/baseline/<subtask>/expert_queries.csv`. Note: `pred == 1` vs `pred == 0` in `online_refine` checks `pred == 1` for merge and `pred == 0` for split, while `pipeline.py` demo formatting checks `true_relation == 0` for `"are related."`. |
| **13. Multi-Agent Debate & Deep Reasoning (Exp-3)** | 2 or 4 agents, 3 or 5 rounds, 50% historic turn dropout; `<think>\n` forced CoT | `src/kroma/agents/inference.py` (`DebateInference`), `experiments/configs/method/debate/` | `pipeline.py` `_load_configs` indexes `method_cfg["agent_type"]` & `method_cfg["agent_name"]` which are absent in debate configs (`agent_configs`), and `_open_outputs` hardcodes `debate=False`. `dropout` is passed to `infer()` but unused in `_run_rounds`. |
| **14. Metrics & Cost Reporting** | Precision, Recall, F1, tokens/call, API calls, offline/online timings | `src/kroma/metrics/scoring.py`, `src/kroma/observers.py`, `src/kroma/costs.py` | `_run_rounds` returns `api_calls` while `MetricsListener` sums `api_call_cnt` and `token_count` (causing `api_calls=0` in `api_cost`). |

---

## 2. Paper-Reported Reference Numbers (`full.pdf`)

For faithful comparison without fabrication, the local evaluation module stores the paper's published numbers tagged strictly as `paper_reported`:

- **Table 3 & 7 (Full KROMA F1 %):**
  - Mouse–Human (MH): `KL3.3 = 94.94` (`P=90.78, R=99.50`), `KL3.1 = 94.50`, `KL2.0 = 93.24`
  - NCIT–DOID (ND): `KL3.3 = 98.63` (`P=97.59, R=99.69`), `KL3.1 = 98.24`, `KG2 = 85.53`
  - Nell–DBpedia (NDB): `KL3.3 = 97.08` (`P=94.32, R=100.00`), `KL2.0 = 96.02`
  - YAGO–Wikidata (YW): `KL3.3 = 95.54` (`P=91.80, R=99.60`), `KL3.2 = 93.33`
  - ENVO–SWEET (ES): `K4mini = 93.18` (`P=87.23, R=100.00`), `KL3.1 = 91.43`, `KM7 = 92.98`
  - MI–MatOnto (MM): `KL3.3 = 61.25` (`P=45.74, R=92.69`), `KL3.2 = 59.05`
- **Table 4 (Small vs Large LLMs F1 %):**
  - `Qwen2.5-1.5B` (from `DeepSeek-R1-Distill-Qwen-1.5B` / `Qwen2.5` row): MH `83.6`, ND `97.4`, NDB `95.0`, YW `95.5`, ES `79.8`, MM `61.3`
  - `GPT-4o-mini`: MH `92.0`, ND `97.6`, NDB `95.7`, YW `95.4`, ES `93.2`, MM `60.9`
  - `Llama-3.3-70B`: MH `94.9`, ND `98.6`, NDB `97.1`, YW `95.5`, ES `92.0`, MM `62.2`
- **Table 5 (Ablations F1 %):**
  - Without Ontology Refinement (`KNR`): MH `91.25`, ND `95.01`, NDB `94.26`, YW `91.98`, ES `92.12` (4mini), MM `59.95`
  - Without Knowledge Retrieval (`KNB`/`KNKR`): MH `86.59`, ND `90.91`, NDB `93.58`, YW `89.74`, ES `84.89` (4mini), MM `55.00`
