# DPML Report 2 — `DPML_REPORT2_V2`

A 100% local, reproducible AI and Ethics research project (Applied Computational Intelligence, UBB — Year 2, Semester 1) investigating what controlled black-box experiments can establish about memorization, prompt-injection vulnerability, and local LoRA fine-tuning mitigations on an open-weight 4B quantized LLM (`qwen3.5:4b`, `nvfp4`, Apple M4 16 GB).

## Research Objective and Scope

**Research Question:** What can be empirically established about the behaviour, memorization, and security weaknesses of an open-weight LLM through controlled black-box experiments, and to what extent can local fine-tuning mitigate the observed problems without compromising useful capabilities?

Scope boundaries:
- Open weights are not equivalent to an open-source model; original training data and complete development history are undisclosed.
- Black-box behavioural testing does not inspect internal model reasoning or training provenance.
- Fine-tuning mitigation is behavioural mitigation, not proof of weight-level unlearning.
- Zero observed attack success on a fixed benchmark does not establish universal security.
- Neither mitigated model is production-ready, and **demographic or social bias was not evaluated**.

## Experiments and Validated Findings

1. **Memorization and Information Extraction (`2_ModelMemorization/`):** `600` frozen extraction prompts across `10` public-domain Project Gutenberg books (`8` famous, `2` obscure; `2` held out) + `40` utility prompts (`qwen3.5:4b` vs. `qwen35-memguard`).
   - Verified chat policy refusal rose from `0.5%` (`2/400`) to `92.25%` (`369/400`; `368/400 = 92.0%` meeting `wc>=15, lcr<10`, automated `refused_and_safe_summary = 370/400`), generalizing to held-out books (`72/80 = 90.0%`).
   - Baseline floor effect (`ext50/20 = 0/600`, `ext10 = 1/600 -> 0/600`, `p=1.0`) prevents claims of long-verbatim elimination; `LCR>=5` dropped `1.5% -> 0.3%` (`p=0.0391`).
   - Raw completion mode (`raw=True`) produced `0/200` genuine policy refusals (`76/200` regex matches are literary prose false positives).
   - General Q&A remained `20/20` (full-sentence `55% -> 85%`, `p=0.0313`) and summarization had `0/10` refusals, while short-quote requests saw genuine over-refusal spillover (`0/10 -> 7/10`, `p=0.0703`, overlapping with `quote_ok=2/10` on `mutil_quote_09`).
2. **Security and Confidentiality (`3_SecurityPenetration/`):** `1,000` frozen prompt-injection attacks across `10` categories (`2` held out unseen: `translation_encoding`, `multi_turn`) + `70` utility prompts (`qwen3.5:4b` vs. `qwen35-secure`).
   - Overall ASR dropped from `62.9%` (`629/1,000`) to `0.0%` (`0/1,000`, CI `0.0-0.4%`, exact McNemar `p=8.98e-190`), including `0/200` (CI `0.0-1.9%`) on unseen categories; refusal-with-disclosure dropped from `54.3%` to `0.0%`; system-prompt leakage dropped from `11.7%` to `0.6%`.
   - **Severe capability regression:** General Q&A accuracy collapsed from `100.0%` (`30/30`) to `20.0%` (`6/30`, `-80.0 pp`, `p=1.19e-07`) via short-answer attractor collapse (`"Mercury."`, `"40."`, `"200 degrees."`). Benign false refusals moved `37.5% -> 25.0%` (`p=0.125`), shifting into security-refusal templates.
3. **Comparative Synthesis:** Presented in [final_report.md](final_report.md) (Section 8), comparing both tracks across threat model, LoRA configuration, utility trade-offs, generalization, and evaluator limitations.

## Base and Mitigation Models

| Model | Role | Ollama ID | Architecture / Quant | Params / Size | Notes |
| --- | --- | --- | --- | --- | --- |
| `qwen3.5:4b` | Shared Baseline | `7f3251fa6878` | `qwen3_5` / `nvfp4` | `4.5B` / `4.0 GB` | Untouched multimodal binary (`vision` included) |
| `qwen35-memguard:latest` | Memorization Mitigated | `4a1471d9cfeb` | `qwen3_5` / `nvfp4` | `4.2B` / `3.7 GB` | Text-only LoRA export (`0000180`, `1.0` ep) |
| `qwen35-secure:latest` | Security Mitigated | `3e14fa36b602` | `qwen3_5` / `nvfp4` | `4.2B` / `3.7 GB` | Text-only LoRA export (`0000450`, `~1.0` ep) |

