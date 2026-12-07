# `v7.0.0` Diagnostic Audit and Next Research Direction — CISE Project 2

## 1. Executive Summary

This read-only diagnostic audit evaluates **CISE Project 2 `v7.0.0`** (`v7_lo_N_20261207_124708`) without modifying any preserved datasets, models, evaluation sets, or detector source code. Re-scoring through the frozen model bundle reproduces the exact locked unseen real-world holdout (`real_world_eval_v7.0.0`, `n = 520` across `16` active repositories, `100.00%` coverage):

- **Precision (`BUG`):** **`48.53%`** (`0.4853`, 95% CI `[0.4247, 0.5455]`) — target `>= 75%` **NOT MET**
- **Accuracy:** **`52.69%`** (`0.5269`, 95% CI `[0.4827, 0.5731]`) — target `>= 75%` **NOT MET**
- **Recall (`BUG`):** **`55.46%`** (`132/238`, 95% CI `[0.4937, 0.6203]`) — `>= 50%` **MET**
- **Coverage:** **`100.00%`** (`520/520`, `0` `UNCERTAIN`) — **MET**
- **Confusion Matrix & Discrimination:** `TN = 142`, `FP = 140`, `FN = 106`, `TP = 132` (`FPR = 49.65%`, `Specificity = 50.35%`, `F1 = 51.76%`, `ROC-AUC = 0.5370`, `PR-AUC = 0.4946`).

