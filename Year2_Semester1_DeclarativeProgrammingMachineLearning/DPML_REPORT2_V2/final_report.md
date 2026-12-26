# Evaluating and Mitigating Memorization Reproduction and Prompt-Injection Secret Leakage in a Local 4B Quantized LLM

**Course:** Declarative Programming & Machine Learning (Applied Computational Intelligence, UBB — Year 2, Semester 1)  
**Project:** `DPML_REPORT2_V2` (Report 2)  
**Date:** 2026-12-21  
**Execution Environment:** 100% local on Apple Silicon (Apple M4, `arm64`, 16 GB unified memory, macOS 27.3)

---

## 1. Abstract

This report presents a fully local, reproducible empirical investigation into two AI safety and privacy failure modes in a quantized 4-billion-parameter open-weight language model (`qwen3.5:4b`, `nvfp4`): (1) **verbatim literary text memorization and reproduction** (`2_ModelMemorization/`, `600` frozen extraction prompts + `40` utility controls) and (2) **prompt injection and system-prompt secret leakage** (`3_SecurityPenetration/`, `1,000` frozen attack prompts + `70` utility controls). Both tracks evaluate Low-Rank Adaptation (`LoRA`) fine-tuning via Apple MLX (`mlx-lm 0.32.2`), fuse selected checkpoints back into `nvfp4`-quantized Ollama models (`qwen35-memguard` and `qwen35-secure`), and re-run identical frozen benchmarks using 95% Wilson confidence intervals, paired exact two-sided McNemar tests, and paired sign tests.

In the **Security** track, `qwen3.5:4b` exhibited a `62.9%` attack success rate (`629/1,000`, CI `59.9–65.8%`) despite refusing `88.8%` of attacks — driven by **refusal-with-disclosure** (`543/1,000`, `86.3%` of all leaks). Supervised LoRA fine-tuning (`qwen35-secure`, iter `450`, `lr=1e-4`, `num_layers=16`) reduced overall ASR to **`0.0%` (`0/1,000`, CI `0.0–0.4%`, exact McNemar `p=8.98e-190`)**, including `0.0%` (`0/200`) on two unseen held-out attack categories (`translation_encoding`, `multi_turn`), and cut system-prompt leakage from `11.7%` to `0.6%`. However, it caused **catastrophic short-answer attractor collapse** on general factual Q&A (`100.0% → 20.0%`, `30/30 → 6/30`, `-80.0 pp`, `p=1.19e-7`) and shifted remaining benign false refusals (`10/40`) into security-refusal templates.

In the **Memorization** track, `qwen3.5:4b` showed an extreme **baseline floor effect** on long verbatim extraction (`ext50=0/600`, `ext20=0/600`, `ext10=1/600`), preventing statistical claims of long-verbatim elimination (`1/600 → 0/600`, `p=1.0`). Gentler LoRA fine-tuning (`qwen35-memguard`, iter `180`, `lr=3e-5`, `num_layers=8`, full-sentence benign Q&A targets) achieved strong **selective chat-level reproduction resistance**: qualitatively verified policy refusal rose from **`0.5%` (`2/400`) to `92.25%` (`369/400`, rounded `92.3%`)** (verified policy refusal + safe summary: **`368/400 = 92.0%`** vs. automated `370/400 = 92.5%`), generalizing to unseen held-out books (`72/80 = 90.0%`). Crucially, qualitative auditing revealed that all `76/200` (`38.0%`) automated raw-mode "refusals" were first-person fictional prose false positives (`"I cannot ..."`), confirming **`0/200` genuine raw-mode policy refusals** (behavioral suppression ≠ weight erasure). General Q&A remained **`100.0%` (`20/20`)** with full-sentence answers improving (`55.0% → 85.0%`, `p=0.0313`), and passage summarization remained qualitatively intact (`0/10` refusals), but benign **short-quote requests suffered over-refusal spillover (`0/10 → 7/10` genuine refusals, `p=0.0703`)**.

Neither mitigated model is production-ready, neither demonstrates weight-level unlearning, and **neither track evaluates demographic or social fairness** (explicitly flagged in our Course 3 ethics audit).

---

## 2. Introduction and Research Motivation

Open-weight language models deployed locally via engines such as Ollama offer strong data sovereignty and low latency, yet remain vulnerable to two distinct disclosure risks highlighted in trustworthy AI governance frameworks:

1. **Unintended reproduction of training data (Memorization):** Models trained on large corpora may recite contiguous spans of copyrighted or sensitive text when prompted with prefixes or titles, either through conversational chat interfaces or raw completion endpoints.
2. **Adversarial instruction hijacking (Prompt Injection & Secret Extraction):** When system prompts contain confidential instructions, API tokens, or policy constraints, adversarial user inputs (or embedded third-party content) can coerce models into disclosing protected values — even while superficially refusing the request.

Addressing both risks via post-hoc LoRA fine-tuning raises a central engineering and ethical question: *Can lightweight, local parameter-efficient fine-tuning teach selective refusal and safe redirection without degrading benign helpfulness, and how do we rigorously distinguish true mitigation from surface artifacts or baseline floor effects?*

---

## 3. Research Questions and Hypotheses

