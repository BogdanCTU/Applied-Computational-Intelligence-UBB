# Advanced Model Error Analysis Report

> **Strict Anti-Leakage Discipline**: Findings on `v3_expanded/val` (`460` samples, `113` unseen repositories) are used to diagnose limitations and motivate Phase B–D feature and modeling experiments. Findings from the frozen `v3_expanded/test` (`464` samples, `142` repos) and `v2_audited/test` (`208` samples, `65` repos) predictions are **strictly descriptive** and were never used to tune thresholds or select models.

Machine-readable outputs and exported FP/FN CSVs reside under `4_Build/reports/error_analysis_v3_advanced/` (`val_v3_expanded/`, `test_v3_expanded_descriptive/`, and `test_v2_audited_descriptive/`).

---

## 1. Executive Summary of Findings

| Finding | Validation Evidence (`v3_expanded/val`, `n=460`) | Descriptive Frozen Test Evidence (`v3_expanded/test` & `v2_audited/test`) |
|---|---|---|
| **1. Paired Similarity Drives False Positives** | Pair probability correlation `0.54` (`ast_hgb`) to `0.92` (`codebert`); **`100%`** of FPs in `hybrid_lr` (`14/14`), `hybrid_ensemble` (`6/6`), `ast_rf` (`10/10`), and `unixcoder` (`14/14`) occur in `both_Bugged` pairs (Clean twin of a Bugged sample). | In `v3_expanded/test`, **`70.6%–85.7%`** of FPs come from `both_Bugged` pairs (`hybrid_lr`: `12/17`, `hybrid_ensemble`: `6/8`, `ast_rf`: `6/7`, `codebert`: `29/36`). Yet `hybrid_lr` ranks `P(bug) > P(clean)` on **`75.86%`** of pairs. |
| **2. Recall Collapse Outside Resource Leaks** | `ast_hgb` gets **`46.30%`** recall on `RESOURCE_LEAK` vs **`22.22%`** `NULL_DEREFERENCE`, **`11.54%`** `EXCEPTION_HANDLING`, **`8.33%`** `CONCURRENCY_DEFECT`. `hybrid_ensemble` drops to **`0.0%`** on the last three. | On `v3_expanded/test`, `ast_hgb` recall is **`31.11%`** on `RESOURCE_LEAK` vs **`14.10%`** `NULL_DEREFERENCE`, **`10.00%`** `EXCEPTION_HANDLING`. High-threshold `ast_rf` hits `27.78%` vs **`3.85%–6.67%`**. |
| **3. Isolated Roslyn Feature Sparsity vs High Signal Value** | Roslyn null/disposable diagnostics fire on only **`66/460` (`14.35%`)** isolated snippets. When active, `ast_hgb` hits **`94.12%` prec / `44.44%` rec** (vs `75.47%` / `20.62%` when absent). | On `v3_expanded/test` (`76/464` active), `ast_hgb` rises from `65.52% / 19.90%` to **`75.00% / 29.27%`**; on `v2_audited/test` (`31/208`), `hybrid_lr` hits **`69.23%` prec / `52.94%` rec** (vs `28.74%`). |
| **4. Length, Complexity & Class-Level Dilution** | Error rates rise with char length (`1800+`: `44.32%–47.73%` vs `300-799`: `37.32%–42.25%`) and complexity (`11+`: `46.15%–50.00%`). `ast_hgb` `Class` recall is **`14.71%`** vs `Method` **`26.02%`**. | Descriptive test FPs are longer than TPs (`ast_hgb`: `1,133` vs `753` chars; `hybrid_ensemble`: `1,452` vs `814` chars). `ast_hgb` `Class` recall is **`9.09%`** vs `Method` **`24.47%`**. |
| **5. Repository Concentration in Single Validation Split** | Top-10 validation repos account for **`42.02%–43.41%`** of all errors (led by `ppy/osu` with `37–40` FN errors). | Top-10 test repos account for `24.14%–25.73%` of errors on `v3_expanded` and `35.56%–36.05%` on `v2_audited` (`Riz.XFramework`, `R2API`, `OSS.Core`). |

---

## 2. Validation Error Breakdown (`v3_expanded/val`, `n=460`, `113` Repos)

*Generated from saved model weights using each model's frozen validation threshold:*

