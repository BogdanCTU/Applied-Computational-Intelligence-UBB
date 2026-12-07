# CISE Project 2 — Semantic-Aware Hybrid C# Bug Detection System (`v7.0.0`)

A modular, Roslyn-backed **Semantic-Aware Hybrid C# Bug Detection System** (`v7.0.0`, preserving `v5.0.0` and `v6.0.0` intact) supporting **5 input scopes**: standalone C# methods, full C# classes, `.cs` source files, `.csproj` projects, and `.sln` solutions. Every successfully analyzed method produces a strict binary verdict (**`BUG`** or **`CLEAN`**, `100%` coverage with zero `UNCERTAIN` abstention), plus confidence, feature attribution, and Roslyn/`NetAnalyzers` evidence (`ANALYSIS_ERROR` on syntax failures).

> **Preserved Baselines:** All `v5.0.0` and `v6.0.0` datasets (`1_Database/Datasets/{v5,v6}/`), models (`4_AppBuild/Models/{v5,v6}/`), results (`3_TestResults/{v5,v6}/`), and historical SQLite records remain untouched. See [VERSION_SUMMARY.md](VERSION_SUMMARY.md).

## Key Measured Results (`v7.0.0`)

- **Forensically Audited Dataset (`v7.0.0`):** Fixed `filters.py` `\bif\s*\(` regex bug affecting `281/595` GitHub null pairs in `v6.0.0` (`3_TestResults/v7/forensic_dataset_audit_v6.json`); built `v7.0.0` (`4,540` valid samples: `1,792` `BUG` / `2,748` `CLEAN`, `323` repos, `16,921` exclusions) and frozen `real_world_eval_v7.0.0` (`520` valid samples across `16` active of `25` unseen MSBuild repos, `0` overlap with `v5`/`v6`/`v7`/`real_world_eval_v6.0.0`).
- **Champion Model (`v7_lo_N_20261207_124708`):** `LogisticRegression` (Experiment `V7_E10_Hybrid_SoundZeroFP_And_ValidatedRules`, full feature set `N` adding `26` `sem_*` semantic features + hybrid sound-zero-FP rule `CS_DEREF_IN_NULL_BRANCH`, `decision_threshold = 0.48`, `100%` coverage):
  - **`v7.0.0` Independent Test (`892` methods, `69` repos):** Accuracy `51.23%`, Precision `45.85%`, Recall `59.03%`, ROC-AUC `0.5429`, `inferredbugs_post_fix` FPR reduced to **`39.66%`** (`23/58`, down from `60.32%` in `v6` and `77.92%` in `v5`).
  - **Frozen Unseen Real-World Evaluation (`real_world_eval_v7.0.0`, `520` methods, `16` active repos):**
    - **Precision (`BUG`):** **`48.53%`** (95% CI `[42.47%, 54.55%]`) — `>= 75%` target **not met**
    - **Accuracy:** **`52.69%`** (95% CI `[48.27%, 57.31%]`) — `>= 75%` target **not met**
    - **Recall (`BUG`):** **`55.46%`** (95% CI `[49.37%, 62.03%]`) — `>= 50%` **met**
    - **Coverage:** **`100.00%`** (`0` `UNCERTAIN`) — **met**
    - **F1:** `51.76%`, **Specificity:** `50.35%`, **ROC-AUC:** `0.5370`, **PR-AUC:** `0.4946`, CM `[[142, 140], [106, 132]]`
- **Verification:** `.NET 9.0` Roslyn Release build (`0` warnings/errors), `32/32` `pytest` tests passed, and CLI `-W default` checks passed across all 5 analysis modes + malformed syntax error guard.

## Quick Start

```bash
# 1. Build C# Roslyn Preprocessor (.NET 9.0 + MSBuildLocator + NetAnalyzers)
dotnet build 2_SourceCode/RoslynPreprocessor/RoslynPreprocessor.csproj -c Release

# 2. Apply additive SQLite v7 migration cleanly
PYTHONPATH=2_SourceCode .venv/bin/python -W default -m bug_detector init-db

# 3. Run full automated test suite (32 tests including v7 semantic/MSBuild/hybrid tests)
.venv/bin/pytest 2_SourceCode/Tests/ -v

# 4. Detect bugs across all 5 modes (strict binary BUG/CLEAN + ANALYSIS_ERROR on broken syntax)
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector detect --code "public int F(string? s) { return s.Length; }" --mode standalone_method --no-persist
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector detect 2_SourceCode/Tests/fixtures/v7/class_disposable_leak.cs --mode full_class --no-persist
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector detect 2_SourceCode/Tests/fixtures/v7/all_categories_buggy.cs --no-persist
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector detect 2_SourceCode/Tests/fixtures/v7/SampleSolution/AppService/AppService.csproj --no-persist
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector detect 2_SourceCode/Tests/fixtures/v7/SampleSolution/SampleSolution.sln --no-persist

# 5. Launch 6-page Streamlit GUI
.venv/bin/streamlit run app.py
```

## Documentation Index

- [Version Summary](VERSION_SUMMARY.md)
- [Executive Summary](SUMMARY_DOC.md)
- [Final Implementation & Validation Report](FINAL_IMPLEMENTATION_REPORT.md)
- [Forensic Dataset Audit (`v5` & `v6` -> `v7`)](5_Documentation/05_Evaluation/FORENSIC_DATASET_AUDIT.md)
- [System Architecture](5_Documentation/01_Architecture/SYSTEM_ARCHITECTURE.md)
- [Dataset Methodology](5_Documentation/02_Dataset/DATASET_METHODOLOGY.md) & [Data Collection Guide](5_Documentation/02_Dataset/DATA_COLLECTION_GUIDE.md)
- [Preprocessing & Feature Engineering](5_Documentation/03_PreprocessingAndFeatures/PREPROCESSING_AND_FEATURES.md)
- [ML Methodology & Training Guide](5_Documentation/04_MachineLearning/ML_METHODOLOGY_AND_TRAINING_GUIDE.md)
- [Experimental Results & Limitations](5_Documentation/05_Evaluation/EXPERIMENTAL_RESULTS_AND_LIMITATIONS.md)
- [Database Architecture](5_Documentation/06_Database/DATABASE_ARCHITECTURE.md), [DB Schema](1_Database/Schema/database_schema_v5.md), & [Dataset Schema](1_Database/Schema/dataset_schema_v5.md)
- [Installation & Config](5_Documentation/07_UserAndDeveloperGuide/INSTALLATION_AND_CONFIG.md), [User Guide](5_Documentation/07_UserAndDeveloperGuide/USER_GUIDE.md), & [Testing Guide](5_Documentation/07_UserAndDeveloperGuide/TESTING_GUIDE.md)
- [Academic Research Report](5_Documentation/08_AcademicReport/ACADEMIC_RESEARCH_REPORT.md)
