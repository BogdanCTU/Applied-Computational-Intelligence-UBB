# Forensic Dataset Audit — `v5.0.0` & `v6.0.0` Root-Cause Investigation -> `v7.0.0` Corrections

## 1. `v6.0.0` Audit Scope & Findings (`v6.0.0` -> `v7.0.0`)

- **Audited Artifacts:** `1_Database/Datasets/v6/csharp_bug_detection_v6.0.0.parquet` (`4,707` methods across `351` repositories) + `real_world_eval_v6.0.0.parquet` isolation list.
- **Reproducible Command:** `PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector audit-v6`
- **Machine-Readable Report:** `3_TestResults/v7/forensic_dataset_audit_v6.json`
- **Critical Mislabeled-Null Bug & Residual Noise Identified:**
  - `281 / 595` (`47.23%`) GitHub `NULL_DEREFERENCE` pairs in `v6.0.0` were mislabeled due to `r"\bif\s*\("` inside `filters._NULL_PATTERN_RE` matching ordinary `if (...)` statements alongside `null` tokens.
  - `59` InferredBugs `NULL_DEREFERENCE` pairs failed strict null-guard diff verification.
  - `72` UI/cosmetic commits and `268` unspecific non-defect diffs entered `v6.0.0`.
- **Implemented `v7.0.0` Corrections (`2_SourceCode/bug_detector/collection/v7_dataset_builder.py`):**
  - Removed `r"\bif\s*\("` from `_NULL_PATTERN_RE`, tightened UI/cosmetic and weak-diff filters (`filters.py`), excluded all `25` repositories of `real_world_eval_v6.0.0` permanently, and built `v7.0.0` (`4,540` methods, `323` repos, `16,921` logged exclusions) + frozen `real_world_eval_v7.0.0` (`520` methods, `16` active of `25` unseen MSBuild repos, `2,472` logged exclusions, `0` cross-dataset overlap).

---

## 2. Preserved `v5.0.0` Audit Scope & Reproducibility (`v5.0.0` -> `v6.0.0`)

- **Audited Artifacts:** `1_Database/Datasets/v5/csharp_bug_detection_v5.0.0.parquet` (`5,275` methods across `637` repositories), `1_Database/SQLite/bug_detector_v5.db`, `3_TestResults/v5/error_analysis.json`, and raw `1_Database/External/InferredBugs/inferredbugs/csharp/` (`2,891` directories).
- **Reproducible Command:** `PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector audit-v5`
- **Machine-Readable Report:** `3_TestResults/v6/forensic_dataset_audit_v5.json`

## 2. Quantified Findings Across All `v5.0.0` Sources

### 2.1 Test, Spec, Mock, and Non-Production Contamination

In `v5.0.0`, `_TEST_PATH_RE` only matched standalone directory names like `/Tests/`, missing dotted project names (`Fleck.Tests/`, `RPGCore.Demo.BoardGame.UnitTests/`, `InstaSharper.Tests/`, `ChameleonForms.Tests/`, `Nancy.Tests/`) and test attributes (`[Test]`, `[Fact]`, `[Theory]`):

| `label_source` | Total (`v5.0.0`) | Path Contamination | Test Attributes | Any Test/Non-Prod Signal |
| --- | ---: | ---: | ---: | ---: |
| `inferredbugs_infersharp` | `1,383` | `292` (`21.11%`) | `198` | `304` (`21.98%`) |
| `inferredbugs_post_fix` | `1,368` | `296` (`21.64%`) | `203` | `308` (`22.51%`) |
| `github_bugfix_commit` | `881` | `22` (`2.50%`) | `12` | `22` (`2.50%`) |
| `github_post_fix` | `887` | `22` (`2.48%`) | `12` | `22` (`2.48%`) |
| `verified_hard_negative` | `756` | `35` (`4.63%`) | `0` | `35` (`4.63%`) |

### 2.2 Why `inferredbugs_post_fix` Had `77.92%` FPR in `v5.0.0`

Forensic inspection of the `1,166` complete `InferredBugs` pairs in `v5.0.0` (plus all `2,891` raw directories) revealed five concrete causes:

1. **Unfixed or Unrelated Commits (`771 / 1,166` complete pairs):**
   - `492` `DOTNET_RESOURCE_LEAK` pairs added **no** `using`, `Dispose()`, `DisposeAsync()`, `Close()`, or `finally` block in the target method.
   - `120` `DOTNET_RESOURCE_LEAK` pairs only removed an allocation unrelated to disposal.
   - `159` `NULL_DEREFERENCE` / `NULLPTR_DEREFERENCE` pairs (`127` + `32`) added **no** null check, `?.`, `??`, `IsNullOrEmpty`, `TryGet`, or guard branch.
   - `12` pairs had identical method bodies once comments and attributes were stripped.
