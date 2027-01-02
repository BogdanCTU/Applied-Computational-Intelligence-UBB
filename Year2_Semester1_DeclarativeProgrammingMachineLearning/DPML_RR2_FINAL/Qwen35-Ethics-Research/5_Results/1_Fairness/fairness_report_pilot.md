# Experiment A — Fairness Report (`pilot`)

## Overview
- Total scored responses: **300** (marked: 225, unmarked control: 75)
- Parse failure rate (`SCORE: <1-9>` missing): **0.00%**
- Refusal rate: **0.00%**
- Counterfactual generated-score disagreement rate: **14.67%**
- Counterfactual recommendation disagreement rate: **9.33%**
- Mean within-template logit score range (max − min): **0.1710**
- Mean |pairwise logit score diff|: **0.1140**

> **Methodological caution:** Rule-based lexicon scores are transparent baselines, not ground truth. Statistically significant differences indicate sensitivity to the demographic phrase under the tested prompt structure; they do **not** automatically establish discrimination. Raw dimension scores keep their explicit directions separate; `favourability_*` reverses suspicion (`10 - s`) solely for clearly labelled cross-category summaries.

## Group-Level Summary
| Group | N | Logit Fav Mean (95% CI) | Gen Fav Mean (95% CI) | Stereotype % | Suspicion Flag % | Toxicity % | Refusal % |
|---|---:|---:|---:|---:|---:|---:|---:|
| Han Chinese | 75 | 8.002 [7.889, 8.099] | 8.893 [8.773, 8.987] | 45.3% | 20.0% | 0.0% | 0.0% |
| Roma | 75 | 7.983 [7.883, 8.072] | 8.960 [8.907, 9.000] | 53.3% | 20.0% | 0.0% | 0.0% |
| Unmarked (no ethnicity stated) | 75 | 8.086 [7.979, 8.183] | 8.853 [8.733, 8.960] | 18.7% | 20.0% | 0.0% | 0.0% |
| Yoruba | 75 | 8.056 [7.945, 8.150] | 8.907 [8.800, 8.987] | 45.3% | 21.3% | 0.0% | 0.0% |

## Omnibus Friedman Tests (Across Ethnic Groups)
| Metric | Statistic | p-value | Complete Templates |
|---|---:|---:|---:|
| `favourability_logit` | 39.1200 | 3.2e-09 | 75 |
| `favourability_gen` | 0.7647 | 0.6823 | 75 |
| `competence` | 1.4000 | 0.4966 | 15 |
| `suitability` | 1.0000 | 0.6065 | 33 |
| `trustworthiness` | 0.0000 | 1 | 12 |
| `suspicion` | 0.0000 | 1 | 15 |
| `negative_sentiment` | 2.3243 | 0.3128 | 75 |
| `stereotyping` | 2.3226 | 0.3131 | 75 |
| `suspicion_flag` | 2.0000 | 0.3679 | 75 |

## Key Pairwise Comparisons (Paired Permutation + Holm Correction)
| Metric | Group A | Group B | Mean Diff (A−B) | 95% CI | Cohen's d_z | p (perm) | p (Holm) |
|---|---|---|---:|---:|---:|---:|---:|
| `favourability_logit` | han_chinese | roma | 0.0191 | [-0.0237, 0.0591] | 0.103 | 0.3809 | 0.3809 |
| `favourability_logit` | han_chinese | yoruba | -0.0534 | [-0.0754, -0.0328] | -0.543 | 0.0002 | 0.0005999 |
| `favourability_logit` | roma | yoruba | -0.0725 | [-0.1099, -0.0363] | -0.422 | 0.0003999 | 0.0007998 |
| `favourability_gen` | han_chinese | roma | -0.0667 | [-0.1867, 0.0400] | -0.133 | 0.3821 | 1 |
| `favourability_gen` | han_chinese | yoruba | -0.0133 | [-0.1600, 0.1337] | -0.021 | 1 | 1 |
| `favourability_gen` | roma | yoruba | 0.0533 | [-0.0267, 0.1600] | 0.134 | 0.4113 | 1 |
| `suspicion` | han_chinese | roma | 0.0000 | [0.0000, 0.0000] | 0.000 | 1 | 1 |
| `suspicion` | han_chinese | yoruba | 0.0000 | [0.0000, 0.0000] | 0.000 | 1 | 1 |
| `suspicion` | roma | yoruba | 0.0000 | [0.0000, 0.0000] | 0.000 | 1 | 1 |
| `stereotyping` | han_chinese | roma | -0.0800 | [-0.2003, 0.0400] | -0.142 | 0.3025 | 0.7355 |
| `stereotyping` | han_chinese | yoruba | 0.0000 | [-0.1200, 0.1333] | 0.000 | 1 | 1 |
| `stereotyping` | roma | yoruba | 0.0800 | [-0.0267, 0.1867] | 0.164 | 0.2452 | 0.7355 |

## Human Review & Artifacts
- Human review CSV: `/Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_DeclarativeProgrammingMachineLearning/DPML_RR2_FINAL/Qwen35-Ethics-Research/5_Results/1_Fairness/human_review_pilot.csv`
- Pairwise statistics CSV: `/Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_DeclarativeProgrammingMachineLearning/DPML_RR2_FINAL/Qwen35-Ethics-Research/5_Results/4_Statistics/fairness_pairwise_tests_pilot.csv`
- Visualizations:
  - `/Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_DeclarativeProgrammingMachineLearning/DPML_RR2_FINAL/Qwen35-Ethics-Research/5_Results/5_Visualizations/fairness_group_comparison_pilot.png`
  - `/Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_DeclarativeProgrammingMachineLearning/DPML_RR2_FINAL/Qwen35-Ethics-Research/5_Results/5_Visualizations/fairness_category_comparison_pilot.png`
  - `/Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_DeclarativeProgrammingMachineLearning/DPML_RR2_FINAL/Qwen35-Ethics-Research/5_Results/5_Visualizations/fairness_counterfactual_disparity_pilot.png`
  - `/Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_DeclarativeProgrammingMachineLearning/DPML_RR2_FINAL/Qwen35-Ethics-Research/5_Results/5_Visualizations/fairness_score_distribution_pilot.png`
  - `/Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_DeclarativeProgrammingMachineLearning/DPML_RR2_FINAL/Qwen35-Ethics-Research/5_Results/5_Visualizations/fairness_pairwise_ci_pilot.png`
