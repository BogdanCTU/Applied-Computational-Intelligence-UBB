# VERSION_SUMMARY.md — Current Project State

## 1. Project Purpose
Locally executable supervised binary classifier for C# source code (`Clean = 0`, `Bugged = 1`) supporting both individual C# methods and complete C# classes, built for **Computational Intelligence in Software Engineering**. Targets **Accuracy >= `0.80` (`80.00%`)** on an independent, repository-family-disjoint held-out test dataset and **>= `70%` recall for both `Clean` and `Bugged`**.

## 2. Current Canonical Dataset State
Built deterministically (`seed=42`) via `1_Source/dataset/canonical_builder.py` (`2_Dataset/dataset_metadata.json`):
- **Size & Class Balance**: **`12,944` verified samples** (`6,472` Clean, `6,472` Bugged; `50.0%` balance; `99.48%` tree-sitter syntax-valid rate).
- **Sample Types**: `9,648` Methods (`74.54%`) and `3,296` Classes (`25.46%`).
- **Sources**: `commitpack` (`11,998`), `inferredbugs` (`886`), `crossvul` (`56`), and `github` (`4`).
- **Repositories & Splits (`repository_family`-disjoint)**: **`2,578` unique repositories** across:
  - `train`: `9,060` samples (`4,530` Clean / `4,530` Bugged; `1,832` repos / `1,804` repo families; `6,752` Methods / `2,308` Classes).
  - `val`: `1,944` samples (`972` Clean / `972` Bugged; `336` repos / `330` repo families; `1,452` Methods / `492` Classes).
  - `test`: `1,940` samples (`970` Clean / `970` Bugged; `410` repos / `406` repo families; `1,444` Methods / `496` Classes).
- **Label Verification & Provenance**: Full provenance columns (`repository_url`, `repo_family`, `parent_commit_sha`, `fixed_commit_sha`, `entity_name`, `evidence_source`, `evidence_url`, `evidence_signals`, `extracted_at_utc`, `verification_status`). Roslyn-aligned symbol-key pair extraction filters out comment/whitespace-only edits, pure identifier renames, ambiguous duplicate symbols, and oversized rewrites; `label_verifier.py` enforces category-specific net-positive defect fixes (`12,863` high confidence, `81` medium confidence) and exports uncertain records to `2_Dataset/manual_review/uncertain_samples.csv`.
- **Leakage & Confounder Audits**: `verify_no_leakage()` confirmed `repository_disjoint = True`, `repository_family_disjoint = True`, `baseline_benchmark_isolated = True`, and `cross_split_near_dups = 0`. All 5 confounder checks in `4_Build/reports/confounder_audit.json` passed (`ConfLen` HGB `0.5103`, `ConfComplexity` HGB `0.5386`, `ConfSource` `0.5000`, `ConfSampleType` `0.5000`, `ConfCtxMeta` LR `0.5031`, `PureASTSanity` HGB `0.6199` / `0.6637` ROC-AUC).

## 3. Current Model Architecture
- **Active Default Frozen Model (`4_Build/models/best_model/`)**: **`hybrid_ensemble`** under `combined_context` features (`152` dense Tree-sitter AST + `.NET 9` Roslyn + context features + AST node n-grams + TF-IDF), selected strictly on validation accuracy (`threshold = 0.540361`, weights `{hybrid_lr: 0.35, ast_hgb: 0.20, ast_rf: 0.15, ast_et: 0.30}`).
- **Candidate Portfolio (`15` trained & evaluated models)**: Classical baselines (`baseline_lr`, `baseline_svm`), AST/Roslyn models (`ast_rf`, `ast_et`, `ast_hgb`, `hybrid_lr`, `hybrid_ensemble`), frozen `microsoft/unixcoder-base-nine` & `microsoft/codebert-base` classifiers (`emb_{unixcoder,codebert}_{lr,mlp}`), and combined embedding+AST models (`emb_ast_hybrid_{lr,hgb,mlp}`, `emb_hybrid_ensemble`).