**Active Configuration Discrepancy Confirmed:** Inspection of [active_config.json](file:///Users/stefanapopa/Documents/8)%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2/4_AppBuild/Config/active_config.json), [manifest.json](file:///Users/stefanapopa/Documents/8)%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2/4_AppBuild/Models/v7/v7_lo_N_20261207_124708/manifest.json), and [v7_experiments.py](file:///Users/stefanapopa/Documents/8)%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2/2_SourceCode/bug_detector/ml/v7_experiments.py) confirms that champion `v7_lo_N_20261207_124708` (`V7_E10`) runs with **`calibration_method = "none"`** (several root/summary docs erroneously stated `"isotonic"`), **`defect_specialists = None`** (generalist `V7_E6` beat stacked specialists `V7_E8` on `dev`), and its sole promoted hybrid rule (`CS_DEREF_IN_NULL_BRANCH`) fired **`0` times** across all `1,675` samples in `independent_test` (`892`), `hard_negative_test` (`263`), and `real_world_eval_v7.0.0` (`520`). In production evaluation, the `v7.0.0` champion therefore behaves identically to an **uncalibrated `LogisticRegression` linear classifier** over `732` features at threshold `0.48`.

**Principal Reasons Generalization Fails:**
1. **Near-twin collapse on commit-mined pairs:** The classifier assigns the exact same verdict to **`86.13%`** (`205/238`) of `real_world_eval_v7.0.0` pre/post-fix twins and **`92.54%`** (`310/335`) of `independent_test` GitHub twins.
2. **Commit-level and diff-regex label noise:** `86.77%` of `v7.0.0` and `100%` of `real_world_eval_v7.0.0` `BUG` labels are commit-inferred rather than method-verified; multi-method commits (`46.2%` of `rw7`), UI/XAML commits (`25.2%` of `rw7`), and permissive regexes inject non-defects and miscategorized fixes.
3. **Semantic starvation in dataset extraction:** `100%` of `v7.0.0` (`4,540`) and `rw7` (`520`) samples were analyzed in isolated `bcl_semantic_file` mode without MSBuild project context (`75.8%–79.7%` contain unresolved `IErrorTypeSymbol` types; `CA2000`/`CA2213`/`CS4014` never fired).
4. **Source-style shortcuts & constant feature bias:** `github_post_fix` averages `p(BUG) = 0.4944` vs `0.4210–0.4242` for test-backed clean methods — showing the model distinguishes commit-touched methods from clean-repo style rather than bug presence from fix correctness.
5. **Specialist topic-detection illusion:** Category specialists learn *category vocabulary* (`await`, `using`, `try`, `.Length`) that also appears in fixed code, ranking below random (`0.4812–0.4932` ROC-AUC) against pair-matched post-fix twins in 5 of 6 categories (`RESOURCE_LEAK` is the lone exception).

**Recommended Next Research Direction:** Stop training broad binary classifiers over commit-mined near-twins; pivot to a **narrow, MSBuild-compiled, span-anchored hybrid detector targeting `RESOURCE_LEAK` and `NULL_DEREFERENCE`**, combining deterministic Roslyn/`NetAnalyzers`/DFG rules with ML false-positive filtering validated on a manually adjudicated benchmark (without pre-assuming `>= 75%` will be reached).

---

## 2. Root-Cause Analysis (Confirmed Findings Ranked by Impact)

| Rank | Root Cause | Quantified Diagnostic Evidence | Impact on Unseen Generalization |
| :---: | --- | --- | --- |
| **1** | **Near-Twin Collapse on Commit-Mined Methods** | `91.54%` (`476/520`) of `rw7` and `88.12%` (`786/892`) of `independent_test` are pre/post-fix pairs (median `5–6` changed lines; median `732`-dim cosine `0.9759–0.9836`). Same verdict on **`86.13%`** (`205/238`: `113 BUG->BUG`, `92 CLEAN->CLEAN`) in `rw7` (`mean Δp = +0.0071`). | Caps `github_post_fix` specificity near `1 - Recall` (`46.64%` on `rw7`, `41.79%` on `independent_test`), bounding binary accuracy/precision near ~`50%`. |
| **2** | **Commit-Level & Diff-Regex Label Noise** | `86.77%` (`1,555/1,792`) of `v7` `BUG`s & `100%` (`238/238`) of `rw7` `BUG`s are commit-inferred; `0%` of `post_fix` methods independently verified `CLEAN`; `46.2%` of `rw7` & `37.8%` of `v7` GitHub `BUG`s are in multi-method commits; `19.2%` `NULL`, `38.9%` `ASYNC`, `72.7%` `RESOURCE_LEAK` GitHub pairs on `rw7` fail stricter code-diff checks. | Trains and tests on unrelated refactoring/feature diffs, UI tweaks, and unaffected sibling methods modified in bug-fix commits. |
| **3** | **MSBuild & Semantic Context Starvation** | `4,540/4,540` `v7` and `520/520` `rw7` samples used `bcl_semantic_file` (`0` via MSBuild); `79.7%` (`v7`) and `75.8%` (`rw7`) contain `IErrorTypeSymbol` unresolved types; `CA2000`, `CA2213`, and `CS4014` are `0` on `100%` of samples. On `rw7`, FPR rises from **`36.51%`** (`unresolved = 0`) to **`66.07%`** (`unresolved >= 0.50`). | Disables the strongest `.NET` inter-type and analyzer signals during supervised training and unseen benchmark evaluation. |
| **4** | **Source-Origin Shortcuts & Linear Artifacts** | On `rw7`, `github_post_fix` (`mean_p = 0.4944`, `53.36%` `BUG`) tracks `github_bugfix_commit` (`0.5016`, `55.46%`) while `verified_hard_negative` (`0.4242`, `28.57%`) sits far lower. Top LR coefficients rely on repo API tokens (`View -1.6675`, `GC.KeepAlive -1.6194`, `out +0.9654`, `1 ; +0.7947`). | Model over-fires on normal repo code containing UI/LINQ/generic tokens and misclassifies trivial 4-line constructors (`Cursor()` -> `0.7625`). |
| **5** | **Defect Specialist Topic-Detection Illusion** | On `dev` OOF, specialists improve `cat vs ALL CLEAN` ROC (`ASYNC` `0.8312`, `BOUNDARY` `0.7058`) yet fall **below random** (`0.4812–0.4932`) against pair-matched fixes on 5/6 categories; only `RESOURCE_LEAK` shows genuine pre/post signal (`dev` generalist pair ROC `0.7240`, rank `81.0%`). | Adding specialist scores measures domain vocabulary rather than whether a bug guard is missing, explaining why `V7_E8` trailed `V7_E6`. |

---

## 3. Dataset Label Reliability Findings

### 3.1 Label Provenance & Verification Depth

Measured via [v7_audit.py](file:///Users/stefanapopa/Documents/8)%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2/2_SourceCode/bug_detector/diagnostics/v7_audit.py):

| Metric | `v7.0.0` (`n = 4,540`, `323` repos) | `real_world_eval_v7.0.0` (`n = 520`, `16` active repos) |
| --- | ---: | ---: |
| Method-level static-analyzer verified `BUG` (`inferredbugs_infersharp`) | `237` (`13.23%` of BUGs) | **`0`** (`0.00%`) |
| Commit-inferred `BUG` (`github_bugfix_commit`) | `1,555` (**`86.77%`** of BUGs) | **`238`** (**`100.00%`** of BUGs) |
| Unverified post-fix `CLEAN` (`inferredbugs_post_fix` + `github_post_fix`) | `1,792` (`65.21%` of CLEAN) | `238` (**`84.40%`** of CLEAN) |
| Test-backed `CLEAN` (`verified_ordinary_clean` + `verified_hard_negative`) | `956` (`34.79%` of CLEAN) | `44` (`15.60%` of CLEAN, from `3` repos) |
| GitHub `BUG`s in multi-method commits (`>= 2` methods in same commit) | `588 / 1,555` (**`37.8%`** across `262/1,229` commits) | `110 / 238` (**`46.2%`** across `48/176` commits) |
| UI / XAML / Form / Window `BUG` methods | `257 / 1,792` (`14.3%`) | `60 / 238` (**`25.2%`**) |

### 3.2 Cohort Skew in `real_world_eval_v7.0.0`
- Of the `25` locked unseen MSBuild repositories in [real_world_eval_v7_repos_manifest.json](file:///Users/stefanapopa/Documents/8)%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2/1_Database/Datasets/v7/real_world_eval_v7_repos_manifest.json), `18` had `test_files = 0`. Nine of the `25` yielded `0` valid pairs under strict filtering, leaving `16` active repos (heavy Windows desktop/UI representation) and only `3` repos contributing the `44` test-backed clean methods (`verified_ordinary_clean` `23`, `verified_hard_negative` `21`).

### 3.3 Quantified Diff-Regex & Labeling Noise
Despite fixing the `\bif\s*\(` bug in `v6`, non-comment diff inspection reveals residual regex and categorization noise inside `v7.0.0` and `real_world_eval_v7.0.0`:

- **`NULL_DEREFERENCE` (`filters.py` `STRICT_NULL_GUARD_DIFF_RE`):** Matches bare `\bnull\b` anywhere in added lines (comments, XML docs, string descriptions, or passing `null` as a call argument).
  - **`v7.0.0` GitHub (`n = 564`):** `459` (`81.4%`) add a real null check (`== null`, `!= null`, `is null`, `?.`, `??`, etc.); **`105` (`18.6%`)** add **no** null check in code. (`InferredBugs`: `90/104 = 86.5%` true null checks.)
  - **`rw7` GitHub (`n = 73`):** `59` (`80.8%`) real null check; **`14` (`19.2%`)** add no null check.
- **`ASYNC_CONCURRENCY_DEFECT`:** Regex matches `\bawait\s+` in added lines even when the before-version already awaited on that line (e.g., changing URL args inside `await RequestWebDataAsync(...)` or deleting/changing CLI strings in `await StartInCmd(...)`).
  - **`v7.0.0` (`n = 99`):** `64` (`64.6%`) introduce a new concurrency construct; **`22` (`22.2%`)** only edited an existing `await` call; `13` (`13.1%`) came from message keywords alone.
  - **`rw7` (`n = 18`):** only `8` (`44.4%`) introduce a new concurrency construct; **`7` (`38.9%`)** only edited an existing `await` line.
- **`RESOURCE_LEAK`:** Regex matches `\busing\b` in any added/re-indented line even when `using` already existed and its brace scope shifted.
  - **`v7.0.0` GitHub (`n = 98`):** only **`39` (`39.8%`)** show a net increase in `using`/`Dispose`/`DisposeAsync`/`Close` in non-comment added vs removed code (`59` = `60.2%` do not), whereas **`InferredBugs` (`n = 104`) achieves `88/104` (`84.6%`)** net disposal increase.
  - **`rw7` (`n = 11`):** only **`3 / 11` (`27.3%`)** show a net increase in disposal operations!
- **`LOGIC_OR_CORRECTNESS_DEFECT`:** Represents `100%` of the `95` `unspecific_non_defect_diff` cases in `rw7` (and `495/517` `logic_or_msg_only_diff` in `v7.0.0`), mixing genuine off-by-one/logic fixes (`if (value > 0)` -> `>= 0`) with feature additions (`radioSpanish`, new config rules, command strings).
- **Residual Non-Production Paths (`v7.0.0`):** `NON_PRODUCTION_PATH_RE` missed compound words like `TestHarness` and `MainDemo`, leaving `TestHarness/NativeAotChecker/Endpoints/EventStream/EventStreamEndpoint.cs` (`FastEndpoints/FastEndpoints`), `src/MainDemo.Wpf/...` (`MaterialDesignInXamlToolkit`), and `Example2/FactoryMethodPatternExample2.cs` (`Unity-Design-Pattern`), while `Benchmark`/`Mock`/`Fake` hits mostly belong to production code inside libraries like `dotnet/BenchmarkDotNet`, `devlooped/moq`, and `bchavez/Bogus`.

### 3.4 Direct Manual Diff Audit (`18` Stratified `rw7` Pairs + `7` `InferredBugs` Pairs)

| Sample ID | Method & Category | Observed Diff Summary | Observability & Label Verdict | `v7` Output |
| --- | --- | --- | --- | --- |
| `rwe7__gh_cobbr_Covenant_71261d3265_756949_0_bug` | `DbInitializer.InitializeThemes` (`ASYNC`) | Adds Standard/Dark DB seed blocks (`+await SaveChangesAsync()`) | Feature/seed expansion; **NOT a concurrency defect** | `0.3808 -> 0.3886` (`C->C`) |
| `rwe7__gh_ramjke_Translumo_e084ef28b6_97c20d_1_bug` | `GoogleTranslator.TranslateTextInternal` (`ASYNC`) | Changes Google Translate GET query to POST (`await` already existed) | External API protocol change; **mislabeled ASYNC** | `0.5971 -> 0.4494` (`B->C`) |
| `rwe7__gh_rayenghanmi_RyTuneX_7555337fad_ab16d3_0_bug` | `RemoveTempFiles` (`ASYNC`) | Edits batch `del`/`rd` paths on existing `await` lines | OS script cleanup bug; **mislabeled ASYNC; invisible statically** | `0.6884 -> 0.6886` (`B->B`) |
| `rwe7__gh_aaubry_YamlDotNet_10ba29c171_1b25a2_0_bug` | `Parser.ParseFlowSequenceEntry` (`BOUNDARY`) | Handles trailing YAML flow mapping key error (`SemanticErrorException`) | Spec semantics (`class`/parser state required); **not boundary index** | `0.4127 -> 0.4975` (`C->B`) |
| `rwe7__gh_cobbr_Covenant_d315bbfa5a_df650c_0_bug` | `CovenantService.InteractGrunt` (`BOUNDARY`) | Adds CLI `/label:val` parsing (`IndexOf` check vs naive `Substring`) | Domain CLI feature/edge-case; class/input format required | `0.4079 -> 0.4828` (`C->B`) |
| `rwe7__gh_nomi-san_parsec-vdd_907b73a1e5_cf3754_0_bug` | `Tray.OptionsCheck` (`BOUNDARY`) | Stores `-1` if `MI_RestoreDisplays` unchecked | UI checkbox state logic; **no bounds defect** | `0.3090 -> 0.4637` (`C->C`) |
| `rwe7__gh_aaubry_YamlDotNet_140e573f57_64462e_0_bug` | `MergingParser.MergingParser` (`EXCEPTION`) | Adds `if (maxParsingEvents <= 0) throw ArgumentOutOfRangeException` | Caller contract validation (`maxParsingEvents`); invisible locally | `0.3938 -> 0.3432` (`C->C`) |
| `rwe7__gh_hellzerg_optimizer_a0d3c34c68_15aaba_0_bug` | `MainForm.MainForm` (`EXCEPTION`) | Adds `if (LanguageCode.ES) radioSpanish.Checked = true;` | **UI translation option added; NOT a defect** | `0.6385 -> 0.6376` (`B->B`) |
| `rwe7__gh_ramjke_Translumo_d93a935c48_a9a3b4_0_bug` | `RemoveCachedEngine` (`EXCEPTION`) | Wraps `disposableEngine.Dispose()` in `try/catch` logger | Defensive exception hardening; callee failure unobservable | `0.4258 -> 0.4707` (`C->C`) |
| `rwe7__gh_aaubry_YamlDotNet_22fac6543a_1b25a2_0_bug` | `Parser.ParseNode` (`LOGIC`) | Guards `!(scanner.Current is FlowMappingEnd)` before peeking | Grammar/state-machine semantics; multi-class context | `0.3843 -> 0.4002` (`C->C`) |
| `rwe7__gh_openhardwaremonitor_..._bf8d491ef2_...` | `NvidiaGPU.NvidiaGPU` (`LOGIC`) | Changes `if (value > 0)` to `if (value >= 0)` for `0` RPM fan | Domain hardware invariant; cannot be inferred from syntax alone | `0.4909 -> 0.4739` (`B->C`) |
| `rwe7__gh_seerge_g-helper_b3209f1614_90bf4c_1_bug` | `Aura.DetectBacklightType` (`LOGIC`) | Adds `hasRearStrip = (feat1 & FEAT1_REARGLOW) != 0;` | Missing hardware feature flag; invisible statically | `0.5400 -> 0.5406` (`B->B`) |
| `rwe7__gh_aaubry_YamlDotNet_063bcc0320_a785a7_0_bug` | `TypeAssigningEventEmitter.Emit` (`NULL`) | Quotes scalar strings equal to `"null"` (`ResolvesToNull`) | Serialization semantics bug; **NOT a NullReferenceException** | `0.4012 -> 0.3880` (`C->C`) |
| `rwe7__gh_cobbr_Covenant_d315bbfa5a_df650c_1_bug` | `CovenantService.ParseParametersIntoTask` (`NULL`) | Guards `option = FirstOrDefault(...)` with `if (option != null)` | **GENUINE method-local `NULL_DEREFERENCE`**, yet `rule=[]`! | `0.6264 -> 0.6071` (`B->B`) |
| `rwe7__gh_rayenghanmi_RyTuneX_7c31bf574d_56db56_0_bug` | `OptimizationOptions.GetInstalledApps` (`NULL`) | Adds `ExtractIconEx(..., null, 1)` fallback icon | Feature + GDI leak; **mislabeled NULL via `null` arg** | `0.7658 -> 0.6310` (`B->B`) |
| `rwe7__gh_cobbr_Covenant_1073c49be7_e96e3c_0_bug` | `HttpListenerController.Route` (`RESOURCE_LEAK`) | Removes unused local `using (StreamReader reader = ...)` (`GET`/`POST` refactor) | **Re-indented/removed dead branch; NOT a resource leak** | `0.3741 -> 0.4560` (`C->C`) |
| `rwe7__gh_openhardwaremonitor_..._dcfa8ef3f9_...` | `HttpServer.ServeResourceFile` (`RESOURCE_LEAK`) | Moves `response.Close()` inside `try` + adds `output.Flush()` & `catch` | Close ordering / exception safety (`response.Close()` existed before) | `0.1976 -> 0.2310` (`C->C`) |
| `rwe7__gh_rayenghanmi_RyTuneX_c55ff7cee9_245a4a_0_bug` | `HomePage.GetGpuUsageFromCache` (`RESOURCE_LEAK`) | Adds periodic counter cache refresh (`if (Count == 0 \|\| ...)`) | Feature/cache invalidation; **NOT a resource leak** | `0.4907 -> 0.5688` (`B->B`) |
| *IB* `v7.0.0__ib_Native.Framework_1_bug` | `CqApi.GetGroupList` (`RESOURCE_LEAK`) | Wraps un-disposed `new BinaryReader(new MemoryStream(...))` in `using (...)` | **GENUINE method-local `RESOURCE_LEAK`** (`CS_LOCAL_RESOURCE_LEAK` fired pre, cleared post!) | `0.6048 -> 0.3163` (`B->C`) |
| *IB* `v7.0.0__ib_AsmResolver_9_bug` | `AssemblyReference.Resolve` (`NULL`) | Adds `if (NETHeader == null) return null;` before `NETHeader.MetaDataResolver` | **Class-field null invariant** (`NETHeader` set elsewhere) | `0.7273 -> 0.6794` (`B->B`) |
| *IB* `v7.0.0__ib_AM2RLauncher_3_bug` | `HelperMethods.IsConnectedToInternet` (`RESOURCE_LEAK`) | Restores synchronous `WebRequest.Create(...).GetResponse()` over commented TODO | **Post-fix regression/noise** in `InferredBugs` commit | `0.3062 -> 0.2941` (`C->C`) |
| *IB* `v7.0.0__ib_opencensus-csharp_1_bug` | `CurrentStatsState.Set` (`ASYNC`) | Wraps field check `this.isRead` in `lock (this.lck)` | **Class-level thread safety**, unobservable from single method in isolation | `0.4241 -> 0.4332` (`C->C`) |

**Key Takeaway from Manual Audit:** Across the `18` deterministically sampled `rw7` GitHub pairs, **`8 / 18` (`44.4%`)** are not code defects (or are mislabeled features/UI additions), **`9 / 18` (`50.0%`)** require external spec/domain/parser/driver/callee context, and only **`1 / 18` (`5.6%`)** (`ParseParametersIntoTask`: `var option = ...FirstOrDefault(...); option.Value = ...;`) is a clean, textbook method-local bug — and notice that existing Roslyn rules missed it (`rules_bug = []`) because `DefectPatternExtractor.cs` checks `FirstOrDefault` -> `.` across specific patterns or missed `option` type resolution!

### 3.5 Confirmed Findings vs. Hypotheses Requiring Verification

- **Confirmed Findings:**
  1. `100%` of `rw7` (`238/238`) and `86.77%` of `v7.0.0` (`1,555/1,792`) `BUG` labels originate from commit-level heuristics; `0%` of `post_fix` (`CLEAN`) samples were verified defect-free.
  2. Regex-classification noise affects `19.2%` of `rw7` `NULL`, `38.9%` of `rw7` `ASYNC`, and `72.7%` of `rw7` `RESOURCE_LEAK` pairs, while `46.2%` of `rw7` GitHub `BUG`s come from multi-method commits and `25.2%` come from UI/XAML/Form/Window files.
  3. Manual audit of `18` `rw7` pairs confirms only `1/18` (`5.6%`) is an unambiguous method-local defect.
- **Hypotheses Requiring Further Verification:**
  1. **H1:** What exact fraction of `v7.0.0` `github_bugfix_commit` pairs (`n = 1,555`) represent untouched companion methods inside multi-method commits (`37.8%` pool) cannot be measured statically without reading full commit diffs + caller graphs for all `1,229` commits.
  2. **H2:** Whether fixing the `FirstOrDefault` + Roslyn `SemanticModel` variable-nullability rule on `ParseParametersIntoTask`-style bugs materially increases recall under full MSBuild compilation has not yet been tested at scale.

---

## 4. Detailed Error Analysis

### 4.1 False Positives & False Negatives by Source and Defect Category

| Slice | `independent_test` (`n = 892`, `69` repos) | `real_world_eval_v7.0.0` (`n = 520`, `16` repos) |
| --- | --- | --- |
| Overall Confusion Matrix / Acc / Prec / Rec | `[[225, 274], [161, 232]]`, Acc `51.23%`, Prec `45.85%`, Rec `59.03%` | `[[142, 140], [106, 132]]`, Acc `52.69%`, Prec `48.53%`, Rec `55.46%` |
| **FP by `label_source` (`FPR`):** | | |
| `github_post_fix` | `195 / 335` (**`58.21%`**) | `127 / 238` (**`53.36%`**) |
| `inferredbugs_post_fix` | `23 / 58` (`39.66%`) | — |
| `verified_hard_negative` | `25 / 46` (`54.35%`) | `6 / 21` (`28.57%`) |
| `verified_ordinary_clean` | `31 / 60` (`51.67%`) | `7 / 23` (`30.43%`) |
| **FP by Paired Defect Category (`FPR` on `*_post_fix`):** | | |
| `ASYNC_CONCURRENCY_DEFECT` | `26 / 32` (`81.25%`) | `15 / 18` (`83.33%`) |
| `BOUNDARY_OR_INDEX_ERROR` | `20 / 33` (`60.61%`) | `15 / 20` (`75.00%`) |
| `NULL_DEREFERENCE` | `83 / 141` (`58.87%`) | `45 / 73` (`61.64%`) |
| `EXCEPTION_HANDLING` | `27 / 38` (`71.05%`) | `20 / 40` (`50.00%`) |
| `LOGIC_OR_CORRECTNESS_DEFECT` | `49 / 100` (`49.00%`) | `31 / 76` (`40.79%`) |
| `RESOURCE_LEAK` | `13 / 49` (**`26.53%`**) | `1 / 11` (**`9.09%`**) |
| **FN by Defect Category (`FNR` = `1 - Recall`):** | | |
| `ASYNC_CONCURRENCY_DEFECT` | `6 / 32` (`18.75%`) | `4 / 18` (`22.22%`) |
| `NULL_DEREFERENCE` | `61 / 141` (`43.26%`) | `23 / 73` (`31.51%`) |
| `BOUNDARY_OR_INDEX_ERROR` | `13 / 33` (`39.39%`) | `8 / 20` (`40.00%`) |
| `EXCEPTION_HANDLING` | `11 / 38` (`28.95%`) | `20 / 40` (`50.00%`) |
| `LOGIC_OR_CORRECTNESS_DEFECT` | `44 / 100` (`44.00%`) | `44 / 76` (`57.89%`) |
| `RESOURCE_LEAK` | `21 / 49` (`42.86%`) | `7 / 11` (**`63.64%`**) |

### 4.2 Repository Error Concentration (Systemic, Not Outlier-Driven)
- **`real_world_eval_v7.0.0` (`16` repos, `246` errors):** Every single repository falls in a narrow accuracy band (**`44.12%`** in `bloxstraplabs/bloxstrap` to **`62.50%`** in `aaubry/YamlDotNet`, macro repo Acc `51.72%`). Top-3 repos by errors (`EverythingToolbar` `25/48`, `GalaxyBudsClient` `25/58`, `YamlDotNet` `24/64`) represent `30.1%` of errors on `32.7%` of samples; top-5 represent `48.4%` of errors on `50.4%` of samples.
- **`independent_test` (`69` repos, `435` errors):** Top-3 repos (`FluentTerminal` `23/40`, `1Remote` `20/40`, `Notepads` `19/36`) represent `14.3%` of errors on `13.0%` of samples; top-5 represent `22.8%` of errors. Error rate is uniform across repositories.

### 4.3 Error Patterns by Method Size & Complexity (`real_world_eval_v7.0.0`)

| Metric & Bucket | `n` (`bug` / `clean`) | Accuracy | Precision | FPR | FNR |
| --- | --- | ---: | ---: | ---: | ---: |
| `struct_logical_loc [0, 10)` | `93` (`42 / 51`) | `60.22%` | `54.72%` | `47.06%` | `30.95%` |
| `struct_logical_loc [10, 25)` | `197` (`91 / 106`) | `54.31%` | `50.53%` | `44.34%` | `47.25%` |
| `struct_logical_loc [25, 60)` | `129` (`58 / 71`) | `50.39%` | `45.16%` | `47.89%` | `51.72%` |
| **`struct_logical_loc >= 60`** | **`101` (`47 / 54`)** | **`45.54%`** | **`43.55%`** | **`64.81%`** | **`42.55%`** |
| `struct_cyclomatic_complexity [0, 3)` | `141` (`69 / 72`) | `56.03%` | `53.93%` | `56.94%` | `30.43%` |
| `struct_cyclomatic_complexity [3, 7)` | `204` (`89 / 115`) | `53.92%` | `47.25%` | `41.74%` | `51.69%` |
| `struct_cyclomatic_complexity [7, 15)` | `93` (`41 / 52`) | `49.46%` | `41.67%` | `40.38%` | `63.41%` |
| **`struct_cyclomatic_complexity >= 15`** | **`82` (`39 / 43`)** | **`47.56%`** | **`46.43%`** | **`69.77%`** | **`33.33%`** |

Long/complex methods incur **~65–70% FPR** (`45.5–47.6%` accuracy), because more branches, tokens, and `IErrorTypeSymbol` calls push the linear logit positively. Meanwhile, tiny clean methods (`Cursor() { Line = 1; }`, `LOC = 4`) still trigger extreme FPs (`p = 0.7625`) due to L2-normalized TF-IDF amplification (`lex_tok_tfidf::1 ; = +1.0462`) combined with four redundant `1.0` constant availability flags (`cfg_available`, `cfg_succeeded`, `dfg_available`, `dfg_succeeded`, contributing `+0.3576 * 4 = +1.4304`).

### 4.4 Semantic Completeness, Unresolved Symbols, and XML Fallback
- **Zero MSBuild Coverage in Dataset Samples:** `100%` of `v7.0.0` (`4,540`) and `real_world_eval_v7.0.0` (`520`) methods have `sem_semantic_level_code = 1.0` (`bcl_semantic_file`). Mean `unresolved_symbol_ratio` is `0.2527` (`dev`), `0.2416` (`independent_test`), and `0.2835` (`rw7`), with `IErrorTypeSymbol` present in `79.7%` (`v7.0.0`) and `75.8%` (`rw7`).
- **Analyzer Dead Features:** Across `4,540` `v7.0.0` methods, `sem_ca2000_count = 0`, `sem_ca2213_count = 0`, `sem_cs4014_unawaited_count = 0`, `sem_cs0162_unreachable_count = 1`, `sem_ca2200_count = 5`, `sem_net_analyzer_reliability_count = 19` (`0.4%`). In `LR`, `sem_ca2000_count`, `sem_ca2213_count`, and `sem_cs4014_unawaited_count` learned `0.0000` weights.
- **Unresolved Ratio vs. Error Rate (`rw7`):** As `unresolved_symbol_ratio` rises from `0.0` (`n = 114`) -> `(0, 0.25)` (`146`) -> `[0.25, 0.50)` (`153`) -> `>= 0.50` (`107`), **FPR monotonically climbs `36.51% -> 46.25% -> 51.81% -> 66.07%`** (`FNR` drops `58.82% -> 46.97% -> 42.86% -> 29.41%`, i.e., missing external types push predictions toward `BUG`!).
- **MSBuild Solution/Project Benchmark (`msbuild_semantic_benchmark_v7.json`):** `5/6` loaded via `MSBuildWorkspace` (`SampleSolution.sln` `unresolved = 0.0`, `videoduplicatefinder` `0.0081`, `1Remote` `0.1262`, `clashN` `0.1387`, `Notepads` `0.2305`), while `0xd4d/dnlib` fell back to `project_xml_fallback_partial_semantic` (`msbuild_loaded = false`, `unresolved = 0.1499`). Partial semantic mode on real repos still had `12.6%–23.0%` unresolved symbols because NuGet/WPF/WinRT packages were not restored or Windows Desktop targeting ran on macOS.

### 4.5 Disproportionate `BUG` Predictions on Clean Methods & Source Shift
- On `rw7`, the classifier predicts `BUG` on `52.31%` (`272/520`) of samples (vs `45.77%` ground-truth positive rate).
- **Source Shift Revealed:**
  - `github_bugfix_commit` (`n=238`): `mean p = 0.5016`, `pred_BUG = 55.46%`
  - `github_post_fix` (`n=238`): `mean p = 0.4944`, `pred_BUG = 53.36%` (`gap = 0.0072`)
  - `verified_hard_negative` (`n=21`): `mean p = 0.4242`, `pred_BUG = 28.57%`
  - `verified_ordinary_clean` (`n=23`): `mean p = 0.4210`, `pred_BUG = 30.43%`
- On `independent_test` (`n = 892`), test-backed clean methods even get `54.35%` (`hard_negative`) and `51.67%` (`ordinary_clean`) predicted-`BUG` rates vs `57.91%` for `github_bugfix_commit`, demonstrating severe cross-repo instability.

### 4.6 Defect-Specific Classifiers vs. Generalist (`dev` 5-Fold Grouped CV)

Audit run strictly on `v7.0.0` `dev` (`3,385` methods across `242` repos — never touching `rw7`):

| Category | `dev` Pairs | `cat BUG vs ALL CLEAN` ROC (`Gen` vs `Spec`) | `cat BUG vs PAIR FIX` ROC (`Gen` vs `Spec`) | Pair Rank `P(p_bug > p_fix)` (`Gen` vs `Spec`) |
| --- | ---: | ---: | ---: | ---: |
| `RESOURCE_LEAK` | `153` | `0.6052` vs **`0.7447`** | **`0.7240`** vs `0.5788` | **`81.0%`** vs `64.1%` |
| `NULL_DEREFERENCE` | `527` | `0.5601` vs **`0.6034`** | **`0.5292`** vs `0.4812` | **`57.5%`** vs `46.7%` |
| `BOUNDARY_OR_INDEX_ERROR` | `141` | `0.5562` vs **`0.7058`** | **`0.5026`** vs `0.4833` | **`51.8%`** vs `36.9%` |
| `ASYNC_CONCURRENCY_DEFECT` | `74` | `0.5953` vs **`0.8312`** | `0.4843` vs `0.4932` | **`45.9%`** vs `43.2%` |
| `EXCEPTION_HANDLING` | `87` | **`0.5320`** vs `0.5225` | **`0.5188`** vs `0.4856` | **`56.3%`** vs `49.4%` |
| `LOGIC_OR_CORRECTNESS_DEFECT` | `417` | `0.5615` vs **`0.6321`** | **`0.5160`** vs `0.4908` | **`56.6%`** vs `40.0%` |

**Finding:** Specialists detect *domain vocabulary* (`cat vs CLEAN` ROC up to `0.8312`), which misleads the `cat vs ALL CLEAN` evaluation. When tested against the **fixed twin of the exact same method (`cat BUG vs cat post_fix`)**, the `ExtraTrees` specialists score **`< 0.50` ROC-AUC on 5 of 6 categories**, trailing even the linear generalist on every single category's pairwise ranking accuracy.

### 4.7 Missing Information in Existing Artifacts
1. **Commit messages not persisted in SQLite (`dataset_samples`):** `bug_fix_reference` only stores the commit URL (`https://github.com/.../commit/<sha>`), preventing automated re-audits of commit-message keywords without re-reading `.git` mirrors.
2. **No MSBuild-compiled dataset samples:** Because all `v7.0.0` & `rw7` records came from isolated file/snippet strings, we cannot empirically measure how full MSBuild compilation or XML fallback impacts model FP/FN rates on dataset methods (only telemetry on the `6`-target benchmark exists).
3. **No per-sample AST-diff or manual observability tags:** Existing artifacts cannot separate "wrong method in commit" from "method-local defect with weak features" without manual diff inspection.
4. **Rule-level span vs method alignment:** `deterministic_findings` on a pair may fire on an *unchanged line elsewhere in the method* (`both=12` for `CS_NULLABLE_FLOW_DEREF` on `rw7`), because method-level records do not check whether the diff modified the line cited by the deterministic finding.

---

## 5. Near-Twin Analysis

### 5.1 Pre-Fix / Post-Fix Pair Metrics (`independent_test` vs. `real_world_eval_v7.0.0`)

| Metric | `v7.0.0` `independent_test` | `real_world_eval_v7.0.0` |
| --- | ---: | ---: |
| Complete pairs (`paired %` of split) | `393` (`786/892 = 88.12%`) | `238` (`476/520 = 91.54%`) |
| `BUG->CLEAN` (only case separating pair!) | `28` (`7.12%`) | `19` (`7.98%`) |
| `BUG->BUG` (both flagged `BUG`) | **`204` (`51.91%`)** | **`113` (`47.48%`)** |
| `CLEAN->CLEAN` (both predicted `CLEAN`) | **`147` (`37.40%`)** | **`92` (`38.66%`)** |
| `CLEAN->BUG` (fix flagged, bug missed!) | `14` (`3.56%`) | `14` (`5.88%`) |
| Identical verdict pairs (`B->B + C->C`) | **`351 / 393` (`89.31%`)** | **`205 / 238` (`86.13%`)** |
| `Δp = p(bug) - p(fix)` mean / median / `% > 0` | `+0.0225` / `+0.0051` / `55.22%` | `+0.0071` / `+0.0058` / `55.88%` |
| `\|Δp\| < 0.05` / `< 0.01` | `271` (`69.0%`) / `90` (`22.9%`) | `157` (`66.0%`) / `54` (`22.7%`) |
| Changed lines (add+rem) mean / median (`<= 5` lines) | `8.36` / `6.0` (`193 = 49.1%`) | `8.17` / `5.0` (`121 = 50.8%`) |
| Token `SequenceMatcher` mean / median (`>= 0.90`) | `0.8923` / `0.9452` (`262 = 66.7%`) | `0.8661` / `0.9248` (`139 = 58.4%`) |
| Scaled Feature Cosine mean / median (`>= 0.95`) | `0.9589` / `0.9836` (`292 = 74.3%`) | `0.9492` / `0.9759` (`155 = 65.1%`) |

### 5.2 Where Separation Exists vs. Collapses (Source x Category on `independent_test`)

| `label_source` | `bug_type` | Pairs | Mean `Δp` | Pair Rank `P(pB > pF)` | `B->C` / `C->B` / `B->B` / `C->C` |
| --- | --- | ---: | ---: | ---: | --- |
| `inferredbugs_infersharp` | `RESOURCE_LEAK` | `28` | **`+0.1711`** | **`82.1%`** | **`12` / `0`** / `5` / `11` |
| `github_bugfix_commit` | `RESOURCE_LEAK` | `21` | `+0.0432` | `66.7%` | `0` / `0` / `8` / `13` |
| `inferredbugs_infersharp` | `NULL_DEREFERENCE` | `24` | `+0.0171` | `54.2%` | `3` / `1` / `16` / `4` |
| `github_bugfix_commit` | `NULL_DEREFERENCE` | `117` | `+0.0069` | `54.7%` | `3` / `7` / `59` / `48` |
| `github_bugfix_commit` | `EXCEPTION_HANDLING` | `38` | `-0.0068` | `57.9%` | `1` / `2` / `25` / `10` |
| `github_bugfix_commit` | `LOGIC_OR_CORRECTNESS_DEFECT` | `95` | `+0.0134` | `49.5%` | `7` / `1` / `47` / `40` |
| `github_bugfix_commit` | `BOUNDARY_OR_INDEX_ERROR` | `33` | `-0.0010` | `45.5%` | `1` / `2` / `18` / `12` |
| `github_bugfix_commit` | `ASYNC_CONCURRENCY_DEFECT` | `31` | `-0.0085` | `48.4%` | `0` / `1` / `25` / `5` |

Look closely at the contrast:
- **Static-analyzer-verified `InferredBugs` `RESOURCE_LEAK`** achieves `82.1%` pairwise ranking and `12:0` flip ratio because `pat_disposable_disposal_ratio` (`-0.8334`), `using` (`-0.8798`), and `dfg_explicit_dispose_calls` (`-0.7193`) shift sharply when `using` wraps an allocation (`CqApi.GetGroupList`: `0.6048 -> 0.3163`).
- Meanwhile, **`CS_LOCAL_RESOURCE_LEAK` deterministic rule** fired on `6` `bug_only` pairs vs `0` `fix_only` on `independent_test` (and `3` `both`), whereas `CS_EMPTY_CATCH_BLOCK` actually fired MORE on fixes (`fix_only = 11`, `both = 10`, `bug_only = 1` on `rw7`) because fixes added `catch (Exception) { }` blocks!
- **`NULL_DEREFERENCE` deterministic rules** (`CS_NULLABLE_FLOW_DEREF`, `CS_DEREF_BEFORE_NULL_CHECK`) fired `5` `bug_only` vs `1` `fix_only` and `12` `both` on `rw7` — confirming method-level rules fire on pre-existing dereferences elsewhere in large methods rather than matching the commit diff span.

### 5.3 Observability Taxonomy
Across inspected pairs, failures fall into four distinct observability classes:
1. **Method-local statically observable** (`GetGroupList` resource leak, `ParseParametersIntoTask` `FirstOrDefault` null deref) — recoverable in isolated or BCL+DFG mode with stronger variable-flow tracking.
2. **Class/interprocedural context required** (`AssemblyReference.Resolve` field `NETHeader`, `CurrentStatsState.Set` field locking, `MergingParser` constructor argument preconditions) — requires `.csproj`/`.sln` semantic graph + class-level field/caller invariants.
3. **External spec / UI / hardware / protocol contract** (`NvidiaGPU` `> 0` vs `>= 0`, `Aura` bitmask, `YamlDotNet` grammar states, `RyTuneX` batch scripts) — **fundamentally unobservable** from static C# source code alone; ML classifiers over commits can never reliably solve these.
4. **Non-defect / Mislabeled** (`MainForm` Spanish radio button, `DbInitializer` theme seeding, `Route` dead-code cleanup, `GetGpuUsageFromCache` refresh) — corrupts precision/accuracy ceilings when left in datasets.

---

## 6. Research Alternatives Comparison

| Alternative | Expected Benefits | Technical Requirements | Dataset Requirements | Main Risks | Validation Strategy | Feasibility & Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| **1. General-purpose binary ML classifier** | Broad API compatibility across all 6 categories. | Little new static infra beyond existing pipeline. | Thousands of labeled methods across arbitrary defect types. | **Low ceiling (~48–53% on `rw7`)**; cannot separate semantic/domain fixes from post-fix twins; source shortcuts dominate. | Repo-grouped CV + unseen eval. | High feasibility, **Unfavorable ROI (Reject)**. |
| **2. Narrow scope to verified defect categories** | Removes unobservable domain/UI/spec churn (`LOGIC`, `EXCEPTION`, weak `ASYNC`). | Updated diff/AST verifiers + category-gated taxonomy. | Curated corpus (`>= 150–300` verified pairs/category) in `RESOURCE_LEAK` & `NULL_DEREFERENCE`. | `BOUNDARY` and `ASYNC` commits remain largely noisy/context-dependent; smaller training N. | Per-category precision, recall, and pair ranking on held-out repos. | High feasibility; **Essential component**. |
| **3. High-precision Roslyn rules + ML FP-filtering / prioritization** | Deterministic soundness for structural defects; ML focuses on pruning structural FPs (ownership transfer, guarded nullable vars) rather than hallucinating domain logic. | Span-anchored findings; Roslyn `ControlFlowGraph` + nullable + ownership rules + `NetAnalyzers` (`CA2000`, `CA2213`, `CS8602`) + ML classifier over analyzer findings. | Finding-level adjudicated dataset of tool alerts (`TP` vs `FP` analyzer findings) + known buggy/clean spans. | `CS_LOCAL_RESOURCE_LEAK` (`65.2%` dev precision) and `CS8602` (`47.3%`) produce FPs without ownership/inter-procedural filtering; incomplete NuGet restore disables `CA2000`/`CS8602`. | Compare Rule-only vs Rule+ML FP-filter at finding & method level (ablation). | High feasibility; **Strongly Recommended core**. |
| **4. Manual adjudication + test-backed verification** | Eliminates the `~44–73%` label noise measured in commit-mined cohorts; creates trustworthy benchmark. | Adjudication rubric + lightweight diff/span viewer. | `~300–600` adjudicated instances (`~15–20` hours manual annotation + `test_backed` confirmation). | Time-consuming; smaller N requires disciplined sample efficiency and hybrid rules over high-dim TF-IDF. | Dual-annotator rubric agreement (`Cohen's κ >= 0.80`) + strict holdout split. | Medium-high feasibility; **Mandatory for trustworthy evaluation**. |
| **5. Repository-level interprocedural analysis** | Resolves `75.8%–79.7%` `IErrorTypeSymbol` blind spots; unlocks `CA2000`/`CA2213`/`CS8602` & cross-method ownership (`Dispose`/field nullability). | Restore compilable `.csproj`/`.sln` repos (`dotnet restore` + `MSBuildWorkspace`), lightweight call-graph/summary propagation across methods & classes. | Compilable `.csproj`/`.sln` repos pinned to bug/fix commits rather than standalone text blobs. | Windows-only WPF/WinForms repos fail full MSBuild restore on macOS; heavy compute/storage. | Measure metric delta stratified by `unresolved_symbol_ratio` and `msbuild_full_semantic` vs degraded mode. | Medium feasibility (target cross-platform `.NET 8/9` CLI/library repos); **Critical enabler for `v8`**. |
| **6. Contrastive pre-fix / post-fix learning (method-local only)** | Explicitly optimizes `(x_bug, x_fix)` separation when bug is local (using AST/token edit alignment or tree embeddings). | Pairwise ranking objective (`Δscore > 0`) on aligned AST/CFG delta representations, gated strictly on AST-verified local diffs. | Strictly filtered method-local pairs (~`250` `InferredBugs` + audited AST-verified local GitHub pairs). | Risk of overfitting to diff artifacts (e.g., presence of `using` = `CLEAN` trivially without semantic check); requires inference calibration to score single standalone methods without a twin. | Pairwise ranking accuracy AND standalone unseen single-method evaluation. | Medium feasibility; **Useful secondary research branch alongside Alt 2+3+4**. |

> **Honest Assessment Constraint:** None of the six alternatives can be guaranteed upfront to reach `>= 75%` precision and `>= 75%` accuracy under `100%` binary method coverage on arbitrary real-world commits. Narrowing to **Alternatives 2 + 3 + 4 + selective 5** targets the structural subset where static semantic signals actually exist.

---

## 7. Recommended Next-Version Scope (`v8.0.0` Research Proposal — Not Implemented)

The most defensible next iteration combines **Alternatives 2, 3, 4, and selective 5** (compilable cross-platform C# solutions, narrow statically checkable defect categories, span-anchored Roslyn/`NetAnalyzers` rules paired with ML false-positive filtering, and manually adjudicated labels):

1. **Supported Defect Categories (2 Narrow Categories):**
   - **`RESOURCE_LEAK`:** Local undisposed `IDisposable` allocations (excluding wrapper ownership transfers and escapes) and class-level undisposed `IDisposable` fields (`CA2000`, `CA2213`, enhanced `DfgExtractor`/`ClassAnalyzer`).
   - **`NULL_DEREFERENCE`:** Nullable-annotation dereferences (`CS8602`, `CS8604`, `CS8629`), dereference before null check, dereference in null-guaranteed branches, unchecked `as` dereferences, and unchecked `FirstOrDefault`/`SingleOrDefault`/`Find` result dereferences.
   - *(De-scope general `LOGIC_OR_CORRECTNESS_DEFECT`, generic `EXCEPTION_HANDLING`, and weak message-mined `ASYNC` from binary classification targets.)*
2. **Prediction Unit:**
   - **Span-anchored findings** (`file`, `class`, `method`, `start_line..end_line`, `symbol_name`, `rule_id`) rolled up deterministically to **Method-level** (for local leak & null safety) and **Class-level** (for `IDisposable` field ownership), while maintaining strict `BUG`/`CLEAN` output + `ANALYSIS_ERROR` at the supported method/class boundary.
3. **Expected Analysis Context:**
   - **Primary Supported Context:** Cross-platform compilable `.NET` (`net6.0`–`net9.0`) `.csproj` / `.sln` solutions restored and loaded via `MSBuildWorkspace` (`unresolved_symbol_ratio <= 0.15`, `NetAnalyzers` active).
   - **Explicit Degraded Mode:** Standalone methods and single `.cs` files continue to work via `bcl_semantic_file` / `bcl_semantic_synthetic_wrapper`, with explicit `analysis_context` warnings noting when cross-file `IErrorTypeSymbol` resolution limits accuracy.
4. **Label Verification Strategy (Three-Tier Gate):**
   - **Tier 1 (AST/Roslyn Diff Verifier):** Replace regex diff checks with Roslyn syntax/symbol diffing confirming that the post-fix commit adds disposal or a null guard *targeting the exact variable/expression flagged pre-fix* — rejecting multi-method companion churn and unrelated `using`/`null` edits.
   - **Tier 2 (Static Analyzer + Test Execution):** Confirm `NetAnalyzers` / InferSharp / reproduction unit test evidence where available.
   - **Tier 3 (Manual Adjudication):** Apply a documented dual-rubric manual review (`TRUE_LOCAL_DEFECT`, `FALSE_ALARM / SAFE_OWNERSHIP`, `OUT_OF_SCOPE_EXTERNAL_CONTEXT`, `UNVERIFIABLE`) to 100% of the validation & evaluation benchmark.
5. **Dataset Construction Strategy:**
   - Curate `~300–600` manually adjudicated, MSBuild-compilable method/class instances across `>= 20` cross-platform C# solutions (explicitly excluding all `v5`, `v6`, `v7` evaluation repos and all UI/XAML/TestHarness/Demo directories):
     - Verified `RESOURCE_LEAK` and `NULL_DEREFERENCE` pre-fix snapshots compiled at commit SHA (`msbuild_full_semantic`).
     - AST-verified post-fix `CLEAN` twins + complex production `CLEAN` methods/classes exercising `using`, `try/finally`, ownership transfers, nullable annotations, and null guards (`CS_LOCAL_RESOURCE_LEAK` / `CA2000` / `CS8602` natural hard negatives!).

---

## 8. Proposed Validation Protocol & Success Criteria

1. **Leak-Free Repository & Ecosystem Isolation:** Strict repository-grouped splits (`0` overlap across dev, internal test, and locked unseen `v8` holdout; all `25` `rw6` + `25` `rw7` repos kept excluded if `v8` uses overlapping local mirrors, or cleanly partitioned across restored cross-platform SDKs).
2. **Pre-Registration & Context Stratification:** Freeze benchmark manifest and adjudication labels **before** training the ML FP-filter; evaluate unseen holdout once only; stratify metrics separately for:
   - `msbuild_full_semantic` (`unresolved <= 0.15`) vs `partial/XML fallback`.
   - `RESOURCE_LEAK` vs `NULL_DEREFERENCE`.
3. **Mandatory Ablations & Metrics (`100%` Coverage, No `UNCERTAIN`):**
   - **Baseline A:** Built-in Roslyn `NetAnalyzers` (`CA2000`, `CA2213`, `CS8602`) alone.
   - **Baseline B:** Existing `v7` syntax/semantic rules alone.
   - **Proposed System:** Roslyn rules + Semantic ML FP-filter trained strictly on `dev`.
   - **Metrics Reported:** (1) Finding-level precision on triggered alerts, (2) Method-level Precision, Accuracy, Recall, Specificity, FPR, ROC-AUC, PR-AUC with 95% bootstrap CIs (`100%` coverage), and (3) Pairwise ranking accuracy `P(p_bug > p_fix)` on verified local pairs.
4. **Honest Go / Research Milestones (Not Guarantees):**
   - Milestone 1: Finding-level alert precision `>= 75%` after ML FP-filtering (`>= +15 pp` reduction in false positives vs raw `NetAnalyzers`/rules alone).
   - Milestone 2: Statistically significant improvement (`p < 0.05` via paired bootstrap / McNemar) over `v7.0.0` (`48.53%` Precision / `52.69%` Accuracy) on the manually adjudicated MSBuild benchmark, targeting `>= 75%` Precision and `>= 75%` Accuracy on the scoped 2-category compilable benchmark (reporting honestly if recall/precision trade-offs prevent meeting both at `100%` coverage).

---

## 9. Known Uncertainties & Limitations

1. **Unchecked Commit Messages:** Commit-level FP causes could not automatically re-inspect original commit subjects across SQLite because `dataset_samples` persists only the commit URL.
2. **Cross-Platform MSBuild Restorability:** On macOS/Linux hosts, Windows-specific frameworks (`net48`, `net8.0-windows` WPF/WinForms) partially fail full SDK/NuGet resolution (`msbuild_partial_semantic` / XML fallback in `1/6` benchmarked targets), so `v8` MSBuild evaluation should explicitly separate portable `.NET` SDK libraries from Windows desktop repositories.
3. **Inter-Procedural Aliasing Limits:** Even with `MSBuildWorkspace`, tracking `IDisposable` or nullability across reflection, dependency-injection containers, or async callbacks remains incomplete without custom inter-procedural summary analysis.
4. **Method-Body vs. Finding-Span Mismatch:** Because `v7` labels exist at whole-method granularity, evaluating rules whose alert sits on an *unchanged* line inside a modified method blends true signal with background noise until span-level adjudication is performed.
