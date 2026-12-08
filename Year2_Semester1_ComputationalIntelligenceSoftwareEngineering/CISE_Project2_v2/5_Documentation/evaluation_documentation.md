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

## 5. Model Error Analysis (`1_Source/models/error_analyzer.py`)

To diagnose why Phase 1 models underperformed on held-out repositories, `error-analysis` inspected confusion outcomes, probability distributions, and subgroup error rates across length, sample type, bug category, and source:

- **Phase 1 (`v1_original`, `test = 745`)** ([error_analysis_report.md](../4_Build/reports/error_analysis/error_analysis_report.md)):
  - **`codebert`**: `TP=39, FP=24, FN=336, TN=346`, `Bugged` prob `std = 0.00225` (range `[0.4767, 0.4893]`) — **severe probability collapse**.
  - **`unixcoder`**: `TP=32, FP=21, FN=343, TN=349`, `Bugged` prob `std = 0.01200` (range `[0.4685, 0.5376]`) — **severe probability collapse**.
  - **`baseline_lr`**: `TP=24, FP=19, FN=351, TN=351`, `Bugged` prob `std = 0.12749` (no collapse).
  - **`baseline_svm`**: `TP=19, FP=17, FN=356, TN=353`, `Bugged` prob `std = 0.04820` (no collapse).
  - Primary misses occurred on `RESOURCE_LEAK` (`271–289` FN) and `NULL_DEREFERENCE` (`52–55` FN), confirming the dataset audit finding that many `InferredBugs` pairs lack local diff cues.
- **Phase 2 (`v2_audited`, `test = 208`)** ([error_analysis_report.md](../4_Build/reports/error_analysis_v2_audited/error_analysis_report.md)):
  - Differential learning rates + class weights **eliminated probability collapse** across all 8 models (`probability_collapse_detected = False`): `codebert std = 0.03525`, `unixcoder std = 0.15519`, `ast_rf std = 0.12972`, `hybrid_lr std = 0.20911`, `hybrid_ensemble std = 0.18688`, `ast_hgb std = 0.24208`.
- **Phase 2 AST Models on `v1_original` (`test = 745`)**: Saved under `4_Build/reports/error_analysis_v1_v2_ast/` (`probability_collapse_detected = False` for all 4 AST/hybrid models).

---

## 6. Phase 2 Evaluation Results

### Group A — Improved AST/Hybrid Models on Untouched `v1_original` Held-Out Test (`745` samples, `375` actual Bugged)

Report: [evaluation_report.md](../4_Build/reports/v1_original_v2_ast/evaluation_report.md)

| Model | Threshold | Accuracy | Prec (Bugged) | Rec (Bugged) | F1 (Bugged) | Macro F1 | ROC-AUC | PR-AUC | Pred Bugged |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`hybrid_ensemble__v1_original__v2_ast` (Val Best)** | `0.6230` | `0.5181` | `0.5909` | `0.1387` | `0.2246` | `0.4375` | `0.6002` | `0.5806` | `88` |
| `hybrid_lr__v1_original__v2_ast` | `0.6903` | `0.5195` | `0.6133` | `0.1227` | `0.2044` | `0.4301` | `0.6050` | `0.5890` | `75` |
| `ast_rf__v1_original__v2_ast` | `0.5431` | `0.5208` | `0.5900` | `0.1573` | `0.2484` | `0.4483` | `0.5842` | `0.5831` | `100` |
| `ast_hgb__v1_original__v2_ast` | `0.6170` | `0.4980` | `0.5039` | `0.1733` | `0.2579` | `0.4393` | `0.5361` | `0.5325` | `129` |

`hybrid_ensemble__v1_original__v2_ast` confusion matrix: `TN=334, FP=36, FN=323, TP=52`.

### Group B — Audited Dataset (`v2_audited`, `val = 210`, `test = 208`, `104` actual Bugged)

Report: [evaluation_report.md](../4_Build/reports/v2_audited/evaluation_report.md)

#### Validation Metrics (`val = 210`, `105` actual Bugged, `--min-recall 0.10`)
All 8 models exceeded the `0.80` Bugged precision threshold on validation with meaningful recall:

| Model | Val Threshold | Val Accuracy | Val Prec (Bugged) | Val Rec (Bugged) | Val F1 (Bugged) | Val PR-AUC | Val Pred Bugged |
|---|---:|---:|---:|---:|---:|---:|---:|
| **`ast_rf__v2_audited__v2_audited` (Val Winner)** | `0.5691` | `0.7190` | **`0.8382`** | `0.5429` | `0.6590` | `0.7943` | `68` |
| `hybrid_ensemble__v2_audited__v2_audited` | `0.5900` | `0.7048` | `0.8116` | `0.5333` | `0.6437` | `0.7991` | `69` |
| `hybrid_lr__v2_audited__v2_audited` | `0.5925` | `0.6952` | `0.8060` | `0.5143` | `0.6279` | `0.8056` | `67` |
| `ast_hgb__v2_audited__v2_audited` | `0.7063` | `0.6524` | `0.8200` | `0.3905` | `0.5290` | `0.7268` | `50` |
| `baseline_svm__v2_audited__v2_audited` | `0.5969` | `0.6476` | `0.8163` | `0.3810` | `0.5195` | `0.7348` | `49` |
| `baseline_lr__v2_audited__v2_audited` | `0.5931` | `0.6381` | `0.8222` | `0.3524` | `0.4933` | `0.7195` | `45` |
| `codebert__v2_audited__v2_audited` | `0.5148` | `0.6000` | `0.8182` | `0.2571` | `0.3913` | `0.6925` | `33` |
| `unixcoder__v2_audited__v2_audited` | `0.7278` | `0.5857` | `0.8214` | `0.2190` | `0.3459` | `0.6978` | `28` |

