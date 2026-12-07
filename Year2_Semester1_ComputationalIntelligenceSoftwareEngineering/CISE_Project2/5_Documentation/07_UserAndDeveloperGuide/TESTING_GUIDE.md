# Testing Guide (`v8.0.0`)

## 1. Automated Test Suite (`2_SourceCode/Tests/`)

Run the full automated suite (`41` tests across `11` test modules, all passing on `v8.0.0`):
```bash
.venv/bin/pytest 2_SourceCode/Tests/ -v
```

### Test Modules & Fixtures
- `2_SourceCode/Tests/fixtures/` (`v5`/`v6` preserved) & `2_SourceCode/Tests/fixtures/v7/`:
  - `verified_buggy.cs`, `verified_fixed.cs`, `complex_clean_hard_negative.cs`, `malformed_syntax.cs`, `diverse_constructs.cs`
  - `v7/standalone_buggy_method.cs`, `v7/class_disposable_leak.cs`, `v7/all_categories_buggy.cs`, `v7/SampleSolution/{SampleSolution.sln, CoreLib/*, AppService/*}`
- `test_v8_ml_pipeline_and_manual_eval.py` — `v8_evidence_verifier` null-guard/disposal/re-indent/post-fix gates, 5-gram near-duplicate filtering & zero-leakage splits, `precision_risk` features, validation-only precision calibration (`>= 0.75`), all 6+ ML model families, `BugDetectorPredictor` + CLI `--batch-dir` + `--output`, manual evaluation pack export & scoring (`PENDING_MANUAL_REVIEW` when unreviewed; `MET` on simulated 80% verdicts), non-fabricated annotation queue export/import, and `v5`/`v6`/`v7` immutability checks.
- `test_v7_semantic_hybrid.py`, `test_v7_diagnostic_audit.py`, `test_v6_audit_binary_hybrid.py` — preserved regression coverage for `v6` and `v7` semantics, diagnostic audits, and isolation checks.
- `test_dataset_pipeline.py`, `test_roslyn_preprocessing.py`, `test_feature_extractors.py`, `test_ml_pipeline_and_calibration.py`, `test_explainability.py`, `test_database_persistence.py`, `test_gui_and_cli.py`, `test_end_to_end.py` — regression coverage across DB, preprocessing, features, ML calibration, explainability, Streamlit `AppTest` across all `7` pages (including `manual_evaluation.py`), and CLI.
