# Model Documentation

## 1. Classification Task & Active Default Model

The system classifies C# methods and complete classes into **`Clean (0)`** or **`Bugged (1)`**.

- **Selection rule**: Models and probability thresholds are chosen **strictly on the validation split** (`val`), maximizing accuracy (`target_accuracy = 0.80`, secondary safeguard `min_class_recall = 0.70`, with guards against trivial all-one-class predictions).
- **Held-out test split**: Used only once after freezing every model and threshold.
- **Default frozen model (`4_Build/models/best_model/`)**: **`hybrid_ensemble`** under the `combined_context` feature profile (`threshold = 0.509882`, train OOF weights `{hybrid_lr: 0.20, ast_hgb: 0.25, ast_rf: 0.25, ast_et: 0.30}`).

---

## 2. Implemented Model Families

All models share the same evaluation and inference interface.

| Family | Model IDs | Main Idea |
|---|---|---|
| **Classical TF-IDF baselines** | `baseline_lr`, `baseline_svm` | Word (`1–2`) and char (`3–5`) TF-IDF tokens with Logistic Regression or calibrated Linear SVM. Fast lexical baseline. |
| **AST + Roslyn + Context ML** | `ast_rf`, `ast_et`, `ast_hgb`, `hybrid_lr`, `hybrid_ensemble` | Uses `105` Tree-sitter AST features + `47` Roslyn/context features (`152` numeric). `hybrid_lr` adds AST node n-grams and TF-IDF. `hybrid_ensemble` blends all four (`hybrid_lr`, `ast_hgb`, `ast_rf`, `ast_et`) using repo-grouped OOF weights. |
| **Localized block-level MIL** *(new)* | `localized_block_mil` | Splits code into AST control blocks and 4-statement windows, scores each block locally out-of-fold, aggregates `14` risk features (`max`, `top2_mean`, `p90`, `noisy-OR`, threshold fractions), and blends HGB + LR with global context (`combined_hgb_weight = 0.75`). |
| **Frozen pretrained embeddings** *(Dec 10 benchmark)* | `emb_unixcoder_{lr,mlp}`, `emb_codebert_{lr,mlp}`, `emb_ast_hybrid_{lr,hgb,mlp}`, `emb_hybrid_ensemble` | L2-normalized mean + max pooled embeddings (`1,536` dims) from `microsoft/unixcoder-base-nine` and `microsoft/codebert-base` (cached on MPS fp16). Kept in source code as reproducible evidence. |
| **Transformer fine-tuning module** | `codebert_classifier.py` | Full fine-tuning implementation with head+tail truncation and sliding windows. Available in code, not triggered on Dec 10 because frozen embeddings underperformed the validation gate. |

---

## 3. Features Used by the Main Models

1. **Base & Enhanced Tree-sitter AST (`105` features)**: Disposable allocations and `using`/`.Dispose()` pairs, null checks, `as` casts, variable-scoped null-guard checks, `try`/`catch`/`finally`, empty catches, locks, blocking `async`, security patterns, nesting, complexity, and length.
2. **Roslyn `.NET 9` Semantic & Context (`47` features)**: `22` span-scoped compiler diagnostics (`CS8600`–`CS8604`, `CS0165`, `CS4014`, `IDisposable`, dataflow/control-flow) + `8` context metadata counts + `17` inter-procedural caller/callee/field metrics (`NaN` when project context is absent).
3. **Lexical & Structural N-Grams**: Word (`1–2`), char (`3–5`), and identifier-free AST node sequence (`1–3`) TF-IDF vectors.
4. **Localized Block Risk Features (`51` per block → `14` MIL summary features)**: Base `45` AST features + `6` local density flags (`relative_lines`, `unmanaged_disposable`, `unguarded_deref_density`, `null_src_no_guard`, `empty_catch`, `security_flag`) scored by a local HGB and a local lexical LR.

---

## 4. Why `hybrid_ensemble` Was Selected as Default

On the rebuilt validation split (`val = 1,960`, `349` repo families):

- `hybrid_ensemble` ranked **#1 on validation accuracy (`0.6383`)**, **#1 on validation ROC-AUC (`0.6902`)**, and **#1 on validation PR-AUC (`0.7113`)**.
- It also won validation selection on the preserved Dec 10 benchmark (`0.6389` accuracy, `0.6700` ROC-AUC).
- Because the protocol forbids picking models on test data, `hybrid_ensemble` remains `4_Build/models/best_model/`.

