# Experimental Results and Limitations (`v6.0.0` vs. Preserved `v5.0.0`)

## 1. Partition Overview (`v6.0.0` & Locked Unseen Real-World Holdout)

| Partition | Samples | Repositories | BUG (`1`) | CLEAN (`0`) | Usage |
| --- | ---: | ---: | ---: | ---: | --- |
| `v6.0.0` `dev` | `3,393` | `264` | `1,158` (`34.13%`) | `2,235` (`65.87%`) | 5-fold grouped CV, calibration, threshold & rule selection |
| `v6.0.0` `independent_test` | `1,028` | `75` | `351` (`34.14%`) | `677` (`65.86%`) | Internal repository-separated test |
| `v6.0.0` `hard_negative_test` | `286` | `12` | `0` (`0.00%`) | `286` (`100.00%`) | Disjoint clean production methods |
| `real_world_eval_v6.0.0` | `1,067` | `25` | `347` (`32.52%`) | `720` (`67.48%`) | Locked unseen 25-repo evaluation (run ONCE) |

## 2. Controlled `v6` Experiments (Validation OOF Only, `3,393` methods)

| Experiment | Algorithm | Calibration | Thr | OOF Prec | OOF Acc | OOF Rec | OOF F1 | OOF ROC-AUC | OOF PR-AUC | Brier |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `V6_E0_Baseline_RF_v5feats` (`I`) | RF | `none` | `0.400` | `0.3976` | `0.5517` | `0.6088` | `0.4811` | `0.5907` | `0.4058` | `0.2216` |
| **`V6_E1_RF_plus_DefectPatterns` (`J`)** | **RF** | **`none`** | **`0.415`** | **`0.4027`** | **`0.5735`** | **`0.5164`** | **`0.4525`** | **`0.5847`** | **`0.4003`** | **`0.2220`** |
| `V6_E2_RF_plus_AstPatterns` (`K`) | RF | `none` | `0.395` | `0.4000` | `0.5523` | `0.6235` | `0.4873` | `0.5944` | `0.4106` | `0.2210` |
| `V6_E3_RF_NoLexical_AntiShortcut` (`L`) | RF | `none` | `0.410` | `0.4082` | `0.5659` | `0.6045` | `0.4873` | `0.6012` | `0.4163` | `0.2211` |
| `V6_E4_RF_Cal_sigmoid` (`L`) | RF | `sigmoid` | `0.345` | `0.2645` | `0.4556` | `0.3342` | `0.2953` | `0.3937` | `0.2756` | `0.2487` |
| `V6_E4_RF_Cal_isotonic` (`L`) | RF | `isotonic` | `0.340` | `0.3495` | `0.3681` | `0.9888` | `0.5165` | `0.5234` | `0.3545` | `0.2242` |
| `V6_E5_ExtraTreesClassifier_none` (`L`) | ET | `none` | `0.425` | `0.4080` | `0.5591` | `0.6468` | `0.5003` | **`0.6090`** | **`0.4221`** | `0.2231` |
| `V6_E5_HistGradientBoosting_none` (`L`) | HGB | `none` | `0.425` | `0.3931` | `0.5441` | `0.6174` | `0.4803` | `0.5864` | `0.3999` | `0.2369` |
| `V6_E5_LogisticRegression_none` (`L`) | LR | `none` | `0.470` | `0.4051` | `0.5541` | `0.6546` | `0.5005` | `0.6008` | `0.4165` | `0.2425` |
| `V6_E6_Hybrid_RandomForest` (`L`) | RF+Rules | `none` | `0.410` | `0.4082` | `0.5659` | `0.6045` | `0.4873` | `0.6012` | `0.4163` | `0.2211` |

- **Hybrid Rule Validation (`3_TestResults/v6/hybrid_rule_validation.json`):** `0` of the `7` deterministic Roslyn rules met the `>= 0.80` validation precision threshold on `dev` (highest was `CS_LOCAL_RESOURCE_LEAK` at `65.79%`, `25/38`; `CS_UNCHECKED_AS_LOCAL_DEREF` `47.22%`, `34/72`; `CS_DEREF_BEFORE_NULL_CHECK` `45.10%`, `23/51`). Therefore, no deterministic override was promoted.
- **Selected Champion:** `v6_ra_J_20261205_194031` (`V6_E1_RF_plus_DefectPatterns`, `decision_threshold = 0.415`, `100%` binary coverage).

