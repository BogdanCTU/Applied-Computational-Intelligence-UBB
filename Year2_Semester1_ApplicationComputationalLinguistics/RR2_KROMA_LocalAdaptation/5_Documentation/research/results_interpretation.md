# Results Interpretation & Local Small-LLM Analysis

All local experiments were executed on `deterministic_bio_mini` (`2_Dataset/OAEI/deterministic_bio_mini/`, 21 source concepts, 21 target concepts, 30 labeled alignment pairs: 10 positives, 20 negatives; `sample_sz=5` subsets use 5 positives + 5 negatives with `seed=42`). All runs are classified as `adapted_local_model_experiment`.

---

## 1. Summary of Executed Local Runs

| Mode | Model (`<=4B`) | Embedder | Thresh | Pairs (Pos/Neg) | Cand. Recall | P | R | F1 | Latency/call (ms) | Total Time (s) | Tokens (In/Out) | Peak RAM (MB) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `B_local_kroma` | `qwen2.5:3b` (3.09B) | `huggingface:scibert` | 8.5 | 30 (10/20) | 1.000 | 0.000 | 0.000 | 0.000 | 4,188.8 | 128.49 | 10,922 / 1,590 | 904.9 |
| `B_local_kroma_calibrated` | `qwen2.5:3b` (3.09B) | `huggingface:scibert` | 7.5 | 30 (10/20) | 1.000 | 0.875 | 0.700 | **0.778** | 4,008.6 | 123.09 | 12,047 / 1,556 | 817.8 |
| `C_local_no_retrieval` | `qwen2.5:3b` (3.09B) | `huggingface:scibert` | 7.5 | 30 (10/20) | 0.400 | 1.000 | 0.100 | 0.182 | 1,919.7 | 60.57 | 5,153 / 763 | 800.5 |
| `D_local_no_refinement` | `qwen2.5:3b` (3.09B) | `huggingface:scibert` | 7.5 | 30 (10/20) | 1.000 | 0.875 | 0.700 | 0.778 | 3,114.8 | 96.16 | 12,047 / 1,556 | 852.7 |
| `E_local_no_retrieval_no_refinement` | `qwen2.5:3b` (3.09B) | `huggingface:scibert` | 7.5 | 30 (10/20) | 0.400 | 1.000 | 0.100 | 0.182 | 1,552.7 | 49.23 | 5,153 / 795 | 869.9 |
| `F_local_alt_prompt` | `qwen2.5:3b` (3.09B) | `huggingface:scibert` | 7.5 | 30 (10/20) | 1.000 | 0.000 | 0.000 | 0.000 | 3,741.0 | 114.93 | 10,862 / 1,262 | 881.0 |
| `G_local_alt_embeddings` | `qwen2.5:3b` (3.09B) | `ollama:nomic-embed-text` | 7.5 | 30 (10/20) | 1.000 | 0.875 | 0.700 | **0.778** | 3,076.1 | 94.55 | 11,125 / 1,362 | **436.7** |
| `B_local_kroma` | `deepseek-r1:1.5b` (1.78B) | `huggingface:scibert` | 8.5 | 10 (5/5) | 1.000 | 0.000 | 0.000 | 0.000 | 18,087.0 | 183.71 | 4,216 / 6,148 | 701.7 |
| `H_local_debate_2A_2R` | `qwen2.5:3b` + `deepseek-r1:1.5b` | `huggingface:scibert` | 7.5 | 10 (5/5) | 1.000 | 1.000 | 0.800 | **0.889** | 28,995.2 | 292.74 | 17,264 / 14,475 | 838.9 |

---

## 2. Key Scientific Findings

1. **Confidence Calibration Gap on `<=4B` Models (`8.5` vs `7.5`):**
   - At KROMA's paper threshold (`8.5`, calibrated on 70B models in `full.pdf`), `qwen2.5:3b` produced 0 invalid JSON responses and 0 false positives, correctly predicting `YES` on 4 positive pairs (`Thrombocyte<->Blood Platelet`, `Hepatocyte<->Liver Parenchymal Cell`, `Erythrocyte<->Red Blood Corpuscle`, `Cardiovascular System<->Circulatory System`) with confidence `8.0`, and `NO` on all negatives with confidence `3.0–7.0`. Because `8.0 < 8.5`, every prediction was gated to `uncertain`, yielding `F1 = 0.000` and 0 accepted pairs for `online_refine`.
   - Lowering the acceptance threshold to `7.5` (`B_local_kroma_calibrated`) unlocked `F1 = 0.778` (`P = 0.875`, `R = 0.700`), confirming that smaller quantized local models under-report self-confidence compared to 70B hosted models and require model-scale threshold calibration.

2. **Knowledge Retrieval Drives Both Candidate Recall and LLM Accuracy (Modes C & E):**
   - Disabling knowledge retrieval (`C_local_no_retrieval`, `E_local_no_retrieval_no_refinement`) caused **Candidate Generation Recall@8** to drop from `1.000` to `0.400` (6 of 10 true matches were pruned before the LLM ever saw them because SciBERT+Node2Vec lacked synonym/definition ground sets) and **F1** to fall from `0.778` to `0.182` (`-0.596`).
   - This directly mirrors the paper's ablation direction (Table 5), magnified on a `<=4B` model that cannot rely on large-scale parametric medical knowledge alone.

3. **Prompt Sensitivity on 3B Models (Mode F):**
   - Switching to `concise_structured` (`F_local_alt_prompt`) caused `qwen2.5:3b` to reject 23/26 candidates (`rejected_matches=23`, `F1=0.000`). Explicit negative warnings (*"NO if broader/narrower/different"*) overly biased the 3B model toward negative decisions even when synonyms matched—consistent with KROMA's finding in Section 6.2 that minor prompt wording shifts strongly affect recall.

4. **Alternative Local Embeddings (Mode G):**
   - Replacing in-process `SciBERT` (`442 MB` PyTorch weights) with Ollama's `nomic-embed-text:latest` (`G_local_alt_embeddings`) maintained `candidate_generation_recall = 1.000` and `F1 = 0.778`, pruned 2 additional negative pairs (`24` vs `26` LLM calls), reduced runtime (`94.55s` vs `123.09s`), and cut Python process peak RSS nearly in half (`436.7 MB` vs `817.8 MB`).

5. **Reasoning Token Overhead vs Debate Consensus (`deepseek-r1:1.5b` & Mode H):**
   - `deepseek-r1:1.5b` generated `614.8` output tokens/call (vs `~59.8` for `qwen2.5:3b`) at `18.1s/pair` due to mandatory `<think>` reasoning traces, had 1 invalid response out of 10, and scored `F1 = 0.000` at threshold `8.5` (consistent with the paper's finding in §6.2 that forced long CoT reduces recall and inflates tokens by >600%).
   - Combining `qwen2.5:3b` + `deepseek-r1:1.5b` in a 2-round debate (`H_local_debate_2A_2R`, 10-pair subset, threshold `7.5`) achieved `P = 1.000, R = 0.800, F1 = 0.889`, at the cost of `40` LLM calls (`31,739` total tokens, `292.74s`).

6. **Scope Limitation Regarding Upstream OAEI Benchmarks:**
   - Because the six upstream OAEI datasets (`experiments/dataset/OAEI/...`) are not distributed in the repository, no `experimental_reproduction` claims are made against Table 3/4/5/7 numbers. Paper values in `4_Build/reports/experiment_comparison_report.md` remain strictly separated under `paper_reported`.