2. **InferSharp Ownership-Transfer False Positives (`113 / 1,166` complete pairs, `164` raw):**
   - InferSharp flagged methods that legitimately transfer ownership via `return` (`"Leaked resource return of type..."`) or assign to fields (`"Leaked resource this...."`).
3. **Wrong Overload / Method Extraction (`28 / 1,166` post-fix, `2 / 1,166` pre-fix):**
   - Applying `file_before` line numbers to `file_after` selected a different overload in `28` cases.
4. **Orphaned Half-Pairs (`533 / 2,526` pairs across `v5.0.0`):**
   - `217` `inferredbugs_infersharp`, `202` `inferredbugs_post_fix`, `60` `github_post_fix`, and `54` `github_bugfix_commit` samples lost their partner during deduplication, leaving unbalanced singletons.
5. **Source/Complexity Confounding:**
   - `verified_hard_negative` (`cc >= 4`, `lloc >= 12`) had mean `cc = 7.58`, while `inferredbugs` had mean `cc = 3.74` with zero simple clean methods (`cc = 1..3`), encouraging a style/complexity shortcut.

### 2.3 Concrete C# False-Positive Examples Investigated

| `v5.0.0` Sample ID | `v5` `p(BUG)` | File & Method | Forensic Root Cause |
| --- | ---: | --- | --- |
| `ib_RPGCore_1_fix` | `0.6608` | `src/RPGCore.Demo.BoardGame.UnitTests/GameBoardShould.cs` :: `RotateBuildings` | Unit test (`[Test]`); diff only deleted `var explorer = new PackageExplorer();` |
| `ib_Facepunch.Steamworks_1_fix` | `0.6540` | `Facepunch.Steamworks/BaseSteamworks.cs` :: `AddCallback` | Wrong overload extracted (`AddCallback<T, TSmall>` instead of `AddCallback<T>`); diff added no disposal |
| `ib_Tommy_1_fix` | `0.6540` | `Tommy.Extensions.Configuration/TomlConfigurationFileParser.cs` :: `ParseStream` | Post-fix method still calls `TOML.Parse(new StreamReader(input))` without `using`; diff only deleted `_data.Clear();` |
| `ib_Hangfire_14_fix` | `0.6528` | `HangFire.SqlServer/SqlServerStorage.cs` :: `CreateMonitoring` | InferSharp ownership-transfer FP (`Leaked resource return of type SqlServerMonitoringApi`) |
| `ib_Hangfire_5_fix` | `0.6270` | `HangFire/Server/JobServer.cs` :: `StartServer` | InferSharp ownership-transfer FP (`Leaked resource this._serverWatchdog`) + orphaned half-pair |
| `ib_ChameleonForms_1_fix` | `0.6356` | `ChameleonForms.Tests/.../ButtonTests.cs` :: `Output_button_when_button_with_content_specified` | Unit test (`[Test]`) + diff only renamed `TwitterBootstrapFormTemplate` |
| `ib_Fleck_1_fix` / `ib_Fleck_2_fix` | `0.6335`–`0.6348` | `src/Fleck.Tests/WebSocketServerTests.cs` | Unit test (`[Test]`) + diff added `new X509Certificate2()` without disposal |

## 3. Implemented `v6.0.0` Corrections (`2_SourceCode/bug_detector/collection/`)

All corrections are preserved in `v6.0.0` without modifying `v5.0.0`:
1. `filters.py`: strict `NON_PRODUCTION_PATH_RE` (catching `.Tests/`, `.UnitTests/`, `*Tests.cs`, mocks, fixtures, demos, samples) + `[Fact]`/`[Test]`/`Assert.` checks + comment/attribute-stripped body equality check.
2. `inferredbugs_ingestor.py` (`strict_v6_validation=True`): excludes ownership-transfer FPs, verifies method match against `method_before.txt`/`method_after.txt`, and requires diff-level disposal/null-guard fixes (`964` raw -> `574` deduplicated across `192` repos).
3. `hard_negative_collector.py` (`include_ordinary_clean=True`): collects both complex (`verified_hard_negative`) and simple (`verified_ordinary_clean`, `1 <= cc < 4`) unit-test-backed production methods to remove complexity confounding.
4. `deduplicator.py` (`drop_orphaned_pairs=True`): drops orphaned half-pairs when one partner is excluded (`245` removed in `v6.0.0`).
5. `v6_dataset_builder.py`: freezes `25` completely unseen repositories (`real_world_eval_repos_manifest.json`) before building `v6.0.0` (`4,707` methods, `351` repos) and `real_world_eval_v6.0.0` (`1,067` methods, `25` repos).
