# Evaluation Documentation

## 1. Methodology & Separation of Splits

All evaluation results strictly distinguish four disjoint stages (stored artifacts in `4_Build/reports/`):

1. **5-Fold Repository-Grouped Cross-Validation** (`train = 1,572`, `502` repos; `4_Build/reports/cv_summary.json`): Inner out-of-fold (`StratifiedGroupKFold`) model performance before touching `val` or `test`.
2. **Validation Selection Split** (`val = 340`, `102` repos; `4_Build/reports/validation_model_comparison.json`): Used exclusively to optimize decision thresholds for validation accuracy and freeze the winning model (`ast_et`, `th=0.5196`) into `4_Build/models/best_model/`.
3. **Single-Pass Held-Out Test Split** (`test = 338`, `109` unseen repos; `169` Clean / `169` Bugged; `280` Methods / `58` Classes; `4_Build/reports/evaluation_report.json`): Evaluated **once** after freezing all models and thresholds, with both binomial **Wilson 95% CIs** and **2,000-replicate repository-clustered bootstrap 95% CIs** (`seed=42`).
4. **Historical Archives**: Earlier `v1_original`, `v2_audited`, and `v3_expanded` precision-targeted evaluations (`80% Bugged precision` era) remain preserved in `4_Build/archive/reports/`.

---

## 2. Distinction Across CV, Validation, and Held-Out Test Accuracy

| Model | 5-Fold CV OOF Acc@opt (ROC) | Canonical Val Acc (ROC) | Canonical Held-Out Test Acc [Wilson 95% CI] | Repo-Cluster 95% CI |
|---|---:|---:|---|---|
| **`ast_et` (Frozen Val Winner)** | `0.6527` (`0.6854`) | **`0.6941`** (`0.7386`) | **`0.6479`** `[0.5956, 0.6969]` | `[0.5928, 0.7007]` |
| `hybrid_lr` | `0.6463` (`0.6663`) | `0.6735` (`0.7085`) | `0.6598` `[0.6077, 0.7082]` | `[0.6121, 0.7064]` |
| `ast_rf` | `0.6501` (`0.6890`) | `0.6735` (`0.6938`) | `0.6391` `[0.5866, 0.6884]` | `[0.5858, 0.6877]` |
| `hybrid_ensemble` | **`0.6584`** (`0.6951`) | `0.6706` (`0.7192`) | `0.6391` `[0.5866, 0.6884]` | `[0.5867, 0.6903]` |
| `ast_hgb` | `0.6482` (`0.6793`) | `0.6529` (`0.6968`) | `0.6331` `[0.5805, 0.6828]` | `[0.5741, 0.6856]` |
| `baseline_lr` | — | `0.6176` (`0.6320`) | `0.5828` `[0.5296, 0.6342]` | `[0.5428, 0.6260]` |
| `baseline_svm` | — | `0.4824` (`0.3810`) | `0.4852` `[0.4324, 0.5384]` | `[0.4411, 0.5324]` |

---

## 3. Complete Held-Out Test Metrics (`test = 338`, `109` Repos)

| Model | Thresh | Acc | Bal Acc | Clean P / R / F1 | Bugged P / R / F1 | Macro F1 | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---|---|---:|---:|---:|
| **`ast_et` (Selected)** | `0.5196` | `0.6479` | `0.6479` | `0.6096 / 0.8225 / 0.7003` | `0.7273 / 0.4734 / 0.5735` | `0.6369` | `0.6735` | `0.7143` |
| `hybrid_lr` | `0.5100` | `0.6598` | `0.6598` | `0.6337 / 0.7574 / 0.6900` | `0.6985 / 0.5621 / 0.6230` | `0.6565` | `0.6739` | `0.6692` |
| `ast_rf` | `0.5323` | `0.6391` | `0.6391` | `0.6017 / 0.8225 / 0.6950` | `0.7196 / 0.4556 / 0.5580` | `0.6265` | `0.6814` | `0.7222` |
| `hybrid_ensemble` | `0.6114` | `0.6391` | `0.6391` | `0.5929 / 0.8876 / 0.7109` | `0.7765 / 0.3905 / 0.5197` | `0.6153` | `0.6870` | `0.7312` |
| `ast_hgb` | `0.6350` | `0.6331` | `0.6331` | `0.5856 / 0.9112 / 0.7130` | `0.8000 / 0.3550 / 0.4918` | `0.6024` | `0.6760` | `0.7195` |
| `baseline_lr` | `0.4841` | `0.5828` | `0.5828` | `0.5686 / 0.6864 / 0.6220` | `0.6045 / 0.4793 / 0.5347` | `0.5783` | `0.6285` | `0.6510` |
| `baseline_svm` | `0.7150` | `0.4852` | `0.4852` | `0.4920 / 0.9053 / 0.6375` | `0.4074 / 0.0651 / 0.1122` | `0.3749` | `0.3683` | `0.4274` |

