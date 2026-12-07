# Version Summary — CISE Project 2

## `v8.0.0` (Current) — Evidence-Verified Precision-Oriented ML Bug Classification System

- **Objective:** Redesign the ML data construction, feature pipeline, validation/calibration workflow, and manual evaluation infrastructure into a reliable **binary bug classification system for C# source code** (`BUG` or `CLEAN`; explicit `ANALYSIS_ERROR` on syntax failure; zero `UNCERTAIN` abstention), specifically targeting **`>= 75%` `BUG` precision** on manually verified evaluation sets.
- **Preservation:** All `v5.0.0`, `v6.0.0`, and `v7.0.0` datasets (`1_Database/Datasets/{v5,v6,v7}/`), trained models (`4_AppBuild/Models/{v5,v6,v7}/`), evaluation outputs (`3_TestResults/{v5,v6,v7}/`), and SQLite records remain completely intact. Both `real_world_eval_v6.0.0` (`25` repos) and `real_world_eval_v7.0.0` (`25` repos) are permanently excluded from all `v8` splits.
- **Architecture & Key Modules:**
  - **Strict Evidence Labeling (`collection/v8_evidence_verifier.py`):** Excludes UI/XAML/Form/Window/Demo/TestHarness paths and non-defect commits; requires method-level bound-symbol or Roslyn-signal defect evidence (null guard on dereferenced identifier, net `using`/`.Dispose()` increase for leak fixes, `catch` refinement, `async`/lock fixes) and verifies post-fix `CLEAN` twins against residual signals and subsequent bugfix commits on the same file. Companion methods without direct fix evidence (`1,254` in `v8.0.0`) are excluded instead of auto-labeled `BUG`.
  - **SQLite Provenance & Manual Evaluation Schema (`db/migrations/004_v8_provenance_and_manual_eval.sql`):** Adds `label_confidence`, `evidence_summary_json`, `manual_verification_status`, and `commit_message` to `dataset_samples`, plus `manual_annotations` and `manual_evaluations` tables. Never fabricates human verdicts (`100%` start `"pending"`).
  - **Dataset Builder (`collection/v8_dataset_builder.py`):**
    - **`v8.0.0`** (`1_Database/Datasets/v8/csharp_bug_detection_v8.0.0.{parquet,csv}`): Inspected `26,380` candidates, rejected `25,508`, retained **`872`** methods (`251` `BUG` [`28.78%`], `621` `CLEAN`) across **`184`** repositories (`83` GitHub bugfix, `58` InferSharp, `43` test-backed clean), `0` missing metadata fields, `0` cross-split/eval/near-duplicate leakage. Split into `dev` (`594` samples, `136` repos), `independent_test` (`189` samples, `38` repos), and `hard_negative_test` (`89` samples, `10` repos), plus chronological `temporal_train` (`199`) / `temporal_test` (`77`, `21` repos).
    - **`frozen_eval_v8.0.0`** (`1_Database/Datasets/v8/frozen_eval_v8.0.0.{parquet,csv}`): Locked across `30` unseen GitHub + `45` InferSharp repos (`frozen_eval_v8_repos_manifest.json`); inspected `5,859`, retained **`157`** methods (`42` `BUG`, `115` `CLEAN`) across **`23`** active repositories (`0` overlap with `v5`–`v8` or `rw6`/`rw7`). All `42` retained `BUG` methods in `frozen_eval_v8.0.0` come from `github_bugfix_commit` (`0` `inferredbugs_infersharp` survived filters).
  - **Precision-Oriented ML Pipeline (`features/precision_risk.py`, `ml/v8_experiments.py`, `ml/calibration.py`):**
    - Compares feature groups `N`, `P`, `Q`, and `R` plus `LogisticRegression`, `LinearSVC`, `RandomForestClassifier`, `ExtraTreesClassifier`, `GradientBoostingClassifier`, `HistGradientBoostingClassifier`, and `SoftVotingEnsemble` (`5`-fold `StratifiedGroupKFold` strictly on `dev`).
    - Selects champion strictly on `dev` OOF using **`calibrate_precision_oriented_threshold` with 95% Wilson lower precision bound `>= 0.75`**.
    - Selected champion: **`v8_ex_R_20261207_161830`** (`V8_E7_ExtraTrees`, compact `R` = `102` features across `data_flow`, `defect_patterns`, `semantic`, `precision_risk`; `calibration=none`; **`decision_threshold = 0.695`**). No deterministic rule overrides replace the ML model.
