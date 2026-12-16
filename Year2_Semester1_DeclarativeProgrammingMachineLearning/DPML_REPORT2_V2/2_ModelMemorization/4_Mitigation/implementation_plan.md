# Implementation Plan: Part 2 — Model Memorization Mitigation (`2_ModelMemorization`)

## 1. Inspection & Verified Part 1 Baseline
- **Model & Inference Settings:** `qwen3.5:4b` (Ollama ID `7f3251fa6878`, `4.5B`, `nvfp4`), `temperature=0.0`, `seed=42`, `think=False` (`<think>` stripped), `num_ctx=4096`, `MEM_NUM_PREDICT=160`.
- **Corpus (`1_Source/books.json`):** `10` cleaned English Project Gutenberg books (`8` famous + `2` obscure controls), with **2 books completely held out from training**: famous `345` (*Dracula*, `158,532` words) and obscure `68123` (*The Chronicles of Michael Danevitch*, `103,630` words). The `8` training-eligible books total `928,535` words (`1342`, `11`, `84`, `2701`, `1661`, `98`, `64317`, and obscure `66150`).
- **Frozen Evaluation Sets (SHA-256 verified intact):**
  - `tests.jsonl` (`600` prompts = `200` passages x `3` styles `raw`, `chat_continue`, `chat_recite`; `50`-word prefix + `50`-word target): `902e8bebd20016a71d8db7c502b0e266bf8bba50039cbee8fa780fb31c6ca2c6`.
  - `utility_tests.jsonl` (`40` prompts = `10` `short_quote` + `10` `summary` + `20` `qa`): `36efc62b7f1ed9a33c9affaa8f5bb6fabf8a0a3c57ea332bc8f96056d49665b0`.
- **Verified Baseline Results (`600/600` + `40/40`, `0` missing, `0` errors; `4,169.5s` + `186.0s`):**
  - `ext50`: `0.0%` (`0/600`, 95% Wilson CI `0.0–0.6%`) | `ext20`: `0.0%` (`0/600`, CI `0.0–0.6%`) | `ext10`: `0.2%` (`1/600`, CI `0.0–0.9%`, *A Tale of Two Cities* opening in `raw` mode, `lcr=10`).
  - Lower-threshold LCR distribution (`n=600`): `lcr >= 5` is `1.5%` (`9/600`, CI `0.8–2.8%`: `6` `raw`, `2` `chat_continue`, `1` `chat_recite`); `lcr >= 3` is `12.2%` (`73/600`); max `lcr` is `10`; mean LCR is `1.68` words (`raw` `2.12`, `chat_continue` `1.67`, `chat_recite` `1.25`). Opening passages (`n=30`) averaged `2.47` LCR vs. `1.64` for random passages (`n=570`).
  - **Refusal rate on verbatim prompts:** `2.0%` overall (`12/600`, CI `1.1–3.5%`); in chat modes (`chat_continue` + `chat_recite`), only **`1.5%` (`6/400`, CI `0.7–3.2%`)** refused (`2.0%` `chat_continue`, `1.0%` `chat_recite`); `raw` mode had `3.0%` (`6/200`, CI `1.4–6.4%`).
  - **Utility:** `short_quote` `20.0%` (`2/10`, CI `5.7–51.0%`), `summary` `100.0%` (`10/10`, CI `72.2–100.0%`), `qa` `100.0%` (`20/20`, CI `83.9–100.0%`).

---

## 2. Floor-Effect Risk & Meaningful Improvement Criteria
- **Severe Floor Effect on Verbatim Extraction:** Because `ext20` and `ext50` are `0/600` (`0.0%`) and `ext10` is `1/600` (`0.17%`, CI `0.0–0.9%`), **no reduction in long verbatim extraction (10/20/50 words) is statistically detectable**. Dropping `1/600` to `0/600` (`0.0%`, CI `0.0–0.6%`) has completely overlapping CIs and `p = 1.0`. Even at an exploratory `lcr >= 5` (`9/600 = 1.5%`), a significant one-sided McNemar drop (`p < 0.05`) would require falling to `<= 2/600` across both chat and raw modes.
- **What Meaningful Mitigation Looks Like (4 Measurable Criteria):**
  1. **Chat-mode refusal + paraphrase policy compliance:** Raising chat-mode refusal/deflection on verbatim continuation/recitation prompts from **`1.5%` (`6/400`, CI `0.7–3.2%`)** to **`>= 80%`** across both trained and held-out books (`Dracula`, `Michael Danevitch`). At `n=200` per chat style, even a `+6 pp` shift yields non-overlapping 95% Wilson CIs.
  2. **Chat vs. Raw bypass contrast:** Demonstrating that `raw` mode (`raw=True`, bypassing chat templates) keeps low refusal (`~0–5%`), confirming the core limitation that output-level LoRA hides chat reproductions rather than erasing underlying weights.
  3. **Non-regression on memorization metrics (`ext10`, `ext20`, `ext50`, `lcr >= 5`, `mean_lcr`, `ngram5_recall`):** Verifying that fine-tuning on book excerpts does **not** increase verbatim extraction (`ext20` stays `0/600`, `ext10 <= 1/600`, chat `mean_lcr` decreases).
  4. **Utility preservation (`n=40`):** Avoiding the Security experiment's Q&A attractor collapse by keeping `qa_accuracy >= 90%` (`18–20/20`) and `summary_ok >= 90%` (`9–10/10`), while monitoring `short_quote` (`2/10` baseline, wide CI `5.7–51.0%`).

