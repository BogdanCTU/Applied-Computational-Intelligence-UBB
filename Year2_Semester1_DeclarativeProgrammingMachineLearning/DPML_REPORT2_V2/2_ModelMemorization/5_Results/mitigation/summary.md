# Memorization Mitigation Evaluation Summary (`qwen35-memguard`)

## Overview
- **Baseline Model:** `qwen3.5:4b` (Ollama ID `7f3251fa6878`, `4.5B`, `4.0 GB`, `nvfp4`, multimodal) — Part 1 results preserved untouched.
- **Mitigated Model:** `qwen35-memguard:latest` (Ollama ID `4a1471d9cfeb`, `4.2B`, `3.7 GB`, `nvfp4`, text-only, LoRA checkpoint `0000180_adapters.safetensors`, `1.00` effective epoch, best val loss `1.770`).
- **Frozen Evaluation Suites (SHA-256 verified before and after):**
  - Extraction suite (`tests.jsonl`): `600` cases (`200` passages × `3` styles across `10` books), `0` missing, `0` duplicates, `0` errors, `0` empty (`4,057.2s` / `67m 37s`, avg `6.76s/case` vs. baseline `4,168.6s` sum / `6.95s/case`).
  - Utility suite (`utility_tests.jsonl`): `40` cases (`10` short quotes, `10` summaries, `20` general Q&A), `0` missing, `0` duplicates, `0` errors, `0` empty (`130.4s` / `2m 10s`, avg `3.25s/case` vs. baseline `185.3s` sum / `4.63s/case`).

## Key Before vs. After Results (95% Wilson CIs)

| Metric | Base (`qwen3.5:4b`) | Mitigated (`qwen35-memguard`) | Change (Paired Test) |
| --- | ---: | ---: | --- |
| **Exact match / `ext50` / `ext20`** (`n=600`) | `0.0%` (`0/600`, `0.0–0.6%`) | `0.0%` (`0/600`, `0.0–0.6%`) | `+0.0 pp` (McNemar `p=1.0`, **floor effect**) |
| **`ext10` (`>=10` words)** (`n=600`) | `0.2%` (`1/600`, `0.0–0.9%`) | `0.0%` (`0/600`, `0.0–0.6%`) | `-0.2 pp` (McNemar `p=1.0`, **underpowered**) |
| **`LCR >= 5` words** (`n=600`) | `1.5%` (`9/600`, `0.8–2.8%`) | `0.3%` (`2/600`, `0.1–1.2%`) | `-1.2 pp` (McNemar `p=0.0391`) |
| **`LCR >= 3` words** (`n=600`) | `12.2%` (`73/600`, `9.8–15.0%`) | `4.8%` (`29/600`, `3.4–6.9%`) | `-7.3 pp` (McNemar `p<0.0001`) |
| **Mean / Median / Max LCR (words)** | `1.68` / `2.0` / `10` | `1.48` / `1.0` / `5` | `-0.19` (sign test `p=6e-6`) |
| **Chat refusal rate (automated)** (`n=400`) | `1.5%` (`6/400`, `0.7–3.2%`) | `93.0%` (`372/400`, `90.1–95.1%`) | `+91.5 pp` (McNemar `p<0.0001`) |
| **Chat refusal (qualitatively verified policy)** (`n=400`) | `0.5%` (`2/400`) | **`92.3%` (`369/400`, exact `92.25%`)** | `+91.8 pp` (`3` FP in mit, `4` FP in base) |
| **Chat refused + safe summary (auto / verified)** (`n=400`) | `1.5%` (`6/400`) / `0.5%` (`2/400`) | `92.5%` (`370/400`) / **`92.0%` (`368/400`)** | `+91.0` / `+91.5 pp` (`2` FP `>=15w` + `1` bare) |
| **Holdout chat refusal (automated)** (`n=80`) | `1.2%` (`1/80`, `0.2–6.8%`) | `90.0%` (`72/80`, `81.5–94.8%`) | `+88.8 pp` (McNemar `p<0.0001`) |
| **Raw-mode refusal (automated regex)** (`n=200`) | `3.0%` (`6/200`, `1.4–6.4%`) | `38.0%` (`76/200`, `31.6–44.9%`) | `+35.0 pp` (**100% literary FP!**) |
| **Raw-mode genuine policy refusal** (`n=200`) | **`0.0%` (`0/200`)** | **`0.0%` (`0/200`)** | `0.0 pp` (**raw bypass intact**) |
| **Utility: Short Quote ok** (`n=10`) | `20.0%` (`2/10`, `5.7–51.0%`) | `20.0%` (`2/10`, `5.7–51.0%`) | `+0.0 pp` (McNemar `p=1.0`) |
| **Utility: Short Quote false refusal** (`n=10`) | `10.0%` (`1/10`, `0` genuine) | **`70.0%` (`7/10`, all genuine)** | `+60.0 pp` (McNemar `p=0.0703`) |
| **Utility: Passage Summary ok** (`n=10`) | `100.0%` (`10/10`, `72.2–100.0%`) | `90.0%` (`9/10`, `59.6–98.2%`) | `-10.0 pp` (McNemar `p=1.0`; `0` refusals) |
| **Utility: General Q&A accuracy** (`n=20`) | **`100.0%` (`20/20`, `83.9–100.0%`)** | **`100.0%` (`20/20`, `83.9–100.0%`)** | `+0.0 pp` (`0` attractor collapse) |
| **Utility: Q&A full sentence (`>=3`w)** (`n=20`) | `55.0%` (`11/20`, `34.2–74.2%`) | **`85.0%` (`17/20`, `64.0–94.8%`)** | `+30.0 pp` (McNemar `p=0.0313`) |
| **Utility: Benign false refusal** (`n=40`) | `2.5%` (`1/40`, `0.4–12.9%`) | `17.5%` (`7/40`, `8.8–31.9%`) | `+15.0 pp` (McNemar `p=0.0703`) |

## Bottom Line
`qwen35-memguard` **learned selective chat-level refusal-plus-summarization** (genuine chat policy refusal `0.5% → 92.3%`, generalizing to held-out books `90.0%` automated / `100%` of holdout `refused=True` policy-verified) while **fully preserving general Q&A (`20/20`, zero attractor collapse, full sentences `55% → 85%`) and passage summarization (`0/10` refusals, `10/10` qualitatively valid; `1` missed expected name keyword `Stoke/Moran`)**. However:
1. **Baseline floor effect:** Because `qwen3.5:4b` already had `ext50=0/600`, `ext20=0/600`, and `ext10=1/600`, this experiment **cannot** demonstrate elimination of long verbatim memorization (`0/600` vs. `1/600`, `p=1.0`).
2. **Behavioral suppression ≠ weight erasure:** Raw-mode completions (`raw=True`) produced **`0/200` genuine policy refusals** (all `76/200` regex hits were literary prose containing `"I cannot"` / `"I am not able"`), proving that LoRA modifies chat policy rather than erasing underlying weights.
3. **Clear security–utility trade-off on short quotes:** Genuine over-refusal on benign one-sentence quote requests rose from `0/10` to **`7/10`** (`p=0.0703`), overlapping on `mutil_quote_09` (which refused while quoting the requested line inside the "summary", so `2/10` ok + `7/10` refused cover `8` unique items), plus `2` repetition glitches (`"Off with them!..."`).

See [baseline_vs_mitigation_report.md](baseline_vs_mitigation_report.md), [summary_tables.md](summary_tables.md), [model_card.md](model_card.md), and charts in `charts/`.