| Model | Thresh | Prec | Rec | TP | FP | FN | TN | Pair Prob Corr | `both_Bugged` / `only_Bugged` / `only_Clean` | `P(bug) > P(clean)` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| `ast_hgb__v3_expanded__v3_base` | `0.7097` | `0.8000` | `0.2435` | `56` | `14` | `174` | `216` | `0.5378` | `12 / 44 / 2` | `62.61%` |
| `hybrid_lr__v3_expanded__v3_combined` | `0.7885` | `0.7358` | `0.1696` | `39` | `14` | `191` | `216` | `0.7900` | `14 / 25 / 0` | `78.26%` |
| `hybrid_ensemble__v3_expanded__v3_combined` | `0.7300` | `0.8125` | `0.1130` | `26` | `6` | `204` | `224` | `0.7319` | `6 / 20 / 0` | `79.13%` |
| `ast_rf__v3_expanded__v3_combined` | `0.6150` | `0.7059` | `0.1043` | `24` | `10` | `206` | `220` | `0.7608` | `10 / 14 / 0` | `70.87%` |
| `unixcoder__v3_expanded__v3_transformers` | `0.6648` | `0.7021` | `0.1435` | `33` | `14` | `197` | `216` | `0.6958` | `14 / 19 / 0` | `73.48%` |
| `codebert__v3_expanded__v3_transformers` | `0.6024` | `0.5897` | `0.2000` | `46` | `32` | `184` | `198` | `0.9208` | `29 / 17 / 3` | `53.91%` |

### Key Breakdowns on Validation (`ast_hgb__v3_expanded__v3_base` vs `hybrid_lr__v3_expanded__v3_combined`)

- **By Dataset Source**:
  - `ast_hgb`: `inferredbugs` (`n=156`) `Prec=0.8000, Rec=0.4103`; `commitpack` (`n=296`) `Prec=0.8214, Rec=0.1554`; `crossvul` (`n=6`) `Prec=0.5000, Rec=0.3333`.
  - `hybrid_lr`: `inferredbugs` `Prec=0.7429, Rec=0.3333`; `commitpack` `Prec=0.7059, Rec=0.0811`.
  - `hybrid_ensemble`: `commitpack` precision is `1.0000`, but recall is only **`1.35%`** (`2/148`), meaning high precision is achieved largely on `inferredbugs` (`23/78` rec).
- **By Sample Type**:
  - `ast_hgb`: `Method` (`n=392`, `Prec=0.8095, Rec=0.2602`) outperforms `Class` (`n=68`, `Prec=0.7143, Rec=0.1471`).
  - `hybrid_lr`: `Class` (`n=68`, `Prec=0.7500, Rec=0.1765`) matches `Method` (`Prec=0.7333, Rec=0.1684`) because lexical + AST sequence n-grams capture class-wide patterns better than tree summaries alone.
- **By Bug Category (Actual Bugged Recall)**:
  - `ast_hgb`: `RESOURCE_LEAK` (`54`) = **`46.30%`**, `NULL_DEREFERENCE` (`90`) = **`22.22%`**, `UNINITIALIZED_VALUE` (`10`) = **`20.00%`**, `BOUNDARY_CHECK` (`7`) = **`14.29%`**, `EXCEPTION_HANDLING` (`52`) = **`11.54%`**, `CONCURRENCY_DEFECT` (`12`) = **`8.33%`**.
  - `hybrid_lr`: `RESOURCE_LEAK` = **`42.59%`**, `CONCURRENCY_DEFECT` = `16.67%`, `BOUNDARY_CHECK` = `14.29%`, `NULL_DEREFERENCE` = `7.78%`, `EXCEPTION_HANDLING` = `7.69%`.
- **By Syntax Complexity & Length**:
  - Error rate increases with complexity in `ast_hgb` (`CC 1-2`: `38.83%`, `3-5`: `40.70%`, `6-10`: `44.59%`, `11+`: `46.15%`).
  - Minor syntax-error snippets (`2` in val) have `50.00%` error rate vs `40.83%` for valid syntax.
- **By Semantic & Enclosing-File Context Availability**:
  - When `roslyn_semantic_signal_present == True` (`66/460`): `ast_hgb` reaches `Prec=0.9412, Rec=0.4444`; `hybrid_lr` reaches `Prec=0.8125, Rec=0.3611`; `hybrid_ensemble` reaches `Prec=0.9167, Rec=0.3056`.
  - `has_local_file_context == True` covers `162/460` (`35.22%`) of `v3_expanded/val` (all `inferredbugs` and `crossvul` samples have matching local files in `2_Dataset/raw/`).

---

## 3. Descriptive Frozen Test Error Analysis (Non-Tuning Diagnostic Only)

### 3.1 `v3_expanded/test` (`464` Samples, `142` Unseen Repos)

