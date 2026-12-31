# Complete Project State, Source Code & Experiments Reference (`2026-12-26`)

> Self-contained technical handbook for **CISE_Project2_v2** (**C# Source Code Bug Detection Classifier**), capturing the exact workspace state, module-by-module source architecture, cleanup log, dataset statistics, full experiment results, real-world GitHub demo, and QA verification record as of `2026-12-26T17:58:27+02:00`.

---

## 1. Project Identity, Objectives & High-Level Status

- **Course**: Computational Intelligence in Software Engineering (UBB).
- **Task**: Locally executable supervised binary classifier for C# source code — individual methods and complete classes — classifying snippets into **`Clean (0)`** or **`Bugged (1)`**.
- **Course Target**: Accuracy `>= 80.00%` on an independent, repository-family-disjoint held-out test set (secondary safeguard: `>= 70.00%` recall for both `Clean` and `Bugged`).
- **Target Status**: **NOT achieved.** Reported transparently across both evaluation records:
  - **2026-12-26 Rebuilt Workspace** (`13,042` samples, `2,477` repos, `test=1,954`, `408` unseen repo families):
    - Frozen default `hybrid_ensemble` (`th=0.5099`): **`61.98%`** test accuracy (`72.47%` Clean rec, `51.48%` Bugged rec, `0.6155` Macro F1, `0.6759` ROC-AUC).
    - New `localized_block_mil` (`th=0.5226`, ranked #2 val / #1 test): **`62.64%`** test accuracy (`76.87%` Clean rec, `48.41%` Bugged rec, `0.6187` Macro F1, `0.6756` ROC-AUC).
  - **2026-12-10 Preserved Reference** (`12,944` samples, `2,578` repos, `test=1,940`, `406` unseen repo families, `15` models incl. frozen `UniXcoder`/`CodeBERT`):
    - Frozen default `hybrid_ensemble` (`th=0.5404`): **`63.09%`** test accuracy (`76.60%` Clean rec, `49.59%` Bugged rec, `0.6241` Macro F1, `0.6668` ROC-AUC).
- **Strict Constraints Followed**: Zero Git commands executed; zero historical report overwriting; zero test-set tuning or retroactive model re-selection; zero weakened/deleted tests; numbered directory structure preserved with no `archive/` or `versions/` directories.

---

## 2. Complete Directory Structure & File Inventory

Total Python files under `1_Source/`: **`79`**.

```text
CISE_Project2_v2/
├── 1_Source/
│   ├── application/                 # app.py, cli.py, config.py, demo_samples.py, inference.py, ui_state.py
│   │   ├── components/              # metrics_view.py
│   │   └── views/                   # classify.py, dataset.py, evaluate.py, models.py, train.py
│   ├── dataset/                     # canonical_builder.py, dataset_builder.py, schema.py
│   │   ├── collectors/              # base.py, commitpack_collector.py, cvefixes_collector.py,
│   │   │                            # existing_datasets_collector.py, github_collector.py,
│   │   │                            # github_commit_miner.py, github_repo_discovery.py, inferredbugs_collector.py
│   │   ├── preprocessors/           # ast_features.py, cleaner.py, context_resolver.py, csharp_parser.py,
│   │   │                            # enhanced_ast_features.py, roslyn_context_features.py, roslyn_features.py,
│   │   │                            # roslyn_pair_extractor.py, roslyn_analyzer/{Program.cs, RoslynAnalyzer.csproj, bin/Release/net9.0/RoslynAnalyzer.dll}
│   │   └── validators/              # auditor.py, confounder_audit.py, deduplicator.py, label_verifier.py,
│   │                                # provenance.py, quality_validator.py, splitter.py
│   ├── models/                      # baseline.py, codebert_classifier.py, cv_evaluator.py, embedding_extractor.py,
│   │                                # embedding_models.py, error_analyzer.py, evaluator.py, experiment_manager.py,
│   │                                # improved_models.py, learning_curve.py, localized_block_model.py, trainer.py
│   ├── utilities/                   # io_utils.py, logging_utils.py, seed_utils.py
│   └── tests/                       # 15 test files + conftest.py + fixtures/sample_csharp_project/DemoApp.sln
├── 2_Dataset/
│   ├── benchmarks/                  # (empty — legacy baseline_test_280.* absent prior to rebuild)
│   ├── manual_review/               # (empty — no GitHub manual-review run during rebuild)
│   ├── processed/                   # unified_dataset.{parquet,csv} (13,042 rows)
│   ├── raw/                         # commitpack/, inferredbugs/, (crossvul/ failed HTTP 503)
│   ├── real_world_demo/             # README.md, sample_bugged.cs, sample_fixed.cs, provenance.json, demo_prediction_output.json
│   ├── splits/                      # train.{parquet,csv} (9,128), val.{parquet,csv} (1,960), test.{parquet,csv} (1,954)
│   ├── dataset_metadata.json        # Canonical rebuilt dataset metadata (2026-12-26)
│   └── demo_samples.json            # 7 manually verified GUI demo snippets
├── 3_Temporal/                      # Runtime logs & Roslyn feature caches (regenerated locally)
├── 4_Build/
│   ├── experiments/                 # 8 immutable exp_*.json run records
│   ├── models/                      # 8 model dirs + best_model/ (hybrid_ensemble copy) + model_registry.json
│   ├── predictions/                 # 8 test_predictions_<model>.csv files
│   └── reports/                     # confounder_audit.json, evaluation_report.{json,md}, validation_model_comparison.json,
│                                    # localized_experiment_report.json, 14 PNG charts, + 3 untouched dec10_reference_* files
├── 5_Documentation/                 # architecture_documentation.md, dataset_documentation.md, evaluation_documentation.md,
│                                    # gui_documentation.md, model_documentation.md, presentation_guide.md,
│                                    # project_aware_analysis_methodology.md
├── 6_AgentSessions/                 # 2026-12-26-presentation-prep-localized-mil-session.md,
│                                    # 2026-12-26-complete-project-state-source-and-experiments.md
├── .venv/                           # Python 3.13.16 virtual env + cise_project_source.pth -> 1_Source/
├── README.md
├── VERSION_SUMMARY.md
├── requirements.txt                 # 18 exact pinned packages
├── run_app.sh                       # macOS/Linux Streamlit launcher
└── run_app.ps1                      # Windows PowerShell Streamlit launcher
```

*(Note: Previous Dec 10 session notes in `6_AgentSessions/` were not present on disk when saving on `2026-12-26`.)*

---

## 3. Detailed Source-Code Reference (Module by Module)

### 3.1 `1_Source/application/` (UI, CLI, Configuration & Inference)
- **`config.py`**: Central path constants (`PROJECT_ROOT`, `SOURCE_DIR`, `DATASET_DIR`, `SPLITS_DATA_DIR`, `METADATA_PATH`, `TEMPORAL_DIR`, `MODELS_DIR`, `BEST_MODEL_DIR`, `REPORTS_DIR`, `DOCS_DIR`, etc.), `DEFAULT_DATASET_VERSION="canonical"`, `DEFAULT_FEATURE_PROFILE="combined_context"`, and typed config dataclasses (`DatasetConfig`, `SplitConfig`, `BaselineConfig`, `TransformerConfig`, `EvaluationConfig`, `InferenceConfig`). `get_dataset_paths()` returns canonical paths (parameter kept for test compatibility).
- **`inference.py`**: `BugDetectionInferenceEngine` (cached thread-safely via `get_inference_engine()`; `clear_inference_cache()` helper) loads `baseline`, `improved_ml`, `localized_ml`, `embedding_ml`, or `transformer` artifacts offline. Performs cleaning, Tree-sitter syntax/type detection (`Method`/`Class`), optional `.csproj`/`.sln` Roslyn inspection with explicit unresolved-package warnings, scoring against frozen validation threshold, calibration flag reporting, latency timing (`ms`), and disclaimer output.
- **`cli.py`**: `argparse` CLI supporting `collect`, `preprocess`, `mine-github`, `build-dataset`, `confounder-audit`, `split`, `audit-dataset`, `error-analysis`, `advanced-error-analysis`, `list-models`, `train`, `evaluate`, `predict`, `analyze-project`, `cv-experiments`, `learning-curve`, and `app`.
- **`app.py`**, **`ui_state.py`**, **`demo_samples.py`**, **`components/metrics_view.py`**: Zero-emoji offline Streamlit app (`Classify`, `Training`, `Evaluation`, `Dataset Inspection`, `Models`), `@st.cache_resource` inference caching, `@st.cache_data` metadata/registry caching, `TrainingJobManager` subprocess runner guarded by `3_Temporal/temporary/active_training_job.json`, and 7-sample demo loader.
- **`views/`**:
  - `classify.py`: Paste/upload `.cs`, Demo Mode (`demo_samples.json`), optional `.csproj`/`.sln` context + `Load Included DemoApp.sln Fixture`, model switcher across registered Available models.
  - `train.py`: Non-blocking local training against canonical splits with parameter validation (`validate_training_params`) and live log tail.
  - `evaluate.py`: Displays validation & saved test metrics, confusion matrix, ROC/PR charts, downloadable reports, and on-demand frozen-threshold test evaluation. Supports `ImprovedBugClassifier`, `EmbeddingBugClassifier`, and `LocalizedBlockBugClassifier` context inputs.
  - `dataset.py`: Paginated (`20` rows/page) canonical dataset browser with split/label/source/type/search filters and CSV export.
  - `models.py`: Read-only table over `4_Build/models/model_registry.json` + active Classify model selector.

### 3.2 `1_Source/dataset/` (Collection, Parsing, Features, Validation & Splitting)
- **`schema.py`**: Defines `REQUIRED_COLUMNS` (`12`), `AUX_COLUMNS` (`15` provenance/metadata cols), `VALID_LABELS = {0, 1}`, `VALID_SAMPLE_TYPES = {"Method", "Class"}`, `VALID_CONFIDENCES`, and `DatasetRecord` dataclass with auto-populated provenance fields.
- **`dataset_builder.py`**: Shared `AVAILABLE_SOURCES`, `load_raw_records()`, `run_collection()` (orchestrates all 5 collectors), `run_preprocess_and_build()`, and `run_split()`.
- **`canonical_builder.py`**: Builds the single canonical dataset: `load_raw_records()` → `clean_and_filter_records()` → `_enrich_provenance_columns()` → `_exclude_baseline_benchmark_records()` → `deduplicate_and_detect_conflicts()` → `_retain_strict_verified_pairs()` → `split_dataset()` → `mine_matched_clean_siblings()` (`50%` InferredBugs, `30%` CommitPack, 5-feature AST matching inside each split) → `verify_no_leakage()` → save Parquet/CSV + charts + `confounder_audit.json` + `dataset_metadata.json`.
- **`collectors/`**:
  - `base.py`: Abstract `BaseCollector` with retry/backoff HTTP session, state JSON, and JSONL caching.
  - `inferredbugs_collector.py`: Downloads `microsoft/InferredBugs` tarball, extracts `inferredbugs/csharp/*`, pairs `file_before.txt`/`file_after.txt` into Methods and Classes.
  - `commitpack_collector.py`: Streams `bigcode/commitpackft` + `bigcode/commitpack` C# shards (URL-encoding `#` → `%23`), 1-shard prefetch, Roslyn symbol-aligned extraction (`extract_aligned_pairs_batch`), clean sibling harvesting, and per-shard checkpointing.
  - `existing_datasets_collector.py`: `CrossVulCSharpCollector` (HuggingFace `datasets-server` filter API; HTTP 503 during Dec 26 rebuild) + `CANDIDATE_DATASET_ASSESSMENT` documenting why Juliet/CyberNative/BigVul/Defects4J are excluded.
  - `cvefixes_collector.py`: Optional C# CVE collector (not run on Dec 26 rebuild).
  - `github_repo_discovery.py`, `github_commit_miner.py`, `github_collector.py`: Resumable authenticated GitHub API repo discovery & commit miner (`GITHUB_TOKEN` optional; facade `GitHubBugFixCollector`).
- **`preprocessors/`**:
  - `cleaner.py`: Enforces length (`30–3,500` chars, `2–120` lines), C# heuristic check, and syntax policy (`error_ratio <= 0.15` retained with warning flag).
  - `csharp_parser.py`: `tree-sitter-c-sharp` parser with standalone method `class __Wrapper__` fallback, `is_likely_csharp()`, `extract_methods()`, `extract_classes()`, `normalize_csharp_code()`, and `has_meaningful_code_change()`.
  - `ast_features.py`: `45` base Tree-sitter AST features (`disposable_creations`, `managed/unmanaged_disposable`, `using`, `Dispose`/`Close`, `try`/`finally`, `as_casts`, `nullable_returning_calls`, `null_checks`, `?.`, `??`, locks, empty catches, SQL/TLS/deser/XSS/file signals, complexity, length, syntax errors).
  - `enhanced_ast_features.py`: `105` features (`45` base + `60` enhanced: factory disposables, variable-scoped null-guard checks, reference-parameter dereference ratios, nested loops, bounds/zero guards, blocking async/ConfigureAwait, crypto/regex/XML checks) + `ASTNodeSequenceTransformer` (identifier-free AST node n-grams).
  - `roslyn_features.py`: `22` span-scoped `.NET 9` Roslyn semantic features (cached at `3_Temporal/temporary/roslyn_feature_cache.json`, graceful zero fallback).
  - `roslyn_context_features.py`: `25` context features (`8` always-measured metadata + `17` context-dependent semantic/call-graph metrics left `NaN` when unavailable) + `ContextAwareImputerScaler` + `inspect_csharp_project()` (disk cache at `3_Temporal/temporary/roslyn_context_feature_cache.json`).
  - `context_resolver.py`: Label-free enclosing-file resolver matching `inferredbugs`/`crossvul`/`github` records strictly by normalized code.
  - `roslyn_pair_extractor.py` & `roslyn_analyzer/{Program.cs, RoslynAnalyzer.csproj}`: `.NET 9` (`Microsoft.CodeAnalysis.CSharp 4.14.0`) tool loading `308` framework references (`Microsoft.NETCore.App` + `AspNetCore.App`), `.sln`/`.csproj` workspaces (max `200` files / `5 MB`), explicit unresolved `<PackageReference>` reporting, span-scoped diagnostics, and symbol-aligned `extract_pairs` mode.
- **`validators/`**:
  - `provenance.py`: `canonicalize_repo_family()` (strips `.git`, fork/mirror/backup suffixes), `build_repository_url()`, `load_baseline_benchmark_exclusions()`.
  - `label_verifier.py`: Multi-level deterministic diff verifier (`verified` / `manual_review` CSV export / `rejected`) enforcing net-positive category fixes and rejecting cosmetic edits, pure identifier renames, and oversized rewrites.
  - `deduplicator.py`: 4-level dedup (exact SHA-256, whitespace-normalized, AST identifier-normalized, 5-gram AST SimHash near-dup Jaccard `>= 0.90`) dropping conflicting labels.
  - `splitter.py`: Union-Find connected-component splitting by `repo_family`, repo name/tail, `commit_id`, `pair_id`, `parent_sample_id`, hashes, and SimHash clusters; `verify_no_leakage()` asserts disjointness.
  - `confounder_audit.py`: 5 shortcut probes (`ConfLen`, `ConfComplexity`, `ConfSource`, `ConfSampleType`, `ConfCtxMeta`) + `PureASTSanity`.
  - `quality_validator.py` & `auditor.py`: Schema checks, statistics, distribution PNGs, and pair audit reporting.

### 3.3 `1_Source/models/` (Models, Training, Evaluation & Registry)
- **`baseline.py`**: `BaselineBugClassifier` — Word (`1–2`) + Char (`3–5`) TF-IDF + `LogisticRegression` (`baseline_lr`) or repo-grouped calibrated `LinearSVC` (`baseline_svm`).
- **`improved_models.py`**: `ImprovedBugClassifier` supporting `ast_hgb`, `ast_rf`, `ast_et`, `hybrid_lr`, `hybrid_ensemble`, `pair_contrastive_lr` across 6 feature profiles (canonical default: `combined_context` = `105` AST + `47` Roslyn/context + AST n-grams + TF-IDF). `AllNanColumnGuard` handles 100%-`NaN` columns for HGB; `_build_repo_cv_spec()` shares repo-grouped `StratifiedGroupKFold` calibration logic; `hybrid_ensemble` tunes weights over a 10-point simplex grid via repo-grouped inner OOF CV.
- **`localized_block_model.py`** *(added 2026-12-26)*:
  - `CodeBlock` dataclass & `split_csharp_into_blocks(code, max_blocks=16, min_chars=25, max_chars=1200)`: Tree-sitter decomposition into structured control blocks (`if`, `try`, `catch`, `using`, `lock`, `for`, `foreach`, `while`, `do`, `switch`) + overlapping 4-statement windows (`stride=2`), deduplicated in source order, capped at `16`, `full_snippet` fallback for `<= 6` lines or `<= 1` sub-block.
  - `extract_block_ast_features(block_code, parent_lines)`: `51` dense features (`45` base AST + `block_relative_lines`, `local_unmanaged_disposable_flag`, `local_unguarded_deref_density`, `local_has_null_source_no_guard`, `local_empty_catch_flag`, `local_security_flag`).
  - `LocalizedBlockBugClassifier`:
    - **Stage A**: `block_hgb` (`HistGradientBoostingClassifier`, depth `4`, `250` iters, `min_samples_leaf=20`, `l2=3.0`) + `block_lex_lr` (word `1–2` TF-IDF `12,000` feats + scaled `51` local AST feats + `LogisticRegression(C=0.5)`), trained with bag-normalized weights `1 / k_i`. Generates **strict out-of-fold probabilities via `StratifiedGroupKFold(n_splits=5)` grouped by `repo_family`** before refitting Stage A on full train.
    - **Stage B**: `14` MIL aggregate features (`max`, `top2_mean`, `p90`, `mean`, `min`, `std`, `max_minus_mean`, `damped_noisy_or`, `frac_gt_50`, `frac_gt_60`, `frac_gt_70`, `max_hgb`, `max_lex`, `log_num_blocks`). Fits both `pure_mil_head` (ablation) and combined `[14 MIL + 152 global AST/Roslyn]` HGB+LR soft-blend (`combined_hgb_weight` tuned via repo-family OOF CV; learned **`0.75`** on rebuilt train).
    - Public API: `fit`, `predict_proba`, `predict_pure_mil_proba`, `explain_blocks(code, top_k=3)`, `save` (`model_type="localized_ml"`), `load`.
- **`embedding_extractor.py` & `embedding_models.py`**: Cached L2-normalized mean+max pooled embeddings (`1,536` dims) from `microsoft/unixcoder-base-nine` and `microsoft/codebert-base` (MPS `float16` + `attn_implementation="eager"` safe), powering 8 embedding/hybrid variants (`emb_*`).
- **`codebert_classifier.py`**: End-to-end transformer fine-tuning classifier with head+tail truncation, sliding-window aggregation, length-bucket sampling, and layer freezing.
- **`trainer.py`**: Orchestrates training across `SUPPORTED_TRAIN_MODELS`, validation-only accuracy threshold selection, experiment recording, registry updates, `best_model/` copying, and single-pass held-out test evaluation with Wilson + 2,000-rep repo-clustered bootstrap 95% CIs.
- **`evaluator.py`**, **`cv_evaluator.py`**, **`error_analyzer.py`**, **`learning_curve.py`**, **`experiment_manager.py`**: Metrics, CIs, plotting, repo-family CV, multi-dimensional error analysis, learning curves, immutable `exp_*.json` records, and cross-platform POSIX-relative `ModelRegistry`.

### 3.4 `1_Source/utilities/`, `1_Source/tests/` & Launch Scripts
- **`utilities/`**: `io_utils.py` (atomic JSON/JSONL, Parquet/CSV, SHA-256), `logging_utils.py`, `seed_utils.py` (deterministic seeds + `cpu`/`mps`/`cuda`).
- **`tests/` (`15` test files)**: `test_audit_and_errors.py`, `test_audit_validation_and_fixes.py`, `test_cli.py`, `test_dataset.py`, `test_enhanced_features_and_expansion.py`, `test_evaluation.py`, `test_expansion_pipeline.py`, `test_experiments_and_registry.py`, `test_gui.py`, `test_improved_models.py`, `test_inference.py`, `test_integration.py`, `test_localized_block_model.py` *(new, 5 tests)*, `test_models.py`, `test_project_aware_and_error_analysis.py`, plus `fixtures/sample_csharp_project/DemoApp.sln`.
- **`requirements.txt`**: `18` pinned packages (`torch==2.15.0`, `transformers==5.27.0`, `datasets==5.2.0`, `accelerate==1.16.0`, `scikit-learn==1.9.1`, `pandas==3.1.2`, `numpy==2.5.5`, `pyarrow==26.0.1`, `tree-sitter==0.27.0`, `tree-sitter-c-sharp==0.24.0`, `streamlit==1.68.0`, `matplotlib==3.11.2`, `seaborn==0.13.2`, `requests==2.34.2`, `tqdm==4.70.1`, `joblib==1.6.0`, `pytest==9.2.0`, `huggingface-hub==2.6.0`).
- **`run_app.sh` & `run_app.ps1`**: Cross-platform Streamlit launchers validating `.venv` and `app.py`, binding `127.0.0.1` (`--port` / `-Port`, `--headless` / `-Headless`).

---

## 4. Source-Code Cleanup Log (`2026-12-26`)

| File | Cleanup Applied |
|---|---|
| `application/config.py` | Removed unused `BASELINE_BENCHMARK_PATH`, `DEFAULT_MODEL_NAME` |
| `application/inference.py` | Replaced stale `"v4_comb_ctx or v4_roslyn_ctx"` warning with `"hybrid_ensemble with combined_context"` |
| `application/ui_state.py` | Removed unused imports (`json`, `Tuple`, `MODELS_DIR`, `ExperimentManager`, `resolve_portable_path`) and unused session keys (`selected_demo_name`, `dataset_page`) |
| `application/views/evaluate.py` | Cleaned stale `"archived paths"` docstring on `_resolve_saved_report_dir` (kept signature for test compatibility) |
| `application/views/train.py` | Removed dead `running = True` assignment |
| `dataset/schema.py` | Removed unused `LABEL_TO_NAME`, `NAME_TO_LABEL` |
| `dataset/canonical_builder.py` | Removed unused alias `mine_matched_inferredbugs_clean_siblings`; reused `load_raw_records()`; fixed hardcoded `raw_dir` error message |
| `dataset/dataset_builder.py` | Replaced inline `import json` with `read_json` |
| `dataset/collectors/commitpack_collector.py` | Removed unused import `Iterable` and unused counter `pairs_collected` |
| `dataset/collectors/github_collector.py` | Removed unused imports (`Any`, `Dict`, `Optional`), unused `self.discovery`, dead `_discover_repositories()` |
| `dataset/preprocessors/ast_features.py` | Removed dead `assigned_disposable_vars` list |
| `dataset/preprocessors/enhanced_ast_features.py` | Added return annotation on `_parse_csharp_tree()`; dropped unused `stmt_byte_start` param on `_var_has_null_guard_before()`; fixed docstrings (`105` features) |
| `dataset/preprocessors/roslyn_features.py` | Removed dead `extract_roslyn_features()` |
| `dataset/preprocessors/roslyn_pair_extractor.py` | Removed unused import `Optional` |
| `dataset/validators/auditor.py` | Removed unused imports (`Optional`, `SplitConfig`, `split_dataset`, `save_dataframe`); added missing `Set` import; removed hardcoded repo names & `641 samples` prose |
| `dataset/validators/{confounder_audit,label_verifier,provenance}.py` | Removed unused imports (`List`, `Tuple`, `Tuple`) |
| `models/baseline.py`, `cv_evaluator.py`, `evaluator.py`, `learning_curve.py` | Removed unused imports (`List`, `compute_classification_metrics`, `PREDICTIONS_DIR`, `Optional`) |
| `models/codebert_classifier.py` | Added return annotations on `_make_collate_fn` and `_autocast_ctx` |
| `models/embedding_models.py` | Removed unused `List`, `**kwargs`, dead `sc_final`/`X_final`, duplicate if/else branch, and throwaway `comp_specs` instantiations; replaced bare `assert`s with `RuntimeError`; added missing-file check in `load()` |
| `models/error_analyzer.py` | Delegated `_source_precision_recall` to `_source_precision_recall_generic`; renamed unused `tn` → `_tn` |
| `models/experiment_manager.py` | Removed dead `ModelRegistry.get_model()` |
| `models/improved_models.py` | Extracted shared `_build_repo_cv_spec()`; reused `self.tabular_extractor` in `_transform_tabular()`; removed stale `"v2 artifacts"` docstring |
| `models/trainer.py` | Removed unused `SPLITS_DATA_DIR`, dropped unused params from `_select_best_model_on_validation()`, eliminated duplicate `write_json`, raised explicit `ValueError` for unknown `model_type` in `_load_model_from_dir()`, updated error message |
| `utilities/io_utils.py` | Removed dead `append_jsonl()` |

---

## 5. Canonical Dataset Pipeline & Complete Statistics

| Metric | Rebuilt (`2026-12-26`) | Dec 10 Preserved Reference |
|---|---:|---:|
| **Raw collected** | `19,764` (`commitpack=13,000`, `inferredbugs=6,764`, `crossvul=0` HTTP 503) | `22,232` (`commitpack=13,000`, `inferredbugs=8,728`, `crossvul=340`, `cvefixes=122`, `github=42`) |
| **After cleaning (`30–3,500` chars, `2–120` lines)** | `19,252` (`512` length rejects; `0` severe syntax drops; `93` minor retained) | `19,615` (`2,613` length rejects; `4` severe drops; `152` minor retained) |
| **Baseline benchmark exclusion (`baseline_test_280`)** | `0` *(legacy file absent)* | `712` |
| **After 4-level deduplication** | `17,329` (exact `943c/818d`, ws `14c/10d`, norm `16c/17d`, SimHash `82c/23d` across `49` clusters) | `17,285` (exact `837c/636d`, ws `9c/4d`, norm `16c/18d`, SimHash `77c/21d` across `46` clusters) |
| **Strict verified pairs retained (`×2` samples)** | `6,521` pairs → **`13,042`** samples | `6,472` pairs → **`12,944`** samples |
| **Hard clean siblings substituted** | `train`: `181` IB + `976` CP; `val`: `34` IB + `209` CP; `test`: `42` IB + `202` CP | `train`: `156` IB + `970` CP; `val`: `36` IB + `206` CP; `test`: `28` IB + `209` CP |
| **Final sources** | `commitpack=11,996` (`92.0%`), `inferredbugs=1,046` (`8.0%`) | `commitpack=11,998` (`92.7%`), `inferredbugs=886` (`6.8%`), `crossvul=56` (`0.4%`), `github=4` |
| **Methods / Classes** | `9,708` (`74.44%`) / `3,334` (`25.56%`) | `9,648` (`74.54%`) / `3,296` (`25.46%`) |
| **Unique repos / repo families** | `2,477` / `2,436` | `2,578` / `2,540` |
| **Splits (`train / val / test`)** | `9,128` (`1,679` fam) / `1,960` (`349` fam) / `1,954` (`408` fam) | `9,060` (`1,804` fam) / `1,944` (`330` fam) / `1,940` (`406` fam) |
| **Syntax-valid rate** | `99.51%` | `99.48%` |
| **Char length (`min/med/mean/p90/max`)** | `39 / 1013.0 / 1223.25 / 2544.9 / 3500` | `39 / 1010.0 / 1226.38 / 2571.0 / 3500` |
| **Line count (`min/med/mean/p90/max`)** | `2 / 27.0 / 33.04 / 68.0 / 120` | `2 / 27.0 / 33.23 / 68.0 / 120` |
| **Label confidence (`high / medium`)** | `12,971 / 71` | `12,863 / 81` |
| **Leakage checks** | `passed=True`, `repo_disjoint=True`, `repo_family_disjoint=True`, `near_dups=0` | `passed=True`, `repo_disjoint=True`, `repo_family_disjoint=True`, `near_dups=0` |

**Rebuilt Bug Categories (`6,521` Bugged)**: `NULL_DEREFERENCE` (`4,031`), `BOUNDARY_CHECK` (`826`), `EXCEPTION_HANDLING` (`640`), `RESOURCE_LEAK` (`638`), `CONCURRENCY_DEFECT` (`261`), `SECURITY_FIX` (`94`), `UNINITIALIZED_VALUE` (`31`).

**Rebuilt Strict Pair Verification Rejections**: `incomplete_or_unpaired=741`, `no_resource_disposal_fix=923`, `no_null_safety_fix=380`, `no_net_positive_null_dereference_fix=223`, `oversized_rewrite=115`, `no_net_positive_resource_leak_fix=70`, `comment_string_or_whitespace_only=32`, `no_uninitialized_value_fix=19`, `no_concurrency_defect_fix=10`, `no_net_positive_uninitialized_value_fix=1`.

**Confounder Audit (Rebuilt `val=1,960`, all passed)**: `ConfLen` (`LR=0.5153`, `HGB=0.5332`, ROC `0.5460`), `ConfComplexity` (`LR=0.5327`, `HGB=0.5286`, ROC `0.5537`), `ConfSource` (`0.5000`), `ConfSampleType` (`0.5000`), `ConfCtxMeta` (`LR=0.5015`, `HGB=0.5005`), `PureASTSanity` (`HGB=0.6194` acc / `0.6669` ROC-AUC).

---

## 6. Complete Experiment Results & Comparative Analysis

### 6.1 Rebuilt Workspace (`2026-12-26`, `val=1,960`, `test=1,954`, `408` Unseen Repo Families)

Source files: `4_Build/reports/validation_model_comparison.json`, `evaluation_report.{json,md}`, `localized_experiment_report.json`.

| Model | Train Time | Thresh | Val Acc (ROC / PR) | Test Acc [Wilson 95% CI] | Cluster 95% CI | Clean Rec | Bugged Rec | Macro F1 | Test ROC | Test PR |
|---|---:|---:|---:|---|---|---:|---:|---:|---:|---:|
| **`hybrid_ensemble` *(Val Winner)*** | `273.8 s` | `0.5099` | **`0.6383`** (`0.6902` / `0.7113`) | `0.6198` `[0.5980, 0.6410]` | `[0.6005, 0.6388]` | `0.7247` | `0.5148` | `0.6155` | **`0.6759`** | **`0.6976`** |
| **`localized_block_mil` *(New)*** | **`74.4 s`** | `0.5226` | `0.6378` (`0.6842` / `0.7037`) | **`0.6264`** `[0.6047, 0.6476]` | `[0.6074, 0.6455]` | `0.7687` | `0.4841` | **`0.6187`** | `0.6756` | `0.6881` |
| `hybrid_lr` | `143.3 s` | `0.5471` | `0.6306` (`0.6692` / `0.6728`) | `0.6203` `[0.5985, 0.6415]` | `[0.5993, 0.6402]` | `0.6991` | `0.5415` | `0.6179` | `0.6558` | `0.6578` |
| `ast_hgb` | `48.9 s` | `0.5130` | `0.6347` (`0.6784` / `0.7030`) | `0.6157` `[0.5939, 0.6370]` | `[0.5977, 0.6338]` | `0.7503` | `0.4811` | `0.6086` | `0.6741` | `0.6851` |
| `ast_et` | `28.4 s` | `0.5038` | `0.6255` (`0.6712` / `0.6859`) | `0.6105` `[0.5887, 0.6319]` | `[0.5927, 0.6291]` | `0.6970` | `0.5241` | `0.6076` | `0.6511` | `0.6732` |
| `baseline_svm` | `16.4 s` | `0.5292` | `0.6296` (`0.6586` / `0.6648`) | `0.6075` `[0.5856, 0.6289]` | `[0.5893, 0.6257]` | `0.7318` | `0.4831` | `0.6013` | `0.6384` | `0.6464` |
| `ast_rf` | `29.6 s` | `0.4656` | `0.6352` (`0.6832` / `0.6978`) | `0.6044` `[0.5825, 0.6259]` | `[0.5837, 0.6248]` | `0.6510` | **`0.5578`** | `0.6035` | `0.6675` | `0.6875` |
| `baseline_lr` | `14.2 s` | `0.5377` | `0.6199` (`0.6527` / `0.6558`) | `0.5998` `[0.5779, 0.6213]` | `[0.5812, 0.6185]` | `0.6807` | `0.5189` | `0.5972` | `0.6336` | `0.6392` |
| `localized_block_mil` *(Pure MIL)* | *(incl.)* | `0.5309` | `0.6255` (`0.6641` / `0.6694`) | `0.6141` | — | `0.7564` | `0.4719` | `0.6062` | `0.6463` | `0.6628` |

**Confusion Matrices (`test=1,954`)**:
- `hybrid_ensemble`: `[[708, 269], [474, 503]]` (`TN=708, FP=269, FN=474, TP=503`).
- `localized_block_mil`: `[[751, 226], [504, 473]]` (`TN=751, FP=226, FN=504, TP=473`).

**Resource Efficiency (`localized_experiment_report.json`)**:
- `hybrid_ensemble`: `188.17 MB` on disk, `52.12 s` val batch inference, `130.08 MB` peak memory (`tracemalloc`).
- `localized_block_mil`: **`1.64 MB`** (`115×` smaller), **`12.01 s`** (`4.3×` faster), **`32.85 MB`** (`4.0×` lower peak memory). Pure MIL: `7.05 s`, `26.05 MB`.

**Subgroup Breakdown (`test=1,954`)**:

| Subgroup | `hybrid_ensemble` Acc (Clean / Bugged Rec / ROC) | `localized_block_mil` Acc (Clean / Bugged Rec / ROC) | Pure MIL Acc (Bugged Rec / ROC) |
|---|---|---|---|
| `1–2 (Low, n=677)` | `0.6824` (`—` / `0.7493` / `0.7551`) | `0.6809` (`—` / `0.7180` / `0.7436`) | `0.6499` (`0.7154` / `0.7050`) |
| `3–5 (Moderate, n=749)` | `0.6048` (`—` / `0.4704` / `0.6442`) | **`0.6155`** (`—` / `0.4282` / `0.6476`) | `0.6061` (`0.4113` / `0.6295`) |
| `6–10 (High, n=420)` | `0.5690` (`—` / `0.2487` / `0.5976`) | **`0.5810`** (`—` / `0.2275` / `0.5942`) | `0.5857` (`0.2011` / `0.5727`) |
| `11+ (Very High, n=108)` | `0.5278` (`—` / `0.0400` / `0.5938`) | **`0.5370`** (`—` / `0.0600` / `0.6076`) | `0.5556` (`0.0600` / `0.5507`) |
| `Method (n=1,454)` | `0.6272` (`0.7249` / `0.5296` / `0.6827`) | **`0.6369`** (`0.7662` / `0.5076` / `0.6866`) | — |
| `Class (n=500)` | `0.5980` (`0.7240` / `0.4720` / `0.6564`) | `0.5960` (`0.7760` / `0.4160` / `0.6420`) | — |
| `commitpack (n=1,762)` | `0.6095` (`0.7208` / `0.4983` / `0.6654`) | **`0.6180`** (`0.7741` / `0.4620` / `0.6637`) | — |
| `inferredbugs (n=192)` | **`0.7135`** (`0.7604` / `0.6667` / `0.7713`) | `0.7031` (`0.7188` / `0.6875` / **`0.7830`**) | — |

### 6.2 Dec 10 Preserved Reference (`15` Models, `val=1,944`, `test=1,940`, `406` Unseen Repo Families)

Source files: `4_Build/reports/dec10_reference_evaluation_report.{json,md}`.

| Model | Val Acc | Test Acc | Clean Rec | Bugged Rec | Macro F1 | Test ROC | Test PR |
|---|---:|---:|---:|---:|---:|---:|---:|
| **`hybrid_ensemble` *(Selected, `th=0.5404`)*** | **`0.6389`** | `0.6309` | `0.7660` | `0.4959` | **`0.6241`** | `0.6668` | `0.6841` |
| `emb_hybrid_ensemble` (`th=0.5664`) | `0.6343` | **`0.6320`** | `0.8021` | `0.4619` | `0.6210` | `0.6686` | `0.6846` |
| `ast_rf` (`th=0.5575`) | `0.6384` | `0.6273` | `0.8196` | `0.4351` | `0.6130` | **`0.6757`** | **`0.6946`** |
| `emb_ast_hybrid_hgb` (`th=0.5495`) | `0.6343` | `0.6222` | `0.8041` | `0.4402` | `0.6092` | `0.6699` | `0.6838` |
| `ast_hgb` (`th=0.5986`) | `0.6332` | `0.6196` | `0.8629` | `0.3763` | `0.5957` | `0.6722` | `0.6853` |
| `ast_et` (`th=0.5482`) | `0.6286` | `0.6160` | `0.8031` | `0.4289` | `0.6020` | `0.6542` | `0.6664` |
| `baseline_svm` (`th=0.5112`) | `0.6055` | `0.6062` | `0.6835` | `0.5289` | `0.6038` | `0.6325` | `0.6413` |
| `hybrid_lr` (`th=0.5692`) | `0.6142` | `0.6041` | `0.6979` | `0.5103` | `0.6006` | `0.6378` | `0.6435` |
| `baseline_lr` (`th=0.4805`) | `0.6111` | `0.5954` | `0.5969` | `0.5938` | `0.5954` | `0.6287` | `0.6393` |
| `emb_ast_hybrid_lr` (`th=0.4289`) | `0.5885` | `0.5768` | `0.4691` | `0.6845` | `0.5718` | `0.6149` | `0.6280` |
| `emb_ast_hybrid_mlp` (`th=0.5351`) | `0.5566` | `0.5613` | `0.6577` | `0.4649` | `0.5572` | `0.5780` | `0.5760` |
| `emb_codebert_lr` (`th=0.5380`) | `0.5694` | `0.5593` | `0.6856` | `0.4330` | `0.5521` | `0.5840` | `0.5923` |
| `emb_unixcoder_lr` (`th=0.4424`) | `0.5689` | `0.5521` | `0.4412` | `0.6629` | `0.5465` | `0.5789` | `0.5852` |
| `emb_unixcoder_mlp` (`th=0.4811`) | `0.5381` | `0.5397` | `0.4443` | `0.6351` | `0.5355` | `0.5543` | `0.5572` |
| `emb_codebert_mlp` (`th=0.6460`) | `0.5324` | `0.5284` | `0.8608` | `0.1959` | `0.4697` | `0.5362` | `0.5497` |

*(Dec 10 also measured: 5-fold CV `hybrid_ensemble` OOF `0.6249` / `ROC 0.6673`; learning curve `ast_hgb` `10%→100%` ROC `0.6284→0.6785`; legacy `baseline_test_280` read-only score `0.6536` / `ROC 0.7041` vs original `0.6500`.)*

### 6.3 Root-Cause Synthesis: Why `80%` Accuracy Remains Unmet
1. **Localized edit dilution**: 1–4 line null/bounds/disposal fixes disappear inside larger methods/classes (Bugged recall drops from `72–75%` at complexity `1–2` to `4–6%` at `11+`). Bag-level labels supervise every block noisily.
2. **Training-time compilation context gap**: `92%` of training snippets (`CommitPack`) lack `.csproj`/`.sln` graphs and NuGet dependencies (`CS0246`), leaving `17` inter-procedural Roslyn features `NaN`.
3. **Source skew & real-world commit noise**: `CommitPack` dominates (`92.0%`), whereas cleaner static-analysis pairs (`InferredBugs`) already hit **`70.3–71.4%` accuracy / `0.77–0.78` ROC-AUC**.
4. **Frozen embedding pooling loss**: Mean+max pooling of `UniXcoder`/`CodeBERT` into one vector washes out localized tokens (`55–56%` test accuracy).
5. **Conservative thresholds**: Optimal-accuracy thresholds (`0.51–0.54`) favor Clean recall; with ROC-AUC `~0.676`, threshold shifts alone cannot achieve `80%`.

---

## 7. Real-World Public GitHub Demonstration (`2_Dataset/real_world_demo/`)

- **Repository**: `FluentValidation/FluentValidation` (`Apache-2.0`)
- **Commit**: `bae8916523805170e5dee6ee3e23c2937d2e2ec3` (parent: `943979089b55664ceb8390547ea1eb84ee99252a`)
- **Issue**: `#2361` (*Fix ArgumentNullException in TestValidationResult when a failure has a null PropertyName*, +15 lines regression test in `src/FluentValidation.Tests/ValidatorTesterTester.cs`)
- **File / Method**: `src/FluentValidation/TestHelper/TestValidationResult.cs` → `NormalizePropertyName(string propertyName)`
- **Unseen Verification**: Confirmed 100% absent by repository name, `repo_family` (`fluentvalidation`), commit SHA, exact code hash, and normalized code hash from `train`, `val`, and `test`.
- **Exact Diff**:
  ```diff
   private static string NormalizePropertyName(string propertyName) {
  -    return Regex.Replace(propertyName, @"\[.*\]", string.Empty);
  +    return propertyName is null ? null : Regex.Replace(propertyName, @"\[.*\]", string.Empty);
   }
  ```
- **Recorded Production CLI Outputs** (`demo_prediction_output.json`):
  - `hybrid_ensemble` (`th=0.5099`): `sample_bugged.cs` → **`Bugged` (`75.80%`, `1,961 ms`)**; `sample_fixed.cs` → **`Clean` (`30.40%` Bugged / `69.60%` Clean, `1,821 ms`)** (`-45.39 pp`).
  - `localized_block_mil` (`th=0.5226`): `sample_bugged.cs` → **`Bugged` (`80.72%`, `180 ms`, block risk `0.6456`)**; `sample_fixed.cs` → **`Clean` (`24.96%` Bugged / `75.04%` Clean, `168 ms`, block risk `0.4127`)** (`-55.76 pp`).
- **Offline Reproduction**:
  ```bash
  .venv/bin/python -m application.cli predict --file 2_Dataset/real_world_demo/sample_bugged.cs
  .venv/bin/python -m application.cli predict --file 2_Dataset/real_world_demo/sample_fixed.cs
  .venv/bin/python -m application.cli predict --file 2_Dataset/real_world_demo/sample_bugged.cs --model-dir 4_Build/models/localized_block_mil
  ```

---

## 8. Verification, Build, Test & QA Record (`2026-12-26`)

| Check | Exact Result |
|---|---|
| `.NET 9` Roslyn Release build | **`0 Warning(s), 0 Error(s)`** (`RoslynAnalyzer.dll`) |
| Non-integration pytest (`14` test files) | **`67 passed, 0 failed`** (`74.21s`, 1 seaborn deprecation warning in `test_audit_and_errors.py`) |
| Integration pytest (`test_integration.py`) | **`2 passed, 1 failed`**: `test_real_best_model_offline_inference_and_reports` PASS, `test_streamlit_app_smoke` PASS, `test_real_dataset_and_splits_integrity` passed all leakage/split checks and failed **only** on missing legacy `2_Dataset/benchmarks/baseline_test_280.parquet` (line 45) |
| CLI `list-models` | Exit `0` — `8` Available models (`hybrid_ensemble` is `is_best=True`) |
| CLI `predict --code` (method / class) | Exit `0` — method `Bugged (0.7743)`, class `Clean (0.2257)` |
| CLI `predict --file ... --project ...DemoApp.sln` | Exit `0` — `project_context_loaded`, `used_by_model=True`, `308` refs, `0.9592` symbol resolution, `ThirdParty.MockOrm (2.1.0)` flagged |
| CLI `analyze-project --project ...DemoApp.sln` | Exit `0` — `12` methods discovered across `CoreLib` + `ServiceApp` |
| `2_Dataset/demo_samples.json` | **`7/7` exact matches** via `BugDetectionInferenceEngine` |
| Headless Streamlit GUI (`./run_app.sh --port 8524 --headless`) | **`HEALTH_HTTP=200 BODY=ok`** on `/_stcore/health`; cleanly stopped |
| Source hygiene & stale-ref grep | Zero temp/cache/downloaded files inside `1_Source/`; zero stale version/archive strings in docs (`PROFILE_TO_TAG` in `cv_evaluator.py` and 1 test fixture string retained intentionally) |
| Windows `run_app.ps1` | Not executed live on a Windows host in this macOS environment |

---

## 9. Environment, CLI Reference, Limitations & Recommended Next Steps

- **Setup**: `python3.13 -m venv .venv`, `.venv/bin/pip install -r requirements.txt`, `cise_project_source.pth` → `1_Source/`, `dotnet build 1_Source/dataset/preprocessors/roslyn_analyzer/RoslynAnalyzer.csproj -c Release --nologo`.
- **Key CLI Commands**: `collect`, `build-dataset`, `confounder-audit`, `train`, `evaluate`, `list-models`, `predict`, `analyze-project`, `cv-experiments`, `learning-curve`, `app`.
- **GUI Launch**: `./run_app.sh` (macOS/Linux) / `.\run_app.ps1` (Windows) → `http://127.0.0.1:8501`.
- **Known Limitations**: Below `80%` accuracy / `70%` Bugged recall targets; `11+` complexity recall `4–6%`; missing `.sln`/NuGet build graphs at training time; `CrossVul` HTTP 503 during rebuild; legacy `baseline_test_280.parquet` absent; `run_app.ps1` untested on Windows; minor `0.6634`→`0.6628` Pure MIL test PR-AUC typo in `5_Documentation/evaluation_documentation.md`.
- **Recommended Next Steps**: Collect buildable C# `.sln` repositories with linked issues & regression tests (`GITHUB_TOKEN`), train **diff-line / AST-edit supervised** sequence models (not bag-level labels), retry `CrossVul` once `datasets-server` recovers, and evaluate any stronger future claim on a **fresh, locked, repository-family-disjoint test set**.
