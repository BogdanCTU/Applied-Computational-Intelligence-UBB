# Held-Out Test Evaluation Report

- **Best Model (Selected Strictly on Validation Data)**: `ast_et`
- **Primary Objective**: Classification Accuracy >= `0.80` (secondary safeguard: >= 70% recall per class)
- **Held-Out Test Accuracy**: `0.6479` (95% Wilson CI: `[0.5956, 0.6969]`, Repo-Cluster 95% CI: `[0.5928, 0.7007]`)
- **Balanced Accuracy**: `0.6479`
- **Accuracy Target Achieved on Held-Out Test Set**: **NO**
- **Class Recall Safeguard (>= 0.70 Clean & Bugged)**: **NO** (Clean Rec: `0.8225`, Bugged Rec: `0.4734`)
- **Selected Decision Threshold**: `0.5196`
- **Held-Out Test Samples**: `338` (Actual Clean: `169`, Actual Bugged: `169`, Test Repositories: `109`)

## Model Comparison (Held-Out Test Set)

| Model | Threshold | Accuracy | Bal Acc | Prec (Clean) | Rec (Clean) | F1 (Clean) | Prec (Bugged) | Rec (Bugged) | F1 (Bugged) | Macro F1 | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ast_et` | 0.5196 | 0.6479 | 0.6479 | 0.6096 | 0.8225 | 0.7003 | 0.7273 | 0.4734 | 0.5735 | 0.6369 | 0.6735 | 0.7143 |
| `ast_hgb` | 0.6350 | 0.6331 | 0.6331 | 0.5856 | 0.9112 | 0.7130 | 0.8000 | 0.3550 | 0.4918 | 0.6024 | 0.6760 | 0.7195 |
| `ast_rf` | 0.5323 | 0.6391 | 0.6391 | 0.6017 | 0.8225 | 0.6950 | 0.7196 | 0.4556 | 0.5580 | 0.6265 | 0.6814 | 0.7222 |
| `baseline_lr` | 0.4841 | 0.5828 | 0.5828 | 0.5686 | 0.6864 | 0.6220 | 0.6045 | 0.4793 | 0.5347 | 0.5783 | 0.6285 | 0.6510 |
| `baseline_svm` | 0.7150 | 0.4852 | 0.4852 | 0.4920 | 0.9053 | 0.6375 | 0.4074 | 0.0651 | 0.1122 | 0.3749 | 0.3683 | 0.4274 |
| `hybrid_ensemble` | 0.6114 | 0.6391 | 0.6391 | 0.5929 | 0.8876 | 0.7109 | 0.7765 | 0.3905 | 0.5197 | 0.6153 | 0.6870 | 0.7312 |
| `hybrid_lr` | 0.5100 | 0.6598 | 0.6598 | 0.6337 | 0.7574 | 0.6900 | 0.6985 | 0.5621 | 0.6230 | 0.6565 | 0.6739 | 0.6692 |

## Best Model Confusion Matrix (`ast_et`)

| | Predicted Clean (0) | Predicted Bugged (1) |
|---|---:|---:|
| **Actual Clean (0)** | 139 | 30 |
| **Actual Bugged (1)** | 89 | 80 |

## Recommendations

- Best model 'ast_et' reached 64.79% accuracy (balanced accuracy 64.79%) on the held-out test set, below the 80.00% target.
- Collect larger compilable multi-file C# bug/fix solutions so Roslyn semantic and inter-procedural features resolve across full project graphs.
- Explore structural graph/AST-diff models that contrast before/after code edits directly without twin-boilerplate dilution.
