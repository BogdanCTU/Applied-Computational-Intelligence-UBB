# `v8.0.0` Dataset Audit Report

This document audits both newly constructed datasets for **CISE Project 2 (`v8.0.0`)**:

1. **`v8.0.0`** — Supervised training, validation, and split-isolated test corpus (`1_Database/Datasets/v8/csharp_bug_detection_v8.0.0.{parquet,csv}`, audit JSON: [`csharp_bug_detection_v8.0.0_audit.json`](file:///Users/stefanapopa/Documents/8%29%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2/1_Database/Datasets/v8/csharp_bug_detection_v8.0.0_audit.json)).
2. **`frozen_eval_v8.0.0`** — Locked, zero-overlap unseen benchmark reserved strictly for final evaluation and professor manual inspection (`1_Database/Datasets/v8/frozen_eval_v8.0.0.{parquet,csv}`, frozen manifest: [`frozen_eval_v8_repos_manifest.json`](file:///Users/stefanapopa/Documents/8%29%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2/1_Database/Datasets/v8/frozen_eval_v8_repos_manifest.json), audit JSON: [`frozen_eval_v8.0.0_audit.json`](file:///Users/stefanapopa/Documents/8%29%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2/1_Database/Datasets/v8/frozen_eval_v8.0.0_audit.json)).

---

## 1. Total Samples & Class Distribution

| Dataset | Total Inspected | Excluded | Retained Valid | `BUG` (1) | `CLEAN` (0) | `BUG` Ratio | SHA-256 |
|---|---|---|---|---|---|---|---|
| `v8.0.0` | `26,380` | `25,508` | `872` | `251` | `621` | `0.2878` | `10bf2767971a11f8d3942cbd204c0f5750bb1681e928b227c0d6a42abb2a3d0b` |
| `frozen_eval_v8.0.0` | `5,859` | `5,702` | `157` | `42` | `115` | `0.2675` | `bb5789cf71c2dbe42d4bf4cd6b8a12cf526e9c8199cb5b7e1d6cab89fb1471f5` |

### Split Partition Distribution (`v8.0.0`, repository-grouped)
- `dev`: `594` samples (`190` `BUG`, `404` `CLEAN` across `136` repositories)
- `independent_test`: `189` samples (`61` `BUG`, `128` `CLEAN` across `38` repositories)
- `hard_negative_test`: `89` samples (`0` `BUG`, `89` `CLEAN` across `10` repositories)
- Chronological audit split inside non-test repos: `temporal_train = 199`, `temporal_test = 77` (`48` `BUG`, `29` `CLEAN` across `21` repositories)

---

## 2. Repository Distribution

### Summary by Source Origin
- **`v8.0.0`**: `184` distinct repositories (`58` `inferredbugs`, `83` `github_bugfix`, `43` `hard_negative`).
- **`frozen_eval_v8.0.0`**: `23` distinct repositories (`1` `inferredbugs`, `14` `github_bugfix`, `8` `hard_negative`) selected from a frozen manifest of `30` GitHub mirrors and `45` InferSharp C# directories.

### Top Repositories in `v8.0.0`
Top contributors are capped at `<= 16` samples per repository (`0x90d/videoduplicatefinder`, `2dust/v2rayN`, `Cysharp/ZLinq`, `Jackett/Jackett`, `NLog/NLog`, `Shane32/QRCoder`, `TheAlgorithms/C-Sharp`, `aspnet-contrib/AspNet.Security.OAuth.Providers`, `bchavez/Bogus`, `cake-build/cake`, `coding-horror/basic-computer-games`, `dotnet/eShop`, `dotnet/reactive`, `dotnet/wpf`, `huiyadanli/RevokeMsgPatcher`, `microsoft/VFSForGit`, `shimat/opencvsharp`, `sqlkata/querybuilder`: `16` clean each; `inferredbugs/ruckzuck`: `15` [`8 BUG / 7 CLEAN`]; `dbrizov/NaughtyAttributes`: `13` [`7 BUG / 6 CLEAN`]).

### Complete Repository Breakdown in `frozen_eval_v8.0.0` (`23` repos)
- `App-vNext/Polly` (`16` CLEAN), `DapperLib/Dapper` (`16` CLEAN), `MudBlazor/MudBlazor` (`15` CLEAN), `Fody/Fody` (`14` CLEAN), `Jeric-X/SyncClipboard` (`12` CLEAN), `RevenantX/LiteNetLib` (`10`: `6` BUG / `4` CLEAN), `dotnetcore/CAP` (`10`: `7` BUG / `3` CLEAN), `Tyrrrz/DiscordChatExporter` (`8` CLEAN), `ZiggyCreatures/FusionCache` (`8` CLEAN), `Flow-Launcher/Flow.Launcher` (`7`: `4` BUG / `3` CLEAN), `MassTransit/MassTransit` (`6`: `5` BUG / `1` CLEAN), `shadowsocks/shadowsocks-windows` (`6`: `5` BUG / `1` CLEAN), `aspnetboilerplate/aspnetboilerplate` (`5`: `3` BUG / `2` CLEAN), `Facepunch/sbox-public` (`5` CLEAN), `huynhsontung/Screenbox` (`4`: `2` BUG / `2` CLEAN), `modelcontextprotocol/csharp-sdk` (`3`: `2` BUG / `1` CLEAN), `AngleSharp/AngleSharp` (`2`: `1` BUG / `1` CLEAN), `JoshClose/CsvHelper` (`2` BUG), `PowerShell/PSReadLine` (`2`: `1` BUG / `1` CLEAN), `anjoy8/Blog.Core` (`2`: `1` BUG / `1` CLEAN), `dotnet-state-machine/stateless` (`2` BUG), `inferredbugs/OpenNos` (`1` CLEAN), `LagrangeDev/Lagrange.Core` (`1` BUG).

---

## 3. Label Provenance & Confidence Distribution

### `label_source` Counts

| Label Source | `v8.0.0` | `frozen_eval_v8.0.0` | Evidence Rule |
|---|---|---|---|
| `github_bugfix_commit` | `174` | `42` | Method-level structural/Roslyn fix evidence (`verify_method_defect_evidence`) |
| `github_post_fix` | `102` | `20` | Verified fix removed defect signal + no subsequent bugfix commit on same file |
| `inferredbugs_infersharp` | `77` | `0` | InferSharp trace + diff-verified defect evidence |
| `inferredbugs_post_fix` | `65` | `1` | Verified post-fix InferSharp twin passing residual checks |
| `verified_hard_negative` | `203` | `40` | Test-backed high-complexity clean method, zero defect signals, clean file history |
| `verified_ordinary_clean` | `251` | `54` | Test-backed ordinary clean method, zero defect signals, clean file history |

### `verification_status` & `label_confidence`
- **`v8.0.0` `verification_status`**: `test_backed_verified` (`454`), `evidence_verified_bugfix` (`174`), `post_fix_evidence_verified` (`167`), `static_analyzer_plus_diff_verified` (`77`).
- **`v8.0.0` `label_confidence`**: `high` (`611`), `standard` (`251`), `medium` (`10`).
- **`frozen_eval_v8.0.0` `verification_status`**: `test_backed_verified` (`94`), `evidence_verified_bugfix` (`42`), `post_fix_evidence_verified` (`21`).
- **`frozen_eval_v8.0.0` `label_confidence`**: `high` (`103`), `standard` (`54`).
- **Required metadata completeness**: `0` missing values across all `18` required metadata columns in both datasets.

---

## 4. Manual Verification Status

No human labels were fabricated during automated construction:
- **`v8.0.0` `manual_verification_status`**: `pending = 872` (`100%`).
- **`frozen_eval_v8.0.0` `manual_verification_status`**: `pending = 157` (`100%`).

Human label curation uses `export-annotations` / `import-annotations` (`1_Database/Datasets/v8/annotations/v8.0.0_annotation_queue.{csv,json}`).

---

## 5. Excluded Samples & Exclusion Reasons

`v8_evidence_verifier.py` rejected `25,508` candidates during `v8.0.0` construction and `5,702` candidates during `frozen_eval_v8.0.0` construction:

| Exclusion Reason | `v8.0.0` Count | `frozen_eval_v8.0.0` Count |
|---|---|---|
| `excluded_non_defect_commit` | `20,431` | `4,572` |
| `companion_method_without_defect_evidence` | `1,254` | `309` |
| `insufficient_defect_evidence` | `905` | `188` |
| `test_or_nonprod_file` | `891` | `66` |
| `leak_no_disposal_fix` | `450` | `48` |
| `null_no_strict_guard_fix` | `422` | `147` |
| `ui_or_xaml_view_path` | `290` | `37` |
| `ambiguous_changed_methods` | `165` | `27` |
| `identical_body_after_strip` | `153` | `25` |
| `ib_ownership_transfer_fp` | `119` | `4` |
| `leak_removed_allocation_only` | `97` | `5` |
| `postfix_subsequently_bugfixed` | `70` | `20` |
| `unsupported_inferredbugs_type` | `64` | `3` |
| `trivial_or_empty_method` | `64` | `13` |
| `no_unit_test_evidence` | `31` | `0` |
| `nonprod_demo_or_harness_path` | `30` | `30` |
| `duplicate_source_hash` | `23` | `1` |
| `postfix_still_has_defect_signal` | `15` | `5` |
| `syntax_error_in_commit_file` | `12` | `1` |
| `excessive_method_rewrite` | `6` | `1` |
| `clean_candidate_has_undisposed_resource` | `3` | `0` |
| `clean_candidate_has_structural_defect_signal` | `3` | `0` |
| `postfix_residual_undisposed_resource` | `3` | `0` |
| `empty_or_identical_source` | `3` | `0` |
| `empty_commit_message` | `2` | `0` |
| `cross_label_hash_conflict` | `2` | `0` |
| `cross_dataset_hash_overlap` | `—` | `100` |

---

## 6. Duplicate & Near-Duplicate Analysis

Exact deduplication + 5-gram token Jaccard near-duplicate analysis (`similarity_threshold = 0.90`, `ngram_size = 5`):
- **`v8.0.0`**: `897` pre-dedup -> `2` `cross_label_hash_conflicts_excluded`, `23` `same_label_duplicates_removed`, `872` retained. Cross-repo near-duplicates (`>= 0.90`): `0` removed; within-repo non-pair near-duplicates: `1`; complete verified pre/post pairs: `166` (mean twin 5-gram Jaccard `0.656`, median `0.6842`).
- **`frozen_eval_v8.0.0`**: `100` cross-dataset hash overlaps removed against `v5`/`v6`/`v7`/`v8`, `1` same-label exact duplicate removed, `157` retained, `0` cross-repo near-duplicates, `0` cross-split near-duplicates vs `v8.0.0`, `20` complete verified pairs (mean twin 5-gram Jaccard `0.6945`, median `0.7561`).

---

## 7. Data Leakage Analysis

- `repo_overlap_dev_test`: **`0`**
- `short_name_overlap_dev_test`: **`0`**
- `pair_id_overlap_dev_test`: **`0`**
- `source_hash_overlap_dev_test`: **`0`**
- `permanently_excluded_eval_overlap` (`real_world_eval_v6` / `real_world_eval_v7`): **`0`**
- `frozen_eval_v8.0.0` overlap with `v8.0.0` and `rw6`/`rw7`: **`0` repos, `0` short-names, `0` source hashes, `0` near-duplicates**.

---

## 8. Defect Category Distribution

| Category | `v8.0.0` | `frozen_eval_v8.0.0` |
|---|---|---|
| `NONE` | `621` | `115` |
| `NULL_DEREFERENCE` | `173` | `32` |
| `RESOURCE_LEAK` | `58` | `4` |
| `EXCEPTION_HANDLING` | `17` | `2` |
| `BOUNDARY_OR_INDEX_ERROR` | `0` | `3` |
| `ASYNC_CONCURRENCY_DEFECT` | `3` | `1` |

---

## 9. Dataset Limitations

1. All automated samples start with `manual_verification_status='pending'` until reviewed by a human annotator or professor.
2. Method extraction from historical Git commits runs single-file BCL semantic compilation (`RoslynPreprocessor.dll`) rather than full MSBuild solution restore across every historical SHA.
3. Post-fix `CLEAN` twins are verified against residual known defect patterns and absence of later bug-fix commits on the same file, which establishes absence of detected local defect patterns rather than formal proof of total functional correctness.
4. `BOUNDARY_OR_INDEX_ERROR` (`0` in `v8.0.0`, `3` in `frozen_eval_v8.0.0`) and `ASYNC_CONCURRENCY_DEFECT` (`3` in `v8.0.0`, `1` in `frozen_eval_v8.0.0`) are sparsely represented under strict evidence gates compared with `NULL_DEREFERENCE` (`173`) and `RESOURCE_LEAK` (`58`).
