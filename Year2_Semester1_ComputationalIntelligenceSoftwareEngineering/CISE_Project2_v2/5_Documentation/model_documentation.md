# Model Documentation

## 1. Classification Task & Default Configuration

Supervised binary classification of C# methods and complete classes into `Clean` (`0`) or `Bugged` (`1`), selecting models and probability thresholds strictly on the canonical validation split (`val = 280`) using **validation accuracy** (`target_accuracy = 0.80`, secondary safeguard `min_class_recall = 0.70`, with anti-triviality both-class guards).

- **Default Canonical Dataset**: `2_Dataset/splits/` (`train = 1,310`, `val = 280`, `test = 280`)
- **Default Feature Profile**: `combined_context`
- **Active Default Frozen Model (`4_Build/models/best_model/`)**: **`hybrid_ensemble`** (threshold `0.5300`, OOF-tuned weights `{hybrid_lr: 0.15, ast_hgb: 0.20, ast_rf: 0.30, ast_et: 0.35}`)

---

## 2. Features & Context Architecture (`1_Source/dataset/preprocessors/`)

Under the default `combined_context` profile (`152` dense structural/semantic features + AST node sequence n-grams + TF-IDF features for linear/ensemble paths):

1. **Base & Enhanced Tree-Sitter C# AST (`ast_features.py`, `enhanced_ast_features.py`, `105` features = `45` base + `60` enhanced)**:
   - Disposable allocation & cleanup tracking (`using`, `await using`, expanded `_DISPOSABLE_TYPE_RE` including crypto/DB/sync primitives, `_FACTORY_DISPOSABLE_RE`, `try-finally`, `.Dispose()`/`.Close()`, normalized `managed_disposable_ratio`, `using_coverage_ratio`, `is_dispose_method_flag`).
   - Variable-scoped null-safety & dataflow tracking (`== null`, `!= null`, `is null`, `?.`, `??`, `unguarded_null_src_vars`, `guarded_null_src_vars`, `unguarded_null_src_ratio`, `unguarded_ref_param_deref`, `guarded_ref_param_deref`, `unguarded_ref_param_ratio`, `null_guards_per_branch`).
   - Control flow, nesting depth, arithmetic/bounds/division/cast checks, exception handling (`catch_without_handling_ratio`), concurrency/async usage (`await_without_configure_await_count`, `blocking_async_call_count`), and security signals (`risky_api_without_guard_ratio`).
2. **`.NET 9` Roslyn Semantic + Enclosing/Project Context (`roslyn_features.py`, `roslyn_context_features.py`, `roslyn_analyzer/`, `47` features = `22` base Roslyn + `25` context)**:
   - Span-scoped Roslyn compiler diagnostics (`CS8600`–`CS8604`, `CS0165`, `CS0162`, `CS4014`, `CS1998`), semantic `IDisposable`/`IAsyncDisposable` leak tracking, and `AnalyzeDataFlow` / `AnalyzeControlFlow` metrics.
   - `25` context features (`8` context metadata + `17` inter-procedural callee/caller/field/ownership metrics left as `np.nan` when absent and imputed via train-only `ContextAwareImputerScaler` for non-HGB models). Gracefully falls back when `.NET` is unavailable or external NuGet packages are missing.
3. **Identifier-Free AST Node Sequence TF-IDF (`ASTNodeSequenceTransformer`, `1–3` n-grams)** + **Word/Character TF-IDF (`1–2` word, `3–5` char)**.

---

## 3. Model Portfolio (`1_Source/models/`)

Default training runs all `7` canonical models via `.venv/bin/python -m application.cli train --seed 42`:

| Model ID | Architecture & Calibration | Canonical Val Acc (`val=280`) | Val ROC-AUC |
|---|---|---:|---:|
| **`hybrid_ensemble`** *(Frozen Default `best_model`)* | Repo-grouped OOF weighted blend `{hybrid_lr: 0.15, ast_hgb: 0.20, ast_rf: 0.30, ast_et: 0.35}` (`th=0.5300`) | **`0.7214`** | **`0.7618`** |
| `ast_hgb` | Inner repo-grouped CV tuned `HistGradientBoostingClassifier` (`th=0.5700`) | `0.7179` | `0.7548` |
| `ast_rf` | Regularized `RandomForestClassifier` (`500` trees) + repo-grouped CV calibration (`th=0.4623`) | `0.7036` | `0.7602` |
| `hybrid_lr` | TF-IDF + AST-seq + scaled numeric features with inner repo-CV tuned `LogisticRegression` (`th=0.4663`) | `0.7036` | `0.7206` |
| `ast_et` | Regularized `ExtraTreesClassifier` (`500` trees) + repo-grouped CV calibration (`th=0.5498`) | `0.6893` | `0.7430` |
| `baseline_svm` | Word + Char TF-IDF `LinearSVC` with repo-grouped `CalibratedClassifierCV` (`th=0.5261`) | `0.6714` | `0.7073` |
| `baseline_lr` | Word (`1–2`) + Char (`3–5`) TF-IDF `LogisticRegression` with deterministic input shuffle (`th=0.4833`) | `0.6464` | `0.6719` |

*(Optional transformer models `codebert` and `unixcoder` remain supported via `--models`. An earlier probe using frozen `microsoft/unixcoder-base-nine` embeddings yielded lower validation `ROC-AUC = 0.5636` and reduced `ast_et` validation `ROC-AUC` when blended, so pretrained embeddings were excluded from the default CPU pipeline.)*

---

## 4. Inference Pipeline (`1_Source/application/inference.py`)

`BugDetectionInferenceEngine` loads `4_Build/models/best_model/` (or any registered model under `4_Build/models/`) completely offline (`local_files_only=True`), runs the exact saved preprocessor and feature pipeline, supports `.csproj` / `.sln` / enclosing-file Roslyn context (`--project`, `--enclosing-file`), verifies C# syntax (`tree-sitter-c-sharp`) and `Method` vs `Class` classification, and applies the frozen validation threshold.
