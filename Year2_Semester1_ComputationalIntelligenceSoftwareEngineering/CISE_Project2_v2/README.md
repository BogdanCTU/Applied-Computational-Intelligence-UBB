# C# Source Code Bug Detection Classifier

A locally executable Machine Learning system for **Computational Intelligence in Software Engineering**. It classifies C# source code snippets (both individual methods and complete classes) into `Clean` (`0`) or `Bugged` (`1`) at inference time.

---

## Problem Definition and Current Result

Given a C# method or complete class supplied at runtime, predict whether the snippet contains a demonstrable software bug (`Bugged`) or not (`Clean`).

- **Primary Objective**: Achieve **Classification Accuracy >= `0.80` (`80.00%`)** on an independent, repository-family-disjoint held-out test dataset, with a secondary safeguard targeting **>= `70%` recall for both `Clean` and `Bugged`**.
- **Measured Canonical Result**:
  - **80% Held-Out Target Achieved?**: **No.**
  - **5-Fold Repository-Family-Grouped CV (`train = 9,060`, `1,804` repo families)**: `hybrid_ensemble` reached **`0.6249`** OOF accuracy (`fold_mean = 0.6230 ± 0.0056`, `0.6673` ROC-AUC, `0.6838` PR-AUC); `ast_hgb` reached `0.6199` OOF (`fold_mean = 0.6160 ± 0.0027`, `0.6557` ROC-AUC); `ast_rf` reached `0.6182` OOF (`0.6603` ROC-AUC).
  - **Validation Selection (`val = 1,944`, `336` repos / `330` repo families)**: `hybrid_ensemble` (`combined_context` profile) ranked highest among 15 evaluated candidates with **`63.89%` accuracy** (`0.6389` balanced accuracy, `0.6700` ROC-AUC, `0.6925` PR-AUC, `76.54%` Clean recall, `51.23%` Bugged recall, frozen threshold `0.540361`).
  - **Held-Out Test Evaluation (`test = 1,940`, `410` unseen repos / `406` unseen repo families, single pass)**: Frozen `hybrid_ensemble` achieved **`63.09%` accuracy** (95% Wilson CI `[0.6092, 0.6521]`, repo-clustered bootstrap 95% CI `[0.6127, 0.6489]`), `63.09%` balanced accuracy, `76.60%` Clean recall, `49.59%` Bugged recall, `0.6241` Macro F1, `0.6668` ROC-AUC, and `0.6841` PR-AUC (`TP=481, TN=743, FP=227, FN=489`).
  - **Standalone 280-Sample Baseline Benchmark Comparison (read-only)**: On the preserved `280`-sample held-out benchmark (`2_Dataset/benchmarks/baseline_test_280.parquet`, `73` unseen repos), the expanded `hybrid_ensemble` model reached **`65.36%` accuracy** (`0.7041` ROC-AUC) compared to `65.00%` for the earlier `1,870`-sample `hybrid_ensemble` baseline.

---

## Single Canonical Project Workflow

The project operates on **one canonical dataset**, **one active training workflow**, and **one default model** (`hybrid_ensemble`):

- **Expanded Canonical Dataset (`2_Dataset/splits/{train,val,test}`)**: **`12,944` balanced samples** (`6,472` Clean, `6,472` Bugged; `9,648` Methods, `3,296` Classes) across **`2,578` distinct C# repositories**, combining strictly verified bug-fix pairs (`commitpack=11,998`, `inferredbugs=886`, `crossvul=56`, `github=4`) with structural matched Clean file siblings (`confounder_audit.json` passed; `repository_family_disjoint=True`, `cross_split_near_dups=0`).
- **Modular GitHub + CommitPack Expansion Pipeline**: Resumable repository discovery and commit mining via `GITHUB_TOKEN`, Roslyn symbol-aligned before/after method and class extraction (`RoslynAnalyzer`), multi-level evidence verification (`verified` vs `manual_review` export vs `rejected`), 4-level deduplication, and repository-family-disjoint splitting.
- **Standalone Frozen Legacy Test Benchmark**: `2_Dataset/benchmarks/baseline_test_280.{parquet,csv}` is preserved read-only strictly for scientific comparison against pre-expansion performance; those `73` repositories are excluded from training, validation, and testing splits of the expanded dataset.

