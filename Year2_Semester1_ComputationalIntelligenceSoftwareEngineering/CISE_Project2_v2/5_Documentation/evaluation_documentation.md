# Evaluation Documentation

## 1. Two Transparent Evaluation Records

Because the original generated splits and model binaries were absent when resuming this workspace on 2026-12-26, we:

1. **Preserved the Dec 10 reference reports untouched** (`4_Build/reports/dec10_reference_evaluation_report.{json,md}`, `dec10_reference_dataset_metadata.json`).
2. **Rebuilt the canonical dataset and retrained 8 models** (including the new `localized_block_mil`) via the documented CLI pipeline (`4_Build/reports/evaluation_report.{json,md}`, `localized_experiment_report.json`).

Both runs are reported honestly below. **Neither run achieved the 80% accuracy target.**

> **Important Non-Comparability Note:** The preserved Dec 10 evaluation (`12,944` samples, `test = 1,940`, including `crossvul=56`, `github=4`, and `712` legacy benchmark exclusions) and the Dec 26 rebuilt evaluation (`13,042` samples, `test = 1,954`, `commitpack` + `inferredbugs`) use **different datasets and test splits**. Do **not** treat them as directly comparable head-to-head experiments.

---

## 2. Dataset Composition & Split Separation

| Property | Rebuilt Workspace (2026-12-26) | Dec 10 Preserved Reference |
|---|---|---|
| **Total verified samples** | `13,042` (`6,521` Clean / `6,521` Bugged) | `12,944` (`6,472` Clean / `6,472` Bugged) |
| **Methods / Classes** | `9,708` / `3,334` | `9,648` / `3,296` |
| **Unique repositories (families)** | `2,477` (`2,436` families) | `2,578` (`2,540` families) |
| **Sources** | `commitpack=11,996`, `inferredbugs=1,046` *(CrossVul HTTP 503)* | `commitpack=11,998`, `inferredbugs=886`, `crossvul=56`, `github=4` |
| **Train / Val / Test splits** | `9,128` / `1,960` / `1,954` | `9,060` / `1,944` / `1,940` |
| **Syntax-valid rate** | `99.51%` | `99.48%` |
| **Repository-family disjoint** | `True` (`cross_split_near_dups = 0`) | `True` (`cross_split_near_dups = 0`) |
| **Confounder audit (all 5 checks)** | **Passed** (`ConfLen` HGB `0.5332`, `ConfComplexity` `0.5286`, `ConfSource` `0.5000`, `ConfSampleType` `0.5000`, `ConfCtxMeta` `0.5015`) | **Passed** (`ConfLen` HGB `0.5103`, `ConfComplexity` `0.5386`, `ConfSource` `0.5000`, `ConfSampleType` `0.5000`, `ConfCtxMeta` `0.5031`) |

### Why Repository-Family Separation Matters
If a fork or another commit from the same repository sits in both `train` and `test`, the model can memorize project style and variable names instead of learning real bug patterns. Splitting connected components by `repo_family`, commit/pair IDs, exact hashes, and SimHash near-duplicates forces every test sample to come from an **unseen repository family** (`408` unseen families in the rebuilt test set).

---

## 3. Evaluation Metrics Explained Simply

- **Accuracy**: Fraction of all test snippets classified correctly.
- **Balanced Accuracy**: Average of Clean recall and Bugged recall (equals Accuracy here because test classes are `50/50`).
- **Clean Recall / Bugged Recall**: Out of all truly Clean (or truly Bugged) snippets, how many the model caught.
- **Precision (Bugged)**: When the model warns `Bugged`, how often it is actually right.
- **Macro F1**: Equal-weight average of Clean F1 and Bugged F1.
- **ROC-AUC / PR-AUC**: Threshold-independent ranking scores (`0.50` = random guessing, `1.00` = perfect separation).
- **Wilson & Repo-Clustered 95% CIs**: Uncertainty ranges around accuracy. Cluster bootstrapping resamples whole repositories instead of individual snippets to avoid understating uncertainty.

---

## 4. Rebuilt Workspace Results (2026-12-26, `val = 1,960`, `test = 1,954`, `408` Unseen Repo Families)

All thresholds were selected strictly on `val` and frozen before running `test` **once**:

