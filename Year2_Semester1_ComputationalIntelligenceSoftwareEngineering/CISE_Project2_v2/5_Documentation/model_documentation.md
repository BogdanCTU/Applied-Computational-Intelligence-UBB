# Model Documentation

## 1. Classification Task

Supervised binary classification of C# source code snippets (`Method` or `Class`) into:
- `0` (`Clean`): No demonstrable bug detected.
- `1` (`Bugged`): Source code contains a demonstrable bug.

All training, threshold selection, and model comparison use **only** `train` (`3,476` samples) and `val` (`746` samples). The `test` split (`745` samples) is locked until final evaluation.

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
- **Long-Class Inference (`use_sliding_window=True`)**: When an input class at inference time exceeds `max_length - 2` tokens, `TransformerBugClassifier.predict_proba` extracts C# methods via `tree-sitter-c-sharp` (`extract_methods`, up to `8` methods) and takes `max(method_probs)` (or falls back to overlapping token sliding windows averaged via `mean` when fewer than 2 methods exist).

### Training Configuration
- Optimizer: `AdamW(lr=3e-5, weight_decay=0.01)`
- Scheduler: Linear warmup (`10%` of steps) + linear decay
- Loss: `CrossEntropyLoss` (`label_smoothing=0.0`)
- Epochs: `3` (`batch_size=8`, `max_grad_norm=1.0`, `seed=42`)
- Checkpoint Selection: Best epoch weights retained strictly by validation PR-AUC (`codebert`: epoch 2, `val_pr_auc=0.5687`; `unixcoder`: epoch 3, `val_pr_auc=0.5475`).

---

## 4. Validation-Only Threshold Selection & Model Choice

Implemented in `1_Source/models/evaluator.py` (`select_threshold_on_validation`):
- Target: `Bugged` precision `>= 0.80`.
- Degenerate-predictor guard: requires `num_predicted_bugged >= max(10, ceil(0.10 * num_actual_bugged))` (`>= 39` predictions on `val` where `num_actual_bugged = 384`).
- None of the 4 models reached `0.80` precision on validation while satisfying `>= 39` predictions; each model therefore selected the highest-precision valid threshold on validation:
  - **`codebert` (Winner)**: `threshold=0.4856`, `val_precision_bugged=0.7292`, `val_recall_bugged=0.0911`, `val_f1_bugged=0.1620` (`48` predicted Bugged).
  - `baseline_svm`: `threshold=0.5766`, `val_precision_bugged=0.7250`, `val_recall_bugged=0.0755`, `val_pr_auc=0.5974`.
  - `baseline_lr`: `threshold=0.7009`, `val_precision_bugged=0.7021`, `val_recall_bugged=0.0859`, `val_pr_auc=0.5843`.
  - `unixcoder`: `threshold=0.5195`, `val_precision_bugged=0.6923`, `val_recall_bugged=0.0703`, `val_pr_auc=0.5475`.

The winning `codebert` checkpoint and its frozen threshold (`0.485585`) were copied to `4_Build/models/best_model/`.

---

## 5. Local Inference Pipeline (`1_Source/application/inference.py`)

- `BugDetectionInferenceEngine` loads `inference_config.json` and model weights once (`local_files_only=True`, zero external network calls).
- Validates non-empty strings (`<= 200,000` chars), detects `Method` vs `Class` and `syntax_valid` via `tree-sitter-c-sharp`, computes probabilities and wall-clock latency (`inference_time_ms`), applies the frozen threshold, and returns a statistical-estimate disclaimer alongside the prediction.
