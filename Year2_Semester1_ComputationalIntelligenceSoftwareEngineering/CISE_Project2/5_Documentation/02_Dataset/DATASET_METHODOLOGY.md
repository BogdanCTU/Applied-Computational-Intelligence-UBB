# Dataset Methodology — CISE Bug Detector (`v5.0.0` Preserved & `v6.0.0` Corrected)

## 1. Preserved `v5.0.0` vs. Corrected `v6.0.0`

The original `v5.0.0` corpus (`5,275` methods across `637` repositories) is preserved intact in `1_Database/Datasets/v5/`. A forensic audit (`3_TestResults/v6/forensic_dataset_audit_v5.json`) uncovered test/mock contamination, unfixed InferredBugs commits, InferSharp ownership-transfer false positives, wrong-overload extraction, orphaned half-pairs, and complexity confounding. To address these without altering `v5.0.0`, `v6.0.0` was built in `1_Database/Datasets/v6/`:

| Metric | `v5.0.0` (Preserved) | `v6.0.0` (Cleaned Dev/Test) | `real_world_eval_v6.0.0` (Locked Unseen Eval) |
| --- | ---: | ---: | ---: |
| Candidate records inspected | `12,030` | `15,691` | `3,356` |
| Excluded records (logged) | `6,755` | `10,984` | `2,284` |
| Valid methods retained | `5,275` | `4,707` | `1,067` |
| `BUG` (`1`) methods | `2,264` (`42.92%`) | `1,509` (`32.06%`) | `347` (`32.52%`) |
| `CLEAN` (`0`) methods | `3,011` (`57.08%`) | `3,198` (`67.94%`) | `720` (`67.48%`) |
| Distinct repositories | `637` | `351` | `25` |
| Missing metadata fields | `0` | `0` | `0` |
| CSV SHA-256 | `923bec441606...` | `21b77609ba91...` | `e4c7051baba4...` |

## 2. Label Sources & Verification Evidence (`v6.0.0`)

1. **Verified Microsoft InferredBugs (`inferredbugs_infersharp` `287`, `inferredbugs_post_fix` `287`, `192` repos):**
   - Excluded all test/spec/mock/demo/sample files (`is_test_or_generated_method`), InferSharp ownership-transfer FPs (`return` / `this.`), wrong-overload matches (`_pick_matching_method_by_snippet`), and pairs where the method diff lacked a concrete disposal or null-guard fix (`is_inferredbugs_diff_verified`).
2. **Verified GitHub Bug-Fix Pairs (`github_bugfix_commit` `1,222`, `github_post_fix` `1,222`, `89` repos):**
   - Mined from full-history local GitHub repository mirrors in `1_Database/Repositories/` with strict commit-message filtering, focused diff limits (`<= 3` `.cs` files, `<= 2` changed methods/file), test/generated exclusion, body-identical rejection, and diff-based bug categorization (`classify_diff_defect_category`).
3. **Test-Backed Clean Production Methods (`verified_hard_negative` `758`, `verified_ordinary_clean` `931`, `70` disjoint repos):**
   - Production methods from files with zero recent bug-fix commits whose class/method is referenced by unit tests in the same repository.
   - Including both complex (`cc >= 4`, `lloc >= 12`) and ordinary (`1 <= cc < 4`, `4 <= lloc <= 25`) clean methods prevents the model from equating high complexity with `CLEAN`.

## 3. Deduplication & Zero-Leakage Isolation

- `deduplicate_and_validate_records(..., drop_orphaned_pairs=True)` removes cross-label hash collisions (`578`), same-label duplicates (`172`), and orphaned half-pairs (`245`), guaranteeing every bug-fix pair in `v6.0.0` is complete and balanced.
- `real_world_eval_v6.0.0` was frozen across `25` completely unused local C# repositories (`1_Database/Datasets/v6/real_world_eval_repos_manifest.json`) **before** building `v6.0.0`, with programmatic assertions guaranteeing `0` shared repositories, `0` shared lowercase repo names, and `0` shared `source_hash` values across `v5.0.0`, `v6.0.0`, and `real_world_eval_v6.0.0`.
