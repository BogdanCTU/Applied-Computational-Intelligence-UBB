# C# Source Code Bug Detection Classifier

A locally executable Machine Learning system for **Computational Intelligence in Software Engineering**. It classifies C# source code snippets (both individual methods and complete classes) into **`Clean (0)`** or **`Bugged (1)`**.

---

## Project Purpose and Honest Status

Given a C# method or complete class, the classifier predicts whether it likely contains a software bug (`Bugged`) or not (`Clean`).

- **Course Target**: At least **`80.00%` accuracy** on an independent, repository-family-disjoint test set (with a secondary goal of **`>= 70%` recall** for both classes).
- **Was the 80% Target Achieved?**: **No.** Both evaluations are reported honestly below:

| Evaluation Run | Canonical Dataset | Best Val Model (Frozen Default) | Val Acc | Held-Out Test Acc | Clean / Bugged Rec | Test ROC-AUC |
|---|---|---|---:|---:|---|---:|
| **Rebuilt Workspace (2026-12-26)** | `13,042` samples (`2,477` repos; `commitpack` + `inferredbugs`) | `hybrid_ensemble` | `63.83%` | **`61.98%`** (`n=1,954`) | `72.47%` / `51.48%` | `0.6759` |
| **New Localized Experiment (2026-12-26)** | Same rebuilt splits (`13,042` samples) | `localized_block_mil` *(ranked #2 on val, #1 on test)* | `63.78%` | **`62.64%`** (`n=1,954`) | `76.87%` / `48.41%` | `0.6756` |
| **Dec 10 Preserved Reference** | `12,944` samples (`2,578` repos; incl. `crossvul=56`, `github=4`) | `hybrid_ensemble` *(15 models incl. CodeBERT/UniXcoder)* | `63.89%` | **`63.09%`** (`n=1,940`) | `76.60%` / `49.59%` | `0.6668` |

*(The Dec 10 reference reports are preserved untouched at `4_Build/reports/dec10_reference_evaluation_report.{json,md}` and `4_Build/reports/dec10_reference_dataset_metadata.json`. The Dec 10 and Dec 26 runs use **different datasets and test splits** and are **not** directly comparable experiments. On the rebuilt split, `hybrid_ensemble` and `localized_block_mil` have overlapping 95% CIs, so no statistical significance is claimed.)*

---

## Main Features

- **Offline local inference**: Works on both single C# methods and complete classes with zero external API calls.
- **Two code analyzers**: Combines fast `tree-sitter-c-sharp` AST parsing with optional `.NET 9` Roslyn semantic analysis (`RoslynAnalyzer`).
- **Project-aware mode**: Accepts optional `.csproj` or `.sln` files (`--project`) to resolve cross-file types, callers, callees, and `IDisposable` ownership.
- **Localized block-level MIL experiment**: Splits methods and classes into AST control blocks and statement windows to reduce dilution in complex code (`115×` smaller and `3.7×` faster to train than `hybrid_ensemble`).
- **Leakage-free validation**: Groups splits by repository family, removes exact/whitespace/normalized/near-duplicate matches, and passes all 5 confounder checks.
- **Interactive Streamlit GUI & CLI**: Includes classification, training, evaluation, dataset inspection, and model registry views.
- **Real-world GitHub demo**: Includes an independently verified, unseen `FluentValidation/FluentValidation` bug-fix pair (`2_Dataset/real_world_demo/`).

---

## Technology Stack

- **Python**: `3.13.16` (inside project-local `.venv`)
- **ML & Data**: `scikit-learn==1.9.1`, `pandas==3.1.2`, `numpy==2.5.5`, `pyarrow==26.0.1`, `joblib==1.6.0`
- **Deep Learning (embedding experiments)**: `torch==2.15.0`, `transformers==5.27.0`, `accelerate==1.16.0`, `datasets==5.2.0`, `huggingface-hub==2.6.0`
- **C# Parsing & Semantic Analysis**: `tree-sitter==0.27.0`, `tree-sitter-c-sharp==0.24.0`, `.NET 9` Roslyn (`Microsoft.CodeAnalysis.CSharp 4.14.0`)
- **UI & Charts**: `streamlit==1.68.0`, `matplotlib==3.11.2`, `seaborn==0.13.2`, `requests==2.34.2`, `tqdm==4.70.1`
- **Testing**: `pytest==9.2.0`

---

## Installation (Python 3.13 + .NET 9)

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

## Launching the Application

**macOS / Linux:**

```bash
./run_app.sh
```

**Windows (PowerShell):**

```powershell
.\run_app.ps1
```

Opens locally at `http://127.0.0.1:8501`. *(Use `--port 8502` or `-Port 8502` to change the port, and `--headless` / `-Headless` to disable auto-opening the browser.)*

---

## How to Use the CLI & Make Predictions

*(On Windows, replace `.venv/bin/python` with `.venv\Scripts\python.exe`.)*

### Quick Predictions

```bash
# 1. Classify an inline C# method
.venv/bin/python -m application.cli predict --code "public int Len(string s) { return s.Length; }"

# 2. Classify an inline C# class
.venv/bin/python -m application.cli predict --code "public class SafeBox { public int Len(string s) { return s == null ? 0 : s.Length; } }"

# 3. Classify a real-world unseen GitHub bug-fix pair (FluentValidation #2361)
.venv/bin/python -m application.cli predict --file 2_Dataset/real_world_demo/sample_bugged.cs
.venv/bin/python -m application.cli predict --file 2_Dataset/real_world_demo/sample_fixed.cs

# 4. Run the lightweight localized block-level MIL model on the same demo
.venv/bin/python -m application.cli predict --file 2_Dataset/real_world_demo/sample_bugged.cs --model-dir 4_Build/models/localized_block_mil

# 5. Project-aware prediction using the included .sln fixture
.venv/bin/python -m application.cli predict \
  --file 1_Source/tests/fixtures/sample_csharp_project/ServiceApp/OrderService.cs \
  --project 1_Source/tests/fixtures/sample_csharp_project/DemoApp.sln

# 6. Inspect a .sln or .csproj with Roslyn directly
.venv/bin/python -m application.cli analyze-project \
  --project 1_Source/tests/fixtures/sample_csharp_project/DemoApp.sln
```

### Full Pipeline Commands

```bash
.venv/bin/python -m application.cli collect --sources inferredbugs commitpack
.venv/bin/python -m application.cli build-dataset --sources inferredbugs commitpack --seed 42
.venv/bin/python -m application.cli confounder-audit
.venv/bin/python -m application.cli train --models baseline_lr baseline_svm ast_rf ast_et ast_hgb hybrid_lr hybrid_ensemble localized_block_mil --feature-profile combined_context --seed 42
.venv/bin/python -m application.cli evaluate --device auto
.venv/bin/python -m application.cli list-models
```

### Automated Tests

```bash
.venv/bin/pytest 1_Source/tests -m "not integration" -v
.venv/bin/pytest 1_Source/tests/test_integration.py -v
```

---

## Where Everything Is Stored

| Directory | Contents |
|---|---|
| `1_Source/` | Application (`application/`), data pipeline (`dataset/`), models (`models/`), helpers (`utilities/`), and tests (`tests/`). |
| `2_Dataset/` | Raw/processed/split canonical data (`splits/{train,val,test}`), metadata (`dataset_metadata.json`), 7 GUI demo snippets (`demo_samples.json`), and the real-world GitHub demo (`real_world_demo/`). |
| `3_Temporal/` | Runtime logs and feature caches (regenerated locally; kept out of source code). |
| `4_Build/` | Trained models (`models/`, `best_model/`, `model_registry.json`), experiment logs (`experiments/`), predictions (`predictions/`), and evaluation reports/charts (`reports/`). |
| `5_Documentation/` | Architecture, dataset, model, evaluation, GUI, project-aware Roslyn, and presentation docs. |
| `6_AgentSessions/` | Development session notes. |

---

## Documentation Guide

- [Presentation Deck (12-Slide PowerPoint)](5_Documentation/presentation/CISE_CSharp_Bug_Detection_Presentation.pptx)
- [Presentation Guide (for the Professor)](5_Documentation/presentation_guide.md)
- [Architecture Documentation](5_Documentation/architecture_documentation.md)
- [Dataset Documentation](5_Documentation/dataset_documentation.md)
- [Model Documentation](5_Documentation/model_documentation.md)
- [Evaluation Documentation](5_Documentation/evaluation_documentation.md)
- [GUI Documentation](5_Documentation/gui_documentation.md)
- [Project-Aware Roslyn Analysis Methodology](5_Documentation/project_aware_analysis_methodology.md)
- [Real-World GitHub Demo (`FluentValidation/FluentValidation`)](2_Dataset/real_world_demo/README.md)
- [Current Project Summary](VERSION_SUMMARY.md)
