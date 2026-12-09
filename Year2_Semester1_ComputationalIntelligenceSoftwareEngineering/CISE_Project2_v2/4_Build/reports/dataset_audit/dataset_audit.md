# Dataset Quality Audit Report

- **Source Dataset**: `v1_original` (`4967` samples across `690` repositories)
- **Class Balance**: Clean = `2448`, Bugged = `2519` (`50.71%` Bugged)
- **Complete Before/After Pairs Audited**: `2063` (`697` verified, `1366` suspicious)
- **Unpaired Singletons**: `841`
- **Duplicate / Integrity Checks**: exact_dups=`0`, norm_dups=`0`, cross_pair_near_dups(0.85)=`47`, syntax_valid=`98.69%`, split_leakage_passed=`True`

## Confirmed Issues

- **InferredBugs pairs lacking demonstrable defect-fix evidence in local diff** (`1366`): 1366 of 2063 complete pairs (mostly InferredBugs NULL_DEREFERENCE and RESOURCE_LEAK) show no corresponding null-safety or resource-disposal fix in the method/class diff (e.g., AniAPI, AMBROSIA, Albedo).
- **Unpaired singleton samples after deduplication and length filtering** (`841`): 841 samples lost their before/after counterpart during exact/normalized/length filtering, leaving unbalanced unpaired contexts.
- **Heavy single-source dominance (InferredBugs)** (`4650`): InferredBugs represents 4650 / 4967 (93.6%) samples, concentrated in RESOURCE_LEAK and NULL_DEREFERENCE.
- **Minor C# syntax errors retained by explicit syntax policy** (`65`): 65 samples have minor tree-sitter syntax errors (error_ratio <= 0.15).

## Potential Issues

- **Inter-procedural static analysis bugs lack caller/callee context in isolated snippets**: Infer# analyzes whole assemblies; an isolated method/class may return a disposable or dereference a field initialized elsewhere, making Bugged vs Clean indistinguishable from local tokens alone.
- **Post-fix Clean label assumption**: Fixed methods (label=0) are assumed clean of the target bug, which does not prove absence of other unrelated bugs (reflected by 'medium' confidence on 641 samples).
- **Large refactor/rewrite pairs (>60% lines changed)** (`184`): 184 pairs modify over 60% of lines, mixing feature rewrites with bug fixes.

## Pair Defect-Fix Verification by Bug Category

| Bug Category | Total Pairs | Verified Pairs | Unverified Pairs | Verified Rate |
|---|---:|---:|---:|---:|
| `RESOURCE_LEAK` | 1392 | 405 | 987 | 29.09% |
| `NULL_DEREFERENCE` | 522 | 174 | 348 | 33.33% |
| `UNINITIALIZED_VALUE` | 49 | 29 | 20 | 59.18% |
| `CONCURRENCY_DEFECT` | 15 | 4 | 11 | 26.67% |
| `SECURITY_CWE-918` | 14 | 14 | 0 | 100.00% |
| `SECURITY_CWE-502` | 11 | 11 | 0 | 100.00% |
| `SECURITY_CWE-79` | 7 | 7 | 0 | 100.00% |
| `SECURITY_CWE-20` | 6 | 6 | 0 | 100.00% |
| `SECURITY_CWE-706` | 6 | 6 | 0 | 100.00% |
| `SECURITY_CWE-94` | 6 | 6 | 0 | 100.00% |
| `SECURITY_NVD-CWE-NOINFO` | 6 | 6 | 0 | 100.00% |
| `SECURITY_CWE-295` | 5 | 5 | 0 | 100.00% |
| `SECURITY_CWE-22` | 3 | 3 | 0 | 100.00% |
| `SECURITY_CWE-294` | 3 | 3 | 0 | 100.00% |
| `GENERAL_BUG_FIX` | 2 | 2 | 0 | 100.00% |
| `SECURITY_CWE-320` | 2 | 2 | 0 | 100.00% |
| `SECURITY_CWE-352` | 2 | 2 | 0 | 100.00% |
| `SECURITY_CWE-89` | 2 | 2 | 0 | 100.00% |
| `SECURITY_CWE-307` | 1 | 1 | 0 | 100.00% |
| `SECURITY_CWE-330` | 1 | 1 | 0 | 100.00% |
| `SECURITY_CWE-347` | 1 | 1 | 0 | 100.00% |
| `SECURITY_CWE-354` | 1 | 1 | 0 | 100.00% |
| `SECURITY_CWE-399` | 1 | 1 | 0 | 100.00% |
| `SECURITY_CWE-400` | 1 | 1 | 0 | 100.00% |
| `SECURITY_CWE-611` | 1 | 1 | 0 | 100.00% |
| `SECURITY_CWE-74` | 1 | 1 | 0 | 100.00% |
| `SECURITY_CWE-755` | 1 | 1 | 0 | 100.00% |
| `SECURITY_CWE-787` | 1 | 1 | 0 | 100.00% |

## Versioned Audited Dataset (`v2_audited`)

- **Total Samples**: `1394` (Clean=`697`, Bugged=`697`)
- **Sample Types**: `{'Method': 1078, 'Class': 316}`
- **Splits (`70/15/15`, repository-disjoint)**: `{'train': 976, 'val': 210, 'test': 208}` (Leakage checks passed: `True`)
- **Location**: `/Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2_v2/2_Dataset/versions/v2_audited` (`v1_original` remains completely preserved)
