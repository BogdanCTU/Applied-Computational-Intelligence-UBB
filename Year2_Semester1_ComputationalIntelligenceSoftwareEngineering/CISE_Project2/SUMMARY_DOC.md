# Project Summary — CISE Bug Detector (`v6.0.0`)

## Objective
Improve the `v5.0.0` method-level **Machine Learning-Based C# Source-Code Bug Detection System** through a forensic dataset audit, dataset corrections, order-aware Roslyn defect features, precision-oriented binary thresholding (`BUG` vs. `CLEAN` with `100%` coverage and zero `UNCERTAIN` abstention), and single-pass evaluation on `25` locked unseen real-world repositories.

## Implemented System (`v6.0.0`, preserving `v5.0.0`)
1. **Forensic Audit & Cleaned Dataset (`1_Database/Datasets/v6/`):** Audited `v5.0.0` (`3_TestResults/v6/forensic_dataset_audit_v5.json`) and built `v6.0.0` (`4,707` verified methods across `351` repos) plus a locked unseen `25`-repo holdout `real_world_eval_v6.0.0` (`1,067` methods: `347` `BUG`, `720` `CLEAN`).
2. **Upgraded Roslyn Preprocessor (`2_SourceCode/RoslynPreprocessor/`):** Fixed `using` double-counting and added ownership-escape tracking in `DfgExtractor.cs`, AST parent-child patterns in `AstExtractor.cs`, and `20` order-aware defect pattern metrics + `7` guarded deterministic checks in `DefectPatternExtractor.cs`.
3. **Binary Calibration, Hybrid Policy & Controlled Experiments (`2_SourceCode/bug_detector/ml/`):** Validation-only binary threshold calibration (`decision_threshold = 0.415`), `95%` bootstrap CIs, hybrid rule gating (`>= 0.80` dev precision required), and controlled experiments `E0`–`E6` selecting `v6_ra_J_20261205_194031` (`RandomForestClassifier`).
4. **Binary CLI & GUI Integration (`app.py`, `2_SourceCode/gui/`, `cli.py`):** Outputs strictly `BUG` or `CLEAN` (plus `bug_probability`, `confidence`, `decision_threshold`, `model_version`) with `ANALYSIS_ERROR` on syntax errors and no `UNCERTAIN` class.
5. **Measured Unseen Real-World Performance:** On `real_world_eval_v6.0.0` (`1,067` methods, `25` repos, `100%` coverage), Precision is `37.55%` and Accuracy is `56.23%` (targets `>= 75%` not met; honest root-cause analysis and next steps documented in [FINAL_IMPLEMENTATION_REPORT.md](FINAL_IMPLEMENTATION_REPORT.md)).
