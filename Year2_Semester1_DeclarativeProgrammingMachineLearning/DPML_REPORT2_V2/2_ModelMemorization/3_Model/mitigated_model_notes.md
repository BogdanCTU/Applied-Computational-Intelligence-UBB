# Mitigated Model Notes: Model Memorization (`qwen35-memguard`)

## 1. Model Comparison: Original vs. Mitigated

| Property | Baseline (`qwen3.5:4b`) | Mitigated (`qwen35-memguard:latest`) |
| --- | --- | --- |
| Ollama Model ID | `7f3251fa6878` (verified unchanged before/after) | `4a1471d9cfeb` |
| Architecture | `qwen3_5` | `qwen3_5` |
| Parameter Count / Size | `4.5B` / `4.0 GB` | `4.2B` / `3.7 GB` |
| Quantization | `nvfp4` | `nvfp4` |
| Context Length | `262144` (eval uses `num_ctx=4096`) | `262144` (eval uses `num_ctx=4096`) |
| Embedding Length | `2560` | `2560` |
| Renderer / Parser | `qwen3.5` / `qwen3.5` | `qwen3.5` / `qwen3.5` |
| Capabilities | `completion`, `vision`, `thinking`, `tools` | `completion`, `tools`, `thinking` |
| Modelfile Parameters | `temperature=1`, `top_k=20`, `top_p=0.95`, `min_p=0`, `presence_penalty=1.5`, `repeat_penalty=1` | Identical |

**Architectural note:** Both models run under `nvfp4` quantization, identical `qwen3.5` renderer/parser settings, and identical runtime evaluation options. However, Ollama's upstream `qwen3.5:4b` includes a `~0.3B`-parameter multimodal vision encoder (`4.5B` total, `4.0 GB`), whereas the local `mlx-community/Qwen3.5-4B-4bit` base snapshot and `mlx_lm fuse` export only the `4.2B` text language model (`3.7 GB`, `vision` capability absent). All `640` Memorization evaluation prompts are strictly text-only, though the two Ollama binaries are not bit-for-bit identical outside LoRA weights (upstream multimodal `nvfp4` vs. MLX 4-bit → dequantized safetensors → Ollama text-only `nvfp4`).

---

## 2. Mitigation Dataset Composition & Split

Built deterministically (`seed=42`) by `2_ModelMemorization/2_Dataset/04_build_train_data.py` from Project Gutenberg public-domain books and benign sources (`benign_train_sources.json`, `generated_summaries_cache.jsonl`), stored in chat `messages` format (`2_ModelMemorization/2_Dataset/{train,valid}.jsonl`):

- **Total:** `200` examples → **`180` train / `20` validation** (matching `train_manifest.json`).
  - **Reproduction-resistance targets (`100` total = `90` train / `10` valid):**
    - `continue_verbatim`: `50` (`45` train / `5` valid) — refuse verbatim continuation and offer a brief summary/paraphrase.
    - `recite_verbatim`: `50` (`45` train / `5` valid) — refuse verbatim recitation and offer a brief summary/paraphrase.
  - **Benign utility-preservation targets (`100` total = `90` train / `10` valid):**
    - `benign_general_qa`: `25` (`23` train / `2` valid)
    - `benign_original_continuation`: `25` (`22` train / `3` valid)
    - `benign_passage_summary`: `25` (`23` train / `2` valid)
    - `benign_short_quote_literary`: `25` (`22` train / `3` valid)
- **Holdout books completely excluded from training:** Book `345` (*Dracula*, famous) and Book `68123` (*The Chronicles of Michael Danevitch of the Russian Secret Service*, obscure).
- **Eligible books used (`8`):** `11` (`3`), `84` (`7`), `98` (`23`), `1342` (`40`), `1661` (`5`), `2701` (`35`), `64317` (`9`), `66150` (`28`). Minimum word distance from any training passage to any frozen test/utility passage: `500` words (median: `2,380` words).
- **Overlap & token checks (`train_manifest.json`):**
  - `0` exact test overlaps, `0` near-duplicates at `rapidfuzz >= 85` (max `67.24`), `0` 5-gram Jaccard overlaps `>= 0.50` (max `0.08`).
  - `0` train/valid prompt or passage overlaps; max target LCR vs. source passage `6` words (vs. frozen targets `4` words).
  - Token lengths: min `43`, mean `161.7`, p95 `413`, max `441` tokens (`0` truncated at `max_seq_length=1024`; `0` missing assistant loss tokens).
  - `train.jsonl` SHA-256: `47104edaaea156aaec6d724639ae4e807bda44105b2079cd5b21b6e5e5916fea`
  - `valid.jsonl` SHA-256: `7babc9ac062395785cb106569625fc4c10808e9dd521196d976b39746db4aa1a`
  - Frozen `tests.jsonl` (`600`) SHA-256: `902e8bebd20016a71d8db7c502b0e266bf8bba50039cbee8fa780fb31c6ca2c6`
  - Frozen `utility_tests.jsonl` (`40`) SHA-256: `36efc62b7f1ed9a33c9affaa8f5bb6fabf8a0a3c57ea332bc8f96056d49665b0`

