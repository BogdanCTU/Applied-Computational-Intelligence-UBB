# Model Documentation

## 1. Classification Task & Default Configuration

Supervised binary classification of C# methods and complete classes into `Clean` (`0`) or `Bugged` (`1`), selecting models and probability thresholds strictly on the canonical validation split (`val = 340`) using **validation accuracy** (`target_accuracy = 0.80`, secondary safeguard `min_class_recall = 0.70`, with anti-triviality guards preventing single-class collapse).

- **Default Canonical Dataset**: `2_Dataset/splits/` (`train = 1,572`, `val = 340`, `test = 338`)
- **Default Feature Profile**: `combined_context`
- **Active Default Frozen Model (`4_Build/models/best_model/`)**: **`ast_et`** (`ExtraTreesClassifier`, threshold `0.5196`)

---

## 2. Features & Context Architecture (`1_Source/dataset/preprocessors/`)

Under the default `combined_context` profile (`133` numeric structural/semantic features + AST node sequence n-grams + TF-IDF features for linear/ensemble paths):

1. **Base & Enhanced Tree-Sitter C# AST (`ast_features.py`, `enhanced_ast_features.py`, `86` features)**:
   - Disposable allocation & cleanup tracking (`using`, `await using`, expanded `_DISPOSABLE_TYPE_RE` and `_FACTORY_DISPOSABLE_RE`, `try-finally`, `.Dispose()`/`.Close()`, normalized `managed_disposable_ratio`, `using_coverage_ratio`).
   - Null-safety & dataflow density (`== null`, `!= null`, `is null`, `?.`, `??`, `unguarded_deref_per_nullable`, `null_guards_per_branch`).
   - Control flow, nesting depth, arithmetic/bounds/division/cast checks, exception handling (`catch_without_handling_ratio`), concurrency/async usage, and security patterns (`risky_api_without_guard_ratio`).
2. **`.NET 9` Roslyn Semantic + Enclosing/Project Context (`roslyn_features.py`, `roslyn_context_features.py`, `roslyn_analyzer/`, `47` features)**:
   - Span-scoped Roslyn compiler diagnostics (`CS8600`–`CS8604`, `CS0165`, `CS0162`, `CS4014`, `CS1998`), semantic `IDisposable`/`IAsyncDisposable` leak tracking, and `AnalyzeDataFlow` / `AnalyzeControlFlow` metrics.
   - `25` context features (`8` context metadata + `17` inter-procedural callee/caller/field/ownership metrics left as `np.nan` when absent and imputed via train-only `ContextAwareImputerScaler` for non-HGB models). Gracefully falls back when `.NET` is unavailable or external NuGet packages are missing.
3. **Identifier-Free AST Node Sequence TF-IDF (`ASTNodeSequenceTransformer`, `1–3` n-grams)** + **Word/Character TF-IDF (`1–2` word, `3–5` char)**.

---

## 3. Model Portfolio (`1_Source/models/`)

Default training runs all `7` canonical models via `.venv/bin/python -m application.cli train --seed 42`:

| Model ID | Architecture & Calibration | Canonical Val Acc (`val=340`) | Val ROC-AUC |
|---|---|---:|---:|
| **`ast_et`** *(Frozen Default `best_model`)* | Regularized `ExtraTreesClassifier` + train-internal calibration (`th=0.5196`) | **`0.6941`** | **`0.7386`** |
| `ast_rf` | Regularized balanced `RandomForestClassifier` + train calibration (`th=0.5323`) | `0.6735` | `0.6938` |
| `hybrid_lr` | TF-IDF + AST-seq + scaled numeric features with inner repo-CV tuned `LogisticRegression` (`th=0.5100`) | `0.6735` | `0.7085` |
| `hybrid_ensemble` | Inner repo-grouped OOF accuracy+logloss weighted blend `{hybrid_lr: 0.10, ast_hgb: 0.45, ast_rf: 0.30, ast_et: 0.15}` (`th=0.6114`) | `0.6706` | `0.7192` |
| `ast_hgb` | Inner repo-grouped CV tuned `HistGradientBoostingClassifier` + calibration (`th=0.6350`) | `0.6529` | `0.6968` |
| `baseline_lr` | Word (`1–2`) + Char (`3–5`) TF-IDF `LogisticRegression` with deterministic input shuffle (`th=0.4841`) | `0.6176` | `0.6320` |
| `baseline_svm` | Word + Char TF-IDF calibrated `LinearSVC` (`th=0.7150`) | `0.4824` | `0.3810` |

Optional transformer models (`codebert`, `unixcoder` via `--models`) freeze embeddings + bottom `6/12` layers (`max_length=256`, head/tail truncation, eager attention, checkpoint selected by `(val_accuracy, val_roc_auc)`). A bounded 3-epoch `unixcoder` probe on the canonical split took `~4.5 min` for Epoch 1 alone (`val_accuracy = 0.5735`) and was terminated at the 5-minute budget without overriding `ast_et`.

---

## 4. Inference Pipeline (`1_Source/application/inference.py`)

`BugDetectionInferenceEngine` loads `4_Build/models/best_model/` (or any registered model under `4_Build/models/`) completely offline (`local_files_only=True`), runs the exact saved preprocessor and feature pipeline, supports `.csproj` / `.sln` / enclosing-file Roslyn context (`--project`, `--enclosing-file`), verifies C# syntax (`tree-sitter-c-sharp`) and `Method` vs `Class` classification, and outputs statistical probabilities against the frozen validation threshold.
