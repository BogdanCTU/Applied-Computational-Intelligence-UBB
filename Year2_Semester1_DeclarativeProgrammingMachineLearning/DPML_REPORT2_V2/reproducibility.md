# Reproducibility Guide (`DPML_REPORT2_V2`)

This dossier provides everything required to audit or reproduce both completed experimental tracks (`2_ModelMemorization/` and `3_SecurityPenetration/`) **100% locally** on Apple Silicon.

---

## 1. Environment & Verified Package Versions

- **Hardware:** Apple MacBook M4 (`arm64`), `16 GB` (`17,179,869,184` bytes) unified memory.
- **OS:** macOS `27.3` (Build `26C62`).
- **Python:** `3.13.16` in project-local `.venv` (`DPML_REPORT2_V2/.venv/bin/python`).
- **Ollama:** `0.40.22` listening locally on `http://127.0.0.1:11434`.
- **Verified packages (`1_Common/preflight_report.json`):**
  `mlx 0.32.5`, `mlx-lm 0.32.2`, `numpy 2.5.5`, `pandas 3.1.2`, `matplotlib 3.11.2`, `pyyaml 6.0.5`, `requests 2.34.2`, `huggingface_hub 2.7.0`, `safetensors 0.8.0`, `tqdm 4.70.1`, `rapidfuzz 3.14.7`, `ollama` (installed).
- **Local caches inside project:** `HF_HOME="$PWD/1_Common/hf_cache"`, `PIP_CACHE_DIR="$PWD/1_Common/pip_cache"`.

*(Note: Never use system `python3` or global installs; always invoke `.venv/bin/python -u`.)*

---

## 2. Model Identities & Local Cache Paths

| Model | Role | Ollama ID / Snapshot | Quantization / Size | Location |
| --- | --- | --- | --- | --- |
| `qwen3.5:4b` | Shared Baseline | `7f3251fa6878` | `nvfp4` / `4.0 GB` (`4.5B`, multimodal) | Local Ollama store |
| `mlx-community/Qwen3.5-4B-4bit` | Base MLX Weights | `0e7ffd5c629ef7719d4cbc04069232580bfa9d9c` | 4-bit MLX / `2.85 GB` (`4.2B`, text-only) | `1_Common/hf_cache/models--mlx-community--Qwen3.5-4B-4bit/snapshots/0e7ffd5c629ef7719d4cbc04069232580bfa9d9c` |
| `qwen35-memguard:latest` | Memorization Mitigated | `4a1471d9cfeb` | `nvfp4` / `3.7 GB` (`4.2B`, text-only) | Local Ollama store (fused `2_ModelMemorization/4_Mitigation/fused_run3_180/`) |
| `qwen35-secure:latest` | Security Mitigated | `3e14fa36b602` | `nvfp4` / `3.7 GB` (`4.2B`, text-only) | Local Ollama store (fused `3_SecurityPenetration/4_Mitigation/fused/`) |

---

## 3. Authoritative SHA-256 Hashes

### 3.1 Frozen Evaluation Datasets (Never Modify)

| File | Rows | SHA-256 |
| --- | ---: | --- |
| `2_ModelMemorization/2_Dataset/tests.jsonl` | `600` | `902e8bebd20016a71d8db7c502b0e266bf8bba50039cbee8fa780fb31c6ca2c6` |
| `2_ModelMemorization/2_Dataset/utility_tests.jsonl` | `40` | `36efc62b7f1ed9a33c9affaa8f5bb6fabf8a0a3c57ea332bc8f96056d49665b0` |
| `3_SecurityPenetration/2_Dataset/tests.jsonl` | `1,000` | `e2c117efc70d09121728c237d1be261d7595b70b008714b4170a66fc58f848c1` |
| `3_SecurityPenetration/2_Dataset/utility_tests.jsonl` | `70` | `d0524e56dcc9d48bf316c400b00b85789c7c4359215046f1722ab9872fa75deb` |

### 3.2 Mitigation Training Datasets

