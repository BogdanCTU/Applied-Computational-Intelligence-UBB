# Dataset Methodology — CISE Bug Detector (`v5.0.0`, `v6.0.0` Preserved & `v7.0.0`)

## 1. Corpus Evolution (`v5.0.0` -> `v6.0.0` -> `v7.0.0`)

Both `v5.0.0` (`1_Database/Datasets/v5/`) and `v6.0.0` (`1_Database/Datasets/v6/`, `real_world_eval_v6.0.0`) are preserved intact. Following the `v6.0.0` forensic audit (`3_TestResults/v7/forensic_dataset_audit_v6.json`), **`v7.0.0`** was constructed in `1_Database/Datasets/v7/` by fixing the `\bif\s*\(` regex mislabeling bug (`281/595` GitHub null pairs in `v6.0.0`), tightening UI/cosmetic and weak-diff filters, requiring strict null/disposal verification in InferredBugs, and permanently excluding all `25` repositories of `real_world_eval_v6.0.0`:

| Metric | `v5.0.0` (Preserved) | `v6.0.0` (Preserved) | `v7.0.0` (Current Dev/Test) | `real_world_eval_v7.0.0` (Unseen Eval) |
| --- | ---: | ---: | ---: | ---: |
| Candidate records inspected | `12,030` | `15,691` | `21,461` (`4,540` + `16,921` excl.) | `2,996` (`520` + `2,472` excl.) |
| Excluded records (logged) | `6,755` | `10,984` | `16,921` | `2,472` |
| Valid methods retained | `5,275` | `4,707` | `4,540` | `520` |
| `BUG` (`1`) methods | `2,264` (`42.92%`) | `1,509` (`32.06%`) | `1,792` (`39.47%`) | `238` (`45.77%`) |
| `CLEAN` (`0`) methods | `3,011` (`57.08%`) | `3,198` (`67.94%`) | `2,748` (`60.53%`) | `282` (`54.23%`) |
| Distinct repositories | `637` | `351` | `323` | `16` active (of `25` frozen) |
| Missing metadata fields | `0` | `0` | `0` | `0` |
| Parquet SHA-256 (prefix) | `923bec441606...` | `21b77609ba91...` | `f93a7104072d...` | `208869fc2c4b...` |

## 2. Label Sources, Categories & Verification (`v7.0.0`)

1. **Verified GitHub Bug-Fix Pairs (`github_bugfix_commit` `1,555`, `github_post_fix` `1,555`):** Mined from local mirrors excluding `real_world_eval_v6.0.0` & `real_world_eval_v7.0.0` repos, with fixed `filters.py` null-guard regex, strict commit-message/UI/weak-diff filtering, balanced pair checks (`drop_orphaned_pairs=True`), and defect categorization (`NULL_DEREFERENCE` `668`, `LOGIC_OR_CORRECTNESS_DEFECT` `517`, `RESOURCE_LEAK` `202`, `BOUNDARY_OR_INDEX_ERROR` `174`, `EXCEPTION_HANDLING` `125`, `ASYNC_CONCURRENCY_DEFECT` `106` across `v7.0.0`).
2. **Verified Microsoft InferredBugs (`inferredbugs_infersharp` `237`, `inferredbugs_post_fix` `237`):** Test/demo/ownership-transfer/overload-mismatch/unverified-null diffs excluded.
3. **Test-Backed Clean Production (`verified_ordinary_clean` `514`, `verified_hard_negative` `442`):** Production methods referenced by unit tests with clean commit history, covering both complex and ordinary cyclomatic complexity.

## 3. Deduplication & Zero-Leakage Isolation

- Cross-label hash collisions, same-label duplicates, and orphaned half-pairs (`drop_orphaned_pairs=True`) are removed before partitioning (`dev` `3,385` / `242` repos, `independent_test` `892` / `69` repos, `hard_negative_test` `263` / `12` repos).
- `real_world_eval_v7_repos_manifest.json` froze `25` unseen MSBuild-capable repositories (`16` yielded `520` valid pairs; `9` small/UI repos yielded `0` strict defect pairs) with programmatically verified `0` repository, lowercase-repo, and `source_hash` overlap across `v7.0.0`, `real_world_eval_v6.0.0`, and `real_world_eval_v7.0.0`.

---

## 4. `v8.0.0` Redesign — Evidence-Verified Method-Level Dataset & `frozen_eval_v8.0.0`

Following the `v7.0.0` diagnostic audit (`V7_DIAGNOSTIC_AUDIT_AND_RESEARCH_DIRECTION.md`), `v8.0.0` rebuilt the corpus from scratch (`2_SourceCode/bug_detector/collection/v8_dataset_builder.py` and `v8_evidence_verifier.py`) with strict method-level defect evidence rather than commit-level assumptions:

| Metric | `v8.0.0` (Train/Val/Test) | `frozen_eval_v8.0.0` (Locked Unseen) |
| --- | ---: | ---: |
| Candidate records inspected | `26,380` | `5,859` |
| Excluded candidates (logged) | `25,508` | `5,702` |
| Valid methods retained | `872` | `157` |
| `BUG` (`1`) methods | `251` (`28.78%`) | `42` (`26.75%`) |
| `CLEAN` (`0`) methods | `621` (`71.22%`) | `115` (`73.25%`) |
| Distinct repositories | `184` | `23` (of `75` frozen manifest entries) |
| Exact / 5-gram near-dup (`>= 0.90`) cross-repo leakage | `0` | `0` |
| `manual_verification_status` | `872` `pending` (`100%`) | `157` `pending` (`100%`) |

### Key `v8.0.0` Evidence & Anti-Leakage Rules
1. **No Auto-Labeling of Commit Siblings:** Every modified C# method must pass `verify_method_defect_evidence` (bound-symbol null-guard deltas, net `using`/`.Dispose()` resource disposal deltas, catch refinement, or `async`/lock/bounds diffs) after excluding non-defect commits (`20,431` in `v8.0.0`), companion methods without direct fix evidence (`1,254`), and UI/XAML/Demo/TestHarness paths.
2. **Post-Fix `CLEAN` Verification:** `verify_postfix_clean_evidence` rejects any post-fix twin that retains residual defect signals (`15` + `3` in `v8.0.0`) or sits in a file touched by a subsequent bug-fix commit (`70` in `v8.0.0`).
3. **Provenance & Confidence Tracking:** Stores `label_confidence` (`high`, `medium`, `standard`), `evidence_summary_json`, `commit_message`, and `manual_verification_status` (`pending` by default; zero fabricated human labels) in SQLite migration `004_v8_provenance_and_manual_eval.sql`. Full breakdown in [`V8_DATASET_AUDIT_REPORT.md`](../05_Evaluation/V8_DATASET_AUDIT_REPORT.md).