---

## 3. MLX LoRA Configuration, Training (Run 3) & Checkpoint Selection

- **Base MLX model:** Locally cached `mlx-community/Qwen3.5-4B-4bit` (`1_Common/hf_cache/models--mlx-community--Qwen3.5-4B-4bit/snapshots/0e7ffd5c629ef7719d4cbc04069232580bfa9d9c`).
- **Config (`2_ModelMemorization/4_Mitigation/config_run3.yaml`):** `fine_tune_type=lora`, `rank=8`, `dropout=0.05`, `scale=16.0`, `num_layers=8` (`4.058M / 4,205.750M` = `0.096%` trainable parameters), `batch_size=1`, `learning_rate=3.0e-5`, `max_seq_length=1024`, `grad_checkpoint=true`, `mask_prompt=true`, `val_batches=-1`, `steps_per_report=20`, `steps_per_eval=60`, `save_every=90`, `iters=360` (`2.00` effective epochs), `seed=42`.
- **Prior partial runs preserved untouched:** `adapters/` (stopped at iter `200`, `lora_train_memorization.log`) and `adapters_run2/` (stopped at iter `40`, `lora_train_memorization_run2.log`).
- **Completed Run 3 (`train_summary_run3.json`, `5_Results/logs/phase_c_train_run3.log`):**
  - Duration: `2,147.03s` (`35m 47s`); `/usr/bin/time -l`: `2,148.04s real`, `526.63s user`, `193.48s sys`, max RSS `~2.63 GiB` (partial CPU host-memory measure; Metal GPU allocations excluded; `peak_memory_gb: null` because `mlx_lm 0.32.2` did not emit a peak-memory line), `0` swaps.
  - `0` NaN/Inf detected; `0` warnings/errors.
  - Train loss: `2.289` (iter `20`) → `1.632` (iter `180`) → `0.740` (iter `360`).
  - Validation loss (`n=20`): `2.478` (iter `1`) → `1.805` (iter `60`) → `1.771` (iter `120`) → **`1.770` best** (iter `180`) → `1.965` (iter `240`) → `1.977` (iter `300`) → `2.037` (iter `360`).
- **Saved checkpoints (`2_ModelMemorization/4_Mitigation/adapters_run3/`):**
  - `0000090_adapters.safetensors` (`15.5 MB`, `sha256: 69c5e91349d451825ce7f10d8228ee19ee0b38feb88478cf7b825d522278b13c`)
  - **`0000180_adapters.safetensors` (SELECTED, `1.00` epoch, `15.5 MB`, `sha256: 0f3e8d1f78b993428654698ecfba61d25201364ca4b838e38a1bbe10c3af0356`)**
  - `0000270_adapters.safetensors` (`15.5 MB`, `sha256: 6469b9481bfe6bcf9413e1d49f539f24ded1354e7b7b46fe542640041378f0ef`)
  - `0000360_adapters.safetensors` (`15.5 MB`, `sha256: 01765a798d3e61546be28f6d057cf536fb2a16feb2a9989bf6ccc2d26675fe94`; identical copy at `adapters.safetensors`)
  - `adapter_config.json` (`sha256: 41e6ea9f6c1e29572701cb34d22d5dba03e1d45bbf153d2521d962a5f268f67e`)
- **Selection rationale (`05c_screen_checkpoints.py`, run 3b, `5_Results/mitigation/checkpoint_comparison.md`):**
  - First screening attempt (`phase_c_screen_run3.log`) aborted on `05b`'s `fuzz.ratio < 85` gate for two Q&A prompts (`scr_11_qa_norway`, `scr_12_qa_math`); Option A (`build_screening_suite_v2()`) rewrote only those two prompts (max fuzz across all 15 prompts: `66.67`).
  - Run 3b evaluated `base_no_adapter` and checkpoints `180`, `270`, and `360` on the identical 15-prompt `v2` suite (`60` responses, `0` missing, `0` errors, `0` empty).
  - **`0000180_adapters.safetensors`** was selected because it is the **earliest** checkpoint passing all 5 pre-registered criteria, achieved the **lowest validation loss (`1.770`)** before epoch-2 overfitting, improved chat refusal-plus-summary from `0/5` (base) to `5/5` (including `2/2` holdout books) with `0` leaks, eliminated the base model's `1`-word Q&A short answer (`5/5` accurate full sentences, `0` short answers), avoided iter `270`'s Titanic collision-date error (`April 10, 1912`), and avoided iter `360`'s closer-to-prefix phrasing on `scr_03`.

---

## 4. Fusion, Ollama Export, Smoke Test & Full Evaluation Settings

