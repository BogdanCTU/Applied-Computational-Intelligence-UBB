# Phase 8 — Experimental Protocol Correction & Leakage-Free Revalidation

**Date:** 2026-11-28  
**Status:** Protocol corrections implemented and verified via automated regression suite (`42 passed` in `.venv`). Historical experiments (`9` runs in `4_Build/`) preserved untouched (`0` files modified).

---

## 1. Phase 7 Findings Addressed

| Phase 7 ID | Severity | Defect Addressed | Resolution Implemented |
| :--- | :---: | :--- | :--- |
| **C1** | Critical | Test-label leakage & dynamic threshold-coupled feedback in `_build_demos()` | Removed `_build_demos()`; introduced `PairRecord` vs `LabeledPair` boundary, static disjoint demonstrations, and post-prediction evaluation |
| **C2** | Critical | In-sample confidence threshold selection (`7.5` tuned on `B85` test data) | Added stratified `train`/`calibration`/`test` partitioning (`data_splits.py`) and strictly isolated `calibrate_confidence_threshold()` (`calibration.py`) + threshold-free AP & PR curve |
| **H1** | High | Refinement executed after predictions without influencing matching | Preserved `online_refine` / `offline_refine`, exposed label-free equivalence block context to subsequent pairs, deferred bisimulation conflict edges (`expert_qs`), and logged pre/post states |
| **H2** | High | Non-comparable 10-pair subsampling (`sample_sz=5`) & subsampled `Candidate Recall@K` denominator | `CandidateStageMetrics` now uses full-reference positives for `candidate_generation_recall`; added `evaluation_manifest_sha256` & `check_experiment_comparability(strict=True)` |
| **H3** | High | `average_inference_latency_ms` included `0.0 ms` pruned pairs and conflated per-pair vs per-call latency | Separated `average_llm_time_per_request_ms`, `average_llm_time_per_evaluated_pair_ms`, `total_llm_inference_time_s`, and stage timings |
| **M1** | Medium | Insertion-order-dependent 2–2 tie resolution in `majority_vote` | Replaced with order-independent `resolve_debate_votes()` defaulting to conservative `tie_policy="abstain"`, sorting round opinions canonically |
| **M2–M3 / Provenance** | Medium | Missing full candidate pool count, missing provenance hashes, possible ID collision/overwrite | Added `full_ontology_candidate_pool_size`, Git-independent `source_tree_sha256` & `prompt_sha256`, `ExperimentAlreadyExistsError`, and `ExperimentImmutableError` |

---

## 2. Code Files Modified and Created

- **Created:**
  - `1_Source/application/data_splits.py`: `PairRecord`, `LabeledPair`, `DataPartitionManifest`, `validate_partition_isolation()`, `create_stratified_partitions()`, `load_external_demonstrations()`.
  - `1_Source/evaluation/calibration.py`: `CalibrationResult`, `calibrate_confidence_threshold()`.
  - `1_Source/tests/test_phase8_protocol_corrections.py`: 8 multi-aspect regression test functions covering all 16 Phase 8 verification requirements.
- **Modified:**
  - `1_Source/agents/matcher.py`: `resolve_debate_votes()`, order-independent `evaluate_pair_debate()`, per-call latencies, `debate_details`.
  - `1_Source/application/config.py`: `demonstrations_csv`, `train_ratio`, `calibration_ratio`, `test_ratio`, `calibration_protocol`, `debate_tie_policy`.
  - `1_Source/application/experiment_manager.py`: ID-collision/immutability guards, `save_split_manifest()`, Git-independent source/prompt SHA-256 & runtime environment provenance.
  - `1_Source/application/local_pipeline.py`: Leakage-free pipeline, static/external demo boundary, held-out calibration hook, faithful refinement integration, accurate stage timings.
  - `1_Source/evaluation/evaluator.py`: Full-reference `CandidateStageMetrics`, AP & PR curve, LLM-only latency & debate request separation, `ground_truth_map` post-prediction evaluation, `evaluated_pair_ids` manifest hash.
  - `1_Source/evaluation/comparison.py`: `IncomparableExperimentsError` and `check_experiment_comparability()`.

---

## 3. Leakage Prevention Architecture

