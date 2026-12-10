# Dataset Documentation

## 1. Canonical Dataset Overview

All dataset inspection, training, validation, held-out evaluation, CLI commands, and Streamlit GUI browsing operate on one canonical, strictly **C#-only** dataset built deterministically (`--seed 42`) under `2_Dataset/splits/{train,val,test}` (`2_Dataset/dataset_metadata.json`).

A read-only standalone evaluation artifact containing the original `280`-sample test split (`2_Dataset/benchmarks/baseline_test_280.{parquet,csv}`, `73` repositories) is preserved separately strictly for longitudinal benchmark comparison; all `73` benchmark repositories are excluded from the expanded canonical dataset.

| Property | Canonical Value |
|---|---|
| **Total Samples** | `12,944` (`Clean = 6,472`, `Bugged = 6,472`, `50.0%` balance) |
| **Sample Types** | `Method = 9,648` (`74.54%`), `Class = 3,296` (`25.46%`) |
| **Unique Repositories** | `2,578` (`train = 1,832`, `val = 336`, `test = 410`) |
| **Unique Repository Families** | `2,540` (`train = 1,804`, `val = 330`, `test = 406`) |
| **Syntax Valid Rate** | `99.48%` (`syntax_valid_rate = 0.9948`) |
| **Character Length (`min / median / mean / p90 / max`)** | `39 / 1010.0 / 1226.38 / 2571.0 / 3500` |
| **Line Count (`min / median / mean / p90 / max`)** | `2 / 27.0 / 33.23 / 68.0 / 120` |

### Sources Represented (`raw = 22,232` -> `canonical = 12,944`)

| Source | Raw Collected | Final Canonical Samples | Role |
|---|---:|---:|---|
| **`commitpack`** (`bigcode/commitpack` + `commitpackft`, `29` shards) | `13,000` | `11,998` | Real C# bug-fix commits with Roslyn-aligned pair extraction + hard clean siblings (`30%`) |
| **`inferredbugs`** (`microsoft/InferredBugs`) | `8,728` | `886` | Static-analysis bug/fix pairs + matched hard clean siblings (`50%`) |
| **`crossvul`** (`hitoshura25/crossvul`) | `340` | `56` | Real NVD CVE C# vulnerability fixes (`SECURITY_<CWE>`) |
| **`github`** (`mine-github` API collector) | `42` | `4` | Permissive C# repository bug-fix commits with commit/issue/test evidence |
| **`cvefixes`** (`hitoshura25/cvefixes`) | `122` | `0` | Inspected C# CVE records filtered during baseline exclusion / strict pair verification |

---

## 2. Mining, Roslyn Extraction & Quality Pipeline

1. **GitHub Repository & Commit Mining (`github_repo_discovery.py`, `github_commit_miner.py`, `github_collector.py`)**:
   - Resumable paginated GitHub discovery filtering for C# repositories (forks excluded, license and default branch tracked, authenticated via optional `GITHUB_TOKEN`/`GH_TOKEN` env var with rate-limit backoff and checkpointing).
   - File caching under `3_Temporal/github_file_cache/`, failed record tracking (`3_Temporal/github_failed_records.jsonl`), and ambiguous/weak-evidence export to `2_Dataset/manual_review/uncertain_samples.csv`.
2. **CommitPack Streaming & Roslyn Pair Extraction (`commitpack_collector.py`, `roslyn_pair_extractor.py`, `roslyn_analyzer/Program.cs`)**:
   - Streams `bigcode/commitpack` C# shards with bounded 1-shard prefetch into `3_Temporal/commitpack_shards/` (deleted after processing each shard).
   - Aligns before/after Methods and Classes by qualified Roslyn symbol key (`ExtractAlignedPairs`), rejecting duplicate ambiguous symbols (`560`), pure identifier-bijection renames (`1,007`), comment/string/whitespace-only edits (`496`), and oversized rewrites (`1,390`), while capturing span-scoped Roslyn diagnostic deltas (`roslyn_null_diag_delta`, `roslyn_disposable_delta`, `roslyn_unassigned_delta`) and harvesting untouched same-file clean siblings.
3. **Cleaning & Parsing (`cleaner.py`, `csharp_parser.py`)**:
   - Enforces C#-only syntax via `tree-sitter-c-sharp` and length limits (`30–3500` chars, `2–120` lines): from `22,232` raw inputs, rejected `2,613` on length and `4` severe syntax failures -> `19,615` cleaned records (`152` minor syntax errors retained).
