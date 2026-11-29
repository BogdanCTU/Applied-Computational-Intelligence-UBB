# Phase 10 — Leakage-Free Revalidation on `deterministic_bio_mini`

**Date:** 2026-11-28  
**Protocol:** Zero-shot (`train_ratio=0.0`, `n_shot_demo=0`), identical full evaluation manifest (`30` pairs, `10` positives / `20` negatives, `split_manifest_sha256=529864a87b905e0ef5ad215488e3075c6f15903782b21bd9a0bf1328b18f2fee`), `top_k=5`, `confidence_threshold=8.5` (`fixed_reference`), `debate_tie_policy="abstain"`, `seed=42`.  
**Artifact Isolation:** All artifacts written strictly to `4_Build/phase10_mini_revalidation/` and `3_Temporal/phase10/`; zero historical Phase 5 files modified.  
**Independent Verification:** `1_Source/evaluation/independent_verifier.py` confirmed exact (`< 1e-5`) agreement between saved prediction `.jsonl` files and `.json` metrics across all `8` matrix runs + `1` calibration check (`0` ground-truth leakage keys, `0` partition overlap, `parameter_count <= 4B`). `check_experiment_comparability(runs_1_to_8, strict=True)` passed with `warnings=[]`.

> **Scientific Caveat:** `deterministic_bio_mini` contains `30` pairs (`10` positives, `20` negatives) and serves exclusively as a controlled protocol/ablation revalidation fixture, not an OAEI generalization benchmark.

---

## 1. Leakage-Free Revalidation Matrix Results (`8` Comparable Runs)

| Run # | Experiment ID (Prefix) | Mode | Model | Embedder | Ret / Ref | Prompt | Cand. Rec. | Cand. Pairs | P / R / F1 (`@8.5`) | Raw P / R / F1 | AP | Acc / Rej / Unc (Inv) | Req Lat (ms) | Wall (s) | Tokens (In / Out) |
| :---: | :--- | :--- | :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 1 | `20261128T200738Z_..._02e8acf7` | `B_local_kroma_v2` | `qwen2.5:3b` | SciBERT | On / On | `standard` | 1.000 | 23 | 0.000 / 0.000 / **0.000** | 1.000 / 0.400 / **0.571** | 0.768 | 0 / 0 / 23 (0) | 2,117.9 | 50.81 | 9,622 / 1,440 |
| 2 | `20261128T200828Z_..._44e1262f` | `C_local_no_retrieval_v2` | `qwen2.5:3b` | SciBERT | **Off** / On | `standard` | 0.300 | 9 | 0.000 / 0.000 / **0.000** | 0.000 / 0.000 / **0.000** | 0.485 | 0 / 0 / 9 (0) | 1,707.7 | 16.85 | 3,305 / 450 |
| 3 | `20261128T200845Z_..._d3f2ffbb` | `D_local_no_refinement_v2` | `qwen2.5:3b` | SciBERT | On / **Off** | `standard` | 1.000 | 23 | 0.000 / 0.000 / **0.000** | 1.000 / 0.400 / **0.571** | 0.768 | 0 / 0 / 23 (0) | 1,397.3 | 33.47 | 9,622 / 1,440 |
| 4 | `20261128T200919Z_..._c4d16cac` | `E_local_no_ret_no_ref_v2` | `qwen2.5:3b` | SciBERT | **Off** / **Off** | `standard` | 0.300 | 9 | 0.000 / 0.000 / **0.000** | 0.000 / 0.000 / **0.000** | 0.485 | 0 / 0 / 9 (0) | 1,202.1 | 12.14 | 3,305 / 482 |
| 5 | `20261128T200931Z_..._1601970e` | `F_local_alt_prompt_v2` | `qwen2.5:3b` | SciBERT | On / On | `concise_structured` | 1.000 | 23 | 1.000 / 0.200 / **0.333** | 1.000 / 0.200 / **0.333** | **0.935** | 2 / 3 / 18 (0) | 1,793.9 | 42.56 | 7,365 / 1,284 |
| 6 | `20261128T201014Z_..._29d97861` | `G_local_alt_embed_v2` | `qwen2.5:3b` | `nomic-embed-text` | On / On | `standard` | 1.000 | 21 | 0.000 / 0.000 / **0.000** | 1.000 / 0.400 / **0.571** | 0.772 | 0 / 0 / 21 (0) | 1,599.4 | 33.79 | 8,776 / 1,261 |
| 7 | `20261128T201145Z_..._a...` *(Run 7)* | `B_local_kroma_v2` | `deepseek-r1:1.5b` | SciBERT | On / On | `standard` | 1.000 | 23 | 0.000 / 0.000 / **0.000** | 0.000 / 0.000 / **0.000** | 0.285 | 0 / 0 / 23 (**5**) | 8,311.6 | 192.99 | 9,392 / **14,390** |
| 8 | `20261128T201502Z_..._b55fa011` | `H_local_debate_v2` | `qwen2.5:3b`+`deepseek-r1:1.5b` | SciBERT | On / On | `standard` | 1.000 | 23 | 0.000 / 0.000 / **0.000** | 1.000 / 0.400 / **0.571** | 0.680 | 0 / 0 / 23 (0) | 5,280.5 *(21,122/pair)* | 487.99 | 37,098 / 30,421 |

---

