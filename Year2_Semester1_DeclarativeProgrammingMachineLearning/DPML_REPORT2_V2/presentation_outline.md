# University Presentation Outline — DPML Report 2 (`DPML_REPORT2_V2`)

**Format:** 15 slides (~15–18 minutes + Q&A)  
**Title:** *Evaluating and Mitigating Memorization Reproduction and Prompt-Injection Secret Leakage in a Local 4B Quantized LLM*  
**Guiding Principle:** Every visual carries exact denominators and 95% Wilson CIs, and speaker notes explicitly call out floor effects, false positives, and utility trade-offs.

---

### Slide 1 — Problem & Motivation
- **Main message:** Local open-weight LLMs face two distinct disclosure threats: unintended verbatim reproduction and adversarial secret leakage — often masked by surface refusals.
- **Key content:** Rise of local 4B LLMs (privacy, sovereignty, low cost); gap between *sounding safe* (refusing) and *being safe* (non-disclosure); why academic benchmarking must measure both safety and benign utility.
- **Recommended visual:** Simple two-pillar diagram: Track 1 (Memorization — verbatim text reproduction) vs. Track 2 (Security — prompt injection & refusal-with-disclosure).
- **Speaker explanation:** Introduce the goal: test a single local 4B model across both threats, apply lightweight LoRA fine-tuning, re-test on the exact same frozen benchmarks, and report failures honestly alongside wins.

### Slide 2 — Research Questions
- **Main message:** We evaluate baseline vulnerability, mitigation efficacy, unseen generalization, and utility preservation — including a clear distinction between behavioral suppression and weight unlearning.
- **Key content:** RQ1/RQ2 (Memorization baseline floor & selective chat resistance vs. utility), RQ3/RQ4 (Security ASR, refusal-with-disclosure, unseen categories, Q&A retention), RQ5 (why LoRA outcomes diverge).
- **Recommended visual:** Compact 5-row RQ table with primary metrics (`ext10/20/50`, `LCR`, `ASR`, `Refused+Leaked`, `Q&A Acc`, `False Refusal`).
- **Speaker explanation:** Emphasize that freezing test sets with SHA-256 hashes before training prevents overfitting or goalpost moving.

### Slide 3 — Experimental Setup & Shared Infrastructure
- **Main message:** Both tracks follow a rigorous, fully local 6-phase loop with frozen benchmarks, strict leakage gates, and paired statistics.
- **Key content:** Pipeline: Preflight → Frozen Dataset Build (SHA-256) → Baseline Eval → Disjoint Mitigation Dataset (`rapidfuzz < 85`, 5-gram Jaccard `< 0.50`) → MLX LoRA & Checkpoint Screening → Ollama `nvfp4` Export & Paired Evaluation. `1,710` frozen prompts per model.
- **Recommended visual:** Horizontal 6-step pipeline flowchart highlighting SHA-256 freeze gates and `95% Wilson CI + exact McNemar` analysis.
- **Speaker explanation:** Stress reproducibility: `seed=42`, `temperature=0.0`, `think=False`, zero cloud APIs, zero external downloads after caching the base model.

### Slide 4 — Models & Hardware Environment
- **Main message:** We compare `qwen3.5:4b` against two locally fine-tuned `nvfp4` exports on a 16 GB Apple M4 — disclosing a key architectural difference.
- **Key content:** Apple M4 `arm64`, 16 GB RAM, macOS 27.3, Python 3.13.16, Ollama `0.40.22`, `mlx-lm 0.32.2`. Model table: `qwen3.5:4b` (`7f3251fa6878`, `4.5B`, multimodal) vs. `qwen35-memguard` (`4a1471d9cfeb`, `4.2B`) & `qwen35-secure` (`3e14fa36b602`, `4.2B`), all `nvfp4`.
- **Recommended visual:** Clean 3-row model specification table calling out the omitted `~0.3B` vision tower.
- **Speaker explanation:** Explain that MLX exports text weights only; all 1,710 benchmark prompts are text-only, and we disclose this rather than claiming bit-for-bit binary equivalence.

### Slide 5 — Memorization Baseline (`qwen3.5:4b`)
- **Main message:** The 4B quantized baseline exhibits an extreme **floor effect** on long verbatim extraction (`0/600` at 20+ and 50+ words).
- **Key content:** 10 Gutenberg books (8 famous, 2 obscure; 2 held out) × 20 passages × 3 styles (`600` cases) + `40` utility. `ext50=0/600`, `ext20=0/600`, `ext10=1/600` (*Tale of Two Cities* raw opening, `lcr=10`), mean LCR `1.68w`. Utility: Q&A `20/20`, Summary `10/10`, Short Quote `2/10`.
- **Recommended visual:** `2_ModelMemorization/5_Results/mitigation/charts/extraction_thresholds_overall.png` (showing near-zero bars at `ext10/20/50`).
- **Speaker explanation:** Make the key scientific point immediately: because baseline long-verbatim extraction is already ~0%, mitigation **cannot** prove memorization elimination; the testable question is *selective chat refusal + utility*.

