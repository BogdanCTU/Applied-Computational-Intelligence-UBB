# Dataset Documentation

## 1. Canonical Dataset Overview

All training, validation, testing, CLI commands, and GUI browsing use one canonical, **C#-only** dataset under `2_Dataset/splits/{train,val,test}` (`2_Dataset/dataset_metadata.json`).

| Property | Rebuilt Workspace (2026-12-26) | Dec 10 Preserved Reference |
|---|---|---|
| **Total Samples** | `13,042` (`Clean = 6,521`, `Bugged = 6,521`) | `12,944` (`Clean = 6,472`, `Bugged = 6,472`) |
| **Sample Types** | `Method = 9,708` (`74.44%`), `Class = 3,334` (`25.56%`) | `Method = 9,648` (`74.54%`), `Class = 3,296` (`25.46%`) |
| **Unique Repositories (Families)** | `2,477` (`2,436` families) | `2,578` (`2,540` families) |
| **Syntax Valid Rate** | `99.51%` | `99.48%` |
| **Char Length (`min / median / mean / p90 / max`)** | `39 / 1013.0 / 1223.25 / 2544.9 / 3500` | `39 / 1010.0 / 1226.38 / 2571.0 / 3500` |
| **Line Count (`min / median / mean / p90 / max`)** | `2 / 27.0 / 33.04 / 68.0 / 120` | `2 / 27.0 / 33.23 / 68.0 / 120` |

### Sources Represented

| Source | Rebuilt Raw | Rebuilt Final | Dec 10 Final | Notes |
|---|---:|---:|---:|---|
| **`commitpack`** (`bigcode/commitpack` + `commitpackft`) | `13,000` | `11,996` | `11,998` | Real permissive C# bug-fix commits (`26` shards, `330,257` lines scanned) + `30%` hard clean siblings |
| **`inferredbugs`** (`microsoft/InferredBugs`) | `6,764` | `1,046` | `886` | Static-analysis bug/fix pairs (`641` repos scanned) + `50%` hard clean siblings |
| **`crossvul`** (`hitoshura25/crossvul`) | `0` *(HTTP 503)* | `0` | `56` | HuggingFace `datasets-server` returned HTTP 503 twice during the Dec 26 rebuild |
| **`github`** (`mine-github` API collector) | — | `0` | `4` | Not re-run during rebuild to preserve unauthenticated GitHub quota for the demo |

---

## 2. Cleaning, Verification & Hard Clean Siblings

1. **Length & syntax filtering**: `19,764` raw → `19,252` cleaned (`512` length rejects; `0` severe syntax drops; `93` minor syntax errors retained).
2. **4-level deduplication**: Exact hash (`943` conflicts, `818` dups), whitespace (`14` conflicts, `10` dups), identifier-normalized (`16` conflicts, `17` dups), and 5-gram AST SimHash (`82` conflicts, `23` dups across `49` clusters) → `17,329` records.
3. **Strict pair verification**: Retained `6,521` verified pairs (`13,042` samples), rejecting `741` unpaired/incomplete, `923` `no_resource_disposal_fix`, `380` `no_null_safety_fix`, `223` `no_net_positive_null_dereference_fix`, `115` `oversized_rewrite`, `70` `no_net_positive_resource_leak_fix`, `32` cosmetic, `19` `no_uninitialized_value_fix`, `10` `no_concurrency_defect_fix`, and `1` `no_net_positive_uninitialized_value_fix`.
4. **Matched hard clean siblings**: Within each split, substituted 5-feature-matched untouched clean siblings for `50%` of `inferredbugs` twins (`train=181`, `val=34`, `test=42`) and `30%` of `commitpack` twins (`train=976`, `val=209`, `test=202`).

---

## 3. Splits, Categories & Confounder Audit (`4_Build/reports/confounder_audit.json`)

| Split | Total | Clean (`0`) | Bugged (`1`) | Repositories | Repo Families | Methods | Classes |
|---|---:|---:|---:|---:|---:|---:|---:|
| **`train`** | `9,128` | `4,564` | `4,564` | `1,710` | `1,679` | `6,792` | `2,336` |
| **`val`** | `1,960` | `980` | `980` | `352` | `349` | `1,462` | `498` |
| **`test`** | `1,954` | `977` | `977` | `415` | `408` | `1,454` | `500` |

- **Leakage checks**: `leakage_checks_passed = true`, `repository_disjoint = true`, `repository_family_disjoint = true`, `cross_split_near_dups = 0`.
- **Confounder checks (rebuilt `val = 1,960`)**: `ConfLen` (`LR=0.5153`, `HGB=0.5332`, pass), `ConfComplexity` (`LR=0.5327`, `HGB=0.5286`, pass), `ConfSource` (`0.5000`, pass), `ConfSampleType` (`0.5000`, pass), `ConfCtxMeta` (`LR=0.5015`, `HGB=0.5005`, pass), `PureASTSanity` (`HGB=0.6194` acc / `0.6669` ROC-AUC).
- **Bug categories (`6,521` Bugged)**: `NULL_DEREFERENCE` (`4,031`), `BOUNDARY_CHECK` (`826`), `EXCEPTION_HANDLING` (`640`), `RESOURCE_LEAK` (`638`), `CONCURRENCY_DEFECT` (`261`), `SECURITY_FIX` (`94`), `UNINITIALIZED_VALUE` (`31`).
- **Label confidence**: `12,971` `high`, `71` `medium`.

---

## 4. Demonstration Data

- **`2_Dataset/demo_samples.json`**: `7` manually authored, verified C# method and class examples for GUI Demo Mode.
- **`2_Dataset/real_world_demo/`**: Independently verified `FluentValidation/FluentValidation` (`Apache-2.0`, issue `#2361`) unseen bug-fix pair with full provenance and recorded CLI output.

*(Note: A legacy `2_Dataset/benchmarks/baseline_test_280.*` file from Dec 10 is absent in this workspace copy and was not fabricated. It is an optional historical comparison artifact, checked by `test_optional_legacy_baseline_benchmark_integrity()` which skips explicitly when absent. The Dec 10 preserved reference metadata and Dec 26 rebuilt dataset use different splits and must not be treated as directly comparable.)*
