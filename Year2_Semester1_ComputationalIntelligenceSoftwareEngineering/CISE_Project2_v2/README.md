# C# Source Code Bug Detection Classifier

A locally executable Machine Learning project for the university course **Computational Intelligence in Software Engineering**. The system classifies C# source code (both individual methods and complete classes) into `Clean` (`0`) or `Bugged` (`1`) at inference time.

---

## Problem Definition

Given a C# method or complete class supplied by a user at runtime, predict whether the snippet contains a demonstrable software bug (`Bugged`) or not (`Clean`).

- **Primary Evaluation Objective**: Achieve at least **80% precision (`0.80`) for the `Bugged` class** on a held-out, repository-disjoint test dataset while avoiding trivial classifiers that predict almost everything as `Clean`.
- **Actual Measured Result**: On the held-out test set (`745` samples from `81` unseen repositories), the validation-selected best model (`microsoft/codebert-base`) achieved **`61.90%` (`0.6190`) Bugged precision** (`10.40%` recall, `63` predicted Bugged out of `375` actual Bugged), so the **80% target was not achieved** under strict cross-repository generalization. See [Evaluation Documentation](5_Documentation/evaluation_documentation.md) for the full breakdown and analysis.

---

## Technologies

- **Python**: `3.13.16` (inside a project-local `.venv`)
- **Deep Learning / Transformers**: `torch==2.15.0`, `transformers==5.27.0`, `accelerate==1.16.0`
- **Datasets & Data Analysis**: `datasets==5.2.0`, `pandas==3.1.2`, `numpy==2.5.5`, `pyarrow==26.0.1`
- **Traditional ML & Metrics**: `scikit-learn==1.9.1`, `joblib==1.6.0`
- **C# Parsing**: `tree-sitter==0.27.0`, `tree-sitter-c-sharp==0.24.0`
- **Visualization & UI**: `streamlit==1.68.0`, `matplotlib==3.11.2`, `seaborn==0.13.2`
- **Testing**: `pytest==9.2.0`

---

## Installation and Virtual Environment Setup

All commands must run inside the project-local `.venv` (never global Python).

### macOS / Linux

```bash
python3.13 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
echo "$(pwd)/1_Source" > .venv/lib/python3.13/site-packages/cise_project_source.pth
```

### Windows (PowerShell)

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
"$PWD\1_Source" | Out-File -Encoding ascii .venv\Lib\site-packages\cise_project_source.pth
```

---

## CLI Workflows

*(Replace `.venv/bin/python` with `.venv\Scripts\python.exe` on Windows PowerShell.)*

### 1. Collect Raw C# Datasets

Collects C# bug/fix data into `2_Dataset/raw/` with local caching and resume support:

```bash
.venv/bin/python -m application.cli collect \
  --sources inferredbugs crossvul cvefixes github \
  --github-repos 6 \
  --github-commits 15 \
  --cvefixes-timeout 90
```

Each collector can also run standalone, for example:

```bash
.venv/bin/python -m dataset.collectors.inferredbugs_collector
.venv/bin/python -m dataset.collectors.existing_datasets_collector
.venv/bin/python -m dataset.collectors.cvefixes_collector
.venv/bin/python -m dataset.collectors.github_collector
```

### 2. Build, Deduplicate, Validate, and Split the Dataset

Cleans snippets, filters cosmetic diffs using `tree-sitter-c-sharp`, removes exact/normalized/near duplicates and label conflicts, builds diagnostic charts, and creates leakage-free `70% / 15% / 15%` repository-grouped splits:

```bash
.venv/bin/python -m application.cli build-dataset --seed 42
```

To re-run only splitting or preprocessing:

```bash
.venv/bin/python -m application.cli preprocess
.venv/bin/python -m application.cli split --seed 42
```

### 3. Train Models (Validation-Only Selection)

Trains TF-IDF baselines (`baseline_lr`, `baseline_svm`) on CPU and fine-tunes `microsoft/codebert-base` (`codebert`) and `microsoft/unixcoder-base-nine` (`unixcoder`) on GPU/MPS/CPU, selecting thresholds and the winning model strictly on the validation split:

```bash
.venv/bin/python -m application.cli train \
  --models baseline_lr baseline_svm codebert unixcoder \
  --epochs 3 \
  --batch-size 8 \
  --max-length 256 \
  --learning-rate 3e-5 \
  --freeze-layers 6 \
  --seed 42 \
  --device auto \
  --target-precision 0.80
