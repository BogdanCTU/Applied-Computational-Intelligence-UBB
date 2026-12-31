# Presentation Guide (For the Professor)

Use this guide to present the project clearly in 8–12 minutes. Every number below matches the verified files in this repository.

---

## 1. Short Project Introduction
- **What we built**: A local, offline Machine Learning classifier for C# code (`Clean = 0` vs. `Bugged = 1`).
- **Scope**: Works on both individual C# methods and complete C# classes, with a CLI and a Streamlit web app.
- **Academic integrity note**: The target was `>= 80%` test accuracy. We reached **`62–63%`** honestly under strict, leakage-free evaluation and investigated why.

## 2. The Problem Being Solved
- Developers often miss subtle bugs such as missing null checks, un-disposed streams (`IDisposable`), empty `catch` blocks, or unsafe bounds.
- Static analyzers require buildable projects and manual rules.
- We asked: **How well can a local ML classifier predict whether an isolated C# method or class contains a bug?**

## 3. The Machine Learning Approach
- Supervised binary classification (`0 = Clean`, `1 = Bugged`).
- **Key features**: Tree-sitter AST counts and variable-scoped null/resource signals (`105` features), `.NET 9` Roslyn semantic/context features (`47`), AST node n-grams, and word/char TF-IDF.
- **Localized extension**: Multi-Instance Learning (`localized_block_mil`) splitting code into AST control blocks and 4-statement windows to fight dilution.
- **Strict protocol**: Model selection and probability thresholds are tuned **only on `val`**. `test` is evaluated once with frozen thresholds.

## 4. Dataset Preparation and Validation
- **Rebuilt workspace dataset**: `13,042` verified samples (`6,521` Clean, `6,521` Bugged; `9,708` Methods, `3,334` Classes) from `2,477` C# repositories (`commitpack=11,996`, `inferredbugs=1,046`). *(Dec 10 preserved reference had `12,944` samples incl. `crossvul=56` and `github=4`; HuggingFace `datasets-server` returned HTTP 503 for CrossVul during the rebuild.)*
- **Quality controls**:
  - Tree-sitter syntax check (`99.51%` valid).
  - 4-level deduplication (exact, whitespace, identifier-normalized, SimHash near-duplicates).
  - Strict diff verification rejecting comment-only edits, pure renames, and huge rewrites.
  - Hard clean siblings matched on 5 AST metrics so the model cannot rely on trivial diff artifacts.
- **Leakage prevention**: Disjoint by **repository family** (`train=1,679`, `val=349`, `test=408` families), `cross_split_near_dups = 0`.
- **Confounder audit**: All 5 shortcut probes passed near chance (`0.50–0.53` accuracy).

## 5. Model Architecture
- Show the diagram in [architecture_documentation.md](architecture_documentation.md).
- Default model **`hybrid_ensemble`**: weighted blend of `hybrid_lr` (`0.20`), `ast_hgb` (`0.25`), `ast_rf` (`0.25`), and `ast_et` (`0.30`).
- New research model **`localized_block_mil`**: leak-free repo-grouped OOF Stage A block scorers → `14` MIL risk features + global AST/Roslyn context.

## 6. Experiments and Measured Results
- **Validation selection (rebuilt, `val = 1,960`)**: `hybrid_ensemble` won (`63.83%`, ROC `0.6902`). `localized_block_mil` was #2 (`63.78%`, ROC `0.6842`).
- **Held-out test (rebuilt, `test = 1,954`, single pass)**:
  - `hybrid_ensemble` (frozen default): **`61.98%`** (`72.47%` Clean rec, `51.48%` Bugged rec, `0.6759` ROC-AUC).
  - `localized_block_mil`: **`62.64%`** (**highest of all 8 models**, `0.6187` Macro F1, **`115×` smaller (`1.64 MB` vs `188 MB`), `3.7×` faster to train, `4.3×` faster inference**).
  - On `InferredBugs` test subset (`n=192`): **`70.3–71.4%` accuracy (`0.77–0.78` ROC-AUC)**.
- **Dec 10 preserved reference (`15` models, `test = 1,940`, separate dataset/split — not directly comparable)**: `hybrid_ensemble` reached **`63.09%`** (`0.6668` ROC-AUC). Frozen `UniXcoder` (`55.21%`) and `CodeBERT` (`55.93%`) underperformed AST/Roslyn hybrids.