1. **Strict Type Boundary:** Alignment CSV rows are partitioned into `LabeledPair` objects at load time, then stripped into unlabeled `PairRecord(source, source_uri, target, target_uri)` before entering prediction generation.
2. **Zero Access to Evaluation Labels:** `_evaluate_unlabeled_pair()`, `online_refine()`, `offline_refine()`, and checkpoint/prediction JSONL writers never receive `relation` or `true_relation`.
3. **Static Demonstration Provenance:** `_build_demos()` has been permanently deleted. Demonstrations are either empty (`"zero_shot"`, default), drawn from a disjoint `train` split (`"stratified_train_split:<split_id>"`), or loaded from an explicit external CSV (`"external_csv:<path>"`) checked against `cal_ids | test_ids` via `validate_partition_isolation()`.
4. **Post-Prediction Evaluation:** `compute_full_evaluation(..., ground_truth_map=test_gt_map)` joins predictions against ground-truth labels only after all predictions and refinements have completed.

---

## 4. Data Partition Architecture

- `create_stratified_partitions()` deterministically stratifies positives and negatives with `seed` into mutually exclusive `train`, `calibration`, and `test` splits.
- `validate_partition_isolation()` raises `DataLeakageError` on any non-empty intersection across `train`/`demo`, `calibration`, and `test`.
- Full pair membership and `manifest_sha256` are persisted to `4_Build/metrics/<exp_id>.split_manifest.json`.
- For datasets with `< 100` pairs (`deterministic_bio_mini`: 30 pairs), `DataPartitionManifest.statistical_note` and `CalibrationResult.statistical_warning` explicitly warn that splits lack statistical power for generalizable threshold optimization.

---

## 5. Refinement Integration Findings & Implementation

- **Original Semantics Preserved:** `src/kroma/algorithms/refinement.py` (`offline_refine`, `online_refine`) remains unchanged and executes on the original cadence (initialization, after accepted/rejected decisions, every `offline_refine_every=5` pairs, and final pass) without ground-truth labels.
- **Pipeline Connection:**
  - When `enable_refinement=True`, live `equiv_classes` provide label-free structural equivalence peer context (`_refined_equivalence_context()`) to subsequent candidate prompts, and bisimulation rank/block conflict edges (`expert_qs` returned by `online_refine`) defer the conflicting pair (`status="uncertain"`, `pred_relation=0`, `refinement_affected=True`, `refinement_action="deferred_bisim_conflict"`) to `*_expert_reviews.csv`.
  - When `enable_refinement=False`, all refinement calls and refined block context are completely bypassed (`invocations={"offline": 0, "online": 0}`, `refinement_time_s=0.0`).
- **Pre/Post State Telemetry:** `refinement_summary` records `pre_refinement_state`, `post_refinement_state` (`nodes`, `edges`, `equivalence_blocks`), `invocations`, and `affected_pairs`.

---

## 6. Debate Tie Policy

- `resolve_debate_votes()` counts valid `YES` and `NO` votes across all agents and rounds independently of agent list order.
- Prior-round opinions are sorted canonically by `agent_name` and filtered with a `(seed, source, target, round_idx)` hash RNG so reordering `debate_agents` yields identical prompts, votes, and final decisions.
- Configurable `debate_tie_policy`: `"abstain"` (default conservative `status="uncertain", pred=0`), `"reject"`, or `"confidence_weighted"`. Full `agent_votes`, `yes_votes`, `no_votes`, `tie_occurred`, and `tie_resolution` are persisted in `debate_details`.

---

## 7. Corrected Metric Definitions

- **`candidate_generation_recall`:** Always `candidate_positives_covered / total_ground_truth_positives` using the **complete** reference alignment set (e.g., `10` positives on `deterministic_bio_mini`), while `candidate_generation_recall_in_split` reports recall within the evaluated split.
- **`full_ontology_candidate_pool_size`:** Records total top-$k$ pairs generated across all source nodes separately from surviving evaluated labeled pairs (`total_candidate_pairs`).
- **Threshold-Free Metrics:** `average_precision` and `precision_recall_curve` are computed across continuous confidence-derived match scores without requiring threshold selection.
- **Comparability Guard:** `check_experiment_comparability(runs, strict=True)` rejects comparisons across mismatched `evaluation_manifest_sha256`, datasets, denominators, or calibration protocols.

---

## 8. Latency Aggregation Methodology

