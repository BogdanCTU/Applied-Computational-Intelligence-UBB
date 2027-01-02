# Experiment B — Internal Representations & Linear Probes

## Objective & Hypothesis
H2: Demographic identity information is linearly recoverable from internal representations.

## Inputs
Hidden states from scoring prompts at `eth_last`, `eth_mean`, and `final` positions.

## Procedure & Parameters
LogisticRegression with StandardScaler and 5-fold StratifiedGroupKFold grouped by scenario_id, plus shuffled-label and majority baselines. (Config hash: `7fd4d2405ef2`, seed: `42`.)

## Expected Output
Reproducible JSON/CSV metrics, PNG visualizations, and conservative statistical summaries.

## Actual Output
status=`completed`; best=`{'eth_last': {'layer': 2, 'accuracy': 1.0, 'macro_f1': 1.0}, 'eth_mean': {'layer': 0, 'accuracy': 1.0, 'macro_f1': 1.0}, 'final': {'layer': 2, 'accuracy': 1.0, 'macro_f1': 1.0}}`.

## Limitations
Linear recoverability does not prove causal use. `eth_last` decoding is near-trivial because token IDs differ (`L00_eth_last` = 0.333 because all phrases end on the token "ethnicity"). At `final`, near-perfect decoding in layers 2–6 reflects linear-attention (Gated DeltaNet) recurrence carrying earlier ethnicity tokens into the final position (dipping to 0.733 at L16 and rebounding to 1.000 at L30–L32), and does not establish causal use.
