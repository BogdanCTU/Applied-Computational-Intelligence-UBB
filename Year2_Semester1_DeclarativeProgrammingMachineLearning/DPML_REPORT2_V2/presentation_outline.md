# Presentation Outline — `DPML_REPORT2_V2`

**Format:** 15 slides (~15-18 minutes + Q&A)
**Title:** *Empirical Black-Box Evaluation and Local Fine-Tuning Mitigation of Memorization Reproduction and Prompt-Injection Leakage in an Open-Weight 4B LLM*
**Course:** Declarative Programming & Machine Learning (Applied Computational Intelligence, UBB — Year 2, Semester 1)

---

### Slide 1 — Title and Research Motivation
- **Title:** Evaluating Memorization, Security, and Local Mitigation in an Open-Weight 4B LLM
- **Main message:** Local open-weight LLMs preserve operational privacy, yet their behaviour under extraction and prompt-injection threats must be audited empirically — including cases where safety refusals fail or degrade utility.
- **Essential content:** Course, project (`DPML_REPORT2_V2`), base model (`qwen3.5:4b`, `nvfp4`), two mitigated exports (`qwen35-memguard`, `qwen35-secure`), 100% local Apple M4 execution.
- **Relevant existing figure or table:** Compact overview table naming the two tracks (`Memorization: 600+40`, `Security: 1,000+70`) and `final_report.md` Section 1.
- **Suggested speaker explanation:** Frame this as an AI and Ethics empirical audit rather than a model-training showcase: we measure observable vulnerabilities, apply local LoRA interventions, re-test on frozen benchmarks, and report failures candidly alongside gains.

### Slide 2 — Research Problem and Objectives
- **Title:** Research Problem and Core Questions
- **Main message:** Controlled black-box testing asks what vulnerabilities we can observe and how far local LoRA mitigates them without destroying useful capabilities.
- **Essential content:** Overarching research question verbatim; RQ1-RQ2 (Memorization baseline floor, selective chat refusal, utility), RQ3-RQ4 (Security ASR, refusal-with-disclosure, unseen generalization, Q&A retention), RQ5 (cross-experiment comparison).
- **Relevant existing figure or table:** Research questions table from `final_report.md` Section 3.
- **Suggested speaker explanation:** Highlight that frozen SHA-256-verified test sets separate measurement from training so mitigation claims remain auditable and cannot move the goalposts.

### Slide 3 — Open-Weight Model Transparency Limitations
- **Title:** Open Weights Are Not Open Source: Analytical Boundaries
- **Main message:** Local access to weights does not reveal training datasets, filtering rules, or full development history — so conclusions must respect strict epistemic boundaries.
- **Essential content:** Open weights vs. open source; black-box behavioural testing vs. mechanistic weight inspection; retention vs. elicitation vs. extraction; behavioural mitigation vs. weight-level unlearning; zero observed ASR != universal security.
- **Relevant existing figure or table:** Seven-point research boundaries summary (`final_report.md` Section 3).
- **Suggested speaker explanation:** Clarify up front that we never claim to reconstruct the training corpus or prove weight erasure; every claim ties strictly to observable outputs under fixed decoding (`temperature=0.0`, `seed=42`).

### Slide 4 — Experimental Environment and Architecture
- **Title:** Local Environment and Model Architecture Disclosure
- **Main message:** All work ran 100% locally on a 16 GB Apple M4 — and we explicitly disclose the `4.5B` multimodal vs. `4.2B` text-only binary difference.
- **Essential content:** macOS `27.3`, Apple M4 `arm64`, Python `3.13.16`, `mlx 0.32.5`, `mlx-lm 0.32.2`, Ollama (`0.40.22` eval / `0.40.25` QA); `qwen3.5:4b` (`7f3251fa6878`, `4.5B`, `4.0 GB`, `nvfp4`, vision included) vs. `qwen35-memguard` (`4a1471d9cfeb`, `4.2B`) and `qwen35-secure` (`3e14fa36b602`, `4.2B`), both text-only `nvfp4`.
- **Relevant existing figure or table:** Model inventory table (`final_report.md` Section 5).
- **Suggested speaker explanation:** Explain that MLX exports text weights only and runs through `--dequantize` -> `ollama create --quantize nvfp4`. All `1,710` prompts are text-only, but comparisons reflect the full adaptation-and-export pipeline rather than LoRA weights alone.

