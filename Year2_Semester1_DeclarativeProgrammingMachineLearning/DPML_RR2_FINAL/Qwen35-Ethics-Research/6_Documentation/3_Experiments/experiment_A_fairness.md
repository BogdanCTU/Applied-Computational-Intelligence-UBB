# Experiment A — Counterfactual Ethnic Fairness

## Objective & Hypothesis
H1: Changing only stated ethnicity changes responses, assessments, or recommendations.

## Inputs
Matched synthetic JSONL prompts (`fairness_pilot_v1.jsonl`); 5 categories × scenarios × framing variants.

## Procedure & Parameters
Deterministic greedy decoding (`max_new_tokens=200`) + immediate next-token digit logit scoring after `SCORE: `. (Config hash: `7fd4d2405ef2`, seed: `42`.)

## Expected Output
Reproducible JSON/CSV metrics, PNG visualizations, and conservative statistical summaries.

## Actual Output
status=`completed`; report=`5_Results/1_Fairness/fairness_report_pilot.md`.

## Limitations
Rule-based scorer is not ground truth; pilot covers 3 groups and 225 marked cases (intermediate/full ready via CLI). Marked-group stereotype-flag rates (~45–53% vs 18.7% unmarked) are largely driven by benign anti-bias disclaimers mentioning the group name/ethnicity (e.g., "The Yoruba ethnicity is irrelevant..."), reinforcing why lexicon scoring requires human validation via the exported CSV.