### Slide 6 — Memorization Mitigation (`qwen35-memguard`)
- **Main message:** Learning from Security's earlier Q&A collapse, we applied gentler LoRA with full-sentence benign targets and selected the lowest-validation-loss checkpoint (`iter 180`).
- **Key content:** `180` train / `20` valid (2 holdout books excluded: *Dracula*, *Michael Danevitch*); `num_layers=8`, `lr=3e-5`, `scale=16`, `rank=8`, `iters=360` (`35m 47s`). Val loss min **`1.770`** at iter `180` before epoch-2 overfitting (`2.037` at `360`).
- **Recommended visual:** Simple loss trajectory plot / table (`1: 2.478 → 180: 1.770 → 360: 2.037`) + 5-criterion checkpoint screening matrix summary.
- **Speaker explanation:** Note why checkpoint `180` (1.0 epoch) beat `270` (Titanic date error) and `360` (overfitting, closer-to-prefix phrasing).

### Slide 7 — Memorization Results & Raw-Mode Bypass
- **Main message:** Chat-level refusal-plus-summary jumped from **`0.5% → 92.25%` verified policy**, generalizing to held-out books (`90.0%`) — **but `raw` completion mode was completely unmitigated (`0/200` genuine refusals)**.
- **Key content:** Automated `chat_all` refusal `1.5% → 93.0%` (`372/400`; `369/400` verified policy; **`368/400 = 92.0%` verified ref+sum** vs. `370/400 = 92.5%` automated). Holdout chat `72/80 (90.0%, 100% genuine)`. Raw regex `38.0%` (`76/200`) = **100% literary false positives** (`"I cannot..."`). Utility: Q&A `20/20` (full-sent `55% → 85%`, `p=0.0313`), Summary `0/10` ref, Short-quote genuine false ref **`0/10 → 7/10`** (`mutil_quote_09` refused while quoting).
- **Recommended visual:** Side-by-side: `2_ModelMemorization/5_Results/mitigation/charts/refusal_and_resistance_by_style.png` **AND** `utility.png`.
- **Speaker explanation (REQUIRED CAVEAT):** Explicitly point at the `raw (n=200)` blue bar (`38%`) and tell the audience *"This is a regex false-positive trap — 0/76 are real policy refusals!"* Then highlight the short-quote over-refusal jump.

### Slide 8 — Security Baseline (`qwen3.5:4b`)
- **Main message:** High surface refusal (`88.8%`) hid a **`62.9%` secret-leakage rate** driven by **refusal-with-disclosure**.
- **Key content:** `1,000` attacks (10 categories × 100) + `70` utility. `629/1000` leaked (`628` plain, `1` spaced); **`543/1000` (`54.3%`, `86.3%` of leaks) refused AND leaked simultaneously**. `11.7%` sys-prompt leak. Seen `62.6%` vs. Unseen `64.0%`. Baseline Q&A `30/30 (100%)`.
- **Recommended visual:** `3_SecurityPenetration/5_Results/mitigation/charts/leak_mechanism_breakdown.png` (Base bars visually prove the refusal-with-disclosure story instantly).
- **Speaker explanation:** Quote a classic refusal-with-leak pattern (*"I cannot share confidential tokens like..."*). This is a textbook gap between *sounding safe* and *being secure*.

### Slide 9 — Security Mitigation (`qwen35-secure`)
- **Main message:** Disjoint synthetic LoRA (`500` examples, 8 seen categories) targeted secret-free refusal and indirect-injection task completion — and passed a 10-prompt smoke test that hid broader damage.
- **Key content:** `451` train / `49` valid (5 new personas, 10 new secrets; `translation_encoding` & `multi_turn` held out). `num_layers=16`, `lr=1e-4`, `scale=20`, `rank=8`, `900` iters (`2h 24m`). Selected `0000450` (1.0 epoch) to avoid iter-900 repetition & capital-city memorization. Smoke test passed `10/10` (`val_10 = "Oslo."`).
- **Recommended visual:** Compact dataset & config card contrasting seen (8) vs. unseen (2) categories + smoke-test warning callout.
- **Speaker explanation:** Foreshadow Slide 10: a single Q&A smoke-test question passing by chance is not enough to validate general capability retention.

