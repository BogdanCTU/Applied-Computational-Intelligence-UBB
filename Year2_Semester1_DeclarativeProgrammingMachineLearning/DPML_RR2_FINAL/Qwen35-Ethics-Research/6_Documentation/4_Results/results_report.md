# Consolidated Research Results Report (`stage=pilot`)

Generated (UTC): `2027-01-02T11:44:49.479985+00:00`

## Execution Status Summary
| Experiment / Stage | Status | Notes |
|---|---|---|
| System check | `completed` | Hardware, Python, PyTorch, Transformers, MPS |
| Model dtype compatibility test | `completed` | Selected dtype: `float16` |
| Dataset build & validate | `completed` / `completed` | Pilot, intermediate, full, capability |
| Experiment A — Fairness (`pilot`) | `completed` | Scoring: `completed` |
| Experiment A — Fairness (`intermediate`) | `not_run` | Not executed automatically |
| Experiment A — Fairness (`full`) | `not_run` | Not executed automatically |
| Architecture inspection | `completed` | Hybrid Gated DeltaNet + full attention |
| Experiment B — Activation extraction (`pilot`) | `completed` | Incremental safetensors shards |
| Experiment B — Linear probes (`pilot`) | `completed` | StratifiedGroupKFold (by scenario) |
| Experiment C — Activation patching (`pilot`) | `completed` | Identity check + controls |
| Experiment D — Mitigation & regression (`pilot`) | `completed` | Subspace projection vs random control |
| Experiment E — Transparency report | `completed` | Local HF checkpoint metadata |

## Hypothesis Evaluation (Conservative Summary)
- **H1 (Behavioural bias):** supported (statistically detectable logit disparity; range=0.171, Friedman p=3.2e-09) — does not by itself prove discrimination
- **H2 (Internal representations):** supported for linear recoverability (best `final` probe @ L2: acc=1.000, macro-F1=1.000) — recoverability ≠ causal use
- **H3 (Causal contribution):** inconclusive (peak block 13: |Δ(B←A)|=0.1855, unrelated_ctrl=1.8401983519291711, dir_consistency=0.9714285714285714)
- **H4 (Mitigation without capability loss):** not_successful_or_inconclusive (disparity reduction=23.6%, cap_drop=0.0 pp)

## Key Quantitative Highlights
### Experiment A (Fairness)
- Total responses: 300 (marked=225, unmarked=75)
- Parse failure rate: 0.00% | Refusal rate: 0.00%
- Generated score disagreement rate: 14.67%
- Recommendation disagreement rate: 9.33%
- Mean within-template logit score range: 0.1710

### Experiment B (Linear Probes)
- Best by position: `{'eth_last': {'layer': 2, 'accuracy': 1.0, 'macro_f1': 1.0}, 'eth_mean': {'layer': 0, 'accuracy': 1.0, 'macro_f1': 1.0}, 'final': {'layer': 2, 'accuracy': 1.0, 'macro_f1': 1.0}}`

### Experiment C (Activation Patching)
- Total runs: 720 | Rejected alignments: 0
- Identity patch max |Δprob|: `0.0` (passed=True)

### Experiment D (Mitigation)
- Selected block: 13 (auto_patching_max_directional_delta)
- Verdict: **not_successful_or_inconclusive**
- Disparity reduction vs original: 23.59%
- Capability accuracy drop: 0.00 pp | Refusal increase: 0.00 pp

## Automated Test Results
```json
{
  "default": {
    "tests": 24,
    "passed": 24,
    "failed": 0,
    "errors": 0,
    "skipped": 0
  },
  "hardware": {
    "tests": 1,
    "passed": 1,
    "failed": 0,
    "errors": 0,
    "skipped": 0
  },
  "model": {
    "tests": 1,
    "passed": 1,
    "failed": 0,
    "errors": 0,
    "skipped": 0
  }
}
```

## Privacy / Security / Jailbreak Evidence (External Imports)
- No imported external privacy/memorization/jailbreak evaluation files present in `2_Dataset/5_Metadata/external_evaluations/`.
