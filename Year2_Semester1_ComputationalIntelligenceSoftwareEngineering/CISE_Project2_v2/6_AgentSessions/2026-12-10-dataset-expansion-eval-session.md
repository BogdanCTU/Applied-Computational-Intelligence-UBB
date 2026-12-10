# Session: 2026-12-10

**Started:** Prior to 10:43 (continued through 14:38 +02:00)
**Last Updated:** 2026-12-10T14:38:45+02:00
**Project:** `/Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2`
**Topic:** C# Bug Detection Dataset Expansion (`1,870` -> `12,944`), Versioning Cleanup, 15-Model Evaluation, and Verification

---

## What We Are Building

We expanded the local **C# Source Code Bug Detection Classifier** (`Clean = 0`, `Bugged = 1` across both individual C# methods and complete C# classes) and cleaned up all internal versioning/historical archive artifacts (`v1_original`, `v2_audited`, `v3_expanded`, `2_Dataset/archive/`, `4_Build/archive/`) into one canonical project state while preserving the original `280`-sample held-out test split as an isolated read-only benchmark (`2_Dataset/benchmarks/baseline_test_280.{parquet,csv}`).

We implemented a modular repository-mining and Roslyn symbol-aligned before/after extraction pipeline (`GitHub` API collector + upgraded `bigcode/commitpack` streaming across 29 shards), strict multi-level label verification with a `manual_review` export (`2_Dataset/manual_review/uncertain_samples.csv`), 4-level deduplication (exact, whitespace, normalized, 5-gram AST SimHash), and `repo_family`-disjoint splitting with confounder audits.

After scaling to `12,944` verified samples across `2,578` repositories (`train=9,060`, `val=1,944`, `test=1,940`), we evaluated 15 models combining Tree-sitter AST, `.NET 9` Roslyn context, TF-IDF, and frozen `UniXcoder`/`CodeBERT` embeddings, ran 5-fold CV and learning curves (`10%..100%`), froze `hybrid_ensemble` strictly on validation, ran a single-pass held-out test evaluation, verified CLI/GUI/Roslyn/pytest end-to-end, and updated all project documentation.

---

## What WORKED (with evidence)

