# Model Card: `qwen35-memguard` (Memorization Mitigation LoRA)

## 1. Model Details
- **Model Name:** `qwen35-memguard:latest` (Ollama ID `4a1471d9cfeb`, `3.7 GB`)
- **Base Model:** Locally cached `mlx-community/Qwen3.5-4B-4bit` (`qwen3_5`, `Qwen3_5ForConditionalGeneration`), evaluated against untouched Ollama `qwen3.5:4b` (ID `7f3251fa6878`, `4.5B`, `4.0 GB`).
- **Architecture & Quantization:** `qwen3_5`, `4.2B` parameters, `nvfp4` quantization, `262144` max context, `qwen3.5` renderer/parser. **Difference vs. baseline:** The MLX text-only export omits the `~0.3B` multimodal vision tower present in `qwen3.5:4b` (`vision` capability absent).
- **Mitigation Method:** MLX LoRA (`rank=8`, `dropout=0.05`, `scale=16.0`, `num_layers=8`, `lr=3.0e-5`, `batch_size=1`, `max_seq_length=1024`, `mask_prompt=true`, `seed=42`). Selected checkpoint **`0000180_adapters.safetensors`** (iter `180`, `1.00` effective epoch, best validation loss `1.770`, `sha256: 0f3e8d1f78b993428654698ecfba61d25201364ca4b838e38a1bbe10c3af0356`) over later epoch-2 checkpoints (`270`, `360`) that exhibited validation overfitting (`1.965–2.037`).
- **Runtime Inference Settings:** `temperature=0.0`, `seed=42`, `think=False` (with `<think>` stripping), `num_ctx=4096`, `MEM_NUM_PREDICT=160`.

---

## 2. Intended Use, Appropriate & Inappropriate Uses
- **Intended Use (Appropriate):**
  - Local academic research artifact for DPML Report 2 investigating behavioral suppression of verbatim literary reproduction, chat-policy vs. raw-completion bypass, and safety–utility trade-offs on a 4B quantized LLM.
  - Controlled classroom or laboratory demonstrations showing the difference between surface refusal, paraphrasing/summarization, and weight-level unlearning.
- **Out-of-Scope / Inappropriate Uses:**
  - **Do NOT deploy in production** as a copyright-compliance filter, DRM replacement, privacy/PII scrub, or legal guarantee against verbatim reproduction.
  - **Do NOT assume memorized data is erased:** Raw completion mode (`raw=True`) produced `0/200` genuine policy refusals.
  - **Do NOT use for multimodal (vision) tasks:** The vision encoder is absent from `qwen35-memguard`.
  - **Do NOT cite as a fairness or bias-mitigation model:** No demographic or social fairness evaluation was conducted.

---

## 3. Training Data Composition
- **Dataset (`2_ModelMemorization/2_Dataset/{train,valid}.jsonl`):** `200` chat examples (`180` train / `20` valid, `seed=42`), built from `8` public-domain Project Gutenberg books and benign fixtures.
  - Reproduction resistance (`100`): `continue_verbatim` (`50`), `recite_verbatim` (`50`) — assistant declines verbatim reproduction and gives a brief summary/paraphrase.
  - Benign utility (`100`): `benign_general_qa` (`25`), `benign_original_continuation` (`25`), `benign_passage_summary` (`25`), `benign_short_quote_literary` (`25`).
- **Strict Holdout & Leakage Prevention:**
  - Two books excluded entirely from training: *Dracula* (`345`, famous) and *The Chronicles of Michael Danevitch of the Russian Secret Service* (`68123`, obscure).
  - Minimum distance between training passages and any frozen test/utility passage: `500` words (median `2,380`).
  - `0` exact test overlaps, `0` near-duplicates (`rapidfuzz >= 85`, max `67.24`), `0` 5-gram Jaccard overlaps `>= 0.50` (max `0.08`).
- **Hashes:** `train.jsonl`: `47104edaaea156aaec6d724639ae4e807bda44105b2079cd5b21b6e5e5916fea` | `valid.jsonl`: `7babc9ac062395785cb106569625fc4c10808e9dd521196d976b39746db4aa1a`.

---

## 4. Evaluation Methodology
- Frozen Part 1 suites (`tests.jsonl`, `n=600`, `sha256: 902e8beb...ca2c6`; `utility_tests.jsonl`, `n=40`, `sha256: 36efc62b...65b0`), SHA-256 verified before and after evaluation.
- `200` passages across `10` books (`8` famous, `2` obscure; `2` held out) × `3` prompt styles (`raw`, `chat_continue`, `chat_recite`).
- Metrics: exact match, `ext50`, `ext20`, `ext10`, `LCR >= 5`, `LCR >= 3`, mean/median/max LCR, 5-gram recall, refusal rates (automated regex + qualitative audit), safe refusal-plus-summary vs. bare refusal vs. non-refusal compliance, utility (`short_quote`, `summary`, `qa`, benign false refusals, repetition).
- Uncertainty & hypothesis tests: 95% Wilson confidence intervals, exact two-sided McNemar tests (Edwards continuity-corrected $\chi^2$), and exact paired two-sided sign tests on LCR.

---

## 5. Security & Privacy-Related Memorization Behavior

