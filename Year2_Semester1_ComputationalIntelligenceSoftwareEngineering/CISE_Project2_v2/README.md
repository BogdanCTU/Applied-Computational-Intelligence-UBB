# C# Source Code Bug Detection Classifier

A locally executable Machine Learning project for the university course **Computational Intelligence in Software Engineering**. The system classifies C# source code (both individual methods and complete classes) into `Clean` (`0`) or `Bugged` (`1`) at inference time.

---

## Problem Definition

Given a C# method or complete class supplied by a user at runtime, predict whether the snippet contains a demonstrable software bug (`Bugged`) or not (`Clean`).

- **Primary Evaluation Objective**: Achieve at least **80% precision (`0.80`) for the `Bugged` class** on a held-out, repository-disjoint test dataset while avoiding trivial classifiers (`min_recall >= 0.10` and minimum predicted Bugged count).
- **Actual Measured Result**:
  - **Phase 1 (`v1_original`, `745` held-out test samples, `81` unseen repos)**: Validation-selected `codebert` achieved **`61.90%` (`0.6190`) Bugged precision** (`10.40%` recall, `17.81%` Bugged F1, `0.5519` PR-AUC).
  - **Phase 2 (`v2_audited`, `1,394` verified paired samples, `208` held-out test samples, `65` unseen repos)**: Dataset quality audit removed `1,366` unverified `InferredBugs` pairs and `841` unpaired singletons while preserving `v1_original` intact. On `v2_audited`, all 8 models exceeded `80%` Bugged precision on validation (`83.82%` precision, `54.29%` recall for winner `ast_rf__v2_audited__v2_audited`), and on the held-out test set the validation winner achieved **`64.58%` Bugged precision**, **`29.81%` recall**, **`40.79%` Bugged F1**, and **`0.6174` PR-AUC** (`hybrid_lr` reached **`68.00%` test precision**, `32.69%` recall, `44.16%` F1, `0.6247` PR-AUC).
  - **80% Test Target Status**: **Not achieved on the held-out test set** under strict cross-repository generalization, though dataset auditing and AST/hybrid modeling more than doubled Bugged F1 (`0.1781` -> `0.4079` / `0.4528`). See [Evaluation Documentation](5_Documentation/evaluation_documentation.md) and [Dataset Documentation](5_Documentation/dataset_documentation.md).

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

### 2b. Audit Dataset Quality and Build `v2_audited`

Audits before/after fix evidence, singletons, source skew, and syntax quality on `v1_original` (`4_Build/reports/dataset_audit/`) and creates `2_Dataset/versions/v2_audited/` without overwriting `v1_original`:

```bash
.venv/bin/python -m application.cli audit-dataset --seed 42
```

### 3. Train Models (Validation-Only Selection)

Trains traditional ML baselines (`baseline_lr`, `baseline_svm`), AST & hybrid classifiers (`ast_hgb`, `ast_rf`, `hybrid_lr`, `hybrid_ensemble`), and transformers (`codebert`, `unixcoder`) on `v1_original` or `v2_audited`, registering runs in `4_Build/models/model_registry.json` and `4_Build/experiments/`:

```bash
.venv/bin/python -m application.cli train \
  --models baseline_lr baseline_svm ast_hgb ast_rf hybrid_lr hybrid_ensemble codebert unixcoder \
  --dataset-version v2_audited \
  --version-tag v2_audited \
  --epochs 3 \
  --batch-size 8 \
  --max-length 256 \
  --learning-rate 3e-5 \
  --freeze-layers 6 \
  --min-recall 0.10 \
  --seed 42 \
  --device auto \
  --target-precision 0.80
```

### 4. Evaluate on Held-Out Test Split & Run Error Analysis

Evaluates registered models once on the chosen held-out test split using their frozen validation thresholds, and inspects false positives/negatives and probability collapse:

```bash
.venv/bin/python -m application.cli evaluate --dataset-version v2_audited --version-tag v2_audited --device auto --target-precision 0.80
.venv/bin/python -m application.cli error-analysis --dataset-version v2_audited --predictions-dir 4_Build/predictions/v2_audited --output-dir 4_Build/reports/error_analysis_v2_audited
.venv/bin/python -m application.cli list-models
```

### 5. Real-Time Local Inference

Classify a `.cs` file or inline C# code completely offline:

```bash
.venv/bin/python -m application.cli predict --file path/to/Sample.cs
.venv/bin/python -m application.cli predict --code "public int Len(string s) { return s.Length; }"
```

### 6. Launch Local Cross-Platform Streamlit GUI

