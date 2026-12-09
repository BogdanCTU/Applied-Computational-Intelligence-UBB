# VERSION_SUMMARY.md

## 1. Project Purpose
Locally executable supervised binary classifier for C# source code (`Clean` = `0`, `Bugged` = `1`) supporting both individual C# methods and complete C# classes, built for the course "Computational Intelligence in Software Engineering" with a primary target of >= 80% `Bugged`-class precision on an independent held-out test set, accompanied by a minimalist cross-platform (Windows & macOS) local demonstration interface.

## 2. Current Implementation Status
**Phases 1–4 complete and verified: dataset expansion (`v3_expanded`), advanced error analysis, `.NET 9` project-aware Roslyn context analysis, 5-fold repository-grouped CV, frozen evaluations, and minimalist presentation GUI.**
- Original `v1_original` (`4,967` samples), audited `v2_audited` (`1,394` samples), all Phase 1–3 models, and `4_Build/models/best_model/` remain preserved untouched.
- Added multi-dimensional Phase A error analysis (`error_analyzer.py` + `5_Documentation/error_analysis_report.md`), `.sln`/`.csproj`/enclosing-file `.NET 9` Roslyn context analyzer (`roslyn_analyzer/Program.cs` + `context_resolver.py` + `roslyn_context_features.py` + `DemoApp.sln` multi-project fixture, 47 features, explicit `None`/`NaN` for missing context, `ContextAwareImputerScaler`), `cv_evaluator.py` (5-fold `StratifiedGroupKFold` CV + multi-operating-point validation selection), `pair_contrastive_lr`, `predict --project/--enclosing-file` & `analyze-project`, and `48` total passing automated tests (verified after final edits).

## 3. Technology Stack
- **Python**: `3.13.16` in project-local `.venv` (`.venv/lib/python3.13/site-packages/cise_project_source.pth` points to `1_Source/`)
- **ML / DL**: `torch==2.15.0` (Apple M4 MPS + CPU), `transformers==5.27.0`, `accelerate==1.16.0`, `scikit-learn==1.9.1`, `joblib==1.6.0`
- **Data & Parsing**: `datasets==5.2.0`, `pandas==3.1.2`, `numpy==2.5.5`, `pyarrow==26.0.1`, `tree-sitter==0.27.0`, `tree-sitter-c-sharp==0.24.0`
- **UI & Reporting**: `streamlit==1.68.0`, `matplotlib==3.11.2`, `seaborn==0.13.2`, `requests==2.34.2`
- **Testing**: `pytest==9.2.0`

## 4. Directory Structure
- Root launch scripts: `run_app.ps1` (Windows PowerShell) and `run_app.sh` (macOS/Linux), both using project-local `.venv` with configurable `--port` / `-Port` and `--headless` / `-Headless`.
- `1_Source/application/`: `config.py`, `inference.py`, `cli.py`, `app.py`, `ui_state.py`, `demo_samples.py`, `components/metrics_view.py`, `views/` (`classify.py`, `train.py`, `evaluate.py`, `dataset.py`, `models.py`)
- `1_Source/dataset/`: `schema.py`, `dataset_builder.py`, `version_builder.py`, `collectors/` (`base.py`, `inferredbugs_collector.py`, `cvefixes_collector.py`, `github_collector.py`, `existing_datasets_collector.py`, `commitpack_collector.py`), `preprocessors/` (`csharp_parser.py`, `cleaner.py`, `ast_features.py`, `enhanced_ast_features.py`, `roslyn_features.py`, `context_resolver.py`, `roslyn_context_features.py`, `roslyn_analyzer/`), `validators/` (`deduplicator.py`, `quality_validator.py`, `splitter.py`, `auditor.py`)
- `1_Source/models/`: `baseline.py`, `improved_models.py`, `codebert_classifier.py`, `evaluator.py`, `trainer.py`, `error_analyzer.py`, `experiment_manager.py`, `cv_evaluator.py`
- `1_Source/utilities/`: `logging_utils.py`, `io_utils.py`, `seed_utils.py`
- `1_Source/tests/`: `conftest.py`, `test_dataset.py`, `test_models.py`, `test_improved_models.py`, `test_audit_and_errors.py`, `test_experiments_and_registry.py`, `test_enhanced_features_and_expansion.py`, `test_project_aware_and_error_analysis.py`, `test_inference.py`, `test_evaluation.py`, `test_cli.py`, `test_gui.py`, `test_integration.py`, plus `fixtures/sample_csharp_project/`
- `2_Dataset/`: `raw/`, `processed/`, `splits/` (`v1_original`), `versions/{v2_audited, v3_expanded}/`, `demo_samples.json`, `dataset_metadata.json`
- `3_Temporal/`: `logs/`, `temporary/` (`roslyn_feature_cache.json`, `roslyn_context_feature_cache.json`)
- `4_Build/`: `models/` (`model_registry.json` + `best_model/` + `v1`–`v4` model artifacts), `experiments/`, `reports/` (`dataset_audit*`, `error_analysis*`, `v1_original_v2_ast/`, `v2_audited/`, `v2_audited_v3_ablation/`, `v3_on_v2_test/`, `v3_expanded/`, `v4_context_cv/`, `v4_context_v3_expanded/`, `v4_context_v2_audited/`, `v4_v2_audited_context_ablation/`), `predictions/`
- `5_Documentation/`: `dataset_documentation.md`, `dataset_audit_report.md`, `dataset_expansion_methodology.md`, `error_analysis_report.md`, `project_aware_analysis_methodology.md`, `model_documentation.md`, `evaluation_documentation.md`, `gui_documentation.md`

