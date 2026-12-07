# Final Implementation and Validation Report — CISE Project 2 (`v7.0.0`, Preserving `v5.0.0` & `v6.0.0`)

## A. Forensic Dataset Audit (`v6.0.0` -> `v7.0.0`)

A reproducible audit (`PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector audit-v6`, report in [forensic_dataset_audit_v6.json](3_TestResults/v7/forensic_dataset_audit_v6.json)) inspected all `4,707` methods across `351` repositories in `v6.0.0`:

- **Critical Regex Mislabeled-Null Bug Discovered (`filters.py`):** The string `r"\bif\s*\("` inside `_NULL_PATTERN_RE` caused `281 / 595` (`47.23%`) GitHub bug-fix pairs in `v6.0.0` containing `if (...)` + `null` anywhere in the diff to be mislabeled `NULL_DEREFERENCE` without an actual null-guard change, alongside `59` InferredBugs pairs failing strict null-guard verification, `72` UI/cosmetic commits, and `268` unspecific non-defect diffs.
- **Implemented `v7.0.0` Corrections (`1_Database/Datasets/v7/`):**
  - Removed `\bif\s*\(` from `_NULL_PATTERN_RE`, tightened UI/cosmetic and weak-diff exclusions in `filters.py`, enforced strict diff verification in `inferredbugs_ingestor.py` and `github_bugfix_collector.py`, and permanently excluded all `25` repositories from `real_world_eval_v6.0.0`.
  - Built **`v7.0.0`** (`csharp_bug_detection_v7.0.0.parquet`, SHA-256 `f93a7104072d496f...`): **`4,540`** valid methods (`1,792` `BUG`, `2,748` `CLEAN`, `323` repositories, `16,921` logged exclusions): `github_bugfix_commit` `1,555`, `github_post_fix` `1,555`, `verified_ordinary_clean` `514`, `verified_hard_negative` `442`, `inferredbugs_infersharp` `237`, `inferredbugs_post_fix` `237`. Categories: `NULL_DEREFERENCE` `668`, `LOGIC_OR_CORRECTNESS_DEFECT` `517`, `RESOURCE_LEAK` `202`, `BOUNDARY_OR_INDEX_ERROR` `174`, `EXCEPTION_HANDLING` `125`, `ASYNC_CONCURRENCY_DEFECT` `106`.
  - Built isolated **`real_world_eval_v7.0.0`** (`real_world_eval_v7.0.0.parquet`, SHA-256 `208869fc2c4b8e9a...`): Frozen across `25` unseen MSBuild repositories (`real_world_eval_v7_repos_manifest.json`), yielding **`520`** valid methods (`238` `BUG`, `282` `CLEAN` across `16` active repos; `2,472` exclusions; `9` GUI/small repos contributed `0` valid commits under strict filtering). Verified **`0`** repo, repo-lowercase, and `source_hash` overlap across `v7.0.0`, `real_world_eval_v6.0.0`, and `real_world_eval_v7.0.0`.

---

## B. Unified 5-Mode & Semantic-Aware Roslyn Architecture

Upgraded `2_SourceCode/RoslynPreprocessor/` to `Microsoft.CodeAnalysis.* 4.14.0` + `Microsoft.Build.Locator 1.9.1` (`.NET 9.0.321` SDK):

