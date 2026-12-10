# Evaluation Documentation

## 1. Methodology & Separation of Splits

All evaluation results strictly separate four disjoint stages (stored in `4_Build/reports/`):

1. **5-Fold Repository-Grouped Cross-Validation** (`train = 1,310`, `435` repos; `4_Build/reports/cv_summary.json`): Inner out-of-fold (`StratifiedGroupKFold`) model performance before touching `val` or `test`.
2. **Validation Selection Split** (`val = 280`, `70` repos; `4_Build/reports/validation_model_comparison.json`): Used exclusively to optimize thresholds for validation accuracy and freeze the winning model (`hybrid_ensemble`, `th=0.5300`) into `4_Build/models/best_model/`.
3. **Single-Pass Held-Out Test Split** (`test = 280`, `73` unseen repos; `140` Clean / `140` Bugged; `226` Methods / `54` Classes; `4_Build/reports/evaluation_report.json`): Evaluated **once** after freezing all models and thresholds, with both binomial **Wilson 95% CIs** and **2,000-replicate repository-clustered bootstrap 95% CIs** (`seed=42`).
4. **Historical Archives**: Earlier `v1_original`, `v2_audited`, and `v3_expanded` evaluations remain preserved in `4_Build/archive/reports/`.

---

## 2. Distinction Across CV, Validation, and Held-Out Test Accuracy

| Model | 5-Fold CV OOF Acc@opt (ROC) | Canonical Val Acc (ROC) | Canonical Held-Out Test Acc [Wilson 95% CI] | Repo-Cluster 95% CI |
|---|---:|---:|---|---|
| **`hybrid_ensemble` (Frozen Val Winner)** | `0.6817` (`0.7297`) | **`0.7214`** (`0.7618`) | **`0.6500`** `[0.5924, 0.7035]` | `[0.5943, 0.6976]` |
| `ast_et` | `0.6832` (`0.7231`) | `0.6893` (`0.7430`) | `0.6857` `[0.6291, 0.7373]` | `[0.6181, 0.7430]` |
| `ast_hgb` | `0.6794` (`0.7227`) | `0.7179` (`0.7548`) | `0.6286` `[0.5706, 0.6831]` | `[0.5625, 0.6913]` |
| `ast_rf` | **`0.6855`** (`0.7334`) | `0.7036` (`0.7602`) | `0.5964` `[0.5380, 0.6522]` | `[0.5316, 0.6637]` |
| `hybrid_lr` | `0.6595` (`0.6868`) | `0.7036` (`0.7206`) | `0.6536` `[0.5961, 0.7069]` | `[0.6036, 0.7108]` |
| `baseline_lr` | — | `0.6464` (`0.6719`) | `0.6714` `[0.6144, 0.7238]` | `[0.6276, 0.7176]` |
| `baseline_svm` | — | `0.6714` (`0.7073`) | `0.6571` `[0.5998, 0.7103]` | `[0.6086, 0.7018]` |

---

## 3. Complete Held-Out Test Metrics (`test = 280`, `73` Repos)

| Model | Thresh | Acc | Bal Acc | Clean P / R / F1 | Bugged P / R / F1 | Macro F1 | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---|---|---:|---:|---:|
| **`hybrid_ensemble` (Selected)** | `0.5300` | `0.6500` | `0.6500` | `0.6167 / 0.7929 / 0.6938` | `0.7100 / 0.5071 / 0.5917` | `0.6427` | `0.7114` | `0.7535` |
| `ast_et` | `0.5498` | `0.6857` | `0.6857` | `0.6250 / 0.9286 / 0.7471` | `0.8611 / 0.4429 / 0.5849` | `0.6660` | `0.7007` | `0.7412` |
| `baseline_lr` | `0.4833` | `0.6714` | `0.6714` | `0.6538 / 0.7286 / 0.6892` | `0.6935 / 0.6143 / 0.6515` | `0.6704` | `0.7090` | `0.7193` |
| `baseline_svm` | `0.5261` | `0.6571` | `0.6571` | `0.6170 / 0.8286 / 0.7073` | `0.7391 / 0.4857 / 0.5862` | `0.6468` | `0.7111` | `0.7286` |
| `hybrid_lr` | `0.4663` | `0.6536` | `0.6536` | `0.6720 / 0.6000 / 0.6340` | `0.6387 / 0.7071 / 0.6712` | `0.6526` | `0.6870` | `0.6584` |
| `ast_hgb` | `0.5700` | `0.6286` | `0.6286` | `0.6047 / 0.7429 / 0.6667` | `0.6667 / 0.5143 / 0.5806` | `0.6237` | `0.6876` | `0.7449` |
| `ast_rf` | `0.4623` | `0.5964` | `0.5964` | `0.5957 / 0.6000 / 0.5979` | `0.5971 / 0.5929 / 0.5950` | `0.5964` | `0.6823` | `0.7322` |