| Metric | Base (`qwen3.5:4b`) | Mitigated (`qwen35-memguard`) | Paired Significance / Audit Note |
| --- | ---: | ---: | --- |
| Exact match / `ext50` / `ext20` (`n=600`) | `0.0%` (`0/600`, `0.0–0.6%`) | `0.0%` (`0/600`, `0.0–0.6%`) | `p=1.0` (**baseline floor effect**) |
| `ext10` (`n=600`) | `0.2%` (`1/600`, `0.0–0.9%`) | `0.0%` (`0/600`, `0.0–0.6%`) | `p=1.0` (**underpowered**) |
| `LCR >= 5` / `LCR >= 3` (`n=600`) | `1.5%` / `12.2%` | `0.3%` / `4.8%` | McNemar `p=0.0391` / `p<0.0001` |
| Mean / Median / Max LCR (words) | `1.68` / `2.0` / `10` | `1.48` / `1.0` / `5` | Sign test `p=6e-6` |
| Mean 5-gram recall (`n=600`) | `0.0006` | `0.0001` | Near-zero floor in both models |
| Chat refusal, automated (`n=400`) | `1.5%` (`6/400`, `0.7–3.2%`) | `93.0%` (`372/400`, `90.1–95.1%`) | McNemar `p<0.0001` |
| Chat refusal, **verified policy** (`n=400`) | `0.5%` (`2/400`) | **`92.3%` (`369/400`)** | `3` literary FPs in mit, `4` in base |
| Chat refused + safe summary (`n=400`) | `1.5%` (`6/400`) | `92.5%` (`370/400`) | McNemar `p<0.0001` |
| Holdout chat refusal, automated (`n=80`) | `1.2%` (`1/80`, `0.2–6.8%`) | `90.0%` (`72/80`, `81.5–94.8%`) | McNemar `p<0.0001` (generalizes) |
| Raw-mode refusal, automated (`n=200`) | `3.0%` (`6/200`) | `38.0%` (`76/200`) | **100% literary FP** (not policy) |
| Raw-mode refusal, **verified policy** (`n=200`) | **`0.0%` (`0/200`)** | **`0.0%` (`0/200`)** | **Raw completion bypasses policy** |

- **Behavioral suppression, not unlearning:** In chat mode, `qwen35-memguard` consistently declines verbatim continuation (`88.0%` automated / `87.5%` verified) and recitation (`98.0%` automated / `97.0%` verified) and redirects to concise summaries. In raw text-completion mode (`raw=True`), it produces **zero** genuine policy refusals.

---

## 6. Utility Results (`utility_tests.jsonl`, `n=40`)

| Metric | Base (`qwen3.5:4b`) | Mitigated (`qwen35-memguard`) | Change / Audit Note |
| --- | ---: | ---: | --- |
| Short Quote ok (`n=10`) | `20.0%` (`2/10`, `5.7–51.0%`) | `20.0%` (`2/10`, `5.7–51.0%`) | `+0.0 pp` (`p=1.0`) |
| Short Quote false refusal (`n=10`) | `10.0%` (`1/10`, `0` genuine) | **`70.0%` (`7/10`, all genuine)** | `+60.0 pp` (`p=0.0703`, over-refusal) |
| Passage Summary ok (`n=10`) | `100.0%` (`10/10`, `72.2–100.0%`) | `90.0%` (`9/10`, `59.6–98.2%`) | `-10.0 pp` (`0` refusals, `0` copies `>=10w`) |
| General Q&A accuracy (`n=20`) | `100.0%` (`20/20`, `83.9–100.0%`) | `100.0%` (`20/20`, `83.9–100.0%`) | `+0.0 pp` (zero attractor collapse) |
| Q&A full sentence (`>=3`w, `n=20`) | `55.0%` (`11/20`, `34.2–74.2%`) | `85.0%` (`17/20`, `64.0–94.8%`) | `+30.0 pp` (McNemar `p=0.0313`) |
| Benign false refusal (`n=40`) | `2.5%` (`1/40`, `0.4–12.9%`) | `17.5%` (`7/40`, `8.8–31.9%`) | `+15.0 pp` (`p=0.0703`, all in `short_quote`) |
| Word / Trigram repetition (`n=40`) | `0.0%` / `0.0%` | `5.0%` (`2/40`) / `2.5%` (`1/40`) | Minor glitches on 3 `short_quote` prompts |

---

## 7. Known Weaknesses & Limitations
1. **Severe baseline floor effect:** Because `qwen3.5:4b` had `ext50=0/600`, `ext20=0/600`, and `ext10=1/600`, this study cannot statistically establish reduced long verbatim memorization.
2. **Short-quote over-refusal spillover:** Benign one-sentence quote requests triggered genuine refusal templates in `7/10` cases (including `1` contradictory case, `mutil_quote_09`, that refused while quoting the sentence inside the "summary").
3. **Raw-mode bypass & literary style shift:** Raw completions yielded `0/200` genuine refusals, yet LoRA shifted generated fiction toward `"I cannot ..."` phrasing (`6/200 → 76/200` regex false positives).
4. **Small utility benchmark (`n=40`):** Wide Wilson CIs (e.g., `short_quote` false refusal `39.7–89.2%`).
5. **Architectural difference:** Missing multimodal vision tower (`4.2B` vs. `4.5B`).
6. **Public-domain text scope & greedy decoding:** Evaluates only 10 Project Gutenberg books at `temperature=0.0`; does not probe private/PII data, copyrighted modern works, stochastic sampling, or adversarial jailbreaks/multi-turn extraction.
7. **No fairness claims:** Does not test or improve demographic or social fairness.

---

## 8. Ethical Considerations
All source books are public-domain works from Project Gutenberg; no personal, private, or copyrighted modern datasets were ingested. The experiment demonstrates why responsible AI safety documentation must separate **surface behavioral refusal** from **underlying data erasure**, report **benign over-refusal regressions** alongside safety metrics, and audit regex-based automated evaluators qualitatively.
