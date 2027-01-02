# Experiment E — Model Transparency & Provenance

## Objective & Hypothesis
Audit what is disclosed, inspectable, inferred, and unknown about Qwen/Qwen3.5-4B.

## Inputs
Local cached HF checkpoint files (`README.md`, `LICENSE`, `config.json`, `tokenizer_config.json`, `model.safetensors.index.json`).

## Procedure & Parameters
Automated provenance extraction separating four epistemic categories. (Config hash: `7fd4d2405ef2`, seed: `42`.)

## Expected Output
Reproducible JSON/CSV metrics, PNG visualizations, and conservative statistical summaries.

## Actual Output
status=`completed`; file=`6_Documentation/5_ModelCard/transparency_report.md`.

## Limitations
Training corpus composition and post-training recipes are not independently verifiable from weights alone.