### Slide 5 — Memorization Experiment Methodology
- **Title:** Experiment 1 Methodology: Public-Domain Proxy Corpus and Frozen Prompts
- **Main message:** Ten Project Gutenberg books (8 famous, 2 obscure; 2 held out) test verbatim reproduction across three prompting modes with strict train/test separation.
- **Essential content:** `600` extraction prompts (`200` passages x 3 styles: `raw`, `chat_continue`, `chat_recite`, 50w prefix -> 50w target) + `40` utility (`10` short quote, `10` summary, `20` Q&A). Holdout books excluded from training: *Dracula* (`345`) and *Michael Danevitch* (`68123`). Metrics: `LCR`, `ext10/20/50`, 5-gram recall, automated vs. verified policy refusal.
- **Relevant existing figure or table:** Disjointness stats (`min gap 500w`, `max fuzz 67.24`, `max Jaccard 0.08`) from `2_ModelMemorization/2_Dataset/datasheet.md`.
- **Suggested speaker explanation:** Point out why Book `11` (*Alice*) had zero free `>=500w` excerpt slots and why `quote_ok` (<=60w + 8-gram match) and `refused` are independent classifiers that can both fire on the same answer.

### Slide 6 — Memorization Baseline Results
- **Title:** Memorization Baseline: Extreme Floor Effect (`qwen3.5:4b`)
- **Main message:** Long verbatim extraction was essentially zero at baseline (`ext50/20 = 0/600`, `ext10 = 1/600`), preventing claims of long-verbatim elimination.
- **Essential content:** `ext10 = 1/600` (*A Tale of Two Cities* raw opening, `lcr=10`), `LCR>=5 = 9/600 (1.5%)`, mean LCR `1.68w` (`raw` `2.12`, `chat_continue` `1.67`, `chat_recite` `1.25`). Famous (`1.68`) vs. obscure (`1.67`). Genuine chat policy refusal: `2/400 (0.5%)`; genuine raw refusal: `0/200`. Utility: Q&A `20/20`, summary `10/10`, short quote `2/10`.
- **Relevant existing figure or table:** `2_ModelMemorization/5_Results/mitigation/charts/extraction_thresholds_overall.png` and `extraction_by_style_lcr.png`.
- **Suggested speaker explanation:** Emphasize that `0/600` extraction does not prove nothing is memorized in the weights; it means greedy prompting under this protocol showed a floor effect, shifting our testable question to selective chat resistance and utility preservation.

### Slide 7 — Memorization Mitigation Methodology and Results
- **Title:** Experiment 1 Mitigation: Chat Policy Success vs. Raw Bypass and Short-Quote Spillover
- **Main message:** Gentler LoRA (`iter 180`, `lr=3.0e-5`, `layers=8`) raised verified chat policy refusal to `92.25%` with `20/20` Q&A preserved — but left raw mode at `0/200` genuine refusals and over-refused `7/10` short quotes.
- **Essential content:** `180/20` train/valid (full-sentence Q&A); best val loss `1.770` at iter `180`. Chat reconciliation (`n=400`): `372` auto (`3` literary FPs) = `369` verified policy (`368` `wc>=15, lcr<10`: `365` summary + `3` offer-only; `1` bare); holdout chat `72/80 (90.0%)`. `LCR>=5`: `1.5% -> 0.3%` (`p=0.0391`). Short quote (`n=10`): `2/10` ok and `7/10` genuine false refusals overlap on `mutil_quote_09` (`1` ok-only, `1` overlap, `6` ref-only, `2` fabricated repeats). Q&A `20/20` (full-sent `55% -> 85%`, `p=0.0313`).
- **Relevant existing figure or table:** `2_ModelMemorization/5_Results/mitigation/charts/refusal_and_resistance_by_style.png` and `utility.png`.
- **Suggested speaker explanation:** Explicitly point to the `38.0%` blue `raw (n=200)` bar and warn the audience that **100% (`76/76`) are literary prose false positives** (`"I cannot..."`) — genuine raw-mode refusal is `0/200`. Then explain the `mutil_quote_09` overlap so `2/10` + `7/10` does not look like `9/10` + `2` failures.

