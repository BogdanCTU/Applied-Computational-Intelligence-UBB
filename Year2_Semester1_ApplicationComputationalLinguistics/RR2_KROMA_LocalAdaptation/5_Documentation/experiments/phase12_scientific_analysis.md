# Phase 12 — Scientific Analysis & Cross-Track Evaluation

**Date:** 2026-11-29  
**Generated Data Artifacts:** `4_Build/phase12_analysis/` (`per_track_comparison.csv`, `aggregate_summary.csv`, `full_comparison.json`, `comparison_report.md`, `pr_curve_data.json`, `threshold_sensitivity.csv`, `runtime_efficiency.csv`, `ablation_deltas.csv`, `model_comparison.csv`).

---

## 1. Strict Result Category Separation

To prevent conflating incompatible experimental conditions, all metrics in this study remain partitioned into four non-overlapping provenance categories:

1. **`paper_reported` (ISWC 2025 `full.pdf`, Tables 3, 4, 5, 7):** Original author results on non-bundled preprocessed CSVs (`1,000` pairs per OAEI track; hosted Llama-3.3-70B, GPT-4o-mini, Llama-3.2-3B, and Qwen2.5-1.5B). Reference-only.
2. **`historical_invalid_diagnostic` (`4_Build/metrics/`, Phase 5):** Nine pre-audit diagnostic runs on `deterministic_bio_mini` (`30` pairs, invalidated by Phase 7 Defects C1 demo ground-truth leakage and C2 in-sample threshold tuning). Preserved immutable as historical baseline (`combined SHA-256 = 9e17c6f7...`).
3. **`phase10_leakage_free_mini` (`4_Build/phase10_mini_revalidation/` + `4_Build/phase10_calibration_check/`):** Nine leakage-free zero-shot revalidation runs (`8` comparable fixed-reference runs at threshold `8.5` + `1` held-out calibration check) on `deterministic_bio_mini` (`30` pairs). Protocol verification only; zero generalization claims.
4. **`phase11_oaei_benchmark` (`4_Build/phase11_oaei_benchmarks/`):** Twenty leakage-free, independently verified runs across all **6 official OAEI benchmarks** (`N=250` pairs/track: `50` official positives + `200` Bio-ML/lexical hard negatives; strict zero-shot `train_ratio=0.0`, `20%` held-out calibration / `80%` blind test = `200` test pairs per track).

---

## 2. Phase 11 OAEI Primary Baseline Summary (`qwen2.5:3b` vs Paper Reference)

| Track | Test Pairs | Held-Out Cal. $\tau$ | Cand. Recall@25 | P | R | **F1** [95% CI] | Raw F1 | AP | Paper 70B F1 | Retention vs 70B | Paper Qwen-1.5B F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `mouse_human` | 200 | 8.0 | 0.340 | 0.833 | 0.125 | **0.217** [0.050, 0.368] | 0.217 | 0.427 | 0.9494 | 22.9% | 0.8360 |
| `ncit_doid` | 200 | 9.5 | 0.060 | 0.000 | 0.000 | **0.000** [0.000, 0.000] | 0.095 | 0.270 | 0.9863 | 0.0% | 0.9740 |
| `envo_sweet` | 200 | 9.5 | 0.160 | 0.000 | 0.000 | **0.000** [0.000, 0.000] | 0.049 | 0.332 | 0.9200 | 0.0% | 0.7980 |
| `mi_matonto` | 200 | 9.5 | 0.260 | 1.000 | 0.175 | **0.298** [0.130, 0.455] | 0.320 | 0.448 | 0.6125 | 48.6% | 0.6130 |
| `yago_wikidata` | 200 | 8.0 | 0.700 | 0.903 | 0.700 | **0.789** [0.667, 0.886] | 0.789 | 0.757 | 0.9554 | **82.6%** | 0.9550 |
| `nell_dbpedia` | 200 | 8.0 | 0.780 | 1.000 | 0.475 | **0.644** [0.473, 0.772] | 0.644 | 0.758 | 0.9708 | **66.3%** | 0.9500 |
| **Macro Avg (All 6)** | **1,200** | — | **0.383** | **0.623** | **0.246** | **0.325** | **0.352** | **0.499** | **0.8991** | **36.1%** | **0.8543** |
| **Micro Avg (All 6)** | **1,200** | — | — | **0.937** | **0.246** | **0.389** | — | — | — | — | — |

*(Note: Subset macro F1 on `kg_and_mse_3_tracks` (`mi_matonto`, `yago_wikidata`, `nell_dbpedia`) = **0.577** (`68.2%` of paper 70B `0.8462`), versus `0.072` on `biomedical_and_bio_env_3_tracks`.)*

