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

## 7. Phase 3/4 Controlled Feature Engineering & Dataset Expansion Experiments

All experiments kept `train` for fitting, `val` strictly for hyperparameter/threshold selection (`target_precision = 0.80`, `min_recall = 0.10`), and locked `test` for a single post-freeze pass. Wilson 95% binomial confidence intervals (`compute_wilson_ci`) are reported on held-out test metrics.

### Experiment Group A — Feature Ablation on `v2_audited` (`train = 976`, `val = 210`, `test = 208`)

#### Validation Comparison (`val = 210`, `49` repos)
- **`baseline_ast` (Phase 2 best)**: `ast_rf__v2_audited__v2_audited` (`Prec=0.8382, Rec=0.5429, F1=0.6590, PR-AUC=0.7943`); `hybrid_lr` (`PR-AUC=0.8056`).
- **`enhanced_ast`**: `hybrid_lr__v2_audited__v3_enh_ast` (`th=0.5550, Prec=0.8000, Rec=0.5714, F1=0.6667, PR-AUC=0.8008, ROC=0.7597`); `hybrid_ensemble__v2_audited__v3_enh_ast` (`th=0.5517, Prec=0.8116, Rec=0.5333, PR-AUC=0.8059`).
- **`roslyn_semantic` alone**: `hybrid_ensemble__v2_audited__v3_roslyn` (`th=0.5531, Prec=0.8302, Rec=0.4190, F1=0.5570, PR-AUC=0.7536`).
- **`combined_all` (Validation Winner)**: `hybrid_ensemble__v2_audited__v3_combined` (`th=0.5600, Prec=0.8088, Rec=0.5238, F1=0.6358`, highest **`PR-AUC=0.8167`**, **`ROC-AUC=0.7675`**); `hybrid_lr__v2_audited__v3_combined` (`th=0.6400`, highest **`Prec=0.8667`**, `Rec=0.4952, PR-AUC=0.8071`).

#### Held-Out `v2_audited` Test Results (`test = 208`, `104` actual Bugged, `65` unseen repos)
Report: [evaluation_report.md](../4_Build/reports/v2_audited_v3_ablation/evaluation_report.md)

| Model | Threshold | Accuracy | Prec (Bugged) & 95% CI | Rec (Bugged) & 95% CI | F1 (Bugged) | Macro F1 | ROC-AUC | PR-AUC | Pred Bugged |
|---|---:|---:|---|---|---:|---:|---:|---:|---:|
| **`hybrid_ensemble__v2_audited__v3_combined` (Val Winner)** | `0.5600` | `0.6058` | `0.6447` `[0.5326, 0.7430]` | `0.4712` `[0.3780, 0.5664]` | `0.5444` | `0.5985` | `0.6284` | `0.6142` | `76` |
| `hybrid_lr__v2_audited__v3_combined` | `0.6400` | `0.6010` | `0.6479` `[0.5318, 0.7488]` | `0.4423` `[0.3506, 0.5381]` | `0.5257` | `0.5907` | `0.6374` | `0.6332` | `71` |
| `hybrid_lr__v2_audited__v3_enh_ast` | `0.5550` | `0.6010` | `0.6180` `[0.5141, 0.7121]` | `0.5288` `[0.4336, 0.6220]` | `0.5699` | `0.5989` | `0.6342` | `0.6250` | `89` |
| `hybrid_ensemble__v2_audited__v3_enh_ast` | `0.5517` | `0.5769` | `0.6053` `[0.4929, 0.7075]` | `0.4423` `[0.3506, 0.5381]` | `0.5111` | `0.5691` | `0.6236` | `0.6123` | `76` |
| `ast_rf__v2_audited__v3_combined` | `0.5291` | `0.5673` | `0.6207` `[0.4920, 0.7344]` | `0.3462` `[0.2617, 0.4416]` | `0.4444` | `0.5451` | `0.5769` | `0.6042` | `58` |
| `ast_hgb__v2_audited__v3_combined` | `0.6850` | `0.5577` | `0.6500` `[0.4951, 0.7787]` | `0.2500` `[0.1767, 0.3411]` | `0.3611` | `0.5114` | `0.5683` | `0.5748` | `40` |