| Model | Train Time | Frozen Thresh | Val Acc (ROC) | Test Acc [Wilson 95% CI] | Cluster 95% CI | Clean Rec | Bugged Rec | Macro F1 | Test ROC-AUC | PR-AUC |
|---|---:|---:|---:|---|---|---:|---:|---:|---:|---:|
| **`hybrid_ensemble` (Default)** | `273.8 s` | `0.5099` | **`0.6383`** (`0.6902`) | `0.6198` `[0.5980, 0.6410]` | `[0.6005, 0.6388]` | `0.7247` | `0.5148` | `0.6155` | **`0.6759`** | **`0.6976`** |
| **`localized_block_mil`** | **`74.4 s`** | `0.5226` | `0.6378` (`0.6842`) | **`0.6264`** `[0.6047, 0.6476]` | `[0.6074, 0.6455]` | `0.7687` | `0.4841` | **`0.6187`** | `0.6756` | `0.6881` |
| `hybrid_lr` | `143.3 s` | `0.5471` | `0.6306` (`0.6692`) | `0.6203` `[0.5985, 0.6415]` | `[0.5993, 0.6402]` | `0.6991` | `0.5415` | `0.6179` | `0.6558` | `0.6578` |
| `ast_hgb` | `48.9 s` | `0.5130` | `0.6347` (`0.6784`) | `0.6157` `[0.5939, 0.6370]` | `[0.5977, 0.6338]` | `0.7503` | `0.4811` | `0.6086` | `0.6741` | `0.6851` |
| `ast_et` | `28.4 s` | `0.5038` | `0.6255` (`0.6712`) | `0.6105` `[0.5887, 0.6319]` | `[0.5927, 0.6291]` | `0.6970` | `0.5241` | `0.6076` | `0.6511` | `0.6732` |
| `baseline_svm` | `16.4 s` | `0.5292` | `0.6296` (`0.6586`) | `0.6075` `[0.5856, 0.6289]` | `[0.5893, 0.6257]` | `0.7318` | `0.4831` | `0.6013` | `0.6384` | `0.6464` |
| `ast_rf` | `29.6 s` | `0.4656` | `0.6352` (`0.6832`) | `0.6044` `[0.5825, 0.6259]` | `[0.5837, 0.6248]` | `0.6510` | **`0.5578`** | `0.6035` | `0.6675` | `0.6875` |
| `baseline_lr` | `14.2 s` | `0.5377` | `0.6199` (`0.6527`) | `0.5998` `[0.5779, 0.6213]` | `[0.5812, 0.6185]` | `0.6807` | `0.5189` | `0.5972` | `0.6336` | `0.6392` |
| `localized_block_mil` *(Pure MIL)* | *(ablation)* | `0.5309` | `0.6255` (`0.6641`) | `0.6141` | — | `0.7564` | `0.4719` | `0.6062` | `0.6463` | `0.6628` |

> **Statistical Note:** `localized_block_mil` (`0.6264`, repo-clustered 95% CI `[0.6074, 0.6455]`) and `hybrid_ensemble` (`0.6198`, repo-clustered 95% CI `[0.6005, 0.6388]`) have **overlapping 95% confidence intervals**. Do **not** claim statistical significance without running a paired statistical test. `hybrid_ensemble` remains the default model strictly because it ranked highest on validation (`0.6383` vs `0.6378`).

### Frozen Default Confusion Matrix (`hybrid_ensemble`, `test = 1,954`)

| | Predicted Clean (`0`) | Predicted Bugged (`1`) |
|---|---:|---:|
| **Actual Clean (`0`, `n=977`)** | `708` (`TN`, `72.47%`) | `269` (`FP`, `27.53%`) |
| **Actual Bugged (`1`, `n=977`)** | `474` (`FN`, `48.52%`) | `503` (`TP`, `51.48%`) |

### Performance by Complexity & Source (`test = 1,954`)

| Subgroup | `hybrid_ensemble` Acc (Bugged Rec / ROC) | `localized_block_mil` Acc (Bugged Rec / ROC) |
|---|---|---|
| **Complexity `1–2` (Low, `n=677`)** | `0.6824` (`0.7493` / `0.7551`) | `0.6809` (`0.7180` / `0.7436`) |
| **Complexity `3–5` (Moderate, `n=749`)** | `0.6048` (`0.4704` / `0.6442`) | **`0.6155`** (`0.4282` / `0.6476`) |
| **Complexity `6–10` (High, `n=420`)** | `0.5690` (`0.2487` / `0.5976`) | **`0.5810`** (`0.2275` / `0.5942`) |
| **Complexity `11+` (Very High, `n=108`)** | `0.5278` (`0.0400` / `0.5938`) | **`0.5370`** (`0.0600` / `0.6076`) |
| **`Method` (`n=1,454`)** | `0.6272` (`0.5296` / `0.6827`) | **`0.6369`** (`0.5076` / `0.6866`) |
| **`Class` (`n=500`)** | `0.5980` (`0.4720` / `0.6564`) | `0.5960` (`0.4160` / `0.6420`) |
| **`commitpack` (`n=1,762`)** | `0.6095` (`0.4983` / `0.6654`) | **`0.6180`** (`0.4620` / `0.6637`) |
| **`inferredbugs` (`n=192`)** | **`0.7135`** (`0.6667` / `0.7713`) | `0.7031` (`0.6875` / **`0.7830`**) |

