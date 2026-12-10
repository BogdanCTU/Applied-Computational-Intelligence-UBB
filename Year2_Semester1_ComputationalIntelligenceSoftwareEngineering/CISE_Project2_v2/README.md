# C# Source Code Bug Detection Classifier

A locally executable Machine Learning system for **Computational Intelligence in Software Engineering**. It classifies C# source code snippets (both individual methods and complete classes) into `Clean` (`0`) or `Bugged` (`1`) at inference time.

---

## Problem Definition and Current Result

Given a C# method or complete class supplied at runtime, predict whether the snippet contains a demonstrable software bug (`Bugged`) or not (`Clean`).

- **Primary Objective**: Achieve **Classification Accuracy >= `0.80` (`80.00%`)** on an independent, repository-disjoint held-out test dataset, with a secondary safeguard targeting **>= `70%` recall for both `Clean` and `Bugged`**.
- **Measured Canonical Result**:
  - **80% Held-Out Target Achieved?**: **No.**
  - **5-Fold Repository-Grouped CV (`train = 1,572`, `502` repos)**: `hybrid_ensemble` achieved `0.6584` OOF accuracy (`0.6951` ROC-AUC); `ast_et` achieved `0.6527` OOF accuracy (`0.6854` ROC-AUC).
  - **Validation Selection (`val = 340`, `102` repos)**: `ast_et` (`combined_context` profile) ranked highest with **`69.41%` accuracy** (`0.6941` balanced accuracy, `0.7386` ROC-AUC, `0.7524` PR-AUC, frozen threshold `0.5196`).
  - **Held-Out Test Evaluation (`test = 338`, `109` unseen repos, single pass)**: Frozen `ast_et` achieved **`64.79%` accuracy** (95% Wilson CI `[0.5956, 0.6969]`, repo-clustered bootstrap 95% CI `[0.5928, 0.7007]`), `64.79%` balanced accuracy, `82.25%` Clean recall, `47.34%` Bugged recall, `0.6369` Macro F1, `0.6735` ROC-AUC, and `0.7143` PR-AUC. (Among evaluated candidate models, `hybrid_lr` reached `65.98%` held-out accuracy at frozen threshold `0.5100`, not retroactively promoted because selection uses validation only.)

---

## Simplified Canonical Structure

The previous `v1_original`, `v2_audited`, and `v3_expanded` multi-version CLI/GUI workflow has been simplified for everyday use:

- **One Canonical Quality-Audited Dataset (`2_Dataset/splits/{train,val,test}`)**: `2,250` balanced samples (`1,125` Clean, `1,125` Bugged; `1,846` Methods, `404` Classes) across `713` C# repositories, combining strictly diff-verified real bug/fix pairs (`commitpack`, `inferredbugs`, `crossvul`, `github`) with 50% feature-matched hard clean siblings inside `InferredBugs` (`confounder_audit.json` passed).
- **One Default Model Workflow**: `hybrid_ensemble` / `ast_rf` / `ast_et` / `ast_hgb` / `hybrid_lr` trained with `combined_context` features (`baseline_lr` and `baseline_svm` included for baseline comparison), selecting and freezing `4_Build/models/best_model/` (`ast_et`) solely on validation accuracy.
- **Preserved Historical Research Archive**: Earlier datasets (`v1_original`, `v2_audited`, `v3_expanded`), Phase 1–5 models, experiment JSONs, reports, and predictions are preserved intact under `2_Dataset/archive/` and `4_Build/archive/`.

---

## Technologies

- **Python**: `3.13.16` (inside project-local `.venv`)
- **Deep Learning / Transformers**: `torch==2.15.0`, `transformers==5.27.0`, `accelerate==1.16.0`
- **Datasets & Data Analysis**: `datasets==5.2.0`, `pandas==3.1.2`, `numpy==2.5.5`, `pyarrow==26.0.1`
- **Traditional ML & Metrics**: `scikit-learn==1.9.1`, `joblib==1.6.0`
- **C# Parsing & Semantic Analysis**: `tree-sitter==0.27.0`, `tree-sitter-c-sharp==0.24.0`, `.NET 9` Roslyn analyzer (`Microsoft.CodeAnalysis.CSharp 4.14.0`, automatic fallback when `.NET` is unavailable)
- **Visualization & UI**: `streamlit==1.68.0`, `matplotlib==3.11.2`, `seaborn==0.13.2`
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