`hybrid_ensemble__v2_audited__v3_combined` confusion matrix: `TN=77, FP=27, FN=55, TP=49` (raising held-out Bugged F1 from Phase 2's `0.4079` -> `0.5444`, Macro F1 `0.5335` -> `0.5985`, and `hybrid_lr` PR-AUC `0.6247` -> `0.6332`).

---

### Experiment Group B — Expanded Dataset (`v3_expanded`, `3,072` samples across `950` repos)

Splits (`seed=42`, repository-disjoint, all `65` `v2_audited` test repos pinned in `test`): `train = 2,148` (`695` repos), `val = 460` (`113` repos), `test = 464` (`142` repos).
Comparison validation summary: [validation_model_comparison_v3_expanded_all.json](../4_Build/reports/validation_model_comparison_v3_expanded_all.json).

#### Validation Summary (`val = 460`, `230` actual Bugged, `113` repos)
- Three models met both `>= 0.80` Bugged precision and `min_recall >= 0.10` on validation:
  1. **`ast_hgb__v3_expanded__v3_base` (Strict Validation-Selected Winner by max recall)**: `th=0.7097, Prec=0.8000, Rec=0.2435, F1=0.3733, PR-AUC=0.6441, ROC=0.6146` (`70` pred).
  2. `hybrid_ensemble__v3_expanded__v3_base`: `th=0.6800, Prec=0.8070, Rec=0.2000, F1=0.3206, PR-AUC=0.6498, ROC=0.6313` (`57` pred).
  3. `hybrid_ensemble__v3_expanded__v3_combined`: `th=0.7300, Prec=0.8125, Rec=0.1130, F1=0.1985, PR-AUC=0.6465, ROC=0.6367` (`32` pred).
- Other primary validation models: `baseline_svm__v3_expanded__v3_base` (`P=0.7931, R=0.1000, PR=0.6286`), `baseline_lr__v3_expanded__v3_base` (`P=0.6957, R=0.1391, PR=0.6178`), `hybrid_lr__v3_expanded__v3_combined` (`P=0.7358, R=0.1696, PR=0.6166`), `ast_rf__v3_expanded__v3_combined` (`P=0.7059, R=0.1043, PR=0.6222`), `unixcoder__v3_expanded__v3_transformers` (`P=0.7021, R=0.1435, PR=0.6028`), `codebert__v3_expanded__v3_transformers` (`P=0.5949, R=0.2043, PR=0.5493`).

#### Held-Out `v3_expanded` Test Results (`test = 464`, `232` actual Bugged, `142` unseen repos)
Report: [evaluation_report.md](../4_Build/reports/v3_expanded/evaluation_report.md)

| Model | Threshold | Accuracy | Prec (Bugged) & 95% CI | Rec (Bugged) & 95% CI | F1 (Bugged) | Macro F1 | ROC-AUC | PR-AUC | Pred Bugged |
|---|---:|---:|---|---|---:|---:|---:|---:|---:|
| **`ast_hgb__v3_expanded__v3_base` (Val Winner)** | `0.7097` | `0.5560` | `0.6757` `[0.5627, 0.7714]` | `0.2155` `[0.1675, 0.2728]` | `0.3268` | `0.4978` | `0.6042` | `0.6091` | `74` |
| `hybrid_ensemble__v3_expanded__v3_combined` | `0.7300` | `0.5560` | `0.8095` `[0.6670, 0.9002]` | `0.1466` `[0.1068, 0.1978]` | `0.2482` | `0.4666` | `0.6351` | `0.6462` | `42` |
| `ast_rf__v3_expanded__v3_combined` | `0.6150` | `0.5539` | `0.8205` `[0.6733, 0.9102]` | `0.1379` `[0.0994, 0.1882]` | `0.2362` | `0.4605` | `0.6168` | `0.6325` | `39` |
| `hybrid_lr__v3_expanded__v3_combined` | `0.7885` | `0.5625` | `0.7302` `[0.6097, 0.8242]` | `0.1983` `[0.1521, 0.2543]` | `0.3119` | `0.4956` | **`0.6451`** | **`0.6504`** | `63` |
| `hybrid_ensemble__v3_expanded__v3_base` | `0.6800` | `0.5668` | `0.7818` `[0.6563, 0.8705]` | `0.1853` `[0.1406, 0.2403]` | `0.2997` | `0.4930` | `0.6246` | `0.6300` | `55` |
| `baseline_lr__v3_expanded__v3_base` | `0.6815` | `0.5539` | `0.7907` `[0.6479, 0.8858]` | `0.1466` `[0.1068, 0.1978]` | `0.2473` | `0.4651` | `0.6303` | `0.6425` | `43` |
| `baseline_svm__v3_expanded__v3_base` | `0.6347` | `0.5517` | `0.7857` `[0.6406, 0.8829]` | `0.1422` `[0.1031, 0.1930]` | `0.2409` | `0.4614` | `0.6311` | `0.6419` | `42` |
| `ast_hgb__v3_expanded__v3_combined` | `0.7086` | `0.5582` | `0.7077` `[0.5880, 0.8042]` | `0.1983` `[0.1521, 0.2543]` | `0.3098` | `0.4924` | `0.6035` | `0.6143` | `65` |
| `unixcoder__v3_expanded__v3_transformers` | `0.6648` | `0.5582` | `0.7455` `[0.6170, 0.8419]` | `0.1767` `[0.1330, 0.2310]` | `0.2857` | `0.4830` | `0.6236` | `0.6333` | `55` |
| `codebert__v3_expanded__v3_transformers` | `0.6024` | `0.5388` | `0.6000` `[0.4967, 0.6951]` | `0.2328` `[0.1830, 0.2912]` | `0.3354` | `0.4911` | `0.5637` | `0.5671` | `90` |

- **`ast_hgb__v3_expanded__v3_base` Confusion Matrix (`test = 464`)**: `TN=208, FP=24, FN=182, TP=50`.
- **`hybrid_ensemble__v3_expanded__v3_combined` Confusion Matrix (`test = 464`)**: `TN=224, FP=8, FN=198, TP=34`.
- **`hybrid_lr__v3_expanded__v3_combined` Confusion Matrix (`test = 464`)**: `TN=215, FP=17, FN=186, TP=46`.

#### Transfer Evaluation on Locked `v2_audited` Test (`test = 208`, `65` unseen repos)
Report: [evaluation_report.md](../4_Build/reports/v3_on_v2_test/evaluation_report.md)

| Model (`v3_expanded`-trained) | Threshold | Prec (Bugged) & 95% CI | Rec (Bugged) & 95% CI | F1 (Bugged) | ROC-AUC | PR-AUC | Pred Bugged |
|---|---:|---|---|---:|---:|---:|---:|
| `ast_hgb__v3_expanded__v3_base` | `0.7097` | `0.6098` `[0.4573, 0.7434]` | `0.2404` `[0.1685, 0.3308]` | `0.3448` | `0.5547` | `0.5572` | `41` |
| `ast_rf__v3_expanded__v3_combined` | `0.6150` | `0.7407` `[0.5532, 0.8683]` | `0.1923` `[0.1281, 0.2785]` | `0.3053` | `0.5624` | `0.6027` | `27` |
| `hybrid_lr__v3_expanded__v3_combined` | `0.7885` | `0.6667` `[0.5098, 0.7937]` | `0.2500` `[0.1767, 0.3411]` | `0.3636` | `0.6032` | `0.6156` | `39` |
| `hybrid_ensemble__v3_expanded__v3_base` | `0.6800` | `0.6970` `[0.5266, 0.8262]` | `0.2212` `[0.1521, 0.3100]` | `0.3358` | `0.5735` | `0.5855` | `33` |
| `hybrid_ensemble__v3_expanded__v3_combined` | `0.7300` | `0.6923` `[0.5001, 0.8350]` | `0.1731` `[0.1124, 0.2571]` | `0.2769` | `0.5869` | `0.5953` | `26` |
| `unixcoder__v3_expanded__v3_transformers` | `0.6648` | `0.6250` `[0.4271, 0.7884]` | `0.1442` `[0.0894, 0.2244]` | `0.2344` | `0.5616` | `0.5772` | `24` |

### Precision-Recall Trade-Off and Updated Honest Verdict on the 80% Objective

1. **Strict Validation-Winner Outcome: NO (`67.57%` on `v3_expanded` test, `60.98%` on `v2_audited` test)**. Pre-registered validation selection prioritized maximum recall among models with validation precision `>= 0.80`, selecting `ast_hgb__v3_expanded__v3_base` (`0.2435` val recall), which dropped to `67.57%` precision (`95%` CI `[0.5627, 0.7714]`) on unseen test repositories.
2. **High-Precision Regime in `combined_all` (`80.95%` and `82.05%` on `v3_expanded` test, low recall)**: Two `combined_all` models frozen solely from validation thresholds (`hybrid_ensemble__v3_expanded__v3_combined` at `val Prec=0.8125` and `ast_rf__v3_expanded__v3_combined`) reached **`80.95%`** (95% CI `[0.6670, 0.9002]`, `42` pred, `14.66%` recall) and **`82.05%`** (95% CI `[0.6733, 0.9102]`, `39` pred, `13.79%` recall) on `v3_expanded` held-out test (`142` unseen repos). However, because recall is only `13.8%–14.7%` (missing `~85%` of real bugs), wide CIs include `<80%`, and precision dropped to `69.23%`–`74.07%` on the `208`-sample `v2_audited` test subset, this cannot be claimed as reliable `>= 80%` generalization across all unseen C# projects.
3. **Overall Ranking & F1 Progress**: Combining Enhanced AST + AST-Node Sequence + `.NET 9` Roslyn Semantic features + `v3_expanded` pushed best held-out PR-AUC from **`0.5519`** (Phase 1 `codebert` on `v1`) and **`0.6247`** (Phase 2 `hybrid_lr` on `v2`) up to **`0.6504`** (`hybrid_lr__v3_expanded__v3_combined`, `0.6451` ROC-AUC), while `combined_all` / `enh_ast` on `v2_audited` pushed held-out Bugged F1 from **`0.1781`** (Phase 1) and **`0.4079`** (Phase 2 `ast_rf`) up to **`0.5444`–`0.5699`**.

---

## 8. Known Limitations & Recommendations

1. **Precision–Recall Trade-Off Under Unseen-Repository Shift**: Pushing precision near `80%` on unseen repos requires high thresholds (`0.615–0.789`) that reduce Bugged recall to `13.8%–21.6%`. Conversely, moderate thresholds (`0.555–0.560`) double recall to `47.1%–52.9%` (`0.5444–0.5699` F1) at ~`61.8%–64.5%` precision.
2. **Isolated Snippet Context**: Even with `.NET 9` Roslyn BCL resolution, external project types referenced inside isolated snippets cannot be resolved (`CS0246`/`CS0103`), capping inter-procedural defect detection.
3. **Actionable Next Steps**: Mining larger multi-repository C# bug-fix corpora (`>= 10k` pairs), supplying full `.sln`/`.csproj` compilation environments at dataset scale, and pairwise contrastive fine-tuning on C# code encoders (`unixcoder` / `qwen-coder`).

---

## 9. Phase 4 Controlled Feature Ablation, Repo-Grouped CV & Frozen Held-Out Test Results

Phase 4 evaluated whether adding **project/enclosing-file Roslyn semantic & call-graph context** (`roslyn_project_context`, `combined_context`), **5-fold repository-grouped internal CV (`StratifiedGroupKFold`)**, and **multi-operating-point validation selection** (`high_precision_080`, `balanced_recall_p70`, `f05_optimal`) improve Bugged-class recall and PR-AUC while preserving unseen-repository precision. All models and thresholds were frozen from `train` OOF CV + `val` **before** running a single held-out pass.

Full CV & validation comparison artifacts: `4_Build/reports/v4_context_cv/`.

### 9.1 Controlled Feature Ablation & 5-Fold Repo-Grouped CV (`v3_expanded` Validation, `val = 460`, `113` Repos)

Best validation-ranked representative (`0.5 * (OOF_PR + Val_PR)`) per feature profile across 25 experiments (`ast_hgb`, `ast_rf`, `hybrid_lr`, `hybrid_ensemble`, `pair_contrastive_lr`):

| Profile | Best Validation Model | OOF PR-AUC | Val PR-AUC | Val ROC-AUC | Val P80 (`P / R`) | Val P70 (`P / R`) | Val F0.5 (`P / R`) |
|---|---|---:|---:|---:|---|---|---|
| `baseline_ast` | `hybrid_ensemble__v3_expanded__v4_base` | `0.6735` | `0.6441` | `0.6305` | `0.839 / 0.113` (`th=0.743`) | `0.706 / 0.313` (`th=0.642`) | `0.662 / 0.426` |
| `enhanced_ast` | `hybrid_ensemble__v3_expanded__v4_enh_ast` | `0.6770` | `0.6389` | `0.6295` | `0.781 / 0.109` (`th=0.746`) | `0.703 / 0.339` (`th=0.630`) | `0.653 / 0.409` |
| `roslyn_semantic` (isolated) | `hybrid_ensemble__v3_expanded__v4_roslyn` | `0.6351` | `0.6152` | `0.6261` | `0.767 / 0.100` (`th=0.665`) | `0.700 / 0.213` (`th=0.607`) | `0.671 / 0.248` |
| **`roslyn_project_context`** | `hybrid_ensemble__v3_expanded__v4_roslyn_ctx` | `0.6529` | `0.6566` | `0.6458` | `0.809 / 0.222` (`th=0.576`) | `0.708 / 0.296` (`th=0.557`) | `0.664 / 0.404` |
| **`combined_context` (Val Winner)** | **`hybrid_ensemble__v3_expanded__v4_comb_ctx`** | **`0.6981`** | **`0.6767`** | **`0.6579`** | **`0.802 / 0.300`** (`th=0.628`) | **`0.701 / 0.387`** (`th=0.564`) | **`0.675 / 0.478`** |

- Top-3 overall across all 25 `v3_expanded` validation runs were all `combined_context`:
  1. `hybrid_ensemble__v3_expanded__v4_comb_ctx` (`mean_PR = 0.6874`)
  2. `ast_rf__v3_expanded__v4_comb_ctx` (`mean_PR = 0.6750`, `OOF_PR = 0.6824`, `Val_PR = 0.6676`)
  3. `ast_hgb__v3_expanded__v4_comb_ctx` (`mean_PR = 0.6733`, `OOF_PR = 0.6816`, `Val_PR = 0.6649`)
- On high-context `v2_audited` (`97.3%–98.1%` enclosing-file coverage), upgrading from `roslyn_semantic` to `roslyn_project_context` increased 5-fold OOF PR-AUC by `+0.1085` on `ast_hgb` (`0.5332 -> 0.6417`) and `+0.0940` on `ast_rf` (`0.5550 -> 0.6490`), while `combined_context` reached **`OOF_PR = 0.7019` / `Val_PR = 0.8221`** (`ast_rf__v2_audited__v4_comb_ctx`, `P80 = (0.808, 0.600)`).

### 9.2 Frozen Held-Out Test Evaluation — `v3_expanded/test` (`464` Samples, `142` Unseen Repos)

Report: [evaluation_report.md](../4_Build/reports/v4_context_v3_expanded/evaluation_report.md) (`context_coverage = 62.93%`).

| Model | Profile | Frozen Thresh | Prec (Bugged) & 95% CI | Rec (Bugged) & 95% CI | F1 (Bugged) | ROC-AUC | PR-AUC | CM (`[[TN,FP],[FN,TP]]`) | Pred | Inf Time |
|---|---|---:|---|---|---:|---:|---:|---|---:|---:|
| **`hybrid_ensemble__v3_expanded__v4_comb_ctx` (Val #1)** | `combined_context` | `0.6275` | `0.7532` `[0.6465, 0.8360]` | **`0.2500`** `[0.1987, 0.3095]` | **`0.3754`** | **`0.6571`** | `0.6704` | `[[213, 19], [174, 58]]` | `77` | `0.67s` |
| `hybrid_ensemble__v3_expanded__v4_roslyn_ctx` | `roslyn_project_context` | `0.5762` | `0.7500` `[0.6422, 0.8337]` | `0.2457` `[0.1948, 0.3049]` | `0.3701` | `0.6542` | **`0.6748`** | `[[213, 19], [175, 57]]` | `76` | `15.54s*` |
| `ast_hgb__v3_expanded__v4_comb_ctx` (Val #3) | `combined_context` | `0.7342` | **`0.8333`** `[0.7197, 0.9069]` | `0.2155` `[0.1675, 0.2728]` | `0.3425` | `0.6252` | `0.6607` | `[[222, 10], [182, 50]]` | `60` | `0.05s` |
| `ast_rf__v3_expanded__v4_comb_ctx` (Val #2) | `combined_context` | `0.6287` | `0.7297` `[0.6191, 0.8177]` | `0.2328` `[0.1830, 0.2912]` | `0.3529` | `0.6492` | `0.6618` | `[[212, 20], [178, 54]]` | `74` | `0.14s` |
| `hybrid_ensemble__v3_expanded__v4_enh_ast` | `enhanced_ast` | `0.7461` | `0.7949` `[0.6447, 0.8922]` | `0.1336` `[0.0958, 0.1834]` | `0.2288` | `0.6346` | `0.6341` | `[[224, 8], [201, 31]]` | `39` | `1.19s` |
| `hybrid_ensemble__v3_expanded__v4_base` | `baseline_ast` | `0.7430` | `0.7750` `[0.6250, 0.8768]` | `0.1336` `[0.0958, 0.1834]` | `0.2279` | `0.6336` | `0.6395` | `[[223, 9], [201, 31]]` | `40` | `0.91s` |
| `hybrid_ensemble__v3_expanded__v4_roslyn` | `roslyn_semantic` | `0.6650` | `0.7500` `[0.5893, 0.8625]` | `0.1164` `[0.0812, 0.1641]` | `0.2015` | `0.6387` | `0.6413` | `[[223, 9], [205, 27]]` | `36` | `0.23s` |

*\*Includes cold `.NET 9` batch Roslyn cache population for `292` enclosing files; warm cached inference across all `464` samples runs in `< 0.7s`.*

### 9.3 Frozen Operating-Point Frontier (`v3_expanded/test` & `v2_audited/test`)

Evaluating pre-frozen validation thresholds (`balanced_recall_p70` and `f05_optimal`) quantifies the precision-recall trade-off without test tuning (`4_Build/reports/v4_context_cv/frozen_operating_points_test.json`):

| Model | Operating Point | Frozen Thresh | `v3_expanded/test` Prec / Rec / F1 (`pred`) | `v2_audited/test` Prec / Rec / F1 (`pred`) |
|---|---|---:|---|---|
| `hybrid_ensemble__v3_expanded__v4_comb_ctx` | `high_precision_080` | `0.6275` | `0.7532` `[0.6465, 0.8360]` / `0.2500` / `0.3754` (`77`) | `0.7419` `[0.5675, 0.8630]` / `0.2212` / `0.3407` (`31`) |
| `hybrid_ensemble__v3_expanded__v4_comb_ctx` | **`balanced_recall_p70`** | `0.5644` | **`0.7105`** `[0.6215, 0.7858]` / **`0.3491`** / **`0.4682`** (`114`) | `0.6889` `[0.5434, 0.8047]` / `0.2981` / `0.4161` (`45`) |
| `hybrid_ensemble__v3_expanded__v4_comb_ctx` | `f05_optimal` | `0.5250` | `0.6558` `[0.5778, 0.7263]` / `0.4353` / `0.5233` (`154`) | `0.6119` `[0.4922, 0.7195]` / `0.3942` / `0.4795` (`67`) |
| `ast_hgb__v3_expanded__v4_comb_ctx` | `high_precision_080` | `0.7342` | **`0.8333`** `[0.7197, 0.9069]` / `0.2155` / `0.3425` (`60`) | **`0.8148`** `[0.6330, 0.9182]` / `0.2115` / `0.3359` (`27`) |

### 9.4 Frozen Transfer & High-Context Ablation on `v2_audited/test` (`208` Samples, `65` Unseen Repos)

- **Transfer of `v3_expanded`-trained `v4` models to locked `v2_audited/test`** (`4_Build/reports/v4_context_v2_audited/evaluation_report.md`):
  - `hybrid_ensemble__v3_expanded__v4_comb_ctx` (Val #1): `Prec=0.7419, Rec=0.2212, F1=0.3407, PR-AUC=0.6308, CM=[[96,8],[81,23]]` (`+13.21pp` precision over prior Phase 3 `ast_hgb__v3_expanded__v3_base` at `60.98%`).
  - `ast_hgb__v3_expanded__v4_comb_ctx` (Val #3): `Prec=0.8148, Rec=0.2115, F1=0.3359, PR-AUC=0.6277, CM=[[99,5],[82,22]]`.
  - `hybrid_ensemble__v3_expanded__v4_roslyn_ctx`: `Prec=0.7000, Rec=0.2019, F1=0.3134, PR-AUC=0.6292` (vs isolated `roslyn`: `0.6316 / 0.1154 / 0.1951`).
- **`v2_audited`-trained profile winners on `v2_audited/test`** (`4_Build/reports/v4_v2_audited_context_ablation/evaluation_report.md`):
  - `hybrid_ensemble__v2_audited__v4_comb_ctx` reached `PR-AUC = 0.6214` and `F1 = 0.5172` (`Prec = 0.6429, Rec = 0.4327`, vs `v4_base` `0.5975` PR-AUC / `0.4691` F1).

### 9.5 Honest Synthesis: Recall Improvement & Remaining Precision–Recall Trade-Off

1. **Primary Phase 4 Goal Achieved (Higher Recall & Stronger Ranking Without Sacrificing Precision)**:
   - Adding project/enclosing-file Roslyn context (`roslyn_project_context`) more than doubled recall vs isolated Roslyn on `v3_expanded/test` (`11.64% -> 24.57%`) at identical `75.00%` precision and raised held-out `PR-AUC` from `0.6413` to **`0.6748`** (`+0.0335`).
   - Validation winner `hybrid_ensemble__v3_expanded__v4_comb_ctx` improved `v3_expanded/test` Bugged recall from Phase 3's `14.66%` (`hybrid_ensemble__v3_expanded__v3_combined`) / `21.55%` (`ast_hgb`) up to **`25.00%`** at `75.32%` precision (`0.3754` F1, `0.6571` ROC-AUC), or **`34.91%` recall at `71.05%` precision (`0.4682` F1)** using its frozen `balanced_recall_p70` threshold (`0.5644`).
2. **80% Target Status Under Strict Selection**:
   - The #1 validation-ranked model (`hybrid_ensemble__v3_expanded__v4_comb_ctx`) scored **`75.32%`** (`v3_expanded/test`) and **`74.19%`** (`v2_audited/test`), below `80%`.
   - Meanwhile, the `#3` validation-ranked model from the same `combined_context` family (`ast_hgb__v3_expanded__v4_comb_ctx`, selected on validation `P >= 0.80` at `th=0.7342`) achieved **`83.33%`** (`95%` CI `[0.7197, 0.9069]`) on `v3_expanded/test` (`21.55%` recall) and **`81.48%`** (`[0.6330, 0.9182]`) on `v2_audited/test` (`21.15%` recall). Note that the lower 95% Wilson CI bounds still span below `0.80` (`0.63–0.72`) and recall remains ~`21%`, confirming the remaining generalization gap on small/diverse unseen-repo test splits.
