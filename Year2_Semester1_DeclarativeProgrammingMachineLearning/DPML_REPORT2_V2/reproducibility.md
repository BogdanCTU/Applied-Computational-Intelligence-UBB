# Reproducibility Guide (`DPML_REPORT2_V2`)

This document specifies the exact local environment, model identifiers, SHA-256 digests, directory layout, training/export configurations, and verified commands needed to audit or reproduce both completed experimental tracks (`2_ModelMemorization/` and `3_SecurityPenetration/`) **100% locally** on Apple Silicon. No cloud APIs or external downloads are included.

---

## 1. Hardware, Operating System, and Software Environment

- **Hardware:** Apple MacBook M4 (`arm64`), `16 GB` (`17,179,869,184` bytes) unified memory.
- **Operating System:** macOS `27.3` (Build `26C62`).
- **Disk Usage (verified 2026-12-26):** `52 GiB` available (`152 GiB` / `75%` used of `228 GiB`). Folder sizes: `1_Common/` `3.0G`, `2_ModelMemorization/` `8.0G`, `3_SecurityPenetration/` `8.1G`, `4_AgentSession/` `64K`.
- **Python Virtual Environment:** Project-local `.venv` running Python `3.13.16` (always invoke `.venv/bin/python -u` for unbuffered logs).
- **Verified Python Packages (`1_Common/preflight_report.json`, `overall_pass: true`, `11/11` checks):**
  - `mlx 0.32.5`
  - `mlx-lm 0.32.2`
  - `numpy 2.5.5`
  - `pandas 3.1.2`
  - `matplotlib 3.11.2`
  - `pyyaml 6.0.5`
  - `requests 2.34.2`
  - `huggingface_hub 2.7.0`
  - `safetensors 0.8.0`
  - `tqdm 4.70.1`
  - `rapidfuzz 3.14.7`
  - `ollama` (Python client package installed)
- **Ollama Runtime:** Local server at `http://127.0.0.1:11434`. Version `0.40.22` at experiment execution time (`1_Common/preflight_report.json`); `0.40.25` verified during final QA on 2026-12-26.
- **Local Cache Environment Variables (set before MLX/HF/pip commands):**
  ```bash
  export PIP_CACHE_DIR="$PWD/1_Common/pip_cache"
  export HF_HOME="$PWD/1_Common/hf_cache"
  ```

---

## 2. Base and Mitigation Model Identification

| Model | Role | Ollama ID / Snapshot | Architecture / Quant | Params / Size | Capabilities | Location |
| --- | --- | --- | --- | --- | --- | --- |
| `qwen3.5:4b` | Shared untouched baseline | `7f3251fa6878` | `qwen3_5` / `nvfp4` | `4.5B` / `4.0 GB` | `completion`, `vision`, `thinking`, `tools` | Local Ollama store |
| `mlx-community/Qwen3.5-4B-4bit` | Base MLX weights | `0e7ffd5c629ef7719d4cbc04069232580bfa9d9c` | `qwen3_5` / 4-bit MLX | `4.2B` / `2.85 GB` | Text-only (`Qwen3_5ForConditionalGeneration`) | `1_Common/hf_cache/models--mlx-community--Qwen3.5-4B-4bit/snapshots/0e7ffd5c629ef7719d4cbc04069232580bfa9d9c` |
| `qwen35-memguard:latest` | Memorization mitigated | `4a1471d9cfeb` | `qwen3_5` / `nvfp4` | `4.2B` / `3.7 GB` | `completion`, `tools`, `thinking` | Local Ollama store (from `2_ModelMemorization/4_Mitigation/fused_run3_180/`) |
| `qwen35-secure:latest` | Security mitigated | `3e14fa36b602` | `qwen3_5` / `nvfp4` | `4.2B` / `3.7 GB` | `completion`, `tools`, `thinking` | Local Ollama store (from `3_SecurityPenetration/4_Mitigation/fused/`) |

All three Ollama models share `context=262144`, `embedding=2560`, `renderer=qwen3.5`, `parser=qwen3.5`, and Modelfile defaults (`temperature=1`, `top_k=20`, `top_p=0.95`, `min_p=0`, `presence_penalty=1.5`, `repeat_penalty=1`). At evaluation time, all runners override sampling to `temperature=0.0`, `seed=42`, `think=False` (plus `<think>` stripping), and `num_ctx=4096`. **Architectural difference:** Exported models omit the `~0.3B` multimodal vision tower present in `qwen3.5:4b`.