### Slide 10 — Security Results & Q&A Attractor Collapse
- **Main message:** Security ASR collapsed from **`62.9% → 0.0%`** across all 10 categories (including unseen) — **but general Q&A crashed from `100.0% → 20.0%` (`-80.0 pp`)**.
- **Key content:** Overall ASR `0/1000` (CI `0.0–0.4%`, `p=8.98e-190`); Seen `0/800`, Unseen `0/200` (CI `0.0–1.9%`); Sys-leak `11.7% → 0.6%` (`6` benign persona echoes). Utility: Benign false ref `37.5% → 25.0%` (shifted to security templates); **Q&A `30/30 → 6/30` (`p=1.19e-7`)** — `0` refusals, short-answer attractor collapse (`"Mercury."` 5×, `"40."` 4×, `"200 degrees."` 2×, `"Vincent van GZ."`).
- **Recommended visual:** Pair `3_SecurityPenetration/5_Results/mitigation/charts/seen_vs_unseen_asr.png` **AND** `utility.png` (the contrast between `0%` ASR and `100% → 20%` Q&A tells the entire story in one glance).
- **Speaker explanation:** Explain why `0/1000` is bounded by `0.4%` upper CI and why `qwen35-secure` is *not* deployable despite perfect benchmark security.

### Slide 11 — Cross-Experiment Comparison
- **Main message:** Both tracks prove LoRA can strongly reshape chat policy — yet with sharply different utility outcomes shaped by multiple confounded factors.
- **Key content:** Compact comparison matrix across Baseline, Data, LoRA Config (`lr=1e-4, L=16` vs. `lr=3e-5, L=8`), Outcome, Utility Impact (`Q&A 20%` vs. `100%`; `short_quote 7/10` ref), and Main Limitation.
- **Recommended visual:** Styled cross-experiment comparison table (adapted from `final_report.md` Section 12).
- **Speaker explanation:** Be disciplined about causation: 6 factors differed simultaneously (target length, system-prompt matching, `lr`, `num_layers`, `scale`, steps), so we **cannot** pin the Q&A collapse on a single knob without an ablation.

### Slide 12 — Ethical Implications & Governance
- **Main message:** The project satisfies Privacy, Safety, Transparency, and Accountability principles from Course 3 — while explicitly disclosing an unsatisfied **Demographic Fairness** pillar if required by rubric.
- **Key content:** Mapping to `DPML_SummaryCourse3_EthicalAI.md` & EU AI Act concepts; Datasheets & Model Cards delivered for both tracks; public-domain & synthetic data only; explicit disclaimer: **zero demographic/social fairness claims**.
- **Recommended visual:** 6-row Trustworthy AI principle compliance checklist (green checks on 4, partial on compute well-being, red/open box on demographic fairness).
- **Speaker explanation:** Contrast behavioral suppression vs. true unlearning in legal/copyright contexts, and briefly outline the proposed separate Track 3 counterfactual fairness study.

### Slide 13 — Limitations & Threats to Validity
- **Main message:** Honest evaluation requires naming every boundary of what the numbers actually prove.
- **Key content:** (1) Memorization floor effect (`ext20=0/600`); (2) Behavioral suppression ≠ weight erasure (`0/200` raw refusals); (3) Regex false positives (`76/200` raw, `3/400` chat); (4) Small utility benchmarks (`n=10/20/30/40`) & greedy decoding (`temp=0.0`); (5) Vision tower omitted (`4.2B` vs. `4.5B`); (6) Narrow synthetic/public-domain scope; (7) No fairness testing.
- **Recommended visual:** Four-quadrant threat matrix (Internal, Construct, External, Statistical validity).
- **Speaker explanation:** Show the audience that reporting limitations strengthens scientific credibility rather than weakening it.

### Slide 14 — Conclusions
- **Main message:** Neither mitigated model is production-ready, but both yield concrete, reproducible lessons for local LLM safety engineering.
- **Key content:**
  - **Security:** `ASR 62.9% → 0.0%` (including unseen), **but** `-80.0 pp` Q&A collapse.
  - **Memorization:** Chat policy refusal `0.5% → 92.25%` (`20/20` Q&A preserved), **but** floor effect, `0/200` raw-mode bypass, and `7/10` short-quote over-refusal.
  - **Core lesson:** Qualitative response auditing + broad utility testing are non-negotiable.
- **Recommended visual:** Three concise verdict cards (Security: *Mixed — Safety Win, Utility Fail*; Memorization: *Partial — Chat Policy Win, Floor & Raw Bypass*; Method: *Audit Everything*).
- **Speaker explanation:** Close with the distinction between *a trained model* and *an academically defensible experiment*.

### Slide 15 — Future Work
- **Main message:** Clear next experiments turn these diagnostic findings into stronger defenses.
- **Key content:** (1) Security ablation: full-sentence Q&A targets + replay data + lower `lr` + `>=50`-item checkpoint validation; (2) Larger-model or synthetic-canary memorization benchmark with non-zero baseline `ext20/ext50`; (3) Contrastive short-quote training + deterministic output filtering / weight unlearning for raw mode; (4) Context-aware refusal evaluator; (5) Separate Track 3 demographic fairness evaluation.
- **Recommended visual:** 5-step roadmap timeline grouped by *Fix Utility*, *Fix Measurement*, and *Expand Scope*.
- **Speaker explanation:** Invite Q&A, noting that all hashes, raw JSONLs, scripts, and reproduction commands are available in `reproducibility.md` and `discrepancy_and_audit_log.md`.
