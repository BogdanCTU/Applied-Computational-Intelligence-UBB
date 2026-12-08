# Model Error Analysis Report

- **Generated (UTC)**: `2026-12-08T14:39:56.361814+00:00`
- **Test Split Size**: `745` samples

## Outcome Summary Across Evaluated Models

| Model | TP | FP | FN | TN | Bugged Prob Std | Probability Collapse |
|---|---:|---:|---:|---:|---:|:---:|
| `baseline_lr` | 24 | 19 | 351 | 351 | 0.12749 | No |
| `baseline_svm` | 19 | 17 | 356 | 353 | 0.04820 | No |
| `codebert` | 39 | 24 | 336 | 346 | 0.00225 | YES |
| `unixcoder` | 32 | 21 | 343 | 349 | 0.01200 | YES |

## Detailed Findings — `baseline_lr`

### Failure Patterns

- High false-negative rate (351 FN vs 24 TP): high precision threshold misses subtle single-line defects.
- RESOURCE_LEAK misses: 284 FN vs 23 TP (many leaks span method boundaries or lack explicit disposal cues).
- NULL_DEREFERENCE misses: 54 FN vs 1 TP (subtle missing null guards or non-null-diff pairs in InferredBugs).

### Error Breakdown by Sample Type

| Sample Type | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `Class` | 4 | 2 | 72 | 73 | 49.01% |
| `Method` | 20 | 17 | 279 | 278 | 49.83% |

### Error Breakdown by Code Length Bucket

| Char Length | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `1800+` | 3 | 0 | 78 | 72 | 50.98% |
| `300-799` | 15 | 12 | 130 | 141 | 47.65% |
| `800-1799` | 4 | 5 | 101 | 95 | 51.71% |
| `<300` | 2 | 2 | 42 | 43 | 49.44% |

## Detailed Findings — `baseline_svm`

### Failure Patterns

- High false-negative rate (356 FN vs 19 TP): high precision threshold misses subtle single-line defects.
- RESOURCE_LEAK misses: 289 FN vs 18 TP (many leaks span method boundaries or lack explicit disposal cues).
- NULL_DEREFERENCE misses: 54 FN vs 1 TP (subtle missing null guards or non-null-diff pairs in InferredBugs).

### Error Breakdown by Sample Type

| Sample Type | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `Class` | 2 | 1 | 74 | 74 | 49.67% |
| `Method` | 17 | 16 | 282 | 279 | 50.17% |

### Error Breakdown by Code Length Bucket

| Char Length | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `1800+` | 2 | 0 | 79 | 72 | 51.63% |
| `300-799` | 12 | 8 | 133 | 145 | 47.32% |
| `800-1799` | 3 | 5 | 102 | 95 | 52.20% |
| `<300` | 2 | 4 | 42 | 41 | 51.69% |

## Detailed Findings — `codebert`

### Failure Patterns

- Severe probability collapse detected (std=0.00225, range=[0.4767, 0.4893]): predictions depend on tiny logit fluctuations near 0.50.
- High false-negative rate (336 FN vs 39 TP): high precision threshold misses subtle single-line defects.
- RESOURCE_LEAK misses: 271 FN vs 36 TP (many leaks span method boundaries or lack explicit disposal cues).
- NULL_DEREFERENCE misses: 52 FN vs 3 TP (subtle missing null guards or non-null-diff pairs in InferredBugs).

### Error Breakdown by Sample Type

| Sample Type | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `Class` | 5 | 2 | 71 | 73 | 48.34% |
| `Method` | 34 | 22 | 265 | 273 | 48.32% |

### Error Breakdown by Code Length Bucket

| Char Length | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `1800+` | 3 | 0 | 78 | 72 | 50.98% |
| `300-799` | 22 | 18 | 123 | 135 | 47.32% |
| `800-1799` | 6 | 4 | 99 | 96 | 50.24% |
| `<300` | 8 | 2 | 36 | 43 | 42.70% |

## Detailed Findings — `unixcoder`

### Failure Patterns

- Severe probability collapse detected (std=0.01200, range=[0.4685, 0.5376]): predictions depend on tiny logit fluctuations near 0.50.
- High false-negative rate (343 FN vs 32 TP): high precision threshold misses subtle single-line defects.
- RESOURCE_LEAK misses: 275 FN vs 32 TP (many leaks span method boundaries or lack explicit disposal cues).
- NULL_DEREFERENCE misses: 55 FN vs 0 TP (subtle missing null guards or non-null-diff pairs in InferredBugs).

### Error Breakdown by Sample Type

| Sample Type | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `Class` | 2 | 3 | 74 | 72 | 50.99% |
| `Method` | 30 | 18 | 269 | 277 | 48.32% |

### Error Breakdown by Code Length Bucket

| Char Length | TP | FP | FN | TN | Error Rate |
|---|---:|---:|---:|---:|---:|
| `1800+` | 4 | 2 | 77 | 70 | 51.63% |
| `300-799` | 21 | 15 | 124 | 138 | 46.64% |
| `800-1799` | 5 | 3 | 100 | 97 | 50.24% |
| `<300` | 2 | 1 | 42 | 44 | 48.31% |
