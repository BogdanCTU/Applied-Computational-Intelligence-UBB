# Phase 7 — Experimental Validity Audit Report

**Audit Date:** 2026-11-28  
**Scope:** Local KROMA Adaptation (`1_Source/`, `src/kroma/`, `2_Dataset/OAEI/deterministic_bio_mini/`, `3_Temporal/`, `4_Build/`) across all 9 executed experiments  
**Constraint Notice:** This audit is strictly read-only on code, predictions, metrics, and configs. No historical results were modified or rerun, and **no claims of scientific reproducibility are made from the 30-pair mini dataset**.

---

## 1. Executive Summary

Independent inspection and metric recomputation across all 9 executed runs in `4_Build/` confirm that **artifact bookkeeping and arithmetic over saved prediction rows are internally consistent**: every run contains matching config snapshots, verified Ollama `/api/show` parameter-count metadata (`qwen2.5:3b` = `3,085,938,688`; `deepseek-r1:1.5b` = `1,777,088,000`), `0` duplicate `(source, target)` pairs, `0` URI or ground-truth label mismatches against `small.csv`, and exact `0`-mismatch parity with `4_Build/comparisons/local_experiments_comparison.csv` and `comparison_bundle.json`.

However, forensic audit of the pipeline code and pair-level prediction logs identified **2 Critical**, **3 High**, **4 Medium**, and **3 Low** validity defects that materially confound ablation and calibration interpretation:

- **Critical (C1) Ground-truth test-label leakage & dynamic demo feedback loop:** `_build_demos()` in `1_Source/application/local_pipeline.py` filters previously scored *evaluation* rows by `pred_relation == true_relation` and injects `true_relation` as few-shot demonstrations into subsequent evaluation prompts. Because only accepted/rejected rows qualify, threshold `8.5` received `0` demos, threshold `7.5` (`B75`) received positive-rich demos (boosting 3 TPs and 1 FP), and Mode F (`concise_structured`) received negative-only demos (amplifying all-`NO` predictions).
- **Critical (C2) In-sample confidence threshold selection:** Threshold `7.5` was chosen after inspecting `qwen2.5:3b` confidence scores (`8.0`) on `deterministic_bio_mini` (`B85`) and then re-evaluated on the exact same 30 pairs (`B75`, `C`–`G`).
- **High (H1) Disconnected refinement loop:** `online_refine` and `offline_refine` execute after predictions are finalized and never update `pred_relation`, candidate pruning, or expert-accepted scores, guaranteeing `Mode D == Mode B` (`0` diffs) and `Mode E == Mode C` (`0` diffs).
- **High (H2) Non-comparable 10-pair subsampling & denominator mismatch (`sample_sz=5`):** `deepseek-r1:1.5b` and Mode H (`H_local_debate_2A_2R`) were run on only 10 of 30 pairs (`sample_sz=5`), and `Candidate Recall@K` / `F1` were evaluated against those 5 sampled positives rather than all 10 reference positives. On the exact same 10 pairs, single-agent `B75` already achieves the identical `F1 = 0.8889` (`10/10` matching predictions).
- **High (H3) Distorted `average_inference_latency_ms`:** Latency averages across all `30` rows including `0.0 ms` pruned pairs (e.g., Mode C reports `1919.65 ms` vs `4113.54 ms` actual LLM latency) and reports per-pair (`4`-call sum = `28,995.23 ms`) rather than per-call latency (`7,248.81 ms`) in debate mode.

---

## 2. Evaluation Correctness Findings (Audit A)

