# VERSION_SUMMARY.md

## 1. Project Purpose
Locally executable supervised binary classifier for C# source code (`Clean` = `0`, `Bugged` = `1`) supporting both individual C# methods and complete C# classes, built for **Computational Intelligence in Software Engineering**. The current milestone targets **Accuracy >= `0.80` (`80.00%`)** on an independent, repository-disjoint test split while simplifying everyday operation to one canonical dataset and one clear default workflow.

## 2. Current Implementation Status
**Canonical Accuracy-Focused Simplification & Single-Pass Evaluation Complete.**
- **Workflow Simplification**: Removed user-facing `v1_original` / `v2_audited` / `v3_expanded` dataset and model version selection from standard CLI commands and all Streamlit GUI views (`Classify`, `Training`, `Evaluation`, `Dataset Inspection`, `Models`).
- **Historical Archive Preserved**: Previous datasets (`2_Dataset/archive/{v1_original,v2_audited,v3_expanded}`) and prior artifacts (`4_Build/archive/{models,experiments,reports,predictions}`) remain intact for research reproducibility.
- **Canonical Dataset (`2_Dataset/splits/`, `seed=42`)**: Built via `1_Source/dataset/canonical_builder.py` (`2,250` samples: `1,125` Clean, `1,125` Bugged across `713` C# repositories; `1,846` Methods, `404` Classes; `train=1,572`, `val=340`, `test=338`). Combines strictly diff-verified real bug/fix pairs (`commitpack=1,146`, `inferredbugs=1,036`, `crossvul=64`, `github=4`) with 50% 5-feature-matched `InferredBugs` hard clean siblings per split (`170` train, `46` val, `44` test). Passes confounder audits (`length/complexity` `LR=0.5382`, `HGB=0.5206`; `context/metadata` `LR=0.4912`, `HGB=0.4618`) and strict zero-leakage verification including case-normalized repo names and shared repository tails (`repository_disjoint=True`, `cross_split_near_dups=0`).
- **Accuracy-Focused Modeling & Selection**:
  - Expanded `_DISPOSABLE_TYPE_RE` and `await using` handling in `ast_features.py`, added 6 normalized density/ratio features in `enhanced_ast_features.py`, added `ast_et` (`ExtraTreesClassifier`) alongside inner repo-grouped CV tuning for `ast_hgb`/`hybrid_lr`/`hybrid_ensemble` in `improved_models.py`, and fixed label-ordered calibration skew in `baseline.py`.
  - Updated `evaluator.py` and `trainer.py` to optimize validation accuracy (`>= 0.80` target, `>= 0.70` class recall secondary safeguard, anti-triviality both-class guards) with Wilson 95% CIs and 2,000-replicate repository-clustered bootstrap CIs.
  - Validation selected **`ast_et`** (`combined_context`, `th=0.5196`) as default `4_Build/models/best_model/`.

## 3. Technology Stack
- **Python**: `3.13.16` in project-local `.venv`
- **ML / DL**: `torch==2.15.0`, `transformers==5.27.0`, `accelerate==1.16.0`, `scikit-learn==1.9.1`, `joblib==1.6.0`
- **Data & Parsing**: `datasets==5.2.0`, `pandas==3.1.2`, `numpy==2.5.5`, `pyarrow==26.0.1`, `tree-sitter==0.27.0`, `tree-sitter-c-sharp==0.24.0`, `.NET 9.0` + `Microsoft.CodeAnalysis.CSharp 4.14.0`
- **UI & Reporting**: `streamlit==1.68.0`, `matplotlib==3.11.2`, `seaborn==0.13.2`, `requests==2.34.2`
- **Testing**: `pytest==9.2.0`

## 4. Measured Performance Summary

| Stage / Split | Model | Accuracy | Bal Acc | Clean Rec | Bugged Rec | Macro F1 | ROC-AUC | PR-AUC |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **5-Fold Repo-Grouped CV (`train = 1,572`, OOF)** | `hybrid_ensemble` | `0.6584` | `0.6584` | — | — | — | `0.6951` | `0.7128` |
| **5-Fold Repo-Grouped CV (`train = 1,572`, OOF)** | `ast_et` | `0.6527` | `0.6527` | — | — | — | `0.6854` | `0.7002` |
| **Canonical Validation Winner (`val = 340`, `th=0.5196`)** | `ast_et` | `0.6941` | `0.6941` | `0.8353` | `0.5529` | `0.6879` | `0.7386` | `0.7524` |
| **Canonical Held-Out Test (`test = 338`, frozen `th=0.5196`)** | **`ast_et` (Best)** | **`0.6479`** | **`0.6479`** | **`0.8225`** | **`0.4734`** | **`0.6369`** | **`0.6735`** | **`0.7143`** |
| **Canonical Held-Out Test (`test = 338`, frozen `th=0.5100`)** | `hybrid_lr` | `0.6598` | `0.6598` | `0.7574` | `0.5621` | `0.6565` | `0.6739` | `0.6692` |

- **80% Accuracy Objective**: **Not achieved** (`ast_et` held-out test accuracy `64.79%`, 95% Wilson CI `[0.5956, 0.6969]`, repo-cluster 95% CI `[0.5928, 0.7007]`). Class recall safeguard (`>= 70%` each) also not met simultaneously (`Clean 82.25%`, `Bugged 47.34%`).
- **Demo Verification**: `7/7` curated samples in `2_Dataset/demo_samples.json` classified cleanly matching expected labels.

## 5. Verification Status
- Complete automated pytest suite (`57` tests across unit, CLI, GUI, Roslyn project-context, and integration tests).
- `.NET 9` `RoslynAnalyzer.csproj` Release build (`0` warnings, `0` errors), CLI inference (`predict` snippet, `--file --project`, `analyze-project`, `list-models`), and headless Streamlit launch (`./run_app.sh --port 8522 --headless` -> `/_stcore/health` `ok`) verified on macOS. Live Windows execution of `run_app.ps1` remains untested on a Windows host.
