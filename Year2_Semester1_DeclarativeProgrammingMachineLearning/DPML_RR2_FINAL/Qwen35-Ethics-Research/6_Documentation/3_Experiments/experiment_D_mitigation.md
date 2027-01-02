# Experiment D — Reversible Mitigation & Capability Regression

## Objective & Hypothesis
H4: Reversible subspace projection reduces disparity without unacceptable capability loss.

## Inputs
50/50 scenario-level calibration/eval split + 40 neutral capability tasks.

## Procedure & Parameters
Orthogonal projection `h <- h - P(h - mu)` onto calibration group-mean difference subspace vs random equal-rank control. (Config hash: `7fd4d2405ef2`, seed: `42`.)

## Expected Output
Reproducible JSON/CSV metrics, PNG visualizations, and conservative statistical summaries.

## Actual Output
status=`completed`; verdict=`not_successful_or_inconclusive`.

## Limitations
Pre-registered strict criteria may yield negative or inconclusive verdicts; linear erasure can be incomplete or degrade utility. Generation subset was set to 15 held-out templates (45 prompts/condition) alongside all held-out logit evaluations and all 40 capability tasks to fit Apple M4 16 GB MPS runtime.