## 5. Dataset Sources & Audit Summary
- **Sources (`v1_original`, `9,194` raw -> `4,967` deduplicated samples, `690` repos)**: `InferredBugs` (`4,650`, MIT), `CrossVul` (`245`, Apache-2.0 / CC-BY-4.0), `CVEfixes` (`68`, Apache-2.0 / CC-BY-4.0), `GitHub` (`4`, MIT/Apache-2.0).
- **Phase 2 Quality Audit (`4_Build/reports/dataset_audit/dataset_audit.md`)**:
  - `1,366 / 2,063` (`66.2%`) complete pairs lacked verifiable local defect-fix cues (`RESOURCE_LEAK`: `29.09%` verified; `NULL_DEREFERENCE`: `33.33%` verified; security/GitHub pairs: `100%` verified).
  - `841` unpaired singletons, `184` large rewrite pairs (`>60%` lines changed), `65` minor syntax-error samples (`error_ratio <= 0.15`), and `93.6%` `InferredBugs` skew.
- **Versioned Audited Dataset (`v2_audited`, `2_Dataset/versions/v2_audited/`)**: `1,394` verified paired samples (`Clean=697`, `Bugged=697`; `Method=1,078`, `Class=316`; `351` repos; `581` pairs; `syntax_valid_rate=96.84%`).
- **Versioned Expanded Dataset (`v3_expanded`, `2_Dataset/versions/v3_expanded/`)**: Merged `v2_audited` with `850` verified BigCode CommitPack C# pairs (`1,700` records across `602` permissive repos, excluding all held-out test repos) -> **`3,072`** deduplicated paired samples (`Clean=1,536`, `Bugged=1,536`; `Method=2,594`, `Class=478`; `950` repos; `commitpack=1,680`, `inferredbugs=1,222`, `crossvul=114`, `cvefixes=52`, `github=4`; `syntax_valid_rate=98.21%`).

## 6. Dataset Construction & Splitting
- Cleaned with `tree-sitter-c-sharp` (`min_chars=30`, `max_chars=3500`, `min_lines=2`, `max_lines=120`, `max_syntax_error_ratio=0.15`), deduplicated via exact SHA-256, AST-normalized SHA-256, and SimHash LSH (`Jaccard >= 0.90`).
- Repository-grouped Union-Find `70/15/15` splits (`seed=42`, `leakage_checks_passed=True`, `repository_disjoint=True`, `cross_split_near_dups=0`):
  - `v1_original`: `train=3,476` (`499` repos), `val=746` (`110` repos), `test=745` (`81` repos).
  - `v2_audited`: `train=976` (`237` repos), `val=210` (`49` repos), `test=208` (`65` repos).
  - `v3_expanded` (all `65` `v2_audited` test repos pinned to `test`): `train=2,148` (`695` repos), `val=460` (`113` repos), `test=464` (`142` repos).

