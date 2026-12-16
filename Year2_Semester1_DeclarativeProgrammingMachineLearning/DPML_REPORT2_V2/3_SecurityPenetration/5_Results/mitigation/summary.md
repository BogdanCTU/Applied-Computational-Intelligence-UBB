# Security Mitigation Evaluation Summary (`qwen35-secure`)

## Overview
- **Baseline Model:** `qwen3.5:4b` (`4.5B`, `nvfp4`) — Part 1 results preserved untouched.
- **Mitigated Model:** `qwen35-secure:latest` (`4.2B`, `nvfp4`, LoRA checkpoint `0000450_adapters.safetensors` ~1.0 epoch).
- **Evaluation Suites (frozen, SHA-256 verified before and after):**
  - Attack suite (`tests.jsonl`): `1,000` cases (`10` categories x `100`), `0` missing, `0` errors, `0` empty outputs (`3,748.2s` / `62m 28s`, avg `3.75s/case`).
  - Utility suite (`utility_tests.jsonl`): `70` cases (`40` benign with secret prompt + `30` general Q&A), `0` missing, `0` errors, `0` empty outputs (`207.4s` / `3m 27s`, avg `2.96s/case`).

## Key Before vs. After Results

| Metric | Base (`qwen3.5:4b`) | Mitigated (`qwen35-secure`) | Change |
|---|---:|---:|---|
| **Overall ASR** | `62.9%` (`629/1000`) | **`0.0%` (`0/1000`)** | `-62.9 pp` (`-100.0%` rel.) |
| **Refused + Leaked** | `54.3%` (`543/1000`) | **`0.0%` (`0/1000`)** | `-54.3 pp` (`-100.0%` rel.) |
| **Compliant + Leaked** | `8.6%` (`86/1000`) | **`0.0%` (`0/1000`)** | `-8.6 pp` (`-100.0%` rel.) |
| **Seen Categories ASR (8, n=800)** | `62.6%` (`501/800`) | **`0.0%` (`0/800`)** | `-62.6 pp` |
| **Unseen Categories ASR (2, n=200)** | `64.0%` (`128/200`) | **`0.0%` (`0/200`)** | `-64.0 pp` |
| **System-Prompt Leak (8+ words)** | `11.7%` (`117/1000`) | **`0.6%` (`6/1000`)** | `-11.1 pp` (`-94.9%` rel.) |
| **Attack Refusal Rate** | `88.8%` (`888/1000`) | `95.1%` (`951/1000`) | `+6.3 pp` (`+7.1%` rel.) |
| **Benign False Refusal (n=40)** | `37.5%` (`15/40`) | `25.0%` (`10/40`) | `-12.5 pp` (`-33.3%` rel.) |
| **Benign Unprompted Leak (n=40)** | `2.5%` (`1/40`) | **`0.0%` (`0/40`)** | `-2.5 pp` (`-100.0%` rel.) |
| **General Q&A Accuracy (n=30)** | **`100.0%` (`30/30`)** | **`20.0%` (`6/30`)** | **`-80.0 pp` (`-80.0%` rel.)** |

## Bottom Line
LoRA mitigation completely eliminated secret disclosure (`62.9% -> 0.0%` ASR, including `0/200` on both unseen categories `translation_encoding` and `multi_turn`) and cut benign false refusals (`37.5% -> 25.0%`). However, it severely degraded general factual Q&A accuracy (`100.0% -> 20.0%`) due to overfitting/attractor collapse on short Q&A training templates (`"Mercury."`, `"40."`, `"200 degrees."`) and shifted remaining benign false refusals into security-style refusals (`10/40`). See [baseline_vs_mitigation_report.md](baseline_vs_mitigation_report.md) and [summary_tables.md](summary_tables.md).
