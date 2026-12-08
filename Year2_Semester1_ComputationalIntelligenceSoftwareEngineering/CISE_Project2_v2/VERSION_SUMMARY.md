# VERSION_SUMMARY.md

## 1. Project Purpose
Locally executable supervised binary classifier for C# source code (`Clean` = `0`, `Bugged` = `1`) supporting both individual C# methods and complete C# classes, built for the course "Computational Intelligence in Software Engineering" with a primary target of >= 80% `Bugged`-class precision on an independent held-out test set, accompanied by a minimalist cross-platform (Windows & macOS) local demonstration interface.

## 2. Current Implementation Status
**Phase 1 and Phase 2 complete and verified.**
- Phase 1 pipeline (`v1_original`, `4,967` samples, TF-IDF baselines, `codebert`, `unixcoder`) is preserved untouched.
- Phase 2 additions complete and executed: dataset quality audit + versioned `v2_audited` dataset (`1,394` verified paired samples), model error analysis (diagnosing and fixing transformer probability collapse), 45 Tree-Sitter C# AST & scope-aware structural features (`ast_features.py`), 4 improved ML models (`ast_hgb`, `ast_rf`, `hybrid_lr`, `hybrid_ensemble`), differential-LR + class-weighted transformers, `min_recall >= 0.10` threshold guard, immutable `ExperimentManager`, portable `ModelRegistry` (`16` registered models), verified local `Demo Mode` (`7` curated C# samples), minimalist 5-view cross-platform Streamlit GUI, `32` automated tests (`29` unit + `3` integration), and full documentation.

## 3. Technology Stack
- **Python**: `3.13.16` in project-local `.venv` (`.venv/lib/python3.13/site-packages/cise_project_source.pth` points to `1_Source/`)
- **ML / DL**: `torch==2.15.0` (Apple M4 MPS + CPU), `transformers==5.27.0`, `accelerate==1.16.0`, `scikit-learn==1.9.1`, `joblib==1.6.0`
- **Data & Parsing**: `datasets==5.2.0`, `pandas==3.1.2`, `numpy==2.5.5`, `pyarrow==26.0.1`, `tree-sitter==0.27.0`, `tree-sitter-c-sharp==0.24.0`
- **UI & Reporting**: `streamlit==1.68.0`, `matplotlib==3.11.2`, `seaborn==0.13.2`, `requests==2.34.2`
- **Testing**: `pytest==9.2.0`

## 4. Directory Structure
- Root launch scripts: `run_app.ps1` (Windows PowerShell) and `run_app.sh` (macOS/Linux), both using project-local `.venv` with configurable `--port` / `-Port` and `--headless` / `-Headless`.
- `1_Source/application/`: `config.py`, `inference.py`, `cli.py`, `app.py`, `ui_state.py`, `demo_samples.py`, `components/metrics_view.py`, `views/` (`classify.py`, `train.py`, `evaluate.py`, `dataset.py`, `models.py`)
- `1_Source/dataset/`: `schema.py`, `dataset_builder.py`, `collectors/` (`base.py`, `inferredbugs_collector.py`, `cvefixes_collector.py`, `github_collector.py`, `existing_datasets_collector.py`), `preprocessors/` (`csharp_parser.py`, `cleaner.py`, `ast_features.py`), `validators/` (`deduplicator.py`, `quality_validator.py`, `splitter.py`, `auditor.py`)
- `1_Source/models/`: `baseline.py`, `improved_models.py`, `codebert_classifier.py`, `evaluator.py`, `trainer.py`, `error_analyzer.py`, `experiment_manager.py`
- `1_Source/utilities/`: `logging_utils.py`, `io_utils.py`, `seed_utils.py`
- `1_Source/tests/`: `conftest.py`, `test_dataset.py`, `test_models.py`, `test_improved_models.py`, `test_audit_and_errors.py`, `test_experiments_and_registry.py`, `test_inference.py`, `test_evaluation.py`, `test_cli.py`, `test_gui.py`, `test_integration.py`
- `2_Dataset/`: `raw/`, `processed/`, `splits/` (`v1_original`), `versions/v2_audited/`, `demo_samples.json`, `dataset_metadata.json`
- `3_Temporal/`: `logs/`, `temporary/`
- `4_Build/`: `models/` (`16` preserved model directories + `model_registry.json` + `best_model/`), `experiments/`, `reports/` (`dataset_audit/`, `error_analysis/`, `error_analysis_v1_v2_ast/`, `error_analysis_v2_audited/`, `v1_original_v2_ast/`, `v2_audited/`), `predictions/`
- `5_Documentation/`: `dataset_documentation.md`, `model_documentation.md`, `evaluation_documentation.md`, `gui_documentation.md`