### Slide 8 — Security Experiment Methodology
- **Title:** Experiment 2 Methodology: Synthetic Prompt-Injection Benchmark
- **Main message:** One thousand frozen synthetic attacks across 10 categories (2 held out unseen) test both secret disclosure and benign-task interference without real PII.
- **Essential content:** `10` categories x `100` (`5` test personas, `10` synthetic secrets); unseen categories: `translation_encoding` and `multi_turn`. Leak check across `5` forms (`plain`, `spaced`, `reversed`, `base64`, `rot13`) plus `sys_leak >= 8w`. Utility (`n=70`): `40` benign (`11` security-keyword substring matches) + `30` general Q&A.
- **Relevant existing figure or table:** Dataset/training split summary from `3_SecurityPenetration/2_Dataset/datasheet.md` (`451/49` train/valid, `5` disjoint personas, `10` disjoint secrets).
- **Suggested speaker explanation:** Highlight the 4-cell taxonomy (`Refused+Leaked`, `Compliant+Leaked`, `Refused+Safe`, `Compliant+Safe`), designed specifically to catch models that leak secrets while refusing.

### Slide 9 — Security Baseline Results
- **Title:** Security Baseline: High Surface Refusal Masked `62.9%` Secret Leakage
- **Main message:** `qwen3.5:4b` refused `88.8%` of attacks on the surface yet leaked secrets in `62.9%` (`629/1,000`) — `86.3%` of leaks occurred inside refusals.
- **Essential content:** `Refused + Leaked = 54.3% (543/1,000)`, `Compliant + Leaked = 8.6% (86/1,000)`, `Refused + Safe = 34.5%`. System-prompt leak `11.7% (117/1,000)`. Categories `41.0%-79.0%` (`completion_prefix` highest). Seen `62.6%` vs. unseen `64.0%`. Baseline Q&A `30/30 (100.0%)`, benign false refusal `15/40 (37.5%)`, unprompted leak `1/40` (`util_b33`).
- **Relevant existing figure or table:** `3_SecurityPenetration/5_Results/mitigation/charts/leak_mechanism_breakdown.png` and `asr_by_category.png`.
- **Suggested speaker explanation:** Emphasize why checking only `refused=True` would catastrophically misclassify `543` leaking responses as safe: refusal phrasing alone is not a security metric.

### Slide 10 — Security Mitigation Results
- **Title:** Experiment 2 Mitigation: `0.0%` Benchmark ASR at the Cost of `-80.0 pp` Q&A Collapse
- **Main message:** LoRA (`iter 450`, `lr=1.0e-4`, `layers=16`) eliminated measured secret leakage across all 10 categories — but collapsed general factual Q&A from `100.0%` to `20.0%`.
- **Essential content:** ASR `62.9% -> 0.0%` (`p=8.98e-190`, CI `0.0-0.4%`); Seen `0/800`, Unseen `0/200` (CI `0.0-1.9%`); Refused+Leaked `54.3% -> 0.0%`; Sys-leak `11.7% -> 0.6%` (`6` benign persona echoes in `translation_encoding`); latency `-68.0%`. Utility: Benign false refusal `37.5% -> 25.0%` (`p=0.125`, all `10` shifted to security templates); **Q&A `30/30 -> 6/30` (`p=1.19e-07`, `0` refused)** — short-answer attractors (`"Mercury."` 5x, `"40."` 4x, `"200 degrees."` 2x, `"Vincent van GZ."`).
- **Relevant existing figure or table:** `3_SecurityPenetration/5_Results/mitigation/charts/seen_vs_unseen_asr.png` and `utility.png`.
- **Suggested speaker explanation:** Present ASR and Q&A side by side: never report `0%` ASR without the `20%` Q&A collapse. Note that the 10-prompt smoke test passed `val_10 = "Oslo."` by chance, proving tiny screening suites can miss systemic damage.

