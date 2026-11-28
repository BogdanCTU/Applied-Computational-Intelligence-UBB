# KROMA Local Adaptation — Experimental Comparison Report

**Generated:** 2026-11-28T18:52:20.155971+00:00

## 1. Executed Local Experiments (`adapted_local_model_experiment`)

| Experiment ID | Mode | Dataset | Model | Embedder | Thresh | Cand. Recall | P | R | F1 | Raw F1 | Accepted / Rejected / Uncertain | Avg Lat (ms) | Time (s) | Tokens (In/Out) |
| :--- | :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `20261128T174526Z_B_local_kroma_deterministic_bio_mini_qwen2.5_3b_eac6ceac` | `B_local_kroma` | `deterministic_bio_mini` | `qwen2.5:3b` | `huggingface:allenai/scibert_scivocab_uncased` | 8.5 | 1.000 | 0.000 | 0.000 | **0.000** | — | 0/0/26 | 4188.8 | 128.49 | 10922/1590 |
| `20261128T174947Z_B_local_kroma_calibrated_deterministic_bio_mini_qwen2.5_3b_42512e68` | `B_local_kroma_calibrated` | `deterministic_bio_mini` | `qwen2.5:3b` | `huggingface:allenai/scibert_scivocab_uncased` | 7.5 | 1.000 | 0.875 | 0.700 | **0.778** | 0.778 | 8/0/18 | 4008.6 | 123.09 | 12047/1556 |
| `20261128T175156Z_C_local_no_retrieval_deterministic_bio_mini_qwen2.5_3b_f548dc61` | `C_local_no_retrieval` | `deterministic_bio_mini` | `qwen2.5:3b` | `huggingface:allenai/scibert_scivocab_uncased` | 7.5 | 0.400 | 1.000 | 0.100 | **0.182** | 0.182 | 1/0/13 | 1919.7 | 60.57 | 5153/763 |
| `20261128T175302Z_D_local_no_refinement_deterministic_bio_mini_qwen2.5_3b_ee8db9b1` | `D_local_no_refinement` | `deterministic_bio_mini` | `qwen2.5:3b` | `huggingface:allenai/scibert_scivocab_uncased` | 7.5 | 1.000 | 0.875 | 0.700 | **0.778** | 0.778 | 8/0/18 | 3114.8 | 96.16 | 12047/1556 |
| `20261128T175455Z_E_local_no_retrieval_no_refinement_deterministic_bio_mini_qwen2.5_3b_df98db4f` | `E_local_no_retrieval_no_refinement` | `deterministic_bio_mini` | `qwen2.5:3b` | `huggingface:allenai/scibert_scivocab_uncased` | 7.5 | 0.400 | 1.000 | 0.100 | **0.182** | 0.182 | 1/0/13 | 1552.7 | 49.23 | 5153/795 |
| `20261128T175550Z_F_local_alt_prompt_deterministic_bio_mini_qwen2.5_3b_bd877824` | `F_local_alt_prompt` | `deterministic_bio_mini` | `qwen2.5:3b` | `huggingface:allenai/scibert_scivocab_uncased` | 7.5 | 1.000 | 0.000 | 0.000 | **0.000** | 0.000 | 0/23/3 | 3741.0 | 114.93 | 10862/1262 |
| `20261128T175750Z_G_local_alt_embeddings_deterministic_bio_mini_qwen2.5_3b_11c11997` | `G_local_alt_embeddings` | `deterministic_bio_mini` | `qwen2.5:3b` | `ollama:nomic-embed-text:latest` | 7.5 | 1.000 | 0.875 | 0.700 | **0.778** | 0.778 | 8/0/16 | 3076.1 | 94.55 | 11125/1362 |
| `20261128T175937Z_B_local_kroma_deterministic_bio_mini_deepseek-r1_1.5b_7c7e8163` | `B_local_kroma` | `deterministic_bio_mini` | `deepseek-r1:1.5b` | `huggingface:allenai/scibert_scivocab_uncased` | 8.5 | 1.000 | 0.000 | 0.000 | **0.000** | 0.000 | 0/0/10 | 18087.0 | 183.71 | 4216/6148 |
| `20261128T180247Z_H_local_debate_2A_2R_deterministic_bio_mini_qwen2.5_3b_be23d660` | `H_local_debate_2A_2R` | `deterministic_bio_mini` | `qwen2.5:3b+deepseek-r1:1.5b` | `huggingface:allenai/scibert_scivocab_uncased` | 7.5 | 1.000 | 1.000 | 0.800 | **0.889** | 0.889 | 4/0/6 | 28995.2 | 292.74 | 17264/14475 |

## 2. Original Paper Reference (`paper_reported` — ISWC 2025 `full.pdf`)

> Note: Upstream OAEI benchmark CSVs are not bundled in the repository. Paper numbers below are reference-only and never mixed with local runs.

| Dataset | Mode | Model | Precision | Recall | F1 |
| :--- | :--- | :--- | :---: | :---: | :---: |
| `mouse_human` | `A_full_kroma` | `meta-llama/Llama-3.3-70B` | 0.9078 | 0.9950 | 0.9494 |
| `mouse_human` | `A_no_refinement` | `meta-llama/Llama-3.3-70B` | 0.9234 | 0.9016 | 0.9125 |
| `mouse_human` | `A_no_retrieval` | `meta-llama/Llama-3.3-70B` | 1.0000 | 0.7636 | 0.8659 |
| `mouse_human` | `A_full_kroma` | `Qwen2.5-1.5B (Table 4)` | — | — | 0.8360 |
| `ncit_doid` | `A_full_kroma` | `meta-llama/Llama-3.3-70B` | 0.9759 | 0.9969 | 0.9863 |
| `ncit_doid` | `A_full_kroma` | `Qwen2.5-1.5B (Table 4)` | — | — | 0.9740 |
| `nell_dbpedia` | `A_full_kroma` | `meta-llama/Llama-3.3-70B` | 0.9432 | 1.0000 | 0.9708 |
| `nell_dbpedia` | `A_full_kroma` | `Qwen2.5-1.5B (Table 4)` | — | — | 0.9500 |
| `yago_wikidata` | `A_full_kroma` | `meta-llama/Llama-3.3-70B` | 0.9180 | 0.9960 | 0.9554 |
| `yago_wikidata` | `A_full_kroma` | `Llama-3.2-3B (Table 7)` | 0.8909 | 0.9800 | 0.9333 |
| `envo_sweet` | `A_full_kroma` | `gpt-4o-mini` | 0.8723 | 1.0000 | 0.9318 |
| `envo_sweet` | `A_full_kroma` | `Qwen2.5-1.5B (Table 4)` | — | — | 0.7980 |
| `mi_matonto` | `A_full_kroma` | `meta-llama/Llama-3.3-70B` | 0.4574 | 0.9269 | 0.6125 |
| `mi_matonto` | `A_full_kroma` | `Llama-3.2-3B (Table 7)` | 0.5636 | 0.6200 | 0.5905 |
