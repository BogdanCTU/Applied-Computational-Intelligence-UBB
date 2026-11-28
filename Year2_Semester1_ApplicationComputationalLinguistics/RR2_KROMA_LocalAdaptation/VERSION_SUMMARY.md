# VERSION_SUMMARY — KROMA Python 3.13 & Local Ollama Adaptation

**Version:** `0.1.0-local-ollama-py313`  
**Date:** 2026-11-28  
**Runtime:** Python `3.13.16` in project-local `.venv` (`macOS arm64`)

---

## 1. Summary of Changes from Upstream KROMA

1. **Python 3.13 Compatibility & Cross-Platform Dependencies**
   - Updated `pyproject.toml`, `requirements.txt`, and `setup.sh` for Python `3.13` (`requires-python = ">=3.12,<3.14"`).
   - Removed Linux-only `nvidia-*-cu12` / `triton` pins from `requirements.txt`.
   - Added a faithful Grover & Leskovec (2016) 2nd-order biased random-walk + PyTorch Skip-Gram `Node2Vec` fallback (`1_Source/adapters/embeddings/node2vec_py313.py`) wired via `ImportError` fallback in `src/kroma/algorithms/node2vec.py` because upstream `node2vec` depends on `gensim` (`numpy<2.0`, lacking Python 3.13 wheels).
   - Fixed invalid trailing comma in `experiments/configs/dictionary.json`.
   - Applied minimal backward-compatible extensions in `src/kroma/config/arguments.py`, `src/kroma/inference/factory.py` (`requires_api_key` flag + optional provider kwargs), and `src/kroma/observers.py` (`api_calls` / `api_call_cnt` and `token_count` alignment).

2. **Modular Local Ollama Inference & `<=4B` Parameter Guard (`1_Source/adapters/ollama/`)**
   - `OllamaChatProvider` (`provider.py`) implementing `ChatProvider` over `/api/chat` with configurable endpoint (`http://localhost:11434`), `temperature`, `num_ctx`, `timeout`, `max_retries`, `max_output_tokens`, `think`, `seed`, and structured logging.
   - `metadata.py`: queries `/api/show` and `/api/tags` to verify actual `general.parameter_count` before inference, rejecting models above `4,000,000,000` parameters (verified rejecting `qwen3.5:4b` at `4.54B` and `gemma4:12b` at `12.38B`).
   - `parser.py`: strips `<think>` blocks, extracts JSON from code fences or prose, validates `YES`/`NO` and `[0, 10]` confidence, and supports `xml_tags` compatibility mode; invalid/ambiguous/empty responses never convert into positive matches.

3. **Embedding Caching & Alternative Local Embeddings (`1_Source/adapters/embeddings/`)**
   - `CachedEmbeddingModel` (`cache.py`) persists `.npy` + `.index.json` vectors in `3_Temporal/cache/embeddings/`.
   - `OllamaEmbeddingProvider` (`ollama_embeddings.py`) integrates local Ollama `/api/embed` models (`nomic-embed-text:latest`) for Mode G ablations while preserving `allenai/scibert_scivocab_uncased` as default.

4. **14-Step Local Pipeline, Experiment Management & Evaluation (`1_Source/agents/`, `application/`, `evaluation/`)**
   - `LocalKromaPipeline` executes all 14 KROMA stages, fixes upstream's vector-store dimension mismatch (896 vs 768) and tuple-vs-string key bugs, separates candidate-generation recall (`top_k`) from final matching metrics, persists per-pair checkpoints in `3_Temporal/checkpoints/`, and writes config snapshots, model metadata, predictions, and metrics in `4_Build/`.
   - `1_Source/evaluation/comparison.py` generates CSV/JSON/Markdown comparison reports keeping `paper_reported` numbers strictly separated from `adapted_local_model_experiment` runs.

---

## 2. Verified Local Models (`http://localhost:11434`)

| Model | Parameter Count (`/api/show`) | Status under `<=4B` Policy | Notes |
| :--- | :---: | :---: | :--- |
| `qwen2.5:3b` | `3,085,938,688` (3.09B) | **Eligible** | Fast structured JSON output (~3–4s/pair) |
| `deepseek-r1:1.5b` | `1,777,088,000` (1.78B) | **Eligible** | Emits `<think>` reasoning; needs `max_output_tokens >= 1024` |
| `qwen3.5:4b` | `4,538,986,496` (4.54B) | **Rejected** | Exceeds `4.00B` despite `:4b` tag |
| `gemma4:12b` | `12,382,568,756` (12.38B) | **Rejected** | Exceeds `4.00B` |
| `nomic-embed-text:latest` | `136,727,040` (136.7M) | **Embedding-only** | Used in Mode G local embedding ablation |

---

## 3. Executed Benchmarks, Ablations & Tests

- **Automated Test Suite:** `34 passed, 0 failed` via `.venv/bin/pytest tests/ 1_Source/tests/ -v` (8 original tests + 24 unit tests + 2 live Ollama integration tests).
- **Executed Experiments (`deterministic_bio_mini`):** 9 live Ollama runs completed across Modes B (`8.5` and `7.5` thresholds), C (no retrieval), D (no refinement), E (no retrieval/refinement), F (alt prompt), G (`nomic-embed-text`), `deepseek-r1:1.5b` Mode B, and Mode H (2-agent, 2-round debate). Comparison outputs saved in `4_Build/comparisons/` and `4_Build/reports/experiment_comparison_report.md`.

---

## 4. Known Limitations

- The six upstream OAEI datasets (`mouse_human`, `ncit_doid`, `nell_dbpedia`, `yago_wikidata`, `envo_sweet`, `mi_matonto`) are not bundled in the repository, so OAEI track experiments could not be executed locally (YAML configs for all 6 tracks are provided under `1_Source/experiments/configs/oaei_tracks/`).
- `qwen2.5:3b` self-reported confidence peaks around `8.0`, causing KROMA's 70B-calibrated `8.5` threshold to gate valid matches to `uncertain`; local `<=4B` runs require calibrated thresholds (e.g., `7.5`).
- `deepseek-r1:1.5b` forces `<think>` generation even with `think: false` in Ollama 0.40, increasing latency (~18s/pair) and token usage (~615 output tokens/call).