---

## Technologies

- **Python**: `3.13.16` (inside project-local `.venv`)
- **Deep Learning / Embeddings**: `torch==2.15.0`, `transformers==5.27.0`, `accelerate==1.16.0` (`microsoft/unixcoder-base-nine` and `microsoft/codebert-base` frozen embedding evaluation on CPU/CUDA/MPS)
- **Datasets & Data Analysis**: `datasets==5.2.0`, `pandas==3.1.2`, `numpy==2.5.5`, `pyarrow==26.0.1`
- **Traditional ML & Metrics**: `scikit-learn==1.9.1`, `joblib==1.6.0`
- **C# Parsing & Semantic Analysis**: `tree-sitter==0.27.0`, `tree-sitter-c-sharp==0.24.0`, `.NET 9` Roslyn analyzer (`Microsoft.CodeAnalysis.CSharp 4.14.0`, automatic fallback when `.NET` is unavailable)
- **Visualization & UI**: `streamlit==1.68.0`, `matplotlib==3.11.2`, `seaborn==0.13.2`, `requests==2.34.2`
- **Testing**: `pytest==9.2.0`

---

## Installation and Virtual Environment Setup

Run all commands using the project-local `.venv`.

### macOS / Linux

```bash
python3.13 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
echo "$(pwd)/1_Source" > .venv/lib/python3.13/site-packages/cise_project_source.pth
dotnet build 1_Source/dataset/preprocessors/roslyn_analyzer/RoslynAnalyzer.csproj -c Release --nologo
```