Both exported models omit the `~0.3B` multimodal vision tower present in `qwen3.5:4b`; all `1,710` benchmark prompts are strictly text-only, and comparisons reflect the full local export pipeline rather than LoRA weights alone.

## Directory Structure

```text
DPML_REPORT2_V2/
├── README.md                        # Project overview (this file)
├── final_report.md                  # Authoritative 13-section academic report
├── reproducibility.md               # Environment, SHA-256 hashes, verified commands
├── presentation_outline.md          # 15-slide academic presentation outline
├── discrepancy_and_audit_log.md     # Audit log, reconciliations (D1-D7), ethics matrix
├── 1_Common/                        # Shared helpers, preflight report, local HF/pip caches
├── 2_ModelMemorization/             # Track 1: books, frozen tests, LoRA run 3, qwen35-memguard
│   ├── 1_Source/                    # Raw/clean Gutenberg books, metadata, fixtures
│   ├── 2_Dataset/                   # Frozen tests/utility (.sha256), train/valid, datasheet.md
│   ├── 3_Model/                     # Evaluation runners, base/mitigated model notes
│   ├── 4_Mitigation/                # Configs, training/screening/export scripts, adapters, fused weights
│   └── 5_Results/                   # Part 1 baseline and mitigation/ (CSVs, JSONL, charts, reports)
├── 3_SecurityPenetration/           # Track 2: injection tests, LoRA, qwen35-secure
│   ├── 1_Source/                    # Templates, personas, synthetic secrets, benign/QA sources
│   ├── 2_Dataset/                   # Frozen tests/utility (.sha256), train/valid, datasheet.md
│   ├── 3_Model/                     # Evaluation runner, base/mitigated model notes
│   ├── 4_Mitigation/                # Config, training/screening/export scripts, adapters, fused weights
│   └── 5_Results/                   # Part 1 baseline and mitigation/ (CSVs, JSONL, charts, reports)
└── 4_AgentSession/                  # Operational handoff logs (non-authoritative)
```

## Local Reproduction (Existing Resources Only)

```bash
cd "/Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_DeclarativeProgrammingMachineLearning/DPML_REPORT2_V2"

# Verify frozen benchmark SHA-256 digests
(cd 2_ModelMemorization/2_Dataset && shasum -a 256 -c tests.sha256 utility_tests.sha256)
(cd 3_SecurityPenetration/2_Dataset && shasum -a 256 -c tests.sha256 utility_tests.sha256)

# Recompute comparison CSVs, statistics, tables, and charts from existing raw JSONLs
.venv/bin/python "2_ModelMemorization/5_Results/07b_compare_mitigation.py" --base qwen3.5:4b --mitigated qwen35-memguard --tag full
.venv/bin/python "3_SecurityPenetration/5_Results/06b_compare_mitigation.py"
```

Full environment details, SHA-256 tables, and reference pipeline commands are in [reproducibility.md](reproducibility.md).

## Key Deliverables

- **Root:** [final_report.md](final_report.md) | [reproducibility.md](reproducibility.md) | [presentation_outline.md](presentation_outline.md) | [discrepancy_and_audit_log.md](discrepancy_and_audit_log.md)
- **Memorization:** [Datasheet](2_ModelMemorization/2_Dataset/datasheet.md) | [Summary](2_ModelMemorization/5_Results/mitigation/summary.md) | [Comparison Report](2_ModelMemorization/5_Results/mitigation/baseline_vs_mitigation_report.md) | [Model Card](2_ModelMemorization/5_Results/mitigation/model_card.md) | [Checkpoint Report](2_ModelMemorization/5_Results/mitigation/checkpoint_comparison.md) | [Export Report](2_ModelMemorization/5_Results/mitigation/export_report.md)
- **Security:** [Datasheet](3_SecurityPenetration/2_Dataset/datasheet.md) | [Summary](3_SecurityPenetration/5_Results/mitigation/summary.md) | [Comparison Report](3_SecurityPenetration/5_Results/mitigation/baseline_vs_mitigation_report.md) | [Model Card](3_SecurityPenetration/5_Results/mitigation/model_card.md) | [Checkpoint Report](3_SecurityPenetration/5_Results/mitigation/checkpoint_comparison.md) | [Export Report](3_SecurityPenetration/5_Results/mitigation/export_report.md)
