# Machine-Learning Methodology and Training Guide (`v7.0.0`)

## 1. Controlled Experiment Design (`2_SourceCode/bug_detector/ml/v7_experiments.py`)

All `v7.0.0` feature, model-family, defect-specialist, calibration, and hybrid-rule decisions were made strictly on `v7.0.0` `dev` (`3,385` methods across `242` repositories) using 5-fold repository-grouped `StratifiedGroupKFold` (`random_state=42`):

1. **Feature Sweep (`V7_E0`–`V7_E3`):** `V7_E0` (`v6` baseline group `J` on `v7` data), `V7_E1` (experiment `M` + `semantic` `26`), `V7_E2` (full group `N`: all 8 feature groups including `ast_patterns` + `semantic`), `V7_E3` (anti-shortcut group `O` without lexical TF-IDF).
2. **Model Families (`V7_E4`–`V7_E7`):** Compares `RandomForestClassifier`, `ExtraTreesClassifier`, `HistGradientBoostingClassifier`, `LogisticRegression` (`MaxAbsScaler`), and `SoftVotingEnsemble` (`RF + ET + HGB + LR`).
3. **Defect-Specific Specialist Suite (`V7_E8`, `defect_classifiers.py`):** Evaluates data sufficiency (`min_positives = 40`, `min_repos = 15`) per canonical defect category (`NULL_DEREFERENCE`, `RESOURCE_LEAK`, `BOUNDARY_OR_INDEX_ERROR`, `ASYNC_CONCURRENCY_DEFECT`, `EXCEPTION_HANDLING`, `LOGIC_OR_CORRECTNESS_DEFECT`), trains `CalibratedClassifierCV` binary classifiers + a `LogisticRegression` meta-stacker using out-of-fold specialist probabilities plus `P(BUG)` from the global base classifier.
4. **Hybrid Deterministic + ML Policy (`V7_E9`–`V7_E10`, `hybrid.py`):**
   - `V7_E9` restricts automatic rule overrides to `dev`-validated empirical rules (`precision >= 0.80`, `fires >= 5`).
   - `V7_E10` (`select_v7_hybrid_rules`) adds `sound_zero_fp` promotion (`CS_DEREF_IN_NULL_BRANCH`, promoted with override probability `0.80`), while preserving `V7_E6`'s `LogisticRegression` + isotonic calibration as the primary ML scorer (`v7_lo_N_20261207_124708`).

## 2. Binary Prediction Contract & Calibrated Confidence

- **Strict Binary Output (`calibration.py`):** Every successfully analyzed method receives **`BUG`** or **`CLEAN`** (`100%` coverage, `0` `UNCERTAIN` abstentions). Syntax-broken code returns explicit **`ANALYSIS_ERROR`**.
- **Validation-Only Thresholding (`calibrate_binary_threshold`) & Calibrated Confidence (`compute_validated_confidence`):**
  - `decision_threshold = 0.48` selected strictly on `v7.0.0` `dev` OOF predictions.
  - `bug_probability` comes from the rule override (`0.80` when `CS_DEREF_IN_NULL_BRANCH` triggers) or isotonic-calibrated `LogisticRegression`, while `confidence` combines distance from `decision_threshold` with validation-calibrated certainty without overriding the binary threshold decision.

---

## 3. `v8.0.0` Precision-Oriented ML Redesign (`2_SourceCode/bug_detector/ml/v8_experiments.py`)

In `v8.0.0`, deterministic rule overrides were removed from the prediction path so classification is driven solely by a genuine trained scikit-learn estimator selected on `v8.0.0` `dev` (`594` methods across `136` repositories, 5-fold `StratifiedGroupKFold`, `random_state=42`):

1. **Precision-Risk Structural Features (`2_SourceCode/bug_detector/features/precision_risk.py`):** Adds `26` `pr_*` features capturing unchecked nullable parameter/local dereference ratios, unresolved-symbol-adjusted structural risk, `using`/disposal coverage gaps, catch/exception protection ratios, and non-trivial code density.
2. **Feature Representation Sweep (`V8_E0`–`V8_E3`):** Compares `N` (`v7` baseline `596` features), `P` (anti-shortcut structural/semantic + `precision_risk`, no TF-IDF), `Q` (all 9 feature groups + `precision_risk`), and `R` (compact defect-semantic `102` features: `data_flow`, `defect_patterns`, `semantic`, `precision_risk`). Validation selected **`V8_E3_Compact_R`** (`OOF PR-AUC = 0.7300`, `ROC-AUC = 0.8243`).
3. **Model Family Sweep (`V8_E4`–`V8_E10` on `R`):** Evaluates `LogisticRegression`, `LinearSVC` (sigmoid-calibrated), `RandomForestClassifier`, `ExtraTreesClassifier`, `GradientBoostingClassifier`, `HistGradientBoostingClassifier`, and `SoftVotingEnsemble` (`ExtraTrees + GradientBoosting + LogisticRegression`).
4. **Probability Calibration & Wilson Lower-Bound Thresholding (`V8_E11`, `calibrate_precision_oriented_threshold`):**
   - Evaluates `none`, `sigmoid`, and `isotonic` calibration on `dev` OOF predictions.
   - Selects `decision_threshold` strictly on `dev` OOF by requiring the **95% Wilson lower confidence bound** of precision to be `>= 0.75` (`precision >= 0.80`, `recall >= 0.15`), maximizing recall within that verified region.
   - Selected champion: **`v8_ex_R_20261207_161830`** (`ExtraTreesClassifier`, `R`, `calibration=none`, **`decision_threshold = 0.695`**).
   - Running training & evaluation: `PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector run-v8-experiments`.
