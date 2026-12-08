# Held-Out Test Evaluation Report

- **Best Model (Selected Strictly on Validation Data)**: `hybrid_ensemble__v1_original__v2_ast`
- **Primary Objective**: `Bugged` Precision >= `0.80`
- **Held-Out Test `Bugged` Precision**: `0.5909`
- **Target Achieved on Held-Out Test Set**: **NO**
- **Held-Out Test Samples**: `745` (Actual Bugged: `375`, Predicted Bugged: `88`)

## Model Comparison (Held-Out Test Set)

| Model | Threshold | Accuracy | Prec (Bugged) | Rec (Bugged) | F1 (Bugged) | Prec (Clean) | Rec (Clean) | Macro F1 | Weighted F1 | ROC-AUC | PR-AUC | Pred Bugged |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ast_hgb__v1_original__v2_ast` | 0.6170 | 0.4980 | 0.5039 | 0.1733 | 0.2579 | 0.4968 | 0.8270 | 0.4393 | 0.4381 | 0.5361 | 0.5325 | 129 |
| `ast_rf__v1_original__v2_ast` | 0.5431 | 0.5208 | 0.5900 | 0.1573 | 0.2484 | 0.5101 | 0.8892 | 0.4483 | 0.4470 | 0.5842 | 0.5831 | 100 |
| `hybrid_lr__v1_original__v2_ast` | 0.6903 | 0.5195 | 0.6133 | 0.1227 | 0.2044 | 0.5090 | 0.9216 | 0.4301 | 0.4286 | 0.6050 | 0.5890 | 75 |
| `hybrid_ensemble__v1_original__v2_ast` | 0.6230 | 0.5181 | 0.5909 | 0.1387 | 0.2246 | 0.5084 | 0.9027 | 0.4375 | 0.4361 | 0.6002 | 0.5806 | 88 |

## Best Model Confusion Matrix (`hybrid_ensemble__v1_original__v2_ast`)

| | Predicted Clean (0) | Predicted Bugged (1) |
|---|---:|---:|
| **Actual Clean (0)** | 334 | 36 |
| **Actual Bugged (1)** | 323 | 52 |

## Recommendations

- Best model 'hybrid_ensemble__v1_original__v2_ast' reached 59.09% Bugged precision on the held-out test set, short of the 80.00% target.
- Collect additional high-confidence C# method/class bug-fix pairs from more diverse repositories to reduce domain shift across unseen repositories.
- Apply stricter commit-diff localization (line/statement-level context) so Clean and Bugged versions in long classes do not share overwhelming identical boilerplate.
- Consider larger C#-pretrained encoder checkpoints or focal/hard-negative training on near-miss clean diffs.
