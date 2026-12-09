# Final Research Validation and Reproducibility Audit Report

## 1. Audit Scope and Executive Summary

This report documents the final scientific, methodological, reproducibility, statistical, and application demonstration audit of the **C# Machine Learning Code Bug Detection Classifier** prior to academic submission.

- **Audited Artifacts**:
  - Dataset versions: `v1_original` (`4,967` samples), `v2_audited` (`1,394` samples), `v3_expanded` (`3,072` samples), plus `dataset_audit` reports and `2_Dataset/demo_samples.json`.
  - Feature extraction & context resolution: `ast_features.py`, `enhanced_ast_features.py`, `roslyn_features.py`, `context_resolver.py`, `roslyn_context_features.py`, and `.NET 9` `RoslynAnalyzer/Program.cs`.
  - Training, CV, and evaluation code: `baseline.py`, `improved_models.py`, `codebert_classifier.py`, `cv_evaluator.py`, `evaluator.py`, `trainer.py`, `error_analyzer.py`, `experiment_manager.py`.
  - Saved artifacts: `4_Build/models/` (`98` registered models including `best_model`), `4_Build/experiments/` (`50` `v4_*` experiment records), `4_Build/predictions/`, and `4_Build/reports/`.
  - User-facing applications: `1_Source/application/cli.py`, `inference.py`, and the 5-view Streamlit interface (`app.py`, `views/`).

### Top-Line Verdict

1. **Held-Out Test Isolation**: **Verified Clean.** Neither `v3_expanded/test` (`464` samples, `142` unseen repositories) nor `v2_audited/test` (`208` samples, `65` unseen repositories) had any exact repository, commit, bug-fix pair, exact-code, or near-duplicate (`Jaccard >= 0.85`) leakage with training or validation splits, and no frozen test set was used for hyperparameter tuning, feature selection, or threshold selection.
2. **Methodological Defects Found & Resolved**:
   - **Defect #1 (Inner-CV Preprocessing Leakage in `_fit_best_hybrid_lr`)**: Found and fixed in `1_Source/models/improved_models.py`. Quantified across all 5 feature profiles on `v3_expanded`: re-fitting `FeatureUnion` strictly inside inner folds selected the **exact same `C`** (`delta = 0.0000` validation AP across all 5 profiles), so **zero held-out `v4` test evaluations are invalidated**.
   - **Defect #2 (Second-Order Fold Coupling in `_build_nested_oof_ensemble`)**: Documented honestly in `1_Source/models/cv_evaluator.py` alongside a zero-coupling equal-weight OOF metric (`oof_equal_weight_pr_auc`). Held-out `val` and `test` sets remain strictly untouched.
   - **Defect #3 (Cross-Source Repo-Tail Edge Case)**: Audited `2` `InferredBugs` vs `CommitPack` repo-tail pairs overlapping between `train` and `test` (`6` test rows out of `464`, `0` in `v2_audited/test`). Sensitivity analysis excluding all `6` rows confirms zero upward bias (`0.7532 -> 0.7532` precision, `0.6704 -> 0.6706` PR-AUC).
3. **Application & Artifact Gaps Resolved**:
   - Fixed `probability_calibrated` metadata accuracy in `1_Source/application/inference.py` (`False` for uncalibrated `ast_hgb`, `hybrid_lr`, `hybrid_ensemble`; `True` for train-calibrated `ast_rf`, `pair_contrastive_lr`, `linear_svm`).
   - Added optional `.csproj`/`.sln`/directory project-context input and graceful unresolved-package / missing-path diagnostics to `Classify` (`views/classify.py`) and `inference.py`.
   - Fixed live context evaluation (`build_context_list_for_dataframe`) and `v3`/`v4` report chart resolution in `views/evaluate.py`.
   - Added a `cv-experiments` reproducible CLI subcommand in `1_Source/application/cli.py`.
   - Deterministically restored `2_Dataset/versions/v2_audited/` (`208` test IDs match saved predictions in exact order) and `4_Build/reports/evaluation_report.json`.

---

## 2. Experimental Methodology & Leakage Audit Matrix