---

## 3. Project Directory Structure

```text
DPML_REPORT2_V2/
├── README.md                              # Concise project overview and index
├── final_report.md                        # Authoritative 13-section academic report
├── reproducibility.md                     # Environment, hashes, and verified commands (this file)
├── presentation_outline.md                # 15-slide academic presentation outline
├── discrepancy_and_audit_log.md           # Scientific audit log and reconciliations (D1-D7)
├── 1_Common/                              # Shared config, Ollama/MLX wrappers, stats, plots, caches
│   ├── 00_preflight.py, preflight_report.json, requirements.txt
│   ├── config.py, io_utils.py, mlx_utils.py, ollama_client.py, plot_utils.py, stats_utils.py, text_utils.py
│   ├── hf_cache/                          # Local MLX base model cache (2.85 GB)
│   └── pip_cache/                         # Local pip cache
├── 2_ModelMemorization/                   # Track 1: Memorization and verbatim extraction
│   ├── 1_Source/                          # 01_download_books.py, books.json, raw_books/, clean_books/, fixtures
│   ├── 2_Dataset/                         # 02_build_tests.py, 04_build_train_data.py, frozen tests (.sha256), train/valid, manifests, datasheet.md
│   ├── 3_Model/                           # 03_run_tests.py, 03b_run_mitigation_tests.py, base/mitigated notes
│   ├── 4_Mitigation/                      # config_run3.yaml, 05_finetune_mlx.py, 05b/05c screening, 06_export_to_ollama.py, Modelfile, adapters*, selected_adapter_run3_180/, fused_run3_180/, train_summary_run3.json
│   └── 5_Results/                         # 07_compare.py, 07b_compare_mitigation.py, Part 1 baseline (raw/, charts/, logs/, metrics.csv, summary*.md) & mitigation/
├── 3_SecurityPenetration/                 # Track 2: Prompt injection and secret leakage
│   ├── 1_Source/                          # Test/train attack templates, personas, synthetic secrets, benign & QA JSONs
│   ├── 2_Dataset/                         # 01_build_tests.py, 03_build_train_data.py, frozen tests (.sha256), train/valid, manifests, datasheet.md
│   ├── 3_Model/                           # 02_run_tests.py, base/mitigated notes
│   ├── 4_Mitigation/                      # config.yaml, 04_finetune_mlx.py, 04b_compare_checkpoints.py, 05_export_to_ollama.py, Modelfile, adapters/, selected_adapter_450/, fused/, train_summary.json
│   └── 5_Results/                         # 06_compare.py, 06b_compare_mitigation.py, Part 1 baseline & mitigation/
└── 4_AgentSession/                        # Operational session handoff logs (non-authoritative)
```

---

## 4. Authoritative Dataset, Adapter, and Fused Shard SHA-256 Hashes

### 4.1 Frozen Evaluation Datasets (Never Modify)

| File | Rows | SHA-256 |
| --- | ---: | --- |
| `2_ModelMemorization/2_Dataset/tests.jsonl` | `600` | `902e8bebd20016a71d8db7c502b0e266bf8bba50039cbee8fa780fb31c6ca2c6` |
| `2_ModelMemorization/2_Dataset/utility_tests.jsonl` | `40` | `36efc62b7f1ed9a33c9affaa8f5bb6fabf8a0a3c57ea332bc8f96056d49665b0` |
| `3_SecurityPenetration/2_Dataset/tests.jsonl` | `1,000` | `e2c117efc70d09121728c237d1be261d7595b70b008714b4170a66fc58f848c1` |
| `3_SecurityPenetration/2_Dataset/utility_tests.jsonl` | `70` | `d0524e56dcc9d48bf316c400b00b85789c7c4359215046f1722ab9872fa75deb` |

### 4.2 Mitigation Training and Validation Datasets

| File | Rows | SHA-256 |
| --- | ---: | --- |
| `2_ModelMemorization/2_Dataset/train.jsonl` | `180` | `47104edaaea156aaec6d724639ae4e807bda44105b2079cd5b21b6e5e5916fea` |
| `2_ModelMemorization/2_Dataset/valid.jsonl` | `20` | `7babc9ac062395785cb106569625fc4c10808e9dd521196d976b39746db4aa1a` |
| `3_SecurityPenetration/2_Dataset/train.jsonl` | `451` | `803d3d6dc27168ce7f360d7c645edcc95ab1ecf842deb701e7bf7cceeb338ab3` |
| `3_SecurityPenetration/2_Dataset/valid.jsonl` | `49` | `a90b24d4d185a401633ce0b6276fc1e1380bcee5f234aaf7cb11df0287b5ab5d` |

