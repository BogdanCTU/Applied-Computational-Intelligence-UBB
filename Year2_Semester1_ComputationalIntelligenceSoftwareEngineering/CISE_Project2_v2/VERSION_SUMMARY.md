# VERSION_SUMMARY.md

## 1. Project Purpose
Locally executable supervised binary classifier for C# source code (`Clean` = `0`, `Bugged` = `1`) supporting both individual C# methods and complete C# classes, built for the course "Computational Intelligence in Software Engineering" with a primary target of >= 80% `Bugged`-class precision on an independent held-out test set.

## 2. Current Implementation Status
**Complete and verified end-to-end.** Dataset collectors, `tree-sitter-c-sharp` preprocessing, deduplication & conflict removal, leakage-free repository-grouped splitting, TF-IDF baselines, CodeBERT & UniXcoder-Nine fine-tuning, validation-only threshold selection, held-out test evaluation, local inference API, CLI, Streamlit GUI, unit tests, integration tests, and documentation are all implemented and executed.

## 3. Technology Stack
- **Python**: `3.13.16` in project-local `.venv` (`.venv/lib/python3.13/site-packages/cise_project_source.pth` points to `1_Source/`)
- **ML / DL**: `torch==2.15.0` (Apple M4 MPS + CPU), `transformers==5.27.0`, `accelerate==1.16.0`, `scikit-learn==1.9.1`, `joblib==1.6.0`
- **Data & Parsing**: `datasets==5.2.0`, `pandas==3.1.2`, `numpy==2.5.5`, `pyarrow==26.0.1`, `tree-sitter==0.27.0`, `tree-sitter-c-sharp==0.24.0`
- **UI & Reporting**: `streamlit==1.68.0`, `matplotlib==3.11.2`, `seaborn==0.13.2`, `requests==2.34.2`
- **Testing**: `pytest==9.2.0`

## 4. Directory Structure
- `1_Source/application/`: `config.py`, `inference.py`, `app.py`, `cli.py`
- `1_Source/dataset/`: `schema.py`, `dataset_builder.py`, `collectors/` (`base.py`, `inferredbugs_collector.py`, `cvefixes_collector.py`, `github_collector.py`, `existing_datasets_collector.py`), `preprocessors/` (`csharp_parser.py`, `cleaner.py`), `validators/` (`deduplicator.py`, `quality_validator.py`, `splitter.py`)
- `1_Source/models/`: `baseline.py`, `codebert_classifier.py`, `evaluator.py`, `trainer.py`
- `1_Source/utilities/`: `logging_utils.py`, `io_utils.py`, `seed_utils.py`
- `1_Source/tests/`: `conftest.py`, `test_dataset.py`, `test_models.py`, `test_inference.py`, `test_evaluation.py`, `test_cli.py`, `test_integration.py`
- `2_Dataset/`: `raw/`, `processed/unified_dataset.{parquet,csv}`, `splits/{train,val,test}.{parquet,csv}`, `dataset_metadata.json`
- `3_Temporal/`: `logs/pipeline.log`, `temporary/`
- `4_Build/`: `models/{baseline_lr,baseline_svm,codebert,unixcoder,best_model}`, `reports/`, `predictions/`
- `5_Documentation/`: `dataset_documentation.md`, `model_documentation.md`, `evaluation_documentation.md`