### Frozen Default Model Confusion Matrix (`ast_et`, `test = 338`)

| | Predicted Clean (`0`) | Predicted Bugged (`1`) |
|---|---:|---:|
| **Actual Clean (`0`, `n=169`)** | `139` (`TN`, `82.25%`) | `30` (`FP`, `17.75%`) |
| **Actual Bugged (`1`, `n=169`)** | `89` (`FN`, `52.66%`) | `80` (`TP`, `47.34%`) |

---

## 4. Subgroup Breakdown (`4_Build/reports/subgroup_test_breakdown.json`, `ast_et`)

- **By Sample Type**: `Method` (`n=280`): `Acc=0.6536` (`Clean Rec=0.8357`, `Bugged Rec=0.4714`); `Class` (`n=58`): `Acc=0.6207` (`Clean Rec=0.7586`, `Bugged Rec=0.4828`).
- **By Source**: `commitpack` (`n=148`): `Acc=0.6622`; `inferredbugs` (`n=176`): `Acc=0.6477`; `crossvul` (`n=14`): `Acc=0.5000` (`0/7` CVE bugs flagged, `7/7` Clean right).
- **By Clean Subtype**: `hard_clean_sibling` (`n=44`): `Clean Rec=0.8409`; `paired_fix_twin` (`n=125`): `Clean Rec=0.8160` — showing no artificial split between siblings and post-fix clean twins.
- **By Bug Category (Actual Bugged Recall)**: `RESOURCE_LEAK` (`n=79`): `0.5190`; `NULL_DEREFERENCE` (`n=60`): `0.4833`; `EXCEPTION_HANDLING` (`n=15`): `0.4000`; `CONCURRENCY_DEFECT` (`n=6`): `0.3333`; `BOUNDARY_CHECK` (`n=2`): `1.0000`; `SECURITY_CWE-*` (`n=7`): `0.0000`.

---

## 5. Honest Verdict on the 80% Objective

**Was `>= 80.00%` held-out test accuracy achieved? No.** The validation-selected `ast_et` classifier reached **`64.79%`** (`95%` Wilson CI `[0.5956, 0.6969]`, repo-cluster 95% CI `[0.5928, 0.7007]`) on the canonical held-out test set, and did not meet the `>= 70%` per-class recall safeguard simultaneously (`Clean=82.25%`, `Bugged=47.34%`).

### Key Limiting Factors & Next Steps
1. **Twin-Boilerplate Dilution**: Paired before/after bug fixes differ by only 1–8 lines inside 20–60 line methods, compressing single-snippet class separation (`ROC-AUC = 0.6735–0.7386`).
2. **Missing Full-Solution Dependencies**: Most historical corpus snippets lack compilable `.sln` / NuGet package graphs (`CS0246`/`CS0103`), limiting inter-procedural Roslyn analysis.
3. **Recommended Improvements**: Expand verified C# bug-fix mining (`>= 10k` pairs across diverse CVE/bug categories), preserve full compilable project graphs at dataset build time, and train code-diff/graph encoders or hardware-accelerated full `UniXcoder`/`Qwen` fine-tuning.
