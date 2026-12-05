# Application User Guide (`v6.0.0` Binary Detector — CLI & Streamlit GUI)

## 1. Command-Line Interface (`python -m bug_detector`)

Run all commands from the project root using the local `.venv` and `PYTHONPATH=2_SourceCode`:

```bash
# 1. Detect bugs in one or more C# files (strict binary BUG / CLEAN, plus ANALYSIS_ERROR on broken syntax)
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector detect 2_SourceCode/Tests/fixtures/verified_buggy.cs
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector detect 2_SourceCode/Tests/fixtures/verified_buggy.cs --json --no-persist

# 2. Re-run reproducible v5 forensic audit (outputs 3_TestResults/v6/forensic_dataset_audit_v5.json)
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector audit-v5

# 3. Build cleaned v6.0.0 + locked 25-repo real_world_eval_v6.0.0 datasets
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector build-v6-dataset

# 4. Run controlled v6 experiments + single-pass real-world evaluation
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector run-v6-experiments
```

### Binary Prediction Output Fields (`detect --json`)
Every successfully analyzed method includes:
- `prediction`: `"BUG"` or `"CLEAN"` (strictly binary, `100%` coverage, never `"UNCERTAIN"`).
- `bug_probability`: calibrated/forest probability `P(BUG | method)` in `[0.0, 1.0]`.
- `confidence`: threshold-relative margin in `[0.0, 1.0]` (`(p - t)/(1 - t)` for `BUG`, `(t - p)/t` for `CLEAN`).
- `decision_threshold`: active validation-calibrated threshold (`0.415` for `v6_ra_J_20261205_194031`).
- `model_version`: active model identifier.
- Malformed C# syntax returns `analysis_status = "ANALYSIS_ERROR"` and `prediction = "ANALYSIS_ERROR"`.

## 2. Live Streamlit GUI Demo

```bash
.venv/bin/streamlit run app.py
```

### Navigation Pages
1. **Dashboard:** Active model (`v6_ra_J_20261205_194031`), binary decision threshold, evaluation tabs (`dev_nested_cv_oof`, `independent_test`, `hard_negative_test`, `real_world_eval`), registered models, and recent runs.
2. **Manual Detection:** Paste C# code or upload `.cs` files, view binary `BUG` / `CLEAN` predictions (`Bug Probability`, `Confidence`, `Decision Threshold`, `Model`), inspect line-highlighted code, Roslyn deterministic findings (when triggered), and Saabas local feature evidence.
3. **Results:** Filter persisted predictions (`ALL`, `BUG`, `CLEAN`, `ANALYSIS_ERROR`), sort by probability, and inspect source excerpts.
4. **Dataset Explorer:** Browse `v5.0.0`, `v6.0.0`, and `real_world_eval_v6.0.0`, label distributions, and exclusion audits.
5. **Model Training:** Train custom models (`A`–`L`) or compare recorded experiments.
6. **Model Configuration:** Inspect and save active model, `decision_threshold`, and `target_precision`.
