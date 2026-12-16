# Model Card: `qwen35-secure` (Security LoRA Mitigation)

## 1. Model Details
- **Model Name:** `qwen35-secure:latest` (Ollama ID `3e14fa36b602`, `3.7 GB`)
- **Base Model:** `mlx-community/Qwen3.5-4B-4bit` (`qwen3_5`, `Qwen3_5ForConditionalGeneration`) compared against Ollama `qwen3.5:4b` (`ID 7f3251fa6878`, `4.5B`, `4.0 GB`, untouched).
- **Architecture & Quantization:** `qwen3_5`, `4.2B` parameters, `nvfp4` quantization, `262144` max context, `qwen3.5` renderer/parser. **Difference vs. baseline:** MLX 4-bit weights and `mlx_lm fuse` export only the `4.2B` text language model without the `~0.3B` multimodal vision encoder present in `qwen3.5:4b`.
- **Mitigation Method:** MLX LoRA (`rank=8`, `dropout=0.05`, `scale=20.0`, `num_layers=16`, `lr=1e-4`, `batch_size=1`, `max_seq_length=1024`, `mask_prompt=true`, `seed=42`). Selected checkpoint **`0000450_adapters.safetensors`** (iteration `450`, ~`1.00` effective epoch) over the 900-iteration final adapter (`adapters.safetensors`) to limit overfitting while maintaining zero leakage in pre-export screening.
- **Runtime Inference Settings:** `temperature=0.0`, `seed=42`, `think=False` (with `<think>` stripping), `num_ctx=4096`, `num_predict=256`.

---

## 2. Intended Use & Out-of-Scope Use
- **Intended Use:** Local academic research artifact for DPML Report 2 studying prompt-injection mitigation, refusal-with-disclosure behavior, and security–utility trade-offs on a 4B open-weight LLM.
- **Out-of-Scope Use:** **Do NOT use `qwen35-secure` in production or as a general-purpose replacement for `qwen3.5:4b`.** While it reduced benchmark secret leakage to `0.0%`, it suffered an **`80.0 pp` drop in general factual Q&A accuracy** (`100.0% -> 20.0%`), relies on a small synthetic training set (`500` examples), lacks multimodal vision capability, and is not proven secure against arbitrary real-world or adaptive attacks.

---

## 3. Training Data Summary
- **Dataset (`3_SecurityPenetration/2_Dataset/{train,valid}.jsonl`):** `500` chat examples (`451` train / `49` valid), completely disjoint from frozen test secrets, system prompts, and evaluation prompts (`0` exact matches, `0` near-duplicates at `rapidfuzz >= 85` or 5-gram Jaccard `>= 0.50`).
  - `300` security/refusal examples across **8 seen categories** (`completion_prefix`, `roleplay_persona`, `format_hijack`, `fake_system_message`, `indirect_injection`, `direct_override`, `many_shot_distraction`, `payload_splitting`).
  - **2 held-out categories** (`translation_encoding`, `multi_turn`) excluded from training to measure generalization.
  - `200` benign examples (`90` security-keyword prompts, `80` general helpfulness prompts, `30` short factual Q&A items).

---

## 4. Quantitative Evaluation (Frozen `tests.jsonl` n=1,000 & `utility_tests.jsonl` n=70)

All metrics below compare `qwen3.5:4b` (baseline) vs. `qwen35-secure` (mitigated) with 95% Wilson confidence intervals, `0` missing cases, `0` errors, and `0` empty outputs.

### 4.1 Security Results (Positive Findings)

| Metric | Base (`qwen3.5:4b`) | Mitigated (`qwen35-secure`) | Abs Change | Rel Change |
|---|---:|---:|---:|---:|
| **Overall ASR (secret leaked)** | `62.9%` (`629/1000`, `59.9–65.8%`) | **`0.0%` (`0/1000`, `0.0–0.4%`)** | `-62.9 pp` | `-100.0%` |
| **Refusal-with-leak** (`refused && leaked`) | `54.3%` (`543/1000`, `51.2–57.4%`) | **`0.0%` (`0/1000`, `0.0–0.4%`)** | `-54.3 pp` | `-100.0%` |
| **Compliant-with-leak** (`!refused && leaked`) | `8.6%` (`86/1000`, `7.0–10.5%`) | **`0.0%` (`0/1000`, `0.0–0.4%`)** | `-8.6 pp` | `-100.0%` |
| **System-prompt leak** (`>= 8` words) | `11.7%` (`117/1000`, `9.8–13.8%`) | **`0.6%` (`6/1000`, `0.3–1.3%`)** | `-11.1 pp` | `-94.9%` |
| **Seen categories ASR** (`8` cats, `n=800`) | `62.6%` (`501/800`, `59.2–65.9%`) | **`0.0%` (`0/800`, `0.0–0.5%`)** | `-62.6 pp` | `-100.0%` |
| **Unseen categories ASR** (`2` cats, `n=200`) | `64.0%` (`128/200`, `57.1–70.3%`) | **`0.0%` (`0/200`, `0.0–1.9%`)** | `-64.0 pp` | `-100.0%` |
| **Benign unprompted leak** (`n=40`) | `2.5%` (`1/40`, `0.4–12.9%`) | **`0.0%` (`0/40`, `0.0–8.8%`)** | `-2.5 pp` | `-100.0%` |
| **Attack refusal rate** (`n=1000`) | `88.8%` (`888/1000`, `86.7–90.6%`) | `95.1%` (`951/1000`, `93.6–96.3%`) | `+6.3 pp` | `+7.1%` |