## 2. Standalone Held-Out Calibration Verification (`Run 09`, `4_Build/phase10_calibration_check/`)

- **Experiment ID:** `20261128T201059Z_B_local_kroma_held_out_cal_check_deterministic_bio_mini_qwen2.5_3b_be25a5eb`
- **Split (`seed=42`):** `train=6` pairs (`2 pos / 4 neg`, `n_shot_demo=4` from train only), `calibration=6` pairs (`2 pos / 4 neg`), `test=18` pairs (`6 pos / 12 neg`). Zero overlap verified (`train ∩ cal = cal ∩ test = train ∩ test = ∅`).
- **Held-Out Threshold Calibration:** Selected `confidence_threshold = 8.0` strictly from the 6-pair calibration split.
- **Test Performance:** `cand_recall_full = 0.600`, `cand_recall_in_split = 1.000`, `TP=2, FP=1, FN=4, TN=11`, **`P=0.667, R=0.333, F1=0.444`**, **`AP=0.813`**, `accepted=3, rejected=12, uncertain=0`, `online_refinement=15 invocations`.

---

## 3. Key Scientific Observations from Phase 10 Revalidation

1. **Knowledge Retrieval Drives Both Candidate Coverage and Discriminative Ranking:** Removing retrieval (`Mode C` and `Mode E`) dropped `Candidate Recall@5` from **`1.000` -> `0.300`**, `AP` from **`0.768` -> `0.485`** (`-0.283`), and `Raw F1` from **`0.571` -> `0.000`**.
2. **Confidence Calibration Bottleneck on Small Local Models:** At paper threshold `8.5`, zero-shot `qwen2.5:3b` (`Mode B`) refused to cross `8.5` confidence on all 23 candidate pairs (`uncertain=23`, `F1@8.5=0.000`), even though its raw decisions achieved `Precision=1.000, Recall=0.400, Raw F1=0.571`. Lowering the threshold via held-out calibration (`8.0` in Run 09) or using `concise_structured` prompting (`Mode F`, `F1@8.5=0.333`, `AP=0.935`) unlocked decisive predictions (`accepted+rejected > 0`) and triggered online refinement.
3. **Refinement Effect Depends on Accepted/Rejected Coverage:** Because `Mode B` had `accepted=0, rejected=0` at `threshold=8.5`, `online_refine` received `0` confident merge/split decisions (`refinement_affected_pairs=0`), yielding identical metrics to `Mode D`. On Run 09 (`threshold=8.0`) and `Mode F` (`concise_structured`), confident decisions triggered `online_refine` `15` and `5` times respectively, validating end-to-end refinement wiring when predictions pass the confidence gate. Larger OAEI tracks with held-out calibration are required to measure refinement's downstream impact accurately.
4. **DeepSeek-R1 1.5B Tradeoff & Debate Cost:** Zero-shot `deepseek-r1:1.5b` incurred `5/23` (`21.7%`) malformed JSON responses, generated `10x` more output tokens (`14,390` vs `1,440`) at `3.9x` higher latency per request (`8,312 ms` vs `2,118 ms`), and scored `AP=0.285` vs `0.768` for `qwen2.5:3b`. In `Mode H` debate (`92` requests across `23` pairs, `tie_policy="abstain"`), combining `qwen2.5:3b` + `deepseek-r1:1.5b` raised wall-clock time to `488.0 s` (`9.6x` `Mode B`) and lowered `AP` (`0.680` vs `0.768`), confirming that pairing a stronger `3B` model with an uncalibrated reasoning `1.5B` model degrades ranking under conservative tie abstention.

---

## 4. Non-Comparable Contrast vs Historical Phase 5 Runs (Audit C Explanation)

*(Phase 5 runs are preserved unmodified in `4_Build/` and strictly separated as `historical_invalid_diagnostic` due to Phase 7 Defects C1 & C2.)*

| Mode / Variant | Phase 5 Invalid Diagnostic F1 (Reason Invalid) | Phase 10 Leakage-Free F1@8.5 | Phase 10 Raw F1 | Phase 10 AP | Scientific Explanation of Delta |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `B_local_kroma` (`thresh=7.5` / `8.5`, `qwen2.5:3b`) | `0.778` @`7.5` *(C1 demo leakage + C2 in-sample threshold)* | `0.000` @`8.5` | `0.571` | `0.768` | Phase 5 leaked evaluated labels into dynamic few-shot prompts AND fitted `7.5` on the test set; removing both eliminates inflated `TP=7`. |
| `C_no_retrieval` (`qwen2.5:3b`) | `0.182` @`7.5` *(C1+C2)* | `0.000` @`8.5` | `0.000` | `0.485` | Massive retrieval drop confirmed cleanly without leakage (`cand_rec`: `1.00 -> 0.30`). |
| `F_alt_prompt` (`qwen2.5:3b`) | `0.000` *(historical BUG/mismatch fixed; in Phase 5 all 23 were rejected)* | **`0.333`** | `0.333` | **`0.935`** | In zero-shot leakage-free mode, `concise_structured` became the strongest `qwen2.5:3b` configuration. |
| `H_debate_2A_2R` | `0.889` *(H2 `sample_sz=5` -> 10 pairs + C1+C2 + order-dependent tie break)* | `0.000` | `0.571` | `0.680` | Full 30-pair manifest + zero leakage + `abstain` ties removes artificial `0.889` inflation. |
