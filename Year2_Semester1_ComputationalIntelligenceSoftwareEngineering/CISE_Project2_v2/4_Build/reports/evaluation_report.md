# Held-Out Test Evaluation Report

- **Best Model (Selected Strictly on Validation Data)**: `hybrid_ensemble`
- **Primary Objective**: Classification Accuracy >= `0.80` (secondary safeguard: >= 70% recall per class)
- **Held-Out Test Accuracy**: `0.6309` (95% Wilson CI: `[0.6092, 0.6521]`, Repo-Cluster 95% CI: `[0.6127, 0.6489]`)
- **Balanced Accuracy**: `0.6309`
- **Accuracy Target Achieved on Held-Out Test Set**: **NO**
- **Class Recall Safeguard (>= 0.70 Clean & Bugged)**: **NO** (Clean Rec: `0.7660`, Bugged Rec: `0.4959`)
- **Selected Decision Threshold**: `0.5404`
- **Held-Out Test Samples**: `1940` (Actual Clean: `970`, Actual Bugged: `970`, Test Repositories: `410`)

## Model Comparison (Held-Out Test Set)

| Model | Threshold | Accuracy | Bal Acc | Prec (Clean) | Rec (Clean) | F1 (Clean) | Prec (Bugged) | Rec (Bugged) | F1 (Bugged) | Macro F1 | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ast_et` | 0.5482 | 0.6160 | 0.6160 | 0.5844 | 0.8031 | 0.6765 | 0.6853 | 0.4289 | 0.5276 | 0.6020 | 0.6542 | 0.6664 |
| `ast_hgb` | 0.5986 | 0.6196 | 0.6196 | 0.5804 | 0.8629 | 0.6940 | 0.7329 | 0.3763 | 0.4973 | 0.5957 | 0.6722 | 0.6853 |
| `ast_rf` | 0.5575 | 0.6273 | 0.6273 | 0.5920 | 0.8196 | 0.6874 | 0.7069 | 0.4351 | 0.5386 | 0.6130 | 0.6757 | 0.6946 |
| `baseline_lr` | 0.4805 | 0.5954 | 0.5954 | 0.5951 | 0.5969 | 0.5960 | 0.5957 | 0.5938 | 0.5947 | 0.5954 | 0.6287 | 0.6393 |
| `baseline_svm` | 0.5112 | 0.6062 | 0.6062 | 0.5920 | 0.6835 | 0.6344 | 0.6256 | 0.5289 | 0.5732 | 0.6038 | 0.6325 | 0.6413 |
| `emb_ast_hybrid_hgb` | 0.5495 | 0.6222 | 0.6222 | 0.5896 | 0.8041 | 0.6803 | 0.6921 | 0.4402 | 0.5381 | 0.6092 | 0.6699 | 0.6838 |
| `emb_ast_hybrid_lr` | 0.4289 | 0.5768 | 0.5768 | 0.5979 | 0.4691 | 0.5257 | 0.5632 | 0.6845 | 0.6180 | 0.5718 | 0.6149 | 0.6280 |
| `emb_ast_hybrid_mlp` | 0.5351 | 0.5613 | 0.5613 | 0.5514 | 0.6577 | 0.5999 | 0.5760 | 0.4649 | 0.5145 | 0.5572 | 0.5780 | 0.5760 |
| `emb_codebert_lr` | 0.5380 | 0.5593 | 0.5593 | 0.5473 | 0.6856 | 0.6087 | 0.5793 | 0.4330 | 0.4956 | 0.5521 | 0.5840 | 0.5923 |
| `emb_codebert_mlp` | 0.6460 | 0.5284 | 0.5284 | 0.5170 | 0.8608 | 0.6460 | 0.5846 | 0.1959 | 0.2934 | 0.4697 | 0.5362 | 0.5497 |
| `emb_hybrid_ensemble` | 0.5664 | 0.6320 | 0.6320 | 0.5985 | 0.8021 | 0.6855 | 0.7000 | 0.4619 | 0.5565 | 0.6210 | 0.6686 | 0.6846 |
| `emb_unixcoder_lr` | 0.4424 | 0.5521 | 0.5521 | 0.5669 | 0.4412 | 0.4962 | 0.5426 | 0.6629 | 0.5968 | 0.5465 | 0.5789 | 0.5852 |
| `emb_unixcoder_mlp` | 0.4811 | 0.5397 | 0.5397 | 0.5490 | 0.4443 | 0.4912 | 0.5333 | 0.6351 | 0.5798 | 0.5355 | 0.5543 | 0.5572 |
| `hybrid_ensemble` | 0.5404 | 0.6309 | 0.6309 | 0.6031 | 0.7660 | 0.6748 | 0.6794 | 0.4959 | 0.5733 | 0.6241 | 0.6668 | 0.6841 |
| `hybrid_lr` | 0.5692 | 0.6041 | 0.6041 | 0.5877 | 0.6979 | 0.6381 | 0.6282 | 0.5103 | 0.5631 | 0.6006 | 0.6378 | 0.6435 |

## Best Model Confusion Matrix (`hybrid_ensemble`)

| | Predicted Clean (0) | Predicted Bugged (1) |
|---|---:|---:|
| **Actual Clean (0)** | 743 | 227 |
| **Actual Bugged (1)** | 489 | 481 |

## Recommendations

- Best model 'hybrid_ensemble' reached 63.09% accuracy (balanced accuracy 63.09%) on the held-out test set, below the 80.00% target.
- Collect larger compilable multi-file C# bug/fix solutions so Roslyn semantic and inter-procedural features resolve across full project graphs.
- Explore structural graph/AST-diff models that contrast before/after code edits directly without twin-boilerplate dilution.
