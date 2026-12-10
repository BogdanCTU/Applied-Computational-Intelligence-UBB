# C# Source Code Bug Detection Classifier

A locally executable Machine Learning system for **Computational Intelligence in Software Engineering**. It classifies C# source code snippets (both individual methods and complete classes) into `Clean` (`0`) or `Bugged` (`1`) at inference time.

---

## Problem Definition and Current Result

Given a C# method or complete class supplied at runtime, predict whether the snippet contains a demonstrable software bug (`Bugged`) or not (`Clean`).

- **Primary Objective**: Achieve **Classification Accuracy >= `0.80` (`80.00%`)** on an independent, repository-disjoint held-out test dataset, with a secondary safeguard targeting **>= `70%` recall for both `Clean` and `Bugged`**.
- **Measured Canonical Result**:
  - **80% Held-Out Target Achieved?**: **No.**
  - **5-Fold Repository-Grouped CV (`train = 1,310`, `435` repos)**: `ast_rf` reached `0.6855` OOF accuracy (`0.7334` ROC-AUC); `ast_et` reached `0.6832` (`0.7231` ROC-AUC); `hybrid_ensemble` reached `0.6817` (`0.7297` ROC-AUC, `fold_mean = 0.6718 ± 0.0072`).
  - **Validation Selection (`val = 280`, `70` repos)**: `hybrid_ensemble` (`combined_context` profile) ranked highest with **`72.14%` accuracy** (`0.7214` balanced accuracy, `0.7618` ROC-AUC, `0.7832` PR-AUC, `80.39%` Bugged precision, frozen threshold `0.5300`).
  - **Held-Out Test Evaluation (`test = 280`, `73` unseen repos, single pass)**: Frozen `hybrid_ensemble` achieved **`65.00%` accuracy** (95% Wilson CI `[0.5924, 0.7035]`, repo-clustered bootstrap 95% CI `[0.5943, 0.6976]`), `65.00%` balanced accuracy, `79.29%` Clean recall, `50.71%` Bugged recall, `0.6427` Macro F1, `0.7114` ROC-AUC, and `0.7535` PR-AUC. *(Among candidate models evaluated on `test`, `ast_et` scored `68.57%` accuracy at frozen threshold `0.5498` with `0.7007` ROC-AUC, reported transparently without retroactive test-based re-selection.)*

---

## Simplified Canonical Structure

The previous `v1_original`, `v2_audited`, and `v3_expanded` multi-version CLI/GUI workflow has been simplified for normal operation:

- **One Canonical Quality-Audited Dataset (`2_Dataset/splits/{train,val,test}`)**: `1,870` balanced samples (`935` Clean, `935` Bugged; `1,502` Methods, `368` Classes) across `578` C# repositories, combining strictly net-positive diff-verified real bug/fix pairs (`inferredbugs`, `commitpack`, `crossvul`, `github`) with 50% 5-feature-matched hard clean siblings inside `InferredBugs` (`confounder_audit.json` passed).
- **One Default Model Workflow**: `baseline_lr`, `baseline_svm` (repo-grouped calibration), `ast_rf`, `ast_et`, `ast_hgb`, `hybrid_lr`, and `hybrid_ensemble` under `combined_context` features, selecting and freezing `4_Build/models/best_model/` (`hybrid_ensemble`) strictly on validation accuracy.
- **Preserved Historical Research Archive**: Earlier datasets (`v1_original`, `v2_audited`, `v3_expanded`), Phase 1–5 models, experiment JSONs, reports, and predictions remain intact under `2_Dataset/archive/` and `4_Build/archive/`.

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

Builds `2_Dataset/splits/{train,val,test}`, writes `2_Dataset/dataset_metadata.json`, enforces zero repository/tail/duplicate leakage (`repository_disjoint=True`, `cross_split_near_dups=0`), and saves distribution plots under `4_Build/reports/`.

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
│   └── tests/                # 60 unit, GUI & integration tests + C# .sln/.csproj fixture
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

- **Generalization Below 80% Target**: On unseen C# repositories, validation winner `hybrid_ensemble` achieved `65.00%` held-out test accuracy (`79.29%` Clean recall, `50.71%` Bugged recall; `ast_et` reached `68.57%` test accuracy). Paired clean/bugged snippets still share most structural context around 1–8 line edits, and isolated snippet datasets lack full compilable `.sln` NuGet dependencies.
- **Statistical Output Only**: Predictions and probabilities are statistical estimates, not a static-analysis line locator or proof of code correctness.
- **Platform Verification**: Full execution (`60/60` pytest tests, CLI, `.NET 9` Roslyn Release build, and headless `./run_app.sh`) was verified on macOS (`Python 3.13.16`). `run_app.ps1` was not executed live on a Windows host in this environment.

---

## Further Documentation

- [Version Summary](VERSION_SUMMARY.md)
- [Dataset Documentation](5_Documentation/dataset_documentation.md)
- [Model Documentation](5_Documentation/model_documentation.md)
- [Evaluation Documentation](5_Documentation/evaluation_documentation.md)
- [GUI Documentation](5_Documentation/gui_documentation.md)
