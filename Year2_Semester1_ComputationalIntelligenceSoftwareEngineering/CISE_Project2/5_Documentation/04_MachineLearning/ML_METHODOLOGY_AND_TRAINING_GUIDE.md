# Machine-Learning Methodology and Training Guide (`v6.0.0`)

## 1. Controlled Experiment Design (`2_SourceCode/bug_detector/ml/v6_experiments.py`)

All `v6.0.0` feature, calibration, model-family, and hybrid-rule decisions were made strictly on `v6.0.0` `dev` (`3,393` methods across `264` repositories) using 5-fold repository-grouped `StratifiedGroupKFold` (`random_state=42`):

1. **Feature Representation (`E0`–`E3`):** `V6_E0` (v5 features `536`), `V6_E1` (+ `defect_patterns`, `556`), `V6_E2` (+ `ast_patterns`, `<= 706`), `V6_E3` (`ast+control_flow+data_flow+defect_patterns+ast_patterns` without raw lexical TF-IDF to test anti-shortcut generalization).
2. **Probability Calibration (`E4`):** Compares `none`, `sigmoid`, and `isotonic` inside grouped CV by Brier score and ECE.
3. **Model Family Comparison (`E5`):** Compares `RandomForestClassifier`, `ExtraTreesClassifier`, `HistGradientBoostingClassifier` (via `DenseCompatibleClassifier`), and `LogisticRegression` (`MaxAbsScaler`).
4. **Hybrid Roslyn + ML (`E6`):** Evaluates the 7 deterministic Roslyn rules strictly on `dev` (`select_validated_rules(min_precision=0.80, min_fires=5)`). Only rules exceeding `80%` empirical precision on `dev` may override ML without double-counting.

## 2. Binary Prediction Contract & Threshold Calibration

- **Strict Binary Output:** Every successfully analyzed method receives **`BUG`** or **`CLEAN`** (`100%` coverage, zero `UNCERTAIN` predictions, zero abstention). Syntax-broken code returns explicit **`ANALYSIS_ERROR`**.
- **Validation-Only Thresholding (`calibrate_binary_threshold`):**
  - Sweeps `t` in `[0.20, 0.90]` strictly on validation OOF `P(BUG | method)` predictions.
  - **Tier 1:** If any threshold satisfies `precision >= 0.75` and `recall >= 0.25`, selects highest `accuracy`.
  - **Tier 2 (fallback when `0.75` precision is unreachable at `>= 0.25` recall on `dev`):** Among thresholds with `recall >= 0.20` and `specificity >= 0.50`, selects highest `F0.5` (precision-weighted F-score).
- **Probability & Confidence (`apply_binary_decision`):**
  - `prediction = "BUG"` if `bug_probability >= decision_threshold` else `"CLEAN"`.
  - `confidence` is the threshold-normalized distance in `[0.0, 1.0]`: `(p - t) / (1 - t)` for `BUG` and `(t - p) / t` for `CLEAN`. Confidence measures distance from the decision boundary, **not** guaranteed precision.