## 5. Dataset Sources
- **InferredBugs (`microsoft/InferredBugs`, MIT)**: `8,728` raw records -> `4,650` final samples (methods + enclosing classes; `154` cosmetic diffs skipped).
- **CrossVul (`hitoshura25/crossvul`, Apache-2.0 / CC-BY-4.0)**: `340` raw records (`94` C# CVE file pairs, `is_security_focused=True`) -> `245` final samples.
- **CVEfixes (`hitoshura25/cvefixes`, Apache-2.0 / CC-BY-4.0)**: `122` raw records (`102` C# rows out of `12,987` scanned, `is_security_focused=True`) -> `68` final samples.
- **GitHub Public API (`github_collector.py`, MIT/Apache-2.0)**: `4` raw records (`2` filtered bug-fix commits out of `78` inspected) -> `4` final samples.

## 6. Dataset Construction Methodology
1. Cleaned with `tree-sitter-c-sharp` (`min_chars=30`, `max_chars=3500`, `min_lines=2`, `max_lines=120`, `keep_minor_syntax_errors=True` up to `error_ratio<=0.15`, rejecting non-C#).
2. Deduplicated across exact SHA-256 (`865` conflicts + `694` dups removed), AST-normalized SHA-256 (`23` conflicts + `19` dups removed), and 64-bit SimHash / 5-gram AST shingle LSH (`Jaccard >= 0.90`: `63` conflicts + `21` dups removed).
3. Final dataset: **`4,967`** samples (`Clean=2,448`, `Bugged=2,519`; `Method=3,921`, `Class=1,046`; `690` repos).
4. Repository-grouped Union-Find 70/15/15 split (`seed=42`): `train=3,476` (`499` repos), `val=746` (`110` repos), `test=745` (`81` repos). `leakage_checks_passed=True`, `repository_disjoint=True`, `cross_split_near_dups=0`.

## 7. Model Architecture
- **Baselines (`BaselineBugClassifier`)**: Word/operator TF-IDF (1–2 n-grams) + char_wb TF-IDF (3–5 n-grams) + `LogisticRegression` (`baseline_lr`) or `CalibratedClassifierCV(LinearSVC)` (`baseline_svm`).
- **Transformers (`TransformerBugClassifier`)**: `microsoft/codebert-base` (`codebert`) and `microsoft/unixcoder-base-nine` (`unixcoder`) with `attn_implementation="eager"`, embeddings + bottom 6/12 layers frozen (`43.1M` trainable params), `max_length=256`, head+tail truncation (`70%/30%`), and AST method-decomposition (`max` across methods) / sliding-window aggregation for long classes at inference.

## 8. Training Workflow
- Command: `.venv/bin/python -m application.cli train --models baseline_lr baseline_svm codebert unixcoder --epochs 3 --batch-size 8 --max-length 256 --learning-rate 3e-5 --freeze-layers 6 --seed 42 --device auto --target-precision 0.80`
- Validation threshold sweep enforces `num_predicted_bugged >= max(10, ceil(0.10 * num_actual_bugged))` (`>= 39` on `val`). Best model selected on `val`: **`codebert`** (`th=0.4856`, `val_precision_bugged=0.7292`, `val_recall_bugged=0.0911`, `val_pr_auc=0.5687`) -> exported to `4_Build/models/best_model/`.

## 9. Inference Workflow
- Module: `1_Source/application/inference.py` (`BugDetectionInferenceEngine`, `classify_csharp_code`).
- CLI: `.venv/bin/python -m application.cli predict --file <path.cs>` or `--code "<csharp>"`.
- Runs strictly locally (`local_files_only=True`), returns `classification`, `bugged_probability`, `clean_probability`, `confidence`, `threshold`, `model_name`, `inference_time_ms`, `truncated`, `sample_type_detected`, `syntax_valid`, and disclaimer.

## 10. GUI Workflow
- Streamlit app: `1_Source/application/app.py`, launched via `.venv/bin/python -m application.cli app`.
- Provides multiline C# code input, `.cs` upload, model selector, optional threshold override, `Classify` button, probability/confidence/latency metrics, and limitations notice.

## 11. Important Configuration Settings (`1_Source/application/config.py`)
- `DatasetConfig`: `min_chars=30`, `max_chars=3500`, `min_lines=2`, `max_lines=120`, `keep_minor_syntax_errors=True`, `max_syntax_error_ratio=0.15`, `near_dup_jaccard_threshold=0.90`.
- `SplitConfig`: `train_ratio=0.70`, `val_ratio=0.15`, `test_ratio=0.15`, `seed=42`, `group_by="repository"`.
- `TransformerConfig`: `default_pretrained_model="microsoft/codebert-base"`, `max_length=256`, `head_ratio=0.70`, `epochs=3`, `batch_size=8`, `learning_rate=3e-5`, `freeze_bottom_layers=6`.
- `EvaluationConfig`: `target_precision=0.80`, `min_bugged_predictions_ratio=0.10`, `min_bugged_predictions_floor=10`.

## 12. Test Status
- Offline unit tests (`.venv/bin/pytest 1_Source/tests -m "not integration" -v`): **16 passed, 0 failed** (uses synthetic fixtures & tiny local Roberta model; no downloads required).
- Integration tests (`.venv/bin/pytest 1_Source/tests -m integration -v`): **3 passed, 0 failed** (verifies real split zero-leakage, offline `best_model` inference, and Streamlit `AppTest` smoke run).

## 13. Evaluation Status
Evaluated once on held-out `test` (`745` samples, `375` actual Bugged):
- `codebert` (best): `Prec_Bug=0.6190`, `Rec_Bug=0.1040`, `F1_Bug=0.1781`, `Macro_F1=0.4179`, `ROC-AUC=0.5553`, `PR-AUC=0.5519`, `Pred_Bug=63`, `CM=[[346,24],[336,39]]`.
- `unixcoder`: `Prec_Bug=0.6038`, `Rec_Bug=0.0853`, `F1_Bug=0.1495`, `PR-AUC=0.5500`.
- `baseline_lr`: `Prec_Bug=0.5581`, `Rec_Bug=0.0640`, `F1_Bug=0.1148`, `PR-AUC=0.5850`.
- `baseline_svm`: `Prec_Bug=0.5278`, `Rec_Bug=0.0507`, `F1_Bug=0.0925`, `PR-AUC=0.5823`.
- **80% Bugged precision target achieved**: **No** (`61.90%` vs `80.00%`).

## 14. Known Limitations
- `codebert` did not reach `80%` Bugged precision on unseen repositories (`61.90%` precision, `10.40%` recall) because before/after commit pairs differ subtly and many static-analysis bugs require inter-procedural context beyond an isolated snippet.
- `93.6%` of training samples come from `InferredBugs` (heavy skew toward `RESOURCE_LEAK` and `NULL_DEREFERENCE`).
- Apple M4 16 GB RAM limits batch size/sequence length without layer freezing (`bs=16, seq=384` caused Metal OOM).

## 15. Remaining Tasks
- Future improvement (outside current pass): pairwise/contrastive fine-tuning on minimal AST diffs, Roslyn/inter-procedural context enrichment, and expanded authenticated GitHub C# bug-fix mining to push Bugged precision above 80% on unseen repositories.