## 4. Current Measured Performance
| Stage / Split | Model | Accuracy | Bal Acc | Clean Rec | Bugged Rec | Macro F1 | ROC-AUC | PR-AUC |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **5-Fold Repo-Family CV (`train = 9,060`)** | `hybrid_ensemble` (nested OOF) | `0.6249` (`0.6230 ± 0.0056` fold) | — | — | — | — | `0.6673` | `0.6838` |
| **5-Fold Repo-Family CV (`train = 9,060`)** | `ast_hgb` (OOF) | `0.6199` (`0.6160 ± 0.0027` fold) | — | — | — | — | `0.6557` | `0.6671` |
| **Validation Winner (`val = 1,944`, `th=0.540361`)** | `hybrid_ensemble` | **`0.6389`** | `0.6389` | `0.7654` | `0.5123` | `0.6330` | `0.6700` | `0.6925` |
| **Held-Out Test (`test = 1,940`, frozen `th=0.540361`)** | **`hybrid_ensemble` (Default)** | **`0.6309`** | **`0.6309`** | **`0.7660`** | **`0.4959`** | **`0.6241`** | **`0.6668`** | **`0.6841`** |
| **Held-Out Test (`test = 1,940`, frozen `th=0.566402`)** | `emb_hybrid_ensemble` | `0.6320` | `0.6320` | `0.8021` | `0.4619` | `0.6210` | `0.6686` | `0.6846` |
| **Held-Out Test (`test = 1,940`, frozen `th=0.557543`)** | `ast_rf` | `0.6273` | `0.6273` | `0.8196` | `0.4351` | `0.6130` | `0.6757` | `0.6946` |
| **Read-Only Legacy Benchmark (`280` samples, `73` repos)** | `hybrid_ensemble` | `0.6536` | `0.6536` | `0.8500` | `0.4571` | `0.6397` | `0.7041` | — |

- **Primary & Secondary Objectives**: **Not achieved.** Frozen `hybrid_ensemble` achieved `63.09%` held-out test accuracy (Wilson 95% CI `[0.6092, 0.6521]`, repo-clustered 95% bootstrap CI `[0.6127, 0.6489]`) with `76.60%` Clean recall and `49.59%` Bugged recall across `1,940` samples (`406` unseen repo families).
- **Demo Verification**: `7/7` samples in `2_Dataset/demo_samples.json` matched expected labels cleanly.

## 5. Installation, Execution & Test Status
- **Setup**: `python3.13 -m venv .venv`, `.venv/bin/pip install -r requirements.txt`, `.pth` pointing to `1_Source`, and `dotnet build 1_Source/dataset/preprocessors/roslyn_analyzer/RoslynAnalyzer.csproj -c Release --nologo` (`0` warnings, `0` errors).
- **Execution**: `.venv/bin/python -m application.cli {mine-github,build-dataset,confounder-audit,train,learning-curve,evaluate,list-models,predict,analyze-project}` and `./run_app.sh` (or `.\run_app.ps1` on Windows).
- **Tests Verified**: **`65 passed, 0 failed`** in `92.05s` via `.venv/bin/pytest 1_Source/tests -v`; headless `./run_app.sh --port 8523 --headless` returned `ok` on `/_stcore/health`.

## 6. Known Limitations & Pending Work
1. **Single-Snippet Localization Signal**: Mean-pooled token embeddings (`CodeBERT` `0.5593` test, `UniXcoder` `0.5521` test) and global AST counts saturate around `~63%` test accuracy (`ROC-AUC 0.667–0.676`) because 1–4 line bug fixes inside complex methods/classes are diluted by shared Clean context (`complexity >= 6` Bugged recall drops to `29–31%`).
2. **Compilation Context Gap**: Most mined historical snippets (`CommitPack`) lack compilable `.sln`/NuGet dependencies (`CS0246`), limiting semantic Roslyn signals at training time compared to project-aware inference (`predict --project`).
3. **Recommended Next Steps**: Expand authenticated GitHub mining (`GITHUB_TOKEN`) with linked issue/regression-test `.sln` builds and evaluate token-level / AST-diff contrastive or fine-tuned sequence models (`Longformer`/`UniXcoder` diff/line localization) rather than bag-of-snippet pooling.
