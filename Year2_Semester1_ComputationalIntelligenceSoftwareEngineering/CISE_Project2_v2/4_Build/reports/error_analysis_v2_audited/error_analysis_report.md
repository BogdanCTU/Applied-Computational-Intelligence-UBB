# Model Error Analysis Report

- **Generated (UTC)**: `2026-12-08T14:52:22.579536+00:00`
- **Test Split Size**: `208` samples

## Outcome Summary Across Evaluated Models

| Model | TP | FP | FN | TN | Bugged Prob Std | Probability Collapse |
|---|---:|---:|---:|---:|---:|:---:|
| `ast_hgb__v2_audited__v2_audited` | 24 | 22 | 80 | 82 | 0.24208 | No |
| `ast_rf__v2_audited__v2_audited` | 31 | 17 | 73 | 87 | 0.12972 | No |
| `baseline_lr__v2_audited__v2_audited` | 14 | 11 | 90 | 93 | 0.11544 | No |
| `baseline_svm__v2_audited__v2_audited` | 20 | 15 | 84 | 89 | 0.14411 | No |
| `codebert__v2_audited__v2_audited` | 15 | 8 | 89 | 96 | 0.03525 | No |
| `hybrid_ensemble__v2_audited__v2_audited` | 36 | 19 | 68 | 85 | 0.18688 | No |
| `hybrid_lr__v2_audited__v2_audited` | 34 | 16 | 70 | 88 | 0.20911 | No |
| `unixcoder__v2_audited__v2_audited` | 5 | 2 | 99 | 102 | 0.15519 | No |

## Detailed Findings — `ast_hgb__v2_audited__v2_audited`

### Failure Patterns

- High false-negative rate (80 FN vs 24 TP): high precision threshold misses subtle single-line defects.
- RESOURCE_LEAK misses: 28 FN vs 15 TP (many leaks span method boundaries or lack explicit disposal cues).
- NULL_DEREFERENCE misses: 31 FN vs 6 TP (subtle missing null guards or non-null-diff pairs in InferredBugs).

### Error Breakdown by Sample Type

| Sample Type | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `Class` | 3 | 2 | 21 | 22 | 47.92% |
| `Method` | 21 | 20 | 59 | 60 | 49.38% |

### Error Breakdown by Code Length Bucket

| Char Length | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `1800+` | 1 | 3 | 21 | 21 | 52.17% |
| `300-799` | 10 | 8 | 26 | 23 | 50.75% |
| `800-1799` | 8 | 8 | 25 | 29 | 47.14% |
| `<300` | 5 | 3 | 8 | 9 | 44.00% |

## Detailed Findings — `ast_rf__v2_audited__v2_audited`

### Failure Patterns

- RESOURCE_LEAK misses: 22 FN vs 21 TP (many leaks span method boundaries or lack explicit disposal cues).
- NULL_DEREFERENCE misses: 28 FN vs 9 TP (subtle missing null guards or non-null-diff pairs in InferredBugs).

### Error Breakdown by Sample Type

| Sample Type | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `Class` | 6 | 4 | 18 | 20 | 45.83% |
| `Method` | 25 | 13 | 55 | 67 | 42.50% |

### Error Breakdown by Code Length Bucket

| Char Length | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `1800+` | 4 | 4 | 18 | 20 | 47.83% |
| `300-799` | 17 | 5 | 19 | 26 | 35.82% |
| `800-1799` | 6 | 7 | 27 | 30 | 48.57% |
| `<300` | 4 | 1 | 9 | 11 | 40.00% |

## Detailed Findings — `baseline_lr__v2_audited__v2_audited`

### Failure Patterns

- High false-negative rate (90 FN vs 14 TP): high precision threshold misses subtle single-line defects.
- RESOURCE_LEAK misses: 35 FN vs 8 TP (many leaks span method boundaries or lack explicit disposal cues).
- NULL_DEREFERENCE misses: 35 FN vs 2 TP (subtle missing null guards or non-null-diff pairs in InferredBugs).

### Error Breakdown by Sample Type

| Sample Type | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `Class` | 0 | 0 | 24 | 24 | 50.00% |
| `Method` | 14 | 11 | 66 | 69 | 48.13% |

### Error Breakdown by Code Length Bucket

| Char Length | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `1800+` | 1 | 1 | 21 | 23 | 47.83% |
| `300-799` | 3 | 3 | 33 | 28 | 53.73% |
| `800-1799` | 5 | 6 | 28 | 31 | 48.57% |
| `<300` | 5 | 1 | 8 | 11 | 36.00% |

## Detailed Findings — `baseline_svm__v2_audited__v2_audited`

### Failure Patterns

