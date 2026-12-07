# Testing Guide (`v7.0.0`)

## 1. Automated Test Suite (`2_SourceCode/Tests/`)

Run the full automated suite (`32` tests across `9` test modules, all passing on `v7.0.0`):
```bash
.venv/bin/pytest 2_SourceCode/Tests/ -v
```

### Test Modules & Fixtures
- `2_SourceCode/Tests/fixtures/` (`v5`/`v6` preserved) & `2_SourceCode/Tests/fixtures/v7/`:
  - `verified_buggy.cs`, `verified_fixed.cs`, `complex_clean_hard_negative.cs`, `malformed_syntax.cs`, `diverse_constructs.cs`
  - `v7/standalone_buggy_method.cs`, `v7/class_disposable_leak.cs`, `v7/all_categories_buggy.cs`, `v7/SampleSolution/{SampleSolution.sln, CoreLib/*, AppService/*}`
- `test_v7_semantic_hybrid.py` — standalone method line-preservation, full-class lifecycle findings, all 6 defect categories (pos/neg), MSBuild `.csproj` + `.sln` cross-project resolution (`unresolved_symbol_ratio == 0.0`), defect-specialist gate & hybrid rule policy, Section 9 binary/`ANALYSIS_ERROR` CLI & SQLite persistence, and `v7` dataset isolation/filter checks.
- `test_v6_audit_binary_hybrid.py` — forensic filters, Roslyn defect pattern & ownership escape guards, orphaned-pair removal, hybrid rule validation, real-world eval isolation.
- `test_dataset_pipeline.py`, `test_roslyn_preprocessing.py`, `test_feature_extractors.py`, `test_ml_pipeline_and_calibration.py`, `test_explainability.py`, `test_database_persistence.py`, `test_gui_and_cli.py`, `test_end_to_end.py` — full regression coverage across DB, preprocessing, features, ML calibration, explainability, Streamlit `AppTest` across all 6 pages, and CLI.