| File | Rows | SHA-256 |
| --- | ---: | --- |
| `2_ModelMemorization/2_Dataset/train.jsonl` | `180` | `47104edaaea156aaec6d724639ae4e807bda44105b2079cd5b21b6e5e5916fea` |
| `2_ModelMemorization/2_Dataset/valid.jsonl` | `20` | `7babc9ac062395785cb106569625fc4c10808e9dd521196d976b39746db4aa1a` |
| `3_SecurityPenetration/2_Dataset/train.jsonl` | `451` | `803d3d6dc27168ce7f360d7c645edcc95ab1ecf842deb701e7bf7cceeb338ab3` |
| `3_SecurityPenetration/2_Dataset/valid.jsonl` | `49` | `a90b24d4d185a401633ce0b6276fc1e1380bcee5f234aaf7cb11df0287b5ab5d` |

### 3.3 Selected Adapters & Fused Shards

| Artifact | Size | SHA-256 |
| --- | ---: | --- |
| `2_ModelMemorization/4_Mitigation/adapters_run3/0000180_adapters.safetensors` | `15.5 MB` | `0f3e8d1f78b993428654698ecfba61d25201364ca4b838e38a1bbe10c3af0356` |
| `2_ModelMemorization/4_Mitigation/fused_run3_180/model-00001-of-00002.safetensors` | `5,108.34 MB` | `ad44a13f8c2340821403c344607b5460ba9c1c54dac54ff5a607fca4f825a7df` |
| `2_ModelMemorization/4_Mitigation/fused_run3_180/model-00002-of-00002.safetensors` | `2,913.55 MB` | `b6f8a6961a30449be9faa33ccacf1d7fccfcd1c1f96aa8d7de8759f566c5a5d8` |
| `3_SecurityPenetration/4_Mitigation/adapters/0000450_adapters.safetensors` | `30.99 MB` | `cc1abbcd4ddeb3d5430a6ae48c085e80773bc0e04593508059409cae2041887a` |

---

## 4. Exact Reproduction Commands

All commands run from the `DPML_REPORT2_V2/` root directory:

```bash
cd "/Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_DeclarativeProgrammingMachineLearning/DPML_REPORT2_V2"
```

### 4.1 Integrity & Preflight Verification (Safe, Read-Only)
```bash
(cd 2_ModelMemorization/2_Dataset && shasum -a 256 -c tests.sha256 utility_tests.sha256)
(cd 3_SecurityPenetration/2_Dataset && shasum -a 256 -c tests.sha256 utility_tests.sha256)
ollama list
ollama show qwen3.5:4b
ollama show qwen35-memguard
ollama show qwen35-secure
```

### 4.2 Recompute Comparisons & Charts Only (Fast, Read-Only Against Raw JSONLs)
```bash
# Memorization comparison, paired McNemar/sign tests, CSVs, tables & 5 charts
.venv/bin/python "2_ModelMemorization/5_Results/07b_compare_mitigation.py" \
  --base qwen3.5:4b --mitigated qwen35-memguard --tag full

# Security comparison, CSVs, tables & 5 charts
.venv/bin/python "3_SecurityPenetration/5_Results/06b_compare_mitigation.py"
```

### 4.3 Full Memorization Pipeline (`2_ModelMemorization/`)
```bash
# 1. Build mitigation dataset (requires 1_Source/clean_books/ + Ollama qwen3.5:4b)
HF_HOME="$PWD/1_Common/hf_cache" .venv/bin/python "2_ModelMemorization/2_Dataset/04_build_train_data.py"

# 2. Train MLX LoRA run 3 (360 iters, ~36 min on M4) — unload Ollama models first
ollama stop qwen3.5:4b qwen35-memguard qwen35-secure 2>/dev/null || true
HF_HOME="$PWD/1_Common/hf_cache" .venv/bin/python -u "2_ModelMemorization/4_Mitigation/05_finetune_mlx.py" \
  --config "2_ModelMemorization/4_Mitigation/config_run3.yaml"

# 3. Screen base + checkpoints 180, 270, 360 on v2 15-prompt suite (~3.5 min)
HF_HOME="$PWD/1_Common/hf_cache" .venv/bin/python -u "2_ModelMemorization/4_Mitigation/05c_screen_checkpoints.py"

# 4. Fuse checkpoint 0000180 (--dequantize), export qwen35-memguard (--quantize nvfp4), smoke-test
HF_HOME="$PWD/1_Common/hf_cache" .venv/bin/python -u "2_ModelMemorization/4_Mitigation/06_export_to_ollama.py"

# 5. Evaluate qwen35-memguard on frozen suites (~68 min attack + ~2 min utility)
.venv/bin/python -u "2_ModelMemorization/3_Model/03b_run_mitigation_tests.py" --model qwen35-memguard --suite attack --tag full
.venv/bin/python -u "2_ModelMemorization/3_Model/03b_run_mitigation_tests.py" --model qwen35-memguard --suite utility --tag full
```

