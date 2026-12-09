# Model Documentation

## 1. Classification Task

Supervised binary classification of C# source code snippets (`Method` or `Class`) into:
- `0` (`Clean`): No demonstrable bug detected.
- `1` (`Bugged`): Source code contains a demonstrable bug.

All training, threshold selection, calibration, and model comparison use **only** the `train` and `val` splits (`v1_original`: `3,476` train / `746` val; `v2_audited`: `976` train / `210` val). The `test` splits (`745` for `v1_original`; `208` for `v2_audited`) remain locked until final held-out evaluation.

---

## 2. Baseline Models (`1_Source/models/baseline.py`)

Both traditional ML baselines run on CPU and combine two complementary `TfidfVectorizer` feature sets via `FeatureUnion`:
1. **Code Token N-grams (1–2)**: Preserves case and C# operators (`?.`, `??`, `==`, `!=`, `->`, etc.), `sublinear_tf=True`, up to `40,000` features (`min_df=2`).
2. **Character N-grams (3–5, `char_wb`)**: Captures sub-token patterns (`Null`, `Dispose`, `using`, naming prefixes), up to `40,000` features (`min_df=3`).

Classifiers:
- **`baseline_lr`**: `LogisticRegression(C=2.0, max_iter=1000, solver="lbfgs", random_state=42)`.
- **`baseline_svm`**: `CalibratedClassifierCV(LinearSVC(C=1.0, max_iter=3000, random_state=42), cv=3, method="sigmoid")` for calibrated probabilities.

---

## 3. Transformer Models (`1_Source/models/codebert_classifier.py`)

Two RoBERTa-based pretrained code encoders were fine-tuned and compared:

| Model Key | Pretrained Checkpoint | Pretraining Scope | Trainable / Total Parameters |
|---|---|---|---|
| **`codebert`** | `microsoft/codebert-base` | CodeSearchNet (6 languages, bimodal NL+PL) | `43,119,362` / `124,647,170` |
| **`unixcoder`** | `microsoft/unixcoder-base-nine` | Extended UniXcoder including **C#**, C, C++ | `43,119,362` / `125,931,266` |

### Architecture & Hardware Trade-Offs (Apple M4, 16 GB RAM)
- **Layer Freezing (`freeze_bottom_layers=6`)**: Freezes token/positional embeddings and the bottom 6 of 12 transformer blocks, fine-tuning the top 6 semantic layers + sequence classification head in `float32`. This reduced MPS Metal memory from `>10 GB` (which caused OOM/swap at `batch_size=16, max_length=384`) down to **`2.18 GB`**, prevented `bfloat16` gradient underflow, and helped regularize against overfitting to training repositories.
- **Eager Attention (`attn_implementation="eager"`)**: Used because `transformers 5.27.0` + `torch 2.15.0` MPS SDPA throws an error when dropout is enabled in `.train()` mode.
- **Length-Bucketed Batching (`_LengthBucketBatchSampler`)**: Groups sequences of similar token length into batches and shuffles batch order per epoch, cutting padding overhead without biasing gradient order.

### Tokenization & Truncation Strategy
- **Training & Validation (`head_tail`, `max_length=256`, `head_ratio=0.70`)**: Preserves method/class signatures and early declarations (`70%` budget) plus closing logic/return statements (`30%` budget) wrapped with `<s>` and `</s>`.
- **Long-Class Inference (`use_sliding_window=True`) & AST Method Decomposition**: When an input class at inference time exceeds `max_length - 2` tokens, `TransformerBugClassifier.predict_proba` extracts C# methods via `tree-sitter-c-sharp` (`extract_methods`, up to `8` methods) and takes `max(method_probs)` (or falls back to overlapping token sliding windows averaged via `mean` when fewer than 2 methods exist). Note that taking the `max` across extracted methods helps flag a single defective method inside a large clean class, but can also increase false positives if any boilerplate helper method receives a slightly noisy probability.

