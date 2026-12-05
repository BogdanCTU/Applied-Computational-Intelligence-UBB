# Version Summary — CISE Project 2

## `v6.0.0` (Current) — Precision-Oriented Binary C# ML Bug Detector (`2026-12-05`)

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