### Windows (PowerShell)

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
"$PWD\1_Source" | Out-File -Encoding ascii .venv\Lib\site-packages\cise_project_source.pth
dotnet build 1_Source\dataset\preprocessors\roslyn_analyzer\RoslynAnalyzer.csproj -c Release --nologo
```

### Optional GitHub Mining Authentication

To expand dataset collection from GitHub repositories beyond unauthenticated rate limits (`60` core API calls/hour), export a personal access token (read-only public repo scope; never hardcoded in code):

```bash
export GITHUB_TOKEN="your_token_here"
.venv/bin/python -m application.cli mine-github --max-repos 100 --max-commits 50
```

---

## Standard CLI Workflows

*(Replace `.venv/bin/python` with `.venv\Scripts\python.exe` on Windows PowerShell.)*

### 1. Mine Additional GitHub Data & Build the Canonical Dataset

```bash
.venv/bin/python -m application.cli mine-github --max-repos 50 --max-commits 30
.venv/bin/python -m application.cli build-dataset --seed 42
.venv/bin/python -m application.cli confounder-audit
```

Builds `2_Dataset/splits/{train,val,test}`, writes `2_Dataset/dataset_metadata.json`, exports uncertain samples to `2_Dataset/manual_review/uncertain_samples.csv`, enforces zero repository-family/near-duplicate/baseline leakage, and generates distribution charts and `4_Build/reports/confounder_audit.json`.

### 2. Train Models & Run Learning Curves (Validation-Only Selection)

```bash
.venv/bin/python -m application.cli train --seed 42
.venv/bin/python -m application.cli learning-curve --seed 42
```

Trains traditional AST/Roslyn models (`baseline_lr`, `baseline_svm`, `ast_rf`, `ast_et`, `ast_hgb`, `hybrid_lr`, `hybrid_ensemble`), frozen UniXcoder/CodeBERT embedding models (`emb_unixcoder_{lr,mlp}`, `emb_codebert_{lr,mlp}`), and embedding+AST hybrids (`emb_ast_hybrid_{lr,hgb,mlp}`, `emb_hybrid_ensemble`), selects validation-optimal thresholds, and writes the validation winner to `4_Build/models/best_model/`.

### 3. Evaluate on Held-Out Test Split & Inspect Results

```bash
.venv/bin/python -m application.cli evaluate --device auto
.venv/bin/python -m application.cli advanced-error-analysis --split val --models hybrid_ensemble ast_rf ast_hgb emb_hybrid_ensemble
.venv/bin/python -m application.cli list-models
```

### 4. Local Inference & Roslyn Project Inspection

```bash
.venv/bin/python -m application.cli predict --code "public int Len(string s) { return s.Length; }"
.venv/bin/python -m application.cli predict --file path/to/Sample.cs
.venv/bin/python -m application.cli predict --file 1_Source/tests/fixtures/sample_csharp_project/ServiceApp/OrderService.cs --project 1_Source/tests/fixtures/sample_csharp_project/DemoApp.sln
.venv/bin/python -m application.cli analyze-project --project 1_Source/tests/fixtures/sample_csharp_project/DemoApp.sln
```

### 5. Launch Local Streamlit GUI

**macOS / Linux:**

```bash
./run_app.sh
```

**Windows (PowerShell):**

```powershell
.\run_app.ps1
```

### 6. Run Complete Automated Test Suite

```bash
.venv/bin/pytest 1_Source/tests -v
```

---

## Project Structure

```text
CISE_Project2_v2/
├── 1_Source/
│   ├── application/          # CLI, Streamlit GUI (app.py, views/, components/, ui_state.py), inference.py, config.py
│   ├── dataset/              # collectors/, preprocessors/ (AST, enhanced AST, .NET 9 Roslyn + pair extractor), validators/, canonical_builder.py
│   ├── models/               # baseline.py, improved_models.py, embedding_extractor.py, embedding_models.py, learning_curve.py, trainer.py, evaluator.py, cv_evaluator.py, error_analyzer.py
│   ├── utilities/            # logging, I/O, seeds & device selection
│   └── tests/                # 65 unit, expansion, GUI & integration tests + C# .sln/.csproj fixture
├── 2_Dataset/                # raw/, processed/, splits/ (canonical), manual_review/, benchmarks/ (baseline_test_280), demo_samples.json, dataset_metadata.json
├── 3_Temporal/               # logs/, commitpack_shards/, github_file_cache/, temporary/ (embedding_cache, roslyn cache)
├── 4_Build/                  # models/ (15 canonical models + best_model/ + model_registry.json), experiments/, predictions/, reports/
├── 5_Documentation/          # dataset, model, evaluation, GUI & project-aware Roslyn documentation
├── .venv/
├── run_app.ps1
├── run_app.sh
├── requirements.txt
├── README.md
└── VERSION_SUMMARY.md
```

---

## Limitations

- **Generalization Below 80% Target**: Scaling from `1,870` (`578` repos) to `12,944` verified samples (`2,578` repos) stabilized cross-split estimates and eliminated overfitting variance (`val 0.6389` vs `test 0.6309` vs `5-fold CV 0.6249`), but frozen `hybrid_ensemble` reached `63.09%` held-out test accuracy (`76.60%` Clean recall, `49.59%` Bugged recall). Learning curves (`10% -> 100%`) show steady ROC-AUC gains (`0.6284 -> 0.6785` on `ast_hgb`) alongside a structural accuracy plateau (`~63%`), because single-snippet representations (including mean-pooled frozen CodeBERT/UniXcoder embeddings) dilute 1–4 line bug fixes inside surrounding Clean boilerplate and lack full multi-file NuGet/`.sln` compilation context.
- **Unauthenticated GitHub Rate Limits**: Without `GITHUB_TOKEN`, GitHub API collection is capped at `60` core requests/hour; bulk expansion primarily relied on verified `bigcode/commitpack` C# shards plus `InferredBugs`, `CrossVul`, and `GitHub`.
- **Statistical Output Only**: Predictions and probabilities are statistical estimates, not a formal verifier or fault localizer.
- **Platform Verification**: Full execution (`65/65` pytest tests, CLI, `.NET 9` Roslyn Release build, and headless `./run_app.sh`) was verified on macOS (`Python 3.13.16`). `run_app.ps1` was not executed live on a Windows host in this environment.

---

## Further Documentation

- [Project Current State Summary](VERSION_SUMMARY.md)
- [Dataset Documentation](5_Documentation/dataset_documentation.md)
- [Model Documentation](5_Documentation/model_documentation.md)
- [Evaluation Documentation](5_Documentation/evaluation_documentation.md)
- [GUI Documentation](5_Documentation/gui_documentation.md)
- [Project-Aware Roslyn Analysis Methodology](5_Documentation/project_aware_analysis_methodology.md)
