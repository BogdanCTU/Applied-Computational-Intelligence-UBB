# Dataset Documentation

## 1. Canonical Dataset Overview

All normal training, validation, held-out testing, CLI inspection, and GUI dataset browsing operate on one canonical, strictly **C#-only** dataset built deterministically (`--seed 42`) under `2_Dataset/splits/{train,val,test}` (`2_Dataset/dataset_metadata.json`).

Historical versioned datasets (`v1_original`, `v2_audited`, `v3_expanded`) from earlier research phases are preserved read-only in `2_Dataset/archive/`.

| Property | Canonical Value |
|---|---|
| **Total Samples** | `2,250` (`Clean=1,125`, `Bugged=1,125`, `50.0%` balance) |
| **Sample Types** | `Method = 1,846` (`82.0%`), `Class = 404` (`18.0%`) |
| **Unique Repositories** | `713` (`train=502`, `val=102`, `test=109`) |
| **Syntax Valid Rate** | `99.51%` (`syntax_valid_rate = 0.9951`) |
| **Character Length (`min / median / mean / p90 / max`)** | `54 / 841.0 / 1056.13 / 2256.2 / 3500` |
| **Line Count (`min / median / mean / p90 / max`)** | `2 / 23.0 / 28.12 / 57.0 / 118` |

### Sources Represented (`raw = 10,894` -> `canonical = 2,250`)

| Source | Raw Collected | Final Canonical Samples | Role |
|---|---:|---:|---|
| **`commitpack`** | `1,700` | `1,146` | Permissive C# bug-fix commits (`method`/`class` pairs) |
| **`inferredbugs`** (`microsoft/InferredBugs`) | `8,728` | `1,036` | Static-analysis bug/fix pairs + 50% matched hard clean siblings |
| **`crossvul`** (`hitoshura25/crossvul`) | `340` | `64` | Real NVD CVE C# vulnerability fixes (`SECURITY_<CWE>`) |
| **`cvefixes`** (`hitoshura25/cvefixes`) | `122` | `0` *(no CVEfixes rows survived strict pair diff verification)* | Real NVD CVE C# commits inspected |
| **`github`** (GitHub Public API) | `4` | `4` | Permissive MIT/Apache-2.0 bug-fix commits |

---

## 2. Canonical Quality Pipeline (`1_Source/dataset/canonical_builder.py`)

Implemented via `.venv/bin/python -m application.cli build-dataset --seed 42`:

1. **Cleaning & Parsing (`cleaner.py`, `csharp_parser.py`)**: Uses `tree-sitter-c-sharp` to enforce C#-only content, strip BOM/whitespace noise, drop severe syntax errors (`4` dropped) while preserving minor syntax flaws (`86` retained), and apply length bounds (`min_chars=30`, `max_chars=3500`, `min_lines=2`, `max_lines=120`; `2,547` rejected), leaving `8,343` cleaned records from `10,894` raw inputs.
2. **Deduplication & Conflict Removal (`deduplicator.py`)**:
   - Exact SHA-256 hash: removed `867` label-conflicting and `700` duplicate records.
   - AST-normalized hash: removed `23` conflicts and `21` duplicates.
   - SimHash 5-gram AST near-duplicates (Jaccard >= `0.90`): removed `63` conflicts and `21` duplicates across `39` clusters, leaving `6,648` unique records.
3. **Strict Diff Evidence Verification (`verify_strict_pair_evidence`)**: Retained **`1,125` verified pairs (`2,250` samples)** where edits match demonstrable C# defect fixes (disposal/`using`, null safety guards, exception handling, bounds, initialization, concurrency, or security patches), rejecting `2,475` noisy/unverified or incomplete pairs (`738` incomplete/unpaired, `910` `no_resource_disposal_fix`, `401` `no_null_safety_fix`, `214` `no_exception_handling_fix`, `141` `oversized_rewrite`, `44` `string_or_whitespace_only`, plus smaller counts).
4. **Hard Clean Sibling Balancing (`mine_matched_inferredbugs_clean_siblings`)**: Within each repository-disjoint split (`sib_frac_inferredbugs = 0.5`), `50%` of `inferredbugs` post-fix Clean twins are replaced with independent non-buggy Methods/Classes drawn from `InferredBugs` `file_after.txt`, matched on 5 structural attributes (`char_length`, `line_count`, `cyclomatic_complexity`, `ast_node_count`, `max_ast_depth`, squared standardized distance `<= 1.5`) so clean/bugged class balance and enclosing-file availability stay strictly symmetric (`train: 170 siblings + 168 twins`, `val: 46 + 46`, `test: 44 + 44`).

---

## 3. Confounder & Leakage Audit (`4_Build/reports/confounder_audit.json`)

| Audit Check | Metric on Canonical `val` | Status |
|---|---|---|
| **Length + Complexity Confounder** (`LR` / `HGB` at `0.5`) | `0.5382` (`ROC=0.5292`) / `0.5206` (`ROC=0.5006`) | **Passed** (`< 0.58`) |
| **Context Metadata Confounder** (`LR` / `HGB` at `0.5`) | `0.4912` / `0.4618` | **Passed** (`< 0.55`) |
| **Pure AST-Only Sanity Model** (`HGB`) | `0.6088` acc (`0.6175` ROC-AUC) | Genuine structural signal verified |

---

## 4. Repository-Disjoint Splitting & Leakage Verification (`splitter.py`)

Split with Union-Find connected components grouped across repository names (case-normalized and shared repository tails `len >= 4`), `commit_id`, `pair_id`, `parent_sample_id`, exact/normalized hashes, and near-duplicate clusters (`seed=42`, `70% / 15% / 15%`):

| Split | Total | Clean (`0`) | Bugged (`1`) | Unique Repositories | Methods | Classes |
|---|---:|---:|---:|---:|---:|---:|
| **`train`** | `1,572` | `786` | `786` | `502` | `1,286` | `286` |
| **`val`** | `340` | `170` | `170` | `102` | `280` | `60` |
| **`test`** (Held-Out) | `338` | `169` | `169` | `109` | `280` | `58` |

`verify_no_leakage()` confirms `leakage_checks_passed = true`, `repository_disjoint = true`, and `cross_split_near_dups = 0`.

Bug categories (`1,125` Clean `NONE` + `1,125` Bugged): `NULL_DEREFERENCE` (`482`), `RESOURCE_LEAK` (`413`), `EXCEPTION_HANDLING` (`101`), `CONCURRENCY_DEFECT` (`43`), `UNINITIALIZED_VALUE` (`26`), `BOUNDARY_CHECK` (`24`), and `SECURITY_*` (`36` across `CWE-918`, `CWE-502`, `CWE-79`, `CWE-320`, `CWE-74`, `CWE-22`, `CWE-20`, `CWE-294`, `GENERAL_BUG_FIX`, `SECURITY_FIX`).

---

## 5. Limitations

- **Synthesized Benchmarks Excluded**: No synthetic/AI-generated bugs (such as Juliet C# naming conventions or DPO benchmarks) are included as verified real bugs.
- **Unrelated Latent Defects**: Post-fix Clean twins and clean file siblings assume absence of the targeted static-analysis/commit defect rather than formal whole-program correctness proofs.