### Training Configuration & Phase 2 Probability-Collapse Fixes
- **Phase 1 Settings**: Uniform `AdamW(lr=3e-5, weight_decay=0.01)` across encoder and classification head, unweighted `CrossEntropyLoss`, `epochs=3`, `batch_size=8`, `freeze_bottom_layers=6`. In Phase 1, uniform low learning rate on the randomly initialized head caused severe probability collapse (`codebert` test probability `std=0.00225`, `unixcoder` `std=0.01200`).
- **Phase 2 Fixes**:
  - **Differential Learning Rates**: Classification head uses `head_lr = max(lr * 4, 1e-4)` while unfrozen encoder layers keep `lr = 3e-5` (or CLI `--learning-rate`).
  - **Optional Class-Weighted Loss (`TransformerConfig.use_class_weights = True`)**: Computes balanced inverse-frequency class weights from the `train` split only.
  - **Result**: Probability collapse was completely eliminated on `v2_audited` (`codebert` test probability `std` increased from `0.00225` to `0.03525`; `unixcoder` increased from `0.01200` to `0.15519`; `probability_collapse_detected = False` for all 8 models).

---

## 4. AST Structural Features & Improved ML Models (Phase 2)

To capture deterministic C# structural defect signals that bag-of-words TF-IDF and truncated encoders miss, two new modules were added:

### Tree-Sitter C# AST Features (`1_Source/dataset/preprocessors/ast_features.py`)
`CSharpASTFeatureTransformer` extracts **45 deterministic AST and scope-aware features** (`AST_FEATURE_NAMES`), including:
- **Resource management**: disposable allocations (`StreamReader`, `FileStream`, `SqlConnection`, `HttpClient`, etc.) inside vs outside `using` declarations/statements, `try-finally` blocks, and `.Dispose()`/`.Close()` calls, plus ratio of unmanaged allocations.
- **Null-safety cues**: null checks (`== null`, `!= null`, `is null`, `is not null`, `string.IsNullOrEmpty`, `?.`, `??`) vs member dereferences and unguarded dereference density.
- **Complexity & error indicators**: node counts, max AST depth, cyclomatic branches (`if`, `for`, `while`, `catch`, `case`), syntax `ERROR` / missing node counts, `try/catch` balance, and security-sensitive API patterns (`Process.Start`, `XmlDocument`, `BinaryFormatter`, SQL concatenation).

### Improved ML Models (`1_Source/models/improved_models.py`, `ImprovedBugClassifier`)
Four new CPU-fast, locally serializable architectures (`model_type="improved_ml"`):
1. **`ast_rf`**: `RandomForestClassifier(class_weight="balanced", random_state=seed)` over the 45 AST features, calibrated internally with 3-fold sigmoid calibration (`CalibratedClassifierCV` on `train` split only).
2. **`ast_hgb`**: `HistGradientBoostingClassifier(random_state=seed)` over the 45 AST features with train-internal sigmoid calibration.
3. **`hybrid_lr`**: Combines word TF-IDF (1–2 n-grams), character `char_wb` TF-IDF (3–5 n-grams), and scaled 45 AST features via `StandardScaler`, classified by balanced `LogisticRegression(class_weight="balanced")` with train-internal calibration.
4. **`hybrid_ensemble`**: Trains both `ast_rf` and `hybrid_lr` on `train` only, selects the optimal blend weight in `{0.0, 0.25, 0.5, 0.75, 1.0}` strictly on `val` PR-AUC, and freezes that blend weight for test/inference.

---

## 5. Validation-Only Threshold Selection & Registry (`evaluator.py`, `experiment_manager.py`)

Implemented in `1_Source/models/evaluator.py` (`select_threshold_on_validation`):
- **Target & Guards**: Targets `Bugged` precision `>= 0.80` while enforcing both `num_predicted_bugged >= max(10, ceil(0.10 * num_actual_bugged))` and **`recall_bugged >= min_recall`** (`0.10` default) so models cannot game precision by predicting only a tiny handful of samples.

### Phase 1 Validation Winner (`v1_original`, `val = 746`)
- **`codebert`** (`th=0.4856`, `val_prec=0.7292`, `val_rec=0.0911`, `val_pr_auc=0.5687`) — preserved at `4_Build/models/codebert/`.

### Phase 2 Group A Validation Results (`v1_original`, `val = 746`, `--version-tag v2_ast`, `--min-recall 0.10`)
- **`hybrid_ensemble__v1_original__v2_ast`** (Group A Val Winner): `th=0.6230`, `val_prec=0.7143`, `val_rec=0.1302`, `val_f1=0.2203`, `val_pr_auc=0.5993` (`70` predicted Bugged)
- `ast_rf__v1_original__v2_ast`: `th=0.5431`, `val_prec=0.7119`, `val_rec=0.1094`, `val_pr_auc=0.5964`
- `hybrid_lr__v1_original__v2_ast`: `th=0.6903`, `val_prec=0.6833`, `val_rec=0.1068`, `val_pr_auc=0.5892`
- `ast_hgb__v1_original__v2_ast`: `th=0.6170`, `val_prec=0.6322`, `val_rec=0.1432`, `val_pr_auc=0.5706`