---

## 3. Research Questions Answered Objectively

### RQ1: How much of KROMA's ontology-matching performance can be retained using locally executed `<= 4B` LLMs (`qwen2.5:3b`)?
Across all 6 official OAEI tracks evaluated under strict zero-shot, leakage-free top-25 candidate filtering (`N=200` test pairs/track), `qwen2.5:3b` (`3.09B`) retains **`36.1%` macro F1** (`0.325` vs `0.8991` paper Llama-3.3-70B) and achieves **`0.389` micro F1** with **`0.937` micro precision** (`59 TP, 4 FP` across `1,200` test pairs). Retention splits starkly by track regime: on flat CommonKG schemas (`yago_wikidata`, `nell_dbpedia`) where candidate selection passes 70–78% of positives, `qwen2.5:3b` retains **`82.6%`** (`0.789`) and **`66.3%`** (`0.644`) of Llama-3.3-70B performance. Conversely, on hierarchical biomedical/environmental tracks (`mouse_human`, `ncit_doid`, `envo_sweet`), structural embedding mismatch during top-25 pruning plus calibration sparsity collapses retention to **`0%–22.9%`**. Importantly, whenever true pairs survive to the LLM, `qwen2.5:3b` maintains **`0.800–1.000` raw precision** across every track.

### RQ2: Why do performance outcomes diverge sharply across OAEI tracks (`mouse_human`, `ncit_doid`, `envo_sweet`, `mi_matonto`, `yago_wikidata`, `nell_dbpedia`)?
Two measurable mechanisms drive cross-track variance ($r$ between `cand_recall` and `F1` dominates everything):
1. **Unaligned `Node2Vec` concatenation over hierarchical vs flat graphs:** Upstream `combine_embeddings` (`src/kroma/algorithms/node2vec.py`) runs `train_node2vec` separately for source and target keys and concatenates unnormalized 128-d structural vectors onto 768-d SciBERT text vectors. On multi-thousand-node hierarchical taxonomies (`ncit_doid`: 3,909 scoped nodes; `envo_sweet`: 2,717 nodes; `mouse_human`: 3,473 nodes), independent random-walk coordinates introduce unaligned directional noise that drops `Candidate Recall@25` to **`0.060`** (`ncit_doid`), **`0.160`** (`envo_sweet`), and **`0.340`** (`mouse_human`). On flat CommonKG ontologies (`0` `subClassOf` edges -> all-zero Node2Vec vectors), SciBERT operates uncorrupted, reaching **`0.700`** (`yago_wikidata`) and **`0.780`** (`nell_dbpedia`).
2. **Domain terminology vs general vocabulary:** `mi_matonto` mixes chemical symbols (`Ar`, `Au`, `Ca`), compound physical quantities, and zero synonyms on the MI side, causing both SciBERT pruning (`0.260`) and LLM lexical confusion (e.g., rejecting `Ar <-> Argon`).

### RQ3: What is the measured contribution of knowledge retrieval (`Mode B` vs `Mode C`/`Mode E`)?
Knowledge retrieval produces the **largest positive component gain** whenever ontologies contain opaque IDs or rich dictionary annotations:
- **`mouse_human` (Phase 11):** Disabling retrieval drops `Cand. Recall@25` from `0.340 -> 0.040` (`-0.300`), `AP` from `0.427 -> 0.290` (`-0.137`), and `F1` from `0.217 -> 0.000` (`-0.217`), because raw IDs (`MA_0002394` vs `NCI_C53078`) carry zero lexical overlap without retrieved labels/synonyms.
- **`mi_matonto` (Phase 11):** Disabling retrieval halves `F1` from `0.298 -> 0.140` (`-0.158`, `Recall: 0.175 -> 0.075`) as SciBERT loses MatOnto `rdfs:comment` definitions.
- **`deterministic_bio_mini` (Phase 10):** Disabling retrieval collapses `Cand. Recall@5` from `1.000 -> 0.300` (`-0.700`), `AP` from `0.768 -> 0.485` (`-0.283`), and `Raw F1` from `0.571 -> 0.000`.
- **`yago_wikidata` (Phase 11):** Removing retrieval yields **`+0.000` F1 delta** (`0.789 -> 0.789`, `AP: 0.757 -> 0.761`) because the official CommonKG RDF files contain `0` synonyms, `0` definitions, and `0` `subClassOf` edges, making dictionary/hierarchy retrieval a no-op against self-descriptive class names.