1. **Five Supported Analysis Scopes:** `standalone_method` (line-preserving synthetic class wrapper), `full_class` (class-level resource/field lifecycle + member interactions), `source_file` (`.cs`), `csproj` (`MSBuildWorkspace` + XML fallback), and `sln` (`MSBuildWorkspace` cross-project solution references).
2. **Semantic & `.NET` Analyzer Integration (`NetAnalyzerRunner.cs`, `SemanticExtractor.cs`, `ClassAnalyzer.cs`, `ProjectSolutionLoader.cs`):**
   - Loads `.NET 9.0.321` SDK `Microsoft.CodeAnalysis.NetAnalyzers.dll` & `Microsoft.CodeAnalysis.CSharp.NetAnalyzers.dll` (`CA2000`, `CA2213`, `CA2215`, `CA2200`, `CA2219`, `CA2002`, `CA2012`, `CA2008`, `CA2245`, `CA2022`) + compiler diagnostics (`CS8602`, `CS8604`, `CS8629`, `CS4014`, `CS1998`, `CS0162`, `CS0165`, `CS1717`, `CS1718`).
   - Extracts `26` `sem_*` semantic features (CFG block/edge/reachability metrics, nullable flow warnings, semantic `IDisposable` ownership & wrapper transfer like `new StreamReader(fs)`, class field reads/writes, internal caller/callee counts) plus explicit `analysis_context` (`semantic_level`, `msbuild_loaded`, `net_analyzers_available`, `project_references_resolved`, `unresolved_symbol_ratio`, `synthetic_wrapper_used`).
   - Adds `11` new deterministic rules (`CS_NULLABLE_FLOW_DEREF`, `CS_UNOBSERVED_ASYNC_TASK`, `CS_CA2000_RESOURCE_LEAK`, `CS_THROW_IN_FINALLY`, `CS_CLASS_UNDISPOSED_DISPOSABLE_FIELD`, `CS_CLASS_UNINITIALIZED_FIELD_DEREF`, `CS_EXACT_LENGTH_INDEX`, `CS_NEGATIVE_LITERAL_INDEX`, `CS_ASYNC_SYNC_OVER_ASYNC`, `CS_ASYNC_VOID_NON_HANDLER`, `CS_UNSAFE_LOCK_TARGET`, `CS_THROW_EX_CLOBBER`, `CS_EMPTY_CATCH_BLOCK`, `CS_DUPLICATE_CONDITION_OPERAND`, `CS_SELF_ASSIGNMENT`, `CS_IDENTICAL_IF_ELSE_BRANCH`, `CS_IGNORED_PURE_STRING_RETURN`) alongside the `7` `v6` rules.
   - **MSBuild Solution Benchmark ([msbuild_semantic_benchmark_v7.json](3_TestResults/v7/msbuild_semantic_benchmark_v7.json)):** `5/6` benchmark targets (`SampleSolution_fixture` + `4/5` real `.csproj` repos) loaded through `MSBuildWorkspace` (`unresolved_symbol_ratio` `0.000`–`0.230`); `1/5` fell back to `project_xml_fallback_partial_semantic`; `6/6` executed `NetAnalyzers`.

---

## C. Defect-Specific Classifiers, Hybrid Policy & Controlled `v7` Experiments

Controlled `5`-fold `StratifiedGroupKFold` experiments (`V7_E0`–`V7_E10`, [v7_experiments.csv](3_TestResults/v7/v7_experiments.csv)) were run strictly on `v7.0.0` `dev` (`3,385` methods across `242` repos):

- **Feature Groups:** `N` adds `26` `sem_*` semantic features onto `v6` group `M` (`lexical` + `ast` + `control_flow` + `data_flow` + `structural` + `defect_patterns` + `ast_patterns`); group `O` drops lexical TF-IDF (`AntiShortcut`).
- **Defect Specialists ([defect_specialists_v7.json](3_TestResults/v7/defect_specialists_v7.json)):** All `6` categories passed the `>= 40` positives & `>= 15` repos gate and trained calibrated specialist models + `LogisticRegression` meta-stacker (`V7_E8`, `0.5617` dev OOF ROC-AUC).
- **Hybrid Policy ([hybrid_rule_validation_v7.json](3_TestResults/v7/hybrid_rule_validation_v7.json)):** Strictly validated deterministic rules on `dev`; `0` rules met `>= 0.80` empirical dev precision on `>= 5` fires (`CS_LOCAL_RESOURCE_LEAK` achieved `65.22%`, `CS_NULLABLE_FLOW_DEREF` `47.27%`), while `CS_DEREF_IN_NULL_BRANCH` passed `sound_zero_fp` promotion (`dev` & real-world rule telemetry recorded separately).
- **Champion Model Selected:** **`v7_lo_N_20261207_124708`** (`V7_E10_Hybrid_SoundZeroFP_And_ValidatedRules`: `LogisticRegression` on full feature set `N` + `CS_DEREF_IN_NULL_BRANCH` override, `decision_threshold = 0.48`, `calibration_method = "isotonic"`, dev OOF Prec `0.4545`, Acc `0.5386`, Rec `0.5818`, ROC-AUC `0.5657`, PR-AUC `0.4726`).

