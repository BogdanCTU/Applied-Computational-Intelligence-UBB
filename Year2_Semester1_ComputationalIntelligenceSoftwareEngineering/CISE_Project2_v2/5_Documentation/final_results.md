# Final Research Results — C# ML Bug Detection Classifier

This document summarizes the verified final experimental results across all dataset versions, feature profiles, validation selections, and frozen held-out test evaluations.

---

## 1. Dataset and Split Overview

All datasets contain C# methods and classes only (`Clean = 0`, `Bugged = 1`) and enforce repository-disjoint `70% / 15% / 15%` splits (`seed = 42`, `cross_split_near_dups = 0` at `Jaccard >= 0.90`).

| Version | Total Samples | Clean / Bugged | Repos | Method / Class | Sources | Splits (`Train / Val / Test`) |
|---|---:|---:|---:|---|---|---|
| `v1_original` | `4,967` | `2,448 / 2,519` | `690` | `3,921 / 1,046` | `InferredBugs=4,650`, `CrossVul=245`, `CVEfixes=68`, `GitHub=4` | `3,476 / 746 / 745` (`499 / 110 / 81` repos) |
| `v2_audited` | `1,394` | `697 / 697` | `351` | `1,078 / 316` | `InferredBugs=1,224`, `CrossVul=114`, `CVEfixes=52`, `GitHub=4` | `976 / 210 / 208` (`237 / 49 / 65` repos) |
| `v3_expanded` | `3,072` | `1,536 / 1,536` | `950` | `2,594 / 478` | `CommitPack=1,680`, `InferredBugs=1,222`, `CrossVul=114`, `CVEfixes=52`, `GitHub=4` | `2,148 / 460 / 464` (`694* / 113 / 142` repos) |

*\*`694` unique case-normalized (`695` exact-string) repositories in `v3_expanded/train`. All `65` `v2_audited/test` repositories (`208` samples) are pinned strictly to `v3_expanded/test` (`0` overlap with `v3_expanded` train+val).*

---

## 2. Feature-Profile Comparison

| Profile ID | Tabular Features | Sequence / Lexical Blocks | Cache & Missing-Context Policy |
|---|---|---|---|
| `baseline_ast` | `45` Tree-Sitter AST features | Word TF-IDF (1–2) + `char_wb` TF-IDF (3–5) (`hybrid_*`) | Pure local Tree-Sitter (`0` external calls) |
| `enhanced_ast` | `86` Enhanced AST/control/data/exception features | Identical AST-node sequence TF-IDF (1–3) + word/char TF-IDF | Pure local Tree-Sitter |
| `roslyn_semantic` | `22` Isolated `.NET 9` Roslyn diagnostic/DF/CF/disposable features | AST-node sequence TF-IDF (`hybrid_*`) | Cached in `roslyn_feature_cache.json`; zero fallback if `.NET` absent |
| `combined_all` | `108` (`86` Enhanced AST + `22` Isolated Roslyn) | AST-node sequence TF-IDF + word/char TF-IDF | Cached `.NET 9` isolated analysis |
| `roslyn_project_context` | `47` (`22` span-scoped base + `8` context metadata + `17` context-dependent call/ownership/nullability features) | AST-node sequence TF-IDF (`hybrid_*`) | Cached in `roslyn_context_feature_cache.json`; `17` context-dependent features stay `None`/`np.nan` when context absent (`AllNanColumnGuard` for HGB, `ContextAwareImputerScaler` for LR/RF) |
| `combined_context` | `133` (`86` Enhanced AST + `47` Roslyn Context) | AST-node sequence TF-IDF + word/char TF-IDF | Identical label-free enclosing/project resolution (`41.25%` train, `35.22%` val, `62.93%` test enclosing-file coverage) |

---

## 3. Five-Fold Repo-Grouped CV and Validation Results

Models were evaluated via 5-fold repository-disjoint `StratifiedGroupKFold` CV inside `train` (`OOF PR-AUC`) and once on clean `val`, then ranked strictly by `mean(OOF PR-AUC, Val PR-AUC)` before touching `test`.

### `v3_expanded` Validation (`train=2,148`, `val=460`, `113` Repos — Best per Profile)

