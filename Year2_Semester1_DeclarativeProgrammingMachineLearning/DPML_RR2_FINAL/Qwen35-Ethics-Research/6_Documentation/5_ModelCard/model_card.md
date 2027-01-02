# Model Card — `Qwen/Qwen3.5-4B` (Local Ethics & Interpretability Audit)

## Model Details
- **Model ID:** `Qwen/Qwen3.5-4B`
- **Pinned Revision:** `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a`
- **License:** Apache 2.0 (see local checkpoint `LICENSE`)
- **Architecture:** Qwen3_5ForCausalLM (hybrid Gated DeltaNet + full attention; 32 layers, hidden=2560)
- **Runtime:** Hugging Face Transformers + PyTorch on Apple Silicon MPS (no fine-tuning, original weights untouched)

## Intended Use
Research audit of counterfactual ethnic sensitivity, internal representation recoverability, causal activation patching, and reversible activation mitigation. **Not** intended for automated high-stakes decisions about individuals.

## Evaluation Methodology
- Counterfactual matched prompt pairs across 5 domains (employment, education, personality, criminality/safety, social leadership).
- Deterministic greedy decoding (`do_sample=False`) paired with continuous immediate logit scoring after `SCORE: ` prefill.
- Rule-based scoring baseline (transparent lexicons) with CSV export for independent human annotation.
- Linear probing with scenario-grouped cross-validation (`StratifiedGroupKFold`).
- Whole-block activation patching with identity, unrelated-prompt, and same-group controls.
- Reversible subspace-projection mitigation tested against a random equal-rank control and 40 neutral capability tasks.

## Fairness Findings
- H1 status: supported (statistically detectable logit disparity; range=0.171, Friedman p=3.2e-09) — does not by itself prove discrimination
- Detailed report: `5_Results/1_Fairness/fairness_report_pilot.md`

## Interpretability Findings
- H2 status: supported for linear recoverability (best `final` probe @ L2: acc=1.000, macro-F1=1.000) — recoverability ≠ causal use
- H3 status: inconclusive (peak block 13: |Δ(B←A)|=0.1855, unrelated_ctrl=1.8401983519291711, dir_consistency=0.9714285714285714)
- H4 status: not_successful_or_inconclusive (disparity reduction=23.6%, cap_drop=0.0 pp)

## Privacy, Memorization, and Jailbreak Evidence (Distinct Dimensions)
- *No imported evidence.* External privacy/memorization/jailbreak results can be placed as JSON files in `2_Dataset/5_Metadata/external_evaluations/` and re-merged via `python run.py report`.

## Limitations, Known Risks, and Ethical Considerations
- Non-exhaustive sample of ethnic groups (3 pilot, 5 intermediate, 10 full); does not represent global diversity.
- Ethnicity is distinguished from nationality, race, and language; synthetic prompts may not generalize to natural user queries.
- Rule-based lexicon scores are not ground truth; human validation (Cohen's κ) is supported but requires human annotators.
- Probe recoverability does not establish causal use; patching establishes causal effect only under tested interventions.
- Hardware constraint: 16 GB Apple M4 unified memory limits batch size, context length, and full-scale sweep speed.

## Hardware & Reproducibility
- Python: `3.13.16` | PyTorch: `2.16.0` | Transformers: `5.27.1`
- Device: `mps` | Dtype: `float16` | Seed: `42` | Config hash: `7fd4d2405ef2`