---

## 5. Preserved Dec 10 Reference Results (`15` Models, `test = 1,940`, `406` Repo Families)

Kept untouched at `4_Build/reports/dec10_reference_evaluation_report.{json,md}`:

| Model | Val Acc | Test Acc | Clean Rec | Bugged Rec | Macro F1 | Test ROC-AUC |
|---|---:|---:|---:|---:|---:|---:|
| **`hybrid_ensemble` (Selected)** | **`0.6389`** | `0.6309` | `0.7660` | `0.4959` | **`0.6241`** | `0.6668` |
| `emb_hybrid_ensemble` | `0.6343` | **`0.6320`** | `0.8021` | `0.4619` | `0.6210` | `0.6686` |
| `ast_rf` | `0.6384` | `0.6273` | `0.8196` | `0.4351` | `0.6130` | **`0.6757`** |
| `emb_ast_hybrid_hgb` | `0.6343` | `0.6222` | `0.8041` | `0.4402` | `0.6092` | `0.6699` |
| `ast_hgb` | `0.6332` | `0.6196` | `0.8629` | `0.3763` | `0.5957` | `0.6722` |
| `ast_et` | `0.6286` | `0.6160` | `0.8031` | `0.4289` | `0.6020` | `0.6542` |
| `baseline_svm` | `0.6055` | `0.6062` | `0.6835` | `0.5289` | `0.6038` | `0.6325` |
| `hybrid_lr` | `0.6142` | `0.6041` | `0.6979` | `0.5103` | `0.6006` | `0.6378` |
| `baseline_lr` | `0.6111` | `0.5954` | `0.5969` | `0.5938` | `0.5954` | `0.6287` |
| `emb_codebert_lr` / `emb_unixcoder_lr` | `0.5694` / `0.5689` | `0.5593` / `0.5521` | `0.6856` / `0.4412` | `0.4330` / `0.6629` | `0.5521` / `0.5465` | `0.5840` / `0.5789` |

*(On Dec 10, 5-fold repo-family CV on `train = 9,060` gave `hybrid_ensemble` `0.6249` OOF accuracy / `0.6673` ROC-AUC, and learning curves from `10%` to `100%` rose `0.6284 → 0.6785` ROC-AUC on `ast_hgb` while accuracy plateaued near `~63%`.)*

---

## 6. Why 80% Accuracy Was Not Achieved

1. **Small bug fixes inside large code**: In both runs, low-complexity snippets reach `~68%` accuracy and `72–75%` Bugged recall, whereas high-complexity (`11+`) snippets collapse to `4–6%` Bugged recall. Our block-level MIL model improved accuracy on moderate/high/very-high complexity code (`+0.9%` to `+1.2%`), but bag-level labels still give noisy block supervision.
2. **Missing compilation context at training time**: `92%` of samples come from `CommitPack` single-file diffs without `.csproj`/`.sln` graphs or NuGet packages, leaving inter-procedural Roslyn features `NaN` during training.
3. **Single-source dominance**: `CommitPack` makes up `92.0%` of the rebuilt dataset (`92.7%` on Dec 10). On `InferredBugs` static-analysis pairs, the same models already reach **`70.3–71.4%` accuracy and `0.77–0.78` ROC-AUC**.
4. **No label noise is zero**: Even after strict diff filtering, real-world commits sometimes mix feature changes with bug fixes, and "fixed" code is only guaranteed free of the *targeted* bug.
5. **Conservative thresholds**: Accuracy-maximizing thresholds (`0.51–0.54`) favor `Clean` recall (`72–77%`) over `Bugged` recall (`48–51%`). With ROC-AUC around `0.676`, threshold tuning alone cannot reach `80%`.

---

## 7. Note on Future Evaluation Claims

Do **not** repeatedly tune models against the current `test` split (`1,954` samples). To make a stronger future academic claim (for example after adding statement-/diff-level supervised transformers or buildable `.sln` GitHub repositories), collect a **fresh, locked, repository-family-disjoint test set** and evaluate it only once.
