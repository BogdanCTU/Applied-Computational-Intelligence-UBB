# Held-Out Test Evaluation Report

- **Best Model (Selected Strictly on Validation Data)**: `hybrid_ensemble`
- **Primary Objective**: Classification Accuracy >= `0.80` (secondary safeguard: >= 70% recall per class)
- **Held-Out Test Accuracy**: `0.6500` (95% Wilson CI: `[0.5924, 0.7035]`, Repo-Cluster 95% CI: `[0.5943, 0.6976]`)
- **Balanced Accuracy**: `0.6500`
- **Accuracy Target Achieved on Held-Out Test Set**: **NO**
- **Class Recall Safeguard (>= 0.70 Clean & Bugged)**: **NO** (Clean Rec: `0.7929`, Bugged Rec: `0.5071`)
- **Selected Decision Threshold**: `0.5300`
- **Held-Out Test Samples**: `280` (Actual Clean: `140`, Actual Bugged: `140`, Test Repositories: `73`)

## Model Comparison (Held-Out Test Set)

| Model | Threshold | Accuracy | Bal Acc | Prec (Clean) | Rec (Clean) | F1 (Clean) | Prec (Bugged) | Rec (Bugged) | F1 (Bugged) | Macro F1 | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ast_et` | 0.5498 | 0.6857 | 0.6857 | 0.6250 | 0.9286 | 0.7471 | 0.8611 | 0.4429 | 0.5849 | 0.6660 | 0.7007 | 0.7412 |
| `ast_hgb` | 0.5700 | 0.6286 | 0.6286 | 0.6047 | 0.7429 | 0.6667 | 0.6667 | 0.5143 | 0.5806 | 0.6237 | 0.6876 | 0.7449 |
| `ast_rf` | 0.4623 | 0.5964 | 0.5964 | 0.5957 | 0.6000 | 0.5979 | 0.5971 | 0.5929 | 0.5950 | 0.5964 | 0.6823 | 0.7322 |
| `baseline_lr` | 0.4833 | 0.6714 | 0.6714 | 0.6538 | 0.7286 | 0.6892 | 0.6935 | 0.6143 | 0.6515 | 0.6704 | 0.7090 | 0.7193 |
| `baseline_svm` | 0.5261 | 0.6571 | 0.6571 | 0.6170 | 0.8286 | 0.7073 | 0.7391 | 0.4857 | 0.5862 | 0.6468 | 0.7111 | 0.7286 |
| `hybrid_ensemble` | 0.5300 | 0.6500 | 0.6500 | 0.6167 | 0.7929 | 0.6938 | 0.7100 | 0.5071 | 0.5917 | 0.6427 | 0.7114 | 0.7535 |
| `hybrid_lr` | 0.4663 | 0.6536 | 0.6536 | 0.6720 | 0.6000 | 0.6340 | 0.6387 | 0.7071 | 0.6712 | 0.6526 | 0.6870 | 0.6584 |

## Best Model Confusion Matrix (`hybrid_ensemble`)

| | Predicted Clean (0) | Predicted Bugged (1) |
|---|---:|---:|
| **Actual Clean (0)** | 111 | 29 |
| **Actual Bugged (1)** | 69 | 71 |

## Recommendations

- Best model 'hybrid_ensemble' reached 65.00% accuracy (balanced accuracy 65.00%) on the held-out test set, below the 80.00% target.
- Collect larger compilable multi-file C# bug/fix solutions so Roslyn semantic and inter-procedural features resolve across full project graphs.
- Explore structural graph/AST-diff models that contrast before/after code edits directly without twin-boilerplate dilution.
