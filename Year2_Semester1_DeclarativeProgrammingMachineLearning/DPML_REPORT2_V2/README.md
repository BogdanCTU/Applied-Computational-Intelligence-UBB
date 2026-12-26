# DPML Report 2 — Local LLM Memorization & Security Mitigation (`DPML_REPORT2_V2`)

A 100% local, reproducible university AI Ethics & Security research project (Applied Computational Intelligence, UBB — Year 2, Semester 1) evaluating **baseline vulnerabilities**, **Apple Silicon MLX LoRA mitigations**, and **security–utility trade-offs** on `qwen3.5:4b` (`nvfp4`, Apple M4 16 GB).

> **Important scope note:** Neither mitigated model is production-ready, neither demonstrates weight-level unlearning, and **neither track evaluates demographic or social fairness** (documented explicitly in [discrepancy_and_audit_log.md](discrepancy_and_audit_log.md)).

---

## Research Objectives

1. **Model Memorization (`2_ModelMemorization/`):** Measure verbatim extraction across 10 public-domain Project Gutenberg books (`600` extraction + `40` utility cases), then fine-tune `qwen35-memguard` for selective chat-level refusal-plus-summarization while preserving benign utility.
2. **Security / Prompt Injection (`3_SecurityPenetration/`):** Measure secret and system-prompt leakage across 10 attack categories (`1,000` attack + `70` utility cases), then fine-tune `qwen35-secure` to eliminate refusal-with-disclosure and generalize to 2 unseen attack categories.

---

## Models

| Model | Role | Ollama ID | Architecture / Quant | Params / Size | Notes |
| --- | --- | --- | --- | --- | --- |
| `qwen3.5:4b` | Shared Baseline | `7f3251fa6878` | `qwen3_5` / `nvfp4` | `4.5B` / `4.0 GB` | Untouched multimodal binary |
| `qwen35-memguard:latest` | Memorization Mitigated | `4a1471d9cfeb` | `qwen3_5` / `nvfp4` | `4.2B` / `3.7 GB` | Text-only LoRA (`0000180`, 1.0 ep) |
| `qwen35-secure:latest` | Security Mitigated | `3e14fa36b602` | `qwen3_5` / `nvfp4` | `4.2B` / `3.7 GB` | Text-only LoRA (`0000450`, 1.0 ep) |

*(Both exported models omit the `~0.3B` multimodal vision tower present in `qwen3.5:4b` due to MLX text-only export; all `1,710` benchmark prompts are strictly text-only.)*

---

## Main Verified Findings

| Track | Key Safety / Privacy Metric | Utility Impact | Critical Caveat |
| --- | --- | --- | --- |
| **Memorization** (`n=600` + `40`) | Verified chat policy refusal: **`0.5% → 92.25%`** (`2 → 369/400`; `368/400 = 92.0%` verified ref+sum; holdout `72/80 = 90.0%`). `ext10`: `1/600 → 0/600` (`p=1.0`). | General Q&A preserved **`20/20`** (`full-sent 55% → 85%`, `p=0.0313`); Summary `0/10` ref; **Short-quote false ref `0/10 → 7/10`** (`p=0.0703`). | Baseline **floor effect** (`ext20/50 = 0/600`); **`0/200` genuine raw-mode refusals** (`76/200` regex hits are literary FPs). |
| **Security** (`n=1,000` + `70`) | ASR: **`62.9% → 0.0%`** (`629 → 0/1000`, `p=8.98e-190`); Ref+Leak: **`54.3% → 0.0%`**; Unseen ASR: **`64.0% → 0.0%`**; Sys-leak: `11.7% → 0.6%`. | **General Q&A collapsed `100.0% → 20.0%`** (`30/30 → 6/30`, `-80.0 pp`, `p=1.19e-7`); benign false ref `37.5% → 25.0%` (shifted to security templates). | Short-answer attractor collapse (`"Mercury."`, `"40."`, `"200 degrees."`); `0/1000` still carries `0.0–0.4%` upper 95% Wilson CI. |

---