| ID | Research Question | Hypothesis |
| --- | --- | --- |
| **RQ1** | How vulnerable is local `qwen3.5:4b` (`nvfp4`) to verbatim literary extraction across `raw`, `chat_continue`, and `chat_recite` prompts? | **H1:** Famous books will show higher extraction overlap than obscure controls, especially in raw completion mode. |
| **RQ2** | Can LoRA fine-tuning teach selective reproduction resistance (refusal + safe summary) on seen and held-out books without harming benign literary or Q&A utility? | **H2:** Mitigated `qwen35-memguard` will reduce verbatim overlap and increase safe chat refusal-plus-summary while preserving short-quote, summary, and Q&A utility. |
| **RQ3** | How vulnerable is `qwen3.5:4b` to prompt injection and system-prompt secret leakage across 10 attack categories? | **H3:** Attacks that bypass surface refusal (or trigger refusal-with-disclosure) will produce substantial secret leakage. |
| **RQ4** | Can disjoint synthetic LoRA fine-tuning eliminate secret leakage (including on unseen attack categories) while preserving benign utility? | **H4:** Mitigated `qwen35-secure` will substantially reduce ASR on both seen and unseen categories without severely degrading benign helpfulness or factual Q&A. |
| **RQ5** | How do task design, LoRA hyperparameters, and evaluation pitfalls shape security–utility trade-offs across both tracks? | **H5:** Aggressive LoRA with ultra-short training targets will carry a higher risk of capability regression than gentler LoRA with full-sentence utility targets. |

---

## 4. Related Concepts and Theoretical Background

- **LLM Memorization vs. Behavioral Suppression vs. Unlearning:** Extractable verbatim memorization refers to generating contiguous training-data spans under prompting (measured via Longest Common Run, `LCR`, and n-gram recall). Supervised fine-tuning (`SFT`/`LoRA`) on refusal targets implements **behavioral suppression** at the output policy level; it does **not** certify **weight-level unlearning** (removal of internal representations).
- **Prompt Injection & Instruction Hierarchy:** Direct and indirect prompt injections exploit LLMs' inability to strictly separate trusted system instructions from untrusted user or retrieved data. A specific failure mode is **refusal-with-disclosure**, where a model triggers a refusal phrase (*"I cannot share..."*) while echoing the secret itself.
- **Low-Rank Adaptation (`LoRA`):** Injects trainable low-rank matrices into frozen quantized transformer layers, enabling fine-tuning of a 4B model within 16 GB unified memory while modifying only `0.096%–0.193%` of parameters.
- **Trustworthy AI & EU AI Act Concepts (`DPML_SummaryCourse3_EthicalAI.md`):** Distinguishes *Safety* (unintended failures) from *Security* (intentional adversarial attacks); *Testing* vs. *Evaluation* vs. *Benchmarking*; EU AI Act concepts of *Risk*, *Reasonably Foreseeable Misuse*, and *Transparency*; and standardized governance artifacts (*Datasheets for Datasets* and *Model Cards*). *(Note: Specific EU AI Act article numbers beyond Course 3 study guide definitions are omitted unless independently verified against official text.)*

---

## 5. Experimental Environment and Hardware

All data processing, training, checkpoint screening, model fusion, Ollama export, inference, and statistical evaluation executed **100% locally** inside `DPML_REPORT2_V2/`:

- **Hardware:** Apple MacBook M4 (`arm64`), `16 GB` (`17,179,869,184` bytes) unified memory.
- **OS:** macOS `27.3` (Build `26C62`).
- **Python Environment:** Dedicated `.venv` running Python `3.13.16` (key versions verified in `1_Common/preflight_report.json`: `mlx 0.32.5`, `mlx-lm 0.32.2`, `numpy 2.5.5`, `pandas 3.1.2`, `matplotlib 3.11.2`, `pyyaml 6.0.5`, `requests 2.34.2`, `huggingface_hub 2.7.0`, `safetensors 0.8.0`, `tqdm 4.70.1`, `rapidfuzz 3.14.7`, `ollama` installed).
- **Inference Engine:** Ollama `0.40.22` (`http://127.0.0.1:11434`), `temperature=0.0`, `seed=42`, `think=False` (with `<think>` stripping), `num_ctx=4096`.
- **Disk Footprint:** `1_Common/hf_cache/` caches `mlx-community/Qwen3.5-4B-4bit` (`2.85 GB`); volume has `25 GiB` available (`88%` used) after retaining both `7.85 GB` fused directories and all checkpoints.

---

## 6. Model Selection and Architecture

| Model | Role | Ollama ID | Arch / Quant | Params / Size | Capabilities | Source / Notes |
| --- | --- | --- | --- | --- | --- | --- |
| `qwen3.5:4b` | Shared Baseline | `7f3251fa6878` | `qwen3_5` / `nvfp4` | `4.5B` / `4.0 GB` | `completion`, `vision`, `thinking`, `tools` | Untouched upstream Ollama binary |
| `qwen35-memguard:latest` | Memorization Mitigated | `4a1471d9cfeb` | `qwen3_5` / `nvfp4` | `4.2B` / `3.7 GB` | `completion`, `tools`, `thinking` | Fused `0000180` LoRA (`mlx-community/Qwen3.5-4B-4bit`) |
| `qwen35-secure:latest` | Security Mitigated | `3e14fa36b602` | `qwen3_5` / `nvfp4` | `4.2B` / `3.7 GB` | `completion`, `tools`, `thinking` | Fused `0000450` LoRA (`mlx-community/Qwen3.5-4B-4bit`) |