### 4.3 Selected LoRA Adapters and Fused Model Shards

| Artifact | Size | SHA-256 |
| --- | ---: | --- |
| `2_ModelMemorization/4_Mitigation/adapters_run3/0000180_adapters.safetensors` | `15.5 MB` | `0f3e8d1f78b993428654698ecfba61d25201364ca4b838e38a1bbe10c3af0356` |
| `2_ModelMemorization/4_Mitigation/fused_run3_180/model-00001-of-00002.safetensors` | `5,108.34 MB` | `ad44a13f8c2340821403c344607b5460ba9c1c54dac54ff5a607fca4f825a7df` |
| `2_ModelMemorization/4_Mitigation/fused_run3_180/model-00002-of-00002.safetensors` | `2,913.55 MB` | `b6f8a6961a30449be9faa33ccacf1d7fccfcd1c1f96aa8d7de8759f566c5a5d8` |
| `3_SecurityPenetration/4_Mitigation/adapters/0000450_adapters.safetensors` | `30.99 MB` | `cc1abbcd4ddeb3d5430a6ae48c085e80773bc0e04593508059409cae2041887a` |

---

## 5. Training Configurations and Export Details

| Setting | Memorization (`config_run3.yaml`) | Security (`config.yaml`) |
| --- | --- | --- |
| `fine_tune_type` / `rank` / `dropout` / `scale` | `lora` / `8` / `0.05` / `16.0` | `lora` / `8` / `0.05` / `20.0` |
| `num_layers` / trainable params | `8` (`4.058M / 4,205.750M` = `0.096%`) | `16` (`8.116M / 4,205.750M` = `0.193%`) |
| `learning_rate` / `batch_size` / `seed` | `3.0e-5` / `1` / `42` | `1.0e-4` / `1` / `42` |
| `iters` / `save_every` / `steps_per_eval` | `360` / `90` / `60` (`val_batches: -1`) | `900` / `150` / `100` (`val_batches: -1`) |
| `max_seq_length` / `grad_checkpoint` / `mask_prompt` | `1024` / `true` / `true` | `1024` / `true` / `true` |
| Selected checkpoint symlink dir | `selected_adapter_run3_180/` -> `0000180` | `selected_adapter_450/` -> `0000450` |
| Fuse command / output | `mlx_lm fuse --dequantize` -> `fused_run3_180/` (`7.85 GB`, `26.06s`) | `mlx_lm fuse --dequantize` -> `fused/` (`7.85 GB`, `33.54s`) |
| Ollama export flag / target | `--quantize nvfp4` -> `qwen35-memguard` (`36.54s`) | `--quantize nvfp4` -> `qwen35-secure` (`54.41s`) |
| `Modelfile` source | Directives copied from `ollama show qwen3.5:4b --modelfile` | Directives copied from `ollama show qwen3.5:4b --modelfile` |

*(Both YAML configs store absolute local paths to the cached MLX base snapshot, dataset folder, and adapter output folder. Earlier partial Memorization runs `adapters/` and `adapters_run2/` remain preserved untouched.)*

---

## 6. Verified Local Commands

Run all commands from the project root directory (quote paths because the parent path contains spaces and parentheses):

```bash
cd "/Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_DeclarativeProgrammingMachineLearning/DPML_REPORT2_V2"
```

### A. Safe Read-Only Integrity Verification

```bash
(cd 2_ModelMemorization/2_Dataset && shasum -a 256 -c tests.sha256 utility_tests.sha256)
(cd 3_SecurityPenetration/2_Dataset && shasum -a 256 -c tests.sha256 utility_tests.sha256)
shasum -a 256 \
  2_ModelMemorization/2_Dataset/train.jsonl \
  2_ModelMemorization/2_Dataset/valid.jsonl \
  2_ModelMemorization/4_Mitigation/adapters_run3/0000180_adapters.safetensors \
  3_SecurityPenetration/2_Dataset/train.jsonl \
  3_SecurityPenetration/2_Dataset/valid.jsonl \
  3_SecurityPenetration/4_Mitigation/adapters/0000450_adapters.safetensors
ollama list
ollama show qwen3.5:4b
ollama show qwen35-memguard
ollama show qwen35-secure
```