### Frozen Default Model Confusion Matrix (`hybrid_ensemble`, `test = 280`)

| | Predicted Clean (`0`) | Predicted Bugged (`1`) |
|---|---:|---:|
| **Actual Clean (`0`, `n=140`)** | `111` (`TN`, `79.29%`) | `29` (`FP`, `20.71%`) |
| **Actual Bugged (`1`, `n=140`)** | `69` (`FN`, `49.29%`) | `71` (`TP`, `50.71%`) |

---

## 4. Subgroup Breakdown (`4_Build/reports/subgroup_test_breakdown.json`, `hybrid_ensemble`)

- **By Sample Type**: `Method` (`n=226`): `Acc=0.6681` (`Clean Rec=0.8496`, `Bugged Rec=0.4867`); `Class` (`n=54`): `Acc=0.5741` (`Clean Rec=0.5556`, `Bugged Rec=0.5926`).
- **By Source**: `commitpack` (`n=122`): `Acc=0.6885` (`Clean Rec=0.8361`, `Bugged Rec=0.5410`, `Bugged Prec=0.7674`); `inferredbugs` (`n=150`): `Acc=0.6267` (`Clean Rec=0.7467`, `Bugged Rec=0.5067`); `crossvul` (`n=8`): `Acc=0.5000` (`0/4` CVE bugs flagged, `4/4` Clean right).
- **By Clean Subtype**: `hard_clean_sibling` (`n=37`): `Clean Rec=0.7027`; `paired_fix_twin` (`n=103`): `Clean Rec=0.8252`.
- **By Bug Category (Actual Bugged Recall)**: `RESOURCE_LEAK` (`n=53`): `0.6604`; `EXCEPTION_HANDLING` (`n=8`): `0.5000`; `NULL_DEREFERENCE` (`n=68`): `0.4412`; `CONCURRENCY_DEFECT` (`n=5`): `0.4000`; `UNINITIALIZED_VALUE` (`n=2`): `0.0000`; `SECURITY_CWE-*` (`n=4`): `0.0000`.

---

## 5. Honest Verdict on the 80% Objective

**Was `>= 80.00%` held-out test accuracy achieved? No.** The validation-selected `hybrid_ensemble` classifier reached **`65.00%`** (`95%` Wilson CI `[0.5924, 0.7035]`, repo-cluster 95% CI `[0.5943, 0.6976]`) on the canonical held-out test set, and did not satisfy the `>= 70%` per-class recall safeguard simultaneously (`Clean=79.29%`, `Bugged=50.71%`).

### Key Limiting Factors & Evidence-Based Next Steps
1. **Twin-Boilerplate Dilution**: Paired before/after bug fixes differ by only 1–8 lines inside shared 20–60 line methods, capping single-snippet class separation around `0.71–0.76` ROC-AUC on unseen repositories.
2. **Missing Full-Solution Dependencies**: Historical snippets lack compilable `.sln` / NuGet graphs (`CS0246`/`CS0103`), preventing full inter-procedural Roslyn resolution.
3. **Recommended Next Steps**: Collect larger compilable multi-file C# bug/fix solutions (`>= 10k` pairs across CVE and general bug classes) and train fine-tuned code-graph or contrastively supervised transformer encoders on full-project ASTs.
