# Dataset Documentation

## 1. Dataset Sources

This project builds a consolidated, strictly **C#-only** dataset from four modular sources:

| Source | Type | Scope & Provenance | Raw Records Collected | Final Deduplicated Samples | License |
|---|---|---|---:|---:|---|
| **Source A — InferredBugs** (`microsoft/InferredBugs`) | General C# static-analysis bug fixes (Infer# / InferFix) | `641` C# repositories, `2,891` bug instances (`method_before/after` + enclosing `class` pairs) | `8,728` | `4,650` | MIT |
| **Source D — CrossVul (C# subset)** (`hitoshura25/crossvul`) | Security vulnerability fixes (NVD CVEs) | `94` C# file pairs (`language == 'csharp'`), parsed into changed C# methods & classes | `340` | `245` | Apache-2.0 / CC-BY-4.0 (Zenodo 4734050) |
| **Source B — CVEfixes** (`hitoshura25/cvefixes`) | Security vulnerability fixes (NVD CVEs) | `102` C# rows matched out of `12,987` parquet rows (`language == 'C#'` or `.cs` path) | `122` | `68` | Apache-2.0 / CC-BY-4.0 (CVEfixes) |
| **Source C — GitHub Public API** | General C# bug-fix commits | `78` commits inspected across permissive MIT/Apache-2.0 C# repos; `2` passed strict diff/message filters | `4` | `4` | MIT / Apache-2.0 |
| **Total** | | | **`9,194`** | **`4,967`** | |

### Source D Candidate Assessment

Other public datasets evaluated during research and why they were included or excluded:

| Candidate Dataset | Language Coverage | Label Quality | Decision | Rationale |
|---|---|---|---|---|
| **CrossVul (C# subset)** | 21 languages; filtered to `csharp` only | High (real NVD CVE commits) | **Included** | Verified C# vulnerability/fix pairs; tagged `is_security_focused=True`. |
| **Juliet Test Suite for C# 1.3** (NIST SAMATE) | C# synthetic benchmarks | Synthetic (`bad()` / `good()` naming conventions) | **Excluded** | Naming conventions and synthetic templates leak label shortcuts to classifiers; also NIST direct zip URL returned HTTP 404. |
| **CyberNative/Code_Vulnerability_Security_DPO** | 11 languages (`423` `c#` rows) | Unverified AI-generated preference pairs | **Excluded** | Publisher correction notice explicitly warns not to use labels as security ground truth (`89.8%` length bias). |
| **BigVul / Devign / DiverseVul / Defects4J** | C/C++ and Java | Real bugs in native languages | **Excluded** | Zero C# samples; mixing languages violates project constraints. |

---

## 2. Collection Methodology & Caching

- Every collector inherits from `BaseCollector` (`1_Source/dataset/collectors/base.py`), supports standalone execution, retries transient HTTP failures with exponential backoff, caches downloads locally under `2_Dataset/raw/<source>/`, and records resumable checkpoint state (`state.json`).
- **Source A (`inferredbugs_collector.py`)**: Downloads the `InferredBugs` GitHub tarball (`61.9 MB`) once and extracts only `inferredbugs/csharp/*` (`17,346` files; Java files are ignored). Skipped `154` pairs where `method_before.txt` and `method_after.txt` had no meaningful AST change (e.g., attribute-only or formatting-only edits such as `AngleSharp/1`).
- **Source B (`cvefixes_collector.py`)**: Uses selective `pyarrow.parquet` column reading (`language`, `file_paths`) over `hitoshura25/cvefixes` via `HfFileSystem` (22.8s total) to avoid downloading full multi-language columns, plus optional local SQLite DB support (`--db-path`). Clearly flags all records with `is_security_focused=True` and `SECURITY_<CWE>` category so security vulnerabilities are never conflated with all general bugs.
- **Source C (`github_collector.py`)**: Uses GitHub REST API + `raw.githubusercontent.com` without running any `git` CLI commands. Applies positive bug-fix regexes, negative filters (rejecting merges, refactors, style, docs, chores, test-only commits), and diff bounds (`1–3` production `.cs` files, `<= 60` changed lines).
- **Source D (`existing_datasets_collector.py`)**: Queries the Hugging Face `datasets-server` filter endpoint (`where="language"='csharp'`) and extracts aligned C# methods/classes via `tree-sitter-c-sharp`.

---

## 3. Labeling Strategy and Confidence

Unified schema fields (`1_Source/dataset/schema.py`):
`sample_id`, `source`, `repository`, `commit_id`, `file_path`, `code`, `label` (`0=Clean`, `1=Bugged`), `bug_category`, `sample_type` (`Method` or `Class`), `parent_sample_id`, `license`, `label_confidence`.

- **Bugged (`1`)**:
  - `InferredBugs`: Pre-fix method or enclosing class confirmed by Infer# (`label_confidence="high"`).
  - `CrossVul` / `CVEfixes`: Vulnerable method/class from a verified CVE commit (`label_confidence="high"`).
  - `GitHub`: Pre-fix method/class from a strictly filtered bug-fix commit (`label_confidence="medium"`).
- **Clean (`0`)**:
  - `InferredBugs`: Post-fix version of a meaningfully modified method/class (`high` when commit hash verified for methods; `medium` for enclosing classes).
  - `CrossVul` / `CVEfixes` / `GitHub`: Post-fix version linked via `parent_sample_id` (`medium` confidence, because passing a patch does not formally prove absence of all other defects).
- Random unfixed code is **never** labeled `Clean`, and no LLM-generated labels are used.

---

## 4. Preprocessing, C# Parsing, and Length Bounds

Implemented in `1_Source/dataset/preprocessors/csharp_parser.py` and `cleaner.py` using `tree-sitter-c-sharp`:

1. **BOM & Whitespace Normalization**: Strips UTF-8 BOM (`\ufeff`) and normalizes line endings.
2. **Non-C# Rejection**: Rejects HTML, XML, Python, JavaScript, and C/C++ header patterns and verifies C# syntax error ratio `<= 0.35` (`is_likely_csharp`).
3. **Method & Class Parsing**: Standalone C# methods are wrapped temporarily in `class __Wrapper__ { ... }` when needed so `tree-sitter-c-sharp` parses both isolated methods and full classes accurately.
4. **Syntax Defect Policy**: Samples with severe syntax corruption (`error_ratio > 0.15`) are dropped (`4` dropped). Minor syntax errors (`0 < error_ratio <= 0.15`) are **retained** (`75` samples kept) and tagged `syntax_valid=False` rather than blindly discarded, because malformed constructs can correlate with real defects. Overall `syntax_valid_rate` is `98.69%`.
5. **Length Bounds (`min_chars=30`, `max_chars=3500`, `min_lines=2`, `max_lines=120`)**:
   - During initial prototyping with `max_chars=15000, max_lines=400`, inspection showed that **44.0% of very long class pairs** collapsed to identical token sequences with opposite labels after 256-token transformer truncation (`35.0%` at 384 tokens).
   - Tightening bounds to `max_chars=3500, max_lines=120` removed `2,538` oversized records while retaining **`4,967`** high-signal samples (`3,921` methods and `1,046` classes).

---

## 5. Deduplication and Conflict Removal

Implemented in `1_Source/dataset/validators/deduplicator.py` on `6,652` cleaned records:

1. **Exact Hash (`sha256(code)`)**: Removed `865` samples belonging to conflicting-label groups (`0` and `1` with identical code) and `694` same-label exact duplicates.
2. **AST-Normalized Hash** (strips comments and formatting via `tree-sitter`): Removed `23` conflicting-label records and `19` same-label normalized duplicates.
3. **Near-Duplicate LSH (64-bit SimHash over 5-gram AST shingles, Jaccard >= `0.90`)**: Explicitly distinguishes intra-pair similarity (between before/after of the same `pair_id`) from cross-pair similarity. Removed `63` cross-pair conflicting near-duplicates and `21` cross-pair redundant duplicates (`39` clusters detected).
4. **Final Dataset Size**: **`4,967`** samples (`Clean=2,448`, `Bugged=2,519`, `bugged_ratio=0.5071`, `690` repositories, `2,223` unique pairs).

---

## 6. Splitting and Data Leakage Prevention

Implemented in `1_Source/dataset/validators/splitter.py` using Union-Find connected components + deterministic greedy stratified bin-packing (`seed=42`, target `70% / 15% / 15%`):

- Components link all rows sharing `repository`, `commit_id`, `pair_id`, `parent_sample_id`, `exact_hash`, `normalized_hash`, or `near_dup_cluster_id`.
- `verify_no_leakage()` asserts zero cross-split overlap on exact hashes, normalized hashes, `pair_id`, `parent_sample_id`, `commit_id`, `repository`, and cross-split near-duplicates (`Jaccard >= 0.90`).

| Split | Total Samples | Clean (`0`) | Bugged (`1`) | Unique Repositories |
|---|---:|---:|---:|---:|
| **Train** | `3,476` (`70.0%`) | `1,716` | `1,760` | `499` |
| **Validation** | `746` (`15.0%`) | `362` | `384` | `110` |
| **Test (Held-Out)** | `745` (`15.0%`) | `370` | `375` | `81` |

- `split_strategy`: `repository_grouped`
- `repository_disjoint`: `true`
- `cross_split_near_dups`: `0`
- `leakage_checks_passed`: `true`

Diagnostic plots are stored in `4_Build/reports/`:
- [dataset_class_and_type_distribution.png](file:///Users/stefanapopa/Documents/8)%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/4_Build/reports/dataset_class_and_type_distribution.png)
- [dataset_source_and_category_distribution.png](file:///Users/stefanapopa/Documents/8)%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/4_Build/reports/dataset_source_and_category_distribution.png)
- [dataset_length_distribution.png](file:///Users/stefanapopa/Documents/8)%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/4_Build/reports/dataset_length_distribution.png)

---

## 7. Dataset Quality Audit and Versioned `v2_audited` Dataset

Because initial models trained on the raw consolidated dataset (`v1_original`, `4,967` samples) struggled to separate `Bugged` and `Clean` methods across unseen repositories, an automated dataset audit module (`1_Source/dataset/validators/auditor.py`) was implemented and executed:

```bash
.venv/bin/python -m application.cli audit-dataset --seed 42
```

All audit artifacts are written to `4_Build/reports/dataset_audit/` ([dataset_audit.md](../4_Build/reports/dataset_audit/dataset_audit.md), [dataset_audit.json](../4_Build/reports/dataset_audit/dataset_audit.json)).

### Confirmed Audit Issues in `v1_original` (`4,967` samples, `690` repositories)
- **Before/after pairs lacking demonstrable local diff evidence (`1,366` / `2,063` complete pairs, `66.2%`)**: Inspection of paired commits showed that many `InferredBugs` pairs contain edits unrelated to a local null check or resource disposal fix:
  - `RESOURCE_LEAK`: `405` / `1,392` pairs verified (`29.09%`, `987` unverified)
  - `NULL_DEREFERENCE`: `174` / `522` pairs verified (`33.33%`, `348` unverified)
  - `UNINITIALIZED_VALUE`: `29` / `49` pairs verified (`59.18%`, `20` unverified)
  - `CONCURRENCY_DEFECT`: `4` / `15` pairs verified (`26.67%`, `11` unverified)
  - Security CVE pairs (`CrossVul`, `CVEfixes`) and strictly filtered `GitHub` pairs: `100.00%` verified
- **Unpaired singleton samples (`841`)**: Records whose before/after counterpart was dropped by exact/normalized deduplication or `max_chars=3500` filtering.
- **Single-source dominance (`93.6%`)**: `4,650` / `4,967` samples come from `InferredBugs`.
- **Minor syntax errors (`65` samples)**: Retained intentionally under `error_ratio <= 0.15`.

### Potential Audit Issues
- **Missing inter-procedural context**: Infer# detects leaks and null dereferences across whole assemblies; isolated methods/classes often lack caller/callee information needed to distinguish `Bugged` from `Clean` locally.
- **Post-fix `Clean` assumption**: `641` samples carry `medium` label confidence because fixing one defect does not formally prove absence of unrelated defects.
- **Large refactor/rewrite pairs (`184` pairs)**: Modify `> 60%` of lines, mixing structural rewrites with defect fixes.

### Versioned Audited Dataset (`v2_audited`)

To evaluate models on higher-confidence, verified local diffs **without overwriting `v1_original`**, the auditor built `2_Dataset/versions/v2_audited/` (`1,394` balanced paired samples; `697` `Clean`, `697` `Bugged`; `1,078` `Method`, `316` `Class`; `351` unique repositories; `581` unique pairs; `syntax_valid_rate = 96.84%`):

- **Sources**: `inferredbugs = 1,224`, `crossvul = 114`, `cvefixes = 52`, `github = 4`
- **Label confidence**: `high = 1,173`, `medium = 221`
- **`v2_audited` repository-grouped `70/15/15` splits (`seed=42`, `leakage_checks_passed=True`, `repository_disjoint=True`, `cross_split_near_dups=0`)**:

| Split | Total Samples | Clean (`0`) | Bugged (`1`) | Unique Repositories |
|---|---:|---:|---:|---:|
| **Train** | `976` | `488` | `488` | `237` |
| **Validation** | `210` | `105` | `105` | `49` |
| **Test (Held-Out)** | `208` | `104` | `104` | `65` |

Diagnostic audit plots and suspicious-sample CSVs saved in `4_Build/reports/dataset_audit/`:
- Charts: [audit_source_by_split.png](../4_Build/reports/dataset_audit/audit_source_by_split.png), [audit_pair_verification_by_category.png](../4_Build/reports/dataset_audit/audit_pair_verification_by_category.png), [audit_length_by_label.png](../4_Build/reports/dataset_audit/audit_length_by_label.png)
- CSV exports: `suspicious_unverified_inferredbugs_pairs.csv`, `suspicious_unpaired_singletons.csv`, `suspicious_large_rewrites.csv`, `suspicious_syntax_errors.csv`, `representative_samples.csv`

---

## 8. Dataset Limitations

- **Source Skew**: `93.6%` (`4,650 / 4,967`) of `v1_original` samples (and `87.8%`, `1,224 / 1,394` of `v2_audited`) originate from `InferredBugs`, concentrated in `RESOURCE_LEAK` and `NULL_DEREFERENCE`.
- **Static-Analyzer & Fix-Commit Assumptions**: Post-fix code is assumed Clean for the target bug; unrelated latent defects in a method cannot be ruled out without full-project tests.
- **Licenses & Attribution**: `microsoft/InferredBugs` (MIT), `CrossVul` (Apache-2.0 / Zenodo 4734050 CC-BY-4.0), `CVEfixes` (Apache-2.0 / CC-BY-4.0), and permissive GitHub repositories (MIT / Apache-2.0 / LGPL-3.0).
