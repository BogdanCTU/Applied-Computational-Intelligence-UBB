Analyzed inference.py:L110-185
Analyzed run_app.sh:L1-45
Ran demo prediction and Streamlit health check
Analyzed demo_samples.json:L1-58
Ran verify demo samples predictions
Analyzed dataset_metadata.json:L1-160
Analyzed confounder_audit.json:L1-45
Analyzed dataset_documentation.md:L1-75
Analyzed model_documentation.md:L1-48
Analyzed evaluation_documentation.md:L1-65
Analyzed gui_documentation.md:L1-55
Analyzed project_aware_analysis_methodology.md:L1-77
Analyzed VERSION_SUMMARY.md:L1-40
Analyzed README.md:L1-166
Analyzed dataset_metadata.json:L160-246
Analyzed inference_config.json:L1-80
Analyzing metrics.json:L1-80
Edited README.md
Edited VERSION_SUMMARY.md
Edited dataset_documentation.md
Edited model_documentation.md
Edited evaluation_documentation.md
Edited gui_documentation.md
Edited project_aware_analysis_methodology.md
Ran final grep and artifact check
Used tool: enter_plan_mode

All stages of the dataset expansion, versioning cleanup, modeling, single-pass evaluation, integration verification, and documentation update are complete. Below is the 15-point final report.

---

### 1. Dataset Size Before and After Expansion
- **Before expansion** (preserved benchmark summary in [baseline_benchmark_summary.json](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/2_Dataset/benchmarks/baseline_benchmark_summary.json)): `1,870` samples (`935` Clean, `935` Bugged; `train = 1,310`, `val = 280`, `test = 280`).
- **After expansion** ([dataset_metadata.json](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/2_Dataset/dataset_metadata.json)): **`12,944` verified samples** (`6,472` Clean, `6,472` Bugged; `50.0%` class balance; `9,648` Methods, `3,296` Classes; `99.48%` tree-sitter syntax-valid rate; **`6.92x`** expansion).

