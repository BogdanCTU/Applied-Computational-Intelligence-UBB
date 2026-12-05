# CISE Project 2 — Precision-Oriented Binary C# ML Bug Detector (`v6.0.0`)

A modular, Roslyn-backed **Machine Learning C# Source-Code Bug Detection System** (`v6.0.0`, preserving `v5.0.0` intact) that analyzes `.cs` source files at the method level and produces a strict binary verdict (**`BUG`** or **`CLEAN`**, `100%` coverage with no `UNCERTAIN` abstention) plus explicit **`ANALYSIS_ERROR`** on malformed C# syntax.

> **Preserved Baseline:** All `v5.0.0` datasets (`1_Database/Datasets/v5/`), models (`4_AppBuild/Models/v5/`), results (`3_TestResults/v5/`), and SQLite records remain untouched. See [VERSION_SUMMARY.md](VERSION_SUMMARY.md).

## Key Measured Results (`v6.0.0`)

- **Forensically Cleaned Dataset (`v6.0.0`):** `4,707` valid methods (`1,509` `BUG` [`32.06%`] / `3,198` `CLEAN` [`67.94%`]) across `351` repositories (`192` verified InferredBugs, `89` GitHub bug-fix, `70` clean production including both complex hard negatives and ordinary clean methods), after excluding `10,984` contaminated, non-fix, test/demo, or orphaned records.
- **Champion Model (`v6_ra_J_20261205_194031`):** `RandomForestClassifier` (Experiment `J`, `556` features adding `20` order-aware Roslyn defect patterns; validation-calibrated binary `decision_threshold = 0.415`; `100%` coverage):
  - **`v6.0.0` Independent Test (`1,028` methods, `75` unseen repos):** Accuracy `59.53%` (up from `54.33%` in `v5.0.0`), Precision `43.01%`, Recall `56.98%`, ROC-AUC `0.6183` (up from `0.5848`), `inferredbugs_post_fix` FPR reduced from `77.92%` (`v5.0.0`) to `60.32%`.
  - **Locked Unseen Real-World Evaluation (`real_world_eval_v6.0.0`, `1,067` methods across `25` completely unseen repos):**
    - **Precision:** `37.55%` (95% CI `[32.92%, 42.11%]`) — target `>= 75%` **not met**
    - **Accuracy:** `56.23%` (95% CI `[53.23%, 59.14%]`) — target `>= 75%` **not met**
    - **Recall:** `52.16%`, **F1:** `43.67%`, **Specificity:** `58.19%`, **ROC-AUC:** `0.5763`, **PR-AUC:** `0.3777`
- **Verification:** `.NET 9.0` Roslyn Release build (`0` warnings/errors), `25/25` `pytest` tests passed, and CLI binary inference verified across buggy, fixed, hard-negative, and malformed C# fixtures.

## Quick Start

```bash
# 1. Build C# Roslyn Preprocessor
dotnet build 2_SourceCode/RoslynPreprocessor/RoslynPreprocessor.csproj -c Release

# 2. Run automated tests
.venv/bin/pytest 2_SourceCode/Tests/ -v

# 3. Detect bugs in a C# file from CLI (strict binary BUG/CLEAN + ANALYSIS_ERROR on bad syntax)
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector detect 2_SourceCode/Tests/fixtures/verified_buggy.cs

# 4. Launch minimal 6-page Streamlit GUI
.venv/bin/streamlit run app.py
```

## Documentation Index

- [Version Summary](VERSION_SUMMARY.md)
- [Executive Summary](SUMMARY_DOC.md)
- [Final Implementation & Validation Report](FINAL_IMPLEMENTATION_REPORT.md)
- [Forensic Dataset Audit (`v5.0.0` -> `v6.0.0`)](5_Documentation/05_Evaluation/FORENSIC_DATASET_AUDIT.md)
- [System Architecture](5_Documentation/01_Architecture/SYSTEM_ARCHITECTURE.md)
- [Dataset Methodology](5_Documentation/02_Dataset/DATASET_METHODOLOGY.md) & [Data Collection Guide](5_Documentation/02_Dataset/DATA_COLLECTION_GUIDE.md)
- [Preprocessing & Feature Engineering](5_Documentation/03_PreprocessingAndFeatures/PREPROCESSING_AND_FEATURES.md)
- [ML Methodology & Training Guide](5_Documentation/04_MachineLearning/ML_METHODOLOGY_AND_TRAINING_GUIDE.md)
- [Experimental Results & Limitations](5_Documentation/05_Evaluation/EXPERIMENTAL_RESULTS_AND_LIMITATIONS.md)
- [Database Architecture](5_Documentation/06_Database/DATABASE_ARCHITECTURE.md), [DB Schema](1_Database/Schema/database_schema_v5.md), & [Dataset Schema](1_Database/Schema/dataset_schema_v5.md)
- [Installation & Config](5_Documentation/07_UserAndDeveloperGuide/INSTALLATION_AND_CONFIG.md), [User Guide](5_Documentation/07_UserAndDeveloperGuide/USER_GUIDE.md), & [Testing Guide](5_Documentation/07_UserAndDeveloperGuide/TESTING_GUIDE.md)
- [Academic Research Report](5_Documentation/08_AcademicReport/ACADEMIC_RESEARCH_REPORT.md)