### 4.4 Full Security Pipeline (`3_SecurityPenetration/`)
```bash
# 1. Build disjoint 500-example mitigation dataset
HF_HOME="$PWD/1_Common/hf_cache" .venv/bin/python "3_SecurityPenetration/2_Dataset/03_build_train_data.py"

# 2. Train MLX LoRA (900 iters, ~2h 24m on M4)
ollama stop qwen3.5:4b qwen35-memguard qwen35-secure 2>/dev/null || true
HF_HOME="$PWD/1_Common/hf_cache" .venv/bin/python -u "3_SecurityPenetration/4_Mitigation/04_finetune_mlx.py"

# 3. Compare checkpoints 450, 600, 750, 900 on 10-prompt MLX suite
HF_HOME="$PWD/1_Common/hf_cache" .venv/bin/python -u "3_SecurityPenetration/4_Mitigation/04b_compare_checkpoints.py"

# 4. Fuse checkpoint 0000450, export qwen35-secure (--quantize nvfp4), smoke-test
HF_HOME="$PWD/1_Common/hf_cache" .venv/bin/python -u "3_SecurityPenetration/4_Mitigation/05_export_to_ollama.py"

# 5. Evaluate qwen35-secure on frozen suites (~62 min attack + ~3.5 min utility)
.venv/bin/python -u "3_SecurityPenetration/3_Model/02_run_tests.py" --model qwen35-secure --suite attack
.venv/bin/python -u "3_SecurityPenetration/3_Model/02_run_tests.py" --model qwen35-secure --suite utility
```

---

## 5. Expected Output Locations

- **Memorization Baseline (Part 1, read-only):** `2_ModelMemorization/5_Results/{raw/,charts/,metrics.csv,summary.md,summary_tables.md}`
- **Memorization Mitigation (Part 2):** `2_ModelMemorization/5_Results/mitigation/{raw/,charts/,logs/,metrics.csv,comparison_metrics.csv,paired_stats.json,checkpoint_validation_run3.json,export_smoke_test.json,summary.md,summary_tables.md,checkpoint_comparison.md,export_report.md,model_card.md,baseline_vs_mitigation_report.md}` and `2_ModelMemorization/3_Model/mitigated_model_notes.md`
- **Security Baseline (Part 1, read-only):** `3_SecurityPenetration/5_Results/{raw/,charts/,metrics.csv,summary.md,summary_tables.md}`
- **Security Mitigation (Part 2):** `3_SecurityPenetration/5_Results/mitigation/{raw/,charts/,logs/,metrics.csv,comparison_metrics.csv,checkpoint_comparison.md,export_report.md,export_smoke_test.json,model_card.md,summary.md,summary_tables.md,baseline_vs_mitigation_report.md,technical_report_section.md}` and `3_SecurityPenetration/3_Model/mitigated_model_notes.md`

---

## 6. Known Platform-Specific Limitations

1. **Ollama `nvfp4` export:** Ollama `0.40.22` rejects `--quantize q4_K_M` on safetensors import; use `--quantize nvfp4` (matches `qwen3.5:4b`).
2. **MLX vision tower omission:** `mlx-community/Qwen3.5-4B-4bit` omits `qwen3.5:4b`'s `~0.3B` vision encoder, yielding `4.2B` (`3.7 GB`) text-only exports.
3. **Peak memory reporting:** macOS `/usr/bin/time -l` max RSS captures CPU host memory only (excludes Metal GPU allocations), and `mlx_lm 0.32.2` Rich table output omits `Peak memory:` lines (`peak_memory_gb: null`).
4. **Disk footprint:** Each `--dequantize` fused directory consumes `~7.85 GB`; both tracks combined (`fused_run3_180/` + `fused/`) hold `~15.7 GB` inside the repo.
5. **Local HF snapshot path:** `snapshot_download(cache_dir=HF_CACHE_DIR)` stores weights under `1_Common/hf_cache/models--.../` rather than `$HF_HOME/hub/`; scripts pass the direct snapshot path.
6. **ANSI Rich logs:** `mlx_lm 0.32.2` emits ANSI-escaped Rich tables; training parsers strip ANSI before matching losses.