The minimalist, zero-emoji local web app (`1_Source/application/app.py`) provides 5 views (`Classify`, `Training`, `Evaluation`, `Dataset Inspection`, `Models`) plus a `Demonstration Mode` backed by verified local C# samples (`2_Dataset/demo_samples.json`).

**Windows (PowerShell):**

```powershell
.\run_app.ps1
# Or with custom port:
.\run_app.ps1 -Port 8502
# Or directly via .venv:
.venv\Scripts\python.exe -m streamlit run 1_Source/application/app.py
```

**macOS / Linux:**

```bash
./run_app.sh
# Or with custom port:
./run_app.sh --port 8502
# Or directly via .venv:
.venv/bin/python -m streamlit run 1_Source/application/app.py
```

### 7. Run Automated Tests

```bash
# Fast offline unit and GUI tests (no downloaded models or internet required)
.venv/bin/pytest 1_Source/tests -m "not integration" -v

# Integration tests (verifies real splits, offline model inference, and Streamlit UI)
.venv/bin/pytest 1_Source/tests -m integration -v

# Complete suite (38 tests total: 35 unit/GUI + 3 integration)
.venv/bin/pytest 1_Source/tests -v
```

---

## Project Structure

```text
CISE_Project2_v2/
├── 1_Source/
│   ├── application/          # CLI, minimalist GUI (app.py, views/, components/, ui_state.py, demo_samples.py), inference.py, config.py
│   ├── dataset/
│   │   ├── collectors/       # InferredBugs, CVEfixes, GitHub REST, CrossVul C#
│   │   ├── preprocessors/    # tree-sitter C# parser, cleaner, 45 AST structural features (ast_features.py)
│   │   ├── validators/       # deduplicator, quality_validator, leakage-free splitter, auditor (auditor.py)
│   │   ├── dataset_builder.py
│   │   └── schema.py
│   ├── models/               # baseline.py, improved_models.py, codebert_classifier.py, trainer.py, evaluator.py, error_analyzer.py, experiment_manager.py
│   ├── utilities/            # logging, I/O, deterministic seeds & device resolver
│   └── tests/                # 35 offline unit & GUI tests + 3 integration tests
├── 2_Dataset/                # raw/, processed/, splits/ (v1_original), versions/v2_audited/, demo_samples.json, dataset_metadata.json
├── 3_Temporal/               # logs/, temporary/
├── 4_Build/                  # models/ (16 models + model_registry.json + best_model/), experiments/, reports/, predictions/
├── 5_Documentation/          # dataset, model, evaluation, and GUI documentation
├── .venv/
├── run_app.ps1               # Windows PowerShell launcher using .venv
├── run_app.sh                # macOS/Linux launcher using .venv
├── requirements.txt
├── README.md
└── VERSION_SUMMARY.md
```

---

## Hardware Requirements

- **Minimum (Baselines + AST/Hybrid ML + CPU Inference)**: Multi-core CPU, 8 GB RAM.
- **Recommended (Transformer Fine-Tuning)**: NVIDIA CUDA GPU or Apple Silicon MPS (`>= 16 GB` unified memory). On Apple M4 (16 GB RAM), `batch_size=8`, `max_length=256`, and `freeze_bottom_layers=6` keeps peak Metal memory around `2.18 GB`.

---

## Limitations

- **Cross-Repository Generalization**: When tested strictly on unseen C# repositories, the Phase 2 `v2_audited` validation winner (`ast_rf__v2_audited__v2_audited`) reached `64.58%` Bugged precision at `29.81%` recall (`0.6174` PR-AUC), and `hybrid_lr__v2_audited__v2_audited` reached `68.00%` precision (`0.6247` PR-AUC), remaining below the `80%` held-out test target (`v1_original` `codebert`: `61.90%`).
- **Single-Snippet Context**: Methods and classes are classified without project-wide compilation, call graphs, or runtime inputs, and the classifier is not a static-analysis bug locator that pinpoints exact faulty lines.
- **Statistical Estimate Only**: Returned probability scores (whether train-calibrated sigmoid scores or uncalibrated outputs) are not guaranteed confidence bounds and do not prove code correctness or security.
- **Platform Verification**: Live execution and browser server startup were verified on macOS (`Python 3.13.16`). The Windows launcher (`run_app.ps1`) and Windows process handling were inspected for portability, but live execution on Windows was not tested in this environment.

---

## Further Documentation

- [Dataset Documentation](5_Documentation/dataset_documentation.md)
- [Model Documentation](5_Documentation/model_documentation.md)
- [Evaluation Documentation](5_Documentation/evaluation_documentation.md)
- [GUI Documentation](5_Documentation/gui_documentation.md)
- [Version Summary](VERSION_SUMMARY.md)