### Phase 2 Group B Validation Results (`v2_audited`, `val = 210`, `--version-tag v2_audited`, `--min-recall 0.10`)
Every model met `>= 0.80` Bugged precision on validation with recall between `21.90%` and `54.29%`:
- **`ast_rf__v2_audited__v2_audited` (Overall Val Winner -> `4_Build/models/best_model/`)**: `th=0.5691`, `val_prec=0.8382`, `val_rec=0.5429`, `val_f1=0.6590`, `val_pr_auc=0.7943`
- `hybrid_ensemble__v2_audited__v2_audited`: `th=0.5900`, `val_prec=0.8116`, `val_rec=0.5333`, `val_f1=0.6437`, `val_pr_auc=0.7991`
- `hybrid_lr__v2_audited__v2_audited`: `th=0.5925`, `val_prec=0.8060`, `val_rec=0.5143`, `val_f1=0.6279`, `val_pr_auc=0.8056`
- `ast_hgb__v2_audited__v2_audited`: `th=0.7063`, `val_prec=0.8200`, `val_rec=0.3905`, `val_f1=0.5290`, `val_pr_auc=0.7268`
- `baseline_svm__v2_audited__v2_audited`: `th=0.5969`, `val_prec=0.8163`, `val_rec=0.3810`, `val_f1=0.5195`, `val_pr_auc=0.7348`
- `baseline_lr__v2_audited__v2_audited`: `th=0.5931`, `val_prec=0.8222`, `val_rec=0.3524`, `val_f1=0.4933`, `val_pr_auc=0.7195`
- `codebert__v2_audited__v2_audited`: `th=0.5148`, `val_prec=0.8182`, `val_rec=0.2571`, `val_f1=0.3913`, `val_pr_auc=0.6925`
- `unixcoder__v2_audited__v2_audited`: `th=0.7278`, `val_prec=0.8214`, `val_rec=0.2190`, `val_f1=0.3459`, `val_pr_auc=0.6978`

### Experiment Management & Portable Model Registry (`1_Source/models/experiment_manager.py`)
- `ExperimentManager` stores immutable JSON records under `4_Build/experiments/exp_<timestamp>_<model>_<hash>.json` capturing configuration, dataset version, feature profile, split sizes, metrics, and runtime.
- `ModelRegistry` maintains `4_Build/models/model_registry.json` using portable repo-relative artifact paths (works across Windows and macOS), indexing all **48** trained models across `v1_original`, `v2_audited`, and `v3_expanded`.

---

## 6. Phase 3 Feature Engineering Profiles (`--feature-profile`)

Implemented modularly across `1_Source/dataset/preprocessors/` and wired via `ImprovedBugClassifier(feature_profile=...)`, `trainer.py`, and `cli.py` (defaulting `baseline_ast` for full backwards compatibility with saved models):

1. **`baseline_ast`** (`ast_features.py`): 45 Tree-Sitter C# AST features (`CSharpASTFeatureTransformer`), combined with word/char TF-IDF for `hybrid_lr`.
2. **`enhanced_ast`** (`enhanced_ast_features.py`):
   - `EnhancedCSharpASTTransformer` (**86** features = 45 base + 41 variable-scoped resource/null dataflow, nesting/loop/bounds/division/cast, exception-handling, async/concurrency, and security features).
   - `ASTNodeSequenceTransformer`: identifier-free Tree-Sitter AST node-type sequence n-grams (`1-3`) so models learn structural defect patterns without overfitting repository-specific names.
   - Regularized `ExtraTreesClassifier` (`max_depth=14, min_samples_leaf=4`) and `HistGradientBoostingClassifier` (`max_depth=5, min_samples_leaf=15, l2_regularization=2.5`).