## 3. `v5.0.0` vs. `v6.0.0` Internal Independent Test Comparison

| Metric | `v5.0.0` (`rf_I_v5`, `1,132` samples) | `v6.0.0` (`v6_ra_J`, `1,028` samples) |
| --- | ---: | ---: |
| Prediction Coverage | `51.15%` selective (`48.85%` `UNCERTAIN`) / `100%` at center | **`100.0%` binary** (`0` `UNCERTAIN`) |
| Accuracy | `54.33%` | **`59.53%`** |
| Specificity / FPR | `42.39%` / `57.61%` | **`60.86%` / `39.14%`** |
| ROC-AUC | `0.5848` | **`0.6183`** |
| `inferredbugs_post_fix` FPR | `77.92%` (`247/317`) | **`60.32%`** (`38/63`) |

## 4. Locked Unseen Real-World Evaluation (`real_world_eval_v6.0.0`, `1,067` methods, `25` repos)

Evaluated **once only** with `100%` coverage on every valid method (`347` `BUG`, `720` `CLEAN`):

| Metric | Measured Value | 95% Bootstrap CI | Target (`>= 75%`) |
| --- | ---: | --- | --- |
| **Precision (`BUG`)** | **`37.55%`** | `[32.92%, 42.11%]` | **Not Met** |
| **Accuracy** | **`56.23%`** | `[53.23%, 59.14%]` | **Not Met** |
| Recall (`BUG`) | `52.16%` (`181/347`) | `[46.72%, 57.27%]` | — |
| F1-Score (`BUG`) | `43.67%` | `[39.11%, 47.81%]` | — |
| Specificity (`CLEAN`) | `58.19%` (`419/720`) | — | — |
| False-Positive Rate | `41.81%` (`301/720`) | `[38.33%, 45.53%]` | — |
| ROC-AUC / PR-AUC | `0.5763` / `0.3777` | `[0.5413, 0.6124]` / `[0.3399, 0.4292]` | — |
| Confusion Matrix | `TN=419, FP=301, FN=166, TP=181` | — | — |

### Per-Source & Per-Bug-Category Breakdown (`real_world_eval_v6.0.0`)

- **By Source:** `github_bugfix_commit` Recall `52.16%` (`181/347`); `github_post_fix` Spec `45.24%` (`FPR 54.76%`); `verified_hard_negative` Spec `61.80%` (`FPR 38.20%`); `verified_ordinary_clean` Spec `77.95%` (`FPR 22.05%`).
- **By Bug Category (Recall):** `RESOURCE_LEAK` `59.09%` (`13/22`), `BOUNDARY_OR_INDEX_ERROR` `57.14%` (`4/7`), `LOGIC_OR_CORRECTNESS_DEFECT` `54.55%` (`66/121`), `NULL_DEREFERENCE` `52.35%` (`89/170`), `EXCEPTION_HANDLING` `37.50%` (`6/16`), `CONCURRENCY_DEFECT` `27.27%` (`3/11`).

## 5. Why `>= 75%` Precision and Accuracy Were Not Achieved & Next Steps

1. **Near-Twin Pre-Fix vs. Post-Fix Overlap (`54.76%` FPR on `github_post_fix`):** Real bug-fix commits typically alter `1`–`6` lines inside a method while leaving `85%`–`95%` of tokens, AST node counts, and CFG edges unchanged, creating high feature overlap at `32.52%` positive base rate.
2. **Domain / API-Contract Bugs Lack Local Syntactic Signals:** Inspection of `real_world_eval_v6.0.0` false negatives (`CardActionAutomationPeer`, `HttpContextStreamReader`, `GetLanguageName`, `GenerateEmbeddingsAsync`, `ScriptObject.Add`) confirms many real defects depend on caller/callee invariants or specification contracts invisible in an isolated `.cs` method without full MSBuild/`.csproj` compilation.
3. **Prioritized Next Steps:**
   - Full MSBuild / `.csproj` solution loading (`MSBuildWorkspace`) for inter-procedural Roslyn call-graph and semantic type/nullability flow (`NullableContext`).
   - Pairwise / contrastive representation learning on AST/CFG paths or fine-tuned code encoders trained explicitly to distinguish pre-fix vs. post-fix token edits.
   - Narrowing scope to high-signal syntactic bug classes (e.g., local resource leaks & unchecked nullable casts) where `CS_LOCAL_RESOURCE_LEAK` already showed `65.79%` validation precision on `dev`, combined with dataflow path-sensitivity.