### Verified Correctness (Facts)
1. **Ground-Truth Alignment Loading:** `2_Dataset/OAEI/deterministic_bio_mini/small.csv` contains 30 unique `(source, target)` pairs (`10` positive, `20` negative). Independent matching of every row in all 9 `4_Build/predictions/*.jsonl` files against `small.csv` confirmed `0` ground-truth label mismatches, `0` missing keys, and `0` duplicate pairs.
2. **Entity URI Normalization & Direction:** All `source_uri` and `target_uri` fields match `small.csv` verbatim (`0` URI mismatches across all 9 runs). Source-to-target direction `(source, target)` is preserved consistently throughout `CsvAlignmentLoader`, `VectorStore` indexing/querying, prompt blocks, checkpoint keys, and evaluator confusion counts.
3. **Confidence Extraction & Thresholding (`apply_confidence_gate`):** `parse_structured_response()` cleanly strips `<think>` blocks, extracts JSON from fences/prose, rejects invalid ranges (`>10` or `<0`, e.g., catching `deepseek-r1:1.5b`'s `"confidence": 90` on `S01-T01` as `invalid_or_missing_confidence:90`), and never converts invalid responses into positive matches. Gating logic in `apply_confidence_gate()` strictly implements `accepted` (`YES` and `conf >= thresh`), `rejected` (`NO` and `conf >= thresh`), and `uncertain` (`conf < thresh` or invalid).
4. **Confusion Matrix & P/R/F1 Arithmetic:** Over saved prediction rows (`rows`), `TP`, `FP`, `FN`, `TN`, `Precision`, `Recall`, `F1`, `llm_calls`, `input_tokens`, and `output_tokens` match independent recomputation identically across all 9 runs.

### Verified Discrepancies
1. **Latency Averaging Includes Pruned `0.0 ms` Rows (`evaluator.py`):** `compute_full_evaluation()` averages `row["latency_ms"]` over all `rows` rather than only rows where `llm_calls > 0`. In Mode C (`16` pruned pairs at `0.0 ms`, `14` LLM calls), reported `average_inference_latency_ms` is `1919.65 ms`, whereas actual LLM-only mean latency is `4113.54 ms`. In Mode H, `latency_ms` sums all 4 debate calls (`28,995.23 ms`/pair vs `7,248.81 ms`/call).
2. **Subsampled Reference Denominator (`DS`, `H`):** When `sample_sz=5`, `evaluator.py` computes `Recall` and `Candidate Recall@K` over the 5 sampled positives (`5/5 = 1.000` cand recall; `4/5 = 0.800` recall in Mode H) rather than the full 10-positive reference set (`5/10 = 0.500` cand recall; `4/10 = 0.400` recall; `F1 = 0.5714`).
3. **Symmetric Thresholding on Negative Predictions:** Because `apply_confidence_gate()` requires `confidence >= threshold` (`7.5` or `8.5`) to mark a `NO` response as `rejected`, negative predictions with `confidence` in `{3.0, 5.0, 7.0}` are classified as `uncertain` (`rejected_matches = 0` in 8 of 9 runs) and written to `*_expert_reviews.csv`.
4. **Schema Drift on Run 1 (`B85`):** `B85` ran prior to adding `raw_prediction`, `raw_f1`, and `confidence_threshold` to prediction rows/reports; thus `raw_f1` is `None` in `B85` metrics and empty in `local_experiments_comparison.csv` (its config snapshot confirms `confidence_threshold = 8.5`).

---

## 3. Independent Metric Verification Table

All 9 runs recomputed directly from `4_Build/predictions/*.jsonl` and `small.csv`:

| Run (Short ID) | Mode | Model (`<=4B`) | Thresh | Eval Rows (Pos/Neg) | Reported P / R / F1 | Recomp (Sample) TP/FP/FN/TN · P / R / F1 | Full-10 Ref R / F1 | Cand. Recall (Rep / Full-10) | Avg Lat (Rep / LLM-only ms) | Calls & Tokens (In/Out) Match |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `B85` (`eac6ceac`) | `B_local_kroma` | `qwen2.5:3b` | 8.5 | 30 (10/20) | 0.000 / 0.000 / 0.000 | 0/0/10/20 · 0.000 / 0.000 / 0.000 | 0.000 / 0.000 | 1.000 / 1.000 | 4188.8 / 4833.2 | Exact (`26`, `10922`/`1590`) |
| `B75` (`42512e68`) | `B_local_kroma_calibrated` | `qwen2.5:3b` | 7.5 | 30 (10/20) | 0.875 / 0.700 / 0.778 | 7/1/3/19 · 0.875 / 0.700 / 0.778 | 0.700 / 0.778 | 1.000 / 1.000 | 4008.6 / 4625.3 | Exact (`26`, `12047`/`1556`) |
| `C` (`f548dc61`) | `C_local_no_retrieval` | `qwen2.5:3b` | 7.5 | 30 (10/20) | 1.000 / 0.100 / 0.182 | 1/0/9/20 · 1.000 / 0.100 / 0.182 | 0.100 / 0.182 | 0.400 / 0.400 | 1919.7 / 4113.5 | Exact (`14`, `5153`/`763`) |
| `D` (`ee8db9b1`) | `D_local_no_refinement` | `qwen2.5:3b` | 7.5 | 30 (10/20) | 0.875 / 0.700 / 0.778 | 7/1/3/19 · 0.875 / 0.700 / 0.778 | 0.700 / 0.778 | 1.000 / 1.000 | 3114.8 / 3594.0 | Exact (`26`, `12047`/`1556`) |
| `E` (`df98db4f`) | `E_local_no_ret_no_ref` | `qwen2.5:3b` | 7.5 | 30 (10/20) | 1.000 / 0.100 / 0.182 | 1/0/9/20 · 1.000 / 0.100 / 0.182 | 0.100 / 0.182 | 0.400 / 0.400 | 1552.7 / 3327.2 | Exact (`14`, `5153`/`795`) |
| `F` (`bd877824`) | `F_local_alt_prompt` | `qwen2.5:3b` | 7.5 | 30 (10/20) | 0.000 / 0.000 / 0.000 | 0/0/10/20 · 0.000 / 0.000 / 0.000 | 0.000 / 0.000 | 1.000 / 1.000 | 3741.0 / 4316.6 | Exact (`26`, `10862`/`1262`) |
| `G` (`11c11997`) | `G_local_alt_embeddings` | `qwen2.5:3b` | 7.5 | 30 (10/20) | 0.875 / 0.700 / 0.778 | 7/1/3/19 · 0.875 / 0.700 / 0.778 | 0.700 / 0.778 | 1.000 / 1.000 | 3076.1 / 3845.1 | Exact (`24`, `11125`/`1362`) |
| `DS` (`7c7e8163`) | `B_local_kroma` | `deepseek-r1:1.5b` | 8.5 | 10 (5/5) | 0.000 / 0.000 / 0.000 | 0/0/5/5 · 0.000 / 0.000 / 0.000 | 0.000 / 0.000 | 1.000 / 0.500 | 18087.0 / 18087.0 | Exact (`10`, `4216`/`6148`) |
| `H` (`be23d660`) | `H_local_debate_2A_2R` | `qwen2.5:3b+deepseek-r1:1.5b` | 7.5 | 10 (5/5) | 1.000 / 0.800 / 0.889 | 4/0/1/5 · 1.000 / 0.800 / 0.889 | 0.400 / 0.571 | 1.000 / 0.500 | 28995.2 / 28995.2 | Exact (`40`, `17264`/`14475`) |

---

## 4. Experiment Artifact Integrity Findings (Audit B)

- **Completeness:** All 9 runs have `.json` metrics, `.config_snapshot.json`, `.model_metadata.json`, `3_Temporal/checkpoints/*.jsonl`, `3_Temporal/logs/*.jsonl`, `4_Build/predictions/*.jsonl`, and `*_expert_reviews.csv`.
- **Checkpoints & Resume:** Prediction row counts match checkpoint row counts 1:1 (`30` rows for `B85, B75, C, D, E, F, G`; `10` rows for `DS, H`). No partial, truncated, or mis-resumed production runs were found.
- **Model Metadata Verification:** Every run recorded verified Ollama parameter counts strictly under 4B (`qwen2.5:3b`: `3,085,938,688` = 3.09B; `deepseek-r1:1.5b`: `1,777,088,000` = 1.78B).
- **Expert Review Logs:** Across all 9 runs, `*_expert_reviews.csv` contains `0` `rank_conflict_online_refine` entries; all rows are `low_confidence:*` (`26` in `B85`, `18` in `B75`/`D`, `13` in `C`/`E`, `3` in `F`, `16` in `G`, `10` in `DS` including `1` `invalid_or_missing_confidence:90`, `6` in `H`).
- **Comparison Report Parity:** `4_Build/comparisons/local_experiments_comparison.csv` (9 rows), `comparison_bundle.json` (9 `local_executed_runs`, 14 `paper_reported_reference`), and `4_Build/reports/experiment_comparison_report.md` match the underlying `.json` files with `0` discrepancies.

---

## 5. Ablation Validity Analysis (Audit C)

| Observation | Root Cause Classification | Forensic Evidence from Code & Artifacts |
| :--- | :--- | :--- |
| **1. Mode B (`8.5`) `F1 = 0.0`** | **Model behavior + Config + Pipeline feedback** | `qwen2.5:3b` answered `YES` on 4 TPs (`S19-T19`, `S16-T16`, `S18-T18`, `S01-T01`) with `conf=8.0 < 8.5`. All 26 pairs became `uncertain`, so `_build_demos()` stayed empty (`0`-shot throughout). |
| **2. Calibrated Mode B (`7.5`) `F1 = 0.778`** | **Pipeline defect (test-label demo leakage) + In-sample threshold tuning** | At `7.5`, accepting `S19-T19` (`conf=8.0 >= 7.5`) unlocked `_build_demos()` to inject ground-truth-checked `YES` demos (`input_tokens` jumped from `456 -> 571` on `S01-T01` and `408 -> 525` on `S07-T07`). This boosted 3 additional TPs (`S02-T02`, `S07-T07`, `S08-T08`) and shifted `S20-T18` (`Leukocyte <-> Red Blood Corpuscle`) to a False Positive (`conf=8.5`). |
| **3. Mode C (no retrieval) `F1 = 0.182`** | **Expected outcome (strong retrieval effect)** | Disabling `bio_src`/`bio_tgt` dictionaries removed synonyms & definitions from both embeddings and prompts. `Candidate Recall@8` fell from `1.0 -> 0.4` (6 TPs pruned), and `qwen2.5:3b` matched only `1/4` surviving TPs. |
| **4. Mode D (no refinement) `==` Mode B75** | **Pipeline implementation defect (High)** | Pair-by-pair diff confirmed `pred_diffs=0`, `conf_diffs=0`, `sim_diffs=0`, `status_diffs=0`. `online_refine` and `offline_refine` run *after* `pred_relation` is finalized and written to disk, and never modify predictions, `top_k` candidates, or prompts. |
| **5. Mode E (no ret/ref) `==` Mode C** | **Same pipeline implementation defect (High)** | Pair-by-pair diff confirmed `pred_diffs=0`, `conf_diffs=0`, `sim_diffs=0`, `status_diffs=0` for the exact same reason as Mode D. |
| **6. Mode G (`nomic-embed-text`) `==` Mode B75 (`F1=0.778`)** | **NOT a defect — Consequence of mini dataset** | All 30 cosine similarities changed (`mean |Δsim| = 0.1409`), 8 confidences changed, and Nomic pruned 6 negatives (`24` LLM calls, `436.7 MB` RAM) vs SciBERT's 4 (`26` calls, `817.8 MB` RAM). F1 matched because all extra pruned pairs were TNs and `qwen2.5:3b` reached identical binary decisions on the shared 24 pairs. |
| **7. Mode F (alt prompt) `F1 = 0.0`** | **Model behavior + Negative demo loop (NOT parser defect)** | `invalid_responses = 0`; `rejected_matches = 23` (`conf=8.0`), `uncertain = 3`. The strict prompt wording caused `NO` on all pairs (even `Erythrocyte <-> Red Blood Corpuscle` had `answer="NO", conf=8.0` while its `reason` text explicitly stated they represent the same entity), and `_build_demos()` then reinforced all-`NO` demos. |
| **8. Mode H (debate) `F1 = 0.889` on 10 pairs** | **Subsampling comparability defect + Tie-breaking artifact** | On the exact same 10 pairs (`sample_sz=5`), single-agent `B75` ALREADY scores `TP=4, FP=0, FN=1, TN=5, F1=0.8889` (`10/10` identical predictions!). Moreover, `deepseek-r1:1.5b` alone predicted `NO` on all 10 pairs (`0` YES), so every `YES` in Mode H was a 2–2 tie resolved by insertion order in `majority_vote` in favor of Agent 0 (`qwen2.5:3b`), at 4× LLM calls (`40` vs `10`). |

---

## 6. Confidence Calibration Analysis (Audit D)

1. **Parsing & Authenticity:** Confidence values are genuinely generated by the LLMs (never altered or rescaled in code) and consistently parsed.
2. **Observed Distributions (Ordinal, Non-Calibrated):**
   - `qwen2.5:3b` (`B85`): Positives `[5, 5, 5, 5, 5, 7, 8, 8, 8, 8]`; Negatives `[3, 3, 3, 3, 3, 5, 5, 5, 5, 5, 5, 7, 7, 7, 7, 7]`. Coarse 4-level ordinal scale (`{3, 5, 7, 8}`).
   - `qwen2.5:3b` (`B75`, with leaked demos): Positives `[5, 5, 7, 8, 8, 8, 8.5, 8.5, 8.5, 8.5]`; Negatives `[3 (x7), 5 (x5), 7 (x3), 8.5 (x1)]`.
   - `qwen2.5:3b` (`F`): Positives all `8.0` (`NO`); Negatives `[5, 5, 7, 8 (x13)]` (`NO`).
   - `deepseek-r1:1.5b` (`DS`): Positives `[5, 5, 5, 5, None(raw=90)]`; Negatives `[0, 0, 5, 5, 5]`. Exhibits scale mismatch (`90` on a `0–100` scale) and zero high-confidence separation.
3. **In-Sample Tuning & Cross-Model Non-Comparability:** Threshold `7.5` was selected *in-sample* after observing `B85` on the same 30 pairs, invalidating generalization claims. Threshold `8.5` (calibrated on 70B models in `full.pdf`) is not comparable across `qwen2.5:3b` (peaks at `8.0` zero-shot), `deepseek-r1:1.5b` (peaks at `5.0`), and 70B models.
4. **Recommended Calibration Protocol:**
   - Partition labeled data into disjoint **development/calibration** and **held-out test** sets (or nested stratified CV on OAEI tracks).
   - Select threshold $\tau$ exclusively on the calibration fold (or report threshold-free **ROC-AUC** and **PR-AUC** alongside calibration metrics **ECE** and **Brier score**).
   - Decouple positive acceptance threshold $\tau_{\text{pos}}$ from negative rejection threshold $\tau_{\text{neg}}$ (or treat `confidence < tau` on `NO` as rejected with uncertainty flag rather than routing clear `NO`s at `3.0–5.0` to expert review).

---

## 7. Candidate Generation Analysis (Audit E)

- **Behavior Verified:** `VectorStore` computes exact cosine similarity over fused `[text || node2vec]` vectors (`896-d` for SciBERT, `896-d` for Nomic), selects `top_k = 8` targets per source node (`8/21 = 38.1%` of target ontology), produces `0` duplicates, and preserves `(source, target)` normalization.
- **Sensitivity Verified:** Disabling retrieval (`Mode C/E`) drops `Candidate Recall@8` from `1.000` (`10/10`) to `0.400` (`4/10`), proving retrieval ground sets drive recall. Switching embedder to `nomic-embed-text` (`Mode G`) alters every cosine similarity (`mean |Δsim|=0.1409`) and prunes 6 negatives vs SciBERT's 4.
- **Verified Accounting Gaps:**
  1. `total_candidate_pairs` reports surviving *labeled* pairs (`26`, `24`, `14`) rather than the full ontology candidate pool (`21 * 8 = 168` pairs).
  2. When `sample_sz=5` (`DS`, `H`), `Candidate Recall@8` reports `5/5 = 1.000` against the sampled subset instead of `5/10 = 0.500` against the complete reference alignment set.
  3. On a 21-target mini dataset, `top_k=8` is relatively permissive (`86.7%` of labeled pairs survive in `B75`); realistic filtering pressure requires `top_k=3` or `5` (or full OAEI scale).

---

## 8. Scientific Reproducibility Assessment (Audit F)

| Dimension | Status vs Paper (`full.pdf`) | Verified Differences |
| :--- | :--- | :--- |
| **Methodological / Code-Level** | **Partial** | Core `merge_graphs`, `compute_combined_embeddings`, `VectorStore`, `online_refine`, `offline_refine`, `calculate_metrics` preserved. However: (a) `compute_node_ranks` is top-down vs paper's bottom-up; (b) refinement does not feed back into final alignment predictions; (c) `_build_demos()` leaks ground truth from scored test pairs. |
| **Datasets** | **Not Reproduced** | All 6 OAEI tracks missing; local runs used synthetic `deterministic_bio_mini` (30 pairs, 21 nodes/side) with reduced Node2Vec (`walk_length=20, num_walks=40` vs paper `30, 200`). |
| **Models & Prompts** | **Adapted (`<=4B`)** | Replaced 70B cloud APIs with local `qwen2.5:3b` (3.09B) & `deepseek-r1:1.5b` (1.78B); `temperature=0.0` (paper `0.3`); strict JSON schema (paper XML tags). |
| **Evaluation & Experimental Reproduction** | **Not Reproduced** | Paper's Table 3–7 numerical metrics cannot be reproduced without OAEI datasets. Local `deterministic_bio_mini` results are valid solely as adapted local-model engineering & diagnostic observations. |

---

## 9. Identified Defects Ranked by Severity

| ID | Severity | Defect Summary | Location |
| :--- | :---: | :--- | :--- |
| **C1** | **Critical** | Ground-truth test-label leakage & dynamic threshold-coupled feedback loop in `_build_demos()` | `1_Source/application/local_pipeline.py` |
| **C2** | **Critical** | In-sample confidence threshold tuning (`7.5` chosen after inspecting `B85` on the same 30 pairs) | `1_Source/experiments/configs/deterministic_bio_mini/` |
| **H1** | **High** | Online/offline refinement is side-effect-only and never alters predictions, causing `Mode D == B` and `Mode E == C` | `1_Source/application/local_pipeline.py` (inherited from `src/kroma/pipeline.py`) |
| **H2** | **High** | Non-comparable 10-pair subsampling (`sample_sz=5`) and subsampled `Candidate Recall@K` / `F1` denominator (`DS`, `H`) | `1_Source/experiments/configs/.../mode_H_debate_2A_2R.yaml`, `mode_B_local_kroma_deepseek_1_5b.yaml`, `evaluator.py` |
| **H3** | **High** | `average_inference_latency_ms` averages `0.0 ms` pruned rows and sums multi-round debate latency as a single value | `1_Source/evaluation/evaluator.py`, `1_Source/agents/matcher.py` |
| **M1** | **Medium** | `majority_vote` breaks 2–2 ties in Mode H silently by dict insertion order (always favoring Agent 0 `qwen2.5:3b`) | `src/kroma/agents/utils.py`, `1_Source/agents/matcher.py` |
| **M2** | **Medium** | `total_candidate_pairs` counts surviving labeled pairs rather than full generated candidate pool; `top_k=8/21` is permissive | `1_Source/application/local_pipeline.py`, `1_Source/evaluation/evaluator.py` |
| **M3** | **Medium** | Schema drift in `B85` (lacks `raw_prediction`, `raw_f1`) and `VectorStore` pool not excluding evaluation concepts | `4_Build/metrics/`, `1_Source/application/local_pipeline.py` |
| **M4** | **Medium** | Cross-model confidence non-comparability (`deepseek-r1:1.5b` emitted `90` on 0–100 scale; `qwen2.5:3b` uses coarse `{3,5,7,8}`) | `1_Source/adapters/ollama/parser.py`, `1_Source/agents/prompts.py` |
| **L1** | **Low** | Symmetric gating routes confident `NO` (`3.0–7.0`) to `uncertain` / `expert_reviews.csv` | `1_Source/agents/matcher.py` |
| **L2** | **Low** | `compute_node_ranks` computes top-down depth rather than paper's bottom-up rank (upstream discrepancy) | `src/kroma/algorithms/utils.py` |
| **L3** | **Low** | Mini configs reduce Node2Vec `walk_length`/`num_walks` (`20/40` vs `30/200`) | `1_Source/experiments/configs/deterministic_bio_mini/` |

---

## 10. Recommended Corrective Actions

1. **Eliminate Test-Label Leakage (C1):** Replace `_build_demos()` with a fixed, disjoint static demonstration set (or held-out dev-split examples) so every mode and threshold receives identical, leak-free demonstrations.
2. **Enforce Out-of-Sample Calibration (C2):** Split datasets into calibration and test folds (or stratified CV), tune thresholds solely on the calibration fold, and report threshold-free **PR-AUC / ROC-AUC / ECE / Brier**.
3. **Wire Refinement into Predictions (H1):** Use `equiv_classes` and `offline_refine` / `online_refine` consistency checks to promote/prune or flag contradictory candidate alignments during inference/post-processing so Mode D/E genuinely test refinement impact.
4. **Standardize Evaluation Set & Reference Denominator (H2, M2):** Evaluate all models/modes (`B`–`H`, `deepseek-r1:1.5b`, `debate`) on the identical full test split (`sample_sz=1000`), always compute `Recall` and `Candidate Recall@K` against the full reference positive set, and log both `full_candidate_pool_size` and `evaluated_labeled_pairs`.
5. **Fix Latency & Debate Tie-Breaking (H3, M1):** Report `average_llm_call_latency_ms` over actual LLM calls (`api_calls > 0`) separately from `per_pair_latency_ms`; resolve `majority_vote` ties explicitly (e.g., higher confidence sum or `uncertain` tie state) rather than insertion order.
6. **Add Asymmetric Uncertainty Band & Scale Clarification (M4, L1):** Clarify integer `0–10` scale in prompts and evaluate asymmetric acceptance (`YES >= tau_pos`, `NO >= tau_neg`, else `uncertain`).

---

## 11. Proposed Phase 8 Execution Plan (Do Not Execute Until Approved)

1. **P0 — Pipeline & Evaluation Integrity Fixes:**
   - Remove `_build_demos()` test-label leakage (fixed disjoint dev demonstrations).
   - Wire `online_refine` / `offline_refine` equivalence classes into alignment output / conflict filtering.
   - Fix `average_inference_latency_ms` (LLM-only & per-call), full-reference denominators, `total_candidate_pool_size`, and explicit debate tie-breaking.
2. **P1 — Calibration & Benchmark Split Design:**
   - Create a clean calibration/test split (or acquire >=1 OAEI track if available) and add PR-AUC, ROC-AUC, ECE, and `top_k` sweep (`k=3, 5, 8`).
3. **P2 — Controlled Re-Execution (Requires User Approval):**
   - Re-run Modes `B`–`H` uniformly across identical splits (`qwen2.5:3b`, `deepseek-r1:1.5b`, and `llama3.2:3b` if pulled) with consistent schema (`raw_prediction`, `raw_f1`, `confidence_threshold`).
4. **P3 — Regression Tests:**
   - Add unit tests asserting zero test-label demo leakage, refinement impact on synthetic rank-consistent graphs, LLM-only latency calculation, full-reference recall denominator, and explicit debate tie handling.
