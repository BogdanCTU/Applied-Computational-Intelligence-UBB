# Held-Out Test Evaluation Report

- **Best Model (Selected Strictly on Validation Data)**: `ast_rf__v2_audited__v2_audited`
- **Primary Objective**: `Bugged` Precision >= `0.80`
- **Held-Out Test `Bugged` Precision**: `0.6458`
- **Target Achieved on Held-Out Test Set**: **NO**
- **Held-Out Test Samples**: `208` (Actual Bugged: `104`, Predicted Bugged: `48`)

## Model Comparison (Held-Out Test Set)

| Model | Threshold | Accuracy | Prec (Bugged) | Rec (Bugged) | F1 (Bugged) | Prec (Clean) | Rec (Clean) | Macro F1 | Weighted F1 | ROC-AUC | PR-AUC | Pred Bugged |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `baseline_lr__v2_audited__v2_audited` | 0.5931 | 0.5144 | 0.5600 | 0.1346 | 0.2171 | 0.5082 | 0.8942 | 0.4326 | 0.4326 | 0.5996 | 0.5912 | 25 |
| `baseline_svm__v2_audited__v2_audited` | 0.5969 | 0.5240 | 0.5714 | 0.1923 | 0.2878 | 0.5145 | 0.8558 | 0.4652 | 0.4652 | 0.6069 | 0.6048 | 35 |
| `ast_hgb__v2_audited__v2_audited` | 0.7063 | 0.5096 | 0.5217 | 0.2308 | 0.3200 | 0.5062 | 0.7885 | 0.4683 | 0.4683 | 0.5259 | 0.5342 | 46 |
| `ast_rf__v2_audited__v2_audited` | 0.5691 | 0.5673 | 0.6458 | 0.2981 | 0.4079 | 0.5437 | 0.8365 | 0.5335 | 0.5335 | 0.5895 | 0.6174 | 48 |
| `hybrid_lr__v2_audited__v2_audited` | 0.5925 | 0.5865 | 0.6800 | 0.3269 | 0.4416 | 0.5570 | 0.8462 | 0.5567 | 0.5567 | 0.6339 | 0.6247 | 50 |
| `hybrid_ensemble__v2_audited__v2_audited` | 0.5900 | 0.5817 | 0.6545 | 0.3462 | 0.4528 | 0.5556 | 0.8173 | 0.5572 | 0.5572 | 0.5961 | 0.5954 | 55 |
| `codebert__v2_audited__v2_audited` | 0.5148 | 0.5337 | 0.6522 | 0.1442 | 0.2362 | 0.5189 | 0.9231 | 0.4503 | 0.4503 | 0.5608 | 0.5860 | 23 |
| `unixcoder__v2_audited__v2_audited` | 0.7278 | 0.5144 | 0.7143 | 0.0481 | 0.0901 | 0.5075 | 0.9808 | 0.3795 | 0.3795 | 0.5985 | 0.5956 | 7 |

## Best Model Confusion Matrix (`ast_rf__v2_audited__v2_audited`)

| | Predicted Clean (0) | Predicted Bugged (1) |
|---|---:|---:|
| **Actual Clean (0)** | 87 | 17 |
| **Actual Bugged (1)** | 73 | 31 |

## Recommendations

- Best model 'ast_rf__v2_audited__v2_audited' reached 64.58% Bugged precision on the held-out test set, short of the 80.00% target.
- Collect additional high-confidence C# method/class bug-fix pairs from more diverse repositories to reduce domain shift across unseen repositories.
- Apply stricter commit-diff localization (line/statement-level context) so Clean and Bugged versions in long classes do not share overwhelming identical boilerplate.
- Consider larger C#-pretrained encoder checkpoints or focal/hard-negative training on near-miss clean diffs.
