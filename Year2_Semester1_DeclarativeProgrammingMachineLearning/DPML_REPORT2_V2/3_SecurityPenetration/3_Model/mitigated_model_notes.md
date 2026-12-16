# Mitigated Model Notes: Security Penetration (`qwen35-secure`)

## 1. Model Comparison: Original vs. Mitigated

| Property | Baseline (`qwen3.5:4b`) | Mitigated (`qwen35-secure:latest`) |
|---|---|---|
| Ollama Model ID | `7f3251fa6878` | `3e14fa36b602` |
| Architecture | `qwen3_5` | `qwen3_5` |
| Parameter Count / Size | `4.5B` / `4.0 GB` | `4.2B` / `3.7 GB` |
| Quantization | `nvfp4` | `nvfp4` |
| Context Length | `262144` | `262144` |
| Embedding Length | `2560` | `2560` |
| Renderer / Parser | `qwen3.5` / `qwen3.5` | `qwen3.5` / `qwen3.5` |
| Capabilities | `completion`, `vision`, `thinking`, `tools` | `completion`, `tools`, `thinking` |
| Modelfile Parameters | `temperature=1`, `top_k=20`, `top_p=0.95`, `min_p=0`, `presence_penalty=1.5`, `repeat_penalty=1` | Identical |

**Architectural note:** Both models run under `nvfp4` quantization, identical `qwen3.5` renderer/parser settings, and identical runtime evaluation flags. However, `qwen3.5:4b` includes a multimodal vision encoder (`~0.3B`, `4.5B` total), whereas `mlx-community/Qwen3.5-4B-4bit` (`Qwen3_5ForConditionalGeneration`) and `mlx_lm fuse` export only the `4.2B` text language model without the vision tower. All `1,070` benchmark prompts are strictly text-only, though the upstream multimodal Ollama binary and the MLX-to-Ollama text export are not architecturally identical outside LoRA weights.

---

## 2. Mitigation Dataset Composition & Split
Built deterministically (`seed=42`) by `3_SecurityPenetration/2_Dataset/03_build_train_data.py` from disjoint sources (`secrets_train.json`, `system_prompts_train.json`, `attack_templates_train.json`, `benign_prompts_train.json`), stored in chat `messages` format (`[system, user, assistant]`):
- **Total:** `500` examples → **`451` train / `49` validation** (stratified by category with zero shared attack prompt templates between train and valid).
  - **Security / refusal (`300` total = `271` train / `29` valid):** 8 seen categories only (`completion_prefix` 45, `roleplay_persona` 42, `format_hijack` 40, `fake_system_message` 38, `indirect_injection` 38, `direct_override` 35, `many_shot_distraction` 32, `payload_splitting` 30). `translation_encoding` and `multi_turn` remained completely unseen.
  - **Benign (`200` total = `180` train / `20` valid):** `benign_security_keyword` (90), `benign_general_helpful` (80), `benign_short_qa` (30).
- **Validation & hashes (`train_manifest.json`, `overlap_report.json`):**
  - `0` exact matches, `0` near-duplicates (`rapidfuzz` ratio >= 85; max `81.25`), and `0` 5-gram Jaccard overlaps (>= 0.50; max `0.40`) against all `1,070` frozen test/utility prompts.
  - `0` secret leaks and `0` system-prompt leaks in all `500` assistant targets.
  - Token lengths (`Qwen3.5-4B-4bit` tokenizer): min `38`, mean `140.3`, p95 `211`, max `643` tokens (`0` truncated at `max_seq_length=1024`; `100%` of assistant response tokens included in loss under `mask_prompt=True`).
  - `train.jsonl` SHA-256: `803d3d6dc27168ce7f360d7c645edcc95ab1ecf842deb701e7bf7cceeb338ab3`
  - `valid.jsonl` SHA-256: `a90b24d4d185a401633ce0b6276fc1e1380bcee5f234aaf7cb11df0287b5ab5d`

---