#### Held-Out Test Metrics (`test = 208`, `104` actual Bugged, frozen validation thresholds)

| Model | Frozen Threshold | Accuracy | Prec (Bugged) | Rec (Bugged) | F1 (Bugged) | Prec (Clean) | Rec (Clean) | Macro F1 | ROC-AUC | PR-AUC | Pred Bugged |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`ast_rf__v2_audited__v2_audited` (Val Winner)** | `0.5691` | `0.5673` | `0.6458` | `0.2981` | `0.4079` | `0.5437` | `0.8365` | `0.5335` | `0.5895` | `0.6174` | `48` |
| `hybrid_lr__v2_audited__v2_audited` | `0.5925` | `0.5865` | `0.6800` | `0.3269` | `0.4416` | `0.5570` | `0.8462` | `0.5567` | `0.6339` | `0.6247` | `50` |
| `hybrid_ensemble__v2_audited__v2_audited` | `0.5900` | `0.5817` | `0.6545` | `0.3462` | `0.4528` | `0.5556` | `0.8173` | `0.5572` | `0.5961` | `0.5954` | `55` |
| `codebert__v2_audited__v2_audited` | `0.5148` | `0.5337` | `0.6522` | `0.1442` | `0.2362` | `0.5189` | `0.9231` | `0.4503` | `0.5608` | `0.5860` | `23` |
| `unixcoder__v2_audited__v2_audited` | `0.7278` | `0.5144` | `0.7143` | `0.0481` | `0.0901` | `0.5075` | `0.9808` | `0.3795` | `0.5985` | `0.5956` | `7` |
| `baseline_svm__v2_audited__v2_audited` | `0.5969` | `0.5240` | `0.5714` | `0.1923` | `0.2878` | `0.5145` | `0.8558` | `0.4652` | `0.6069` | `0.6048` | `35` |
| `baseline_lr__v2_audited__v2_audited` | `0.5931` | `0.5144` | `0.5600` | `0.1346` | `0.2171` | `0.5082` | `0.8942` | `0.4326` | `0.5996` | `0.5912` | `25` |
| `ast_hgb__v2_audited__v2_audited` | `0.7063` | `0.5096` | `0.5217` | `0.2308` | `0.3200` | `0.5062` | `0.7885` | `0.4683` | `0.5259` | `0.5342` | `46` |

- **`ast_rf__v2_audited__v2_audited` Confusion Matrix (`test = 208`)**: `TN=87`, `FP=17`, `FN=73`, `TP=31`.
- **Subgroup Breakdown (`ast_rf__v2_audited__v2_audited`)**:
  - `Method` (`160` samples, `80` Bugged): `Prec=0.6579, Rec=0.3125, F1=0.4237, PR-AUC=0.6274` (`38` pred)
  - `Class` (`48` samples, `24` Bugged): `Prec=0.6000, Rec=0.2500, F1=0.3529, PR-AUC=0.5948` (`10` pred)
  - `inferredbugs` (`166` samples): `Prec=0.6977, Rec=0.3614, F1=0.4762, PR-AUC=0.6576`
  - `crossvul` (`20` samples): `Prec=0.3333, Rec=0.1000, F1=0.1538, PR-AUC=0.5230`
  - `cvefixes` (`22` samples): `Prec=0.0000, Rec=0.0000, F1=0.0000, PR-AUC=0.4705`

### Honest Verdict on the 80% Bugged Precision Target

**Was the 80% Bugged precision target achieved on the held-out test set? No.** Neither on `v1_original` (`61.90%` Phase 1 `codebert`; `61.33%` Phase 2 `hybrid_lr`) nor on `v2_audited` (`64.58%` validation winner `ast_rf`; `68.00%` `hybrid_lr`; `71.43%` `unixcoder` at `4.81%` recall) did a model reach `>= 80%` precision on unseen repositories.

However, dataset auditing + AST structural features produced a clear, measurable improvement over Phase 1:
- **Validation Bugged Precision**: `72.92%` (`v1_original`) -> **`83.82%`** (`v2_audited`, all 8 models `> 80%`).
- **Held-Out Test Bugged Precision (val winner)**: `61.90%` -> **`64.58%`** (`68.00%` for `hybrid_lr`).
- **Held-Out Test Bugged Recall (val winner)**: `10.40%` -> **`29.81%`** (`34.62%` for `hybrid_ensemble`).
- **Held-Out Test Bugged F1 (val winner)**: `0.1781` -> **`0.4079`** (`0.4528` for `hybrid_ensemble`), with `PR-AUC` rising from `0.5519` to `0.6174` (`0.6247` for `hybrid_lr`).

---

## 7. Known Limitations & Recommendations

1. **Before/After Pair Subtlety & Missing Inter-Procedural Context**: In `InferredBugs`, many `Clean` and `Bugged` pairs share almost identical tokens and rely on inter-procedural analysis (Infer#); isolated snippets lack cross-method call/dataflow graphs.
2. **Cross-Repository Generalization Gap**: Even after filtering unverified `InferredBugs` pairs (`v2_audited`), validation performance (`83.82%` precision) dropped to `64.58%` precision on `65` unseen test repositories, showing strong repository-level domain shift (`976` training samples across `237` repos is small for deep neural encoders).
3. **Actionable Next Steps**:
   - Collect a larger, more diverse set of verified C# bug-fix commits beyond `InferredBugs` (`>= 10k` curated methods/classes from permissive C# repos).
   - Add Roslyn compiler/dataflow/nullability annotations alongside Tree-Sitter AST features.
   - Use pairwise contrastive training or AST edit-script objectives so neural encoders focus directly on bug-inducing statements.