## 7. Why the 80% Target Was Not Achieved
1. **Localized edit dilution**: Low-complexity test code reaches **`68.2%` accuracy** (`74.9%` Bugged recall). High-complexity code (`11+`) collapses to **`4–6%` Bugged recall**.
2. **Missing build context**: `92%` of training samples lack `.csproj`/`.sln` graphs, leaving inter-procedural Roslyn features unavailable.
3. **CommitPack dominance & real-world noise**: Real commits mix refactorings with bug fixes; `InferredBugs` static-analysis pairs score much higher (`71.4%`).
4. **Representation ceiling**: With ROC-AUC `~0.676`, moving the threshold cannot reach `80%` — it only trades Clean recall for Bugged recall.

## 8. Live Demonstration Checklist (Tested Sequence, ~4 Minutes)

All commands below run **from the project root directory** and require **zero internet access or downloads**.

Companion PowerPoint deck: [CISE_CSharp_Bug_Detection_Presentation.pptx](presentation/CISE_CSharp_Bug_Detection_Presentation.pptx) (`12` slides).

### Primary Live Demo Flow (GUI + Real-World CLI)
1. **Pre-demo check (offline)**: Verify `.venv/bin/python` and `4_Build/models/best_model/` exist:
   ```bash
   .venv/bin/python -m application.cli list-models
   ```
   Confirm `8` Available models with `hybrid_ensemble` marked as default (`is_best: true`).
2. **Start Streamlit GUI**:
   ```bash
   ./run_app.sh
   ```
   *(Windows PowerShell: `.\run_app.ps1`.)* Open `http://127.0.0.1:8501` and stay on the **`Classify`** view.
3. **Quick sanity example (Demo Mode)**: Enable **Demonstration Mode**, load `Method: Un-disposed StreamReader (Resource Leak)`, click **Classify** (`Bugged`), then load `Method: Safe StreamReader with using Declaration` and click **Classify** (`Clean`).
4. **Load & classify the original unseen GitHub sample (`sample_bugged.cs`)**: Upload `2_Dataset/real_world_demo/sample_bugged.cs` (or paste it) in the **`Classify`** view and click **Classify** → **`Bugged` (`75.80%`, `th=0.5099`)**.
5. **Load & classify the corrected unseen GitHub sample (`sample_fixed.cs`)**: Upload `2_Dataset/real_world_demo/sample_fixed.cs` and click **Classify** → **`Clean` (`30.40%` Bugged / `69.60%` Clean)**.
6. **Run the localized MIL model comparison (CLI)**:
   ```bash
   .venv/bin/python -m application.cli predict --file 2_Dataset/real_world_demo/sample_bugged.cs --model-dir 4_Build/models/localized_block_mil
   .venv/bin/python -m application.cli predict --file 2_Dataset/real_world_demo/sample_fixed.cs --model-dir 4_Build/models/localized_block_mil
   ```
   Show **`Bugged` (`80.72%`) → `Clean` (`24.96%` Bugged / `75.04%` Clean)** at ~`165–175 ms`.
7. **Explain the outputs clearly**:
   - Point out that `Bugged Probability` crosses the frozen validation threshold (`0.5099` / `0.5226`).
   - Clearly separate **ground-truth evidence** (GitHub Issue `#2361` + regression tests in `ValidatorTesterTester.cs`) from **classifier prediction**.
   - Remind the professor that one short example does not replace the `61.98%–62.64%` benchmark on `1,954` held-out samples.
8. **Show source repository, commit & license offline**: Open [provenance.json](../2_Dataset/real_world_demo/provenance.json) and [real_world_demo/README.md](../2_Dataset/real_world_demo/README.md) (`FluentValidation/FluentValidation`, `Apache-2.0`, commit `bae891652380`, `repo_family` confirmed absent from `train`, `val`, and `test`).
9. **Show model evaluation results**: Switch the GUI to **`Evaluation`** (or open `4_Build/reports/evaluation_report.md` and `4_Build/reports/localized_experiment_report.json`) to show the confusion matrix, ROC/PR curves, and complexity breakdown.
10. *(Optional)* **Project-aware Roslyn demo**:
    ```bash
    .venv/bin/python -m application.cli analyze-project --project 1_Source/tests/fixtures/sample_csharp_project/DemoApp.sln
    ```
    Shows `308` framework references, `12` discovered methods across `CoreLib` + `ServiceApp`, and explicit reporting of unresolved `ThirdParty.MockOrm (2.1.0)`.