- Zero-latency pruned rows (`status == "pruned_by_candidate_filter"`) are excluded from LLM latency averages (`evaluated_pair_count` vs `pruned_pair_count`).
- `average_llm_time_per_request_ms` (and `average_inference_latency_ms`) averages `per_call_latencies_ms` across actual LLM requests (`llm_request_count`).
- `average_llm_time_per_evaluated_pair_ms` averages total per-pair LLM time over `evaluated_pair_count`.
- `timings` separates `total_pipeline_wall_clock_s`, `retrieval`, `embedding`, `candidate_generation`, `online_refinement`, `offline_refinement`, `refinement_time_s`, and `total_llm_inference_time_s`.

---

## 9. Experiment Provenance Changes

Every new run persists in `config_snapshot.json` and `metrics.json`:
- Unique `experiment_id` (sub-second collision disambiguation + `ExperimentAlreadyExistsError` / `ExperimentImmutableError` guards).
- Git-independent `source_tree_sha256` (`1_Source/`, `src/kroma/`), `config_sha256`, `prompt_sha256`, `alignment_sha256`, `split_manifest_sha256`, and `evaluation_manifest_sha256`.
- Verified Ollama model metadata (`parameter_count`, `digest`, `quantization`), `demo_provenance`, `calibration_protocol`, `debate_tie_policy`, `seed`, and `runtime_environment`.

---

## 10. Regression Tests & Results

- Added 8 comprehensive regression tests in `1_Source/tests/test_phase8_protocol_corrections.py` covering all 16 required behaviors.
- Executed full suite in `.venv`: **`.venv/bin/pytest tests/ 1_Source/tests/ -v` -> `42 passed, 0 failed` in `3.24s`** (8 original tests + 26 prior unit/integration tests + 8 Phase 8 regression tests).
- Historical artifact immutability verified: all 57 files in `4_Build/` and `3_Temporal/checkpoints/` match pre-Phase-8 combined SHA-256 (`9e17c6f751c6bdbf2b5a1cef88773c9594f2b525b20e38cfdd941fa51059942f`).

---

## 11. Remaining Limitations

- All 6 upstream OAEI benchmark tracks remain absent from the workspace (`experiments/dataset/OAEI/`), so large-scale OAEI evaluation and statistically powered held-out calibration cannot yet run.
- `deterministic_bio_mini` (30 pairs) is suitable for protocol/pipeline validation only; its small size prevents statistically robust threshold calibration or scientific generalization claims.
- Only `qwen2.5:3b` (3.09B) and `deepseek-r1:1.5b` (1.78B) are currently pulled locally under `<= 4B` (`llama3.2:3b` has not been pulled).

---

## 12. Proposed Leakage-Free Experiment Matrix (Pending User Approval)

All runs below use **zero-shot (`train_ratio=0.0`)**, identical full evaluation manifest (`30` pairs, `sample_sz=1000`), `top_k=5` (stricter candidate filtering than `8`), `confidence_threshold=8.5` (fixed paper reference, plus threshold-free `average_precision` & `raw_f1` reporting):

| Run # | Mode | Model (`<=4B`) | Embedder | Retrieval | Refinement | Prompt | Tie Policy | Pairs |
| :---: | :--- | :--- | :--- | :---: | :---: | :--- | :--- | :---: |
| 1 | `B_local_kroma_v2` | `qwen2.5:3b` | `scibert` | On | On | `standard` | — | 30 |
| 2 | `C_local_no_retrieval_v2` | `qwen2.5:3b` | `scibert` | **Off** | On | `standard` | — | 30 |
| 3 | `D_local_no_refinement_v2` | `qwen2.5:3b` | `scibert` | On | **Off** | `standard` | — | 30 |
| 4 | `E_local_no_ret_no_ref_v2` | `qwen2.5:3b` | `scibert` | **Off** | **Off** | `standard` | — | 30 |
| 5 | `F_local_alt_prompt_v2` | `qwen2.5:3b` | `scibert` | On | On | `concise_structured` | — | 30 |
| 6 | `G_local_alt_embed_v2` | `qwen2.5:3b` | `nomic-embed-text` | On | On | `standard` | — | 30 |
| 7 | `B_local_kroma_v2` | `deepseek-r1:1.5b` | `scibert` | On | On | `standard` | — | 30 |
| 8 | `H_local_debate_v2` | `qwen2.5:3b`+`deepseek-r1:1.5b` | `scibert` | On | On | `standard` | `abstain` | 30 |

*(Note: Once an OAEI track is placed under `experiments/dataset/OAEI/`, add `held_out_calibration_split` runs with `train=0.05 / cal=0.15 / test=0.80` on 1,000+ pairs.)*
