# Experimental Results and Limitations (`v8.0.0`, with Preserved `v7.0.0`, `v6.0.0` & `v5.0.0`)

## 0. `v8.0.0` Controlled Experiments & Independent Evaluation (`3_TestResults/v8/`)

All `v8.0.0` model, feature, calibration, and threshold decisions were made strictly on `v8.0.0` `dev` (`594` methods, `136` repositories, `190` `BUG` / `404` `CLEAN`). Holdout splits (`independent_test`, `hard_negative_test`, `temporal_test`, and locked `frozen_eval_v8.0.0`) were each evaluated once after champion selection.

### `v8.0.0` Model & Representation Comparison (`dev` 5-Fold Repo-Grouped OOF, `n=594`)

| Experiment | Features | Algorithm | Cal. | Thr | OOF Prec | OOF Rec | OOF Spec | OOF ROC-AUC | OOF PR-AUC |
|---|---|---|---|---:|---:|---:|---:|---:|---:|
| `V8_E0_Baseline_v7_N` | `N` | `ExtraTreesClassifier` | none | `0.650` | `0.8261` | `0.2000` | `0.9802` | `0.7679` | `0.6553` |
| `V8_E1_AntiShortcut_P` | `P` | `ExtraTreesClassifier` | none | `0.675` | `0.8452` | `0.3737` | `0.9678` | `0.8242` | `0.7291` |
| `V8_E2_Full_Q` | `Q` | `ExtraTreesClassifier` | none | `0.645` | `0.8551` | `0.3105` | `0.9752` | `0.8050` | `0.7091` |
| **`V8_E3_Compact_R` / `V8_E7_ExtraTrees`** | **`R`** | **`ExtraTreesClassifier`** | **none** | **`0.695`** | **`0.8554`** | **`0.3737`** | **`0.9703`** | **`0.8243`** | **`0.7300`** |
| `V8_E4_LogisticRegression` | `R` | `LogisticRegression` | none | `0.865` | `0.8750` | `0.2211` | `0.9851` | `0.7945` | `0.6878` |
| `V8_E5_LinearSVC` | `R` | `LinearSVC` | sigmoid | `0.735` | `0.9189` | `0.1789` | `0.9926` | `0.7873` | `0.6779` |
| `V8_E6_RandomForest` | `R` | `RandomForestClassifier` | none | `0.750` | `0.8704` | `0.2474` | `0.9827` | `0.8193` | `0.7151` |
| `V8_E8_GradientBoosting` | `R` | `GradientBoostingClassifier` | none | `0.765` | `0.8085` | `0.4000` | `0.9554` | `0.8129` | `0.6961` |
| `V8_E9_HistGradientBoosting` | `R` | `HistGradientBoostingClassifier` | none | `0.955` | `0.8776` | `0.2263` | `0.9851` | `0.8212` | `0.7114` |
| `V8_E10_SoftVotingEnsemble` | `R` | `SoftVotingEnsemble` | none | `0.745` | `0.8462` | `0.3474` | `0.9703` | `0.8219` | `0.7223` |
| `V8_E11_Calibrated_ET_sigmoid` | `R` | `ExtraTreesClassifier` | sigmoid | `0.575` | `0.8533` | `0.3368` | `0.9728` | `0.8190` | `0.7189` |
| `V8_E11_Calibrated_ET_isotonic` | `R` | `ExtraTreesClassifier` | isotonic | `0.670` | `0.8594` | `0.2895` | `0.9777` | `0.8091` | `0.7022` |

### Champion `v8_ex_R_20261207_161830` Benchmark Results (`decision_threshold = 0.695`)

| Split / Benchmark | Samples (Repos) | Pred `BUG` | Precision (`95% CI`) | Recall | Acc | F1 | Spec | FPR | ROC-AUC | PR-AUC | CM `[[TN,FP],[FN,TP]]` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `dev` OOF | `594` (`136`) | `83` | `0.8554` `[0.7683, 0.9275]` | `0.3737` | `0.7795` | `0.5201` | `0.9703` | `0.0297` | `0.8243` | `0.7300` | `[[392, 12], [119, 71]]` |
| `independent_test` | `189` (`38`) | `29` | **`0.7586`** `[0.6000, 0.9167]` | `0.3607` | `0.7566` | `0.4889` | `0.9453` | `0.0547` | `0.7971` | `0.7001` | `[[121, 7], [39, 22]]` |
| `hard_negative_test` | `89` (`10`) | `0` | `—` | `—` | `1.0000` | `—` | **`1.0000`** | **`0.0000`** | `—` | `—` | `[[89, 0], [0, 0]]` |
| `temporal_test` | `77` (`21`) | `29` | **`0.8966`** `[0.7778, 1.0000]` | `0.5417` | `0.6753` | `0.6753` | `0.8966` | `0.1034` | `0.8294` | `0.8502` | `[[26, 3], [22, 26]]` |
| `frozen_eval_v8.0.0` | `157` (`23`) | `13` | `0.6154` `[0.3636, 0.8750]` | `0.1905` | `0.7516` | `0.2909` | `0.9565` | `0.0435` | `0.8325` | `0.6101` | `[[110, 5], [34, 8]]` |

### False-Positive & Error Analysis (`3_TestResults/v8/error_analysis_v8.json`)
- **`independent_test` (`7` FPs / `39` FNs):** `verified_hard_negative` FPR is `2.56%` (`1/39`), `verified_ordinary_clean` FPR is `4.76%` (`2/42`), `inferredbugs_post_fix` FPR is `4.55%` (`1/22`, down from `39.66%` in `v7`), and `github_post_fix` FPR is `12.00%` (`3/25`). Recall is strong on `RESOURCE_LEAK` (`77.78%`) and `EXCEPTION_HANDLING` (`66.67%`), but conservative on `NULL_DEREFERENCE` (`12.82%`).
- **`frozen_eval_v8.0.0` (`5` FPs / `34` FNs):** Even with `ROC-AUC = 0.8325` and `Specificity = 95.65%` (`4.35%` FPR), `0` InferSharp samples survived clean/leak filtering in `frozen_eval_v8`, leaving all `42` `BUG` methods from `github_bugfix_commit`. Because `NULL_DEREFERENCE` recall dropped to `9.38%` (`3/32`), total positive predictions shrank to `13` (`8` TP, `5` FP), yielding `8/13 = 61.54%` point precision (`4` of the `5` FPs are `github_post_fix` methods such as `DiagnosticListener.OnNext`, `PSConsoleReadLine.MoveToLine`, `SocketUtil.FullClose`, `PlaybackVideoTrackList.Media_ParsedChanged`; `1` is `verified_hard_negative` `MudAutocomplete.OpenMenuAsync`; `0` are `verified_ordinary_clean`).
- **Manual Academic Verification:** `38`-item pack (`13` predicted `BUG`, `25` sampled `CLEAN`) exported to `3_TestResults/v8/academic_manual_evaluation_pack.{csv,json}`; status is currently **`PENDING_MANUAL_REVIEW`**.

---

# Preserved Historical Reference: `v7.0.0`, `v6.0.0` & `v5.0.0`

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
