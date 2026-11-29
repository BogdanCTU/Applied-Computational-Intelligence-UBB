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

---

## 5. Phase 7 — Experimental Validity Audit (2026-11-28)

- **Audit Report:** [phase7_experimental_validity_audit.md](5_Documentation/experiments/phase7_experimental_validity_audit.md)
- **Artifact & Arithmetic Verification:** Independently recomputed all 9 runs from `4_Build/predictions/*.jsonl` and `2_Dataset/OAEI/deterministic_bio_mini/small.csv`. Confirmed `0` duplicate pairs, `0` URI/label mismatches, verified `<=4B` model metadata (`qwen2.5:3b`: `3,085,938,688`; `deepseek-r1:1.5b`: `1,777,088,000`), and `0` CSV/JSON comparison mismatches.
- **Ranked Validity Findings:**
  - **Critical (2):** Test-label leakage & dynamic threshold-coupled feedback loop in `_build_demos()`; in-sample selection of confidence threshold `7.5` on the same 30-pair dataset.
  - **High (3):** Side-effect-only refinement (`Mode D == Mode B`, `Mode E == Mode C` with 0 diffs); non-comparable 10-pair subsampling (`sample_sz=5`) in `deepseek-r1:1.5b` and Mode H (where `B75` also gets `F1 = 0.8889` on the exact same 10 pairs); `average_inference_latency_ms` averaging `0.0 ms` pruned rows and conflating per-pair vs per-call latency.
  - **Medium / Low (7):** Silent insertion-order tie-breaking in 2-agent debate (`M1`), labeled-vs-full-pool candidate counts (`M2`), `B85` schema drift (`M3`), cross-model confidence scale mismatch (`M4`), symmetric gating on `NO` predictions (`L1`), upstream top-down rank discrepancy (`L2`), and reduced mini Node2Vec walk counts (`L3`).
- **Scope:** Read-only audit; no code, predictions, metrics, or historical docs were altered, and Phase 8 was not started.

---

## 6. Phase 8 — Experimental Protocol Correction & Leakage-Free Revalidation (2026-11-28)

- **Protocol Correction Report:** [phase8_protocol_correction.md](5_Documentation/experiments/phase8_protocol_correction.md)
- **Key Fixes Implemented (`1_Source/`):**
  - **Eliminated Evaluation-Label Leakage (`C1`):** Removed dynamic `_build_demos()`, introduced strict `PairRecord` (unlabeled) vs `LabeledPair` boundary (`1_Source/application/data_splits.py`), enforced static/external demonstration provenance validation, and moved ground-truth access strictly post-prediction.
  - **Held-Out Calibration & Threshold-Free Metrics (`C2`):** Added stratified `train`/`calibration`/`test` partitioning with `DataLeakageError` isolation guards (`1_Source/evaluation/calibration.py`) plus `average_precision` and `precision_recall_curve` (`1_Source/evaluation/evaluator.py`).
  - **Faithful Refinement Integration (`H1`):** Preserved `online_refine` / `offline_refine` (`src/kroma/algorithms/refinement.py`), exposed label-free equivalence block context to subsequent pairs, deferred bisimulation conflict edges (`expert_qs`) to expert review, and logged pre/post graph states and affected counts.
  - **Comparability, Candidate Denominators & Debate Tie Policy (`H2`, `M1`, `M2`):** Corrected `candidate_generation_recall` to always divide by full-reference positives, added `evaluation_manifest_sha256` & `check_experiment_comparability(strict=True)`, and replaced insertion-order debate tie resolution with order-independent `resolve_debate_votes()` (`tie_policy="abstain"` default).
  - **Latency & Provenance (`H3`, `M3`):** Excluded `0.0 ms` pruned rows from LLM inference latency averages, separated per-request vs per-pair debate latencies, added Git-independent SHA-256 source/prompt fingerprints, and enforced experiment ID uniqueness & completed-artifact immutability (`1_Source/application/experiment_manager.py`).
- **Verification:** `42 passed, 0 failed` (`3.24s`) via `.venv/bin/pytest tests/ 1_Source/tests/ -v`; all 57 historical artifact files preserved untouched (identical SHA-256 manifest `9e17c6f751c6bdbf2b5a1cef88773c9594f2b525b20e38cfdd941fa51059942f`).

---

## 7. Phase 9 — Official OAEI Dataset Acquisition & Validation (2026-11-28)

- **Converter & Tests:** `1_Source/application/oaei_converter.py`, `1_Source/tests/test_oaei_converter.py`.
- **Acquired Official Benchmarks (`2_Dataset/OAEI/<track>/` & `2_Dataset/dictionaries/<track>/`):**
  - `mouse_human` (OAEI 2025 Anatomy, `1,516` ref pairs; `genid` synonyms/definitions dereferenced)
  - `ncit_doid` (OAEI Bio-ML 2024 Zenodo `13119437`, `4,686` ref pairs; benchmark drawn strictly from `refs_equiv/test.tsv` + `test.cands.tsv`)
  - `envo_sweet` (MELT Biodiv 2023 `envo-sweet`, `804` unique ref pairs)
  - `mi_matonto` (MSE-Benchmark `secondTestCase`, `302` ref pairs, full ontologies exported)
  - `yago_wikidata` (MELT CommonKG `yago-wikidata-v1-small`, `304` ref pairs, flat schema `0` edges)
  - `nell_dbpedia` (MELT `nell-dbpedia-v1` reference `129` pairs + `SmallTestCase` schemas, `1` typo URI documented)
