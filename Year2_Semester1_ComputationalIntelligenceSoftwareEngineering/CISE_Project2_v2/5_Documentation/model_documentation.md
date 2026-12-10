# Model Documentation

## 1. Classification Task & Active Default Configuration

Supervised binary classification of C# methods and complete classes into `Clean` (`0`) or `Bugged` (`1`), selecting models and probability thresholds strictly on the canonical validation split (`val = 1,944`, `330` repo families) using **validation accuracy** (`target_accuracy = 0.80`, secondary safeguard `min_class_recall = 0.70`, with anti-triviality both-class prediction guards).

- **Default Canonical Dataset**: `2_Dataset/splits/` (`train = 9,060`, `val = 1,944`, `test = 1,940`)
- **Default Feature Profile**: `combined_context`
- **Active Default Frozen Model (`4_Build/models/best_model/`)**: **`hybrid_ensemble`** (`threshold = 0.540361`, OOF-tuned weights `{hybrid_lr: 0.35, ast_hgb: 0.20, ast_rf: 0.15, ast_et: 0.30}`)

---

## 2. Features & Representation Architecture

1. **Base & Enhanced Tree-Sitter C# AST (`ast_features.py`, `enhanced_ast_features.py`, `105` features)**:
   - Disposable allocation & cleanup tracking (`using`, `await using`, `_DISPOSABLE_TYPE_RE`, `_FACTORY_DISPOSABLE_RE`, `try-finally`, `.Dispose()`/`.Close()`), variable-scoped null-safety and reference parameter dereference ratios (`unguarded_null_src_ratio`, `unguarded_ref_param_ratio`), control flow/complexity metrics, exception handling, concurrency/async usage (`await_without_configure_await_count`, `blocking_async_call_count`), and security guard signals.
2. **`.NET 9` Roslyn Semantic + Enclosing/Project Context (`roslyn_features.py`, `roslyn_context_features.py`, `roslyn_analyzer/`, `47` features)**:
   - Span-scoped Roslyn compiler diagnostics (`CS8600`–`CS8604`, `CS0165`, `CS0162`, `CS4014`, `CS1998`), semantic `IDisposable` leak tracking, and `AnalyzeDataFlow` / `AnalyzeControlFlow`.
   - `25` context features (`8` metadata + `17` inter-procedural callee/caller/field metrics left `np.nan` when unavailable and imputed via train-only `ContextAwareImputerScaler` for non-HGB models).
3. **Identifier-Free AST Node Sequence TF-IDF (`1–3` n-grams)** + **Word (`1–2`) / Char (`3–5`) TF-IDF**.
4. **Frozen Pretrained Code Embeddings (`embedding_extractor.py`, `embedding_models.py`)**:
   - L2-normalized mean + max pooled hidden-state embeddings (`1,536` dimensions = `2 x 768`) extracted on MPS/CUDA/CPU (`dtype=float16` on MPS with `attn_implementation="eager"`, `max_length=256`, disk-cached under `3_Temporal/temporary/embedding_cache/`) for **`microsoft/unixcoder-base-nine`** and **`microsoft/codebert-base`**.

---

## 3. Evaluated Model Portfolio (`15` Canonical Models)

Trained on `train = 9,060` (`1,804` repo families) and ranked on `val = 1,944` (`seed = 42`):

| Model ID | Family & Representation | Val Acc (`val=1,944`) | Val ROC-AUC | Selected Threshold |
|---|---|---:|---:|---:|
| **`hybrid_ensemble`** *(Default `best_model`)* | AST + Roslyn + TF-IDF blend (`hybrid_lr`, `ast_hgb`, `ast_rf`, `ast_et`) | **`0.6389`** | `0.6700` | `0.540361` |
| `ast_rf` | Regularized `RandomForestClassifier` (`500` trees) + repo-CV calibration | `0.6384` | `0.6650` | `0.557543` |
| `emb_ast_hybrid_hgb` | Frozen UniXcoder + CodeBERT + AST/Roslyn features (`HistGradientBoostingClassifier`) | `0.6343` | `0.6634` | `0.549495` |
| `emb_hybrid_ensemble` | Weighted blend of AST ensemble + embedding classifiers | `0.6343` | `0.6728` | `0.566402` |
| `ast_hgb` | Inner repo-grouped CV tuned `HistGradientBoostingClassifier` | `0.6332` | **`0.6749`** | `0.598598` |
| `ast_et` | Regularized `ExtraTreesClassifier` (`500` trees) + repo-CV calibration | `0.6286` | `0.6512` | `0.548213` |
| `hybrid_lr` | TF-IDF + AST-seq + scaled numeric features (`LogisticRegression`) | `0.6142` | `0.6465` | `0.569183` |
| `baseline_lr` | Word (`1–2`) + Char (`3–5`) TF-IDF `LogisticRegression` | `0.6111` | `0.6377` | `0.480503` |
| `baseline_svm` | Word + Char TF-IDF `LinearSVC` with repo-grouped calibration | `0.6055` | `0.6398` | `0.511249` |
| `emb_ast_hybrid_lr` | Frozen UniXcoder + CodeBERT + AST/Roslyn `LogisticRegression` | `0.5885` | `0.6154` | `0.428862` |
| `emb_codebert_lr` | Frozen `codebert-base` `LogisticRegression` | `0.5694` | `0.5813` | `0.537995` |
| `emb_unixcoder_lr` | Frozen `unixcoder-base-nine` `LogisticRegression` | `0.5689` | `0.5907` | `0.442416` |
| `emb_ast_hybrid_mlp` | Frozen UniXcoder + CodeBERT + AST/Roslyn `MLPClassifier` | `0.5566` | `0.5768` | `0.535131` |
| `emb_unixcoder_mlp` | Frozen `unixcoder-base-nine` `MLPClassifier` | `0.5381` | `0.5451` | `0.481140` |
| `emb_codebert_mlp` | Frozen `codebert-base` `MLPClassifier` | `0.5324` | `0.5396` | `0.646028` |

### Why Pretrained Embeddings Did Not Trigger Fine-Tuning
Per the experimental plan, end-to-end MPS fine-tuning would be triggered only if frozen pretrained representations improved validation accuracy/ROC-AUC substantially (`>= +0.015` lift or `>= 0.72` validation ROC-AUC). Frozen UniXcoder (`0.5689` acc, `0.5907` ROC-AUC) and CodeBERT (`0.5694` acc, `0.5813` ROC-AUC) underperformed `hybrid_ensemble` (`0.6389` acc, `0.6700` ROC-AUC) and `emb_hybrid_ensemble` (`0.6343` acc), because pooling full-snippet tokens obscures 1–4 line localized defensive fixes.

---

## 4. Hardware & Inference Pipeline (`1_Source/application/inference.py`)

- **Hardware / Model Downloads**: AST/Roslyn models train and serve on CPU (`< 5 min` total on Apple M4); embedding models (`microsoft/unixcoder-base-nine`, `microsoft/codebert-base`) require ~`1 GB` local HuggingFace cache and benefit from Apple Silicon MPS / CUDA (`~7–9 min` to embed `11,004` train+val snippets once; subsequent runs read from cache).
- **Inference**: `BugDetectionInferenceEngine` loads `4_Build/models/best_model/` offline, accepts methods, classes, `.cs` files, and `.csproj`/`.sln` workspaces (`--project`), and applies the frozen validation threshold without runtime re-tuning.