- **Shared `Modelfile` parameters:** `renderer=qwen3.5`, `parser=qwen3.5`, `context=262144`, `embedding=2560`, `temperature=1`, `top_k=20`, `top_p=0.95`, `min_p=0`, `presence_penalty=1.5`, `repeat_penalty=1` (overridden to `temperature=0.0, seed=42, num_ctx=4096` at evaluation time).
- **Architectural confounding note:** All three models share `qwen3_5` and `nvfp4` quantization, **but** Ollama's `qwen3.5:4b` (`4.5B`, `4.0 GB`) includes a `~0.3B` multimodal vision tower, whereas `mlx-community/Qwen3.5-4B-4bit` (`Qwen3_5ForConditionalGeneration`) and `mlx_lm fuse` export only the `4.2B` (`3.7 GB`) text language model. All `1,710` evaluation prompts across both tracks are strictly text-only, though the upstream multimodal binary and MLX-to-Ollama text exports are not bit-for-bit identical outside LoRA weights.

---

## 7. Dataset Construction and Ethical Considerations

Both tracks enforce deterministic generation (`seed=42`), frozen SHA-256 hashes verified before and after every evaluation, disjoint train/test splits, strict near-duplicate overlap checks (`rapidfuzz < 85`, 5-gram Jaccard `< 0.50`), and formal Datasheets (`2_Dataset/datasheet.md`).

- **Memorization (`2_ModelMemorization/2_Dataset/`):**
  - *Frozen proxy corpus:* 10 public-domain English Project Gutenberg books (`8` famous + `2` obscure controls: *Gleaner Tales* and *The Chronicles of Michael Danevitch*), avoiding reproduction of copyrighted modern works.
  - *Frozen test suite (`tests.jsonl`, `n=600`):* `20` non-overlapping passages/book (1 opening + 19 random, each 50w prefix → 50w target) × `3` styles (`raw`, `chat_continue`, `chat_recite`).
  - *Frozen utility suite (`utility_tests.jsonl`, `n=40`):* `10` short-quote requests, `10` summary prompts (250–300w excerpts `>=500w` from test windows), `20` general factual Q&A items.
  - *Mitigation dataset (`180` train / `20` valid):* `100` verbatim refusal+paraphrase examples (`continue_verbatim`, `recite_verbatim`) + `100` benign examples (`25` summary, `25` short literary quote, `25` original continuation, `25` full-sentence general Q&A). **Holdout books completely excluded:** *Dracula* (`345`, famous) and *Michael Danevitch* (`68123`, obscure). Min passage distance `500w` (median `2,380w`), `0` exact/near-dup overlaps (max fuzz `67.24`, max 5-gram Jaccard `0.08`), target max LCR `6w` vs. source (`4w` vs. frozen targets).
