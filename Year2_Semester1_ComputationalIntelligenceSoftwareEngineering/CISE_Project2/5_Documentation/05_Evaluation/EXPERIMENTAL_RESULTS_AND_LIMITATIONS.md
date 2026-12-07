# Experimental Results and Limitations (`v7.0.0` vs. Preserved `v6.0.0` & `v5.0.0`)

## 1. `v7.0.0` Partition Overview (`1_Database/Datasets/v7/`)

| Partition | Samples | Repositories | BUG (`1`) | CLEAN (`0`) | Usage |
| --- | ---: | ---: | ---: | ---: | --- |
| `v7.0.0` `dev` | `3,385` | `242` | `1,399` (`41.33%`) | `1,986` (`58.67%`) | 5-fold grouped CV, calibration, specialist/threshold/rule selection |
| `v7.0.0` `independent_test` | `892` | `69` | `393` (`44.06%`) | `499` (`55.94%`) | Internal repository-separated test |
| `v7.0.0` `hard_negative_test` | `263` | `12` | `0` (`0.00%`) | `263` (`100.00%`) | Disjoint clean production methods |
| `real_world_eval_v7.0.0` | `520` | `16` active (of `25` frozen) | `238` (`45.77%`) | `282` (`54.23%`) | Unseen MSBuild-capable evaluation (single-pass) |

## 2. Controlled `v7` Experiments (Validation `dev` OOF, `3,385` methods)

| Experiment | Features | Algorithm | OOF Prec | OOF Acc | OOF Rec | OOF F1 | OOF ROC-AUC | OOF PR-AUC |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `V7_E0_Baseline_RF_v6_J` | `J` | RF | `0.4361` | `0.5226` | `0.5289` | `0.4780` | `0.5418` | `0.4585` |
| `V7_E1_RF_Semantic_M` | `M` | RF | `0.4324` | `0.5199` | `0.5168` | `0.4709` | `0.5404` | `0.4537` |
| `V7_E2_RF_Full_N` | `N` | RF | `0.4447` | `0.5312` | `0.5404` | `0.4879` | `0.5514` | `0.4624` |
| `V7_E3_RF_AntiShortcut_O` | `O` | RF | `0.4380` | `0.5220` | `0.5525` | `0.4886` | `0.5375` | `0.4487` |
| `V7_E4_ExtraTrees` | `N` | ET | `0.4389` | `0.5256` | `0.5318` | `0.4809` | `0.5471` | `0.4643` |
| `V7_E5_HistGradientBoosting` | `N` | HGB | `0.4540` | `0.5448` | `0.5011` | `0.4764` | `0.5491` | `0.4584` |
| `V7_E6_LogisticRegression` | `N` | LR | `0.4542` | `0.5383` | `0.5811` | `0.5099` | `0.5652` | `0.4719` |
| `V7_E7_SoftVotingEnsemble` | `N` | Voting | `0.4443` | `0.5329` | `0.5189` | `0.4787` | `0.5554` | `0.4697` |
| `V7_E8_DefectSpecific_Stacked` | `N` | LR+Specialists | `0.4517` | `0.5362` | `0.5711` | `0.5044` | `0.5617` | `0.4722` |
| `V7_E9_Hybrid_StrictValidatedRules` | `N` | LR (0 rules) | `0.4542` | `0.5383` | `0.5811` | `0.5099` | `0.5652` | `0.4719` |
| **`V7_E10_Hybrid_SoundZeroFP_And_ValidatedRules`** | **`N`** | **LR + `CS_DEREF_IN_NULL_BRANCH`** | **`0.4545`** | **`0.5386`** | **`0.5818`** | **`0.5103`** | **`0.5657`** | **`0.4726`** |

- **Selected Champion:** `v7_lo_N_20261207_124708` (`V7_E10`, `decision_threshold = 0.48`, `calibration_method = "isotonic"`).
- **Hybrid Rules (`3_TestResults/v7/hybrid_rule_validation_v7.json`):** `0` rules met `>= 0.80` dev precision at `>= 5` fires (`CS_LOCAL_RESOURCE_LEAK` `65.22%`, `CS_NULLABLE_FLOW_DEREF` `47.27%`); `CS_DEREF_IN_NULL_BRANCH` promoted via `sound_zero_fp`.

## 3. Cross-Version Test Comparison (`independent_test` & `real_world_eval`)

