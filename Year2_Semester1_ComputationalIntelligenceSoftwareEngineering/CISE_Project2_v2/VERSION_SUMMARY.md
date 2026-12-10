# VERSION_SUMMARY.md

## 1. Project Purpose
Locally executable supervised binary classifier for C# source code (`Clean` = `0`, `Bugged` = `1`) supporting both individual C# methods and complete C# classes, built for **Computational Intelligence in Software Engineering**. The current milestone targets **Accuracy >= `0.80` (`80.00%`)** on an independent, repository-disjoint test split while simplifying everyday operation to one canonical dataset and one clear default workflow.

## 2. Current Implementation Status
**Canonical Accuracy-Focused Simplification & Single-Pass Evaluation Complete.**
- **Workflow Simplification**: Removed user-facing `v1_original` / `v2_audited` / `v3_expanded` dataset and model version selection from standard CLI commands and all Streamlit GUI views (`Classify`, `Training`, `Evaluation`, `Dataset Inspection`, `Models`).
- **Historical Archive Preserved**: Previous datasets (`2_Dataset/archive/{v1_original,v2_audited,v3_expanded}`) and prior artifacts (`4_Build/archive/{models,experiments,reports,predictions}`) remain intact for research reproducibility.
- **Canonical Dataset (`2_Dataset/splits/`, `seed=42`)**: Built via `1_Source/dataset/canonical_builder.py` (`1,870` samples: `935` Clean, `935` Bugged across `578` C# repositories; `1,502` Methods, `368` Classes; `train=1,310`, `val=280`, `test=280`). Enforces net-positive defensive fix verification for `CommitPack` plus strict pair verification across `inferredbugs=1,036`, `commitpack=766`, `crossvul=64`, and `github=4`, with 50% 5-feature-matched `InferredBugs` hard clean siblings per split (`182` train, `34` val, `37` test). Passes confounder audits (`ConfLen`: `LR=0.4786`, `HGB=0.5179`; `ConfCtxMeta`: `LR=0.4964`, `HGB=0.5000`; `Pure AST HGB = 0.6643`) and strict zero-leakage verification (`repository_disjoint=True`, `cross_split_near_dups=0`).
- **Accuracy-Focused Modeling & Fixes**:
  - Expanded `_DISPOSABLE_TYPE_RE` and added `13` variable-scoped C# AST/dataflow/async features (`105` total AST features in `enhanced_ast_features.py`, `152` dense structural+Roslyn+context features under `combined_context`).
  - Fixed `CalibratedClassifierCV` fold inversion in `baseline.py` (`baseline_svm`) via repository-grouped `StratifiedGroupKFold`, centered `hybrid_ensemble` weight grid around balanced `ast_et`/`ast_rf`/`ast_hgb`/`hybrid_lr`, and passed `train_repos` consistently from `trainer.py`.
  - Validation selected **`hybrid_ensemble`** (`combined_context`, `th=0.5300`, weights `{hybrid_lr: 0.15, ast_hgb: 0.20, ast_rf: 0.30, ast_et: 0.35}`) as default `4_Build/models/best_model/`.

## 3. Technology Stack
- **Python**: `3.13.16` in project-local `.venv`
- **ML / DL**: `torch==2.15.0`, `transformers==5.27.0`, `accelerate==1.16.0`, `scikit-learn==1.9.1`, `joblib==1.6.0`
- **Data & Parsing**: `datasets==5.2.0`, `pandas==3.1.2`, `numpy==2.5.5`, `pyarrow==26.0.1`, `tree-sitter==0.27.0`, `tree-sitter-c-sharp==0.24.0`, `.NET 9.0` + `Microsoft.CodeAnalysis.CSharp 4.14.0`
- **UI & Reporting**: `streamlit==1.68.0`, `matplotlib==3.11.2`, `seaborn==0.13.2`, `requests==2.34.2`
- **Testing**: `pytest==9.2.0`

## 4. Measured Performance Summary

| Stage / Split | Model | Accuracy | Bal Acc | Clean Rec | Bugged Rec | Macro F1 | ROC-AUC | PR-AUC |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **5-Fold Repo CV (`train = 1,310`, OOF)** | `ast_rf` | `0.6855` | `0.6855` | — | — | — | `0.7334` | `0.7467` |
| **5-Fold Repo CV (`train = 1,310`, OOF)** | `ast_et` | `0.6832` | `0.6832` | — | — | — | `0.7231` | `0.7305` |
| **5-Fold Repo CV (`train = 1,310`, OOF)** | `hybrid_ensemble` | `0.6817` | `0.6817` | — | — | — | `0.7297` | `0.7373` |
| **Canonical Validation Winner (`val = 280`, `th=0.5300`)** | `hybrid_ensemble` | `0.7214` | `0.7214` | `0.8571` | `0.5857` | `0.7162` | `0.7618` | `0.7832` |
| **Canonical Held-Out Test (`test = 280`, frozen `th=0.5300`)** | **`hybrid_ensemble` (Best)** | **`0.6500`** | **`0.6500`** | **`0.7929`** | **`0.5071`** | **`0.6427`** | **`0.7114`** | **`0.7535`** |
| **Canonical Held-Out Test (`test = 280`, frozen `th=0.5498`)** | `ast_et` | `0.6857` | `0.6857` | `0.9286` | `0.4429` | `0.6660` | `0.7007` | `0.7412` |
| **Canonical Held-Out Test (`test = 280`, frozen `th=0.4833`)** | `baseline_lr` | `0.6714` | `0.6714` | `0.7286` | `0.6143` | `0.6704` | `0.7090` | `0.7193` |

- **80% Accuracy Objective**: **Not achieved** (`hybrid_ensemble` held-out test accuracy `65.00%`, 95% Wilson CI `[0.5924, 0.7035]`, repo-cluster 95% CI `[0.5943, 0.6976]`). Class recall safeguard (`>= 70%` each) also not met simultaneously (`Clean 79.29%`, `Bugged 50.71%`).
- **Demo Verification**: `7/7` curated samples in `2_Dataset/demo_samples.json` matched expected labels cleanly.

## 5. Verification Status
- Complete automated pytest suite: **`60 passed, 0 failed`** in `65.08s` (`1_Source/tests`, 1 seaborn deprecation warning in `test_audit_and_errors.py`).
- `.NET 9` `RoslynAnalyzer.csproj` Release build (`0` warnings, `0` errors), CLI inference (`list-models`, `predict` snippet, `--file --project`, `analyze-project`), and headless Streamlit launch (`./run_app.sh --port 8522 --headless` -> `/_stcore/health` `ok`) verified on macOS. Live Windows execution of `run_app.ps1` remains untested on a Windows host.