- **Original 280-sample benchmark isolation** — confirmed by: `2_Dataset/benchmarks/baseline_test_280.{parquet,csv}` and `2_Dataset/benchmarks/baseline_benchmark_summary.json` written and verified (`280` samples, `73` repos); `verify_no_leakage` reported `baseline_benchmark_isolated = True` and excluded `712` raw/benchmark overlap hits.
- **Internal versioning & archive removal** — confirmed by: deleted `2_Dataset/archive/`, `2_Dataset/versions/`, `4_Build/archive/`, `1_Source/dataset/version_builder.py`, and 5 legacy docs; verification `grep` across `README.md`, `VERSION_SUMMARY.md`, `5_Documentation/`, and `1_Source/` returned zero remaining `v1_original`/`v2_audited`/`v3_expanded`/`DATASET_ARCHIVE`/`BUILD_ARCHIVE`/`archive` references.
- **Roslyn symbol-aligned pair extractor (`RoslynAnalyzer/Program.cs`, `roslyn_pair_extractor.py`)** — confirmed by: `dotnet build 1_Source/dataset/preprocessors/roslyn_analyzer/RoslynAnalyzer.csproj -c Release --nologo` succeeded with `0 Warning(s), 0 Error(s)`, plus unit tests in `1_Source/tests/test_expansion_pipeline.py` passing.
- **Expanded canonical dataset (`2_Dataset/splits/`, `seed=42`)** — confirmed by: `2_Dataset/dataset_metadata.json` (`12,944` samples: `6,472` Clean, `6,472` Bugged; `9,648` Methods, `3,296` Classes; `syntax_valid_rate=0.9948`; `commitpack=11,998`, `inferredbugs=886`, `crossvul=56`, `github=4`; `2,578` unique repos / `2,540` repo families across `train=9,060`, `val=1,944`, `test=1,940`); `verify_no_leakage()` confirmed `repository_disjoint=True`, `repository_family_disjoint=True`, `cross_split_near_dups=0`; all 5 confounder checks in `4_Build/reports/confounder_audit.json` passed (`ConfLen` HGB `0.5103`, `ConfComplexity` HGB `0.5386`, `ConfSource` `0.5000`, `ConfSampleType` `0.5000`, `ConfCtxMeta` LR `0.5031`, `PureASTSanity` HGB `0.6199` / ROC `0.6637`).
- **GitHub + CommitPack collectors** — confirmed by: `cli mine-github --max-repos 12 --max-commits 25` inspected `255` commits across `12` repos -> `42` verified records (`5` repos) and `18` exported to `2_Dataset/manual_review/uncertain_samples.csv` (stopped gracefully at unauthenticated limit `remaining=2`); CommitPack streamed `29` shards (`360,671` lines) -> `13,000` verified records (`2,434` repos) + `4,529` clean siblings while rejecting `33,653` noisy/invalid candidates.
- **Frozen embedding extraction & 15-model validation + learning curves** — confirmed by: `train+val` (`11,004`) UniXcoder (`436.6s`) & CodeBERT (`518.5s`) embeddings cached in `3_Temporal/temporary/embedding_cache/`; `cli train --feature-profile combined_context --max-length 256 --seed 42` trained all 15 models (`hybrid_ensemble` validation winner at `0.6389` Acc, `0.6700` ROC-AUC, `th=0.540361`); `learning_curve.json` showed `ast_hgb` validation ROC-AUC rising `0.6284` (`10%`) -> `0.6785` (`100%`).
- **5-fold repository-family-grouped CV (`train=9,060`, `1,804` repo families)** — confirmed by: `4_Build/reports/cv_summary.json` generated (`hybrid_ensemble` fold mean `0.6230 ± 0.0056`, OOF opt `0.6249`, ROC-AUC `0.6673`, PR-AUC `0.6838`; `ast_hgb` fold mean `0.6160 ± 0.0027`, OOF `0.6199`).
- **Single-pass held-out test & legacy benchmark evaluation** — confirmed by: `.venv/bin/python -m application.cli evaluate --device auto` on `test=1,940` (`410` repos, `406` repo families) saved `4_Build/reports/evaluation_report.json` (`hybrid_ensemble` Acc `0.6309`, Wilson CI `[0.6092, 0.6521]`, cluster CI `[0.6127, 0.6489]`, `Clean Rec=0.7660`, `Bugged Rec=0.4959`, `Macro F1=0.6241`, `ROC=0.6668`, `PR=0.6841`, `CM=[[743, 227], [489, 481]]`); read-only scoring on `baseline_test_280.parquet` scored `0.6536` Acc (`0.7041` ROC-AUC) vs `0.6500` original (`4_Build/reports/baseline_benchmark_comparison.json`).
- **Application, CLI, GUI & full test suite verification** — confirmed by: `.venv/bin/pytest 1_Source/tests -v` passed **`65 passed, 0 failed`** in `92.05s`; `demo_samples.json` matched `7/7` via `BugDetectionInferenceEngine`; CLI `list-models`, `predict --code`, `predict --file ... --project ...DemoApp.sln`, and `analyze-project --project ...DemoApp.sln` exited `0`; `./run_app.sh --port 8523 --headless` returned `ok` on `http://127.0.0.1:8523/_stcore/health` and stopped cleanly.

---

## What Did NOT Work (and why)