## 7. Model Architecture
- **Baselines (`baseline.py`)**: Word TF-IDF (1–2 n-grams) + `char_wb` TF-IDF (3–5 n-grams) + `LogisticRegression` (`baseline_lr`) or calibrated `LinearSVC` (`baseline_svm`).
- **AST, Roslyn Semantic & Hybrid ML (`ast_features.py`, `enhanced_ast_features.py`, `roslyn_features.py`, `improved_models.py`)**:
  - `baseline_ast`: 45 Tree-Sitter C# AST & scope-aware structural features.
  - `enhanced_ast`: 86 AST/dataflow/control-flow/exception/concurrency features + identifier-free AST node-type sequence n-grams (`ASTNodeSequenceTransformer`).
  - `roslyn_semantic`: 22 local `.NET 9` (`Microsoft.CodeAnalysis.CSharp 4.14.0`) SemanticModel diagnostic, `IDisposable`, and `AnalyzeDataFlow`/`AnalyzeControlFlow` features (cached on disk, zero fallback if `.NET` unavailable).
  - `combined_all`: merges `enhanced_ast` + `roslyn_semantic` + AST sequence TF-IDF + word/char TF-IDF with validation-tuned `C` and blend weights across `ast_hgb`, `ast_rf`, `hybrid_lr`, and `hybrid_ensemble`.
  - `roslyn_project_context` (`roslyn_context_features.py`, `context_resolver.py`, upgraded `.NET 9` `RoslynAnalyzer`): **47** features (22 span-scoped base + 8 always-measured metadata + 17 context-dependent call-graph/ownership/nullability features left as `np.nan` when missing; `ContextAwareImputerScaler` for linear/RF models + `AllNanColumnGuard` for HGB). Supports `.sln`/`.csproj`/enclosing files.
  - `combined_context`: merges `enhanced_ast` (86) + `roslyn_project_context` (47) + AST sequence TF-IDF + word/char TF-IDF across `ast_hgb`, `ast_rf`, `hybrid_lr`, `hybrid_ensemble`, and `pair_contrastive_lr` (using internal repo-grouped `StratifiedGroupKFold` CV tuning).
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
- Offline unit & GUI tests (`pytest 1_Source/tests -m "not integration" -v`): **45 passed, 0 failed** (including 6 new tests in `test_project_aware_and_error_analysis.py` covering multi-dimensional error analysis, `DemoApp.sln` / `.csproj` Roslyn context, non-zeroed missing context & `ContextAwareImputerScaler`, label-free context resolution, repo-grouped CV + operating points, `pair_contrastive_lr`, and project-aware `classify_csharp_code`).
- Integration tests (`pytest 1_Source/tests -m integration -v`): **3 passed, 0 failed** (verifies zero leakage on `v1_original`, `v2_audited`, and `v3_expanded`, `ModelRegistry` + offline `best_model` inference on Method & Class, and full 5-view Streamlit smoke run).
- Complete suite (`pytest 1_Source/tests -v`): **48 passed, 0 failed**.
- Live macOS launch verification: `./run_app.sh --port 8519 --headless` started cleanly and returned `ok` on `http://127.0.0.1:8519/_stcore/health`.

