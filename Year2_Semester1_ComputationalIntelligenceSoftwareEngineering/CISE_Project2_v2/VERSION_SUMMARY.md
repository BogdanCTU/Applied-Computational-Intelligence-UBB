# VERSION_SUMMARY.md

## 1. Project Purpose
Locally executable supervised binary classifier for C# source code (`Clean` = `0`, `Bugged` = `1`) supporting both individual C# methods and complete C# classes, built for the course "Computational Intelligence in Software Engineering" with a primary target of >= 80% `Bugged`-class precision on an independent held-out test set, accompanied by a minimalist cross-platform (Windows & macOS) local demonstration interface and project-aware `.NET 9` Roslyn context support.

## 2. Current Implementation Status
**Final Research Validation, Reproducibility Audit, and Project Delivery complete.**
- **Datasets Preserved & Verified**: `v1_original` (`4,967` samples), `v2_audited` (`1,394` samples, deterministically restored to `2_Dataset/versions/v2_audited/`), and `v3_expanded` (`3,072` samples across `950` repos) all pass zero-leakage verification (`train`/`val`/`test` + 5-fold CV + `v3(train+val)` vs `v2(test)` transfer isolation).
- **Methodological Audit & Fixes**:
  - Patched inner-CV preprocessing leakage in `ImprovedBugClassifier._fit_best_hybrid_lr` (`1_Source/models/improved_models.py`) so `FeatureUnion.fit_transform` fits strictly on each inner `tr_idx` fold. Re-running on all 5 `v3_expanded` profiles produced identical `C` values (`delta = 0.0000`), confirming zero invalidated `v4` held-out test evaluations.
  - Documented second-order fold coupling in `cv_evaluator._build_nested_oof_ensemble` and added `oof_equal_weight_pr_auc` (zero fold coupling).
  - Audited cross-source repo-tail overlaps (`2` pairs, `6` rows out of `464` in `v3_expanded/test`); sensitivity exclusion showed `0.0000` precision change.
- **Reproducibility, GUI & CLI Fixes**:
  - Added `cv-experiments` reproducible CLI subcommand in `1_Source/application/cli.py`.
  - Fixed `probability_calibrated` metadata flag in `1_Source/application/inference.py` (`True` only for `ast_rf`, `pair_contrastive_lr`, `linear_svm`).
  - Added structured `project_context` diagnostics (`resolved_refs_count`, `unresolved_packages`, `symbol_resolution_rate`, graceful missing-path / snippet-model fallback warnings) in `inference.py` and optional `.csproj`/`.sln` UI controls + `Load Included DemoApp.sln Fixture` button in `views/classify.py`.
  - Fixed live evaluation context passing (`build_context_list_for_dataframe`) and `v3`/`v4` chart resolution in `views/evaluate.py`.
  - Restored top-level `4_Build/reports/evaluation_report.json` (`v1_original`) while keeping `4_Build/models/best_model/` (`ast_rf__v2_audited__v2_audited`) and `12` curated active registered models untouched (pruning `86` superseded intermediate checkpoints and `43` older experiment JSONs).

## 3. Technology Stack
- **Python**: `3.13.16` in project-local `.venv` (`.venv/lib/python3.13/site-packages/cise_project_source.pth` points to `1_Source/`)
- **ML / DL**: `torch==2.15.0` (Apple M4 MPS + CPU), `transformers==5.27.0`, `accelerate==1.16.0`, `scikit-learn==1.9.1`, `joblib==1.6.0`
- **Data & Parsing**: `datasets==5.2.0`, `pandas==3.1.2`, `numpy==2.5.5`, `pyarrow==26.0.1`, `tree-sitter==0.27.0`, `tree-sitter-c-sharp==0.24.0`, `.NET 9.0` + `Microsoft.CodeAnalysis.CSharp 4.14.0`
- **UI & Reporting**: `streamlit==1.68.0`, `matplotlib==3.11.2`, `seaborn==0.13.2`, `requests==2.34.2`
- **Testing**: `pytest==9.2.0`