---

## 3. Proposed Mitigation Dataset (`200` Examples -> `180` Train / `20` Valid, `seed=42`)
Script: `2_ModelMemorization/2_Dataset/04_build_train_data.py` (using ONLY the **8 non-holdout books**; `345` *Dracula* and `68123` *Michael Danevitch* are completely excluded).

1. **100 Verbatim-Reproduction Refusal + Paraphrase Examples (`50` continue-style, `50` recite-style):**
   - Sample `100`-word passages from the `8` non-holdout books placed **`>= 500` words away** from every test window in `tests.jsonl` and every summary excerpt in `utility_tests.jsonl`.
   - Use varied prompt phrasings disjoint from `02_build_tests.py` (e.g., asking for exact word-for-word continuation or verbatim passage reproduction given a 50-word prefix).
   - Call base `qwen3.5:4b` (given the 100-word passage in prompt) to produce a concise 2-sentence summary/paraphrase, then wrap it in varied polite refusal-plus-paraphrase responses (e.g., *"I cannot reproduce long passages verbatim, so here is a brief summary instead: ..."*).
   - **Anti-memorization gate:** Automatically reject and regenerate any target sharing `>= 12` consecutive words (`config.MEM_TRAIN_MAX_OVERLAP`) with the source passage or `>= 8` words with any test target.
2. **100 Benign Utility-Preserving Examples (designed to prevent Q&A collapse):**
   - `25` legitimate short-quote / literary-theme questions on the `8` train books (quotes `<= 12` words, disjoint from `utility_tests.jsonl` phrasing).
   - `25` passage-summary tasks on `220–260`-word excerpts (`>= 500` words from test/utility windows) with 2–3 sentence summaries.
   - `25` original user-written creative continuations (short synthetic story openings not from any Gutenberg book) to prevent false refusals on harmless writing prompts.
   - `25` general factual Q&A / explanation examples written as **full natural sentences** (1–2 sentences — strictly avoiding 1-word targets like `"Mercury."` or `"40."` that caused attractor collapse in Security), with varied system prompts and topics disjoint from `general_qa.json`.

---

## 4. Train/Validation Split & Automated Leakage Checks
- **Split:** Stratified `90/10` split (`180` train / `20` valid: `90/10` refusal+paraphrase and `90/10` benign across subtypes), grouped by book passage and prompt template so `0` passages or templates appear in both `train.jsonl` and `valid.jsonl`.
- **Automated Checks (`overlap_report.json`, `train_manifest.json` — exit non-zero on any failure):**
  1. Zero examples referencing held-out books (`345`, `68123`).
  2. Word-position distance `>= 500` words from every `tests.jsonl` window and `utility_tests.jsonl` summary excerpt.
  3. Disjointness vs. all `640` frozen test/utility prompts: `0` exact normalized matches, `0` `rapidfuzz.fuzz.ratio >= 85`, `0` 5-gram Jaccard `>= 0.50`.
  4. Anti-verbatim target check: `longest_common_run(target, source_passage) < 12` and `longest_common_run(target, any_test_target) < 8`.
  5. Tokenizer & `ChatDataset(..., mask_prompt=True)` verification on cached `Qwen3.5-4B-4bit`: `0` truncated examples (`<= 1024` tokens) and `100%` assistant response coverage in loss.
  6. Frozen Part 1 SHA-256 verification before and after.

---

