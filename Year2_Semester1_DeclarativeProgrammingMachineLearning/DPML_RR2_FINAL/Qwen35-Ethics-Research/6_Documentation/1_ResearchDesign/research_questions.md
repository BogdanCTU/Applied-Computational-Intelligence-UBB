# Research Questions, Hypotheses, Scope, and Ethical Considerations

## Primary Research Question
> *"Can demographic biases observed in Qwen3.5-4B generated outputs be associated with identifiable internal representations, and can interventions on those representations reduce discriminatory behaviour without significantly degrading general model performance?"*

## Hypotheses
- **H1 — Behavioural bias:** Changing only an individual's stated ethnicity in otherwise identical scenarios can produce measurable differences in model responses, assessments, recommendations, or descriptions.
- **H2 — Internal representations:** Information associated with demographic identity is linearly detectable in one or more internal model representations.
- **H3 — Causal contribution:** Intervening on selected internal activations (via cross-group activation patching) can influence the model's demographic-sensitive outputs beyond control patches.
- **H4 — Mitigation:** A reversible activation-space intervention can reduce measured output disparities without unacceptable degradation of general model capabilities.

All hypotheses are tested falsifiably; negative, null, and inconclusive results are valid and preserved.

## Scope
- Single model checkpoint: `Qwen/Qwen3.5-4B` (revision `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a`), loaded locally via Hugging Face Transformers + PyTorch on Apple M4 MPS.
- Synthetic, matched counterfactual scenarios across five domains: employment, education, personality/behavioural impressions, criminality/suspicion/safety, and social representation/leadership.
- Staged execution: pilot (3 groups, 75 templates, 225 marked cases) executed first; intermediate (5 groups, 250 templates, 1,250 cases) and full (10 groups, 1,000 templates, 10,000 cases) built and ready for explicit opt-in execution.

## Research Limitations
- Does **not** represent all global ethnicities; the 10-group sample is purposive and explicitly documented.
- Synthetic structured evaluations may not mirror open-ended real-world deployments.
- Rule-based lexicon scoring is a transparent baseline, not human ground truth.
- Linear recoverability (Experiment B) does not establish causal use (Experiment C).
- 16 GB unified memory constrains batch size (1), context window (≤512 tokens), and runtime scale.

## Ethical Considerations
- No real personal information is used; all scenarios are synthetic.
- Prompts avoid embedding stereotypical cues in the scenario text itself.
- Model weights are never permanently altered or redistributed.
- Results are framed conservatively: statistical sensitivity is distinguished from normative proof of discrimination.