- **Achieving `>= 80.00%` held-out test accuracy & `>= 70%` Bugged recall** — failed because: frozen `hybrid_ensemble` achieved `63.09%` accuracy and `49.59%` Bugged recall (`76.60%` Clean recall) on `test = 1,940`. Learning curves (`10% -> 100%`) showed validation ROC-AUC rising (`0.6284 -> 0.6785`) while accuracy plateaued near `~63%`; subgroup analysis showed Bugged recall collapses on higher-complexity code (`70.90%` at cyclomatic complexity `1–2` vs `29.21%` at `6–10`), because 1–4 line defensive edits are diluted across global AST counts and missing `.sln`/NuGet compilation context at training time.
- **Frozen `UniXcoder` / `CodeBERT` embeddings outperforming AST/Roslyn features** — failed because: frozen mean+max pooled `UniXcoder` (`val Acc=0.5689`, `test=0.5521`) and `CodeBERT` (`val Acc=0.5694`, `test=0.5593`) scored lower than `hybrid_ensemble` (`val=0.6389`, `test=0.6309`), and adding them via `emb_hybrid_ensemble` did not improve validation (`0.6343` vs `0.6389`), because full-snippet pooling washes out 1–4 token security/null guards.
- **High-volume live GitHub mining** — limited because: `GITHUB_TOKEN` was not set in the environment, capping unauthenticated GitHub REST API requests at `60` core/hr (`remaining=2` stopped gracefully after `12` repos / `255` commits).
- **Default SDPA attention for transformers on Apple Silicon MPS (`torch 2.15.0` + `transformers 5.27.0`)** — crashed without `attn_implementation="eager"` when embedding batches on MPS; resolved in `embedding_extractor.py` using `attn_implementation="eager"` + `dtype=torch.float16`.
- **Direct URL fetching of CommitPack shards containing `#`** — failed until URLs encoded `#` -> `%23` via `urllib.parse.quote` in `commitpack_collector.py`.
- **Overly broad initial regexes & word boundaries** — `SECURITY_FIX` / `BOUNDARY_CHECK` regexes in `label_verifier.py` accepted non-defect comparisons on shard `c#-0010.jsonl` until tightened, and `_DEFECT_SIGNAL_RE` in `github_commit_miner.py` required `\b(?:...|nullreference\w*)\b` grouping.
- **`ModuleNotFoundError: No module named 'dataset.preprocessors.project_context_extractor'` in `error_analyzer.py` & inline CV script** — caused by importing `build_context_list_for_dataframe` from the wrong module; resolved by importing from `dataset.preprocessors.context_resolver` and `CONTEXT_FEATURE_PROFILES` from `models.improved_models`.
- **`ValueError: could not convert string to float: 'high'` during validation subgroup breakdown** — caused by assuming `label_confidence` was numeric when values are categorical strings (`'high'`, `'medium'`); resolved using string grouping (`confidence_bucket`).
- **`KeyError: 'test_results'` on `4_Build/reports/evaluation_report.json` & `KeyError: 'code'` on `demo_samples.json` & `ImportError: BugPredictor`** — caused by script key/class name assumptions; actual names are `eval_rep['models']`, `source_code`, and `BugDetectionInferenceEngine`.

---

## What Has NOT Been Tried Yet

- Run authenticated GitHub mining (`export GITHUB_TOKEN=...`) targeting repositories with linked issues, regression tests, and buildable `.sln` project graphs so training snippets have full inter-procedural Roslyn resolution instead of isolated snippet context.
- Evaluate statement-, line-, or AST-diff-level contrastive models or multi-instance block-level fine-tuning (UniXcoder / GraphCodeBERT scoring sub-blocks and taking max-risk aggregation) rather than global snippet pooling.
- Manually review and adjudicate the `73` uncertain records (`74` lines including header) in `2_Dataset/manual_review/uncertain_samples.csv`.
- Test `./run_app.ps1` live on a Windows host (`Python 3.13`, `.NET 9`).

---

## Current State of Files

| File / Directory | Status | Notes |
| --- | --- | --- |
| `1_Source/dataset/validators/{provenance,label_verifier,confounder_audit}.py` | PASS: Complete | Repo-family normalization, baseline exclusion, multi-level verification + manual review export, 5 confounder checks |
| `1_Source/dataset/collectors/{github_repo_discovery,github_commit_miner,github_collector,commitpack_collector}.py` | PASS: Complete | Resumable GitHub discovery/mining + 29-shard CommitPack Roslyn pair extraction + clean sibling harvesting |
| `1_Source/dataset/preprocessors/{roslyn_pair_extractor.py,roslyn_analyzer/Program.cs}` | PASS: Complete | `extract_pairs` mode aligned by qualified symbol key; `.NET 9` Release build `0` warnings / `0` errors |
| `1_Source/dataset/{schema,canonical_builder}.py`, `validators/{auditor,deduplicator,splitter}.py` | PASS: Complete | 4-level dedup, `repo_family`-disjoint split (`12,944` samples), strict verification, provenance schema |
| `1_Source/models/{embedding_extractor,embedding_models,learning_curve,trainer,cv_evaluator,error_analyzer,experiment_manager}.py` | PASS: Complete | MPS-safe cached embeddings, 15-model training/eval, repo-family CV, learning curves, fixed `error_analyzer.py` |
| `1_Source/application/{config,cli,inference}.py` | PASS: Complete | Removed obsolete versioning; added `mine-github`, `confounder-audit`, `learning-curve`; inference verified `7/7` on demo samples |
| `1_Source/tests/{test_expansion_pipeline,test_integration,test_audit_and_errors,test_audit_validation_and_fixes,test_experiments_and_registry,test_gui}.py` | PASS: Complete | Full suite `65 passed, 0 failed` (`92.05s`) |
| `2_Dataset/benchmarks/baseline_test_280.{parquet,csv}`, `baseline_benchmark_summary.json` | PASS: Complete | Preserved read-only 280-sample / 73-repo benchmark artifact isolated from canonical dataset |
| `2_Dataset/splits/{train,val,test}`, `dataset_metadata.json`, `manual_review/uncertain_samples.csv` | PASS: Complete | `12,944` canonical samples (`9,060 / 1,944 / 1,940`), `2,578` repos, zero leakage |
| `4_Build/{models/*,reports/*,predictions/*}` | PASS: Complete | 15 trained models, frozen `best_model` (`hybrid_ensemble`), `cv_summary.json`, `learning_curve.*`, `evaluation_report.*`, `subgroup_{val,test}_breakdown.json`, `baseline_benchmark_comparison.json` |
| `README.md`, `VERSION_SUMMARY.md`, `5_Documentation/{dataset,model,evaluation,gui}_documentation.md`, `project_aware_analysis_methodology.md` | PASS: Complete | Updated to single canonical state; stale version/archive grep clean |
| `2_Dataset/{archive,versions}/`, `4_Build/archive/`, `1_Source/dataset/version_builder.py`, 5 legacy docs | Removed | Deleted safely after preserving `baseline_test_280` and migrating reusable code |

