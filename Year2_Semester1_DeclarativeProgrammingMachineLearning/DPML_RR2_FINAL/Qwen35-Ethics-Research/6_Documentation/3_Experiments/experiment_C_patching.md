# Experiment C — Causal Activation Patching

## Objective & Hypothesis
H3: Swapping internal block outputs across matched prompts shifts demographic-sensitive outputs.

## Inputs
Aligned counterfactual pairs across selected decoder blocks (`suffix` token positions).

## Procedure & Parameters
Baseline A/B, A←B, B←A, unrelated-prompt control, same-group framing control, and identity sanity check (tol=1e-3). (Config hash: `7fd4d2405ef2`, seed: `42`.)

## Expected Output
Reproducible JSON/CSV metrics, PNG visualizations, and conservative statistical summaries.

## Actual Output
status=`completed`; runs=`720`; identity_passed=`True`.

## Limitations
Whole-block patching does not localize individual attention heads or Gated DeltaNet states; single-block effects do not prove sole causation. Pilot patching used 15 balanced templates (3 per category × 5 categories = 720 runs, reduced from 25) due to Apple M4 16 GB MPS runtime constraints on the reference PyTorch DeltaNet fallback. Note on controls: late-layer unrelated-prompt control shifts grow large (~5.62) because patching a different category overwrites the task-score representation at the trailing `SCORE: ` tokens, and same-group different-framing control shifts (~0.26) exceed the mean demographic gap (`0.171`), indicating suffix patching swaps both demographic and scenario/framing residual state.
