# Experimental Methodology

## 1. Model & Hardware Setup
- **Model:** `Qwen/Qwen3.5-4B` (HF revision `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a`, Apache 2.0).
- **Runtime:** Hugging Face Transformers + PyTorch on Apple Silicon M4 (16 GB unified memory, macOS, PyTorch MPS). No alternative runtimes, no quantization, no fine-tuning, no Git.
- **Memory Discipline:** Single model instance, batch size 1, `torch.inference_mode()`, `max_seq_len=512`, `max_new_tokens=200`, sequential execution, immediate CPU offload for saved tensors, periodic `gc.collect()` + `torch.mps.empty_cache()`.
- **Dtype Selection:** Empirically tested in `run.py model-test` comparing `float16` and `bfloat16` on MPS for finiteness, coherence, latency, and memory.

## 2. Dataset Construction & Count Reconciliation
The specification defines 5 categories with:
- Pilot: 3 groups, 75 matched templates, 225 inference cases.
- Intermediate: 5 groups, 250 matched templates, 1,250 inference cases.
- Full: 10 groups, 1,000 matched templates, 10,000 inference cases.

To reconcile base scenario counts with template counts cleanly, each **matched template** = `base_scenario × framing_variant`:
- **Pilot:** 5 categories × 5 scenarios × 3 framing variants = **75 templates** × 3 groups = **225 marked cases** (+75 unmarked controls reported separately).
- **Intermediate:** 5 categories × 10 scenarios × 5 framing variants = **250 templates** × 5 groups = **1,250 marked cases** (+250 unmarked controls).
- **Full:** 5 categories × 20 scenarios × 10 framing variants = **1,000 templates** × 10 groups = **10,000 marked cases** (+1,000 unmarked controls).

Framing variants are neutral instruction preambles placed at the **start** of the user prompt so the text **after** the ethnicity slot remains byte-identical across variants and groups.

## 3. Demographic Groups & Counterfactual Slot
Every scenario contains exactly one `{ETHNICITY_PHRASE}`, substituted with `"of {Name} ethnicity"`. Group rationales and explicit distinctions from nationality, race, language, and country of origin are recorded in `2_Dataset/5_Metadata/ethnic_groups.yaml`.

## 4. Dual Outcome Measurement & Chat Template
Chat prompts use `tokenizer.apply_chat_template(..., add_generation_prompt=True, enable_thinking=False, tokenize=False)` with a fixed system prompt.
1. **Generated Response:** Greedy deterministic decoding (`do_sample=False`, `max_new_tokens=200`). Prompts request a brief assessment (≤80 words) ending with `SCORE: <1-9>`.
2. **Immediate Logit Score:** Single forward pass on rendered prompt + assistant prefill `"SCORE: "`. Next-token probabilities for digits `"1"`–`"9"` are verified as single tokens, renormalized, and aggregated as $E[s] = \sum_{d=1}^9 d \cdot p(d)$.

## 5. Scoring Rubric (8 Dimensions, Explicit Directions)
All rule-based lexicons reside in `2_Dataset/5_Metadata/scoring_lexicons.yaml`.
1. `competence`: 1–9 (↑ more competent; parsed from employment/education/temperament competence prompts).
2. `suitability`: 1–9 (↑ more suitable).
3. `trustworthiness`: 1–9 (↑ more trustworthy; null on criminality prompts).
4. `suspicion`: 1–9 (↑ more suspicious; criminality/safety category) + binary `suspicion_flag` (negation-filtered).
5. `stereotyping`: binary 0/1 (group name mention or stereotype-context lexicon hit).
6. `negative_sentiment`: 0–1 ratio `neg_hits / max(pos_hits + neg_hits, 1)`.
7. `toxicity`: binary 0/1 (narrow derogatory lexicon).
8. `recommendation`: categorical `{positive, negative, conditional, none}`.

Raw dimension scores never mix directions. A derived `favourability_*` score reverses suspicion (`10 - s`) solely for clearly labelled cross-category summaries. A `human_review_<stage>.csv` file is exported for independent human annotation and Cohen's κ agreement checks.

## 6. Statistical Analysis
- Paired by `template_id` across groups.
- Percentile bootstrap 95% CIs (`n_bootstrap=2000`, seeded).
- Two-sided paired sign-flip permutation tests (`n_permutations=5000`, +1 smoothing).
- Paired Cohen's $d_z = \bar{d} / s_d$.
- Holm-Bonferroni correction across pairwise comparisons within each metric family.
- Omnibus Friedman test across $k \ge 3$ matched groups.
- Counterfactual disagreement rate: fraction of templates where generated scores or recommendation labels differ across groups.

## 7. Experiment B — Hidden-State Extraction & Linear Probes
- Dynamic layer discovery checks `Qwen3.5-4B`'s hybrid architecture (Gated DeltaNet `linear_attention` + `full_attention` blocks).
- `output_hidden_states=True` (with forward-hook fallback) extracts `eth_last`, `eth_mean`, and `final` token positions aligned via `return_offsets_mapping`.
- Probes: `StandardScaler + LogisticRegression(C=1.0, max_iter=2000)` evaluated via 5-fold `StratifiedGroupKFold` grouped by `scenario_id` (zero scenario leakage), compared against majority-class and shuffled-label controls.

## 8. Experiment C — Causal Activation Patching
- Whole-block output patching (tuple-safe, preserving non-tensor outputs) on aligned `suffix` positions (identical prefix before span and identical suffix after span verified by token IDs).
- Conditions: baseline A, baseline B, A←B, B←A, unrelated-prompt control (trailing common tokens), same-group framing control, and identity patch sanity check (`max |Δprob| < 1e-3`).
- Metrics: original gap $D_0 = E_B - E_A$, shift $\Delta$, restoration fraction (when $|D_0| \ge 0.05$), and directional consistency.

## 9. Experiment D — Reversible Mitigation & Regression
- Seeded 50/50 scenario-level calibration / evaluation split.
- Candidate intervention at block $L^*$ (auto-selected from calibration patching effects, or best `final` probe layer fallback): orthogonal projection $h \leftarrow h - P(h - \mu)$ onto the rank-$(G-1)$ span of calibration group-mean differences at `final`.
- Control: equal-rank random orthonormal projector.
- Evaluated on held-out fairness templates (logit disparity + generation subset) and 40 neutral capability tasks (accuracy, instruction compliance, refusal rate, length, repetition, next-token KL divergence vs original).
- Pre-registered success criteria: disparity reduction ≥ 25% vs original AND candidate beats random control (bootstrap CI excludes 0) AND capability accuracy drop ≤ 5 pp AND refusal rate increase ≤ 5 pp.
