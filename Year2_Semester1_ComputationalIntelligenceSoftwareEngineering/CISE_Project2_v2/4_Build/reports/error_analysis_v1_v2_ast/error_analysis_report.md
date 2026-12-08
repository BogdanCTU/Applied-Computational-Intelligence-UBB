# Model Error Analysis Report

- **Generated (UTC)**: `2026-12-08T14:52:25.026979+00:00`
- **Test Split Size**: `745` samples

## Outcome Summary Across Evaluated Models

| Model | TP | FP | FN | TN | Bugged Prob Std | Probability Collapse |
|---|---:|---:|---:|---:|---:|:---:|
| `ast_hgb__v1_original__v2_ast` | 65 | 64 | 310 | 306 | 0.11070 | No |
| `ast_rf__v1_original__v2_ast` | 59 | 41 | 316 | 329 | 0.02787 | No |
| `hybrid_ensemble__v1_original__v2_ast` | 52 | 36 | 323 | 334 | 0.09584 | No |
| `hybrid_lr__v1_original__v2_ast` | 46 | 29 | 329 | 341 | 0.14564 | No |

## Detailed Findings — `ast_hgb__v1_original__v2_ast`

### Failure Patterns

- High false-negative rate (310 FN vs 65 TP): high precision threshold misses subtle single-line defects.
- RESOURCE_LEAK misses: 251 FN vs 56 TP (many leaks span method boundaries or lack explicit disposal cues).
- NULL_DEREFERENCE misses: 50 FN vs 5 TP (subtle missing null guards or non-null-diff pairs in InferredBugs).

### Error Breakdown by Sample Type

| Sample Type | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `Class` | 10 | 10 | 66 | 65 | 50.33% |
| `Method` | 55 | 54 | 244 | 241 | 50.17% |

### Error Breakdown by Code Length Bucket

| Char Length | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `1800+` | 10 | 6 | 71 | 66 | 50.33% |
| `300-799` | 25 | 29 | 120 | 124 | 50.00% |
| `800-1799` | 16 | 13 | 89 | 87 | 49.76% |
| `<300` | 14 | 16 | 30 | 29 | 51.69% |

## Detailed Findings — `ast_rf__v1_original__v2_ast`

### Failure Patterns

- High false-negative rate (316 FN vs 59 TP): high precision threshold misses subtle single-line defects.
- RESOURCE_LEAK misses: 248 FN vs 59 TP (many leaks span method boundaries or lack explicit disposal cues).
- NULL_DEREFERENCE misses: 55 FN vs 0 TP (subtle missing null guards or non-null-diff pairs in InferredBugs).

### Error Breakdown by Sample Type

| Sample Type | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `Class` | 14 | 8 | 62 | 67 | 46.36% |
| `Method` | 45 | 33 | 254 | 262 | 48.32% |

### Error Breakdown by Code Length Bucket

| Char Length | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `1800+` | 5 | 4 | 76 | 68 | 52.29% |
| `300-799` | 30 | 23 | 115 | 130 | 46.31% |
| `800-1799` | 18 | 9 | 87 | 91 | 46.83% |
| `<300` | 6 | 5 | 38 | 40 | 48.31% |

## Detailed Findings — `hybrid_ensemble__v1_original__v2_ast`

### Failure Patterns

- High false-negative rate (323 FN vs 52 TP): high precision threshold misses subtle single-line defects.
- RESOURCE_LEAK misses: 258 FN vs 49 TP (many leaks span method boundaries or lack explicit disposal cues).
- NULL_DEREFERENCE misses: 53 FN vs 2 TP (subtle missing null guards or non-null-diff pairs in InferredBugs).

### Error Breakdown by Sample Type

| Sample Type | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `Class` | 14 | 3 | 62 | 72 | 43.05% |
| `Method` | 38 | 33 | 261 | 262 | 49.49% |

### Error Breakdown by Code Length Bucket

| Char Length | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `1800+` | 5 | 1 | 76 | 71 | 50.33% |
| `300-799` | 24 | 18 | 121 | 135 | 46.64% |
| `800-1799` | 19 | 10 | 86 | 90 | 46.83% |
| `<300` | 4 | 7 | 40 | 38 | 52.81% |

## Detailed Findings — `hybrid_lr__v1_original__v2_ast`

### Failure Patterns

- High false-negative rate (329 FN vs 46 TP): high precision threshold misses subtle single-line defects.
- RESOURCE_LEAK misses: 264 FN vs 43 TP (many leaks span method boundaries or lack explicit disposal cues).
- NULL_DEREFERENCE misses: 54 FN vs 1 TP (subtle missing null guards or non-null-diff pairs in InferredBugs).

### Error Breakdown by Sample Type

| Sample Type | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `Class` | 13 | 5 | 63 | 70 | 45.03% |
| `Method` | 33 | 24 | 266 | 271 | 48.82% |

### Error Breakdown by Code Length Bucket

| Char Length | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `1800+` | 6 | 2 | 75 | 70 | 50.33% |
| `300-799` | 20 | 12 | 125 | 141 | 45.97% |
| `800-1799` | 17 | 13 | 88 | 87 | 49.27% |
| `<300` | 3 | 2 | 41 | 43 | 48.31% |