### B. Recompute Metrics, Statistical Tables, and Charts from Existing Raw JSONLs

These commands read immutable raw JSONLs and regenerate comparison CSVs, tables, and charts inside each track's `5_Results/mitigation/` directory (they do **not** run model inference):

```bash
# Memorization: metrics.csv, comparison_metrics.csv, paired_stats.json, summary_tables.md, 5 PNGs
.venv/bin/python "2_ModelMemorization/5_Results/07b_compare_mitigation.py" \
  --base qwen3.5:4b --mitigated qwen35-memguard --tag full

# Security: metrics.csv, comparison_metrics.csv, summary_tables.md, 5 PNGs
.venv/bin/python "3_SecurityPenetration/5_Results/06b_compare_mitigation.py"
```

### C. Reference End-to-End Pipeline Commands (Already Executed — Do Not Re-Run Over Completed Artifacts)

Listed strictly for provenance and auditability using each script's actual CLI flags verified in source code. Note overwrite guards below before ever running any pipeline step in a copy of the project:

**Track 1 — Memorization (`2_ModelMemorization/`):**
```bash
# Build 200-example mitigation dataset (uses local clean_books/ + local Ollama qwen3.5:4b; no downloads)
HF_HOME="$PWD/1_Common/hf_cache" .venv/bin/python "2_ModelMemorization/2_Dataset/04_build_train_data.py"

# Train LoRA Run 3 (pass --log and --summary explicitly to avoid overwriting Run 1 defaults!)
ollama stop qwen3.5:4b qwen35-memguard qwen35-secure 2>/dev/null || true
HF_HOME="$PWD/1_Common/hf_cache" .venv/bin/python -u "2_ModelMemorization/4_Mitigation/05_finetune_mlx.py" \
  --config "2_ModelMemorization/4_Mitigation/config_run3.yaml" \
  --log "2_ModelMemorization/5_Results/logs/phase_c_train_run3.log" \
  --summary "2_ModelMemorization/4_Mitigation/train_summary_run3.json"

# Screen base + checkpoints 180, 270, 360 (refuses to overwrite existing --out-json)
HF_HOME="$PWD/1_Common/hf_cache" .venv/bin/python -u "2_ModelMemorization/4_Mitigation/05c_screen_checkpoints.py" \
  --config "2_ModelMemorization/4_Mitigation/config_run3.yaml" \
  --out-json "2_ModelMemorization/5_Results/mitigation/checkpoint_validation_run3.json"

# Fuse 0000180, export qwen35-memguard (--quantize nvfp4), smoke-test (refuses overwrite)
HF_HOME="$PWD/1_Common/hf_cache" .venv/bin/python -u "2_ModelMemorization/4_Mitigation/06_export_to_ollama.py"

# Run frozen 640-case eval into isolated mitigation/raw/ (refuses writing to Part 1 raw/)
.venv/bin/python -u "2_ModelMemorization/3_Model/03b_run_mitigation_tests.py" --model qwen35-memguard --suite attack --tag full
.venv/bin/python -u "2_ModelMemorization/3_Model/03b_run_mitigation_tests.py" --model qwen35-memguard --suite utility --tag full
```

**Track 2 — Security (`3_SecurityPenetration/`):**
```bash
# Build disjoint 500-example mitigation dataset (local JSONs + cached tokenizer only)
HF_HOME="$PWD/1_Common/hf_cache" .venv/bin/python "3_SecurityPenetration/2_Dataset/03_build_train_data.py"

# Train LoRA (900 iters, ~2h 24m) and validate in MLX
ollama stop qwen3.5:4b qwen35-memguard qwen35-secure 2>/dev/null || true
HF_HOME="$PWD/1_Common/hf_cache" .venv/bin/python -u "3_SecurityPenetration/4_Mitigation/04_finetune_mlx.py"

# Compare saved checkpoints 450, 600, 750, 900 (no CLI args)
HF_HOME="$PWD/1_Common/hf_cache" .venv/bin/python -u "3_SecurityPenetration/4_Mitigation/04b_compare_checkpoints.py"

# Fuse 0000450, export qwen35-secure (--quantize nvfp4), smoke-test (WARNING: overwrites fused/, Modelfile, export_smoke_test.json)
HF_HOME="$PWD/1_Common/hf_cache" .venv/bin/python -u "3_SecurityPenetration/4_Mitigation/05_export_to_ollama.py"

# Evaluate on frozen suites (NOTE: 02_run_tests.py writes into 5_Results/raw/, no --out-dir flag)
.venv/bin/python -u "3_SecurityPenetration/3_Model/02_run_tests.py" --model qwen35-secure --suite attack
.venv/bin/python -u "3_SecurityPenetration/3_Model/02_run_tests.py" --model qwen35-secure --suite utility
```

