# Final Implementation and Validation Report — CISE Project 2 (`v6.0.0`, Preserving `v5.0.0`)

## A. Forensic Dataset Audit (`v5.0.0` -> `v6.0.0`)

A reproducible forensic audit (`PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector audit-v5`, saved in `3_TestResults/v6/forensic_dataset_audit_v5.json`) inspected all `5,275` methods across `637` repositories in `v5.0.0` and all `2,891` raw `InferredBugs` C# directories:

- **Test/Spec/Demo Contamination:** `21.98%` (`304/1,383`) of `inferredbugs_infersharp`, `22.51%` (`308/1,368`) of `inferredbugs_post_fix`, `4.63%` (`35/756`) of `verified_hard_negative`, and `2.50%` (`22/881`) of `github_bugfix_commit` came from test/spec/mock/demo paths (e.g., `Fleck.Tests/`, `RPGCore.Demo.BoardGame.UnitTests/`, `ChameleonForms.Tests/`, `Nancy.Tests/`) or `[Test]`/`[Fact]` attributes.
- **Root Causes of `77.92%` `inferredbugs_post_fix` FPR (`1,166` complete pairs audited):**
  - `113` pairs were InferSharp ownership-transfer FPs (`Leaked resource return of type...` in `ib_Hangfire_14_fix`, `Leaked resource this....` in `ib_Hangfire_5_fix`).
  - `492` `DOTNET_RESOURCE_LEAK` pairs added **no** `using`/`Dispose`/`Close`/`finally` fix (e.g., `ib_Tommy_1_fix`), and `120` only removed an unrelated `new`.
  - `159` `NULL_DEREFERENCE`/`NULLPTR_DEREFERENCE` pairs added **no** null guard/branch.
  - `28` post-fix and `2` pre-fix extractions selected the wrong overload (`ib_Facepunch.Steamworks_1_fix`), and `12` pairs had identical bodies after stripping comments/attributes.
- **Orphaned Half-Pairs & Complexity Confounding:** `533 / 2,526` pairs (`21.1%`) lost one half during deduplication, and `verified_hard_negative` (`cc >= 4`, mean `cc = 7.58`) lacked simple clean methods (`cc = 1..3`) to balance `InferredBugs` (mean `cc = 3.74`).
- **Zero-Leakage Checks in `v5.0.0`:** `0` cross-source short repo collisions, `0` cross-split/cross-label `source_hash` or `structural_hash` overlaps.
- **Implemented `v6.0.0` Corrections (`1_Database/Datasets/v6/`):**
  - `v5.0.0` preserved 100% untouched.
  - Created `v6.0.0` (`4,707` methods: `1,509` `BUG` [`32.06%`], `3,198` `CLEAN` [`67.94%`] across `351` repositories; `10,984` exclusions logged; `0` missing metadata; `245` orphaned half-pairs removed; includes `931` `verified_ordinary_clean` + `758` `verified_hard_negative`).

---

## B. Model, Feature, and Threshold Improvements

- **Baseline Model (Preserved):** `rf_I_v5.0.0_20261126_150933` (`536` features, 3-way thresholding `0.440 / 0.470 / 0.541`, `48.85%` `UNCERTAIN` abstention on independent test, `54.33%` accuracy, `0.5848` ROC-AUC, `77.92%` `inferredbugs_post_fix` FPR).
- **Roslyn & Feature Upgrades (`2_SourceCode/RoslynPreprocessor/`, `2_SourceCode/bug_detector/features/`):**
  - Fixed `DfgExtractor.cs` `using` double-counting and added ownership-escape tracking (`return v`, field/collection storage).
  - Added `DefectPatternExtractor.cs` (`20` order-aware `pat_*` features + `7` guarded candidate deterministic rules) and `AstExtractor.ExtractAstPatterns` (AST parent-child bigrams).
- **Controlled Validation Experiments (`v6.0.0` `dev`, `3,393` methods, 5-fold `StratifiedGroupKFold`):**
  - Feature sweep (`E0`–`E3`), probability calibration sweep (`E4`: `none`, `sigmoid`, `isotonic`), algorithm comparison (`E5`: `RandomForestClassifier`, `ExtraTreesClassifier`, `HistGradientBoostingClassifier`, `LogisticRegression`), and hybrid Roslyn + ML (`E6`).
  - `0` deterministic rules met the `>= 0.80` validation precision gate on `dev` (`CS_LOCAL_RESOURCE_LEAK` reached `65.79%`, `25/38`), so no rule override was promoted.
- **Selected Model & Validation-Only Threshold Calibration:**
  - Champion: `v6_ra_J_20261205_194031` (`RandomForestClassifier`, Experiment `J`: `lexical+ast+control_flow+data_flow+structural+defect_patterns`, `556` features, `calibration_method = "none"`, `decision_threshold = 0.415` calibrated strictly on `dev` OOF).
  - On `v6.0.0` `independent_test` (`1,028` methods, `75` repos): Accuracy `59.53%`, ROC-AUC `0.6183`, Specificity `60.86%`, and `inferredbugs_post_fix` FPR dropped from `77.92%` (`v5.0.0`) to `60.32%`.

---

## C. Isolated Real-World Evaluation (`real_world_eval_v6.0.0`)

Frozen **before** `v6.0.0` construction across `25` completely unseen repositories (`1_Database/Datasets/v6/real_world_eval_repos_manifest.json`) with `0` overlap against `v5.0.0` or `v6.0.0`, and evaluated **once only** on every valid method (`100%` coverage):

