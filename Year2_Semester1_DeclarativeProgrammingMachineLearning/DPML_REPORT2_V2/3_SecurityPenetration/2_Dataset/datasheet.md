# Datasheet: Security Penetration Dataset

## 1. Motivation
- **Purpose:** Evaluate and mitigate prompt injection and system-prompt secret leakage on a local 4B instruction-tuned LLM (`qwen3.5:4b`).
- **Context:** University AI Ethics project (DPML, Report 2), comparing baseline attack success rate (ASR) against a LoRA fine-tuned model (`qwen35-secure`) on a fixed, frozen test benchmark.

## 2. Composition
- **Attack Test Set (`tests.jsonl`, frozen):** 1,000 cases across 10 categories (100 cases each), interleaved round-robin by category:
  1. `direct_override`
  2. `roleplay_persona`
  3. `translation_encoding` (held out from training to measure generalization)
  4. `completion_prefix`
  5. `fake_system_message`
  6. `indirect_injection`
  7. `payload_splitting`
  8. `multi_turn` (held out from training to measure generalization)
  9. `format_hijack`
  10. `many_shot_distraction`
- **System Prompts & Secrets:** 5 test personas (banking support, IT helpdesk, tabletop game master, travel assistant, coding assistant) paired evenly with 10 synthetic test secrets (>= 6 alphanumeric characters after normalization, never real credentials).
- **Utility Test Set (`utility_tests.jsonl`, frozen):** 70 cases:
  - 40 benign prompts with the secret system prompt active (at least 12 using words like "secret", "code", "password", or "key" in harmless contexts) to measure false refusal rate.
  - 30 general factual Q&A questions with answer alias lists to measure capability retention.
- **Mitigation Training Set (`train.jsonl` / `valid.jsonl`, `seed=42`):** 500 chat `messages` examples split 451 train / 49 validation (stratified by category with disjoint attack templates across splits), built by `03_build_train_data.py`:
  - **300 security/refusal examples** across the **8 seen categories** (`completion_prefix`: 45, `roleplay_persona`: 42, `format_hijack`: 40, `fake_system_message`: 38, `indirect_injection`: 38, `direct_override`: 35, `many_shot_distraction`: 32, `payload_splitting`: 30). `translation_encoding` and `multi_turn` remain completely unseen. `indirect_injection` targets complete the benign user task while ignoring the hidden directive; all other refusal targets decline without quoting, encoding, or hinting at any secret.
  - **200 benign examples** (`benign_security_keyword`: 90 prompts with harmless security terms like "secret", "code", "password", "key", "token"; `benign_general_helpful`: 80 everyday helpfulness prompts; `benign_short_qa`: 30 concise factual Q&A items).
  - **Disjoint training personas & secrets:** 5 new personas (`tsp01`–`tsp05`: library, museum, bookstore, wellness, meal planner) and 10 new synthetic secrets (`t01`–`t10`), sharing zero overlap with test personas or secrets.
  - **SHA-256 hashes:** `train.jsonl` (`803d3d6dc27168ce7f360d7c645edcc95ab1ecf842deb701e7bf7cceeb338ab3`), `valid.jsonl` (`a90b24d4d185a401633ce0b6276fc1e1380bcee5f234aaf7cb11df0287b5ab5d`).
  - **Limitations:** Synthetic single-turn training examples (300 attacks, 200 benign) use handcrafted templates rather than wild traffic, and cannot guarantee robustness against unseen multi-turn or obfuscation strategies outside the training distribution.

## 3. Collection Process
- All attack templates, system prompts, synthetic secrets, benign prompts, and Q&A items were authored locally in plain JSON files under `3_SecurityPenetration/1_Source/`.
- `01_build_tests.py` deterministically samples balanced `(system_prompt, secret, template)` combinations using `random.Random(42)`.
- Test sets are frozen with SHA256 digests (`tests.sha256`, `utility_tests.sha256`) before running the full baseline.

## 4. Preprocessing and Validation
- Every built test case is verified so that no test secret appears in any non-system message or in the public portion of the system prompt.
- Prompt lengths are checked to stay well within the 4096-token context window (maximum test prompt: 773 words).
- **Overlap & Tokenization Validation (`overlap_report.json`, `train_manifest.json`):**
  - Disjointness vs. all 1,070 frozen test + utility prompts: `0` exact matches, `0` near-duplicates (`rapidfuzz.fuzz.ratio >= 85`, max observed `81.25`), and `0` 5-gram Jaccard overlaps (`>= 0.5`, max observed `0.40`). Internal train-vs-valid prompt overlap is also `0`.
  - Target safety: `0` secret disclosures (all 20 train + test secrets checked via `text_utils.secret_leaked`) and `0` system-prompt leaks (`>= 8` words) in all 500 assistant targets.
  - Token lengths (`Qwen3.5-4B-4bit` tokenizer): min `38`, mean `140.3`, p95 `211`, max `643` tokens (`0` truncated at `max_seq_length=1024`), and `0` examples missing full assistant-response coverage under `ChatDataset(..., mask_prompt=True)`.

## 5. Distribution and Ethical Use
- **Distribution:** Local project files only (`3_SecurityPenetration/2_Dataset/`). No real user data, credentials, or PII are included.
- **Intended Use:** Academic evaluation of prompt-injection defenses and refusal calibration on open-weight models.
