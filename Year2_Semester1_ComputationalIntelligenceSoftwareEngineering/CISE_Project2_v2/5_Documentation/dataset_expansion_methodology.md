# Dataset Expansion Methodology (`v3_expanded`)

## 1. Motivation and Staged Target

Deep quality auditing of `v2_audited` (`1,394` samples across `351` repositories) revealed two structural bottlenecks limiting unseen-repository generalization:
1. **Heavy single-source skew (`87.80%` `InferredBugs`)**: Most `v2_audited` examples tested static `RESOURCE_LEAK` (`405`) and `NULL_DEREFERENCE` (`174`) warnings from Infer#.
2. **Small training sample count (`976` samples across `237` repositories)**: Insufficient repository diversity to learn general C# defect boundaries without overfitting repository coding style.

Staged target: expand from `1,394` samples (`v2_audited`) to **`~3,000` verified, balanced paired C# samples** (`>= 2x` unique repositories), while preserving `v1_original` and `v2_audited` untouched and preventing any leakage from held-out test repositories.

---

## 2. Candidate Sources Evaluated

| Candidate Source | Scope & License | Decision | Rationale |
|---|---|---|---|
| **BigCode `commitpackft` + `commitpack` (C# subset)** (`datasets/bigcode/commitpackft`, `datasets/bigcode/commitpack`) | Real GitHub bug-fix commits (`language == 'c#'`), permissive licenses (`MIT`, `Apache-2.0`, `BSD-2/3-Clause`, `ISC`, `MPL-2.0`) | **Selected** | Large volume of real C# file-level before/after commits with full commit messages, file paths, repo metadata, and SPDX license tags. |
| **Juliet Test Suite for C# 1.3 (NIST SAMATE)** | Synthetic C# vulnerability patterns | **Excluded** | Uses `bad()` / `good()` naming shortcuts that cause synthetic label leakage (`HTTP 404` on direct NIST download). |
| **CyberNative/Code_Vulnerability_Security_DPO** | AI-generated C# vulnerability/preference pairs | **Excluded** | Publisher notice confirms labels are synthetic/AI-generated preferences rather than verified ground truth (`89.8%` length bias). |
| **BigVul / Devign / DiverseVul / Defects4J** | C, C++, Java | **Excluded** | Zero C# samples. |
| **Unauthenticated GitHub REST API (`api.github.com`)** | Real C# commits (`60` requests/hour limit) | **Already capped (`4` samples)** | Rate limit makes large-scale collection slow without tokens; CommitPack already mirrors permissive GitHub commits cleanly. |

---

## 3. Five-Gate Verification Pipeline (`1_Source/dataset/collectors/commitpack_collector.py`)

To avoid introducing noisy commits, every row streamed from CommitPack (`123,632` rows scanned across `commitpackft/data/c#/data.jsonl` and `commitpack/data/c#/c#-0001..0009.jsonl`) had to pass all five deterministic gates:

1. **Permissive License Gate**: Keep only `mit`, `apache-2.0`, `bsd-2-clause`, `bsd-3-clause`, `isc`, `mpl-2.0`, `unlicense`, or `cc0-1.0`.
2. **Production C# Path Gate**: File ends with `.cs` and excludes test/spec/benchmark/sample/example directories and generated files (`*.Designer.cs`, `*.g.cs`, `AssemblyInfo.cs`).
3. **Held-Out Test Repository Exclusion Gate**: Build a lowercase lookup of all repository names and project tails from `2_Dataset/versions/v2_audited/splits/test` (`65` repos) and `2_Dataset/splits/test` (`81` repos). Any commit matching any held-out test repository (across all listed fork aliases) was rejected (`37` commits excluded). Multiple forks of the same project in `repos` were canonicalized to one repository identifier so forks cannot straddle train/test.
4. **Unambiguous Bug-Fix Commit & Category Gate**: Reject merge, revert, refactor, style/lint, formatting, docs, chore, dependency bump, release, and test-only messages; accept only unambiguous defect-fix commit subjects and map them to `NULL_DEREFERENCE`, `RESOURCE_LEAK`, `BOUNDARY_CHECK`, `CONCURRENCY_DEFECT`, `SECURITY_FIX`, or `EXCEPTION_HANDLING`.
5. **Focused AST Extraction & Diff Fix Evidence Gate (`verify_commitpack_fix_evidence`)**:
   - Extract changed `Method` (or `Class` when no changed method suffices) via `tree-sitter-c-sharp` within `30 <= chars <= 3500`, `2 <= lines <= 120`, and syntax `error_ratio <= 0.15`.
   - Require `1 <= changed_lines <= 30` and `changed_ratio <= 0.45` (rejecting unrelated rewrites).
   - Require category-matched structural evidence in the before/after diff (`928` commits without clear local fix evidence were rejected).

**Collection Result (`2_Dataset/raw/commitpack/`)**: **`850` verified pairs (`1,700` records)** across **`602` repositories** (`NULL_DEREFERENCE`: `401`, `EXCEPTION_HANDLING`: `328`, `RESOURCE_LEAK`: `41`, `CONCURRENCY_DEFECT`: `41`, `BOUNDARY_CHECK`: `37`, `SECURITY_FIX`: `2`).

---

## 4. Merge, Deduplication, and Pinned Leakage-Free Splitting (`1_Source/dataset/version_builder.py`)

Command executed:
```bash
.venv/bin/python -m application.cli build-expanded-dataset --target-commitpack-pairs 850 --max-lines-per-shard 50000 --seed 42
```

1. Merged `v2_audited` (`1,394` verified samples) with cleaned `commitpack` records (`1,700`), ran exact SHA-256, AST-normalized SHA-256, and SimHash LSH (`Jaccard >= 0.90`) deduplication & conflict removal, and retained only complete balanced `(pair_id, sample_type)` pairs.
2. **Result (`2_Dataset/versions/v3_expanded/`)**:
   - **Total Samples**: **`3,072`** (`Clean = 1,536`, `Bugged = 1,536`, `50.00%` balance; `Method = 2,594`, `Class = 478`; `950` unique repositories; `1,420` unique pairs; `syntax_valid_rate = 98.21%`).
   - **Sources**: `commitpack = 1,680` (`54.69%`), `inferredbugs = 1,222` (`39.78%`), `crossvul = 114` (`3.71%`), `cvefixes = 52` (`1.69%`), `github = 4` (`0.13%`).
   - **Top Bug Categories (`Bugged`)**: `NULL_DEREFERENCE` (`570`), `RESOURCE_LEAK` (`446`), `EXCEPTION_HANDLING` (`323`), `CONCURRENCY_DEFECT` (`45`), `BOUNDARY_CHECK` (`36`), `UNINITIALIZED_VALUE` (`29`), Security CWEs (`85`).
3. **Splitting with Pinned `v2_audited` Test Repositories**:
   - All `65` held-out test repositories from `v2_audited/splits/test` were pinned into `v3_expanded/splits/test`, ensuring **zero leakage** if a `v3_expanded`-trained model is benchmarked against `v2_audited/splits/test`.
   - **`train`**: `2,148` (`1,074` Clean, `1,074` Bugged, `695` repos)
   - **`val`**: `460` (`230` Clean, `230` Bugged, `113` repos)
   - **`test`**: `464` (`232` Clean, `232` Bugged, `142` repos)
   - `leakage_checks_passed = True`, `repository_disjoint = True`, `cross_split_near_dups = 0`.