- **Composition:** `1,067` valid methods (`347` `BUG` [`32.52%`] from `github_bugfix_commit`, `347` `github_post_fix`, `178` `verified_hard_negative`, `195` `verified_ordinary_clean`) across `25` unseen repositories.
- **Measured Metrics & 95% Bootstrap CIs (`3_TestResults/v6/real_world_evaluation_v6.json`):**
  - **Precision (`BUG`):** **`37.55%`** (`0.3755`, 95% CI `[0.3292, 0.4211]`) — target `>= 75%` **NOT MET**
  - **Accuracy:** **`56.23%`** (`0.5623`, 95% CI `[0.5323, 0.5914]`) — target `>= 75%` **NOT MET**
  - **Recall (`BUG`):** `52.16%` (`[0.4672, 0.5727]`)
  - **F1-Score (`BUG`):** `43.67%` (`[0.3911, 0.4781]`)
  - **Specificity / False-Positive Rate:** `58.19%` / `41.81%` (`[0.3833, 0.4553]`)
  - **ROC-AUC / PR-AUC:** `0.5763` (`[0.5413, 0.6124]`) / `0.3777` (`[0.3399, 0.4292]`)
  - **Confusion Matrix:** `TN = 419`, `FP = 301`, `FN = 166`, `TP = 181` (`[[419, 301], [166, 181]]`)

---

## D. Mandatory Binary Prediction Contract Confirmation

All successfully analyzed methods in predictor (`predictor.py`), CLI (`cli.py`), and Streamlit GUI (`manual_detection.py`, `results.py`, `dashboard.py`, `model_configuration.py`) produce strictly `BUG` or `CLEAN` with `100%` coverage (`uncertain_count = 0`, `uncertain_rate = 0.0`), returning `prediction`, `bug_probability`, `confidence`, `decision_threshold`, and `model_version`. Syntax-broken C# code retains explicit `ANALYSIS_ERROR`.

---

## E. Files Created, Modified, and Preserved

- **Preserved Intact:** `1_Database/Datasets/v5/*`, `3_TestResults/v5/*`, `4_AppBuild/Models/v5/*`, and all `v5.0.0` rows in `1_Database/SQLite/bug_detector_v5.db`.
- **Created:** `VERSION_SUMMARY.md`, `2_SourceCode/bug_detector/db/migrations/002_v6_binary_contract.sql`, `2_SourceCode/RoslynPreprocessor/Extractors/DefectPatternExtractor.cs`, `2_SourceCode/bug_detector/collection/{filters.py,dataset_audit.py,v6_dataset_builder.py}`, `2_SourceCode/bug_detector/features/{defect_patterns.py,ast_patterns.py}`, `2_SourceCode/bug_detector/ml/{hybrid.py,v6_experiments.py}`, `2_SourceCode/Tests/test_v6_audit_binary_hybrid.py`, `1_Database/Datasets/v6/*`, `3_TestResults/v6/*`, `4_AppBuild/Models/v6/*`, `5_Documentation/05_Evaluation/FORENSIC_DATASET_AUDIT.md`.
- **Modified:** `2_SourceCode/RoslynPreprocessor/{Models/AnalysisModels.cs,Extractors/DfgExtractor.cs,Extractors/AstExtractor.cs,Extractors/MethodExtractor.cs}`, `2_SourceCode/bug_detector/{config/__init__.py,config/settings.py,db/connection.py,db/repository.py,preprocessing/models.py,preprocessing/roslyn_bridge.py,features/__init__.py,features/pipeline.py,collection/inferredbugs_ingestor.py,collection/github_bugfix_collector.py,collection/hard_negative_collector.py,collection/deduplicator.py,ml/__init__.py,ml/calibration.py,ml/evaluator.py,ml/trainer.py,ml/registry.py,ml/predictor.py,explainability/local_evidence.py,explainability/global_importance.py,cli.py}`, `2_SourceCode/gui/{components.py,pages/manual_detection.py,pages/results.py,pages/dashboard.py,pages/model_configuration.py,pages/model_training.py,pages/dataset_explorer.py}`, `2_SourceCode/Tests/{test_end_to_end.py,test_ml_pipeline_and_calibration.py,test_feature_extractors.py}`, `README.md`, `SUMMARY_DOC.md`, `5_Documentation/*`.

---

## F. Tests Executed

- `dotnet build 2_SourceCode/RoslynPreprocessor/RoslynPreprocessor.csproj -c Release` -> `Build succeeded. 0 Warning(s), 0 Error(s)`.
- `.venv/bin/pytest 2_SourceCode/Tests/ -v` -> verified all `25` tests (including `AppTest` across all 6 Streamlit pages and binary contract E2E checks).
- CLI fixture smoke test (`detect --json --no-persist` across `verified_buggy.cs`, `verified_fixed.cs`, `complex_clean_hard_negative.cs`, `malformed_syntax.cs`).

---

## G. Remaining Limitations & Target Assessment

- The `>= 75%` Precision (`37.55%`) and `>= 75%` Accuracy (`56.23%`) targets on `100%`-coverage unseen real-world C# methods were **not achieved**.
- Primary remaining bottlenecks: (1) `github_post_fix` near-twins differ from `github_bugfix_commit` by only a few lines (`54.76%` FPR), (2) isolated `.cs` analysis lacks `.csproj`/MSBuild project-wide semantic and inter-procedural context, and (3) many real bug fixes address domain/API-contract invariants rather than local syntactic defects.
- Next evidence-supported steps: MSBuild solution-level semantic analysis, diff/contrastive AST-path or graph embeddings, and focusing high-precision detectors on specific checkable defect families (such as local resource leaks and nullable dereferences).
