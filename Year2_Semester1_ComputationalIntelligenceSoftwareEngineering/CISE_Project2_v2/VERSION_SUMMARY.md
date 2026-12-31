# VERSION_SUMMARY.md — Current Project State

## 1. Project Purpose
Locally executable supervised binary classifier for C# source code (`Clean = 0`, `Bugged = 1`) supporting individual methods and complete classes, prepared for final academic presentation in **Computational Intelligence in Software Engineering**. Target: **Accuracy >= `80.00%`** on an independent, repository-family-disjoint test set (secondary safeguard: **`>= 70%` recall for both classes**).

## 2. Current Canonical Dataset State (Rebuilt 2026-12-26)
Built deterministically (`seed=42`) via `cli build-dataset --sources inferredbugs commitpack --seed 42` (`2_Dataset/dataset_metadata.json`):
- **Size & Balance**: **`13,042` verified samples** (`6,521` Clean, `6,521` Bugged; `50.0%` balance; `99.51%` syntax-valid rate).
- **Sample Types**: `9,708` Methods (`74.44%`), `3,334` Classes (`25.56%`).
- **Sources**: `commitpack` (`11,996`), `inferredbugs` (`1,046`). *(Note: `CrossVul` returned HTTP 503 twice from HuggingFace `datasets-server` during rebuild; Dec 10 reference preserved at `4_Build/reports/dec10_reference_dataset_metadata.json` has `12,944` samples incl. `crossvul=56`, `github=4`.)*
- **Splits (`repository_family`-disjoint, `2,477` unique repos / `2,436` repo families)**:
  - `train`: `9,128` (`4,564` / `4,564`; `1,710` repos / `1,679` families; `6,792` Methods / `2,336` Classes).
  - `val`: `1,960` (`980` / `980`; `352` repos / `349` families; `1,462` Methods / `498` Classes).
  - `test`: `1,954` (`977` / `977`; `415` repos / `408` families; `1,454` Methods / `500` Classes).
- **Leakage & Confounder Audits**: `leakage_checks_passed = True`, `repository_disjoint = True`, `repository_family_disjoint = True`, `cross_split_near_dups = 0`. All 5 confounder checks passed (`ConfLen` HGB `0.5332`, `ConfComplexity` HGB `0.5286`, `ConfSource` `0.5000`, `ConfSampleType` `0.5000`, `ConfCtxMeta` LR `0.5015`, `PureASTSanity` HGB `0.6194` / `0.6669` ROC-AUC).

## 3. Current Model Architecture
- **Active Default Frozen Model (`4_Build/models/best_model/`)**: **`hybrid_ensemble`** (`combined_context` profile: `105` Enhanced AST + `47` Roslyn/context features + AST n-grams + TF-IDF; `threshold = 0.509882`; weights `{hybrid_lr: 0.20, ast_hgb: 0.25, ast_rf: 0.25, ast_et: 0.30}`).
- **Trained Canonical Models (`8` Available on disk)**: `baseline_lr`, `baseline_svm`, `ast_rf`, `ast_et`, `ast_hgb`, `hybrid_lr`, `hybrid_ensemble`, and the new **`localized_block_mil`** (two-stage leak-free repo-grouped OOF MIL model in `1_Source/models/localized_block_model.py`).
- **Additional Implemented Architectures**: Frozen `UniXcoder`/`CodeBERT` embedding models (`embedding_models.py`, evaluated Dec 10) and fine-tuning module (`codebert_classifier.py`).

## 4. Measured Performance (Honest Report)
| Evaluation Run | Model | Val Acc (ROC) | Test Acc | Clean Rec | Bugged Rec | Macro F1 | Test ROC-AUC |
|---|---|---:|---:|---:|---:|---:|---:|
| **Rebuilt (`test=1,954`, frozen val th)** | **`hybrid_ensemble` (Default)** | **`0.6383`** (`0.6902`) | `0.6198` | `0.7247` | `0.5148` | `0.6155` | **`0.6759`** |
| **Rebuilt (`test=1,954`, frozen val th)** | **`localized_block_mil` (New)** | `0.6378` (`0.6842`) | **`0.6264`** | `0.7687` | `0.4841` | **`0.6187`** | `0.6756` |
| **Rebuilt (`test=1,954`, ablation)** | `localized_block_mil` (Pure MIL) | `0.6255` (`0.6641`) | `0.6141` | `0.7564` | `0.4719` | `0.6062` | `0.6463` |
| **Dec 10 Ref (`test=1,940`, 15 models)** | `hybrid_ensemble` | `0.6389` (`0.6700`) | `0.6309` | `0.7660` | `0.4959` | `0.6241` | `0.6668` |

