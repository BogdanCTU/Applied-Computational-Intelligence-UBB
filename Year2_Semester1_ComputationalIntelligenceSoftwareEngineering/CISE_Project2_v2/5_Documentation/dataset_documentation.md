# Dataset Documentation

## 1. Canonical Dataset Overview

All normal training, validation, held-out testing, CLI inspection, and GUI dataset browsing operate on one canonical, strictly **C#-only** dataset built deterministically (`--seed 42`) under `2_Dataset/splits/{train,val,test}` (`2_Dataset/dataset_metadata.json`).

Historical versioned datasets (`v1_original`, `v2_audited`, `v3_expanded`) from earlier research phases remain preserved read-only in `2_Dataset/archive/`.

| Property | Canonical Value |
|---|---|
| **Total Samples** | `1,870` (`Clean=935`, `Bugged=935`, `50.0%` balance) |
| **Sample Types** | `Method = 1,502` (`80.3%`), `Class = 368` (`19.7%`) |
| **Unique Repositories** | `578` (`train=435`, `val=70`, `test=73`) |
| **Syntax Valid Rate** | `99.52%` (`syntax_valid_rate = 0.9952`) |
| **Character Length (`min / median / mean / p90 / max`)** | `54 / 865.0 / 1082.55 / 2263.4 / 3471` |
| **Line Count (`min / median / mean / p90 / max`)** | `2 / 24.0 / 28.62 / 58.0 / 118` |

### Sources Represented (`raw = 10,894` -> `canonical = 1,870`)

| Source | Raw Collected | Final Canonical Samples | Role |
|---|---:|---:|---|
| **`inferredbugs`** (`microsoft/InferredBugs`) | `8,728` | `1,036` | Static-analysis bug/fix pairs + 50% matched hard clean siblings |
| **`commitpack`** | `1,700` | `766` | Permissive C# bug-fix commits passing net-positive diff checks |
| **`crossvul`** (`hitoshura25/crossvul`) | `340` | `64` | Real NVD CVE C# vulnerability fixes (`SECURITY_<CWE>`) |
| **`cvefixes`** (`hitoshura25/cvefixes`) | `122` | `0` *(no CVEfixes rows survived strict pair diff verification)* | Real NVD CVE C# commits inspected |
| **`github`** (GitHub Public API) | `4` | `4` | Permissive MIT/Apache-2.0 bug-fix commits |

---

## 2. Canonical Quality Pipeline (`1_Source/dataset/canonical_builder.py`)

Built via `.venv/bin/python -m application.cli build-dataset --seed 42`:

1. **Cleaning & Parsing (`cleaner.py`, `csharp_parser.py`)**: Uses `tree-sitter-c-sharp` to enforce C#-only content, strip BOM/whitespace noise, drop severe syntax errors (`4` dropped) while preserving minor syntax flaws (`86` retained), and apply length bounds (`min_chars=30`, `max_chars=3500`, `min_lines=2`, `max_lines=120`; `2,547` rejected), producing `8,343` cleaned records from `10,894` raw inputs.
2. **Deduplication & Conflict Removal (`deduplicator.py`)**:
   - Exact SHA-256 hash: removed `867` label-conflicting and `700` duplicate records.
   - AST-normalized hash: removed `23` conflicts and `21` duplicates.
   - SimHash 5-gram AST near-duplicates (Jaccard >= `0.90`): removed `63` conflicts and `21` duplicates across `39` clusters, leaving `6,648` unique records.
3. **Strict Diff & Net-Positive Evidence Verification (`verify_strict_pair_evidence`)**:
   - Retained **`935` verified pairs (`1,870` samples)** where edits strictly match demonstrable C# defect fixes.
   - For `commitpack`, requires a strictly **net-positive increase** in category-specific defensive patterns (`added` matches > `removed` matches) so domain-logic edits that merely preserve existing `null`/`using` lines are rejected (`443` CommitPack pairs rejected across net-positive checks plus `141` oversized rewrites and `1,549` unverified `inferredbugs`/other diffs).
4. **Hard Clean Sibling Balancing (`mine_matched_inferredbugs_clean_siblings`)**: Within each repository-disjoint split (`sib_frac_inferredbugs = 0.5`), replaces `50%` of `inferredbugs` post-fix Clean twins with independent non-buggy Methods/Classes from `InferredBugs` `file_after.txt`, matched on 5 structural attributes (`char_length`, `line_count`, `cyclomatic_complexity`, `ast_node_count`, `max_ast_depth`, squared distance `<= 1.5`) while preserving clean/bugged class and enclosing-file symmetry (`train: 182 siblings + 183 twins`, `val: 34 + 44`, `test: 37 + 38`).

---

## 3. Confounder & Leakage Audit (`4_Build/reports/confounder_audit.json`)

| Audit Check | Metric on Canonical `val` | Status |
|---|---|---|
| **Length + Complexity Confounder** (`LR` / `HGB` at `0.5`) | `0.4786` (`ROC=0.5230`) / `0.5179` (`ROC=0.4946`) | **Passed** (`< 0.58`) |
| **Context Metadata Confounder** (`LR` / `HGB` at `0.5`) | `0.4964` / `0.5000` | **Passed** (`< 0.55`) |
| **Pure AST-Only Sanity Model** (`HGB`) | `0.6643` acc (`0.7041` ROC-AUC) | Genuine structural signal verified |

---

## 4. Repository-Disjoint Splitting & Leakage Verification (`splitter.py`)

Split with Union-Find connected components grouped across repository names (case-normalized and shared repository tails `len >= 4`), `commit_id`, `pair_id`, `parent_sample_id`, exact/normalized hashes, and near-duplicate clusters (`seed=42`, `70% / 15% / 15%`):

| Split | Total | Clean (`0`) | Bugged (`1`) | Unique Repositories | Methods | Classes |
|---|---:|---:|---:|---:|---:|---:|
| **`train`** | `1,310` | `655` | `655` | `435` | `1,052` | `258` |
| **`val`** | `280` | `140` | `140` | `70` | `224` | `56` |
| **`test`** (Held-Out) | `280` | `140` | `140` | `73` | `226` | `54` |

`verify_no_leakage()` confirms `leakage_checks_passed = true`, `repository_disjoint = true`, and `cross_split_near_dups = 0`.

Bug categories (`935` Clean `NONE` + `935` Bugged): `NULL_DEREFERENCE` (`405`), `RESOURCE_LEAK` (`391`), `EXCEPTION_HANDLING` (`43`), `UNINITIALIZED_VALUE` (`26`), `CONCURRENCY_DEFECT` (`25`), `BOUNDARY_CHECK` (`11`), and `SECURITY_*` (`34` across `CWE-918`, `CWE-502`, `CWE-79`, `CWE-320`, `CWE-294`, `CWE-74`, `CWE-20`, `CWE-22`, and `GENERAL_BUG_FIX`).

---

## 5. Limitations

- **Synthesized Benchmarks Excluded**: No synthetic/AI-generated bugs (such as Juliet C# naming conventions or DPO benchmarks) are included as verified real bugs.
- **Unrelated Latent Defects**: Post-fix Clean twins and clean file siblings assume absence of the targeted static-analysis/commit defect rather than formal whole-program correctness proofs.