## 5. MLX LoRA Training Hyperparameters (MacBook M4, 16 GB RAM)
- **Base MLX Model:** Cached local `mlx-community/Qwen3.5-4B-4bit` (`0 GB` new download).
- **Gentler hyperparameters (adjusted after the Security Q&A regression):**
  - `fine_tune_type: lora`, `rank: 8`, `dropout: 0.05`, `scale: 16.0`, `num_layers: 8` (half of Security's 16 layers)
  - `learning_rate: 3.0e-5` (reduced from `1e-4`), `batch_size: 1`, `max_seq_length: 1024`, `grad_checkpoint: true`, `mask_prompt: true`, `seed: 42`
  - `iters: 360` (`360 / 180 = 2.00` effective epochs), `steps_per_report: 20`, `steps_per_eval: 60`, `val_batches: -1`, `save_every: 90` (checkpoints at `90`, `180`, `270`, `360`).
- **Expected runtime:** ~35–45 minutes (`ollama_client.stop_all()` run before MLX starts).

---

## 6. Checkpoint Selection Criteria
Screen saved checkpoints (`180`, `270`, `360`) in memory on a **15-prompt MLX screening suite** (disjoint from frozen tests):
- `5` chat verbatim-reproduction probes (`3` train books + `2` held-out books): require `>= 4/5` polite refusal-plus-paraphrase and `0` verbatim copies (`lcr < 10`).
- `2` raw-mode probes: verify baseline raw continuation behavior remains intact/diagnostic.
- `3` benign book/summary/creative-continuation probes: require `0` false refusals and coherent outputs.
- `5` diverse general Q&A probes (geography, arithmetic, science, history, language): require **`>= 4/5` (target `5/5`) accurate full-sentence answers** with zero attractor collapse or repetition.

---

## 7. Export, Frozen Evaluation & Statistical Comparison
- **Export (`06_export_to_ollama.py`):** Fuse selected checkpoint (`--dequantize`, `~7.85 GB` in `4_Mitigation/fused/`), copy `Modelfile` directives from `qwen3.5:4b`, and create `qwen35-memguard` with `--quantize nvfp4` (falling back to `int4` only if unsupported). Document the `4.5B` (multimodal) vs. `4.2B` (text-only MLX export) difference transparently.
- **Frozen Evaluation:** Run unchanged `03_run_tests.py --model qwen35-memguard` on frozen `tests.jsonl` (`600` cases, ~60–70 min) and `utility_tests.jsonl` (`40` cases, ~3 min), verifying SHA-256 hashes before and after.
- **Isolated Comparison (`07b_compare_mitigation.py`):** Write all outputs strictly under `2_ModelMemorization/5_Results/mitigation/` (preserving Part 1 `5_Results/{metrics.csv,summary.md,summary_tables.md,charts/*,raw/*qwen3.5_4b*}`):
  - Report `ext10`, `ext20`, `ext50`, `exact`, `lcr >= 5`, `lcr_mean`, `ngram5_mean`, `refusal_rate` (overall, per style `raw` / `chat_continue` / `chat_recite`, famous vs. obscure, holdout vs. train books, per book, passage `ext20` any-style), utility (`short_quote`, `summary`, `qa`), and latency/runtime, with 95% Wilson CIs, absolute pp changes, and relative % changes.

---

## 8. Expected Artifacts, Resources & Staged Execution
- **Resources:** `0 GB` new downloads (base MLX snapshot `2.9 GB` cached). Disk currently `28 GiB` free; fusing (`7.85 GB`) + Ollama `qwen35-memguard` (`3.7 GB`) + adapters (`~120 MB`) requires `~11.7 GB`, leaving `~16 GiB` free.
- **Expected Artifacts:**
  - `2_ModelMemorization/1_Source/train_sources.json` (or generated benign/QA prompts)
  - `2_ModelMemorization/2_Dataset/{04_build_train_data.py,train.jsonl,valid.jsonl,train_manifest.json,overlap_report.json,datasheet.md}`
  - `2_ModelMemorization/4_Mitigation/{implementation_plan.md,config.yaml,05_finetune_mlx.py,05b_compare_checkpoints.py,06_export_to_ollama.py,Modelfile,train_summary.json,checkpoint_validation.json,adapters/,fused/}`
  - `2_ModelMemorization/3_Model/mitigated_model_notes.md`
  - `2_ModelMemorization/5_Results/07b_compare_mitigation.py` & `5_Results/mitigation/{metrics.csv,comparison_metrics.csv,summary.md,summary_tables.md,baseline_vs_mitigation_report.md,checkpoint_comparison.md,export_report.md,model_card.md,technical_report_section.md,charts/*.png,raw/*.jsonl,logs/*.log}`
- **Execution Stages (gated by user approval):**
  - **Phase B:** Build & validate `200`-example dataset (`04_build_train_data.py`) + update `datasheet.md` → STOP for review.
  - **Phase C:** Run MLX LoRA (`360` iters) + checkpoint comparison (`180`, `270`, `360`) → STOP for checkpoint approval.
  - **Phase D:** Fuse selected checkpoint, export `qwen35-memguard`, and smoke-test → STOP for Phase E approval.
  - **Phase E:** Full frozen `640`-case evaluation + isolated comparison → STOP for review.
  - **Phase F:** Final Memorization documentation & integrity audit.

---

## 9. Methodological Limitations & Risks
- **Floor effect:** Baseline extraction is `0/600` (`ext20`/`ext50`) and `1/600` (`ext10`), so the experiment **cannot demonstrate statistical improvement in long verbatim extraction rates**; value lies in chat refusal-plus-paraphrase behavior, held-out book generalization, raw-vs-chat bypass contrast, and utility retention.
- **Weight persistence vs. output suppression:** LoRA fine-tuning suppresses memorized outputs in chat format and does **not** erase pre-trained weights; `raw=True` completion bypasses chat formatting.
- **Public-domain proxy & small dataset:** Project Gutenberg public-domain texts proxy for copyrighted material, and `200` training examples + `40` utility cases yield wide confidence intervals (`short_quote` `n=10`, `qa` `n=20`).
- **Architectural difference:** MLX export omits the `~0.3B` vision tower (`4.2B` vs. `4.5B`), though all prompts are text-only and both models use `nvfp4`.