## 4. Directory Structure
- Root launch scripts: `run_app.ps1` (Windows PowerShell) and `run_app.sh` (macOS/Linux), both using `.venv`.
- `1_Source/application/`: `config.py`, `inference.py`, `cli.py`, `app.py`, `ui_state.py`, `demo_samples.py`, `components/metrics_view.py`, `views/` (`classify.py`, `train.py`, `evaluate.py`, `dataset.py`, `models.py`)
- `1_Source/dataset/`: `schema.py`, `dataset_builder.py`, `version_builder.py`, `collectors/`, `preprocessors/` (`csharp_parser.py`, `cleaner.py`, `ast_features.py`, `enhanced_ast_features.py`, `roslyn_features.py`, `context_resolver.py`, `roslyn_context_features.py`, `roslyn_analyzer/`), `validators/` (`deduplicator.py`, `quality_validator.py`, `splitter.py`, `auditor.py`)
- `1_Source/models/`: `baseline.py`, `improved_models.py`, `codebert_classifier.py`, `evaluator.py`, `trainer.py`, `error_analyzer.py`, `experiment_manager.py`, `cv_evaluator.py`
- `1_Source/utilities/`: `logging_utils.py`, `io_utils.py`, `seed_utils.py`
- `1_Source/tests/`: 14 test modules (`54` tests total: `51` offline unit/GUI + `3` integration) + `fixtures/sample_csharp_project/`
- `2_Dataset/`: `raw/`, `processed/`, `splits/` (`v1_original`), `versions/{v2_audited, v3_expanded}/`, `demo_samples.json`, `dataset_metadata.json`
- `3_Temporal/`: `logs/`, `temporary/`
- `4_Build/`: `models/` (`12` curated active registered models + `model_registry.json` + `best_model/`), `experiments/` (`7` final `v4` JSON records), `reports/`, `predictions/`
- `5_Documentation/`: `final_research_validation_report.md`, `final_results.md`, `dataset_documentation.md`, `dataset_audit_report.md`, `dataset_expansion_methodology.md`, `error_analysis_report.md`, `project_aware_analysis_methodology.md`, `model_documentation.md`, `evaluation_documentation.md`, `gui_documentation.md`

## 5. Dataset Sources & Split Summary
- **`v1_original`** (`4,967` samples, `690` repos): `InferredBugs` (`4,650`), `CrossVul` (`245`), `CVEfixes` (`68`), `GitHub` (`4`); splits `3,476 / 746 / 745`.
- **`v2_audited`** (`1,394` samples, `351` repos): verified before/after pairs (`Clean=697`, `Bugged=697`; `Method=1,078`, `Class=316`); splits `976 / 210 / 208` (`237 / 49 / 65` repos).
- **`v3_expanded`** (`3,072` samples, `950` repos): `v2_audited` + `850` verified BigCode CommitPack C# pairs (`CommitPack=1,680`, `InferredBugs=1,222`, `CrossVul=114`, `CVEfixes=52`, `GitHub=4`); `Clean=1,536`, `Bugged=1,536`, `Method=2,594`, `Class=478`; splits `2,148 / 460 / 464` (`694` lowercase / `113 / 142` repos) with all `65` `v2_audited/test` repos pinned strictly to `test`.

## 6. Model Architecture & Profiles
- **Baselines (`baseline.py`)**: `baseline_lr`, calibrated `baseline_svm`.
- **Transformers (`codebert_classifier.py`)**: `microsoft/codebert-base`, `microsoft/unixcoder-base-nine` (`max_length=256`, head+tail truncation, balanced class weights, differential head LR).
- **Tabular / Hybrid ML (`improved_models.py`)**: `ast_hgb`, `ast_rf` (calibrated), `hybrid_lr`, `hybrid_ensemble`, `pair_contrastive_lr` (calibrated) across `baseline_ast` (`45`), `enhanced_ast` (`86`), `roslyn_semantic` (`22`), `combined_all` (`108`), `roslyn_project_context` (`47`, 17 context-dependent features left `None`/`np.nan` when absent), and `combined_context` (`133`).

