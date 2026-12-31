# Held-Out Test Evaluation Report

- **Best Model (Selected Strictly on Validation Data)**: `hybrid_ensemble`
- **Primary Objective**: Classification Accuracy >= `0.80` (secondary safeguard: >= 70% recall per class)
- **Held-Out Test Accuracy**: `0.6198` (95% Wilson CI: `[0.598, 0.641]`, Repo-Cluster 95% CI: `[0.6005, 0.6388]`)
- **Balanced Accuracy**: `0.6198`
- **Accuracy Target Achieved on Held-Out Test Set**: **NO**
- **Class Recall Safeguard (>= 0.70 Clean & Bugged)**: **NO** (Clean Rec: `0.7247`, Bugged Rec: `0.5148`)
- **Selected Decision Threshold**: `0.5099`
- **Held-Out Test Samples**: `1954` (Actual Clean: `977`, Actual Bugged: `977`, Test Repositories: `415`)

## Model Comparison (Held-Out Test Set)

| Model | Threshold | Accuracy | Bal Acc | Prec (Clean) | Rec (Clean) | F1 (Clean) | Prec (Bugged) | Rec (Bugged) | F1 (Bugged) | Macro F1 | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ast_et` | 0.5038 | 0.6105 | 0.6105 | 0.5942 | 0.6970 | 0.6415 | 0.6337 | 0.5241 | 0.5737 | 0.6076 | 0.6511 | 0.6732 |
| `ast_hgb` | 0.5130 | 0.6157 | 0.6157 | 0.5911 | 0.7503 | 0.6613 | 0.6583 | 0.4811 | 0.5559 | 0.6086 | 0.6741 | 0.6851 |
| `ast_rf` | 0.4656 | 0.6044 | 0.6044 | 0.5955 | 0.6510 | 0.6220 | 0.6151 | 0.5578 | 0.5851 | 0.6035 | 0.6675 | 0.6875 |
| `baseline_lr` | 0.5377 | 0.5998 | 0.5998 | 0.5859 | 0.6807 | 0.6297 | 0.6190 | 0.5189 | 0.5646 | 0.5972 | 0.6336 | 0.6392 |
| `baseline_svm` | 0.5292 | 0.6075 | 0.6075 | 0.5861 | 0.7318 | 0.6509 | 0.6431 | 0.4831 | 0.5517 | 0.6013 | 0.6384 | 0.6464 |
| `hybrid_ensemble` | 0.5099 | 0.6198 | 0.6198 | 0.5990 | 0.7247 | 0.6559 | 0.6516 | 0.5148 | 0.5752 | 0.6155 | 0.6759 | 0.6976 |
| `hybrid_lr` | 0.5471 | 0.6203 | 0.6203 | 0.6039 | 0.6991 | 0.6480 | 0.6428 | 0.5415 | 0.5878 | 0.6179 | 0.6558 | 0.6578 |
| `localized_block_mil` | 0.5226 | 0.6264 | 0.6264 | 0.5984 | 0.7687 | 0.6729 | 0.6767 | 0.4841 | 0.5644 | 0.6187 | 0.6756 | 0.6881 |

## Best Model Confusion Matrix (`hybrid_ensemble`)

| | Predicted Clean (0) | Predicted Bugged (1) |
|---|---:|---:|
| **Actual Clean (0)** | 708 | 269 |
| **Actual Bugged (1)** | 474 | 503 |

## Recommendations

- Best model 'hybrid_ensemble' reached 61.98% accuracy (balanced accuracy 61.98%) on the held-out test set, below the 80.00% target.
- Collect larger compilable multi-file C# bug/fix solutions so Roslyn semantic and inter-procedural features resolve across full project graphs.
- Explore structural graph/AST-diff models that contrast before/after code edits directly without twin-boilerplate dilution.