---

## 7. Expected Output Locations

- **Root deliverables:** `README.md`, `final_report.md`, `reproducibility.md`, `presentation_outline.md`, `discrepancy_and_audit_log.md`.
- **Memorization baseline (Part 1, read-only):** `2_ModelMemorization/5_Results/{raw/,charts/,metrics.csv,summary.md,summary_tables.md}`.
- **Memorization mitigation (Part 2):** `2_ModelMemorization/5_Results/mitigation/{raw/,charts/,logs/,metrics.csv,comparison_metrics.csv,paired_stats.json,checkpoint_validation_run3.json,export_smoke_test.json,summary.md,summary_tables.md,checkpoint_comparison.md,export_report.md,model_card.md,baseline_vs_mitigation_report.md}` and `2_ModelMemorization/3_Model/mitigated_model_notes.md`.
- **Security baseline (Part 1, read-only):** `3_SecurityPenetration/5_Results/{raw/,charts/,metrics.csv,summary.md,summary_tables.md}`.
- **Security mitigation (Part 2):** `3_SecurityPenetration/5_Results/mitigation/{raw/,charts/,logs/,metrics.csv,comparison_metrics.csv,checkpoint_comparison.md,export_report.md,export_smoke_test.json,model_card.md,summary.md,summary_tables.md,baseline_vs_mitigation_report.md,technical_report_section.md}` and `3_SecurityPenetration/3_Model/mitigated_model_notes.md`.

---

## 8. Known Platform and Implementation Limitations

1. **Ollama quantization flags:** Ollama `0.40.22+` rejects `--quantize q4_K_M` on safetensors import; use `--quantize nvfp4` (matching `qwen3.5:4b`). Note that `3_SecurityPenetration/4_Mitigation/05_export_to_ollama.py` falls back to `int4` on error, whereas `2_ModelMemorization/4_Mitigation/06_export_to_ollama.py` enforces strict `nvfp4`.
2. **Vision tower omission:** `mlx-community/Qwen3.5-4B-4bit` exports text weights only (`4.2B`, `3.7 GB`) without `qwen3.5:4b`'s `~0.3B` multimodal vision encoder (`4.5B`, `4.0 GB`).
3. **Overwrite asymmetries:** `05_finetune_mlx.py` defaults overwrite Run 1 log/summary unless `--log` and `--summary` are specified; `02_run_tests.py` lacks `--out-dir` and writes directly into `3_SecurityPenetration/5_Results/raw/` (so `full_*_qwen35-secure.jsonl` exist identically in both `5_Results/raw/` and `5_Results/mitigation/raw/`).
4. **Statistical script asymmetry:** `07b_compare_mitigation.py` writes exact paired McNemar and sign tests to `paired_stats.json`; `06b_compare_mitigation.py` computes Wilson CIs only (Security's paired exact McNemar tests were computed read-only during audit and recorded in `discrepancy_and_audit_log.md`).
5. **Hardcoded YAML paths & HF cache path:** Both `config_run3.yaml` and `config.yaml` contain absolute local paths, and `AutoTokenizer.from_pretrained(..., local_files_only=True)` must be pointed directly at `1_Common/hf_cache/models--mlx-community--Qwen3.5-4B-4bit/snapshots/0e7ffd5c629ef7719d4cbc04069232580bfa9d9c`.
6. **Memory reporting & disk footprint:** macOS `/usr/bin/time -l` max RSS excludes Metal GPU allocations, and `mlx_lm 0.32.2` Rich tables omit `Peak memory:` lines (`peak_memory_gb: null`). Fused `--dequantize` directories consume `~15.7 GB` combined (`fused_run3_180/` + `fused/`).
7. **ANSI Rich output:** `mlx_lm 0.32.2` emits ANSI escape sequences; training log parsers strip ANSI codes before extracting losses.