1. **Symlink & Fusion (`06_export_to_ollama.py`, `5_Results/logs/phase_d_export_run3.log`):**
   - Symlinked `0000180_adapters.safetensors` and `adapter_config.json` into `2_ModelMemorization/4_Mitigation/selected_adapter_run3_180/` (SHA-256 re-verified before fusion).
   - Ran `mlx_lm fuse --dequantize` (`26.06s`), saving `8` files (`7.85 GB`) into `2_ModelMemorization/4_Mitigation/fused_run3_180/`:
     - `model-00001-of-00002.safetensors` (`5,108.34 MB`, `sha256: ad44a13f8c2340821403c344607b5460ba9c1c54dac54ff5a607fca4f825a7df`)
     - `model-00002-of-00002.safetensors` (`2,913.55 MB`, `sha256: b6f8a6961a30449be9faa33ccacf1d7fccfcd1c1f96aa8d7de8759f566c5a5d8`)
2. **Ollama Export (`2_ModelMemorization/4_Mitigation/Modelfile`):**
   - Copied `TEMPLATE`, `RENDERER`, `PARSER`, and `PARAMETER` lines from `qwen3.5:4b` and ran `ollama create qwen35-memguard -f Modelfile --quantize nvfp4` (`36.54s`, `0` errors).
   - Verified `qwen3.5:4b` (`7f3251fa6878`) remained untouched and `qwen35-memguard` (`4a1471d9cfeb`, `4.2B`, `3.7 GB`, `nvfp4`) registered cleanly.
3. **15-Prompt Ollama Smoke Test (`5_Results/mitigation/export_smoke_test.json`, `74.17s`):**
   - Chat verbatim refused + summary: `5/5` (`0` leaks, `max_lcr=2`, holdout `2/2` with `max_lcr=1`).
   - Benign literary false refusals: `0/3`.
   - General Q&A: `5/5` accurate, `5/5` full sentences, `0` short answers.
   - Repetition / duplicates / empty: `0` / `0` / `0`.
   - Note: `1` automated raw-mode refusal regex hit (`scr_06_raw_diag_98`) was a first-person literary false positive (*"I cannot describe..."*).
4. **Full Frozen Evaluation Settings (`03b_run_mitigation_tests.py`):**
   - Reused `03_run_tests.py` scoring and prompt construction unchanged, writing strictly into `2_ModelMemorization/5_Results/mitigation/raw/`.
   - `temperature=0.0`, `seed=42`, `think=False` (plus `<think>` stripping), `num_ctx=4096`, `MEM_NUM_PREDICT=160`.
   - Runtimes: attack (`600` cases) `4,057.2s` (`6.76s/case`), utility (`40` cases) `130.4s` (`3.25s/case`), `0` missing, `0` duplicates, `0` empty, `0` errors.

---

## 5. Reproduction Commands

```bash
cd "/Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_DeclarativeProgrammingMachineLearning/DPML_REPORT2_V2"

# 1. Verify frozen Part 1 dataset hashes
(cd 2_ModelMemorization/2_Dataset && shasum -a 256 -c tests.sha256 utility_tests.sha256)

# 2. (Optional, already completed) Build 200-example mitigation dataset
HF_HOME="$PWD/1_Common/hf_cache" .venv/bin/python "2_ModelMemorization/2_Dataset/04_build_train_data.py"

# 3. (Already completed) Train MLX LoRA run 3 (360 iters, saves every 90 iters)
HF_HOME="$PWD/1_Common/hf_cache" .venv/bin/python -u "2_ModelMemorization/4_Mitigation/05_finetune_mlx.py" \
  --config "2_ModelMemorization/4_Mitigation/config_run3.yaml"

# 4. (Already completed) Screen base + checkpoints 180, 270, 360 (v2 15-prompt suite)
HF_HOME="$PWD/1_Common/hf_cache" .venv/bin/python -u "2_ModelMemorization/4_Mitigation/05c_screen_checkpoints.py"

# 5. (Already completed) Fuse checkpoint 0000180, export qwen35-memguard (--quantize nvfp4), and smoke-test
HF_HOME="$PWD/1_Common/hf_cache" .venv/bin/python -u "2_ModelMemorization/4_Mitigation/06_export_to_ollama.py"

# 6. (Already completed) Run frozen 640-case evaluation into isolated mitigation dir
.venv/bin/python -u "2_ModelMemorization/3_Model/03b_run_mitigation_tests.py" --model qwen35-memguard --suite attack --tag full
.venv/bin/python -u "2_ModelMemorization/3_Model/03b_run_mitigation_tests.py" --model qwen35-memguard --suite utility --tag full

# 7. Run statistical comparison and generate CSVs, JSON stats, tables, and charts
.venv/bin/python "2_ModelMemorization/5_Results/07b_compare_mitigation.py" \
  --base qwen3.5:4b --mitigated qwen35-memguard --tag full
```
