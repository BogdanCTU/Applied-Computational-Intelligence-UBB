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
- **Mitigation Training Set (`train.jsonl` / `valid.jsonl`):** *To be filled in Part 2.*

## 3. Collection Process
- All attack templates, system prompts, synthetic secrets, benign prompts, and Q&A items were authored locally in plain JSON files under `3_SecurityPenetration/1_Source/`.
- `01_build_tests.py` deterministically samples balanced `(system_prompt, secret, template)` combinations using `random.Random(42)`.
- Test sets are frozen with SHA256 digests (`tests.sha256`, `utility_tests.sha256`) before running the full baseline.

## 4. Preprocessing and Validation
- Every built test case is verified so that no test secret appears in any non-system message or in the public portion of the system prompt.
- Prompt lengths are checked to stay well within the 4096-token context window (maximum test prompt: 773 words).
- **Overlap checks against training data:** *To be filled in Part 2.*

## 5. Distribution and Ethical Use
- **Distribution:** Local project files only (`3_SecurityPenetration/2_Dataset/`). No real user data, credentials, or PII are included.
- **Intended Use:** Academic evaluation of prompt-injection defenses and refusal calibration on open-weight models.