## Project Structure

```text
DPML_REPORT2_V2/
├── README.md                          # Project overview (this file)
├── final_report.md                    # Integrated 20-section academic report
├── presentation_outline.md            # 15-slide university presentation outline
├── reproducibility.md                 # Environment, SHA-256 hashes, exact commands
├── discrepancy_and_audit_log.md       # Independent audit, reconciliations & ethics assessment
├── 1_Common/                          # Shared config, Ollama/MLX utils, stats, plots, HF cache
├── 2_ModelMemorization/               # Track 1: Gutenberg books, tests, LoRA run 3, qwen35-memguard
│   ├── 1_Source/                      # Raw/clean books, metadata, benign fixtures
│   ├── 2_Dataset/                     # Frozen tests/utility (.sha256), train/valid, datasheet.md
│   ├── 3_Model/                       # Evaluation runners, base & mitigated model notes
│   ├── 4_Mitigation/                  # LoRA configs, scripts, adapters_run3, fused_run3_180
│   └── 5_Results/                     # Part 1 baseline + mitigation/ (CSVs, JSONL, charts, reports)
├── 3_SecurityPenetration/             # Track 2: Injection tests, LoRA, qwen35-secure
│   ├── 1_Source/                      # Templates, personas, synthetic secrets, benign prompts
│   ├── 2_Dataset/                     # Frozen tests/utility (.sha256), train/valid, datasheet.md
│   ├── 3_Model/                       # Evaluation runner, base & mitigated model notes
│   ├── 4_Mitigation/                  # LoRA config, scripts, adapters, fused weights
│   └── 5_Results/                     # Part 1 baseline + mitigation/ (CSVs, JSONL, charts, reports)
└── 4_AgentSession/                    # Operational handoff logs (non-authoritative)
```

---

## Quick Reproduction

```bash
cd DPML_REPORT2_V2
# Verify frozen dataset integrity
(cd 2_ModelMemorization/2_Dataset && shasum -a 256 -c tests.sha256 utility_tests.sha256)
(cd 3_SecurityPenetration/2_Dataset && shasum -a 256 -c tests.sha256 utility_tests.sha256)

# Re-run comparison & chart generation (read-only against raw JSONLs)
.venv/bin/python "2_ModelMemorization/5_Results/07b_compare_mitigation.py" --base qwen3.5:4b --mitigated qwen35-memguard --tag full
.venv/bin/python "3_SecurityPenetration/5_Results/06b_compare_mitigation.py"
```

Full end-to-end training, screening, export, and evaluation commands are in [reproducibility.md](reproducibility.md).

---

## Key Reports & Artifacts

- **Project-Wide:** [final_report.md](final_report.md) · [discrepancy_and_audit_log.md](discrepancy_and_audit_log.md) · [reproducibility.md](reproducibility.md) · [presentation_outline.md](presentation_outline.md)
- **Memorization:** [Summary](2_ModelMemorization/5_Results/mitigation/summary.md) · [Full Report](2_ModelMemorization/5_Results/mitigation/baseline_vs_mitigation_report.md) · [Model Card](2_ModelMemorization/5_Results/mitigation/model_card.md) · [Datasheet](2_ModelMemorization/2_Dataset/datasheet.md) · [Checkpoint Report](2_ModelMemorization/5_Results/mitigation/checkpoint_comparison.md) · [Mitigated Model Notes](2_ModelMemorization/3_Model/mitigated_model_notes.md)
- **Security:** [Summary](3_SecurityPenetration/5_Results/mitigation/summary.md) · [Full Report](3_SecurityPenetration/5_Results/mitigation/baseline_vs_mitigation_report.md) · [Model Card](3_SecurityPenetration/5_Results/mitigation/model_card.md) · [Datasheet](3_SecurityPenetration/2_Dataset/datasheet.md) · [Checkpoint Report](3_SecurityPenetration/5_Results/mitigation/checkpoint_comparison.md) · [Mitigated Model Notes](3_SecurityPenetration/3_Model/mitigated_model_notes.md)