---

## D. Evaluation Across Preserved Test Partitions & Unseen `real_world_eval_v7.0.0`

| Dataset Split | Scope | Acc | Prec | Rec | F1 | Spec | ROC-AUC | PR-AUC |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `v7.0.0` `independent_test` | `892` (`69` repos) | `51.23%` | `45.85%` | `59.03%` | `51.61%` | `45.09%` | `0.5429` | `0.4737` |
| `v7.0.0` `hard_negative_test` | `263` (`12` repos) | `53.61%` | — | — | — | `53.61%` | — | — |
| **`real_world_eval_v7.0.0`** | **`520` (`16` active repos)** | **`52.69%`** | **`48.53%`** | **`55.46%`** | **`51.76%`** | **`50.35%`** | **`0.5370`** | **`0.4946`** |

- **`inferredbugs_post_fix` Trajectory Across Versions (`independent_test` FPR):** `77.92%` (`v5.0.0`) -> `60.32%` (`v6.0.0`) -> **`39.66%`** (`23/58`, `v7.0.0`).
- **Frozen Unseen `real_world_eval_v7.0.0` Target Assessment (`100.00%` coverage, `0` `UNCERTAIN`):**
  - **Precision (`BUG`):** **`48.53%`** (95% CI `[42.47%, 54.55%]`) — `>= 75%` target **NOT MET** (`+10.98 pp` vs `v6` `37.55%`, different `v7` unseen repo split)
  - **Accuracy:** **`52.69%`** (95% CI `[48.27%, 57.31%]`) — `>= 75%` target **NOT MET**
  - **Recall (`BUG`):** **`55.46%`** (`132/238`, 95% CI `[49.37%, 62.03%]`) — `>= 50%` **MET**
  - **Confusion Matrix & Calibration:** `[[142, 140], [106, 132]]`, `FPR 49.65%`, `Brier 0.2601`, `ECE 0.0889`.
  - **Per-Source (`real_world_eval_v7`):** `github_bugfix_commit` Recall `55.46%`, `github_post_fix` Spec `46.64%` (`FPR 53.36%`), `verified_hard_negative` Spec `71.43%`, `verified_ordinary_clean` Spec `69.57%`.
  - **Per-Category Recall (`real_world_eval_v7`):** `ASYNC_CONCURRENCY_DEFECT` `77.78%` (`14/18`), `NULL_DEREFERENCE` `68.49%` (`50/73`), `BOUNDARY_OR_INDEX_ERROR` `60.00%` (`12/20`), `EXCEPTION_HANDLING` `50.00%` (`20/40`), `LOGIC_OR_CORRECTNESS_DEFECT` `42.11%` (`32/76`), `RESOURCE_LEAK` `36.36%` (`4/11`).

---

## E. Mandatory Binary Prediction Contract & Error Handling Confirmation

All `5` input modes (`standalone_method`, `full_class`, `source_file`, `csproj`, `sln`) in `predictor.py`, `cli.py`, and the 6-page Streamlit GUI return strict binary **`BUG`** or **`CLEAN`** (`100%` coverage, `uncertain_count = 0`) with `bug_probability`, validated `confidence`, `decision_threshold`, `model_version`, `analysis_mode`, `analysis_context`, `class_findings`, and `deterministic_findings`, returning explicit `ANALYSIS_ERROR` on syntax-broken C#.