- **80% Accuracy Target & 70% Class-Recall Safeguard**: **Not achieved** in either run. Dec 10 (`12,944`, `test=1,940`) and Dec 26 rebuilt (`13,042`, `test=1,954`) use **different datasets/splits** and are **not directly comparable experiments**. On the rebuilt split, `hybrid_ensemble` (`[60.05%, 63.88%]`) and `localized_block_mil` (`[60.74%, 64.55%]`) have overlapping repo-clustered 95% CIs (no statistical significance claimed).
- **Presentation Materials**: `5_Documentation/presentation/CISE_CSharp_Bug_Detection_Presentation.pptx` (`12` slides) and `5_Documentation/presentation_guide.md` (with tested live demo & CLI-only fallback checklist).
- **Efficiency of `localized_block_mil` vs `hybrid_ensemble`**: `1.64 MB` vs `188.17 MB` (**`115×` smaller**), `74.4 s` vs `273.8 s` training (**`3.7×` faster**), `12.0 s` vs `52.1 s` val batch inference (**`4.3×` faster**), `32.85 MB` vs `130.08 MB` peak memory (**`4.0×` lower**).

## 5. Real-World GitHub Demonstration (`2_Dataset/real_world_demo/`)
- **Source**: `FluentValidation/FluentValidation` (`Apache-2.0`, commit `bae891652380`, issue `#2361`, `TestValidationResult.NormalizePropertyName`, verified 100% absent by repo, `repo_family`, SHA, and code hashes from `train`, `val`, and `test`).
- **Production CLI Output**:
  - `hybrid_ensemble`: `sample_bugged.cs` → **`Bugged` (`75.80%`)**, `sample_fixed.cs` → **`Clean` (`30.40%` Bugged)**.
  - `localized_block_mil`: `sample_bugged.cs` → **`Bugged` (`80.72%`)**, `sample_fixed.cs` → **`Clean` (`24.96%` Bugged)** at ~`174 ms`.

## 6. Runtime, Execution & Verification Status
- **Environment**: `.venv` (`Python 3.13.16`, all `requirements.txt` packages installed), `.NET 9.0.321` Roslyn analyzer built in Release (`0` warnings, `0` errors).
- **Commands**: `./run_app.sh` (or `.\run_app.ps1`), `.venv/bin/python -m application.cli {collect,build-dataset,confounder-audit,train,evaluate,list-models,predict,analyze-project}`.
- **Cleanup**: Removed unused imports, dead functions/constants (`extract_roslyn_features`, `append_jsonl`, `ModelRegistry.get_model`, `_discover_repositories`, `BASELINE_BENCHMARK_PATH`, `DEFAULT_MODEL_NAME`, `LABEL_TO_NAME`, `NAME_TO_LABEL`, legacy alias), duplicated loaders/helpers, and stale `v2`/`v4_*` messages.
- **Verification**: `.NET 9` Roslyn Release build succeeded (`0` warnings, `0` errors); `.venv/bin/pytest 1_Source/tests -m "not integration" -v` passed **`67 passed, 0 failed`**; `test_integration.py` passed **`3 passed, 1 skipped`** (canonical dataset/split/leakage, offline inference/reports, and Streamlit smoke all passed; optional legacy `baseline_test_280` check explicitly skipped because absent); CLI workflows (`list-models`, `predict`, `analyze-project`, real-world `FluentValidation` demo) exited `0`; `demo_samples.json` matched **`7/7`**; `./run_app.sh --port 8525 --headless` returned `HTTP 200 ok` on `/_stcore/health`.

## 7. Known Limitations
1. **Below 80% target / low complex-code recall**: Bugged recall drops to `4–6%` at cyclomatic complexity `11+`.
2. **Missing `.sln` project context at training time**: `92%` of training samples come from single-file `CommitPack` diffs.
3. **External availability**: `CrossVul` HTTP 503 during the Dec 26 rebuild; legacy `2_Dataset/benchmarks/baseline_test_280.*` absent from this workspace copy (reported honestly without fabricating data).
4. **Windows script untested live**: `run_app.ps1` was not executed on a Windows host in this macOS environment.