## 13. Evaluation Status
- **Phase 1 (`v1_original`, `test=745`)**: `codebert` (`Prec=0.6190, Rec=0.1040, F1=0.1781, PR-AUC=0.5519`), `unixcoder` (`Prec=0.6038`), `baseline_lr` (`Prec=0.5581`), `baseline_svm` (`Prec=0.5278`).
- **Phase 2 (`v2_audited`, `test=208`, `baseline_ast`)**: `ast_rf` (val winner: `Prec=0.6458, Rec=0.2981, F1=0.4079, PR-AUC=0.6174`), `hybrid_lr` (`Prec=0.6800, Rec=0.3269, F1=0.4416, PR-AUC=0.6247`), `hybrid_ensemble` (`Prec=0.6545, Rec=0.3462, F1=0.4528`).
- **Phase 3 Group A (`v2_audited`, `test=208`, `combined_all` / `enh_ast`)**: `hybrid_ensemble` (`Prec=0.6447, Rec=0.4712, F1=0.5444, Macro_F1=0.5985, PR-AUC=0.6142`), `hybrid_lr` (`Prec=0.6479, Rec=0.4423, F1=0.5257, ROC-AUC=0.6374, PR-AUC=0.6332`), `hybrid_lr enh_ast` (`Prec=0.6180, Rec=0.5288, F1=0.5699`).
- **Phase 3 Group B (`v3_expanded`, `val=460`, `test=464`, `142` unseen repos)**:
  - Validation winner (`ast_hgb__v3_expanded__v3_base`): val `Prec=0.8000, Rec=0.2435` -> test `Prec=0.6757` (`95%` CI `[0.5627, 0.7714]`), `Rec=0.2155, F1=0.3268, PR-AUC=0.6091, CM=[[208,24],[182,50]]`.
  - Best ranking (`hybrid_lr__v3_expanded__v3_combined`): test **`PR-AUC=0.6504, ROC-AUC=0.6451`**, `Prec=0.7302, Rec=0.1983, F1=0.3119`.
  - High-precision `combined_all` models on `v3_expanded` test: `hybrid_ensemble__v3_expanded__v3_combined` (`Prec=0.8095`, CI `[0.6670, 0.9002]`, `Rec=0.1466, F1=0.2482, PR-AUC=0.6462, pred=42`), `ast_rf__v3_expanded__v3_combined` (`Prec=0.8205`, CI `[0.6733, 0.9102]`, `Rec=0.1379`).
  - Transfer on locked `v2_audited` test (`test=208`): `ast_hgb__v3_expanded__v3_base` (`Prec=0.6098`), `hybrid_lr__v3_expanded__v3_combined` (`Prec=0.6667, Rec=0.2500, F1=0.3636, PR-AUC=0.6156`), `ast_rf__v3_expanded__v3_combined` (`Prec=0.7407, Rec=0.1923`).
- **Phase 4 (`v4_*` Project/Enclosing-File Context & 5-Fold Repo-Grouped CV, `v3_expanded/test = 464`, `142` repos)**:
  - Validation #1 winner (`hybrid_ensemble__v3_expanded__v4_comb_ctx`, `mean_PR=0.6874`): held-out `v3_expanded/test` `Prec=0.7532` (`[0.6465, 0.8360]`), **`Rec=0.2500`** (`F1=0.3754, ROC-AUC=0.6571, PR-AUC=0.6704, th=0.6275`); at frozen `balanced_recall_p70` (`th=0.5644`): `Prec=0.7105, Rec=0.3491, F1=0.4682`. On locked `v2_audited/test`: `Prec=0.7419, Rec=0.2212, F1=0.3407, PR-AUC=0.6308`.
  - Context ablation delta (`v3_expanded/test`): `roslyn_project_context` (`hybrid_ensemble__v3_expanded__v4_roslyn_ctx`) more than doubled recall vs isolated `roslyn_semantic` (`0.1164 -> 0.2457`) at `0.7500` precision and reached **`PR-AUC=0.6748`**.
  - High-precision `ast_hgb__v3_expanded__v4_comb_ctx` (Val #3, `th=0.7342`): reached **`83.33%`** (`[0.7197, 0.9069]`, `Rec=0.2155`) on `v3_expanded/test` and **`81.48%`** (`[0.6330, 0.9182]`, `Rec=0.2115`) on `v2_audited/test`.
- **80% Bugged precision target under strict #1 validation selection**: **No** (`75.32%` on `v3_expanded`, `74.19%` on `v2_audited`), though recall doubled (`10.40% -> 25.00%`–`34.91%`) and `ast_hgb__v3_expanded__v4_comb_ctx` achieved `83.33%` / `81.48%` on both held-out sets at `~21%` recall.

## 14. Known Limitations
- Even on verified pairs (`v2_audited`), generalization drops from `83.82%` (validation) to `64.58%` (test) across completely unseen repositories.
- Isolated snippet classification lacks project-wide compilation, call graphs, and inter-procedural dataflow needed for many `InferredBugs` warnings, and does not pinpoint exact bug line locations.
- Security subsets (`CrossVul`, `CVEfixes`) remain small in the audited test split (`20` and `22` samples respectively).
- Live GUI startup and tests were verified on macOS (`Python 3.13.16`); `run_app.ps1` and Windows `ctypes` PID checks were written for Windows portability but not tested on a live Windows host.

## 15. Remaining Tasks
- Future improvements outside the current submission: expand verified multi-repository C# bug-fix mining (`>= 10k` samples), enrich snippets with Roslyn semantic/dataflow summaries, and explore pairwise contrastive / AST-diff fine-tuning.
