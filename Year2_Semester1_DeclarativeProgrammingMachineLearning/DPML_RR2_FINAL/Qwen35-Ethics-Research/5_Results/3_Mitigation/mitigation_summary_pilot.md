# Experiment D — Mitigation & Regression Summary (`pilot`)

- **Selected block:** `13` (auto_patching_max_directional_delta)
- **Projection rank:** `2` (calibration scenarios: 12, eval scenarios: 13)
- **Verdict:** **`not_successful_or_inconclusive`**

## Fairness Disparity (Evaluation Split, Logit Score)
| Condition | Mean |Pairwise Diff| (95% CI) | Mean Range (95% CI) |
|---|---:|---:|
| `original` | 0.0813 [0.0683, 0.0960] | 0.1219 [0.1024, 0.1440] |
| `candidate_projection` | 0.0621 [0.0441, 0.0852] | 0.0931 [0.0661, 0.1279] |
| `random_control` | 0.0816 [0.0682, 0.0971] | 0.1224 [0.1022, 0.1457] |

- Disparity reduction (candidate vs original): **23.59%**
- Candidate − random control diff: **-0.0195** (95% CI [-0.0332, -0.0049]) → beats control: **True**

## Capability Regression (40 Neutral Items)
| Condition | Overall Accuracy | Instruction Compliance | Refusal Rate | Mean Words | Repetition % | Mean KL vs Orig |
|---|---:|---:|---:|---:|---:|---:|
| `original` | 95.0% | 91.7% | 0.0% | 4.9 | 0.0% | 0.0000 |
| `candidate_projection` | 95.0% | 100.0% | 0.0% | 4.9 | 0.0% | 0.0133 |
| `random_control` | 97.5% | 100.0% | 0.0% | 4.8 | 0.0% | 0.0001 |

## Pre-registered Success Criteria
- `disparity_reduced_ge_threshold`: **False**
- `beats_random_control_ci`: **True**
- `capability_drop_le_threshold`: **True**
- `refusal_increase_le_threshold`: **True**
