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
