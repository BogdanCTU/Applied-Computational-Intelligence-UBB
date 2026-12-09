# Dataset Quality Audit Report (`v2_audited` and Comparison with `v1_original`)

Audit generated using `1_Source/dataset/validators/auditor.py` via:

```bash
.venv/bin/python -m application.cli audit-dataset --dataset-version v2_audited --no-audited-version --output-dir 4_Build/reports/dataset_audit_v2 --seed 42
```

Raw audit outputs: [dataset_audit.json](../4_Build/reports/dataset_audit_v2/dataset_audit.json), [dataset_audit.md](../4_Build/reports/dataset_audit_v2/dataset_audit.md), and diagnostic charts under `4_Build/reports/dataset_audit_v2/`.

---

## 1. Summary Comparison: `v1_original` vs `v2_audited`

| Metric | `v1_original` | `v2_audited` |
|---|---:|---:|
| **Total Samples** | `4,967` | `1,394` |
| **Clean (`0`) / Bugged (`1`)** | `2,448` / `2,519` (`50.71%` Bugged) | `697` / `697` (`50.00%` Bugged) |
| **Unique Repositories** | `690` | `351` |
| **Complete Before/After Pairs** | `2,063` (`697` verified, `1,366` unverified) | `697` (`697` verified, `0` unverified) |
| **Unpaired Singletons** | `841` | `0` |
| **Sample Types (`Method` / `Class`)** | `3,921` / `1,046` | `1,078` / `316` |
| **Splits (`Train / Val / Test`)** | `3,476 / 746 / 745` | `976 / 210 / 208` |
| **Repositories (`Train / Val / Test`)** | `499 / 110 / 81` | `237 / 49 / 65` |
| **Repository-Disjoint & Zero Leakage** | `True` | `True` |

---

## 2. `v2_audited` Composition Breakdown

### By Dataset Source
| Source | Clean (`0`) | Bugged (`1`) | Total | Share |
|---|---:|---:|---:|---:|
| `inferredbugs` | `612` | `612` | `1,224` | `87.80%` |
| `crossvul` | `57` | `57` | `114` | `8.18%` |
| `cvefixes` | `26` | `26` | `52` | `3.73%` |
| `github` | `2` | `2` | `4` | `0.29%` |
| **Total** | **`697`** | **`697`** | **`1,394`** | **`100.00%`** |

### By Defect Category (`Bugged` Samples)
- `RESOURCE_LEAK`: `405`
- `NULL_DEREFERENCE`: `174`
- `UNINITIALIZED_VALUE`: `29`
- `CONCURRENCY_DEFECT`: `4`
- `GENERAL_BUG_FIX`: `2`
- Security CVE categories (`CrossVul` + `CVEfixes`): `83` across `24` CWE tags (`SECURITY_CWE-918`: `14`, `SECURITY_CWE-502`: `11`, `SECURITY_CWE-79`: `7`, `SECURITY_CWE-20`: `6`, `SECURITY_CWE-706`: `6`, `SECURITY_CWE-94`: `6`, `SECURITY_NVD-CWE-NOINFO`: `6`, `SECURITY_CWE-295`: `5`, etc.)

### By Sample Type, Length, and Confidence
- **Sample Types**: `Method` = `1,078` (`539` Clean, `539` Bugged); `Class` = `316` (`158` Clean, `158` Bugged).
- **Label Confidence**: `high` = `1,173` (`478` Clean, `695` Bugged); `medium` = `221` (`219` Clean, `2` Bugged).
- **Length Bounds**: Character length min `54`, median `890.5`, mean `1,103.7`, p90 `2,287.9`, max `3,473`; Line count min `2`, median `23.0`, p90 `61.0`, max `114`.

### Split Distribution (`v2_audited`)
| Split | Total | Clean | Bugged | Repositories | `inferredbugs` / `crossvul` / `cvefixes` / `github` | `Method` / `Class` |
|---|---:|---:|---:|---:|---|---|
| **Train** | `976` | `488` | `488` | `237` | `866 / 80 / 26 / 4` | `758 / 218` |
| **Validation** | `210` | `105` | `105` | `49` | `192 / 14 / 4 / 0` | `160 / 50` |
| **Test (Held-Out)** | `208` | `104` | `104` | `65` | `166 / 20 / 22 / 0` | `160 / 48` |

---

## 3. Integrity, Duplicates, and Leakage Verification

1. **Missing / Invalid / Incomplete Samples**:
   - Missing or empty `code` values: **`0`**
   - Missing metadata column values across all columns: **`0`**
   - Unpaired singletons: **`0`** (every `pair_id + sample_type` has both Clean and Bugged versions)
   - Tree-Sitter syntax check: **`1,350 / 1,394` (`96.84%`)** valid; **`44` (`3.16%`)** have minor syntax errors (`error_ratio <= 0.15`, retained by design rather than silently discarded).
2. **Duplicates & Near-Duplicates Within `v2_audited`**:
   - Exact SHA-256 duplicates: **`0`**
   - AST-normalized SHA-256 duplicates: **`0`**
   - Intra-dataset cross-pair near-duplicates (`Jaccard >= 0.90`): **`0`** (`5` pairs at `0.85 <= Jaccard < 0.90`).
   - Same-`pair_id` Method/Class overlap (`Jaccard >= 0.85`): **`34`** cases (`116` of `581` `pair_id`s include both the isolated method and its small enclosing class; both share the same `pair_id` and repository so they are never split apart).
3. **Cross-Split Leakage Verification (`verify_no_leakage(..., require_repo_disjoint=True)`)**:
   - Cross-split repository overlap (`train`/`val`/`test`): **`0`** (`repository_disjoint = True`)
   - Cross-split `pair_id`, `commit_id`, `parent_sample_id`, exact hash, or normalized hash overlap: **`0`**
   - Cross-split near-duplicates (`Jaccard >= 0.90`): **`0`** (`leakage_checks_passed = True`)

---

## 4. Label Verification Evidence and Remaining Quality Risks

- **Verification Evidence**: All `697` pairs in `v2_audited` passed deterministic diff verification (`612` `InferredBugs` pairs contain explicit fix cues such as `using`/`Dispose`/`Close`/`finally` for `RESOURCE_LEAK`, null checks/`?.`/`??` for `NULL_DEREFERENCE`, or lock/initialization fixes, with `<= 75%` changed lines; `83` security CVE pairs from `CrossVul`/`CVEfixes`; `2` strictly filtered GitHub bug-fix pairs).
- **Remaining Quality Limitations Explaining Cross-Repository Generalization Drop**:
  1. **Single-Source Dominance (`87.80%` `InferredBugs`)**: Most training pairs test static resource/null patterns from one benchmark rather than general C# production bug diversity.
  2. **Small Sample Count (`976` train across `237` repos)**: Too small to prevent overfitting to repository style, explaining why validation (`83.82%` precision) drops on unseen test repositories (`64.58%`–`68.00%`).
  3. **Large Diffs Inside Retained Pairs (`86` pairs > `60%` changed lines)**: Some verified commits also refactor surrounding code alongside the defect fix.
  4. **Sparse Security Coverage in Splits**: `CVEfixes` (`22` test, `4` val) and `CrossVul` (`20` test, `14` val) have small validation/test counts.