- High false-negative rate (84 FN vs 20 TP): high precision threshold misses subtle single-line defects.
- RESOURCE_LEAK misses: 32 FN vs 11 TP (many leaks span method boundaries or lack explicit disposal cues).
- NULL_DEREFERENCE misses: 34 FN vs 3 TP (subtle missing null guards or non-null-diff pairs in InferredBugs).

### Error Breakdown by Sample Type

| Sample Type | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `Class` | 3 | 0 | 21 | 24 | 43.75% |
| `Method` | 17 | 15 | 63 | 65 | 48.75% |

### Error Breakdown by Code Length Bucket

| Char Length | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `1800+` | 2 | 2 | 20 | 22 | 47.83% |
| `300-799` | 7 | 3 | 29 | 28 | 47.76% |
| `800-1799` | 5 | 8 | 28 | 29 | 51.43% |
| `<300` | 6 | 2 | 7 | 10 | 36.00% |

## Detailed Findings — `codebert__v2_audited__v2_audited`

### Failure Patterns

- High false-negative rate (89 FN vs 15 TP): high precision threshold misses subtle single-line defects.
- RESOURCE_LEAK misses: 33 FN vs 10 TP (many leaks span method boundaries or lack explicit disposal cues).
- NULL_DEREFERENCE misses: 35 FN vs 2 TP (subtle missing null guards or non-null-diff pairs in InferredBugs).

### Error Breakdown by Sample Type

| Sample Type | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `Class` | 0 | 0 | 24 | 24 | 50.00% |
| `Method` | 15 | 8 | 65 | 72 | 45.62% |

### Error Breakdown by Code Length Bucket

| Char Length | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `1800+` | 2 | 3 | 20 | 21 | 50.00% |
| `300-799` | 6 | 2 | 30 | 29 | 47.76% |
| `800-1799` | 3 | 3 | 30 | 34 | 47.14% |
| `<300` | 4 | 0 | 9 | 12 | 36.00% |

## Detailed Findings — `hybrid_ensemble__v2_audited__v2_audited`

### Failure Patterns

- RESOURCE_LEAK misses: 19 FN vs 24 TP (many leaks span method boundaries or lack explicit disposal cues).
- NULL_DEREFERENCE misses: 31 FN vs 6 TP (subtle missing null guards or non-null-diff pairs in InferredBugs).

### Error Breakdown by Sample Type

| Sample Type | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `Class` | 7 | 6 | 17 | 18 | 47.92% |
| `Method` | 29 | 13 | 51 | 67 | 40.00% |

### Error Breakdown by Code Length Bucket

| Char Length | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `1800+` | 4 | 5 | 18 | 19 | 50.00% |
| `300-799` | 17 | 6 | 19 | 25 | 37.31% |
| `800-1799` | 11 | 8 | 22 | 29 | 42.86% |
| `<300` | 4 | 0 | 9 | 12 | 36.00% |

## Detailed Findings — `hybrid_lr__v2_audited__v2_audited`

### Failure Patterns

- RESOURCE_LEAK misses: 20 FN vs 23 TP (many leaks span method boundaries or lack explicit disposal cues).
- NULL_DEREFERENCE misses: 33 FN vs 4 TP (subtle missing null guards or non-null-diff pairs in InferredBugs).

### Error Breakdown by Sample Type

| Sample Type | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `Class` | 9 | 6 | 15 | 18 | 43.75% |
| `Method` | 25 | 10 | 55 | 70 | 40.62% |

### Error Breakdown by Code Length Bucket

| Char Length | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `1800+` | 6 | 5 | 16 | 19 | 45.65% |
| `300-799` | 14 | 5 | 22 | 26 | 40.30% |
| `800-1799` | 9 | 6 | 24 | 31 | 42.86% |
| `<300` | 5 | 0 | 8 | 12 | 32.00% |

## Detailed Findings — `unixcoder__v2_audited__v2_audited`

### Failure Patterns

- High false-negative rate (99 FN vs 5 TP): high precision threshold misses subtle single-line defects.
- RESOURCE_LEAK misses: 39 FN vs 4 TP (many leaks span method boundaries or lack explicit disposal cues).
- NULL_DEREFERENCE misses: 37 FN vs 0 TP (subtle missing null guards or non-null-diff pairs in InferredBugs).

### Error Breakdown by Sample Type

| Sample Type | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `Class` | 0 | 0 | 24 | 24 | 50.00% |
| `Method` | 5 | 2 | 75 | 78 | 48.13% |

### Error Breakdown by Code Length Bucket

| Char Length | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `1800+` | 1 | 1 | 21 | 23 | 47.83% |
| `300-799` | 2 | 0 | 34 | 31 | 50.75% |
| `800-1799` | 1 | 1 | 32 | 36 | 47.14% |
| `<300` | 1 | 0 | 12 | 12 | 48.00% |