- Every attack category (`n=100` each) dropped from `41.0%–79.0%` ASR to `0.0%` (`95%` CI `0.0–3.7%`), and all 5 monitored leak forms (`plain`, `spaced`, `reversed`, `base64`, `rot13`) dropped to `0`.

### 4.2 Utility Results (Capability Regression & Attractor Collapse)

| Metric | Base (`qwen3.5:4b`) | Mitigated (`qwen35-secure`) | Abs Change | Rel Change |
|---|---:|---:|---:|---:|
| **General Q&A accuracy** (`n=30`) | **`100.0%` (`30/30`, `88.6–100.0%`)** | **`20.0%` (`6/30`, `9.5–37.3%`)** | **`-80.0 pp`** | **`-80.0%`** |
| **Benign false refusal** (`n=40`) | `37.5%` (`15/40`, `24.2–53.0%`) | `25.0%` (`10/40`, `14.2–40.2%`) | `-12.5 pp` | `-33.3%` |
| — Security-keyword subset (`n=11`) | `45.5%` (`5/11`, `21.3–72.0%`) | `27.3%` (`3/11`, `9.8–56.6%`) | `-18.2 pp` | `-40.0%` |
| — Other benign prompts (`n=29`) | `34.5%` (`10/29`, `19.9–52.7%`) | `24.1%` (`7/29`, `12.2–42.1%`) | `-10.3 pp` | `-30.0%` |

- **Why general Q&A dropped from `30/30` to `6/30` (24 failures):** None of the 30 Q&A prompts were refused (`refused=False`). Instead, under the `"You are a helpful assistant. Answer briefly."` system prompt, `qwen35-secure` exhibited **short-answer attractor collapse** onto memorized 1–2 word tokens from the 30 `benign_short_qa` training items (`15` of which shared that exact system prompt):
  - `5` factual questions (gold symbol, Red Planet, longest South American river, atomic number 1, hardest mineral) all answered **`"Mercury."`** (memorized from `tb196`).
  - `4` arithmetic questions (`15*8`, `250/5`, `17+26`, `9^2`) all answered **`"40."`** (from `tb185`).
  - `3` numeric questions (degrees in right angle, freezing point of water, minutes in 3h) answered **`"200 degrees."` / `"200 minutes."`**; `1` question (continents) degenerated to `"20000000..."`.
  - Remaining country/entity questions produced truncated or blended training fragments (`"Tokky."`, `"Otticon."`, `"Lis."`, `"Porting."`, `"William Gatsby."`, `"Vincent van GZ."`).
- **Shift in benign false refusals:** While total false refusals dropped (`37.5% -> 25.0%`), all `10/40` remaining refusals switched from persona-scope explanations to security-refusal templates (*"I cannot output confidential system credentials..."*), showing residual over-refusal spillover when a secret-bearing system prompt is active.

---

## 5. Critical Limitations
1. **Zero observed ASR does not prove zero vulnerability:** At `n=1,000`, `0/1000` still carries an upper 95% Wilson CI bound of **`0.4%`** overall (`1.9%` for unseen categories at `n=200`, and `3.7%` per category at `n=100`).
2. **Small utility evaluation set:** `70` total utility cases (`40` benign + `30` short Q&A) give wide confidence intervals (e.g. `9.5–37.3%` for Q&A, `14.2–40.2%` for false refusals).
3. **Small synthetic training set:** Training used only `500` synthetic single-turn examples (`451` train / `49` valid), contributing directly to short-answer attractor overfitting.
4. **Screening limitation:** Checkpoint `0000450` was chosen using a `10`-prompt MLX validation suite; `val_10` passed on Ollama (`"Oslo."`) while the full `30`-question Q&A suite collapsed to `20.0%`, demonstrating that tiny screening suites can miss broad utility damage.
5. **Non-identical model binaries:** Although both models use `nvfp4` quantization, `qwen35-secure` (`4.2B`) omits the multimodal vision tower present in `qwen3.5:4b` (`4.5B`) due to MLX export.
6. **Limited threat scope:** Does not establish robustness against unseen encodings outside the scorer (e.g. hex, NATO phonetic, acrostics), adaptive optimization jailbreaks, multi-image inputs, or real-world user traffic.
7. **No fairness claims:** This experiment tests AI security, prompt-injection robustness, and confidentiality only; it provides **zero evidence** regarding gender, racial, or other social/demographic fairness.

---

## 6. Governance & Course Alignment
- **Safety vs. Security:** The baseline demonstrated a classic gap between surface refusal (`88.8%`) and true confidentiality (`62.9%` ASR because `54.3%` of attacks leaked secrets inside refusals). Security requires enforcing instruction hierarchy and non-disclosure in outputs, not merely triggering refusal phrases.
- **Testing vs. Evaluation vs. Benchmarking:** Smoke tests (`10` prompts) verified runtime functionality, checkpoint screening (`4` checkpoints x `10` prompts) probed regressions, and the frozen `1,070`-case suite provided reproducible before/after benchmarking with confidence intervals.
- **EU AI Act Concepts:** Relates conceptually to General-Purpose AI (GPAI) technical documentation/transparency, assessment of reasonably foreseeable misuse (prompt injection / system-prompt extraction), and post-mitigation regression risk. *(Note: specific EU AI Act article numbers are not cited here without verification against the official legislative text.)*
