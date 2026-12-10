# Evaluation Documentation

## 1. Methodology & Separation of Splits

All evaluation results strictly separate four disjoint stages (stored in `4_Build/reports/`):

1. **5-Fold Repository-Family-Grouped Cross-Validation** (`train = 9,060`, `1,804` repo families; `4_Build/reports/cv_summary.json`): Inner out-of-fold (`StratifiedGroupKFold`) evaluation before touching `val` or `test`.
2. **Validation Selection Split** (`val = 1,944`, `336` repos / `330` repo families; `4_Build/reports/validation_model_comparison.json`): Used exclusively to optimize probability thresholds for validation accuracy and freeze `hybrid_ensemble` (`th = 0.540361`) into `4_Build/models/best_model/`.
3. **Single-Pass Held-Out Test Split** (`test = 1,940`, `410` unseen repos / `406` unseen repo families; `970` Clean / `970` Bugged; `1,444` Methods / `496` Classes; `4_Build/reports/evaluation_report.json`): Evaluated **once** after freezing all 15 candidate models and thresholds, with both binomial **Wilson 95% CIs** and **2,000-replicate repository-clustered bootstrap 95% CIs** (`seed = 42`).
4. **Read-Only Legacy Benchmark Comparison** (`2_Dataset/benchmarks/baseline_test_280.parquet`, `280` samples, `73` repos; `4_Build/reports/baseline_benchmark_comparison.json`): Scores the frozen expanded model read-only on the preserved `280`-sample test set (isolated from all expanded training/val/test repos).

---

## 2. Distinction Across CV, Validation, and Held-Out Test Accuracy

| Model | 5-Fold CV Fold Mean (OOF Acc / ROC) | Val Acc (ROC) | Test Acc [Wilson 95% CI] | Repo-Cluster 95% CI |
|---|---|---:|---|---|
| **`hybrid_ensemble` (Frozen Val Winner)** | **`0.6230 ± 0.0056`** (`0.6249 / 0.6673`) | **`0.6389`** (`0.6700`) | **`0.6309`** `[0.6092, 0.6521]` | `[0.6127, 0.6489]` |
| `ast_rf` | `0.6142 ± 0.0057` (`0.6182 / 0.6603`) | `0.6384` (`0.6650`) | `0.6273` `[0.6056, 0.6486]` | — |
| `ast_hgb` | `0.6160 ± 0.0027` (`0.6199 / 0.6557`) | `0.6332` (`0.6749`) | `0.6196` `[0.5978, 0.6409]` | — |
| `ast_et` | `0.6121 ± 0.0048` (`0.6173 / 0.6499`) | `0.6286` (`0.6512`) | `0.6160` `[0.5941, 0.6374]` | — |
| `hybrid_lr` | `0.6085 ± 0.0044` (`0.6177 / 0.6525`) | `0.6142` (`0.6465`) | `0.6041` `[0.5822, 0.6257]` | — |
| `emb_hybrid_ensemble` | — | `0.6343` (`0.6728`) | `0.6320` `[0.6103, 0.6531]` | `[0.6144, 0.6508]` |
| `emb_ast_hybrid_hgb` | — | `0.6343` (`0.6634`) | `0.6222` `[0.6004, 0.6435]` | — |

---

## 3. Complete Held-Out Test Metrics (`test = 1,940`, `406` Repo Families)

| Model | Thresh | Acc | Bal Acc | Clean Rec | Bugged Rec | Macro F1 | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **`hybrid_ensemble` (Selected)** | `0.5404` | `0.6309` | `0.6309` | `0.7660` | `0.4959` | `0.6241` | `0.6668` | `0.6841` |
| `emb_hybrid_ensemble` | `0.5664` | `0.6320` | `0.6320` | `0.8021` | `0.4619` | `0.6210` | `0.6686` | `0.6846` |
| `ast_rf` | `0.5575` | `0.6273` | `0.6273` | `0.8196` | `0.4351` | `0.6130` | `0.6757` | `0.6946` |
| `emb_ast_hybrid_hgb` | `0.5495` | `0.6222` | `0.6222` | `0.8041` | `0.4402` | `0.6092` | `0.6699` | `0.6838` |
| `ast_hgb` | `0.5986` | `0.6196` | `0.6196` | `0.8629` | `0.3763` | `0.5957` | `0.6722` | `0.6853` |
| `ast_et` | `0.5482` | `0.6160` | `0.6160` | `0.8031` | `0.4289` | `0.6020` | `0.6542` | `0.6664` |
| `baseline_svm` | `0.5112` | `0.6062` | `0.6062` | `0.6835` | `0.5289` | `0.6038` | `0.6325` | `0.6413` |
| `hybrid_lr` | `0.5692` | `0.6041` | `0.6041` | `0.6979` | `0.5103` | `0.6006` | `0.6378` | `0.6435` |
| `baseline_lr` | `0.4805` | `0.5954` | `0.5954` | `0.5969` | `0.5938` | `0.5954` | `0.6287` | `0.6393` |
| `emb_ast_hybrid_lr` | `0.4289` | `0.5768` | `0.5768` | `0.4691` | `0.6845` | `0.5718` | `0.6149` | `0.6280` |
| `emb_ast_hybrid_mlp` | `0.5351` | `0.5613` | `0.5613` | `0.6577` | `0.4649` | `0.5572` | `0.5780` | `0.5760` |
| `emb_codebert_lr` | `0.5380` | `0.5593` | `0.5593` | `0.6856` | `0.4330` | `0.5521` | `0.5840` | `0.5923` |
| `emb_unixcoder_lr` | `0.4424` | `0.5521` | `0.5521` | `0.4412` | `0.6629` | `0.5465` | `0.5789` | `0.5852` |
| `emb_unixcoder_mlp` | `0.4811` | `0.5397` | `0.5397` | `0.4443` | `0.6351` | `0.5355` | `0.5543` | `0.5572` |
| `emb_codebert_mlp` | `0.6460` | `0.5284` | `0.5284` | `0.8608` | `0.1959` | `0.4697` | `0.5362` | `0.5497` |