## 5. Dataset Sources & Audit Summary
- **Sources (`v1_original`, `9,194` raw -> `4,967` deduplicated samples, `690` repos)**: `InferredBugs` (`4,650`, MIT), `CrossVul` (`245`, Apache-2.0 / CC-BY-4.0), `CVEfixes` (`68`, Apache-2.0 / CC-BY-4.0), `GitHub` (`4`, MIT/Apache-2.0).
- **Phase 2 Quality Audit (`4_Build/reports/dataset_audit/dataset_audit.md`)**:
  - `1,366 / 2,063` (`66.2%`) complete pairs lacked verifiable local defect-fix cues (`RESOURCE_LEAK`: `29.09%` verified; `NULL_DEREFERENCE`: `33.33%` verified; security/GitHub pairs: `100%` verified).
  - `841` unpaired singletons, `184` large rewrite pairs (`>60%` lines changed), `65` minor syntax-error samples (`error_ratio <= 0.15`), and `93.6%` `InferredBugs` skew.
- **Versioned Audited Dataset (`v2_audited`, `2_Dataset/versions/v2_audited/`)**: `1,394` verified paired samples (`Clean=697`, `Bugged=697`; `Method=1,078`, `Class=316`; `351` repos; `581` pairs; `syntax_valid_rate=96.84%`).

## 6. Dataset Construction & Splitting
- Cleaned with `tree-sitter-c-sharp` (`min_chars=30`, `max_chars=3500`, `min_lines=2`, `max_lines=120`, `max_syntax_error_ratio=0.15`), deduplicated via exact SHA-256, AST-normalized SHA-256, and SimHash LSH (`Jaccard >= 0.90`).
- Repository-grouped Union-Find `70/15/15` splits (`seed=42`, `leakage_checks_passed=True`, `repository_disjoint=True`, `cross_split_near_dups=0`):
  - `v1_original`: `train=3,476` (`499` repos), `val=746` (`110` repos), `test=745` (`81` repos).
  - `v2_audited`: `train=976` (`237` repos), `val=210` (`49` repos), `test=208` (`65` repos).

## 7. Model Architecture
- **Baselines (`baseline.py`)**: Word TF-IDF (1–2 n-grams) + `char_wb` TF-IDF (3–5 n-grams) + `LogisticRegression` (`baseline_lr`) or calibrated `LinearSVC` (`baseline_svm`).
- **AST & Hybrid ML (`ast_features.py`, `improved_models.py`)**: 45 Tree-Sitter C# AST & scope-aware structural features (managed vs unmanaged `IDisposable` allocations, null checks vs dereferences, nesting/cyclomatic complexity, unsafe/security patterns) powering `ast_hgb`, `ast_rf`, `hybrid_lr`, and `hybrid_ensemble` (validation-weighted blend of `ast_rf` + `hybrid_lr`), all using train-internal sigmoid calibration.
- **Transformers (`codebert_classifier.py`)**: `microsoft/codebert-base` and `microsoft/unixcoder-base-nine` (`attn_implementation="eager"`, `freeze_bottom_layers=6`, `max_length=256` head+tail, AST method decomposition on long classes at inference), updated in Phase 2 with differential head learning rate (`max(lr*4, 1e-4)`) and balanced class weights (`use_class_weights=True`), eliminating Phase 1 probability collapse.