---

## F. Preserved, Created, and Modified Files

- **Preserved Intact:** `1_Database/Datasets/{v5,v6}/*`, `3_TestResults/{v5,v6}/*`, `4_AppBuild/Models/{v5,v6}/*`, historical SQLite `v5.0.0`/`v6.0.0`/`real_world_eval_v6.0.0` rows.
- **Created (`v7.0.0`):** `2_SourceCode/RoslynPreprocessor/Extractors/{NetAnalyzerRunner,SemanticExtractor,ClassAnalyzer,ProjectSolutionLoader}.cs`, `2_SourceCode/bug_detector/db/migrations/003_v7_semantic_hybrid.sql`, `2_SourceCode/bug_detector/collection/{v7_dataset_audit,v7_dataset_builder}.py`, `2_SourceCode/bug_detector/features/semantic_features.py`, `2_SourceCode/bug_detector/ml/{defect_classifiers,v7_experiments}.py`, `2_SourceCode/Tests/fixtures/v7/*`, `2_SourceCode/Tests/test_v7_semantic_hybrid.py`, `1_Database/Datasets/v7/*`, `3_TestResults/v7/*`, `4_AppBuild/Models/v7/*`.
- **Modified (`v7.0.0`):** `RoslynPreprocessor.csproj` (`4.14.0` + `MSBuildLocator 1.9.1`), `Models/AnalysisModels.cs`, `Extractors/{DfgExtractor,CfgExtractor,StructuralExtractor,DefectPatternExtractor,MethodExtractor}.cs`, `Program.cs`, `config/{__init__,settings}.py`, `preprocessing/{models,roslyn_bridge}.py`, `features/{__init__,pipeline}.py`, `collection/{filters,inferredbugs_ingestor,github_bugfix_collector}.py`, `db/repository.py`, `ml/{__init__,calibration,hybrid,trainer,registry,predictor}.py`, `explainability/local_evidence.py`, `cli.py`, `2_SourceCode/gui/{app,pages/*}.py`, and all root + `5_Documentation/` docs.

---

## G. Verification Executed

- `dotnet build 2_SourceCode/RoslynPreprocessor/RoslynPreprocessor.csproj -c Release` -> `Build succeeded. 0 Warning(s), 0 Error(s)`.
- `PYTHONPATH=2_SourceCode .venv/bin/python -W default -m bug_detector init-db` -> exit `0`, `0` warnings.
- `.venv/bin/pytest 2_SourceCode/Tests/ -v` -> **`32 passed in 47.19s`** (`0` skipped, `0` warnings/failures).
- CLI `-W default` JSON smoke checks across `standalone_method`, `full_class`, `source_file`, `csproj`, `sln`, and `malformed_syntax.cs` -> all exit `0`, `STDERR_LEN=0`, expected `analysis_mode`, `semantic_level`, and strict binary/`ANALYSIS_ERROR` verdicts.

---

## H. Remaining Gaps & Honest Limitation Analysis

- The `>= 75%` Precision (`48.53%`) and `>= 75%` Accuracy (`52.69%`) targets on `100%`-coverage unseen commit-mined C# code remain **unmet** (`github_post_fix` FPR `53.36%`).
- Single-method static/semantic aggregate features cannot separate 1-line domain/API-contract bug fixes (e.g., DI registration, WPF/WinForms state transitions, driver `IoControl` payloads) from their immediate post-fix twin when extracted as standalone methods without repository-wide inter-procedural call-graph diffing or dynamic test execution.

---

<details>
<summary>Preserved v6.0.0 & v5.0.0 Historical Report Reference</summary>

## `v6.0.0` Summary (`3_TestResults/v6/`)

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

</details>
