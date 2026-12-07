# CISE Project 2 — C# Source-Code Bug Classification System (`v8.0.0`)

A machine-learning-based **binary bug classification system for C# source code** using Python 3.13, `scikit-learn`, and a C# **Roslyn + Microsoft.CodeAnalysis.NetAnalyzers** preprocessor (`RoslynPreprocessor.dll`, `roslyn-v7.0.0`).

Each analyzed C# method receives a strictly binary production classification:
- `BUG` — Confirmed defect pattern detected above the calibrated precision-oriented ML threshold (`P(BUG) >= 0.695`).
- `CLEAN` — No confirmed defect detected within supported analysis scope (does not prove total defect absence).
- Syntax/parse failures return explicit `ANALYSIS_ERROR` (never silently mapped to `CLEAN` or `"UNCERTAIN"`).

Preserved historical tracks **`v5.0.0`**, **`v6.0.0`**, and **`v7.0.0`** remain completely untouched under `1_Database/Datasets/`, `3_TestResults/`, and `4_AppBuild/Models/`.

---

## Quick Overview (`v8.0.0`)

| Component | Active `v8.0.0` Artifact / Metric |
|---|---|
| Active Champion Model | `v8_ex_R_20261207_161830` (`ExtraTreesClassifier`, `calibration=none`) |
| Feature Representation (`V8_E3_Compact_R`) | `102` features across `data_flow`, `defect_patterns`, `semantic`, `precision_risk` |
| Decision Threshold | `0.695` (selected on `dev` OOF via 95% Wilson precision lower bound `>= 0.75`) |
| Training & Split-Isolated Corpus (`v8.0.0`) | `872` evidence-verified methods across `184` repositories (`251` `BUG`, `621` `CLEAN`; `0` repo/hash leakage) |
| Locked Frozen Evaluation Set (`frozen_eval_v8.0.0`) | `157` methods across `23` unseen repositories (`42` `BUG`, `115` `CLEAN`; `0` overlap with `v5`–`v8` or `rw6`/`rw7`) |
| Dev Nested 5-Fold Repo-Grouped OOF (`n=594`) | Precision `0.8554`, Recall `0.3737`, Specificity `0.9703`, ROC-AUC `0.8243`, PR-AUC `0.7300` |
| Independent Repo Test (`n=189`, `38` repos) | Precision **`0.7586`** (`22 TP / 7 FP`), Recall `0.3607`, Specificity `0.9453`, ROC-AUC `0.7971`, PR-AUC `0.7001` |
| Hard-Negative Stress Test (`n=89`, `10` repos) | Specificity **`1.0000`** (`0` FPs) |
| Temporal Out-of-Time Test (`n=77`, `21` repos) | Precision **`0.8966`** (`26 TP / 3 FP`), Recall `0.5417`, ROC-AUC `0.8294`, PR-AUC `0.8502` |
| Frozen Unseen Eval (`n=157`, `23` repos, pure GitHub `BUG`) | Automated proxy precision **`0.6154`** (`8 TP / 5 FP`, `95% CI [0.3636, 0.8750]`), Specificity `0.9565`, Recall `0.1905`, ROC-AUC `0.8325` |
| Professor Manual Verification Status | **`PENDING_MANUAL_REVIEW`** (`38`-item pack exported; no fabricated human labels) |
| Automated Test Suite | `41` passed, `0` failed, `0` skipped (`.venv/bin/pytest 2_SourceCode/Tests/ -v`) |

> **Honest Target Assessment:** Precision exceeds the `>= 75%` target on `dev` OOF (`85.54%`), `independent_test` (`75.86%`), and `temporal_test` (`89.66%`), with `100.0%` specificity on `hard_negative_test`. On the locked `frozen_eval_v8.0.0` split (where `0` InferSharp samples survived filters and `42` `BUG` samples come purely from GitHub bugfixes), `ROC-AUC` is `0.8325` and `Specificity` is `95.65%` (`5` FPs / `115` CLEANs), but `NULL_DEREFERENCE` recall drops to `9.38%`, resulting in `8 / 13 = 61.54%` automated proxy precision. Final academic precision (`>= 75%`) depends on human professor verification of [`academic_manual_evaluation_pack.csv`](file:///Users/stefanapopa/Documents/8%29%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2/3_TestResults/v8/academic_manual_evaluation_pack.csv).

---

## Setup & Commands (Python 3.13 `.venv`)

```bash
# 1. Initialize/verify SQLite schema (includes v8 provenance & manual evaluation tables)
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector init-db

# 2. Classify standalone method, class, .cs file, directory batch, or .csproj/.sln
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector detect \
  --code "public int Len(string? s) { return s.Length; }" --mode standalone_method --json --no-persist

PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector detect \
  --batch-dir 2_SourceCode/Tests/fixtures/v7 --output 3_TestResults/v8/batch_demo.csv --no-persist

# 3. Rebuild v8.0.0 + frozen_eval_v8.0.0 datasets or re-run v8 experiments
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector build-v8-dataset
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector run-v8-experiments

# 4. Manual annotation & professor manual evaluation workflows
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector export-annotations --dataset-version v8.0.0 --output-dir 1_Database/Datasets/v8/annotations --limit 30
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector export-manual-eval --dataset-version frozen_eval_v8.0.0 --output-dir 3_TestResults/v8
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector score-manual-eval --input 3_TestResults/v8/academic_manual_evaluation_pack.csv --no-persist

# 5. Launch Streamlit GUI (includes Manual Evaluation page)
.venv/bin/streamlit run app.py

# 6. Run automated test suite
.venv/bin/pytest 2_SourceCode/Tests/ -v
```

---

## Key Documentation
- [`VERSION_SUMMARY.md`](file:///Users/stefanapopa/Documents/8%29%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2/VERSION_SUMMARY.md) — Current `v8.0.0` architecture, measured results, dependencies, limitations, and `v5`/`v6`/`v7` history.
- [`V8_DATASET_AUDIT_REPORT.md`](file:///Users/stefanapopa/Documents/8%29%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2/5_Documentation/05_Evaluation/V8_DATASET_AUDIT_REPORT.md) — Complete audit of `v8.0.0` (`872` samples) and `frozen_eval_v8.0.0` (`157` samples).
- [`DATASET_METHODOLOGY.md`](file:///Users/stefanapopa/Documents/8%29%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2/5_Documentation/02_Dataset/DATASET_METHODOLOGY.md) — Historical commit filtering, bound-symbol defect evidence, and clean-twin verification.
- [`ML_METHODOLOGY_AND_TRAINING_GUIDE.md`](file:///Users/stefanapopa/Documents/8%29%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2/5_Documentation/04_MachineLearning/ML_METHODOLOGY_AND_TRAINING_GUIDE.md) — Feature groups (`P`/`Q`/`R`), model comparison (`V8_E0`–`V8_E11`), and Wilson calibration.
- [`EXPERIMENTAL_RESULTS_AND_LIMITATIONS.md`](file:///Users/stefanapopa/Documents/8%29%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2/5_Documentation/05_Evaluation/EXPERIMENTAL_RESULTS_AND_LIMITATIONS.md) — Measured benchmarks, false-positive analysis, and failure modes.
- [`MANUAL_EVALUATION_GUIDE.md`](file:///Users/stefanapopa/Documents/8%29%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2/5_Documentation/07_UserAndDeveloperGuide/MANUAL_EVALUATION_GUIDE.md) — Instructions for professor inspection and verified precision calculation.