### RQ4: Does structural ontology refinement (`online_refine` / `offline_refine`) improve matching on real benchmarks under `<= 4B` models?
**No measurable F1 gain was observed (`ΔF1 = +0.000` on every tested track):** Comparing `Mode D` (`enable_refinement=False`) against `Mode B` (`enable_refinement=True`) yields identical test F1 on `mouse_human` (`0.217`, `ΔAP = -0.004`), `mi_matonto` (`0.298`, `ΔAP = 0.000`), `yago_wikidata` (`0.789`, `ΔAP = -0.004`), and `deterministic_bio_mini` (`0.000`). Although `online_refine` actively executed and merged equivalence blocks on `mouse_human` (`3,473 -> 3,465` blocks), `yago_wikidata` (`133 -> 131` blocks), and `mi_matonto` (`7` online calls), `affected_pairs = 0` across all runs (zero bisimulation conflicts deferred to `expert_reviews.csv`). Unlike the paper's 1,000-pair dense evaluations where merged ancestor blocks cascade across many shared parents, sparse surviving candidate pairs (`7–100` pairs) plus `0` hierarchy edges on CommonKG prevent refinement from flipping test decisions.

### RQ5: How critical is held-out threshold calibration compared to the fixed `8.5` paper threshold, and what are its failure modes?
Held-out calibration is **essential when sufficient positives reach the LLM, yet brittle under extreme candidate pruning**:
- On **`yago_wikidata`** and **`nell_dbpedia`**, `qwen2.5:3b` systematically assigns `conf = 8.0` to valid `YES` predictions (`(Pharyngitis, pharyngitis)`, `(alkane, Alkane)`, many CommonKG matches). Using the fixed paper threshold `8.5` caps both tracks at **`F1 = 0.333`**, whereas held-out calibration selects **`8.0`** cleanly from the 50-pair calibration split and boosts test F1 to **`0.789`** (`+0.456`) and **`0.644`** (`+0.311`).
- Conversely, when `top_k=25` prunes almost all positives in the 50-pair calibration split (`ncit_doid`: only `7` test & `~1–2` cal pairs survived; `envo_sweet`: `15` test pairs survived), calibration either observes `F1 = 0.0` across all candidate thresholds and defaults to the highest conservative tie-breaker **`9.5`**, rejecting valid `conf=8.0` predictions (`ncit_doid` `raw_F1=0.095 -> F1@9.5=0.0`; `envo_sweet` `raw_F1=0.049 -> F1@9.5=0.0`). On `mi_matonto` with `deepseek-r1:1.5b`, calibration picked `9.5` (`F1=0.049`) despite `8.5` giving `0.1395`. Using lower-variance out-of-sample metrics (e.g., macro validation on larger calibration pools after fixing candidate recall) is clearly necessary.

### RQ6: How do `qwen2.5:3b` (`3.09B`) and `deepseek-r1:1.5b` (`1.78B`) compare within the strict `<= 4B` limit?
`qwen2.5:3b` overwhelmingly dominates `deepseek-r1:1.5b` in accuracy, format reliability, latency, and token economy:
- **Phase 11 (`mi_matonto`):** `qwen2.5:3b` achieves **`F1 = 0.298` (`AP = 0.448`, `0/27` invalid JSON, `1,689 ms/req`, `434 tok/pair`, `72.4s` wall)** versus `deepseek-r1:1.5b`'s **`F1 = 0.049` (`AP = 0.320`, `10/27` = `37.0%` invalid/malformed responses, `15,252 ms/req`, `973 tok/pair`, `477.2s` wall)** — **`6.1x` higher F1** and **`9.0x` lower latency/request**.
- **Phase 10 (`deterministic_bio_mini`):** `qwen2.5:3b` achieves `raw_F1 = 0.571, AP = 0.768, 0/23 invalid, 2,118 ms/req` vs `deepseek-r1:1.5b`'s `raw_F1 = 0.000, AP = 0.285, 5/23 (21.7%) invalid, 8,312 ms/req, 10x output tokens`. Reasoning CoT (`<think>`) on a 1.5B quantized model exhausts token budgets without improving ontology matching.