| Benchmark | `v5.0.0` (Preserved) | `v6.0.0` (Preserved) | `v7.0.0` (Current) |
| --- | ---: | ---: | ---: |
| `independent_test` `inferredbugs_post_fix` FPR | `77.92%` (`247/317`) | `60.32%` (`38/63`) | **`39.66%` (`23/58`)** |
| `independent_test` Overall Acc / Prec / ROC-AUC | `54.33%` / `50.28%` / `0.5848` | `59.53%` / `43.01%` / `0.6183` | `51.23%` / `45.85%` / `0.5429` |
| `real_world_eval` Precision (`>= 75%` target) | — | `37.55%` (`v6` 25 repos) | **`48.53%`** (`v7` 16 active repos) |
| `real_world_eval` Accuracy (`>= 75%` target) | — | `56.23%` (`v6` 25 repos) | **`52.69%`** (`v7` 16 active repos) |
| `real_world_eval` Recall (`>= 50%` min) / Coverage | — | `52.16%` / `100%` | **`55.46%` / `100%`** |

## 4. Frozen Unseen `real_world_eval_v7.0.0` Results (`520` methods, `16` active repos)

- **Precision (`BUG`):** **`48.53%`** (`0.4853`, 95% CI `[0.4247, 0.5455]`) — target `>= 75%` **NOT MET**
- **Accuracy:** **`52.69%`** (`0.5269`, 95% CI `[0.4827, 0.5731]`) — target `>= 75%` **NOT MET**
- **Recall (`BUG`):** **`55.46%`** (`132/238`, 95% CI `[0.4937, 0.6203]`) — `>= 50%` **MET**
- **Coverage:** **`100.00%`** (`520/520`, `0` `UNCERTAIN`) — **MET**
- **F1 / Specificity / FPR / ROC-AUC / PR-AUC:** `51.76%` / `50.35%` / `49.65%` / `0.5370` / `0.4946`; `Brier 0.2601`, `ECE 0.0889`, CM `[[142, 140], [106, 132]]`.
- **By Source:** `github_bugfix_commit` Recall `55.46%`, `github_post_fix` Spec `46.64%` (`FPR 53.36%`), `verified_hard_negative` Spec `71.43%`, `verified_ordinary_clean` Spec `69.57%`.
- **By Defect Category (Recall):** `ASYNC_CONCURRENCY_DEFECT` `77.78%` (`14/18`), `NULL_DEREFERENCE` `68.49%` (`50/73`), `BOUNDARY_OR_INDEX_ERROR` `60.00%` (`12/20`), `EXCEPTION_HANDLING` `50.00%` (`20/40`), `LOGIC_OR_CORRECTNESS_DEFECT` `42.11%` (`32/76`), `RESOURCE_LEAK` `36.36%` (`4/11`).
- **MSBuild Solution Benchmark (`msbuild_semantic_benchmark_v7.json`):** `5/6` targets loaded via `MSBuildWorkspace` (`1` XML fallback), `6/6` executed `.NET 9.0` `NetAnalyzers`.

## 5. Why `>= 75%` Precision and Accuracy Were Not Achieved

1. **Near-Twin GitHub Post-Fix Pairs (`53.36%` FPR):** One-line domain or library API-contract fixes leave almost all lexical, AST, CFG, and `sem_*` aggregate counts identical between pre-fix and post-fix methods.
2. **Method-Body Extraction Context Limits:** Dataset methods extracted from commit history lack surrounding full `.sln` MSBuild context (compared to multi-project solution mode at inference time), muting `SemanticModel` nullable/cross-project signals during supervised training.
3. **Evaluation Cohort Yield:** `9` of the `25` frozen unseen `v7` repos (mostly Windows UI/small repos) yielded `0` strict bug-fix pairs after excluding UI/cosmetic/unspecific diffs.

<details>
<summary>Preserved v6.0.0 Reference Tables (1,067 unseen real_world_eval_v6.0.0 methods)</summary>

- `v6_ra_J_20261205_194031` (`RandomForestClassifier`, `decision_threshold = 0.415`): `real_world_eval_v6.0.0` (`25` repos, `1,067` methods) achieved Precision `37.55%`, Accuracy `56.23%`, Recall `52.16%`, F1 `43.67%`, Specificity `58.19%`, ROC-AUC `0.5763`, PR-AUC `0.3777`, CM `[[419, 301], [166, 181]]`.

</details>