### CLI-Only Fallback Procedure (If GUI or Browser Fails)
Run these exact offline commands from the project root:
```bash
.venv/bin/python -m application.cli list-models
.venv/bin/python -m application.cli predict --file 2_Dataset/real_world_demo/sample_bugged.cs
.venv/bin/python -m application.cli predict --file 2_Dataset/real_world_demo/sample_fixed.cs
.venv/bin/python -m application.cli predict --file 2_Dataset/real_world_demo/sample_bugged.cs --model-dir 4_Build/models/localized_block_mil
.venv/bin/python -m application.cli predict --file 2_Dataset/real_world_demo/sample_fixed.cs --model-dir 4_Build/models/localized_block_mil
cat 4_Build/reports/evaluation_report.md
```

## 9. Current Limitations
- Accuracy (`62–63%`) and Bugged recall (`48–52%`) are below the `80%` / `70%` goals.
- Predictions are statistical estimates, **not** formal proofs or exact line-level bug locators.
- Public datasets lack compilable `.sln` solutions and NuGet restore during training.
- `run_app.ps1` was verified for syntax/path alignment but not executed live on a Windows host in this macOS session.

## 10. Future Improvements
- Collect buildable C# `.sln` repositories with linked issues and regression tests (using authenticated `GITHUB_TOKEN`).
- Use **line-/AST-diff-level supervision** (label only the changed lines, not every block in a large method).
- Fine-tune diff-aware code transformers (`UniXcoder` / `GraphCodeBERT`) on a **fresh, locked independent test set**.

---

## Likely Professor Questions & Concise Answers

1. **"Why didn't you reach 80% accuracy?"**
   Because predicting bugs from isolated C# snippets without project build context is genuinely hard, especially when a 2-line bug sits inside a large method. On low-complexity code we reach `~68%` (and `~71%` on `InferredBugs`), but complex code (`11+` branches) pulls the average down to `62–63%`.
2. **"How do you know there is no data leakage?"**
   We group connected components by repository family, commit/pair ID, exact hash, normalized hash, and SimHash near-duplicates, then run `verify_no_leakage()` and 5 confounder probes. Zero cross-split overlaps exist, and all confounder classifiers sit near `0.50–0.53`.
3. **"Why did you keep `hybrid_ensemble` as default if `localized_block_mil` scored higher on test?"**
   Scientific discipline: `hybrid_ensemble` won on validation (`63.83%` vs `63.78%`). Switching to `localized_block_mil` after seeing test scores would be test-set peeking.
4. **"Why didn't CodeBERT or UniXcoder beat classical AST + Roslyn models?"**
   Frozen mean+max pooling turns an entire snippet into one vector, diluting 1–4 line null/disposal fixes. In contrast, targeted AST/Roslyn features directly count unguarded dereferences and unmanaged disposables.
5. **"Why did `localized_block_mil` help on complex code?"**
   Splitting a large method into smaller control blocks and 4-statement windows reduces dilution. It gained `+0.9%` to `+1.2%` accuracy on moderate/high/very-high complexity code while shrinking the model by `115×` (`1.64 MB` vs `188 MB`).
6. **"Why is Clean recall much higher than Bugged recall?"**
   Accuracy-maximizing thresholds (`0.51–0.54`) on balanced data favor precision on the positive class when probabilities overlap. Lowering the threshold raises Bugged recall but lowers Clean recall and slightly reduces overall accuracy.
7. **"Is the FluentValidation demo cherry-picked?"**
   It is a real, Apache-2.0 bug fix from an unseen repository family chosen for clarity and license cleanliness. We explicitly state in our README and presentation that a single short method does not replace the `62–63%` benchmark across `1,954` held-out samples.
8. **"What happens if `.NET 9` or NuGet packages are missing?"**
   Roslyn gracefully reports unresolved packages (`unresolved_packages`) and falls back to `NaN` for missing context features (or `0` for unavailable base Roslyn), while Tree-sitter AST analysis keeps running normally.
9. **"What happened to the legacy `baseline_test_280` benchmark test?"**
   That optional historical `280`-sample file was absent from this workspace copy before rebuilding. We did **not** fabricate it or drop coverage — we separated it into `test_optional_legacy_baseline_benchmark_integrity()` (explicitly `SKIPPED` when absent) while keeping all canonical split and leakage assertions mandatory and passing (`3 passed, 1 skipped`).
10. **"How would you push accuracy closer to 80%?"**
    Pair buildable `.sln` projects with full Roslyn call graphs, supervise models at the exact **diff-line / AST-edit level**, and validate on a **brand-new locked test set**.