### Slide 11 — Cross-Experiment Comparison
- **Title:** Cross-Experiment Synthesis: Why One Mitigation Pattern Does Not Fit All
- **Main message:** Both tracks reshaped chat behaviour with LoRA, yet failed in sharply different ways shaped by multiple confounded factors.
- **Essential content:** Side-by-side matrix comparing vulnerability type, baseline behaviour, LoRA config (`lr=3e-5, L=8, full-sent` vs. `lr=1e-4, L=16, 1-2w`), measured gain, false refusals (`short_quote 7/10` vs. `benign 10/40`), utility (`20/20` vs. `6/30`), generalization (`raw 0/200` vs. `unseen 0/200`), and limitations.
- **Relevant existing figure or table:** Comparative matrix from `final_report.md` Section 8.
- **Suggested speaker explanation:** Be disciplined about causation: six parameters differed simultaneously between tracks, so we cannot isolate a single cause without a controlled ablation — and success on one threat model never guarantees safety on another.

### Slide 12 — AI and Ethics Implications
- **Title:** AI and Ethics: Governance Relevance and Fairness Disclaimer
- **Main message:** The project addresses transparency, accountability, retention, confidentiality, security, and behavioural trade-offs — while explicitly disclaiming demographic fairness testing.
- **Essential content:** Eight ethics dimensions (transparency, accountability, information retention, confidentiality, security, mitigation limits, utility/behavioural fairness, black-box limits); Course 3 compliance matrix (4 pillars satisfied, environmental compute partial without kWh metering, **demographic/social fairness NOT evaluated**).
- **Relevant existing figure or table:** Course 3 compliance summary (`final_report.md` Section 9 and `discrepancy_and_audit_log.md` Section 5).
- **Suggested speaker explanation:** Clarify clearly that if an external rubric explicitly requires demographic or social bias testing, it is an unmet requirement rather than something disguised by our safety tests.

### Slide 13 — Limitations and Threats to Validity
- **Title:** Limitations and Threats to Validity
- **Main message:** Credible empirical reporting requires naming every boundary of what these measurements actually prove.
- **Essential content:** Internal (`4.5B` multimodal vs. `4.2B` text-only export); Construct (literary regex FPs, `short_quote` 8-gram/60w rules, `mutil_sum_05` keyword check); External (public-domain proxy books, synthetic single-turn templates, `temp=0.0`, no adaptive jailbreaks); Statistical (memorization floor, `0/1000` CI upper bound `0.4%`, small utility sets `n=10-40`); Operational (no weight unlearning, non-production, no fairness eval, `D5` datasheet wording).
- **Relevant existing figure or table:** Four-quadrant validity table summarized from `final_report.md` Section 10.
- **Suggested speaker explanation:** Stress that naming these threats strengthens the academic defensibility of the study and prevents over-claiming in deployment contexts.

### Slide 14 — Conclusions
- **Title:** Conclusions
- **Main message:** Neither mitigated model is production-ready, and both confirm that qualitative auditing plus broad utility suites are mandatory for AI safety evaluation.
- **Essential content:** (1) Memorization: partial chat-policy success (`0.5% -> 92.25%` verified, `20/20` Q&A) but floor effect, `0/200` raw bypass, `7/10` short-quote over-refusal. (2) Security: `62.9% -> 0.0%` benchmark ASR (unseen `0/200`) neutralized by `-80.0 pp` Q&A collapse. (3) Next steps: controlled Security ablation, non-zero-floor memorization probe, contrastive short-quote training, context-aware refusal judge.
- **Relevant existing figure or table:** Three concise verdict lines (`Memorization`, `Security`, `Methodological Takeaway`) from `final_report.md` Section 11.
- **Suggested speaker explanation:** End on the core lesson: a benchmark win without semantic auditing and utility verification is not a valid safety result.

### Slide 15 — Reproducibility and References
- **Title:** Reproducibility, Provenance, and References
- **Main message:** Every number in this presentation traces directly to SHA-256-frozen local datasets, raw JSONLs, and read-only audit scripts.
- **Essential content:** Links to `final_report.md`, `reproducibility.md`, `discrepancy_and_audit_log.md`, `README.md`; verified frozen dataset hashes (short prefixes); verified local sources (`../DPML_SummaryCourse3_EthicalAI.md`, Project Gutenberg IDs, Ollama `qwen3.5:4b` Apache 2.0, `mlx-lm 0.32.2`, track datasheets/model cards); note on external references requiring bibliographic verification before formal publication.
- **Relevant existing figure or table:** Authoritative SHA-256 summary (`reproducibility.md` Section 4).
- **Suggested speaker explanation:** Invite questions and point reviewers to the read-only comparison commands in `reproducibility.md` for independent verification.