| Model | Prec | Rec | TP | FP | FN | TN | Pair Corr | `both_Bugged` / `only_Bugged` / `only_Clean` | `P(bug) > P(clean)` |
|---|---:|---:|---:|---:|---:|---:|---:|---|---:|
| `ast_hgb__v3_expanded__v3_base` | `0.6757` | `0.2155` | `50` | `24` | `182` | `208` | `0.4815` | `17 / 33 / 7` | `58.62%` |
| `hybrid_lr__v3_expanded__v3_combined` | `0.7302` | `0.1983` | `46` | `17` | `186` | `215` | `0.6531` | `12 / 34 / 5` | `75.86%` |
| `hybrid_ensemble__v3_expanded__v3_combined` | `0.8095` | `0.1466` | `34` | `8` | `198` | `224` | `0.6076` | `6 / 28 / 2` | `73.71%` |
| `ast_rf__v3_expanded__v3_combined` | `0.8205` | `0.1379` | `32` | `7` | `200` | `225` | `0.5833` | `6 / 26 / 1` | `67.24%` |
| `unixcoder__v3_expanded__v3_transformers` | `0.7455` | `0.1767` | `41` | `14` | `191` | `218` | `0.4864` | `12 / 29 / 2` | `68.97%` |
| `codebert__v3_expanded__v3_transformers` | `0.6000` | `0.2328` | `54` | `36` | `178` | `196` | `0.8023` | `29 / 25 / 7` | `52.16%` |

### 3.2 `v2_audited/test` (`208` Samples, `65` Unseen Repos)

| Model | Prec | Rec | TP | FP | FN | TN | Pair Corr | `both_Bugged` / `only_Bugged` / `only_Clean` | `P(bug) > P(clean)` |
|---|---:|---:|---:|---:|---:|---:|---:|---|---:|
| `ast_rf__v2_audited__v2_audited` | `0.6458` | `0.2981` | `31` | `17` | `73` | `87` | `0.3506` | `12 / 19 / 5` | `54.81%` |
| `hybrid_lr__v2_audited__v2_audited` | `0.6800` | `0.3269` | `34` | `16` | `70` | `88` | `0.5135` | `14 / 20 / 2` | `74.04%` |
| `hybrid_ensemble__v2_audited__v2_audited` | `0.6545` | `0.3462` | `36` | `19` | `68` | `85` | `0.4503` | `16 / 20 / 3` | `64.42%` |
| `codebert__v2_audited__v2_audited` | `0.6522` | `0.1442` | `15` | `8` | `89` | `96` | `0.6934` | `5 / 10 / 3` | `47.12%` |

---

## 4. Six Recurring Failure Patterns & Actionable Hypotheses

1. **Failure Pattern 1 — Background Lexical & Structural Entanglement (`both_Bugged` FPs)**:
   Because paired Bugged/Clean examples differ by only `1–8` lines inside a `15–60`-line method, models trained on raw snippet TF-IDF or unnormalized structural counts give strongly correlated probabilities (`r = 0.65–0.92`) to Clean and Bugged versions. Even when a model correctly scores `P(bug) > P(clean)` (`74%–79%`), any background-heavy method clears the high threshold twice (`TP + FP`).
2. **Failure Pattern 2 — Isolated Roslyn Compilation Blindness (`~85%` Zero Diagnostics)**:
   In isolated snippet mode, Roslyn lacks enclosing class fields, base types, helper declarations, and assembly references (`CS0246` / `CS0103`), leaving `roslyn_diag_null_total`, `cs0165`, and `cs4014` at zero on `>95%` of validation snippets and `roslyn_idisposable_creations` at `0` on `89.3%`.
3. **Failure Pattern 3 — Missing Callee / Ownership Context**:
   `ast_hgb` and `ast_rf` flag Clean methods returning or passing `IDisposable` values to helper methods when ownership transfers outside the snippet (`mean FP strict_unmanaged_disposable_ratio = 0.16–0.49` vs `0.0` true leak on callee disposal), while missing `Bugged` calls to custom factories whose return type implements `IDisposable`.
4. **Failure Pattern 4 — Single-Validation-Split Variance**:
   A single `49`-repo (`v2_audited`) or `113`-repo (`v3_expanded`) validation split has high threshold variance (`42%–43%` of errors in top 10 repos like `ppy/osu`), causing aggressive validation thresholds (`0.71–0.79`) to overfit validation precision and underperform on test recall/precision.
5. **Failure Pattern 5 — Non-Resource Defect Blindness**:
   `NULL_DEREFERENCE` (`78` test), `EXCEPTION_HANDLING` (`30` test), `CONCURRENCY_DEFECT`, and `BOUNDARY_CHECK` suffer `0%–17%` recall at `>= 0.70` thresholds because subtle semantic defects require type/field nullability context and balanced precision-recall operating points rather than extreme top-10% thresholds.
6. **Failure Pattern 6 — Uncalibrated / High-Threshold Recall Starvation**:
   Optimizing strictly for `P >= 0.80` on validation forces thresholds up to `0.71–0.79`, rejecting `75%–86%` of genuine defects. Exploring multi-point validation operating points (`P >= 0.70`, `F0.5`, `F1`) alongside 5-fold repository-grouped CV inside `train` can recover substantial recall while quantifying the true precision-recall frontier.

*Generated from `run_advanced_error_analysis` outputs in `4_Build/reports/error_analysis_v3_advanced/`.*