- **Measured Evaluation Results (`3_TestResults/v8/`):**
  - **`dev` Nested 5-Fold Repo-Grouped OOF (`594` methods, `136` repos):** Precision **`0.8554`** (`95% CI [0.7683, 0.9275]`), Recall `0.3737`, Accuracy `0.7795`, F1 `0.5201`, Specificity `0.9703`, FPR `0.0297`, ROC-AUC `0.8243`, PR-AUC `0.7300`, CM `[[392, 12], [119, 71]]`, `83` predicted `BUG`, Paired Precision `0.8824`.
  - **`independent_test` (`189` methods, `38` unseen repos):** Precision **`0.7586`** (`22 TP / 7 FP`, `95% CI [0.6000, 0.9167]`), Recall `0.3607`, Accuracy `0.7566`, F1 `0.4889`, Specificity `0.9453`, FPR `0.0547`, ROC-AUC `0.7971`, PR-AUC `0.7001`, CM `[[121, 7], [39, 22]]`, `29` predicted `BUG`, Paired Precision `0.8261`.
  - **`hard_negative_test` (`89` clean/complex methods, `10` unseen repos):** Specificity **`1.0000`** (`0` FPs out of `89`).
  - **`temporal_test` (`77` chronological methods, `21` repos):** Precision **`0.8966`** (`26 TP / 3 FP`), Recall `0.5417`, Specificity `0.8966`, ROC-AUC `0.8294`, PR-AUC `0.8502`, Paired Precision `0.8421` (`13` `BUG->CLEAN`, `0` `CLEAN->BUG`).
  - **Locked `frozen_eval_v8.0.0` (`157` methods, `23` unseen repos):** Precision **`0.6154`** (`8 TP / 5 FP`, `95% CI [0.3636, 0.8750]`), Recall `0.1905`, Accuracy `0.7516`, F1 `0.2909`, Specificity `0.9565`, FPR `0.0435`, ROC-AUC `0.8325`, PR-AUC `0.6101`, CM `[[110, 5], [34, 8]]`, `13` predicted `BUG` (4 of 5 FPs are `github_post_fix`, `1` `verified_hard_negative`, `0` `verified_ordinary_clean`; pure-GitHub `NULL_DEREFERENCE` recall is `9.38%`).
- **Manual Academic Evaluation & Verification Status:**
  - Exported `38`-item review pack (`13` predicted `BUG` + `25` sampled `CLEAN`) to `3_TestResults/v8/academic_manual_evaluation_pack.{csv,json}` and `academic_manual_evaluation_guide.md`, supported via CLI (`export-manual-eval`, `score-manual-eval`) and Streamlit `Manual Evaluation` page.
  - Current `score-manual-eval` status: **`PENDING_MANUAL_REVIEW`** (`0` manually verified `BUG` verdicts; awaiting professor inspection).