### Frozen Default Model Confusion Matrix (`hybrid_ensemble`, `test = 1,940`)

| | Predicted Clean (`0`) | Predicted Bugged (`1`) |
|---|---:|---:|
| **Actual Clean (`0`, `n=970`)** | `743` (`TN`, `76.60%`) | `227` (`FP`, `23.40%`) |
| **Actual Bugged (`1`, `n=970`)** | `489` (`FN`, `50.41%`) | `481` (`TP`, `49.59%`) |

*(Bugged Precision = `0.6794`, Clean Precision = `0.6031`)*

---

## 4. Subgroup Breakdown (`4_Build/reports/subgroup_test_breakdown.json`, `hybrid_ensemble`)

- **By Sample Type**: `Method` (`n=1,444`): `Acc=0.6343` (`Clean Rec=0.7535`, `Bugged Rec=0.5152`, `ROC=0.6675`); `Class` (`n=496`): `Acc=0.6210` (`Clean Rec=0.8024`, `Bugged Rec=0.4395`, `ROC=0.6677`).
- **By Source**: `commitpack` (`n=1,822`): `Acc=0.6334` (`Clean Rec=0.7695`, `Bugged Rec=0.4973`, `ROC=0.6690`); `inferredbugs` (`n=116`): `Acc=0.5948` (`Clean Rec=0.7069`, `Bugged Rec=0.4828`, `ROC=0.6415`); `crossvul` (`n=2`): `Acc=0.5000`.
- **By Bug Category (Actual Bugged Recall)**: `RESOURCE_LEAK` (`n=89`): `0.5730`; `SECURITY_FIX` (`n=15`): `0.5333`; `CONCURRENCY_DEFECT` (`n=34`): `0.5294`; `NULL_DEREFERENCE` (`n=611`): `0.5008`; `BOUNDARY_CHECK` (`n=112`): `0.4732`; `EXCEPTION_HANDLING` (`n=105`): `0.4190`; `UNINITIALIZED_VALUE` (`n=3`): `0.3333`; `SECURITY_CWE-502` (`n=1`): `0.0000`.
- **By Cyclomatic Complexity**: `1–2 (Low)` (`n=697`): `Acc=0.6844`, `Bugged Rec=0.7090`, `ROC=0.7475`; `3–5 (Moderate)` (`n=697`): `Acc=0.5911`, `Bugged Rec=0.4058`, `ROC=0.6284`; `6–10 (High)` (`n=447`): `Acc=0.6130`, `Bugged Rec=0.2921`, `ROC=0.5889`; `11+ (Very High)` (`n=99`): `Acc=0.6162`, `Bugged Rec=0.3111`, `ROC=0.6165`.

---

## 5. Learning Curves (`train` Fractions `10%`..`100%`, Fixed `val = 1,944`, `4_Build/reports/learning_curve.json`)

| Fraction | Train Samples | Repo Families | `ast_hgb` Val Acc (ROC) | `ast_et` Val Acc (ROC) | `emb_ast_hybrid_lr` Val Acc (ROC) |
|---|---:|---:|---:|---:|---:|
| `10%` | `907` | `204` | `0.6013` (`0.6284`) | `0.6132` (`0.6326`) | `0.5607` (`0.5748`) |
| `25%` | `2,268` | `488` | `0.6260` (`0.6500`) | `0.6271` (`0.6497`) | `0.5808` (`0.5979`) |
| `50%` | `4,532` | `922` | `0.6301` (`0.6684`) | `0.6245` (`0.6484`) | `0.5782` (`0.6054`) |
| `75%` | `6,798` | `1,370` | `0.6312` (`0.6652`) | `0.6322` (`0.6471`) | `0.5823` (`0.6136`) |
| `100%` | `9,060` | `1,804` | `0.6343` (`0.6785`) | `0.6312` (`0.6539`) | `0.5885` (`0.6154`) |

---

## 6. Read-Only Legacy Benchmark & Verdict on 80% Objective

- **Legacy Benchmark (`2_Dataset/benchmarks/baseline_test_280.parquet`, `280` samples, `73` repos)**: Expanded `hybrid_ensemble` achieved **`65.36%` accuracy** (Wilson CI `[0.5961, 0.7069]`, Cluster CI `[0.6102, 0.6971]`, `Clean Rec = 85.00%`, `Bugged Rec = 45.71%`, `ROC-AUC = 0.7041`) vs `65.00%` for the original `hybrid_ensemble`.
- **Was `>= 80.00%` held-out test accuracy achieved? No.** Frozen `hybrid_ensemble` achieved **`63.09%`** on `test = 1,940` (`406` unseen repo families), and did not meet `>= 70%` Bugged recall (`49.59%`).
- **Interpretation**: Larger sample count closed the validation-to-test optimism gap almost completely (`CV 0.6249` / `Val 0.6389` / `Test 0.6309`), showing that global snippet representations (`152` AST/Roslyn features + TF-IDF + mean-pooled CodeBERT/UniXcoder) hit an architectural ceiling when 1–4 line defects sit inside high-complexity Clean boilerplate (`Bugged Rec` drops from `70.9%` at complexity `1–2` to `29.2%` at complexity `6–10`). Next experiments should use **localized line/AST-diff contrastive encoders or statement-level GraphCodeBERT/UniXcoder architectures** backed by full `.sln` project graphs.