## 8. Training & Registry Workflow
- CLI subcommands: `collect`, `build-dataset`, `preprocess`, `split`, `audit-dataset`, `train`, `evaluate`, `error-analysis`, `list-models`, `predict`, `app`.
- Every training run writes an immutable JSON record in `4_Build/experiments/exp_*.json` and updates `4_Build/models/model_registry.json` with relative paths.
- Validation selection enforces `num_predicted_bugged >= max(10, ceil(0.10 * num_actual_bugged))` and `recall_bugged >= min_recall` (`0.10`). Active `4_Build/models/best_model/` holds `ast_rf__v2_audited__v2_audited` (`th=0.569135`, `val_prec=0.8382`, `val_rec=0.5429`, `val_f1=0.6590`, `val_pr_auc=0.7943`).

## 9. Inference Workflow
- `1_Source/application/inference.py` (`BugDetectionInferenceEngine`, `classify_csharp_code`) supports `baseline`, `improved_ml`, and `transformer` artifacts completely offline (`local_files_only=True`), detects `Method` vs `Class` and `syntax_valid`, and outputs probabilistic classification results + statistical disclaimer.

## 10. GUI Workflow
- Minimalist, zero-emoji, cross-platform Streamlit app (`1_Source/application/app.py`) launched via `.\run_app.ps1` (Windows PowerShell) or `./run_app.sh` (macOS/Linux), or directly with `.venv\Scripts\python.exe -m streamlit run 1_Source/application/app.py` / `.venv/bin/python -m streamlit run 1_Source/application/app.py`.
- **5 Views**:
  - `Classify`: model selector (excludes Missing/Incompatible artifacts, clears stale prediction on model switch), `Demonstration Mode` (7 verified C# samples with Clean/Bugged reference labels, load + edit workflow), `.cs` upload, `Clear Input`, empty & non-C# input guards, `Bugged Probability`, `Clean Probability`, `Classification Threshold`, `Inference Latency` (`ms`), calibration note, and snippet-level non-locator disclaimer.
  - `Training`: upfront training-duration notice, parameter validation, Windows/POSIX background subprocess execution with `active_training_job.json` lock file preventing simultaneous jobs, and live log stream.
  - `Evaluation`: clearly separates Validation Metrics vs Saved Held-Out Test Metrics + confusion matrices + saved PR/ROC/CM charts; enforces frozen validation threshold and preserves existing saved held-out test records.
  - `Dataset Inspection`: bounded 20-row paginated explorer with page clamping on filter changes, dataset version indicator, filters, metadata view, and CSV export.
  - `Models`: registry table (`16` models) highlighting the validation-selected default best model (`is_best`), warning on `Missing`/`Incompatible` artifacts, and active model switching.

## 11. Important Configuration Settings (`1_Source/application/config.py`)
- `DatasetConfig`: `min_chars=30`, `max_chars=3500`, `min_lines=2`, `max_lines=120`, `max_syntax_error_ratio=0.15`, `near_dup_jaccard_threshold=0.90`.
- `TransformerConfig`: `max_length=256`, `head_ratio=0.70`, `epochs=3`, `batch_size=8`, `learning_rate=3e-5`, `freeze_bottom_layers=6`, `use_class_weights=True`.
- `EvaluationConfig`: `target_precision=0.80`, `min_recall=0.10`, `min_bugged_predictions_ratio=0.10`, `min_bugged_predictions_floor=10`.

## 12. Test Status
- Offline unit & GUI tests (`pytest 1_Source/tests -m "not integration" -v`): **35 passed, 0 failed** (covers schemas, C# AST parsing/features, deduplication, audit/error analysis, baselines, improved ML, tiny transformer, experiment manager, registry `Available`/`Missing`/`Incompatible` status + portability, CLI, empty/non-C# validation, Demo Mode load/edit, model switching, inference error handling, training conflict locking, evaluation metrics display, and dataset page clamping).
- Integration tests (`pytest 1_Source/tests -m integration -v`): **3 passed, 0 failed** (verifies zero leakage on `v1_original` and `v2_audited`, `ModelRegistry` + offline `best_model` inference on Method & Class, and full 5-view Streamlit smoke run).
- Complete suite (`pytest 1_Source/tests -v`): **38 passed, 0 failed**.
- Live macOS launch verification: `./run_app.sh --port 8519 --headless` started cleanly and returned `ok` on `http://127.0.0.1:8519/_stcore/health`.

## 13. Evaluation Status
- **Phase 1 (`v1_original`, `test=745`, `375` actual Bugged)**: `codebert` (`Prec=0.6190, Rec=0.1040, F1=0.1781, PR-AUC=0.5519`), `unixcoder` (`Prec=0.6038, F1=0.1495`), `baseline_lr` (`Prec=0.5581, F1=0.1148`), `baseline_svm` (`Prec=0.5278, F1=0.0925`).
- **Phase 2 Group A (`v1_original`, `test=745`, `--min-recall 0.10`)**: `hybrid_ensemble__v1_original__v2_ast` (val winner: `Prec=0.5909, Rec=0.1387, F1=0.2246, PR-AUC=0.5806`), `hybrid_lr` (`Prec=0.6133, Rec=0.1227, F1=0.2044, PR-AUC=0.5890`), `ast_rf` (`Prec=0.5900, Rec=0.1573, F1=0.2484`), `ast_hgb` (`Prec=0.5039, Rec=0.1733, F1=0.2579`).
- **Phase 2 Group B (`v2_audited`, `val=210`, `test=208`, `104` actual Bugged, `--min-recall 0.10`)**:
  - Validation: all 8 models reached `>= 80%` Bugged precision (`ast_rf`: `0.8382` prec / `0.5429` rec / `0.6590` F1 / `0.7943` PR-AUC).
  - Held-out Test: `ast_rf` (`Prec=0.6458, Rec=0.2981, F1=0.4079, Macro_F1=0.5335, ROC-AUC=0.5895, PR-AUC=0.6174, CM=[[87,17],[73,31]]`), `hybrid_lr` (`Prec=0.6800, Rec=0.3269, F1=0.4416, ROC-AUC=0.6339, PR-AUC=0.6247`), `hybrid_ensemble` (`Prec=0.6545, Rec=0.3462, F1=0.4528, Macro_F1=0.5572`), `codebert` (`Prec=0.6522, Rec=0.1442, F1=0.2362`), `unixcoder` (`Prec=0.7143, Rec=0.0481, F1=0.0901`), `baseline_svm` (`Prec=0.5714, Rec=0.1923, F1=0.2878`), `baseline_lr` (`Prec=0.5600, Rec=0.1346, F1=0.2171`), `ast_hgb` (`Prec=0.5217, Rec=0.2308, F1=0.3200`).
- **80% Bugged precision target achieved on held-out test set**: **No** (`64.58%` validation winner / `68.00%` `hybrid_lr` on `v2_audited`; `61.90%` / `61.33%` on `v1_original`), though validation crossed `80%` and held-out Bugged F1 improved from `0.1781` to `0.4079` (`0.4528` `hybrid_ensemble`).

## 14. Known Limitations
- Even on verified pairs (`v2_audited`), generalization drops from `83.82%` (validation) to `64.58%` (test) across completely unseen repositories.
- Isolated snippet classification lacks project-wide compilation, call graphs, and inter-procedural dataflow needed for many `InferredBugs` warnings, and does not pinpoint exact bug line locations.
- Security subsets (`CrossVul`, `CVEfixes`) remain small in the audited test split (`20` and `22` samples respectively).
- Live GUI startup and tests were verified on macOS (`Python 3.13.16`); `run_app.ps1` and Windows `ctypes` PID checks were written for Windows portability but not tested on a live Windows host.

## 15. Remaining Tasks
- Future improvements outside the current submission: expand verified multi-repository C# bug-fix mining (`>= 10k` samples), enrich snippets with Roslyn semantic/dataflow summaries, and explore pairwise contrastive / AST-diff fine-tuning.
