# Application User Guide (`v8.0.0` Binary C# ML Bug Classifier — CLI & Streamlit GUI)

## 1. Command-Line Interface (`python -m bug_detector`)

Run all commands from the project root using the local `.venv` and `PYTHONPATH=2_SourceCode`:

```bash
# 1. Standalone method (synthesized semantic context, original line spans preserved)
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector detect \
  --code "public int Len(string? s) { return s.Length; }" --mode standalone_method --json --no-persist

# 2. Full class, .cs source file, directory batch (--batch-dir + --output CSV/JSON), .csproj, or .sln
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector detect 2_SourceCode/Tests/fixtures/v7/class_disposable_leak.cs --mode full_class --no-persist
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector detect --batch-dir 2_SourceCode/Tests/fixtures/v7 --output 3_TestResults/v8/batch_demo.csv --no-persist
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector detect 2_SourceCode/Tests/fixtures/v7/SampleSolution/AppService/AppService.csproj --json --no-persist

# 3. Read snippet from stdin
cat snippet.cs | PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector detect --stdin --mode auto --no-persist

# 4. Run reproducible v8 dataset build, v8 ML experiments, and manual annotation / academic evaluation
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector build-v8-dataset
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector run-v8-experiments
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector export-manual-eval --dataset-version frozen_eval_v8.0.0 --output-dir 3_TestResults/v8
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector score-manual-eval --input 3_TestResults/v8/academic_manual_evaluation_pack.csv --no-persist
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector export-annotations --dataset-version v8.0.0 --output-dir 1_Database/Datasets/v8/annotations --limit 30
```

### Binary Output & Provenance Contract (`detect --json`)
Every successfully analyzed method includes:
- `prediction`: `"BUG"` or `"CLEAN"` (strictly binary, `100%` coverage, never `"UNCERTAIN"`).
- `bug_probability`: `P(BUG | method)` in `[0.0, 1.0]`.
- `confidence`: threshold-relative margin paired with validation OOF `empirical_bin_precision`.
- `decision_threshold`: active validation-calibrated threshold (`0.695` for `v8_ex_R_20261207_161830`).
- `model_version`, `defect_category`, `candidate_pattern_findings`, `local_evidence` (Saabas tree-path or local feature attribution).
- `clean_disclaimer`: populated when `CLEAN` (`"Model did not detect a confirmed defect within the supported analysis scope; this does not prove total defect absence."`).
- Malformed C# syntax returns explicit `analysis_status = "ANALYSIS_ERROR"` and `prediction = "ANALYSIS_ERROR"`.

## 2. Live Streamlit GUI Demo

```bash
.venv/bin/streamlit run app.py
```

### Navigation Pages
1. **Dashboard:** Active champion (`v8_ex_R_20261207_161830`), threshold (`0.695`), evaluation tabs (`dev_nested_cv_oof`, `independent_test`, `hard_negative_test`, `temporal_test`, `frozen_eval_v8.0.0`), registered models, and recent runs.
2. **Manual Detection:** Choose input mode (`auto`, `standalone_method`, `full_class`, `source_file`, `.csproj`/`.sln` path) or upload `.cs`, inspect binary `BUG` / `CLEAN` verdicts, confidence, defect evidence, local attributions, and export CSV/JSON results.
3. **Manual Evaluation:** Inspect `academic_manual_evaluation_pack` items with C# code, provenance, and evidence, mark `CORRECT` / `INCORRECT` / `UNCLEAR`, save verdicts, compute verified `BUG` precision + 95% Wilson CI, and download review exports.
4. **Results:** Filter persisted predictions (`ALL`, `BUG`, `CLEAN`, `ANALYSIS_ERROR`), inspect semantic mode/context metadata, and view source excerpts.
5. **Dataset Explorer:** Browse `v8.0.0`, `frozen_eval_v8.0.0`, and preserved `v5`/`v6`/`v7` datasets, provenance/confidence breakdowns, and exclusion audits.
6. **Model Training:** Train custom models across feature experiments (`A`–`R`, including `P`/`Q`/`R`) or review recorded runs.
7. **Model Configuration:** Inspect and save active model, `decision_threshold`, and calibration settings.