### 2. Number of Repositories Collected and Retained
- **Before expansion**: `578` repositories (`73` in held-out `baseline_test_280`).
- **Collected during expansion**:
  - `bigcode/commitpack` (`commitpackft` + `28` C# shards = `29` shards, `360,671` lines scanned): `13,000` verified candidate records across `2,434` repositories + `4,529` clean file siblings (`3,302` baseline-excluded repo hits skipped).
  - GitHub API collector (`mine-github --max-repos 12 --max-commits 25`, unauthenticated): `12` repositories discovered, `255` commits inspected, `42` verified records across `5` repositories, `18` exported to [uncertain_samples.csv](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/2_Dataset/manual_review/uncertain_samples.csv).
  - Existing sources combined (`inferredbugs = 8,728`, `crossvul = 340`, `cvefixes = 122`): `22,232` total raw records entering the canonical builder.
- **Retained in canonical dataset**: **`2,578` unique repositories** (`2,540` unique repository families: `train = 1,804`, `val = 330`, `test = 406`).

### 3. Samples Rejected and Reasons for Rejection
- **During CommitPack streaming + Roslyn pair extraction** (`33,653` candidate diffs rejected, plus `3,302` baseline-excluded repo hits):
  - `prefilter_no_defensive_addition`: `18,566`
  - `no_net_positive_general_bug_fix_fix`: `8,565`
  - `oversized_rewrite`: `1,390`
  - `no_net_positive_exception_handling_fix`: `1,179`
  - `pure_identifier_rename`: `1,007`
  - `no_net_positive_null_dereference_fix`: `908`
  - `ambiguous_duplicate_symbol`: `560`
  - `comment_string_or_whitespace_only`: `496`
  - `no_net_positive_concurrency_defect_fix`: `327`
  - `no_net_positive_resource_leak_fix`: `317`
  - `no_net_positive_boundary_check_fix`: `259`
  - `no_security_fix`: `79`
- **During canonical dataset build** (`22,232` raw -> `12,944` final):
  - Cleaning/parsing: `2,613` rejected on length (`30–3,500` chars, `2–120` lines), `4` dropped for severe syntax errors -> `19,615`.
  - Baseline benchmark exclusion (`baseline_test_280` isolation): `712` excluded -> `18,903`.
  - 4-level deduplication: `939` label conflicts (`837` exact, `9` whitespace, `16` normalized, `77` SimHash near-dup) and `679` duplicates (`636` exact, `4` whitespace, `18` normalized, `21` near-dup across `46` clusters) -> `17,285`.
  - Strict pair verification (`6,472` verified pairs retained = `12,944` samples): rejected `754` incomplete/unpaired, `856` `no_resource_disposal_fix`, `358` `no_null_safety_fix`, `219` `no_net_positive_null_dereference_fix`, `132` `oversized_rewrite`, `76` `no_net_positive_resource_leak_fix`, `31` `comment_string_or_whitespace_only`, `25` `no_security_fix`, `19` `insufficient_github_evidence`, `17` `no_uninitialized_value_fix`, `10` `no_concurrency_defect_fix`, `1` `no_net_positive_uninitialized_value_fix`.

### 4. Bug Categories and Source Distribution
- **Source distribution (`12,944` samples)**: `commitpack = 11,998` (`92.69%`), `inferredbugs = 886` (`6.84%`), `crossvul = 56` (`0.43%`), `github = 4` (`0.03%`), `cvefixes = 0`.
- **Clean/Bugged composition**: `6,472` Clean (`NONE`, including `1,605` structurally 5-feature-matched untouched clean siblings: `220` InferredBugs + `1,385` CommitPack) and `6,472` Bugged:
  - `NULL_DEREFERENCE`: `3,946`
  - `BOUNDARY_CHECK`: `859`
  - `EXCEPTION_HANDLING`: `660`
  - `RESOURCE_LEAK`: `591`
  - `CONCURRENCY_DEFECT`: `266`
  - `SECURITY_FIX`: `95`
  - `UNINITIALIZED_VALUE`: `27`
  - `SECURITY_CWE-*`: `28` (`CWE-502`: 9, `CWE-918`: 9, `CWE-79`: 4, `CWE-320`: 2, `CWE-74`: 1, `CWE-20`: 1, `CWE-22`: 1, `CWE-294`: 1)
- **Label confidence**: `12,863` `high`, `81` `medium`.

### 5. Split Distributions and Leakage Audit Results
| Split | Total | Clean (`0`) | Bugged (`1`) | Repositories | Repo Families | Methods | Classes |
|---|---:|---:|---:|---:|---:|---:|---:|
| `train` | `9,060` | `4,530` | `4,530` | `1,832` | `1,804` | `6,752` | `2,308` |
| `val` | `1,944` | `972` | `972` | `336` | `330` | `1,452` | `492` |
| `test` | `1,940` | `970` | `970` | `410` | `406` | `1,444` | `496` |

- **Leakage audit (`verify_no_leakage`)**: `leakage_checks_passed = True`, `repository_disjoint = True`, `repository_family_disjoint = True`, `baseline_benchmark_isolated = True`, `cross_split_near_dups = 0`.
- **Confounder audit** ([confounder_audit.json](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/4_Build/reports/confounder_audit.json)): All 5 checks passed (`ConfLen`: LR `0.5021` / HGB `0.5103`; `ConfComplexity`: LR `0.5309` / HGB `0.5386`; `ConfSource`: `0.5000`; `ConfSampleType`: `0.5000`; `ConfCtxMeta`: LR `0.5031` / HGB `0.4969`; `PureASTSanity`: HGB `0.6199` acc / `0.6637` ROC-AUC).

### 6. Label Verification Methodology
- **Roslyn symbol-aligned extraction** ([Program.cs](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/1_Source/dataset/preprocessors/roslyn_analyzer/Program.cs), [roslyn_pair_extractor.py](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/1_Source/dataset/preprocessors/roslyn_pair_extractor.py)): Parses parent/fixed C# revisions with `.NET 9` Roslyn, aligns Methods/Classes by qualified symbol key, rejects duplicate ambiguous symbols, trivia/comment/string-only diffs, pure identifier-bijection renames, and emits span-scoped Roslyn diagnostic deltas.
- **Multi-level evidence verification** ([label_verifier.py](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/1_Source/dataset/validators/label_verifier.py)): Combines commit/issue/PR/regression-test/advisory signals, Roslyn diagnostic deltas, and category-specific net-positive defensive diffs (`verified`, `manual_review` exported to [uncertain_samples.csv](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/2_Dataset/manual_review/uncertain_samples.csv), or `rejected`). Every sample retains full provenance (`repository_url`, `repo_family`, `parent_commit_sha`, `fixed_commit_sha`, `entity_name`, `evidence_source`, `evidence_url`, `evidence_signals`, `extracted_at_utc`, `verification_status`).

### 7. Model Architectures Evaluated (`15` Models)
- **Classical TF-IDF baselines (`2`)**: `baseline_lr`, `baseline_svm` (repo-grouped calibration).
- **AST + `.NET 9` Roslyn + Context (`combined_context`, `152` dense features + AST n-grams + TF-IDF, `5`)**: `ast_rf`, `ast_et`, `ast_hgb`, `hybrid_lr`, `hybrid_ensemble` (OOF-weighted blend `{hybrid_lr: 0.35, ast_hgb: 0.20, ast_rf: 0.15, ast_et: 0.30}`).
- **Frozen Pretrained Code Embeddings (`1,536`-dim mean+max pooled, MPS fp16 cached, `4`)**: `emb_unixcoder_lr`, `emb_unixcoder_mlp`, `emb_codebert_lr`, `emb_codebert_mlp` (`microsoft/unixcoder-base-nine` and `microsoft/codebert-base`).
- **Combined Embedding + AST/Roslyn Hybrids (`4`)**: `emb_ast_hybrid_lr`, `emb_ast_hybrid_hgb`, `emb_ast_hybrid_mlp`, `emb_hybrid_ensemble`.
- *(Frozen pretrained embeddings did not improve over `hybrid_ensemble` on validation, so end-to-end MPS fine-tuning was not triggered.)*

### 8. Validation, Cross-Validation & Learning Curve Results
- **5-Fold Repo-Family-Grouped CV (`train = 9,060`, `1,804` repo families; [cv_summary.json](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/4_Build/reports/cv_summary.json))**:
  - `hybrid_ensemble` (nested OOF): fold Acc `0.6230 ± 0.0056`, OOF opt Acc `0.6249`, ROC-AUC `0.6673`, PR-AUC `0.6838`
  - `ast_hgb`: fold Acc `0.6160 ± 0.0027`, OOF opt Acc `0.6199`, ROC-AUC `0.6557`, PR-AUC `0.6671`
  - `ast_rf`: fold Acc `0.6142 ± 0.0057`, OOF opt Acc `0.6182`, ROC-AUC `0.6603`, PR-AUC `0.6749`
  - `ast_et`: fold Acc `0.6121 ± 0.0048`, OOF opt Acc `0.6173`, ROC-AUC `0.6499`, PR-AUC `0.6564`
  - `hybrid_lr`: fold Acc `0.6085 ± 0.0044`, OOF opt Acc `0.6177`, ROC-AUC `0.6525`, PR-AUC `0.6551`
- **Validation Selection (`val = 1,944`, `330` repo families; [validation_model_comparison.json](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/4_Build/reports/validation_model_comparison.json))**:
  - **Winner (`best_model`)**: **`hybrid_ensemble`** — `0.6389` Acc (`Clean Rec = 0.7654`, `Bugged Rec = 0.5123`, `ROC-AUC = 0.6700`, `PR-AUC = 0.6925`, `th = 0.540361`).
  - Runners-up: `ast_rf` (`0.6384`, ROC `0.6650`), `emb_ast_hybrid_hgb` (`0.6343`, ROC `0.6634`), `emb_hybrid_ensemble` (`0.6343`, ROC `0.6728`), `ast_hgb` (`0.6332`, ROC **`0.6749`**), `ast_et` (`0.6286`), `hybrid_lr` (`0.6142`), `baseline_lr` (`0.6111`), `baseline_svm` (`0.6055`), `emb_ast_hybrid_lr` (`0.5885`), `emb_codebert_lr` (`0.5694`), `emb_unixcoder_lr` (`0.5689`), `emb_ast_hybrid_mlp` (`0.5566`), `emb_unixcoder_mlp` (`0.5381`), `emb_codebert_mlp` (`0.5324`).
- **Learning Curves (`10% -> 100%` of `train`, fixed `val = 1,944`; [learning_curve.json](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/4_Build/reports/learning_curve.json))**:
  - `ast_hgb`: `10% (907, 204 fams) -> 0.6013 / ROC 0.6284` | `25% -> 0.6260 / 0.6500` | `50% -> 0.6301 / 0.6684` | `75% -> 0.6312 / 0.6652` | `100% (9,060, 1,804 fams) -> 0.6343 / ROC 0.6785`.
  - `ast_et`: `0.6132 (0.6326) -> 0.6312 (0.6539)`; `emb_ast_hybrid_lr`: `0.5607 (0.5748) -> 0.5885 (0.6154)`.

### 9. Final Held-Out Test Accuracy and Confidence Intervals
Single-pass evaluation of frozen `hybrid_ensemble` (`th = 0.540361`) on `test = 1,940` samples (`410` repositories, `406` unseen repo families; [evaluation_report.json](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/4_Build/reports/evaluation_report.json), [subgroup_test_breakdown.json](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/4_Build/reports/subgroup_test_breakdown.json)):
- **Test Accuracy**: **`63.09%`** (`0.6309`)
  - **Wilson 95% CI**: **`[60.92%, 65.21%]`**
  - **Repository-Clustered 95% Bootstrap CI (`2,000` reps)**: **`[61.27%, 64.89%]`**
- **Balanced Accuracy**: `63.09%` (`0.6309`) | **Macro F1**: `0.6241` | **ROC-AUC**: `0.6668` (Cluster CI `[0.6485, 0.6865]`) | **PR-AUC**: `0.6841` (Cluster CI `[0.6591, 0.7110]`)
- **Confusion Matrix (`[[TN, FP], [FN, TP]]`)**: `[[743, 227], [489, 481]]`
- **Subgroups**: `Method` (`n=1,444`): `63.43%` (`Clean 75.35%`, `Bugged 51.52%`); `Class` (`n=496`): `62.10%` (`Clean 80.24%`, `Bugged 43.95%`); Low complexity `1–2` (`n=697`): `68.44%` (`ROC 0.7475`, `Bugged Rec 70.90%`) vs High complexity `6–10` (`n=447`): `61.30%` (`Bugged Rec 29.21%`). Bugged recall by category: `RESOURCE_LEAK` `57.30%`, `SECURITY_FIX` `53.33%`, `CONCURRENCY_DEFECT` `52.94%`, `NULL_DEREFERENCE` `50.08%`, `BOUNDARY_CHECK` `47.32%`, `EXCEPTION_HANDLING` `41.90%`.
- **Read-only legacy `baseline_test_280` comparison** ([baseline_benchmark_comparison.json](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/4_Build/reports/baseline_benchmark_comparison.json)): **`65.36%`** accuracy (Wilson CI `[59.61%, 70.69%]`, `ROC-AUC = 0.7041`) vs `65.00%` for the original `hybrid_ensemble` baseline.
- *(Note: Among all 15 frozen models on `test`, `emb_hybrid_ensemble` scored `63.20%` and `ast_rf` scored `62.73%` / `ROC 0.6757`, reported transparently without retroactive test-based re-selection.)*

### 10. Whether the 80% Target Was Achieved
- **No.** The `>= 80.00%` held-out test accuracy target remains **unmet** (`63.09%`, upper 95% Wilson bound `65.21%`).

### 11. Clean and Bugged Recall
- **Clean Recall**: **`76.60%`** (`743 / 970`, Wilson CI `[73.83%, 79.15%]`) — meets the `>= 70%` threshold.
- **Bugged Recall**: **`49.59%`** (`481 / 970`, Wilson CI `[46.45%, 52.73%]`) — **below** the `>= 70%` secondary safeguard.

### 12. Files Created, Modified, and Removed
- **Created**:
  - Pipeline & validation: [provenance.py](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/1_Source/dataset/validators/provenance.py), [label_verifier.py](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/1_Source/dataset/validators/label_verifier.py), [confounder_audit.py](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/1_Source/dataset/validators/confounder_audit.py), [roslyn_pair_extractor.py](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/1_Source/dataset/preprocessors/roslyn_pair_extractor.py), [github_repo_discovery.py](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/1_Source/dataset/collectors/github_repo_discovery.py), [github_commit_miner.py](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/1_Source/dataset/collectors/github_commit_miner.py).
  - Models & tests: [embedding_extractor.py](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/1_Source/models/embedding_extractor.py), [embedding_models.py](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/1_Source/models/embedding_models.py), [learning_curve.py](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/1_Source/models/learning_curve.py), [test_expansion_pipeline.py](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/1_Source/tests/test_expansion_pipeline.py).
  - Artifacts: `2_Dataset/benchmarks/baseline_test_280.{parquet,csv}`, [baseline_benchmark_summary.json](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/2_Dataset/benchmarks/baseline_benchmark_summary.json), [uncertain_samples.csv](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/2_Dataset/manual_review/uncertain_samples.csv), `4_Build/reports/{learning_curve.json,learning_curve.png,subgroup_val_breakdown.json,baseline_benchmark_comparison.json}`.
- **Modified**: `1_Source/application/{config,cli,inference}.py`, `1_Source/dataset/{schema,canonical_builder}.py`, `1_Source/dataset/collectors/{commitpack_collector,github_collector}.py`, `1_Source/dataset/preprocessors/roslyn_analyzer/Program.cs`, `1_Source/dataset/validators/{auditor,deduplicator,splitter}.py`, `1_Source/models/{trainer,cv_evaluator,error_analyzer,experiment_manager}.py`, `1_Source/tests/{test_integration,test_audit_and_errors,test_audit_validation_and_fixes,test_experiments_and_registry,test_gui}.py`, [README.md](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/README.md), [VERSION_SUMMARY.md](file:///Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/VERSION_SUMMARY.md), and `5_Documentation/{dataset_documentation,model_documentation,evaluation_documentation,gui_documentation,project_aware_analysis_methodology}.md`.
- **Removed**: `2_Dataset/archive/`, `2_Dataset/versions/`, `4_Build/archive/`, `1_Source/dataset/version_builder.py`, and 5 legacy research reports (`5_Documentation/{dataset_audit_report,dataset_expansion_methodology,error_analysis_report,final_results,final_research_validation_report}.md`).

### 13. Versioning and Historical Archive Cleanup Performed
- Removed `v1_original`, `v2_audited`, `v3_expanded`, `DATASET_ARCHIVE`, `BUILD_ARCHIVE`, and historical archive directories, code paths, CLI/GUI selectors, and documentation sections.
- Preserved the original `280`-sample test split as a standalone immutable read-only artifact under `2_Dataset/benchmarks/`.
- Verification grep across `README.md`, `VERSION_SUMMARY.md`, `5_Documentation/`, and `1_Source/` confirmed zero remaining `v1_original`, `v2_audited`, `v3_expanded`, `DATASET_ARCHIVE`, `BUILD_ARCHIVE`, or `archive` references.

### 14. Tests Executed and Results
- **Automated pytest suite** (`.venv/bin/pytest 1_Source/tests -v`): **`65 passed, 0 failed`** in `92.05s` (1 seaborn deprecation warning in `test_audit_and_errors.py`).
- **`.NET 9` Roslyn Release build** (`dotnet build ...RoslynAnalyzer.csproj -c Release --nologo`): **Build succeeded, `0` Warning(s), `0` Error(s)**.
- **Demo samples** (`2_Dataset/demo_samples.json` via `BugDetectionInferenceEngine`): **`7/7` exact matches** across Method and Class examples.
- **CLI checks**: `list-models`, `predict --code`, `predict --file ... --project ...DemoApp.sln`, and `analyze-project --project ...DemoApp.sln` all exited `0` (`308` framework references resolved, `0.959` symbol resolution rate).
- **Streamlit GUI**: `./run_app.sh --port 8523 --headless` returned HTTP 200 **`ok`** on `http://127.0.0.1:8523/_stcore/health` and was stopped cleanly.

### 15. Remaining Limitations and Recommended Next Steps
- **Primary Limitations**:
  1. **Localized Edit Dilution in Complex Code**: Learning curves show ROC-AUC rising with data (`0.6284 -> 0.6785`) while accuracy plateaus around `~63%`. Both global AST/Roslyn counts and full-snippet pooled UniXcoder/CodeBERT embeddings dilute 1–4 line bug fixes inside surrounding Clean code (`Bugged Recall` drops from `70.9%` at cyclomatic complexity `1–2` to `29.2%` at complexity `6–10`).
  2. **Snippet-Level Compilation Context Gap**: Most historical mined snippets lack full `.sln`/NuGet graphs during training (`CS0246`), restricting inter-procedural Roslyn signals relative to live `--project` inference.
  3. **Unauthenticated GitHub Rate Limit**: `GITHUB_TOKEN` was unset during collection (`60` req/hr cap), limiting direct GitHub API yield relative to CommitPack.
- **Recommended Next Steps**:
  1. Run authenticated `mine-github` with `GITHUB_TOKEN` targeting C# repositories with linked issues, regression tests, and buildable `.sln` snapshots to capture full-project Roslyn call-graph/nullability features at training time.
  2. Move beyond whole-snippet pooling to **statement-/block-level fault localization or AST-diff contrastive fine-tuning** (e.g., line-level multi-instance learning or fine-tuned UniXcoder/GraphCodeBERT scoring sub-blocks and taking max-risk aggregation across complex methods/classes).