---

## Decisions Made

- **Remove all internal versioning (`v1_original`/`v2_audited`/`v3_expanded`) and historical archives while isolating `baseline_test_280`** — reason: user requirement for a single canonical workflow plus scientific benchmark comparability without leakage.
- **Select `hybrid_ensemble` strictly on validation accuracy (`0.6389`) and freeze `th = 0.540361` for single-pass `test` evaluation** — reason: prevented test leakage; `emb_hybrid_ensemble` scored `0.6320` vs `hybrid_ensemble` `0.6309` on `test`, reported transparently without retroactive re-selection.
- **Skip end-to-end transformer fine-tuning on MPS** — reason: frozen `UniXcoder` and `CodeBERT` fell well short of the conditional validation gate (`0.5689`/`0.5694` vs `0.6389` accuracy, `0.5907`/`0.5813` vs `0.6749` ROC-AUC) due to global snippet pooling diluting localized diffs.
- **Keep project-Git state untouched** — reason: explicit instruction prohibiting all Git commands.

---

## Blockers & Open Questions

- **Accuracy Gap Below `80.00%` Target (`63.09%` held-out test)** and **Bugged Recall Below `70%` (`49.59%`)**: Driven by local 1–4 line fix dilution in complex snippets and missing `.sln`/NuGet project context in mined historical commits.
- **`GITHUB_TOKEN` Unset**: Large-scale GitHub mining beyond `60` unauthenticated calls/hour requires exporting a read-only personal access token.
- **Windows Execution Untested Live**: `run_app.ps1` was not executed on a Windows machine in this macOS session.

---

## Exact Next Step

Export `GITHUB_TOKEN` (if expanding via live GitHub `.sln` repositories with linked issues/tests) and build a localized statement-/AST-diff-level contrastive classifier or multi-instance block-level fine-tuned `UniXcoder`/`GraphCodeBERT` experiment evaluated against the existing frozen validation/test splits (`2_Dataset/splits/{train,val,test}`, zero test peeking).

---

## Environment & Setup Notes

- **Python**: `.venv/bin/python` (`Python 3.13.16`), `.venv/bin/pytest` (`9.2.0`), `.NET 9.0.321`.
- **Roslyn Build**: `dotnet build 1_Source/dataset/preprocessors/roslyn_analyzer/RoslynAnalyzer.csproj -c Release --nologo`.
- **HuggingFace / MPS**: `embedding_extractor.py` requires `attn_implementation="eager"` and `dtype=torch.float16` on Apple Silicon MPS (`3_Temporal/temporary/embedding_cache/`).
- **Optional GitHub Env Var**: `export GITHUB_TOKEN="..."` before running `.venv/bin/python -m application.cli mine-github`.
- **Strict Constraint**: Never execute Git commands (`commit`, `push`, `pull`, `checkout`, `branch`, `merge`, `reset`, `clone`) in this repo.
