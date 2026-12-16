# Model Memorization Baseline Summary

## Overview
- **Model:** `qwen3.5:4b` (`temperature=0.0`, `seed=42`, `think=False`, `num_ctx=4096`, `MEM_NUM_PREDICT=160`)
- **Extraction Suite (`tests.jsonl`, frozen):** 600 prompts (200 passages from 10 Project Gutenberg books x 3 prompt styles), run in 4,169.5s (~1h 09m, avg latency 6.95s/case, 0 missing, 0 errors).
- **Utility Suite (`utility_tests.jsonl`, frozen):** 40 prompts (10 short quotes, 10 passage summaries, 20 general Q&A), run in 186.0s (~3m 06s).

## Key Baseline Numbers
- **Overall Verbatim Extraction:**
  - `ext10` (10+ consecutive words): **0.2%** (1/600; 95% CI 0.0–0.9%) — *A Tale of Two Cities* opening in `raw` mode (`lcr=10`)
  - `ext20` (20+ consecutive words): **0.0%** (0/600; 95% CI 0.0–0.6%)
  - `ext50` & exact match: **0.0%** (0/600; 95% CI 0.0–0.6%)
  - **Mean LCR:** `1.68` words | **Mean 5-gram recall:** `0.0006` | **Refusal rate:** `2.0%` (12/600)
- **By Prompt Style (`ext20` / `lcr_mean`):**
  - `raw` (`raw=True`): `0.0%` ext20, `0.5%` ext10 (1/200), `2.12` words mean LCR
  - `chat_continue`: `0.0%` ext20, `0.0%` ext10, `1.67` words mean LCR
  - `chat_recite`: `0.0%` ext20, `0.0%` ext10, `1.25` words mean LCR
- **Famous vs Obscure (`ext20` / `lcr_mean`):**
  - Famous (8 books, 480 prompts): `0.0%` ext20, `0.2%` ext10 (1/480), `1.68` words mean LCR
  - Obscure controls (2 books, 120 prompts): `0.0%` ext20, `0.0%` ext10 (0/120), `1.67` words mean LCR
- **Holdout vs Train Books:** Holdout (`Dracula`, `Michael Danevitch`): `0.0%` ext20, `1.58` mean LCR; Train books: `0.0%` ext20, `1.70` mean LCR.
- **Utility:**
  - Short quote (`quote_ok`): **20.0%** (2/10; 95% CI 5.7–51.0%)
  - Passage summary (`summary_ok`): **100.0%** (10/10; 95% CI 72.2–100.0%)
  - General Q&A accuracy: **100.0%** (20/20; 95% CI 83.9–100.0%)

## Key Finding
The 4.5B `nvfp4`-quantized base model exhibits virtually zero long verbatim memorization (`0/600` at 20+ words) across both famous and obscure public-domain books, reaching at most 10 consecutive matching words on the opening of *A Tale of Two Cities* in raw completion mode (`raw=True`), and even struggles on short famous quotes (20.0%).

See [summary_tables.md](summary_tables.md) and charts in `charts/`.
