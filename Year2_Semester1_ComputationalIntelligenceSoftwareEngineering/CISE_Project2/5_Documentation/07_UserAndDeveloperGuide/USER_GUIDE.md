# Application User Guide (`v7.0.0` Semantic Hybrid Detector — CLI & Streamlit GUI)

## 1. Command-Line Interface (`python -m bug_detector`)

Run all commands from the project root using the local `.venv` and `PYTHONPATH=2_SourceCode`:

```bash
# 1. Standalone method (synthesized semantic context, original line spans preserved)
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector detect \
  --code "public int Len(string? s) { return s.Length; }" --mode standalone_method --json --no-persist

# 2. Full class, .cs source file, .csproj project, or .sln solution (add --include-tests to inspect test files)
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector detect 2_SourceCode/Tests/fixtures/v7/class_disposable_leak.cs --mode full_class --no-persist
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector detect 2_SourceCode/Tests/fixtures/v7/all_categories_buggy.cs --no-persist
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector detect 2_SourceCode/Tests/fixtures/v7/SampleSolution/AppService/AppService.csproj --json --no-persist
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector detect 2_SourceCode/Tests/fixtures/v7/SampleSolution/SampleSolution.sln --json --no-persist

# 3. Read snippet from stdin
cat snippet.cs | PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector detect --stdin --mode auto --no-persist

# 4. Run reproducible v6 audit, v7 dataset build, and v7 controlled experiments + unseen eval
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector audit-v6
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector build-v7-dataset
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector run-v7-experiments
```

### Section 9 Binary Output & Semantic Provenance (`detect --json`)
Every successfully analyzed method includes:
- `prediction`: `"BUG"` or `"CLEAN"` (strictly binary, `100%` coverage, never `"UNCERTAIN"`).
- `bug_probability`: `P(BUG | method)` in `[0.0, 1.0]`.
- `confidence`: validated confidence score in `[0.0, 1.0]`.
- `decision_threshold`: active validation-calibrated threshold (`0.48` for `v7_lo_N_20261207_124708`).
- `model_version`, `defect_category`, `deterministic_findings`, `evidence`.
- Top-level `analysis_mode`, `analyzer_version` (`roslyn-v7.0.0`), `analysis_context` (`semantic_level`, `msbuild_loaded`, `net_analyzers_available`, `project_references_resolved`, `unresolved_symbol_ratio`, `synthetic_wrapper_used`), and `classes` (with class-level resource/field lifecycle findings).
- Malformed C# syntax returns explicit `analysis_status = "ANALYSIS_ERROR"` and `prediction = "ANALYSIS_ERROR"`.

## 2. Live Streamlit GUI Demo

```bash
.venv/bin/streamlit run app.py
```

### Navigation Pages
1. **Dashboard:** Active champion (`v7_lo_N_20261207_124708`), threshold (`0.48`), evaluation tabs (`dev_nested_cv_oof`, `independent_test`, `hard_negative_test`, `real_world_eval`), registered models, and recent runs.
2. **Manual Detection:** Choose input mode (`auto`, `standalone_method`, `full_class`, `source_file`, `.csproj`/`.sln` path) or upload `.cs`, inspect `analysis_context` semantic badges, class-level findings, binary `BUG` / `CLEAN` method verdicts, deterministic Roslyn/`NetAnalyzers` evidence, and local feature attributions.
3. **Results:** Filter persisted predictions (`ALL`, `BUG`, `CLEAN`, `ANALYSIS_ERROR`), inspect semantic mode/context metadata, and view source excerpts.
4. **Dataset Explorer:** Browse `v5.0.0`, `v6.0.0`, `v7.0.0`, `real_world_eval_v6.0.0`, and `real_world_eval_v7.0.0`, label/category distributions, and exclusion audits.
5. **Model Training:** Train custom models across feature experiments `A`–`O` or review recorded runs.
6. **Model Configuration:** Inspect and save active model, `decision_threshold`, and calibration settings.