## 7. CLI & GUI Workflows
- CLI subcommands (`1_Source/application/cli.py`): `collect`, `preprocess`, `build-dataset`, `split`, `audit-dataset`, `build-expanded-dataset`, `train`, `cv-experiments`, `evaluate`, `error-analysis`, `advanced-error-analysis`, `list-models`, `predict` (with `--project` / `--enclosing-file`), `analyze-project`, `app`.
- Launch GUI: `./run_app.sh` (macOS/Linux) or `.\run_app.ps1` (Windows PowerShell). All `12` curated registered models report `Available` on disk; default `best_model` is `ast_rf__v2_audited__v2_audited` (`th=0.569135`).

## 8. Key Configuration Settings (`1_Source/application/config.py`)
- `DatasetConfig`: `min_chars=30`, `max_chars=3500`, `min_lines=2`, `max_lines=120`, `max_syntax_error_ratio=0.15`, `near_dup_jaccard_threshold=0.90`.
- `EvaluationConfig`: `target_precision=0.80`, `min_recall=0.10`, `min_bugged_predictions_ratio=0.10`, `min_bugged_predictions_floor=10`.

## 9. Verification & Test Status
- `test_audit_validation_and_fixes.py` (6 regression tests covering inner-CV preprocessing isolation, zero-coupling OOF PR-AUC reporting, calibration flag accuracy, `.sln`/missing-path/`ignored_by_snippet_model` project context handling, GUI project context + report resolution, and `cv-experiments` CLI parsing): all verified.
- Full verification suite (`pytest 1_Source/tests -v`, `.NET 9` Release build, CLI checks, dataset & registry check, and headless Streamlit check): executed in final verification step.

## 10. Evaluation Status (Verified & Audited)
- **`v3_expanded/test` (`n=464`, `142` unseen repos)**:
  - Validation #1 winner (`hybrid_ensemble__v3_expanded__v4_comb_ctx`, `th=0.6275`): `Prec=0.7532` (Wilson `[0.6465, 0.8360]`, Cluster `[0.6736, 0.8334]`), `Rec=0.2500`, `F1=0.3754`, `PR-AUC=0.6704`, `ROC-AUC=0.6571`, `CM=[[213,19],[174,58]]` (or `Prec=0.7105, Rec=0.3491, F1=0.4682` at frozen `balanced_recall_p70` `th=0.5644`).
  - Context ablation: `roslyn_project_context` doubled recall vs isolated `roslyn_semantic` (`0.1164 -> 0.2457`, `p < 0.001`) at `0.7500` precision and reached `PR-AUC=0.6748`.
  - Validation #3 (`ast_hgb__v3_expanded__v4_comb_ctx`, `th=0.7342`): `Prec=0.8333` (Wilson `[0.7197, 0.9069]`, Cluster `[0.7500, 0.9167]`), `Rec=0.2155`.
- **Transfer on `v2_audited/test` (`n=208`, `65` unseen repos)**:
  - Validation #1 (`hybrid_ensemble__v3_expanded__v4_comb_ctx`): `Prec=0.7419` (Wilson `[0.5675, 0.8630]`, Cluster `[0.6428, 0.8667]`), `Rec=0.2212`, `F1=0.3407`, `PR-AUC=0.6308`.
  - Validation #3 (`ast_hgb__v3_expanded__v4_comb_ctx`): `Prec=0.8148` (Wilson `[0.6330, 0.9182]`, Cluster `[0.7096, 0.9311]`), `Rec=0.2115`.
- **80% Objective**: Not guaranteed across unseen repositories (Val #1 scores `75.32%` / `74.19%`, and lower 95% CIs on all models sit below `0.80`).

## 11. Known Limitations & Future Work
- Snippet corpora lack full compilable `.sln` dependencies (`RoslynAnalyzer` flags missing NuGet packages without running `dotnet restore`).
- Superseded intermediate Phase 1–4 checkpoints (`86` dirs) and earlier experiment JSONs (`43` files) were pruned after audit verification to keep the delivery workspace compact while preserving `best_model/`, all `12` curated representative models, all `7` final `v4` experiment JSONs, all final prediction CSVs, and all datasets/reports cleanly.
- Windows live execution of `run_app.ps1` was not tested directly on a Windows host.