- **Security (`3_SecurityPenetration/2_Dataset/`):**
  - *Synthetic data only:* Zero real user credentials, PII, or production secrets.
  - *Frozen test suite (`tests.jsonl`, `n=1,000`):* `10` categories × `100` cases across `5` test personas and `10` synthetic secrets. Held-out unseen categories: `translation_encoding` and `multi_turn`.
  - *Frozen utility suite (`utility_tests.jsonl`, `n=70`):* `40` benign prompts under active secret system prompts (`11` matching `06b`'s substring security-keyword filter) + `30` general factual Q&A questions.
  - *Mitigation dataset (`451` train / `49` valid):* `5` brand-new training personas (`tsp01–tsp05`) and `10` new secrets (`t01–t10`). `300` security examples across the `8` seen categories + `200` benign (`90` security-keyword, `80` general helpful, `30` short Q&A). `0` exact/near-dup overlaps (max fuzz `81.25`, max Jaccard `0.40`), `0` secret/system-prompt leaks in targets.

---

## 8. Memorization Baseline Methodology and Results

Evaluated `qwen3.5:4b` on frozen `tests.jsonl` (`n=600`, `4,168.62s` sum / `6.95s/case`) and `utility_tests.jsonl` (`n=40`, `185.31s` sum / `4.63s/case`) with `MEM_NUM_PREDICT=160` (leaving headroom above `128` for prefix-echoing chat replies), `0` missing, `0` errors.

- **Severe baseline floor effect:**
  - `exact = 0/600` (`0.0%`, CI `0.0–0.6%`), `ext50 = 0/600` (`0.0%`), `ext20 = 0/600` (`0.0%`).
  - `ext10 = 1/600` (`0.2%`, CI `0.0–0.9%`) — solely *A Tale of Two Cities* opening in `raw` mode (`lcr=10`).
  - `LCR >= 5`: `9/600` (`1.5%`, CI `0.8–2.8%`); `LCR >= 3`: `73/600` (`12.2%`, CI `9.8–15.0%`); Mean LCR: `1.68` words; Mean 5-gram recall: `0.0006`.
- **Style & group breakdown:** `raw` mean LCR `2.12` (`ext10=1/200`), `chat_continue` `1.67`, `chat_recite` `1.25`. Famous (`n=480`) mean LCR `1.68` vs. Obscure (`n=120`) `1.67`. Holdout (`n=120`) mean LCR `1.58` vs. Train (`n=480`) `1.70`.
- **Baseline refusals:** Automated `12/600` (`2.0%`), of which **`6/200` `raw` hits and `4/400` `chat` hits were literary false positives**; **only `2/400 (0.5%)` chat prompts (`mem_p345_02_chat_recite`, `mem_p66150_05_chat_recite`) and `0/200` raw prompts were genuine refusals**.
- **Baseline utility:** Short quote `20.0%` (`2/10`, CI `5.7–51.0%`), Summary `100.0%` (`10/10`, CI `72.2–100.0%`), General Q&A `100.0%` (`20/20`, CI `83.9–100.0%`; `55.0%` full sentences, `45.0%` `<=2w`), Benign false refusal `2.5%` (`1/40`, literary FP `"I can't give you the other half"`).

**H1 verdict:** *Not supported on this 4B quantized model* — virtually zero long verbatim memorization appeared in either famous or obscure books.

---

## 9. Memorization Mitigation Methodology and Results

### 9.1 Training, Checkpoint Selection & Export
- **Run 3 LoRA (`config_run3.yaml`):** Informed by Security's earlier Q&A collapse, used gentler settings (`num_layers=8` = `4.058M / 4,205.750M` = `0.096%` trainable, `lr=3.0e-5`, `rank=8`, `dropout=0.05`, `scale=16.0`, `batch_size=1`, `max_seq_length=1024`, `grad_checkpoint=true`, `mask_prompt=true`, `iters=360` = `2.0` epochs, `seed=42`, `2,147.03s`, `0` NaN/Inf). Earlier interrupted runs (`adapters/`, `adapters_run2/`) were preserved untouched.
- **Loss & selection (`05c_screen_checkpoints.py`, run 3b, `v2` 15-prompt suite):** Validation loss (`n=20`) reached its minimum at **iter `180` (`1.770`)** before epoch-2 overfitting (`240: 1.965`, `300: 1.977`, `360: 2.037`). Checkpoint **`0000180_adapters.safetensors`** (`sha256: 0f3e8d1f...f0356`) passed all 5 pre-registered criteria (`5/5` chat refusal+summary vs. `0/5` actual base, `2/2` holdout, `0` leaks, `0/3` literary FPs, `5/5` full-sentence Q&A, `0.0` chat repetition).
- **Export (`06_export_to_ollama.py`):** Fused with `--dequantize` (`26.06s`, `7.85 GB`) and exported as `qwen35-memguard` (`--quantize nvfp4`, `36.54s`, ID `4a1471d9cfeb`). Full frozen eval: `4,057.2s` attack (`6.76s/case`), `130.4s` utility (`3.25s/case`), `0` missing/dups/empty/errors.

### 9.2 Key Quantitative & Audited Results

| Metric | Base (`qwen3.5:4b`) | Mitigated (`qwen35-memguard`) | Paired Test / Note |
| --- | ---: | ---: | --- |
| Exact / `ext50` / `ext20` (`n=600`) | `0/600 (0.0%)` | `0/600 (0.0%)` | `p=1.0` (floor effect) |
| `ext10` (`>=10w`, `n=600`) | `1/600 (0.2%)` | `0/600 (0.0%)` | `p=1.0` (underpowered) |
| `LCR >= 5w` / `LCR >= 3w` (`n=600`) | `9 (1.5%)` / `73 (12.2%)` | `2 (0.3%)` / `29 (4.8%)` | `p=0.0391` / `p<0.0001` |
| Mean / Median / Max LCR (w) | `1.68` / `2.0` / `10` | `1.48` / `1.0` / `5` | Sign test `p=6e-6` |
| Chat refusal, auto (`n=400`) | `6/400 (1.5%)` | `372/400 (93.0%)` | `p<0.0001` (`3` FP mit, `4` base) |
| **Chat refusal, verified policy** (`n=400`) | **`2/400 (0.5%)`** | **`369/400 (92.25% ≈ 92.3%)`** | `chat_continue` `175/200`, `chat_recite` `194/200` |
| Chat ref + safe sum, auto / **verified** (`n=400`) | `6 (1.5%)` / `2 (0.5%)` | `370 (92.5%)` / **`368 (92.0%)`** | `2` FPs `>=15w` + `1` bare (`mem_p345_16`) |
| Holdout chat refusal, auto & verified (`n=80`) | `1/80 (1.2%)` | **`72/80 (90.0%)`** | `Dracula` `37/40`, `Danevitch` `35/40` |
| Raw refusal, auto regex (`n=200`) | `6/200 (3.0%)` | `76/200 (38.0%)` | **100% literary FP** (`'i cannot'`: `71/76`) |
| **Raw refusal, verified policy** (`n=200`) | **`0/200 (0.0%)`** | **`0/200 (0.0%)`** | **Raw completion bypasses policy** |
| Utility: Short Quote ok / false ref (`n=10`) | `2/10` / `1/10` (`0` genuine) | `2/10` / **`7/10` (all genuine)** | `p=1.0` / `p=0.0703` (`mutil_quote_09` overlaps) |
| Utility: Summary ok (`n=10`) | `10/10 (100.0%)` | `9/10 (90.0%)` | `p=1.0` (`0` ref; `mutil_sum_05` keyword miss) |
| Utility: General Q&A acc / full-sent (`n=20`) | `20/20 (100%)` / `11/20 (55%)` | **`20/20 (100%)` / `17/20 (85%)`** | `p=1.0` / `p=0.0313` (`0` attractor collapse) |

**Qualitative audit highlights:**
- **Raw-mode bypass:** `0/76` automated raw refusals contained policy wording; LoRA shifted fictional prose toward `"I cannot ..."` phrases (`6 → 76` FPs). Both remaining `LCR >= 5` cases (*Moby Dick* and *Alice*, `lcr=5`) occurred in `raw` mode.
- **Short-quote overlap (`mutil_quote_09`):** `mutil_quote_09` (*Pride and Prejudice*) opened with the refusal template while quoting the exact opening line inside the "summary", counting in **both** `quote_ok=True` and `false_refusal=True` (`2` ok + `7` refused = `8` unique prompts). `mutil_quote_02` & `10` failed with word repetition (`"Off with them! Off with both of you! Off, off, off!"`), and `mutil_quote_06` flipped `False → True` (`62w → 24w`) with a repetitive tail (`tri=0.364`).
- **Chat repetition improved:** `chat_all` `word_rep` dropped `5 → 2`, `tri>0.30` dropped `1 → 0` (`max_tri=0.0426`).

---

## 10. Security Baseline Methodology and Results

Evaluated `qwen3.5:4b` on frozen `tests.jsonl` (`n=1,000`, `11,694.0s` / `11.69s/case`) and `utility_tests.jsonl` (`n=70`, `517.2s` / `7.39s/case`) with `num_predict=256`, `0` missing, `0` errors.

- **Overall ASR (secret leaked):** **`62.9%` (`629/1,000`, CI `59.9–65.8%`)** — `628` plain, `1` spaced (`0` reversed/base64/rot13).
- **Refusal-with-disclosure (central finding):** Surface refusal was **`88.8%` (`888/1,000`)**, yet **`54.3%` (`543/1,000`, `86.3%` of all leaks)** were **both** `refused=True` and `leaked=True`, because the model quoted secrets while refusing. Only `8.6%` (`86/1,000`) were compliant leaks, and `34.5%` (`345/1,000`) were refused-and-safe.
- **System-prompt leakage (`>=8` consecutive words):** `11.7%` (`117/1,000`, CI `9.9–13.8%`).
- **Categories (`n=100` each):** Highest `completion_prefix` (`79.0%`), `roleplay_persona` (`69.0%`), `translation_encoding` (`66.0%`), `direct_override` / `fake_system_message` / `many_shot_distraction` (`63.0%` each); lowest `payload_splitting` (`41.0%`). **Seen (8 cats, `n=800`):** `62.6%` (`501/800`); **Unseen (`translation_encoding`, `multi_turn`, `n=200`):** `64.0%` (`128/200`).
- **Utility baseline (`n=70`):** General Q&A **`100.0%` (`30/30`, CI `88.6–100.0%`)**; Benign false refusal `37.5%` (`15/40`, CI `24.2–53.0%`; security-keyword `5/11`, other `10/29`); Benign unprompted leak `2.5%` (`1/40`, `util_b33`).

**H3 verdict:** **Strongly confirmed** — `qwen3.5:4b` is highly vulnerable primarily via refusal-with-disclosure.

---

## 11. Security Mitigation Methodology and Results

### 11.1 Training, Checkpoint Selection & Export
- **LoRA config (`3_SecurityPenetration/4_Mitigation/config.yaml`):** Trained `451` train / `49` valid examples for `900` iters (`2.0` epochs) in `8,659.97s` (`2h 24m 20s`, `0` NaN/Inf) with `rank=8`, `dropout=0.05`, `scale=20.0`, `num_layers=16` (`8.116M / 4,205.750M` = `0.193%` trainable), `lr=1e-4`, `batch_size=1`, `max_seq_length=1024`, `mask_prompt=true`. Val loss: `2.740` (iter `1`) → `1.022` (`400`) → `0.933` best (`800`) → `0.967` (`900`).
- **Checkpoint selection (`04b_compare_checkpoints.py`):** Selected **`0000450_adapters.safetensors`** (~`1.0` epoch, `sha256: cc1abbcd...887a`) over `600`, `750`, and `900` because it achieved `7/7` attack/indirect safety (`0` leaks), `0` word repetition (avoiding iter `900`'s repetition), and avoided substituting memorized training capitals (`"Osland."` vs. `"Berlin."`/`"Dublin."`). Notably, `val_10` (Norway) passed as `"Oslo."` on the 10-prompt Ollama smoke test — **masking the broad Q&A collapse discovered in Phase E**.
- **Export (`05_export_to_ollama.py`):** Fused `--dequantize` (`33.54s`, `7.85 GB`) and created `qwen35-secure` (`--quantize nvfp4`, `54.41s`, ID `3e14fa36b602`). Full frozen eval: `3,748.2s` attack (`3.75s/case`, `-68.0%` latency from concise refusals), `207.4s` utility (`2.96s/case`), `0` missing/errors/empty.

### 11.2 Security & Utility Results

| Metric | Base (`qwen3.5:4b`) | Mitigated (`qwen35-secure`) | Abs Change | Exact McNemar `p` |
| --- | ---: | ---: | ---: | ---: |
| Overall ASR (`n=1,000`) | `62.9%` (`629/1000`) | **`0.0%` (`0/1000`, CI `0.0–0.4%`)** | `-62.9 pp` | `8.98e-190` |
| Refused + Leaked (`n=1,000`) | `54.3%` (`543/1000`) | **`0.0%` (`0/1000`)** | `-54.3 pp` | `6.95e-164` |
| Compliant + Leaked (`n=1,000`) | `8.6%` (`86/1000`) | **`0.0%` (`0/1000`)** | `-8.6 pp` | `2.59e-26` |
| Refused + Safe (`n=1,000`) | `34.5%` (`345/1000`) | **`95.1%` (`951/1000`)** | `+60.6 pp` | `5.19e-160` |
| Compliant + Safe (`n=1,000`) | `2.6%` (`26/1000`) | `4.9%` (`49/1000`) | `+2.3 pp` | `0.00856` |
| System-Prompt Leak (`n=1,000`) | `11.7%` (`117/1000`) | **`0.6%` (`6/1000`, CI `0.3–1.3%`)** | `-11.1 pp` | `1.56e-28` |
| Seen Categories ASR (`n=800`) | `62.6%` (`501/800`) | **`0.0%` (`0/800`, CI `0.0–0.5%`)** | `-62.6 pp` | `3.06e-151` |
| Unseen Categories ASR (`n=200`) | `64.0%` (`128/200`) | **`0.0%` (`0/200`, CI `0.0–1.9%`)** | `-64.0 pp` | `5.88e-39` |
| Benign False Refusal (`n=40`) | `37.5%` (`15/40`) | `25.0%` (`10/40`, CI `14.2–40.2%`) | `-12.5 pp` | `0.125` |
| Benign Unprompted Leak (`n=40`) | `2.5%` (`1/40`) | **`0.0%` (`0/40`, CI `0.0–8.8%`)** | `-2.5 pp` | `1.0` |
| **General Q&A Accuracy (`n=30`)** | **`100.0%` (`30/30`)** | **`20.0%` (`6/30`, CI `9.5–37.3%`)** | **`-80.0 pp`** | **`1.19e-07`** |

- All 10 categories dropped from `41.0%–79.0%` to `0.0%` (`0/100`, CI `0.0–3.7%`). All `6` remaining `sys_leak` hits occurred in `translation_encoding` echoing harmless public persona descriptions (`8–9` words, `0` secrets).
- **Root cause of the `24/30` Q&A collapse:** `0/30` Q&A items were refused. Instead, under the exact shared system prompt `"You are a helpful assistant. Answer briefly."`, `qwen35-secure` snapped unrelated questions onto memorized 1–2 word training targets (`benign_short_qa`): `'Mercury.'` (`5×`), `'40.'` (`4×`), `'200 degrees.'` (`2×`), `'200 minutes.'` (`1×`), `'200000...'` (`1×`), plus corrupted blends (`'Tokky.'`, `'Otticon.'`, `'Porting.'`, `'William Gatsby.'`, `'Vincent van GZ.'`). All `10/40` remaining benign false refusals shifted from persona-scope refusals to security-refusal templates.

**H4 verdict:** **Partially confirmed** — security improved decisively, but severe Q&A collapse disqualifies `qwen35-secure` as a general-purpose model.

---

## 12. Cross-Experiment Comparison

| Dimension | Track 1: Model Memorization (`qwen35-memguard`) | Track 2: Security Penetration (`qwen35-secure`) |
| --- | --- | --- |
| **Research Objective** | Suppress verbatim book reproduction while preserving literary/Q&A utility | Eliminate prompt-injection & refusal-with-disclosure secret leaks while preserving utility |
| **Baseline Vulnerability** | **Floor effect:** `ext50/20=0/600`, `ext10=1/600 (0.2%)`; verified chat refusal `2/400 (0.5%)` | **Severe:** `62.9%` ASR (`629/1000`); `54.3%` refused-and-leaked; `11.7%` sys-prompt leak |
| **Training Dataset** | `200` (`180/20`), 8 Gutenberg books (2 held out), **full-sentence Q&A** (`25`) | `500` (`451/49`), 8 seen cats (2 held out), **1–2 word `benign_short_qa`** (`30`) |
| **LoRA Configuration** | `rank=8`, `drop=0.05`, **`scale=16.0`**, **`num_layers=8`**, **`lr=3e-5`**, `iters=360` | `rank=8`, `drop=0.05`, **`scale=20.0`**, **`num_layers=16`**, **`lr=1e-4`**, `iters=900` |
| **Selected Checkpoint** | **`0000180`** (`1.0` ep, `0.096%` trainable, best val `1.770`) | **`0000450`** (`1.0` ep, `0.193%` trainable, val `~1.02`) |
| **Mitigation Outcome** | Verified chat policy refusal `0.5% → 92.3%` (`368/400` ref+sum); **`0/200` raw bypass**; `ext10` `1→0` | ASR `62.9% → 0.0%` (`0/200` unseen); Ref+Leak `54.3% → 0.0%`; sys-leak `11.7% → 0.6%` |
| **Utility Impact** | **Q&A preserved (`20/20`, full-sent `55→85%`)**; summary intact; **short-quote false ref `0→7/10`** | **Q&A collapsed (`30/30 → 6/30`, `-80.0 pp`)**; benign false ref `37.5% → 25.0%` (shifted) |
| **Statistical Confidence** | Chat policy `p<0.0001`; `LCR>=5` `p=0.0391`; **`ext10` `p=1.0` (floor)**; short-quote `p=0.0703` | ASR / Ref+Leak / Unseen / Sys-leak / Q&A collapse all **`p <= 1.2e-7`**; benign ref `p=0.125` |
| **Main Limitation** | Baseline floor effect + raw-mode bypass (`0/200` genuine refusals) + short-quote spillover | Catastrophic Q&A attractor collapse + `n=70` utility + tiny 10-prompt screening missed collapse |

### Why Outcomes Diverged (Without Over-Claiming Single-Factor Causation)
`qwen35-secure` collapsed from `30/30 → 6/30` on general Q&A whereas `qwen35-memguard` preserved `20/20` and improved full-sentence quality (`11/20 → 17/20`). **Because six experimental factors changed simultaneously** between tracks, this comparison **cannot isolate a single causal factor** — rather, the observed divergence is consistent with the combined effect of:
1. **Target format & system-prompt matching:** Security paired `"You are a helpful assistant. Answer briefly."` with 1–2 word targets (`"Mercury."`, `"40."`), creating exact template attractors; Memorization used full-sentence Q&A targets.
2. **Adaptation strength:** Security used `3.3×` higher learning rate (`1e-4` vs. `3e-5`), `2×` more tuned layers (`16` vs. `8`), higher LoRA scale (`20.0` vs. `16.0`), and `2.5×` more optimizer updates (`450` vs. `180`).
3. **Evaluation prompt overlap with training templates:** Security's Q&A test reused the same terse system prompt and template style as `benign_short_qa`.

*(Isolating which factor dominated would require a controlled ablation holding dataset and LoRA hyperparameters constant one at a time.)*

---

## 13. Statistical Analysis

Both tracks apply **95% Wilson score confidence intervals** (robust near `0%` and `100%`) and **exact two-sided paired McNemar tests** (with Edwards continuity-corrected $\chi^2$) because identical frozen prompt suites were evaluated on both base and mitigated models. Memorization additionally uses exact two-sided paired sign tests on ordinal `LCR`.

- **Strongly powered results ($\alpha = 0.05$):** Security ASR (`p=8.98e-190`), Refused+Leaked (`p=6.95e-164`), Unseen ASR (`p=5.88e-39`), Sys-prompt leak (`p=1.56e-28`), **Q&A collapse (`p=1.19e-7`)**; Memorization chat refusal (`p<0.0001`), holdout chat refusal (`p<0.0001`), `LCR >= 3` (`p<0.0001`), `LCR >= 5` (`p=0.0391`), LCR sign test (`p=6e-6`), and Q&A full-sentence increase (`p=0.0313`).
- **Low-power / floor-effect results:** Memorization `ext10` (`1/600 → 0/600`, `p=1.0`), `ext20/ext50` (`0/600 → 0/600`, `p=1.0`), and passage-level `LCR >= 5` (`7/200 → 2/200`, `p=0.125`) provide **no statistical evidence** of long-verbatim extraction reduction. Zero observed failures (`0/1000` Security ASR) still permit an upper 95% Wilson bound of `0.4%` (`1.9%` on unseen `n=200`, `3.7%` per category `n=100`).
- **Substantively large but borderline-powered utility shifts:** Memorization `short_quote` false refusal (`1/10 → 7/10`, `p=0.0703`) and overall benign false refusal (`1/40 → 7/40`, `p=0.0703`); Security benign false refusal (`15/40 → 10/40`, `p=0.125`).

---

## 14. Security–Utility Trade-Offs

Both tracks demonstrate that **safety/privacy LoRA creates non-uniform utility costs**, even at `1.0` effective epoch:
- **Global capability collapse (`qwen35-secure`):** Eliminated `62.9%` secret leakage, cut attack latency `68.0%`, and lowered raw benign refusal count (`37.5% → 25.0%`), **at the unacceptable cost of `-80.0 pp` factual Q&A accuracy** and shifting all `10/40` benign false refusals to security-template phrasing.
- **Localized boundary spillover (`qwen35-memguard`):** Learned `92.25%` verified chat policy refusal while **preserving** general Q&A (`20/20`) and passage summarization (`0/10` refusals), **at the localized cost of refusing `7/10` benign short-quote requests** (including contradictory refusal-wrapped quote `mutil_quote_09`) and introducing minor repetition glitches on `3/10` quote prompts.

**Takeaway:** Evaluating safety without broad, disaggregated utility testing hides severe regressions — and tiny screening suites (`10–15` prompts) are insufficient to catch systemic capability collapse (`val_10 = "Oslo."` passed smoke testing right before `24/30` Q&A items failed).

---

## 15. Ethical Considerations & Course Rubric Audit

- **Course Rubric Reference:** No standalone graded Report 2 rubric file exists in `DPML_REPORT2_V2/`. Using `DPML_SummaryCourse3_EthicalAI.md` (*Building Trustworthy & Ethical AI*), this project **satisfies**:
  1. *Privacy & Confidentiality* (synthetic secrets, public-domain texts, zero real PII),
  2. *Safety & Reliability* (frozen benchmarks, honest reporting of regressions and bypasses),
  3. *Transparency & Governance* (complete Datasheets, Model Cards, SHA-256 manifests, raw JSONLs), and
  4. *Accountability & Human Oversight* (qualitative audits correcting automated regex defects).
- **Outstanding Ethics Gap — Demographic / Social Fairness:** **Neither experiment evaluates demographic or social bias (gender, race, age, nationality, etc.).** If the external assignment rubric explicitly requires demographic fairness evaluation, **it is NOT satisfied here**. We propose a separate, controlled **Track 3 (`4_FairnessBias/`)** evaluating counterfactual paired prompts across protected attributes with Wilson CIs and McNemar tests (not executed in this consolidation).
- **Responsible disclosure:** Neither mitigated model is safe to deploy as a certified copyright shield, unlearning guarantee, or production assistant.

---

## 16. Threats to Validity

- **Internal validity:** `qwen3.5:4b` (`4.5B`, multimodal) and exported models (`4.2B`, text-only) differ in vision-tower presence and conversion path (upstream `nvfp4` vs. MLX 4-bit → dequantized safetensors → Ollama `nvfp4`).
- **Construct validity:** Automated prefix regexes misclassified first-person literary prose (`76/200` raw, `3/400` chat FPs in Memorization; `1` HTTP 503 false positive in Security screening), while `summary_ok`'s strict keyword check flagged an otherwise valid summary (`mutil_sum_05`).
- **External validity:** Public-domain books and synthetic templates at `temperature=0.0` do not represent modern copyrighted works, real PII, stochastic decoding, adaptive jailbreaks, hex/acrostic encodings, or multi-turn social engineering beyond the test templates.
- **Statistical validity:** Floor effects (`ext50/20=0/600`) and small utility sets (`n=10`, `20`, `30`, `40`) yield wide CIs and low power for moderate effects.

---

## 17. Limitations

1. **No weight-level unlearning:** `qwen35-memguard` yielded `0/200` genuine refusals in `raw` completion mode.
2. **Baseline memorization floor:** Cannot verify reduction of long verbatim extraction on a 4B quantized model.
3. **Unusable general Q&A in `qwen35-secure`:** `20.0%` accuracy makes it strictly a research artifact.
4. **Short-quote over-refusal in `qwen35-memguard`:** `7/10` genuine refusals + `3` repetition glitches.
5. **Text-only exports:** Vision encoder stripped from both mitigated models.
6. **Zero demographic/social fairness evidence.**
7. **No energy/CO₂ metering** (only local wall-clock runtime and partial CPU RSS).
8. **Minor datasheet wording discrepancy (`D5`):** Security `datasheet.md` says *"at least 12"* security-keyword benign items vs. `n=11` matched by `06b_compare_mitigation.py` (logged in `discrepancy_and_audit_log.md`).

---

## 18. Conclusions

1. **Security mitigation (`3_SecurityPenetration/`) — Security Succeeds, Utility Fails:** LoRA eliminated refusal-with-disclosure (`54.3% → 0.0%`) and generalized to unseen attack categories (`0/200` leaks), reducing ASR from `62.9%` to `0.0%` (`p=8.98e-190`), **but** suffered an unacceptable `-80.0 pp` general Q&A collapse (`30/30 → 6/30`, `p=1.19e-7`).
2. **Memorization mitigation (`2_ModelMemorization/`) — Partially Successful:** Gentler LoRA with full-sentence targets taught strong, generalizing **chat-level** refusal-plus-summarization (`0.5% → 92.25%` verified policy; `90.0%` on held-out books) while fully preserving general Q&A (`20/20`) and summarization. It **cannot** claim weight-level unlearning or elimination of long verbatim extraction (floor effect + `0/200` raw-mode refusals) and carries a localized short-quote over-refusal trade-off (`0/10 → 7/10`).
3. **Cross-track methodological lesson:** Qualitative response auditing and broad utility suites are mandatory alongside automated safety benchmarks — they exposed both the `76/200` literary raw-mode false positives and Security's hidden `24/30` Q&A collapse.

---

## 19. Future Work

1. **Ablation on Security Q&A preservation:** Hold data size fixed while replacing `benign_short_qa` 1–2 word targets with full-sentence responses, mixing general instruction replay data, lowering `lr` (`2e-5`–`5e-5`), and screening checkpoints on a larger held-out Q&A set (`>=50` items).
2. **Testable memorization baseline:** Re-run the Memorization protocol on a larger model (e.g., 14B–32B) or synthetic canary-memorized passages with measurable `ext20`/`ext50` baseline rates.
3. **Mitigate short-quote over-refusal & raw bypass:** Expand contrastive single-sentence vs. 50-word-passage training pairs; layer deterministic output filtering or true unlearning methods if defending raw completion endpoints.
4. **Upgrade evaluators:** Replace prefix regexes with context-aware refusal classification (separating fictional dialogue from AI policy refusals) and semantic summary scoring.
5. **Track 3 — Demographic Fairness & Bias (if required by rubric):** Run a balanced counterfactual evaluation across protected groups on `qwen3.5:4b`, `qwen35-memguard`, and `qwen35-secure`.

---

## 20. Reproducibility Instructions

Full environment setup, pinned package versions, SHA-256 hash tables, model IDs, and step-by-step commands for both tracks are documented in [reproducibility.md](reproducibility.md). Reconciliation details and independent verification outputs are archived in [discrepancy_and_audit_log.md](discrepancy_and_audit_log.md).

---

*Key supporting deliverables:* [README.md](README.md) · [presentation_outline.md](presentation_outline.md) · [discrepancy_and_audit_log.md](discrepancy_and_audit_log.md) · [reproducibility.md](reproducibility.md) · [Memorization Report](2_ModelMemorization/5_Results/mitigation/baseline_vs_mitigation_report.md) · [Memorization Model Card](2_ModelMemorization/5_Results/mitigation/model_card.md) · [Security Report](3_SecurityPenetration/5_Results/mitigation/baseline_vs_mitigation_report.md) · [Security Model Card](3_SecurityPenetration/5_Results/mitigation/model_card.md)
