# Real-World GitHub Demonstration (`FluentValidation/FluentValidation`)

This folder contains an independently verified, real-world C# bug-fix pair from an open-source repository whose **entire repository family (`fluentvalidation`) is absent from `train`, `val`, and `test`**.

## Source & Provenance

| Field | Value |
|---|---|
| **Repository** | [FluentValidation/FluentValidation](https://github.com/FluentValidation/FluentValidation) |
| **License** | `Apache-2.0` ([License.txt](https://github.com/FluentValidation/FluentValidation/blob/bae8916523805170e5dee6ee3e23c2937d2e2ec3/License.txt)) |
| **Linked Issue** | [#2361](https://github.com/FluentValidation/FluentValidation/issues/2361) |
| **Fixed Commit SHA** | `bae8916523805170e5dee6ee3e23c2937d2e2ec3` ([Commit](https://github.com/FluentValidation/FluentValidation/commit/bae8916523805170e5dee6ee3e23c2937d2e2ec3)) |
| **Parent Commit SHA** | `943979089b55664ceb8390547ea1eb84ee99252a` |
| **Original File** | `src/FluentValidation/TestHelper/TestValidationResult.cs` |
| **Method** | `TestValidationResult.NormalizePropertyName(string propertyName)` |
| **Bug Category** | `NULL_DEREFERENCE` (`ArgumentNullException` when `PropertyName` is `null`) |
| **Ground-Truth Evidence** | Commit message + linked issue `#2361` + regression tests added in `src/FluentValidation.Tests/ValidatorTesterTester.cs` (`+15` lines in the same commit) |
| **Dataset Exclusion Check** | Verified absent by repository name, `repo_family`, commit SHA, exact code hash, and normalized code hash from `train`, `val`, and `test` |

Full machine-readable metadata is stored in [provenance.json](provenance.json).

## Bug Fix Diff

```diff
 private static string NormalizePropertyName(string propertyName) {
-    return Regex.Replace(propertyName, @"\[.*\]", string.Empty);
+    return propertyName is null ? null : Regex.Replace(propertyName, @"\[.*\]", string.Empty);
 }
```

## How to Reproduce (Offline, Zero Extra Downloads)

From the project root directory:

### Default Model (`hybrid_ensemble`)

```bash
.venv/bin/python -m application.cli predict --file 2_Dataset/real_world_demo/sample_bugged.cs
.venv/bin/python -m application.cli predict --file 2_Dataset/real_world_demo/sample_fixed.cs
```

### Localized Block-Level MIL Model (`localized_block_mil`)

```bash
.venv/bin/python -m application.cli predict --file 2_Dataset/real_world_demo/sample_bugged.cs --model-dir 4_Build/models/localized_block_mil
.venv/bin/python -m application.cli predict --file 2_Dataset/real_world_demo/sample_fixed.cs --model-dir 4_Build/models/localized_block_mil
```

## Recorded Prediction Results

The full JSON outputs are saved in [demo_prediction_output.json](demo_prediction_output.json).

| Model | Sample | Ground Truth | Predicted | Bugged Prob | Clean Prob | Threshold | Latency |
|---|---|---|---|---:|---:|---:|---:|
| **`hybrid_ensemble` (Default)** | `sample_bugged.cs` | `Bugged` | **`Bugged`** | `75.80%` | `24.20%` | `0.5099` | `1,961.06 ms` |
| **`hybrid_ensemble` (Default)** | `sample_fixed.cs` | `Clean` | **`Clean`** | `30.40%` | `69.60%` | `0.5099` | `1,820.85 ms` |
| **`localized_block_mil`** | `sample_bugged.cs` | `Bugged` | **`Bugged`** | `80.72%` | `19.28%` | `0.5226` | `180.03 ms` |
| **`localized_block_mil`** | `sample_fixed.cs` | `Clean` | **`Clean`** | `24.96%` | `75.04%` | `0.5226` | `168.41 ms` |

## Honest Explanation

Both models correctly distinguish the defective version from the fixed version on this unseen real-world method:

- Adding `propertyName is null ? null : ...` creates a direct null-safety guard before calling `Regex.Replace(...)`.
- For `hybrid_ensemble`, the estimated Bugged probability dropped by **`45.39` percentage points** (`75.80%` → `30.40%`).
- For `localized_block_mil`, the estimated Bugged probability dropped by **`55.76` percentage points** (`80.72%` → `24.96%`), and the single-block risk score dropped from `0.6456` to `0.4127`, while running ~`10x` faster.

**Important caveat:** One clean demonstration pair does **not** prove high overall accuracy. This method is short (`3` lines, low cyclomatic complexity), which is where the models perform best (`~68%` accuracy on low-complexity test code). Across all `1,954` held-out test samples (including large, complex methods and classes), overall accuracy is `61.98%` (`hybrid_ensemble`) and `62.64%` (`localized_block_mil`). The classifier is a statistical aid, not a formal bug prover.