---

## 5. What the CodeBERT & UniXcoder Experiments Showed (Dec 10)

On the Dec 10 canonical dataset (`12,944` samples, `val = 1,944`, `test = 1,940`):

- Frozen **`UniXcoder`** (`emb_unixcoder_lr`): `56.89%` val acc / `55.21%` test acc (`0.5789` test ROC-AUC).
- Frozen **`CodeBERT`** (`emb_codebert_lr`): `56.94%` val acc / `55.93%` test acc (`0.5840` test ROC-AUC).
- Combining frozen embeddings with AST/Roslyn (`emb_hybrid_ensemble`): `63.43%` val acc (slightly **below** `hybrid_ensemble`'s `63.89%`) and `63.20%` test acc.
- **Takeaway**: Pooling an entire method or class into one fixed vector washes out 1–4 line null checks or disposal fixes. Because frozen embeddings did not beat `hybrid_ensemble` on validation, expensive end-to-end transformer fine-tuning was not triggered.

---

## 6. Localized Block-Level Investigation (`localized_block_mil`)

### Motivation
Error analysis showed that bug recall drops sharply as code gets more complex. A 2-line missing null check disappears inside a 60-line method's global AST counts.

### Design (`1_Source/models/localized_block_model.py`)
1. Split each snippet with Tree-sitter into structured blocks (`if`, `try`, `catch`, `using`, `lock`, loops, `switch`) and overlapping 4-statement windows (capped at `16` blocks).
2. Train Stage A block scorers (`block_hgb` + `block_lex_lr`) with bag-normalized weights (`1 / num_blocks`).
3. Generate **out-of-fold Stage A predictions grouped by `repo_family`** before training Stage B so there is zero leakage.
4. Aggregate block scores into `14` MIL features and fit both a pure MIL head (ablation) and a combined MIL + global AST/Roslyn head.

### Measured Results (`4_Build/reports/localized_experiment_report.json`)

| Metric | `hybrid_ensemble` (Default) | `localized_block_mil` | `localized_block_mil` (Pure MIL Ablation) |
|---|---:|---:|---:|
| **Validation Accuracy** | **`0.6383`** (`0.6902` ROC) | `0.6378` (`0.6842` ROC) | `0.6255` (`0.6641` ROC) |
| **Held-Out Test Accuracy** | `0.6198` (`0.6759` ROC) | **`0.6264`** (`0.6756` ROC) | `0.6141` (`0.6463` ROC) |
| **Test Macro F1** | `0.6155` | **`0.6187`** | `0.6062` |
| **Test Clean / Bugged Recall** | `0.7247` / `0.5148` | `0.7687` / `0.4841` | `0.7564` / `0.4719` |
| **Artifact Size on Disk** | `188.17 MB` | **`1.64 MB`** (`115×` smaller) | `1.64 MB` |
| **Training Time (CPU)** | `273.83 s` | **`74.37 s`** (`3.7×` faster) | *(included)* |
| **Val Batch Inference (`n=1,960`)** | `52.12 s` | **`12.01 s`** (`4.3×` faster) | `7.05 s` |
| **Val Peak Memory (`tracemalloc`)** | `130.08 MB` | **`32.85 MB`** (`4.0×` lower) | `26.05 MB` |

### Why It Matters (and Honest Limitation)
- `localized_block_mil` achieved the **highest held-out test accuracy (`62.64%`) and Macro F1 (`0.6187`)** of all 8 models in the rebuilt workspace, while outperforming `hybrid_ensemble` on moderate (`61.55%` vs `60.48%`), high (`58.10%` vs `56.90%`), and very high (`53.70%` vs `52.78%`) complexity code.
- It is dramatically lighter and faster, and provides block-level risk previews via `explain_blocks()`.
- However, it still falls far short of `80%`, Bugged recall on `11+` complexity code remains very low (`6.0%`), and its repo-clustered 95% CI (`[60.74%, 64.55%]`) overlaps `hybrid_ensemble`'s CI (`[60.05%, 63.88%]`), so no statistical significance is claimed without a paired test. Because it slightly trailed `hybrid_ensemble` on validation (`0.6378` vs `0.6383`), we retained `hybrid_ensemble` as the default model.
- **Next step**: True statement-/line-level supervision (labeling only the edited AST diff lines rather than inheriting the whole-method label for every block) and fine-tuned diff-aware code models.