3. **`roslyn_semantic`** (`roslyn_analyzer/` + `roslyn_features.py`):
   - Compiles each snippet cleanly against local `.NET 9` BCL metadata references via `Microsoft.CodeAnalysis.CSharp` (`4.14.0`) in batch NDJSON mode with local disk caching (`3_Temporal/temporary/roslyn_feature_cache.json`) and graceful zero fallback if `.NET` is unavailable.
   - `RoslynSemanticFeatureTransformer` (**22** features): compiler nullability diagnostics (`CS8600`, `CS8602`, `CS8603`, `CS8604`), unassigned variable read (`CS0165`), unreachable code/async warnings (`CS0162`, `CS4014`, `CS1998`), real `ITypeSymbol` `IDisposable`/`IAsyncDisposable` leak tracking, and `SemanticModel.AnalyzeDataFlow` / `AnalyzeControlFlow` metrics.
4. **`combined_all`**: Combines `EnhancedCSharpASTTransformer` (86) + `RoslynSemanticFeatureTransformer` (22) + `ASTNodeSequenceTransformer` TF-IDF (1–3 n-grams) + word/char TF-IDF, tuning `LogisticRegression` `C` (`{0.25, 0.5, 1.0, 2.0}`) and `hybrid_ensemble` blend weights strictly on the validation split.

---

## 7. Phase 4 Project-Aware Feature Profiles, Repo-Grouped CV & Operating Points (`cv_evaluator.py`)

To address Phase A error findings (isolated-snippet Roslyn sparsity, single-validation-split variance, and recall starvation at high thresholds), Phase 4 added:

1. **Two Modular Context-Aware Feature Profiles (`--feature-profile`)**:
   - **`roslyn_project_context`**: Uses `RoslynContextFeatureTransformer` (**47** features = 22 span-scoped base Roslyn features + 8 always-measured context metadata features + 17 context-dependent callee/caller/field/ownership features kept as `np.nan` when context is absent). For `hybrid_lr`, pairs `ASTNodeSequenceTransformer` TF-IDF with `ContextAwareImputerScaler`-standardized Roslyn context features.
   - **`combined_context`**: Merges `EnhancedCSharpASTTransformer` (86) + `RoslynContextFeatureTransformer` (47) = **133** dense structural/semantic features (native `NaN` for `ast_hgb` guarded by `AllNanColumnGuard`, `ContextAwareImputerScaler` for `ast_rf`/`hybrid_lr`), combined with AST-node sequence TF-IDF + word/char TF-IDF for linear/ensemble models.
2. **Experimental Pairwise Contrastive Classifier (`pair_contrastive_lr`)**:
   - Learns `LogisticRegression(C=0.25, fit_intercept=False)` on within-pair feature differences `z(bug) - z(clean)` using `ContextAwareImputerScaler` and calibrates raw linear scores to single-snippet probabilities with 1D Platt scaling over repository-grouped OOF predictions (falling back to standard balanced LR when pair IDs are absent). In controlled validation, joint ensembles (`hybrid_ensemble`) outperformed `pair_contrastive_lr` (`OOF_PR=0.6981` vs `0.6087`), so validation selection automatically retained the ensemble.
3. **Train-Internal Repository-Grouped CV Tuning (`StratifiedGroupKFold`)**:
   - When `train_repos` is provided, `ast_rf` (`CalibratedClassifierCV`), `hybrid_lr` (`C` grid `{0.1, 0.25, 0.5, 1.0, 2.0}`), and `hybrid_ensemble` blend weights are tuned strictly on **5-fold / 3-fold repository-grouped `train` OOF splits** — keeping `val` untouched for clean final model selection and threshold calibration.
4. **Multi-Operating-Point Validation Selection (`select_operating_points_on_validation`)**:
   - Evaluates the validation precision-recall frontier across five structured thresholds: `high_precision_080` (`P >= 0.80`), `high_precision_075` (`P >= 0.75`), `balanced_recall_p70` (`P >= 0.70`), `f05_optimal`, and `f1_optimal`, without ever inspecting test data.

---

## 8. Local Inference Pipeline (`1_Source/application/inference.py`)

- `BugDetectionInferenceEngine` loads `inference_config.json` and model weights once (`local_files_only=True`, zero external network calls), supporting `baseline`, `improved_ml` (all 6 feature profiles including `roslyn_project_context` and `combined_context`), and `transformer` model types uniformly.
- Accepts optional `project_path` (`.csproj`, `.sln`, or directory) and `enclosing_file` text (`cli.py predict --project ... --enclosing-file ...`), detects `Method` vs `Class`, `is_likely_csharp`, and `syntax_valid` via `tree-sitter-c-sharp`, computes latency (`inference_time_ms`), applies the frozen threshold, and returns statistical estimates with a non-locator disclaimer.