4. **Baseline Exclusion & 4-Level Deduplication (`provenance.py`, `deduplicator.py`)**:
   - Excluded `712` records matching the preserved `baseline_test_280` repositories/code hashes -> `18,903` inputs.
   - Deduplicated across exact hash (`837` conflicts, `636` dups), whitespace-normalized hash (`9` conflicts, `4` dups), identifier-normalized hash (`16` conflicts, `18` dups), and 5-gram AST SimHash clusters (`77` conflicts, `21` dups across `46` clusters) -> `17,285` records.
5. **Strict Multi-Level Verification & Hard Clean Siblings (`label_verifier.py`, `canonical_builder.py`)**:
   - Retained `6,472` strictly verified pairs (`12,944` samples), rejecting `754` incomplete/unpaired, `1,259` non-net-positive/unverified defect edits (`no_resource_disposal_fix`, `no_null_safety_fix`, etc.), `132` oversized rewrites, `31` cosmetic edits, and `19` weak GitHub evidence records.
   - Within each split, substituted structural 5-feature-matched untouched clean siblings for `50%` of `inferredbugs` pairs (`train=156`, `val=36`, `test=28`) and `30%` of `commitpack` pairs (`train=970`, `val=206`, `test=209`).

---

## 3. Confounder & Leakage Audit (`4_Build/reports/confounder_audit.json`)

| Audit Check | Metric on Canonical `val = 1,944` | Status |
|---|---|---|
| **ConfLen** (character/line length) | `LR = 0.5021` (`ROC=0.5156`) / `HGB = 0.5103` (`ROC=0.5270`) | **Passed** (`< 0.58`) |
| **ConfComplexity** (cyclomatic/nesting complexity) | `LR = 0.5309` (`ROC=0.5531`) / `HGB = 0.5386` (`ROC=0.5565`) | **Passed** (`< 0.58`) |
| **ConfSource** (data source identity) | `LR = 0.5000` / `HGB = 0.5000` | **Passed** (`< 0.58`) |
| **ConfSampleType** (`Method` vs `Class`) | `LR = 0.5000` / `HGB = 0.5000` | **Passed** (`< 0.55`) |
| **ConfCtxMeta** (enclosing context metadata) | `LR = 0.5031` (`ROC=0.5062`) / `HGB = 0.4969` (`ROC=0.4941`) | **Passed** (`< 0.55`) |
| **PureASTSanity** (pure AST features) | `HGB = 0.6199` acc (`0.6637` ROC-AUC) | Genuine structural signal verified |

---

## 4. Repository-Family-Disjoint Splitting & Bug Categories (`splitter.py`)

Connected components across `repo_family`, repository names/tails, `commit_id`, `pair_id`, `parent_sample_id`, exact/normalized hashes, and SimHash near-duplicate clusters (`seed=42`):

| Split | Total | Clean (`0`) | Bugged (`1`) | Repositories | Repo Families | Methods | Classes |
|---|---:|---:|---:|---:|---:|---:|---:|
| **`train`** | `9,060` | `4,530` | `4,530` | `1,832` | `1,804` | `6,752` | `2,308` |
| **`val`** | `1,944` | `972` | `972` | `336` | `330` | `1,452` | `492` |
| **`test`** (Held-Out) | `1,940` | `970` | `970` | `410` | `406` | `1,444` | `496` |

`verify_no_leakage()` confirms `leakage_checks_passed = true`, `repository_disjoint = true`, `repository_family_disjoint = true`, `baseline_benchmark_isolated = true`, and `cross_split_near_dups = 0`.

Bug categories (`6,472` Clean `NONE` + `6,472` Bugged): `NULL_DEREFERENCE` (`3,946`), `BOUNDARY_CHECK` (`859`), `EXCEPTION_HANDLING` (`660`), `RESOURCE_LEAK` (`591`), `CONCURRENCY_DEFECT` (`266`), `SECURITY_FIX` (`95`), `UNINITIALIZED_VALUE` (`27`), and `SECURITY_CWE-*` (`28` across CWE-502, CWE-918, CWE-79, CWE-320, CWE-74, CWE-20, CWE-22, CWE-294).

---

## 5. Limitations

- **Synthesized Benchmarks Excluded**: Synthetic benchmarks are never included in canonical splits.
- **Unrelated Latent Defects**: Post-fix Clean twins and clean file siblings indicate absence of the targeted defect fix rather than formal whole-program correctness proofs.
- **Unauthenticated GitHub Rate Limit**: Without `GITHUB_TOKEN`, GitHub collection hits the unauthenticated `60`/hr limit early, so high-volume collection relies on `CommitPack` and `InferredBugs`.