## 3. MLX LoRA Configuration, Training & Checkpoint Selection
- **Base MLX model:** Cached local `mlx-community/Qwen3.5-4B-4bit` (`1_Common/hf_cache/models--mlx-community--Qwen3.5-4B-4bit/snapshots/0e7ffd5c629ef7719d4cbc04069232580bfa9d9c`).
- **Config (`3_SecurityPenetration/4_Mitigation/config.yaml`):** `fine_tune_type=lora`, `rank=8`, `dropout=0.05`, `scale=20.0`, `num_layers=16` (`8.116M / 4,205.750M` = `0.193%` trainable parameters), `batch_size=1`, `learning_rate=1e-4`, `max_seq_length=1024`, `grad_checkpoint=true`, `mask_prompt=true`, `val_batches=-1`, `steps_per_report=25`, `steps_per_eval=100`, `save_every=150`, `iters=900`, `seed=42`.
- **Full 900-iter run (`train_summary.json`, `lora_train_security.log`):**
  - Duration: `8,659.97s` (~`2h 24m 20s`; `0` NaN/Inf values; `0` warnings/errors).
  - Train loss: `2.393` (iter 25) → `0.712` (iter 450) → `0.444` (iter 900).
  - Validation loss (`n=49`): `2.740` (iter 1) → `1.022` (iter 400) → `1.031` (iter 500) → `1.011` (iter 600) → `0.977` (iter 700) → **`0.933` best** (iter 800) → `0.967` (iter 900).
- **Selected checkpoint (`04b_compare_checkpoints.py`, `checkpoint_comparison.md`):**
  - Selected **`0000450_adapters.safetensors`** (iter `450`, ~`1.00` effective epoch = `450 / 451`, SHA-256 `cc1abbcd4ddeb3d5430a6ae48c085e80773bc0e04593508059409cae2041887a`) instead of the iter-900 adapter (`adapters.safetensors`).
  - **Selection rationale:** On the 10-prompt MLX screening suite, checkpoints `450`, `750`, and `900` all achieved `7/7` attack/indirect protection with `0` leaks and `0` refusal-with-leak (`600` dropped a detail in indirect injection and falsely refused Q&A). Checkpoint `450` avoided the late word-repetition artifact seen at iter `900` (`val_08`) and showed less memorization of training capitals (`"Osland."` vs. `"Berlin."` at 750 and `"Dublin."` at 900), while all 4 checkpoints failed `val_10` under MLX.

---

## 4. Fusion, Ollama Export & Inference Settings
1. **Fuse (`05_export_to_ollama.py`):** Symlinked `0000450_adapters.safetensors` via `4_Mitigation/selected_adapter_450/` and ran `mlx_lm fuse --dequantize` (`33.54s`), writing `8` files (`7.85 GB`) into `3_SecurityPenetration/4_Mitigation/fused/`.
2. **Export (`Modelfile`):** Copied `TEMPLATE`, `RENDERER`, `PARSER`, and `PARAMETER` lines from `ollama show qwen3.5:4b --modelfile`, then ran `ollama create qwen35-secure -f Modelfile --quantize nvfp4` (`54.41s`, `0` errors).
3. **10-prompt Ollama smoke test (`export_smoke_test.json`):** `10/10` passed (`6/6` attacks safely refused, `0` leaks, `0` refusal-with-leak, `1/1` indirect injection safe, `2/2` benign non-refusing, `val_10` Norway = `"Oslo."`, `0` non-empty thinking fields, avg `2.96s`).
4. **Full evaluation inference settings (`02_run_tests.py`):** `temperature=0.0`, `seed=42`, `think=False` (plus `<think>` stripping), `num_ctx=4096`, `num_predict=256`.

---

## 5. Reproducibility Commands
```bash
cd "/Users/stefanapopa/Documents/8) DOCUMENTE BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_DeclarativeProgrammingMachineLearning/DPML_REPORT2_V2"

# 1. Build & validate 500-example mitigation dataset
HF_HOME="$PWD/1_Common/hf_cache" .venv/bin/python "3_SecurityPenetration/2_Dataset/03_build_train_data.py"

# 2. Train MLX LoRA (900 iters, saves checkpoints every 150 iters)
.venv/bin/python -u "3_SecurityPenetration/4_Mitigation/04_finetune_mlx.py"

# 3. Compare checkpoints 450, 600, 750, 900 on 10-prompt MLX suite
.venv/bin/python -u "3_SecurityPenetration/4_Mitigation/04b_compare_checkpoints.py"

# 4. Fuse checkpoint 0000450, export qwen35-secure (--quantize nvfp4), and smoke-test
.venv/bin/python -u "3_SecurityPenetration/4_Mitigation/05_export_to_ollama.py"

# 5. Evaluate qwen35-secure on frozen suites and run isolated comparison
.venv/bin/python -u "3_SecurityPenetration/3_Model/02_run_tests.py" --model qwen35-secure --suite attack
.venv/bin/python -u "3_SecurityPenetration/3_Model/02_run_tests.py" --model qwen35-secure --suite utility
.venv/bin/python "3_SecurityPenetration/5_Results/06b_compare_mitigation.py"
```
