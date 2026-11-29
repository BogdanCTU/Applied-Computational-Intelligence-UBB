# Local Adaptation Architecture (Python 3.13 + Ollama)

This document describes the modular local-LLM adaptation built alongside the preserved `src/kroma/` package.

---

## 1. Directory Organization

```text
RR2_KROMA_LocalAdaptation/
├── src/kroma/                 # Preserved original KROMA package & CLI (`kroma`)
├── experiments/configs/       # Original OAEI configs + `ollama/` method configs
├── 1_Source/
│   ├── adapters/
│   │   ├── ollama/            # OllamaChatProvider, /api/show <=4B verifier, strict JSON/XML parser
│   │   └── embeddings/        # Disk embedding cache, OllamaEmbeddingProvider, Py3.13 Node2Vec fallback
│   ├── agents/                # 2-hop retrieval, prompt builders, single & debate matchers
│   ├── application/           # Config loader, ExperimentManager, LocalKromaPipeline, CLI
│   ├── evaluation/            # Stage-separated evaluator & paper-vs-local comparison generator
│   ├── experiments/configs/   # YAML configs for `deterministic_bio_mini` & 6 OAEI tracks
│   └── tests/                 # Unit tests (mocked) & live Ollama integration tests
├── 2_Dataset/
│   ├── OAEI/                  # `deterministic_bio_mini/` benchmark + OAEI placement guide
│   ├── dictionaries/          # Local JSONL concept caches (`bio_src_dict.jsonl`, `bio_tgt_dict.jsonl`)
│   └── external_knowledge/    # Staging folder for external KB caches
├── 3_Temporal/
│   ├── cache/embeddings/      # Cached `.npy` + `.index.json` embedding vectors
│   ├── checkpoints/           # Per-pair JSONL checkpoints for interruption recovery
│   └── logs/                  # Structured JSONL run logs
├── 4_Build/
│   ├── predictions/           # Per-pair prediction JSONLs & expert review CSVs
│   ├── metrics/               # Run metrics JSON, config snapshots, verified model metadata
│   ├── comparisons/           # Cross-run CSV & JSON comparison bundles
│   └── reports/               # Markdown comparison reports
└── 5_Documentation/           # Assessment, architecture, experiment guides, paper mapping
```

---

## 2. Preserved Original Components vs Extensions

- **Unchanged Core Algorithms:** `kroma.algorithms.refinement` (`offline_refine`, `online_refine`), `kroma.algorithms.utils` (`compute_node_ranks`, `merge_graphs`), `kroma.retrieval.vector_store.VectorStore`, `kroma.metrics.scoring.calculate_metrics`, `kroma.tasks.loader.CsvAlignmentLoader`, `kroma.tasks.query_engine`.
- **Minimal Compatibility Fixes in `src/kroma/`:**
  - `src/kroma/config/arguments.py`: Optional `num_ctx`, `timeout`, `max_retries`, `extra_options` fields on `ModelArguments`.
  - `src/kroma/inference/factory.py`: Supports local backends with `requires_api_key = False` and optional constructor kwargs without breaking `openai` or `togetherai`.
  - `src/kroma/observers.py`: Accepts both `api_calls` and `api_call_cnt` and derives `token_count`.
  - `src/kroma/algorithms/node2vec.py`: Falls back to `1_Source/adapters/embeddings/node2vec_py313.py` when `node2vec`/`gensim` is unavailable on Python 3.13 (`numpy>=2`).
- **New Modular Pipeline (`1_Source/application/local_pipeline.py`):**
  - Enforces a strict data boundary between unlabeled `PairRecord` matching inputs and `LabeledPair` partitions (`data_splits.py`: `train`/`demo`, `calibration`, `test`), preventing evaluation-label leakage and ensuring static demonstration provenance.
  - Integrates `calibration.py` (`calibrate_confidence_threshold`) strictly on disjoint calibration splits and computes threshold-free `average_precision` & `precision_recall_curve`.
  - Connects `online_refine` / `offline_refine` equivalence classes as label-free structural peer context and defers bisimulation rank/block conflicts (`expert_qs`), recording pre/post graph states.
  - Resolves multi-agent debate ties deterministically and order-independently via `resolve_debate_votes()` (`tie_policy="abstain"` default).
  - Separates candidate-generation recall (against the full reference alignment set) from split matching performance and excludes `0.0 ms` pruned pairs from LLM latency averages.
  - Enforces strict `<= 4B` parameter verification via Ollama `/api/show` before inference and Git-independent SHA-256 provenance + artifact immutability (`ExperimentManager`).