---

## Standard CLI Workflows

*(Replace `.venv/bin/python` with `.venv\Scripts\python.exe` on Windows PowerShell.)*

### 1. Build the Canonical Dataset

```bash
.venv/bin/python -m application.cli build-dataset --seed 42
```

This builds `2_Dataset/splits/{train,val,test}`, writes `2_Dataset/dataset_metadata.json`, runs strict zero-leakage and repo-tail verification (`repository_disjoint=True`, `cross_split_near_dups=0`), and saves distribution charts under `4_Build/reports/`.

*(Raw source collection remains available via `.venv/bin/python -m application.cli collect`.)*

### 2. Train Models (Validation-Only Selection)

```bash
.venv/bin/python -m application.cli train --seed 42
```

Trains `baseline_lr`, `baseline_svm`, `ast_rf`, `ast_et`, `ast_hgb`, `hybrid_lr`, and `hybrid_ensemble` under `combined_context`, selects thresholds maximizing validation accuracy, and copies the validation winner to `4_Build/models/best_model/`.

### 3. Evaluate on Held-Out Test Split & Run Analysis

```bash
.venv/bin/python -m application.cli evaluate --device auto
.venv/bin/python -m application.cli advanced-error-analysis --split test --predictions-dir 4_Build/predictions
.venv/bin/python -m application.cli cv-experiments --seed 42 --no-save-artifacts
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
│   ├── dataset/              # collectors/, preprocessors/ (AST, enhanced AST, .NET 9 Roslyn), validators/, canonical_builder.py
│   ├── models/               # baseline.py, improved_models.py, codebert_classifier.py, trainer.py, evaluator.py, cv_evaluator.py, error_analyzer.py
│   ├── utilities/            # logging, I/O, seeds & device selection
│   └── tests/                # 57 unit, GUI & integration tests + C# .sln/.csproj fixture
├── 2_Dataset/                # raw/, processed/, splits/ (canonical), archive/{v1_original,v2_audited,v3_expanded}, demo_samples.json, dataset_metadata.json
├── 3_Temporal/               # logs/, temporary/
├── 4_Build/                  # models/ (7 canonical models + best_model/ + model_registry.json), experiments/, predictions/, reports/, archive/
├── 5_Documentation/          # dataset, model, evaluation, GUI & historical research documentation
├── .venv/
├── run_app.ps1
├── run_app.sh
├── requirements.txt
├── README.md
└── VERSION_SUMMARY.md
```

---

## Limitations

- **Generalization Below 80% Target**: On unseen C# repositories, the validation-selected `ast_et` model achieved `64.79%` held-out test accuracy (`47.34%` Bugged recall, `82.25%` Clean recall). Strictly paired clean/bugged snippets often differ by only 1–8 lines inside shared method boilerplate, and isolated snippet datasets lack full compilable `.sln` NuGet dependencies.
- **Statistical Output Only**: Predictions and probabilities are statistical estimates, not a static-analysis line locator or proof of code correctness.
- **Platform Verification**: Full runtime execution (`pytest`, CLI, `.NET 9` Roslyn, and headless `./run_app.sh`) was verified on macOS (`Python 3.13.16`). `run_app.ps1` follows standard PowerShell conventions but was not executed on a Windows host in this environment.

---

## Further Documentation

- [Version Summary](VERSION_SUMMARY.md)
- [Dataset Documentation](5_Documentation/dataset_documentation.md)
- [Model Documentation](5_Documentation/model_documentation.md)
- [Evaluation Documentation](5_Documentation/evaluation_documentation.md)
- [GUI Documentation](5_Documentation/gui_documentation.md)