- **Inventory Doc:** [oaei_dataset_inventory.md](5_Documentation/datasets/oaei_dataset_inventory.md) with verified SHA-256 `dataset_manifest.json` files.

---

## 8. Phase 10 — Leakage-Free Mini Revalidation (2026-11-28)

- **Isolated Outputs:** Added `--temporal-root`/`--build-root` isolation (`1_Source/application/config.py`, `local_pipeline.py`, `cli.py`), writing all Phase 10 runs to `4_Build/phase10_mini_revalidation/` and `4_Build/phase10_calibration_check/`.
- **Results (`8` comparable zero-shot `@8.5` runs + `1` calibration check):** Removing leakage eliminated artificial Phase 5 inflation (`B_local_kroma_v2` `qwen2.5:3b`: `Cand. Recall=1.000, AP=0.768, Raw F1=0.571, F1@8.5=0.000`; `C_no_retrieval_v2`: `Cand. Recall=0.300, AP=0.485, Raw F1=0.000`; `F_alt_prompt_v2`: `AP=0.935, F1@8.5=0.333`; `deepseek-r1:1.5b`: `AP=0.285, 5/23 invalid`; `H_debate_v2`: `AP=0.680, 488.0s`; `Run 09 held_out_cal`: `tau=8.0, F1=0.444, AP=0.813`).
- **Verification & Report:** Independent recomputation (`1_Source/evaluation/independent_verifier.py`) + `check_experiment_comparability(strict=True)` passed; documented in [phase10_mini_revalidation.md](5_Documentation/experiments/phase10_mini_revalidation.md).

---

## 9. Phase 11 — Official OAEI Benchmark Execution (2026-11-28 – 2026-11-29)

- **Adapter Robustness Fix:** Added 32-item batch chunking + `truncate=True` in `1_Source/adapters/embeddings/ollama_embeddings.py` after large-ontology `/api/embed` payloads hit Ollama's `/tokenize` limit (`400 Bad Request`).
- **Executed Matrix (`20` runs in `4_Build/phase11_oaei_benchmarks/`, `N=250` pairs/track -> `50` cal / `200` blind test):**
  - Batch 1 (`6` tracks, `qwen2.5:3b` baseline): `yago_wikidata` `F1=0.789`, `nell_dbpedia` `F1=0.644`, `mi_matonto` `F1=0.298`, `mouse_human` `F1=0.217`, `ncit_doid` `F1=0.000` (`Raw F1=0.095`), `envo_sweet` `F1=0.000` (`Raw F1=0.049`); macro `F1=0.325` (`36.1%` retention of paper Llama-3.3-70B `0.8991`), micro `P=0.937`, micro `F1=0.389`.
  - Batch 2 (`9` ablations on `mouse_human`, `mi_matonto`, `yago_wikidata`) & Batch 3 (`5` variants: `nomic-embed-text`, `concise_structured`, `deepseek-r1:1.5b` on `mi_matonto` -> `F1=0.049`, `10/27` invalid).
  - All `20` runs passed independent metric recomputation (`< 1e-5`), zero overlap/leakage checks, and `<= 4B` verification.

---

## 10. Phase 12 & Phase 13 — Scientific Analysis, Final Report & Project Audit (2026-11-29)

- **Quantitative Analysis (`1_Source/evaluation/phase12_analysis.py`):** Generated 9 structured CSV/JSON/MD outputs in `4_Build/phase12_analysis/` (1,000-resample bootstrap 95% CIs, threshold sensitivity, PR curves, runtime efficiency, ablation deltas) and answered `RQ1`–`RQ10` in [phase12_scientific_analysis.md](5_Documentation/experiments/phase12_scientific_analysis.md).
- **Final Academic Report & Audit:** Authored 28-section [final_research_report.md](5_Documentation/research/final_research_report.md), updated [README.md](README.md), and passed all 14 final project audit checks including `44` passing unit/integration tests and exact `57`-file historical immutability verification (`9e17c6f751c6bdbf2b5a1cef88773c9594f2b525b20e38cfdd941fa51059942f`).

---

## 11. Presentation Package — Original Verification, Minimal GUI & Overview Report (2026-11-29)

- **Original KROMA Verification:** Verified all 9 architectural stages against upstream `src/kroma/` and ISWC 2025 `full.pdf` (`arxiv:2507.14032`) in [original_reimplementation_verification.md](5_Documentation/research/original_reimplementation_verification.md).
- **Minimal Stdlib Web GUI (`1_Source/gui/`, `scripts/launch_gui.sh`):** Added non-blocking white/black minimalist web UI calling `LocalKromaPipeline` directly (`3_Temporal/gui_demo/`, `4_Build/gui_demo/`), enforcing `/api/show <= 4B`, Ollama health checks, live stage progress, metrics display, and CSV export.
- **Academic Presentation Docs:** Added [project_overview_and_results.md](5_Documentation/research/project_overview_and_results.md) (13 sections) and [live_demo_guide.md](5_Documentation/user_guide/live_demo_guide.md); expanded automated suite to `46 passed` (`1_Source/tests/test_gui.py`) and verified a live end-to-end GUI demo run against `qwen2.5:3b`.
