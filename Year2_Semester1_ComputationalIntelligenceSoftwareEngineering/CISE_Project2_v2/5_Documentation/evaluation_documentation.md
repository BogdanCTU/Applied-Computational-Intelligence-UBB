# Evaluation Documentation

## 1. Evaluation Metrics and Objective

- **Primary Objective**: `Precision_Bugged = TP / (TP + FP) >= 0.80` on the held-out test split (`745` samples from `81` unseen C# repositories).
- **Zero-Denominator Safety**: When `TP + FP == 0` (or `TP + FN == 0`), precision/recall/F1 evaluate safely to `0.0` instead of raising division-by-zero errors.
- **Additional Metrics Reported**: Accuracy, Bugged Recall, Bugged F1, Clean Precision/Recall/F1, Macro F1, Weighted F1, ROC-AUC, PR-AUC, Confusion Matrix, and Predicted vs Actual Bugged counts.

---

## 2. Test Methodology

1. All models and probability thresholds were frozen after validation (`val = 746` samples).
2. `4_Build/models/*` were evaluated **once** on `2_Dataset/splits/test.parquet` (`370` Clean, `375` Bugged) using `.venv/bin/python -m application.cli evaluate --device auto --target-precision 0.80`.
3. No threshold or model selection was modified after viewing test results.

---

## 3. Held-Out Test Model Comparison

| Model | Frozen Threshold | Accuracy | Prec (Bugged) | Rec (Bugged) | F1 (Bugged) | Prec (Clean) | Rec (Clean) | Macro F1 | Weighted F1 | ROC-AUC | PR-AUC | Pred Bugged |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`codebert` (Best on Val)** | `0.4856` | `0.5168` | **`0.6190`** | `0.1040` | `0.1781` | `0.5073` | `0.9351` | `0.4179` | `0.4163` | `0.5553` | `0.5519` | `63` |
| `unixcoder` | `0.5195` | `0.5114` | `0.6038` | `0.0853` | `0.1495` | `0.5043` | `0.9432` | `0.4034` | `0.4017` | `0.5495` | `0.5500` | `53` |
| `baseline_lr` | `0.7009` | `0.5034` | `0.5581` | `0.0640` | `0.1148` | `0.5000` | `0.9486` | `0.3848` | `0.3830` | `0.5982` | `0.5850` | `43` |
| `baseline_svm` | `0.5766` | `0.4993` | `0.5278` | `0.0507` | `0.0925` | `0.4979` | `0.9541` | `0.3734` | `0.3715` | `0.5954` | `0.5823` | `36` |

### Was the 80% Bugged Precision Target Achieved?

**No.** The validation-selected best model (`codebert`) achieved **`61.90%` (`0.6190`) Bugged precision** on the held-out test set, `18.10` percentage points below the `80.00%` target.

---

## 4. Confusion Matrix and Subgroup Breakdown (`codebert`)

### Confusion Matrix (`test = 745`)

| | Predicted Clean (`0`) | Predicted Bugged (`1`) |
|---|---:|---:|
| **Actual Clean (`0`)** | `346` (TN) | `24` (FP) |
| **Actual Bugged (`1`)** | `336` (FN) | `39` (TP) |

### Breakdown by Sample Type (`codebert`)

| Sample Type | Samples | Actual Bugged | Pred Bugged | Prec (Bugged) | Rec (Bugged) | F1 (Bugged) | PR-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|
| **`Method`** | `594` | `299` | `56` | `0.6071` | `0.1137` | `0.1915` | `0.5550` |
| **`Class`** | `151` | `76` | `7` | `0.7143` | `0.0658` | `0.1205` | `0.5409` |

### Breakdown by Source (`codebert`)

| Source | Samples | Actual Bugged | Pred Bugged | Prec (Bugged) | PR-AUC |
|---|---:|---:|---:|---:|---:|
| `inferredbugs` | `732` | `368` | `63` | `0.6190` | `0.5517` |
| `cvefixes` | `7` | `4` | `0` | `0.0000` | `0.7679` |
| `crossvul` | `6` | `3` | `0` | `0.0000` | `0.5333` |

*(Note: `github` had `4` total samples, all assigned to `train`/`val` under repository-grouped splitting.)*

Visualizations saved in `4_Build/reports/`:
- [confusion_matrix_codebert.png](file:///Users/stefanapopa/Documents/8)%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/4_Build/reports/confusion_matrix_codebert.png)
- [pr_curve_comparison.png](file:///Users/stefanapopa/Documents/8)%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/4_Build/reports/pr_curve_comparison.png)
- [roc_curve_comparison.png](file:///Users/stefanapopa/Documents/8)%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/4_Build/reports/roc_curve_comparison.png)
- [model_comparison.png](file:///Users/stefanapopa/Documents/8)%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/4_Build/reports/model_comparison.png)

---

## 5. Known Limitations & Recommendations

1. **Before/After Pair Subtlety & Missing Inter-Procedural Context**: In `InferredBugs`, `Clean` and `Bugged` pairs share almost identical code tokens except for a 1–3 line fix (e.g., disposing an object or adding a null check). Because `InferredBugs` bugs are detected by inter-procedural static analysis (Infer#), an isolated method often lacks the callee/caller context needed to separate buggy from fixed variants across unseen repositories.
2. **Domain Shift Across Repositories**: Validation precision was `0.7292` (`codebert`) vs `0.6190` on the held-out test repositories (`81` unseen repos). Even TF-IDF baselines had higher ROC-AUC (`0.5982`) than frozen-bottom-6-layer transformers (`0.5553`), showing that lightweight fine-tuning on `3,476` paired samples struggled to learn deep semantic bug boundaries over `Clean`/`Bugged` near-pairs.
3. **Actionable Next Steps**:
   - Incorporate contrastive / pairwise margin training or focal loss specifically on before/after pairs so the encoder focuses on the minimal changed AST slice rather than surrounding boilerplate.
   - Augment isolated snippets with callee signatures / static-analysis context (e.g., type nullability and `IDisposable` usage summaries from Roslyn).
   - Expand multi-repository general C# bug-fix data (via authenticated GitHub API mining) and calibrate probability outputs (temperature scaling on validation) before thresholding.