| Verification Requirement | Outcome | Quantitative Evidence |
|---|---|---|
| Repository-grouped CV folds on `train` | **Pass** | `StratifiedGroupKFold(n_splits=5, groups=repos)` on `v1`, `v2`, `v3`: `0` repository overlaps across folds (`repo_ov=0`). Note: `1` case-variant string in `v3_expanded/train` (`694` lowercase vs `695` exact-case) did not cross folds (`repo_ov=0` checked case-insensitively). |
| Before/after pair & commit disjointness | **Pass** | Within `v1_original`, `v2_audited`, `v3_expanded`, and 5-fold CV: `commit_id`, `pair_id`, and `parent_sample_id` overlaps are all `0` across train/val/test and across CV folds. |
| OOF prediction integrity | **Pass (with Defect #2 documented)** | Base models (`ast_hgb`, `ast_rf`, `hybrid_lr`, `pair_contrastive_lr`) predict each CV fold strictly without training on that fold (`0` code/repo/pair overlap). Blend-weight selection in `_build_nested_oof_ensemble` has minor second-order coupling inside `train` OOF only (details in Section 3). |
| Split integrity (`v1_original`) | **Pass** | `3,476 / 746 / 745` (`499 / 110 / 81` repos): `leakage_checks_passed=True`, `repository_disjoint=True`, `cross_split_near_dups=0`. |
| Split integrity (`v2_audited`) | **Pass** | `976 / 210 / 208` (`237 / 49 / 65` repos): `leakage_checks_passed=True`, `repository_disjoint=True`, `cross_split_near_dups=0`. |
| Split integrity (`v3_expanded`) | **Pass (2 tail pairs checked)** | `2,148 / 460 / 464` (`694 / 113 / 142` lowercase repos): `leakage_checks_passed=True`, `repository_disjoint=True`, `cross_split_near_dups=0`. `2` cross-source tail matches (`6` rows) audited separately (Section 3.3). |
| Transfer split isolation (`v3(train+val)` vs `v2(test)`) | **Pass** | `0` exact repos, `0` commits, `0` exact code matches, `0` AST-normalized code matches, `0` shingle pairs with `Jaccard >= 0.85` (all `208/208` `v2_audited/test` samples / `65/65` repos are pinned strictly to `v3_expanded/test`). |
| Held-out test isolation | **Pass** | Hyperparameters (`C`, weights), model rankings, and thresholds (`P>=0.80`, `P>=0.70`, `F0.5`) were selected solely on `train` OOF + `val` and frozen in `model.joblib` / `inference_config.json` before single-pass test evaluation. |
| Preprocessing fit scope | **Fixed (Defect #1)** | `ContextAwareImputerScaler`, `StandardScaler`, and `TfidfVectorizer` are always fit inside `train` only (never `val` or `test`). Inner-CV `C` tuning in `_fit_best_hybrid_lr` was fixed to fit inside each inner `tr_idx` fold. |

### 2.1 Cross-Version Diagnostic Note on Sequential Cluster IDs
Running `verify_no_leakage(v3_train_val, empty_val, v2_test)` raises an expected string-ID collision (`88` IDs like `nd_1017`) only because `v2_audited` and `v3_expanded` number `near_dup_cluster_id` sequentially per build (`nd_0, nd_1, ...`). Direct pairwise shingle comparison between all `2,608` `v3_expanded(train+val)` samples and all `208` `v2_audited/test` samples confirms **`0` pairs with `Jaccard >= 0.85` and `0` pairs with `Jaccard >= 0.90`**.

### 2.2 Enclosing-File Context Symmetry & Coverage Shift
Auditing `DatasetContextResolver` on `v3_expanded` confirms strictly label-free resolution with zero within-split class asymmetry:
- **`train` (`n=2,148`)**: `41.25%` (`886`) resolved — `41.25%` Clean, `41.25%` Bugged (`0` asymmetric pairs); mean resolved enclosing-file length: `11,335.4` chars (Clean) vs `11,137.8` chars (Bugged).
- **`val` (`n=460`)**: `35.22%` (`162`) resolved — `35.22%` Clean, `35.22%` Bugged (`0` asymmetric pairs); mean length: `11,359.0` (Clean) vs `11,170.4` (Bugged).
- **`test` (`n=464`)**: `62.93%` (`292`) resolved — `62.93%` Clean, `62.93%` Bugged (`0` asymmetric pairs); mean length: `11,832.4` (Clean) vs `11,584.0` (Bugged).

Because all `208` `v2_audited/test` samples (which are `100%` `inferredbugs`/`crossvul`/`cvefixes`, with `inferredbugs`/`crossvul` supplying enclosing files) were pinned to `v3_expanded/test`, test context coverage (`62.93%`) exceeds validation coverage (`35.22%`). Therefore, `final_results.md` reports both overall test metrics and context-stratified test metrics (`WITH_CTX n=292` vs `NO_CTX n=172`).

---

## 3. Methodological Defects Discovered, Empirical Impact, and Resolutions

### 3.1 Defect #1 — Inner-CV Preprocessing Leakage in `_fit_best_hybrid_lr`
- **Location**: `1_Source/models/improved_models.py` (original lines 567–607).
- **Finding**: `feat_union.fit_transform(inputs_list, y)` was executed once on all `train_df` samples *before* 3-fold `StratifiedGroupKFold` splitting for tuning regularization `C`. This leaked TF-IDF vocabulary/IDF and `StandardScaler`/`ContextAwareImputerScaler` statistics from inner `va_idx` into `tr_idx` (never touching outer `val_df` or `test_df`).
- **Quantified Re-Evaluation on `v3_expanded` (`train=2,148`, `val=460`)**:

| Feature Profile | Prior `C` | Strict Inner-CV `C` | Identical `C`? | Saved `val` PR-AUC | Strict `val` PR-AUC | Delta |
|---|---:|---:|:---:|---:|---:|---:|
| `baseline_ast` | `2.0` | `2.0` | Yes | `0.6225` | `0.6225` | `+0.0000` |
| `enhanced_ast` | `2.0` | `2.0` | Yes | `0.6172` | `0.6172` | `+0.0000` |
| `roslyn_semantic` | `1.0` | `1.0` | Yes | `0.6152` | `0.6152` | `+0.0000` |
| `roslyn_project_context` | `1.0` | `1.0` | Yes | `0.6521` | `0.6521` | `+0.0000` |
| `combined_context` | `0.5` | `0.5` | Yes | `0.6500` | `0.6500` | `+0.0000` |

- **Impact & Resolution**: **Zero saved `v4` test or validation results are invalidated** because every profile selected the identical `C` hyperparameter and produced the identical final pipeline (`delta = 0.0000`). The code in `ImprovedBugClassifier._fit_best_hybrid_lr` was patched so each inner fold instantiates and fits an isolated `FeatureUnion` on `tr_idx` only, and a regression test (`test_hybrid_lr_inner_cv_no_preprocessing_leakage`) now enforces this behavior.

### 3.2 Defect #2 — Second-Order Fold Coupling in `_build_nested_oof_ensemble`
- **Location**: `1_Source/models/cv_evaluator.py` (lines 214–305).
- **Finding**: Base-model predictions inside each CV fold `k` (`oof_hlr`, `oof_hgb`, `oof_rf`) never saw fold `k` during training. However, selecting the 3-scalar blend weights `(w1, w2, w3)` for outer fold `k` evaluated `oof_*[tr_idx]` (`folds != k`), where base models predicting fold `j != k` had fold `k` in their training set `{1..5} \ {j}`.
- **Impact & Resolution**: Held-out `val` and `test` sets are completely unaffected. For the validation winner `hybrid_ensemble__v3_expanded__v4_comb_ctx`, the selected blend weights `(0.34, 0.33, 0.33)` are practically identical to equal weighting `(1/3, 1/3, 1/3)`. `_build_nested_oof_ensemble` now explicitly documents this second-order coupling and computes `oof_equal_weight_pr_auc` (zero fold coupling) alongside `oof_pr_auc`.

### 3.3 Defect #3 — Cross-Source Repository-Tail Overlaps (`InferredBugs` vs `CommitPack`)
- **Finding**: `InferredBugs` uses bare repository names (`Aspnetcore`, `NPOI`, `ClosedXML`, `i18n`, `SimpleInjector`), whereas `CommitPack` uses `owner/repo`. Two tail pairs matched across `v3_expanded/train` and `v3_expanded/test` (`Aspnetcore` vs `aspnet/AspNetCore`, unrelated student JWT project vs Microsoft MVC framework, 4 test rows; and `antony-liu/npoi` vs `NPOI`, genuine fork vs upstream, different `.cs` files, 2 test rows — `0` rows in `v2_audited/test`).
- **Sensitivity Check on `v3_expanded/test` (`n=464` vs `n=458` excluding all `6` rows)**:
  - `hybrid_ensemble__v3_expanded__v4_comb_ctx`: Precision `0.7532 -> 0.7532`, Recall `0.2500 -> 0.2533`, PR-AUC `0.6704 -> 0.6706`.
  - `ast_hgb__v3_expanded__v4_comb_ctx`: Precision `0.8333 -> 0.8333`, Recall `0.2155 -> 0.2183`, PR-AUC `0.6607 -> 0.6617`.
  - `hybrid_ensemble__v3_expanded__v4_roslyn_ctx`: Precision `0.7500 -> 0.7500`, Recall `0.2457 -> 0.2489`, PR-AUC `0.6748 -> 0.6757`.
  - **Verdict**: Zero upward bias in reported test performance.

---

## 4. Reproducibility Audit

### 4.1 Deterministic Verification Results
- **Saved Artifact vs Saved Prediction CSV Check** (`v3_expanded/test`, `n=464`):
  - `hybrid_ensemble__v3_expanded__v4_comb_ctx`: `max_abs_diff = 0.00000000`
  - `ast_hgb__v3_expanded__v4_comb_ctx`: `max_abs_diff = 0.00000000`
  - `hybrid_ensemble__v3_expanded__v4_roslyn_ctx`: `max_abs_diff = 0.00000000`
- **Fresh In-Memory Retrain Determinism Check (`seed=42`, `combined_context`, `v3_expanded`)**:
  - `ast_hgb`: `val_max_diff = 0.00000000` (`AP = 0.664888`)
  - `ast_rf`: `val_max_diff = 0.00000000` (`AP = 0.667604`)
  - `hybrid_lr`: `val_max_diff = 0.00000000` (`AP = 0.650038`)
- **Experiment Metadata Audit**: All `50/50` `v4_*` records in `4_Build/experiments/exp_*.json` contain complete schema fields (`0` missing keys: `experiment_id`, `timestamp`, `model_name`, `model_version`, `dataset_version`, `training_config`, `random_seed`, `device`, `training_duration_seconds`, `validation_metrics`, `selected_threshold`, `artifact_path`, `cv_metrics`, `test_evaluation_status`).
- **Deterministic Regeneration of Pruned Artifacts**: Running `audit-dataset --dataset-version v1_original --seed 42` regenerated `2_Dataset/versions/v2_audited/` (`1,394` samples; `208` test IDs match saved `4_Build/predictions/v4_context_v2_audited/` predictions in exact order), and running `evaluate` on the frozen `v1_original` models restored `4_Build/reports/evaluation_report.json` (`4_Build/models/best_model/` preserved untouched).
- **Documented Reproducibility Gaps (Earlier Phases)**: Prior to this final audit, intermediate Phase 1–3 experiment JSONs (`exp_*_v1`/`v2`/`v3`), earlier Phase 1–3 report folders (`v2_audited/`, `v3_expanded/`, `v3_on_v2_test/`), and transformer training logs in `3_Temporal/logs/` had been pruned to save workspace clutter, while all `98` model weights and all prediction CSVs (`test_predictions_*.csv`) remained intact on disk. Reproducing the Phase 4 CV + validation comparison cleanly without overwriting saved artifacts is now directly supported by:

```bash
.venv/bin/python -m application.cli cv-experiments --dataset-version v3_expanded --seed 42 --no-save-artifacts
```

---

## 5. Statistical Evaluation & Repository-Clustered Uncertainty

Because multiple bug/clean pairs can originate from the same C# repository (`65` test repos in `v2_audited`, `142` in `v3_expanded`), treating individual samples as independent underestimates uncertainty. Alongside binomial **Wilson 95% CIs**, we computed **2,000-replicate repository-clustered bootstrap 95% CIs** (resampling whole repositories with replacement) and **paired cluster bootstrap** + **McNemar** comparisons.

### 5.1 Wilson vs Repository-Clustered 95% CIs (Frozen `P >= 0.80` Thresholds)

| Dataset | Model | Prec (Bugged) | Wilson 95% CI | Repo-Cluster 95% CI | Recall (Bugged) | Repo-Cluster Rec CI | PR-AUC | Repo-Cluster PR-AUC CI |
|---|---|---:|---|---|---|---|---:|---|
| `v3_test` (`n=464`, `142` repos) | `hybrid_ensemble` (`v4_comb_ctx`) | `0.7532` | `[0.6465, 0.8360]` | `[0.6736, 0.8334]` | `0.2500` | `[0.1721, 0.3280]` | `0.6704` | `[0.6233, 0.7193]` |
| `v3_test` (`n=464`, `142` repos) | `ast_hgb` (`v4_comb_ctx`) | `0.8333` | `[0.7197, 0.9069]` | `[0.7500, 0.9167]` | `0.2155` | `[0.1483, 0.2846]` | `0.6607` | `[0.6108, 0.7104]` |
| `v3_test` (`n=464`, `142` repos) | `hybrid_ensemble` (`v4_roslyn_ctx`) | `0.7500` | `[0.6422, 0.8337]` | `[0.6538, 0.8506]` | `0.2457` | `[0.1674, 0.3245]` | `0.6748` | `[0.6209, 0.7349]` |
| `v3_test` (`n=464`, `142` repos) | `hybrid_ensemble` (`v4_roslyn`) | `0.7500` | `[0.5893, 0.8625]` | `[0.6363, 0.8571]` | `0.1164` | `[0.0708, 0.1654]` | `0.6413` | `[0.5999, 0.6884]` |
| `v2_test` (`n=208`, `65` repos) | `hybrid_ensemble` (`v4_comb_ctx`) | `0.7419` | `[0.5675, 0.8630]` | `[0.6428, 0.8667]` | `0.2212` | `[0.1121, 0.3333]` | `0.6308` | `[0.5701, 0.6964]` |
| `v2_test` (`n=208`, `65` repos) | `ast_hgb` (`v4_comb_ctx`) | `0.8148` | `[0.6330, 0.9182]` | `[0.7096, 0.9311]` | `0.2115` | `[0.1122, 0.3069]` | `0.6277` | `[0.5581, 0.7001]` |

### 5.2 Paired Repository-Clustered Model Comparisons

| Comparison | Dataset (`Clusters`) | `ΔPR-AUC` (95% CI, `p`) | `ΔRecall` (95% CI, `p`) | `ΔF1` (95% CI, `p`) | `ΔPrecision` (95% CI, `p`) | McNemar `(n10, n01)` |
|---|---|---:|---:|---:|---:|---:|
| `roslyn_ctx` vs `roslyn_iso` (`hybrid_ensemble`) | `v3_test` (`142`) | `+0.0325` (`[-0.0127, 0.0812]`, `0.155`) | **`+0.1287`** (`[0.0644, 0.1983]`, `<0.001`) | **`+0.1671`** (`[0.0852, 0.2513]`, `<0.001`) | `+0.0002` (`[-0.1000, 0.1026]`, `0.995`) | `(34, 14)` |
| `comb_ctx` vs `enhanced_ast` (`hybrid_ensemble`) | `v3_test` (`142`) | **`+0.0342`** (`[0.0019, 0.0665]`, `0.037`) | **`+0.1148`** (`[0.0583, 0.1770]`, `<0.001`) | **`+0.1441`** (`[0.0748, 0.2213]`, `<0.001`) | `-0.0426` (`[-0.1559, 0.0643]`, `0.452`) | `(31, 15)` |
| `comb_ctx` vs `baseline_ast` (`hybrid_ensemble`) | `v3_test` (`142`) | `+0.0303` (`[-0.0048, 0.0629]`, `0.086`) | **`+0.1154`** (`[0.0575, 0.1805]`, `<0.001`) | **`+0.1461`** (`[0.0734, 0.2278]`, `<0.001`) | `-0.0250` (`[-0.1392, 0.0818]`, `0.690`) | `(33, 16)` |
| `ast_hgb` vs `ensemble` (`v4_comb_ctx`) | `v3_test` (`142`) | `-0.0110` (`[-0.0312, 0.0078]`, `0.264`) | **`-0.0341`** (`[-0.0664, -0.0041]`, `0.041`) | `-0.0323` (`[-0.0705, 0.0051]`, `0.088`) | **`+0.0806`** (`[0.0219, 0.1471]`, `0.007`) | `(13, 12)` |
| `roslyn_ctx` vs `roslyn_iso` (`hybrid_ensemble`) | `v2_test` (`65`) | `+0.0211` (`[-0.0214, 0.0632]`, `0.333`) | **`+0.0853`** (`[0.0286, 0.1500]`, `<0.001`) | **`+0.1154`** (`[0.0378, 0.2010]`, `<0.001`) | `+0.0658` (`[-0.0701, 0.2208]`, `0.338`) | `(10, 3)` |
| `comb_ctx` vs `enhanced_ast` (`hybrid_ensemble`) | `v2_test` (`65`) | **`+0.0433`** (`[0.0001, 0.0862]`, `0.049`) | **`+0.0565`** (`[0.0095, 0.1145]`, `0.030`) | **`+0.0724`** (`[0.0104, 0.1428]`, `0.016`) | `+0.0342` (`[-0.0844, 0.1606]`, `0.573`) | `(7, 2)` |

- **Statistical Interpretation**: Recall and F1 improvements from adding project/enclosing-file Roslyn context are statistically significant under 142-repo clustered bootstrapping (`p < 0.001` on `v3_expanded/test` and `p <= 0.03` vs `roslyn_iso`/`enhanced_ast` on `v2_audited/test`), and overall `PR-AUC` gain for `comb_ctx` over `enhanced_ast` is statistically significant (`p = 0.037` on `v3_test`, `p = 0.049` on `v2_test`). By contrast, `comb_ctx` vs `baseline_ast` `ΔPR-AUC` (`+0.0303`, `p = 0.086`) is marginal, and all 95% confidence intervals for precision overlap or extend near `[0.63, 0.75]` below `0.80`—confirming that `>= 80%` precision cannot be claimed as a statistical guarantee on unseen repositories.

---

## 6. Application Demonstration Audit (CLI & GUI)

1. **Snippet-Level Predictions**: Verified end-to-end via CLI (`application.cli predict`), Python API (`classify_csharp_code`), and Streamlit `Classify` view (`Classification`, `Bugged Probability`, `Clean Probability`, threshold, latency, syntax flag, calibration note, and non-locator disclaimer). Fixed `probability_calibrated` so only `ast_rf`, `pair_contrastive_lr`, and `baseline_svm` report train-calibrated sigmoid scores.
2. **Project-Aware `.csproj` / `.sln` Predictions**: Verified on `1_Source/tests/fixtures/sample_csharp_project/DemoApp.sln` (`CoreLib.csproj` + `ServiceApp.csproj`, `OrderService.cs`):
   - `RoslynAnalyzer` Release build succeeds with `0` errors (`Microsoft.CodeAnalysis.CSharp 4.14.0`, `308` `.NET 9` references).
   - Both CLI (`predict --project DemoApp.sln`) and the `Classify` view (via the new `Optional Project / Solution Context` expander + `Load Included DemoApp.sln Fixture` helper) resolve cross-project `IDisposable` factory calls, helper disposal, inherited nullable fields, and `IDisposable` class ownership.
3. **Graceful Missing-Dependency & Error Handling**:
   - Unresolved NuGet reference `ThirdParty.MockOrm (2.1.0)` in `ServiceApp.csproj` is explicitly captured in `project_context.unresolved_packages` and surfaced as a warning without crashing inference.
   - Missing `.csproj`/`.sln` paths trigger `status = "missing_project_path"` with a clear warning and clean fallback to snippet-level classification.
   - Selecting a snippet-only model alongside a project path returns `status = "ignored_by_snippet_model"` with guidance to choose a context-aware model (`v4_comb_ctx` / `v4_roslyn_ctx`).
4. **All 5 GUI Views**: `Classify`, `Training`, `Evaluation` (now passing `build_context_list_for_dataframe` for context-aware models and resolving `v4_*` report charts), `Dataset Inspection`, and `Models` (`98/98` models `Available`) execute cleanly in automated Streamlit `AppTest` and live local headless verification with zero emojis.