```

### 4. Evaluate on Held-Out Test Split

Evaluates all trained models once on `2_Dataset/splits/test.parquet` using their frozen validation thresholds, writing JSON/Markdown reports, PNG plots, and CSV predictions to `4_Build/`:

```bash
.venv/bin/python -m application.cli evaluate --device auto --target-precision 0.80
```

### 5. Real-Time Local Inference

Classify a `.cs` file or inline C# code completely offline:

```bash
.venv/bin/python -m application.cli predict --file path/to/Sample.cs
.venv/bin/python -m application.cli predict --code "public int Len(string s) { return s.Length; }"
```

### 6. Launch Local Streamlit GUI

```bash
.venv/bin/python -m application.cli app
```

### 7. Run Automated Tests

```bash
# Fast offline unit tests (no downloaded models or internet required)
.venv/bin/pytest 1_Source/tests -m "not integration" -v

# Integration tests (verifies real splits, offline model inference, and Streamlit UI)
.venv/bin/pytest 1_Source/tests -m integration -v
```

---

## Project Structure

```text
CISE_Project2_v2/
├── 1_Source/
│   ├── application/          # CLI, Streamlit GUI (app.py), inference API, config.py
│   ├── dataset/
│   │   ├── collectors/       # InferredBugs, CVEfixes, GitHub REST, CrossVul C#
│   │   ├── preprocessors/    # tree-sitter C# parser, cleaner
│   │   ├── validators/       # deduplicator, quality_validator, leakage-free splitter
│   │   ├── dataset_builder.py
│   │   └── schema.py
│   ├── models/               # baseline.py, codebert_classifier.py, trainer.py, evaluator.py
│   ├── utilities/            # logging, I/O, deterministic seeds & device resolver
│   └── tests/                # unit tests + integration tests
├── 2_Dataset/                # raw/, processed/, splits/, dataset_metadata.json
├── 3_Temporal/               # logs/, temporary/
├── 4_Build/                  # models/, reports/, predictions/
├── 5_Documentation/          # dataset, model, and evaluation documentation
├── .venv/
├── requirements.txt
├── README.md
└── VERSION_SUMMARY.md
```

---

## Hardware Requirements

- **Minimum (Baselines + CPU Inference)**: Multi-core CPU, 8 GB RAM.
- **Recommended (Transformer Fine-Tuning)**: NVIDIA CUDA GPU or Apple Silicon MPS (`>= 16 GB` unified memory). On Apple M4 (16 GB RAM), `batch_size=8`, `max_length=256`, and `freeze_bottom_layers=6` keeps peak Metal memory around `2.18 GB` and finishes 3 epochs in ~18 minutes per transformer model.

---

## Limitations

- **Cross-Repository Generalization**: When tested strictly on unseen C# repositories, the best model achieved `61.90%` Bugged precision at `10.40%` recall (`0.5519` PR-AUC), below the `80%` target.
- **Single-Snippet Context**: Methods and classes are classified without project-wide compilation, call graphs, or runtime inputs, whereas many real C# bugs (e.g., resource leaks or null propagation across callers) span multiple files.
- **Statistical Estimate Only**: Predictions and confidence values do not guarantee code correctness or security.

---

## Further Documentation

- [Dataset Documentation](5_Documentation/dataset_documentation.md)
- [Model Documentation](5_Documentation/model_documentation.md)
- [Evaluation Documentation](5_Documentation/evaluation_documentation.md)
- [Version Summary](VERSION_SUMMARY.md)
