# Held-Out Test Evaluation Report

- **Best Model (Selected Strictly on Validation Data)**: `codebert`
- **Primary Objective**: `Bugged` Precision >= `0.80`
- **Held-Out Test `Bugged` Precision**: `0.6190` (95% Wilson CI: `[0.4956, 0.7288]`)
- **Target Achieved on Held-Out Test Set**: **NO**
- **Held-Out Test Samples**: `745` (Actual Bugged: `375`, Predicted Bugged: `63`)

## Model Comparison (Held-Out Test Set)

| Model | Threshold | Accuracy | Prec (Bugged) | Rec (Bugged) | F1 (Bugged) | Prec (Clean) | Rec (Clean) | Macro F1 | Weighted F1 | ROC-AUC | PR-AUC | Pred Bugged |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `baseline_lr` | 0.7009 | 0.5034 | 0.5581 | 0.0640 | 0.1148 | 0.5000 | 0.9486 | 0.3848 | 0.3830 | 0.5982 | 0.5850 | 43 |
| `baseline_svm` | 0.5766 | 0.4993 | 0.5278 | 0.0507 | 0.0925 | 0.4979 | 0.9541 | 0.3734 | 0.3715 | 0.5954 | 0.5823 | 36 |
| `codebert` | 0.4856 | 0.5168 | 0.6190 | 0.1040 | 0.1781 | 0.5073 | 0.9351 | 0.4179 | 0.4163 | 0.5553 | 0.5519 | 63 |
| `unixcoder` | 0.5195 | 0.5114 | 0.6038 | 0.0853 | 0.1495 | 0.5043 | 0.9432 | 0.4034 | 0.4017 | 0.5495 | 0.5500 | 53 |

## Best Model Confusion Matrix (`codebert`)

| | Predicted Clean (0) | Predicted Bugged (1) |
|---|---:|---:|
| **Actual Clean (0)** | 346 | 24 |
| **Actual Bugged (1)** | 336 | 39 |

## Recommendations

- Best model 'codebert' reached 61.90% Bugged precision on the held-out test set, short of the 80.00% target.
- Collect additional high-confidence C# method/class bug-fix pairs from more diverse repositories to reduce domain shift across unseen repositories.
- Apply stricter commit-diff localization (line/statement-level context) so Clean and Bugged versions in long classes do not share overwhelming identical boilerplate.
- Consider larger C#-pretrained encoder checkpoints or focal/hard-negative training on near-miss clean diffs.