### RQ7: How does domain-specialized `SciBERT` compare against local Ollama `nomic-embed-text` (`Mode G`)?
Embedding effectiveness is **strongly domain-dependent**:
- On **`mouse_human`** (biomedical OBO/NCI anatomy), SciBERT (`Cand. Recall@25 = 0.340, F1 = 0.217, AP = 0.427`) outperforms `nomic-embed-text` (`Cand. Recall@25 = 0.040, F1 = 0.000, AP = 0.255`) because biomedical vocabulary requires specialized scientific subwords.
- On **`mi_matonto`** (materials science), `nomic-embed-text` **nearly doubles** `Cand. Recall@25` (`0.500` vs `0.260` SciBERT!) and lifts **`AP` from `0.448 -> 0.696` (`+0.248`)**, matching `F1 = 0.298` (`Raw F1: 0.360` vs `0.320`), because general technical English compounds (`MagneticSusceptibility`, `CrystalStructure`) align better in general-purpose `nomic-embed-text` space (once Ollama's `/api/embed` payload is chunked at `32` strings).

### RQ8: How do alternative prompt engineering (`concise_structured`, `Mode F`) and multi-agent debate (`Mode H`) affect small local LLMs?
- **Prompt Structure (`Mode F`):** On zero-shot `deterministic_bio_mini` (`threshold=8.5`), `concise_structured` raised `AP` from `0.768 -> 0.935` and `F1@8.5` from `0.000 -> 0.333` (`-16.5%` tokens). On OAEI tracks with held-out calibration, however, shorter prompts slightly reduced recall (`mouse_human`: `0.217 -> 0.140`, `mi_matonto`: `0.298 -> 0.255`), indicating that complex real-world concepts benefit from full structured field hints when thresholds are already calibrated.
- **Multi-Agent Debate (`Mode H`, Phase 10):** Combining `qwen2.5:3b + deepseek-r1:1.5b` (`2` agents x `2` rounds = `4` calls/pair) under order-independent `abstain` tie resolution inflated wall time **`9.6x`** (`488.0s` vs `50.8s`), consumed **`21.1x` output tokens** (`30,421` vs `1,440`), and degraded `AP` (`0.680` vs `0.768`), confirming that homogeneous or asymmetrically weak debate partners do not compensate for a 1.5B bottleneck.

### RQ9: What are the computational, latency, and token-efficiency characteristics of local adaptation?
On Apple Silicon ARM64 (16 GB RAM, Ollama 0.40):
- Cold SciBERT + Node2Vec preprocessing dominates startup on multi-thousand-node graphs (`mouse_human`: `254s` uncached -> `4.5s` cached; `ncit_doid`: `261s`), whereas `yago_wikidata`/`nell_dbpedia` take `< 0.35s`.
- `qwen2.5:3b` inference averages **`1,689–2,362 ms/request`** in Batch 1 (rising to `3,425–4,122 ms` under long sessions/Batch 3) using only **`370–586 tokens/pair`** (`~60–75` output tokens/pair). Full 250-pair OAEI runs take **`72–355 s`** wall clock with `top_k=25` candidate pruning.
- `deepseek-r1:1.5b` averages **`8,312–15,252 ms/request`** at **`973–1,034 tokens/pair`**, making full 1,000-pair multi-round debate runs computationally impractical locally without smaller candidate pools.

### RQ10: What are the principal failure modes and remaining limitations?
Auditing saved Phase 11 predictions identifies four concrete failure modes:
1. **Stage-7 Candidate Pruning Dominance (Largest Error Source):** `37/40` (`ncit_doid`), `32/40` (`envo_sweet`), `27/40` (`mi_matonto`), and `23/40` (`mouse_human`) test positives were pruned before LLM invocation due to unaligned `Node2Vec` concat + strict `top_k=25`.
2. **Calibration Fallback Over-Conservatism:** When candidate pruning starves the 50-pair calibration split of positives, descending F1 tie-breaking selects `9.5`, suppressing valid `conf=8.0` matches (e.g., `(Pharyngitis, pharyngitis)`, `(alkane, Alkane)`).
3. **3B Ontological Granularity & Domain Confusion:** Observed real prediction errors include granularity over-merging (`trigeminal V nerve ophthalmic division <-> Trigeminal_Nerve` FP; `BusStation <-> bus_stop` FP) and symbol/synonym misses (`Ar <-> Argon` rejected as unrelated entities; `sensory organ <-> Organ_of_the_Special_Sense` rejected).
4. **Methodology Scope Limits:** Evaluations use uniform deterministic `N=250` slices (`50` positives, `200` hard negatives, 2-hop ontology scoping on large OWL graphs) rather than the paper's full 1,000-pair (`4,686`-positive Bio-ML) matrices due to sequential local inference time bounds; zero-shot (`n_shot_demo=0`) eliminates demonstration leakage but leaves potential in-context few-shot gains unmeasured on `train_split` folds.