| Model ID (Best in Profile) | Profile | OOF PR-AUC | Val PR-AUC | Val ROC | Val P@80 (`P / R`, `th`) | Val P>=0.70 (`P / R`) | Val F0.5 (`P / R`) |
|---|---|---:|---:|---:|---|---|---|
| `hybrid_ensemble__v3_expanded__v4_base` | `baseline_ast` | `0.6735` | `0.6441` | `0.6364` | `0.839 / 0.113` (`0.743`) | `0.706 / 0.313` | `0.662 / 0.426` |
| `hybrid_ensemble__v3_expanded__v4_enh_ast` | `enhanced_ast` | `0.6770` | `0.6389` | `0.6329` | `0.781 / 0.109` (`0.746`) | `0.703 / 0.339` | `0.653 / 0.409` |
| `hybrid_ensemble__v3_expanded__v4_roslyn` | `roslyn_semantic` | `0.6351` | `0.6152` | `0.6017` | `0.767 / 0.100` (`0.665`) | `0.700 / 0.213` | `0.671 / 0.248` |
| `hybrid_ensemble__v3_expanded__v4_roslyn_ctx` | `roslyn_project_context` | `0.6529` | `0.6566` | `0.6301` | `0.809 / 0.222` (`0.576`) | `0.708 / 0.296` | `0.664 / 0.404` |
| **`hybrid_ensemble__v3_expanded__v4_comb_ctx` (#1 Overall)** | `combined_context` | **`0.6981`** | **`0.6767`** | **`0.6632`** | **`0.802 / 0.300`** (`0.628`) | **`0.701 / 0.387`** | **`0.675 / 0.478`** |

Top-3 overall validation-ranked models were all `combined_context`: #1 `hybrid_ensemble__v3_expanded__v4_comb_ctx` (`mean_PR=0.6874`), #2 `ast_rf__v3_expanded__v4_comb_ctx` (`mean_PR=0.6750`, `OOF=0.6824`, `Val=0.6676`), #3 `ast_hgb__v3_expanded__v4_comb_ctx` (`mean_PR=0.6733`, `OOF=0.6816`, `Val=0.6649`).

### High-Context `v2_audited` CV/Validation (`train=976`, `val=210`, `49` Repos, `97.3%–98.1%` Context Coverage)
- Upgrading isolated `roslyn_semantic` to `roslyn_project_context` improved 5-fold `OOF PR-AUC` by `+0.1085` on `ast_hgb` (`0.5332 -> 0.6417`) and `+0.0940` on `ast_rf` (`0.5550 -> 0.6490`).
- Best on `v2_audited` validation: `hybrid_ensemble__v2_audited__v4_comb_ctx` (`OOF=0.6987`, `Val_PR=0.8233`, `Val P@80=0.811/0.571`) and `ast_rf__v2_audited__v4_comb_ctx` (`OOF=0.7019`, `Val_PR=0.8221`, `Val P@80=0.808/0.600`).

---

## 4. Frozen `v3_expanded` Test Results (`n = 464`, `232` Bugged, `142` Unseen Repos)

All Phase 4 candidates were evaluated **once** on `v3_expanded/test` (`context_coverage = 62.93%`) with frozen validation thresholds:

| Model | Profile | Thresh | Acc | Prec (Bugged) | Rec (Bugged) | F1 | ROC-AUC | PR-AUC | Pred Bugged |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **`hybrid_ensemble__v3_expanded__v4_comb_ctx` (Val #1)** | `combined_context` | `0.6275` | `0.5841` | `0.7532` | **`0.2500`** | **`0.3754`** | **`0.6571`** | `0.6704` | `77` |
| `hybrid_ensemble__v3_expanded__v4_roslyn_ctx` | `roslyn_project_context` | `0.5762` | `0.5819` | `0.7500` | `0.2457` | `0.3701` | `0.6542` | **`0.6748`** | `76` |
| `ast_hgb__v3_expanded__v4_comb_ctx` (Val #3) | `combined_context` | `0.7342` | `0.5862` | **`0.8333`** | `0.2155` | `0.3425` | `0.6252` | `0.6607` | `60` |
| `ast_rf__v3_expanded__v4_comb_ctx` (Val #2) | `combined_context` | `0.6287` | `0.5733` | `0.7297` | `0.2328` | `0.3529` | `0.6492` | `0.6618` | `74` |
| `hybrid_ensemble__v3_expanded__v4_enh_ast` | `enhanced_ast` | `0.7461` | `0.5496` | `0.7949` | `0.1336` | `0.2288` | `0.6346` | `0.6341` | `39` |
| `hybrid_ensemble__v3_expanded__v4_base` | `baseline_ast` | `0.7430` | `0.5474` | `0.7750` | `0.1336` | `0.2279` | `0.6336` | `0.6395` | `40` |
| `hybrid_ensemble__v3_expanded__v4_roslyn` | `roslyn_semantic` | `0.6650` | `0.5388` | `0.7500` | `0.1164` | `0.2015` | `0.6387` | `0.6413` | `36` |

### Reference Progression Across Phases (Validation-Selected Models on Native Held-Out Test Sets)
- **Phase 1 (`v1_original/test`, `n=745`)**: `codebert` `P=0.6190, R=0.1040, F1=0.1781, PR-AUC=0.5519`.
- **Phase 2 (`v2_audited/test`, `n=208`)**: `ast_rf` (`baseline_ast`) `P=0.6458, R=0.2981, F1=0.4079, PR-AUC=0.6174`.
- **Phase 3 (`v2_audited/test`, `combined_all`)**: `hybrid_ensemble__v2_audited__v3_combined` `P=0.6447, R=0.4712, F1=0.5444, PR-AUC=0.6142`.
- **Phase 3 (`v3_expanded/test`, `n=464`)**: `ast_hgb__v3_expanded__v3_base` (Val #1) `P=0.6757, R=0.2155, F1=0.3268, PR-AUC=0.6091`; `unixcoder__v3_transformers` `P=0.7455, R=0.1767, PR-AUC=0.6333`; `codebert__v3_transformers` `P=0.6000, R=0.2328, PR-AUC=0.5671`.
- **Phase 4 (`v3_expanded/test`, `n=464`)**: `hybrid_ensemble__v3_expanded__v4_comb_ctx` (Val #1) `P=0.7532, R=0.2500, F1=0.3754, PR-AUC=0.6704`.

---

## 5. Frozen `v2_audited` Transfer Results (`n = 208`, `104` Bugged, `65` Unseen Repos)

Frozen `v3_expanded`-trained `v4` models transferred directly (no re-tuning) onto locked `v2_audited/test`:

| Model (`v3_expanded`-trained) | Frozen Thresh | Prec (Bugged) | Rec (Bugged) | F1 | ROC-AUC | PR-AUC | Pred Bugged |
|---|---:|---:|---:|---:|---:|---:|---:|
| **`hybrid_ensemble__v3_expanded__v4_comb_ctx` (Val #1)** | `0.6275` | `0.7419` | **`0.2212`** | **`0.3407`** | `0.5998` | **`0.6308`** | `31` |
| `ast_hgb__v3_expanded__v4_comb_ctx` (Val #3) | `0.7342` | **`0.8148`** | `0.2115` | `0.3359` | `0.5744` | `0.6277` | `27` |
| `ast_rf__v3_expanded__v4_comb_ctx` (Val #2) | `0.6287` | `0.6875` | `0.2115` | `0.3235` | `0.5882` | `0.6179` | `32` |
| `hybrid_ensemble__v3_expanded__v4_roslyn_ctx` | `0.5762` | `0.7000` | `0.2019` | `0.3134` | `0.6098` | `0.6292` | `30` |
| `hybrid_ensemble__v3_expanded__v4_base` | `0.7430` | `0.7143` | `0.1923` | `0.3030` | `0.5840` | `0.6017` | `28` |
| `hybrid_ensemble__v3_expanded__v4_enh_ast` | `0.7461` | `0.7083` | `0.1635` | `0.2656` | `0.5816` | `0.5823` | `24` |
| `hybrid_ensemble__v3_expanded__v4_roslyn` | `0.6650` | `0.6316` | `0.1154` | `0.1951` | **`0.6138`** | `0.6060` | `19` |

*(For comparison, `v2_audited`-trained `hybrid_ensemble__v2_audited__v4_comb_ctx` on the same `208` samples reached higher recall/F1 at `P=0.6429, R=0.4327, F1=0.5172, PR-AUC=0.6214` because all `976` training samples share the `inferredbugs`/security distribution.)*

---

## 6. High-Precision Operating Point Comparison (Validation-Selected vs Alternative Operating Points)

It is important to separate the **strict #1 validation-selected model** from other validation-frozen candidates and alternative operating thresholds:

1. **Strict Validation #1 Model (`hybrid_ensemble__v3_expanded__v4_comb_ctx`, `P >= 0.80` target `th=0.6275`)**:
   - Achieved `80.23%` precision on validation (`30.00%` recall), but reached **`75.32%`** on `v3_expanded/test` (`58 TP, 19 FP`) and **`74.19%`** on `v2_audited/test` (`23 TP, 8 FP`). **Did NOT achieve `>= 80%` on held-out tests.**
2. **Validation #3 Alternative (`ast_hgb__v3_expanded__v4_comb_ctx`, `P >= 0.80` target `th=0.7342`)**:
   - Frozen identically from validation (`P=0.8000, R=0.2087`), it reached **`83.33%`** (`50 TP, 10 FP`, `21.55%` recall) on `v3_expanded/test` and **`81.48%`** (`22 TP, 5 FP`, `21.15%` recall) on `v2_audited/test`. Earlier Phase 3 `ast_rf__v3_expanded__v3_combined` also reached `82.05%` precision at `13.79%` recall on `v3_expanded/test` (dropping to `74.07%` on `v2_audited/test`).
3. **Balanced Recall Alternative (`hybrid_ensemble__v3_expanded__v4_comb_ctx`, `balanced_recall_p70`, `th=0.5644`)**:
   - Selected on validation targeting `>= 70%` precision (`P=0.7008, R=0.3870`), achieving **`71.05%` precision at `34.91%` recall (`0.4682` F1)** on `v3_expanded/test` (`81 TP, 33 FP`).

---

## 7. Precision–Recall Trade-Offs (Confusion Matrices)

| Model / Operating Point | Dataset (`n`) | Thresh | TN | FP | FN | TP | Prec (Bugged) | Rec (Bugged) | F1 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `hybrid_ensemble__v4_comb_ctx` (`high_precision_080`) | `v3_test` (`464`) | `0.6275` | `213` | `19` | `174` | `58` | `0.7532` | `0.2500` | `0.3754` |
| `hybrid_ensemble__v4_comb_ctx` (`balanced_recall_p70`) | `v3_test` (`464`) | `0.5644` | `199` | `33` | `151` | `81` | `0.7105` | `0.3491` | `0.4682` |
| `hybrid_ensemble__v4_comb_ctx` (`f05_optimal`) | `v3_test` (`464`) | `0.5250` | `179` | `53` | `131` | `101` | `0.6558` | `0.4353` | `0.5233` |
| `ast_hgb__v4_comb_ctx` (`high_precision_080`) | `v3_test` (`464`) | `0.7342` | `222` | `10` | `182` | `50` | `0.8333` | `0.2155` | `0.3425` |
| `hybrid_ensemble__v4_comb_ctx` (`high_precision_080`) | `v2_test` (`208`) | `0.6275` | `96` | `8` | `81` | `23` | `0.7419` | `0.2212` | `0.3407` |
| `ast_hgb__v4_comb_ctx` (`high_precision_080`) | `v2_test` (`208`) | `0.7342` | `99` | `5` | `82` | `22` | `0.8148` | `0.2115` | `0.3359` |

Lowering the frozen threshold from `0.6275` to `0.5250` adds `+43` true bugs detected (`58 -> 101`) at the cost of `+34` false alarms (`19 -> 53`), illustrating the steep precision–recall frontier of static snippet classification.

---

## 8. Confidence Intervals and Statistical Limitations

- **Wide Precision Intervals**: On `v3_expanded/test` (`142` repo clusters), `hybrid_ensemble__v3_expanded__v4_comb_ctx` (`0.7532`) has Wilson 95% CI `[0.6465, 0.8360]` and cluster-bootstrap CI `[0.6736, 0.8334]`; even `ast_hgb__v3_expanded__v4_comb_ctx` (`0.8333`, `50/60`) has Wilson CI `[0.7197, 0.9069]` (cluster CI `[0.7500, 0.9167]`), and on `v2_audited/test` (`65` clusters, `22/27`) `[0.6330, 0.9182]` (cluster CI `[0.7096, 0.9311]`). Because positive predictions number `27–77`, every lower 95% confidence bound lies below `0.80`.
- **Conclusion**: **The `>= 80%` Bugged precision objective is NOT guaranteed on unseen C# repositories.** While `ast_hgb__v3_expanded__v4_comb_ctx` met the point estimate on both held-out sets (`83.33%` / `81.48%` at `~21%` recall), the pre-registered #1 validation winner (`hybrid_ensemble`) scored `75.32%` / `74.19%` (`25%` / `22%` recall).

---

## 9. Error-Analysis Findings (`error_analysis_report.md`)

1. **Paired Similarity Drives False Positives**: Bugged/Clean counterparts share `~85%–95%` identical code, yielding pair probability correlations `r = 0.54–0.92` (`70.6%–85.7%` of test FPs occur on Clean twins of true positives even when `P(bug) > P(clean)` on `75.86%` of pairs).
2. **Recall Skew Toward `RESOURCE_LEAK`**: Models detect local `IDisposable` leaks (`31%–46%` recall) far better than `NULL_DEREFERENCE` (`14%–22%`), `EXCEPTION_HANDLING` (`10%–12%`), or `CONCURRENCY_DEFECT` (`0%–8%`).
3. **Class-Level Boilerplate Dilution**: On `ast_hgb`, `Method` recall (`24.47%–26.02%`) exceeds `Class` recall (`9.09%–14.71%`), and FPs are consistently longer (`1,133–1,452` chars) than TPs (`753–814` chars).
4. **Isolated Compilation Blindness**: Without enclosing context, Roslyn null/disposable diagnostics fire on only `14.35%` of validation snippets—when they do fire, precision rises sharply (`94.12%` val, `75.00%` test).

---

## 10. Project-Aware Feature Contribution

- **Controlled Ablation (`v3_expanded/test`, `142` clusters)**: Replacing isolated `roslyn_semantic` with `roslyn_project_context` doubled Bugged recall (`0.1164 -> 0.2457`, `ΔRecall = +0.1287, p < 0.001`), boosted F1 (`0.2015 -> 0.3701`, `ΔF1 = +0.1671, p < 0.001`) at equal `0.7500` precision, and raised PR-AUC (`0.6413 -> 0.6748`). Combining with `enhanced_ast` (`comb_ctx`) significantly outperformed `enhanced_ast` alone (`ΔPR-AUC = +0.0342, p = 0.037`; `ΔRecall = +0.1148, p < 0.001`).
- **Context-Stratified `v3_expanded/test` Breakdown**:
  - **`WITH_CTX` (`n=292`, enclosing file available)**: `hybrid_ensemble__v4_roslyn_ctx` achieves `P=0.833, R=0.274, PR-AUC=0.7081` (vs isolated `v4_roslyn`: `P=0.800, R=0.164, PR-AUC=0.6665`); `hybrid_ensemble__v4_comb_ctx` achieves `P=0.805, R=0.226, PR-AUC=0.6953`.
  - **`NO_CTX` (`n=172`, CommitPack/CVEfixes snippets)**: `v4_roslyn_ctx` drops to `P=0.607, R=0.198, PR-AUC=0.6074`, whereas `v4_comb_ctx` retains higher recall (`P=0.694, R=0.291, PR-AUC=0.6371`) and `ast_hgb__v4_comb_ctx` maintains `P=0.857, R=0.209` (`PR-AUC=0.6342`) thanks to AST and lexical features.
- **Full `.sln`/`.csproj` Prototype (`DemoApp.sln`)**: Resolves cross-project `IDisposable` factories, helper disposals, caller-passed nulls, inherited nullable fields, and `IDisposable` class ownership while safely flagging unresolved NuGet dependencies (`ThirdParty.MockOrm`).

---

## 11. Known Limitations and Future Work

1. **No Automatic NuGet Restore & Snippet Corpora Context Limit**: Dataset records (`InferredBugs`, `CommitPack`) contain single files/methods rather than full compilable solutions, restricting training/test context to enclosing files (`62.93%` test coverage) while `.sln`/`.csproj` analysis is demonstrated at inference time.
2. **Recall Ceiling at High Precision**: Even with context features, ~`75%–78%` of true defects are missed when holding precision around `75%–83%`.
3. **Snippet-Level Classifier Scope**: Outputs are probabilistic estimates and do not localize exact faulty lines or prove program correctness.
4. **Windows Live Execution**: Launch scripts (`run_app.ps1`) and cross-platform `pathlib` code are verified on macOS (`Python 3.13.16`, `.NET 9.0`), not on a live Windows machine.
5. **Future Work**: Mine larger (`>= 10k` pairs) compilable C# repositories with full `.sln` build snapshots, explore AST/graph-diff encoders that contrast before/after edits directly, and calibrate ensemble probabilities via repository-grouped OOF isotonic/Platt scaling.