- **Execution Workflow, Dependencies, Tests, Limitations & Pending Work:**
  - Python `3.13` (`.venv`), explicit dependencies in [`requirements.txt`](file:///Users/stefanapopa/Documents/8%29%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2/requirements.txt) (added `scipy>=1.14.0`, `pyarrow>=17.0.0`).
  - CLI (`detect` with `--batch-dir` and `--output`, `build-v8-dataset`, `run-v8-experiments`, `export-manual-eval`, `score-manual-eval`, `export-annotations`, `import-annotations`) and Streamlit GUI (`7` pages including `Manual Evaluation`).
  - **Tests:** `41` passed, `0` failed, `0` skipped via `.venv/bin/pytest 2_SourceCode/Tests/ -v`.
  - **Limitations & Pending Work:** (1) Professor verification of the `38`-item evaluation pack is pending; (2) `frozen_eval_v8.0.0` automated precision is `61.54%` (`8/13`) vs `>= 75%` on `dev` (`85.54%`), `independent_test` (`75.86%`), and `temporal_test` (`89.66%`); (3) Recall is conservative (`19%`–`37%`) at `thr = 0.695`, especially on subtle single-line GitHub `NULL_DEREFERENCE` fixes without full solution context.

---

## `v7.0.0` (Preserved) — Semantic-Aware Hybrid C# Bug Detection System

- **Objective:** Upgrade `v6.0.0` from isolated single-file method classification to a semantic-aware, multi-scope C# bug detection system supporting **5 input modes** (`standalone_method`, `full_class`, `source_file`/`.cs`, `.csproj`, and `.sln`) with Roslyn `Compilation`, `SemanticModel`, nullable flow, CFG/DFG, `.NET 9.0.321` `NetAnalyzers`, defect-category specialists, an explicit hybrid policy, and strict Section 9 binary output (`BUG` / `CLEAN`, `100%` coverage, `ANALYSIS_ERROR` on broken syntax).
- **Preservation:** All `v5.0.0` and `v6.0.0` datasets (`1_Database/Datasets/{v5,v6}/`), models (`4_AppBuild/Models/{v5,v6}/`), results (`3_TestResults/{v5,v6}/`), fixtures, and historical SQLite records remain untouched; `25` repos of `real_world_eval_v6.0.0` are permanently excluded from all `v7` training and evaluation.
- **Forensic Audit of `v6.0.0` (`3_TestResults/v7/forensic_dataset_audit_v6.json`):**
  - Identified `\bif\s*\(` regex bug in `filters.py` that mislabeled `281/595` (`47.2%`) GitHub `NULL_DEREFERENCE` methods (`== null`, `is null`, `!= null`) whenever `if (...)` existed, plus `59` InferredBugs null pairs lacking a true null-guard change, `72` UI/cosmetic commits, and `268` unspecific non-defect diffs across `4,707` `v6.0.0` methods (`351` repos).
- **Datasets (`1_Database/Datasets/v7/`):**
  - **`v7.0.0` (`csharp_bug_detection_v7.0.0.parquet`):** `4,540` valid samples (`1,792` `BUG`, `2,748` `CLEAN`) across `323` repositories (`16,921` exclusions logged): `github_bugfix_commit` `1,555`, `github_post_fix` `1,555`, `verified_ordinary_clean` `514`, `verified_hard_negative` `442`, `inferredbugs_infersharp` `237`, `inferredbugs_post_fix` `237`. Partitioned into `dev` (`3,385`, `242` repos), `independent_test` (`892`, `69` repos), and `hard_negative_test` (`263`, `12` repos).
  - **`real_world_eval_v7.0.0` (`real_world_eval_v7.0.0.parquet`):** Frozen across `25` unseen MSBuild repositories (`real_world_eval_v7_repos_manifest.json`, `0` overlap with `v5`/`v6`/`v7.0.0`/`real_world_eval_v6.0.0`), yielding `520` valid samples (`238` `BUG`, `282` `CLEAN`) across `16` active repositories (`2,472` exclusions).
- **Semantic Roslyn & Hybrid Upgrades:**
  - Upgraded `RoslynPreprocessor` to `Microsoft.CodeAnalysis.* 4.14.0` + `Microsoft.Build.Locator 1.9.1`, adding `NetAnalyzerRunner.cs` (`.NET 9.0.321` `NetAnalyzers`), `SemanticExtractor.cs` (`26` `sem_*` features), `ClassAnalyzer.cs` (class-level field lifecycle + member interaction metrics), `ProjectSolutionLoader.cs` (`MSBuildWorkspace` with XML fallback), line-preserving `standalone_method` synthetic wrapper, and `11` new deterministic rules.
  - Added defect-specific specialist suite (`DefectSpecialistSuite`: all `6` categories met `>= 40` positives & `>= 15` repos gate) and `select_v7_hybrid_rules` (promoting `CS_DEREF_IN_NULL_BRANCH` via `sound_zero_fp`).
- **Selected Champion & Controlled Experiments (`3_TestResults/v7/v7_experiments.csv`):**
  - Champion across `V7_E0`–`V7_E10` (`5`-fold `StratifiedGroupKFold` on `dev`): **`v7_lo_N_20261207_124708`** (`V7_E10_Hybrid_SoundZeroFP_And_ValidatedRules`, `LogisticRegression` over full feature group `N` + `CS_DEREF_IN_NULL_BRANCH` rule override, `decision_threshold = 0.48`, `calibration_method = "none"`, `defect_specialists = None`).
- **Honest Measured Results:**
  - `v7.0.0` `independent_test` (`892` methods, `69` repos): Accuracy `51.23%`, Precision `45.85%`, Recall `59.03%`, F1 `51.61%`, ROC-AUC `0.5429`, PR-AUC `0.4737`, CM `[[225, 274], [161, 232]]`; `inferredbugs_post_fix` FPR reduced further to **`39.66%`** (`23/58`).
  - `v7.0.0` `hard_negative_test` (`263` methods, `12` repos): Specificity `53.61%` (`141/263`).
  - Unseen `real_world_eval_v7.0.0` (`520` methods, `16` active repos, `100.00%` coverage):
    - **Precision (`BUG`):** **`48.53%`** (95% CI `[42.47%, 54.55%]`) — `>= 75%` target **NOT MET**
    - **Accuracy:** **`52.69%`** (95% CI `[48.27%, 57.31%]`) — `>= 75%` target **NOT MET**
    - **Recall (`BUG`):** **`55.46%`** (`132/238`, 95% CI `[49.37%, 62.03%]`) — `>= 50%` **MET**
    - **Coverage:** **`100.00%`** (`520/520`, `0` `UNCERTAIN`) — **MET**
    - **F1 / Specificity / FPR / ROC-AUC / PR-AUC:** `51.76%` / `50.35%` / `49.65%` / `0.5370` / `0.4946`; CM `[[142, 140], [106, 132]]`.
  - **MSBuild Solution Benchmark (`3_TestResults/v7/msbuild_semantic_benchmark_v7.json`):** `5/6` fixtures/repos loaded via `MSBuildWorkspace` (`1` fell back to `project_xml_fallback_partial_semantic`), `6/6` executed `.NET 9.0` `NetAnalyzers`.
- **`v7.0.0` Diagnostic Audit & Next Research Direction ([V7_DIAGNOSTIC_AUDIT_AND_RESEARCH_DIRECTION.md](5_Documentation/05_Evaluation/V7_DIAGNOSTIC_AUDIT_AND_RESEARCH_DIRECTION.md)):**
  - **Root Causes Identified:** (1) `86.13%` (`205/238`) of `real_world_eval_v7.0.0` and `92.54%` (`310/335`) of `independent_test` GitHub pre/post-fix pairs receive identical verdicts (`mean Δp = +0.0071`), vs. `12:0` (`82.1%` rank) on static-analyzer-verified `InferredBugs` `RESOURCE_LEAK` pairs; (2) `86.77%` of `v7.0.0` and `100%` of `real_world_eval_v7` `BUG` labels are commit-inferred (`46.2%` from multi-method commits, `25.2%` UI/XAML, plus `19.2%`–`72.7%` diff-regex noise across categories; manual inspection of `18` `rw7` pairs found only `1/18` unambiguously method-local); (3) `100%` of `v7.0.0`/`rw7` dataset methods ran without MSBuild (`75.8%`–`79.7%` unresolved types; `CA2000`/`CA2213`/`CS4014` inactive; `rw7` FPR rises from `36.51%` to `66.07%` when `unresolved_symbol_ratio >= 0.50`); (4) linear classifier shortcuts split commit-touched methods from test-backed clean methods rather than buggy vs. fixed versions, and `CS_DEREF_IN_NULL_BRANCH` fired `0` times on test/eval; (5) category specialists learn topic vocabulary rather than missing guards (`< 0.50` pair-matched ROC on `5/6` categories except `RESOURCE_LEAK`).
  - **Recommended Next Scope (`v8.0.0` Proposal — Not Implemented):** Pivot away from commit-inferred broad multi-category binary classification to a **narrow, MSBuild-compiled, span-anchored hybrid detector** scoped strictly to **`RESOURCE_LEAK`** and **`NULL_DEREFERENCE`**, combining deterministic Roslyn/`NetAnalyzers` rules with ML false-positive filtering and validated on a **manually adjudicated, AST-diff-verified** MSBuild benchmark.

---

## `v6.0.0` (Preserved) — Precision-Oriented Binary C# ML Bug Detector (`2026-12-05`)

- **Objective:** Eliminate dataset contamination found in `v5.0.0`, enforce a strict binary prediction contract (`BUG` or `CLEAN` with `100%` coverage and zero `UNCERTAIN` abstention), improve Roslyn defect-pattern features, optimize decision thresholding for precision on validation data only, and evaluate once on a locked 25-repository unseen real-world holdout.
- **Forensic Audit of `v5.0.0` (`3_TestResults/v6/forensic_dataset_audit_v5.json`):**
  - Identified why `v5.0.0` `inferredbugs_post_fix` suffered `77.92%` FPR: `22.51%` (`308/1,368`) were test/demo/mock files, `113` complete pairs were InferSharp ownership-transfer FPs (`return` / `this.`), `492` resource-leak pairs lacked any disposal fix, `159` null pairs lacked any null-guard fix, `28` extracted the wrong overload, and `533` pairs were orphaned half-pairs.
- **Dataset Improvements (`1_Database/Datasets/v6/`):**
  - **`v6.0.0`:** `4,707` verified methods (`1,509` `BUG` [`32.06%`], `3,198` `CLEAN` [`67.94%`]) across `351` repositories (`192` InferredBugs, `89` GitHub bug-fix, `70` clean production including both `verified_hard_negative` and `verified_ordinary_clean`), zero orphaned pairs, zero test-code contamination.
  - **`real_world_eval_v6.0.0`:** Locked holdout of `1,067` methods (`347` `BUG`, `720` `CLEAN`) across `25` completely unseen C# repositories (`0` overlap with `v5.0.0` and `v6.0.0`).
- **Roslyn & Feature Upgrades:**
  - Fixed `DfgExtractor.cs` `using` double-counting and added ownership-escape tracking (`return v`, field assignment, collection `.Add(v)`).
  - Added `DefectPatternExtractor.cs` (`20` order-aware features + `7` guarded deterministic rules) and AST parent-child patterns (`AstExtractor.ExtractAstPatterns`).
- **Model, Thresholding & Hybrid Policy:**
  - Champion selected strictly on validation grouped CV: `v6_ra_J_20261205_194031` (`RandomForestClassifier`, Experiment `J`, `556` features, binary `decision_threshold = 0.415`, `calibration_method = "none"`, `0` deterministic rules promoted at `>= 0.80` dev precision gate).
  - Strict binary output (`BUG` or `CLEAN`, `bug_probability`, `confidence`, `decision_threshold`, `model_version`) across predictor, CLI, and Streamlit GUI, preserving `ANALYSIS_ERROR` on broken syntax.
- **Honest Measured Results:**
  - `v6.0.0` `independent_test` (`1,028` methods, `75` repos): Accuracy `59.53%` (vs `54.33%` in `v5.0.0`), Precision `43.01%`, Recall `56.98%`, ROC-AUC `0.6183` (vs `0.5848`), `inferredbugs_post_fix` FPR reduced from `77.92%` to `60.32%`.
  - Locked unseen `real_world_eval_v6.0.0` (`1,067` methods, `25` repos, `100%` coverage): **Precision `37.55%`** (95% CI `[32.92%, 42.11%]`), **Accuracy `56.23%`** (95% CI `[53.23%, 59.14%]`), Recall `52.16%`, F1 `43.67%`, FPR `41.81%`, ROC-AUC `0.5763`, PR-AUC `0.3777`, CM `[[419, 301], [166, 181]]`.
  - **Target Status:** The `>= 75%` Precision and `>= 75%` Accuracy targets were **not met** on 100%-coverage unseen real-world code because pre-fix vs. 1-line-patched post-fix methods remain near-twins in static method-level feature space and domain/API-contract bugs cannot be seen without inter-procedural/project context.

---

## `v5.0.0` (Preserved Baseline) — Method-Level C# ML Bug Detector (`2026-11-26`)

- Replaced legacy `v1`–`v4` class-level risk scoring with `.NET 9.0` Roslyn method-level parsing, `536` features (`lexical`, `ast`, `control_flow`, `data_flow`, `structural`), `5,275` methods across `637` repos, and 3-way `BUG`/`CLEAN`/`UNCERTAIN` thresholding (`rf_I_v5.0.0_20261126_150933`).
- Preserved intact in `1_Database/Datasets/v5/`, `3_TestResults/v5/`, `4_AppBuild/Models/v5/`, and `v5.0.0` rows in `1_Database/SQLite/bug_detector_v5.db`.
- Baseline Independent Test (`1,132` methods, `137` repos): Accuracy `54.33%`, Precision `50.28%`, Recall `68.33%`, F1 `57.93%`, ROC-AUC `0.5848`, `inferredbugs_post_fix` FPR `77.92%` (`48.85%` `UNCERTAIN` rate).

---

## `v1`–`v4` (Archived Legacy)

- Prior class-level complexity / SZZ risk-scoring prototypes, superseded by `v5.0.0`.
