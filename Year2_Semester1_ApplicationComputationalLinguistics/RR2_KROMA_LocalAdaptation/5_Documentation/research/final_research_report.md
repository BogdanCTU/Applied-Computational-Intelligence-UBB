# Final Research Report: Reproducing and Adapting KROMA with Local <=4B Language Models under Python 3.13

## 1. Title & Metadata
- **Project:** KROMA Local Adaptation — Python 3.13 & Local `<= 4B` Ollama Inference
- **Primary Paper Evaluated:** Lam Nguyen, Erika Barcelos, Roger French, and Yinghui Wu, *"KROMA: Ontology Matching with Knowledge Retrieval and Large Language Models"*, ISWC 2025 (`full.pdf`, `DOI: 10.1007/978-3-032-09527-5_34`)
- **Runtime Environment:** Python `3.13.16` (`.venv`), Apple Silicon `arm64`, macOS, 16 GB RAM, Ollama `0.40.19`
- **Eligible Local LLMs Verified (`/api/show <= 4,000,000,000`):** `qwen2.5:3b` (`3,085,938,688` params), `deepseek-r1:1.5b` (`1,777,088,000` params)
- **Date:** 2026-11-29
- **Status:** Phases 1–13 Complete; `44` automated tests passing; `29` leakage-free runs (`9` Phase 10 + `20` Phase 11) independently verified; `57` historical Phase 5 artifacts preserved unmodified (`SHA-256 = 9e17c6f751c6bdbf2b5a1cef88773c9594f2b525b20e38cfdd941fa51059942f`).

---

## 2. Abstract
This study investigates the scientific reproducibility and local deployability of **KROMA** (ISWC 2025) when proprietary or data-center-scale hosted models (Llama-3.3-70B, GPT-4o-mini) are replaced by locally executed Ollama language models strictly capped at `<= 4B` parameters on consumer ARM64 hardware under Python 3.13. Beginning from an intact copy of upstream `src/kroma/`, we resolved Python 3.13 incompatibility (`Node2Vec`/SciPy/CUDA pins), implemented a strict `/api/show` parameter verifier, acquired and validated all six official OAEI benchmark suites (`mouse_human`, `ncit_doid`, `envo_sweet`, `mi_matonto`, `yago_wikidata`, `nell_dbpedia`), audited initial diagnostic runs (uncovering and fixing ground-truth demonstration leakage, test-set threshold tuning, disconnected structural refinement, and latency artifacts), and executed `9` leakage-free mini revalidation runs plus `20` controlled OAEI benchmark runs (`N=250` pairs/track, `50` held-out calibration / `200` blind test). Under strict zero-shot leakage-free top-25 filtering, `qwen2.5:3b` (`3.09B`) retains **`36.1%` macro F1** (`0.325` vs `0.8991` paper Llama-3.3-70B; micro `P=0.937`, micro `F1=0.389`) across all 6 tracks, reaching **`82.6%` retention** (`0.789`) on `yago_wikidata` and **`66.3%`** (`0.644`) on `nell_dbpedia`, while collapsing to `0.000–0.298` on hierarchical biomedical/environmental tracks due to unaligned `Node2Vec` candidate pruning (`Cand. Recall@25 = 0.06–0.34`) rather than LLM precision failure.

---

## 3. Introduction
Modern ontology matching increasingly relies on Retrieval-Augmented Generation (RAG) paired with Large Language Models (LLMs), exemplified by KROMA. However, hosted 70B+ APIs introduce API costs, data-privacy exposure, and reproducibility drift when upstream endpoints evolve or datasets are unbundled. Adapting such pipelines to **sub-4B local models** tests whether KROMA's retrieval ground sets, joint textual-structural candidate filtering, bisimulation-inspired ontology refinement, and multi-agent debate transfer to compact models under realistic experimental controls.

---

## 4. Research Questions
**Core Question:** *How much of KROMA's ontology-matching performance can be retained when replacing its hosted LLM with a locally executed model containing no more than 4 billion parameters, while preserving the original retrieval, embedding, and refinement methodology?*

This decomposes into ten empirical sub-questions (`RQ1`–`RQ10`) spanning retention (`RQ1`), cross-track mechanisms (`RQ2`), retrieval (`RQ3`), refinement (`RQ4`), confidence calibration (`RQ5`), 3B vs 1.5B scaling (`RQ6`), embeddings (`RQ7`), prompts and debate (`RQ8`), compute efficiency (`RQ9`), and error modes (`RQ10`).

---

## 5. Background & Original KROMA Methodology (`full.pdf`)
KROMA formulates matching between source ontology $O_s=(C_s, E_s)$ and target ontology $O_t=(C_t, E_t)$ as a 14-stage pipeline: DAG initialization and structural rank calculation $r(c)$, 2-hop neighborhood sampling + external KB ground-set retrieval (dictionaries, SPARQL, ConceptNet), SciBERT `[CLS]` + Node2Vec joint vector construction ($z_c$), top-$k$ cosine candidate filtering, few-shot/zero-shot LLM classification with `<ans>`/`<conf>` parsing and confidence gating ($\tau = 8.5$), incremental union-find equivalence block tracking (`online_refine`) plus periodic bottom-up partition refinement (`offline_refine`), optional multi-agent debate, and Precision/Recall/F1/cost reporting.

---

## 6. Upstream Code vs Paper Discrepancies
Full inspection of `src/kroma/` ([paper_to_code_mapping.md](file:///Users/stefanapopa/Documents/8%29%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LocalAdaptation/5_Documentation/research/paper_to_code_mapping.md)) documented key upstream gaps prior to any local edits:
1. `src/kroma/pipeline.py` concatenated 128-d Node2Vec + 768-d SciBERT (896-d) in `VectorStore` while querying with 768-d text-only vectors, indexed `(code, uri)` tuple dicts with string keys, and referenced absent `agent_type`/`agent_name` fields in debate configs.
2. `src/kroma/tasks/loader.py` (`CsvAlignmentLoader`) built empty taxonomy adjacency dicts (`G1[k] = []`), while `OwlOntologyLoader` was unwired.
3. `src/kroma/algorithms/utils.py` (`compute_node_ranks`) computed top-down root distances ($r(\text{root})=0$) rather than the paper's bottom-up leaf rank, and `src/kroma/tasks/builder.py` duplicated `pm1`/`pm2` as child maps.
4. `src/kroma/algorithms/node2vec.py` (`combine_embeddings`) trained `Node2Vec` independently on `src_ids` and `tgt_ids` without cross-graph anchor alignment and concatenated unnormalized structural vectors.
5. `experiments/dataset/OAEI/` was not bundled in upstream `lamng3/kroma`.

---

## 7. Python 3.13 Adaptation & Compatibility Engineering
- **Environment:** Dedicated `.venv` running Python `3.13.16` managed via `uv`, removing Linux-specific `nvidia-*-cu12`/`triton` pins from `requirements.txt` and updating `pyproject.toml` (`requires-python = ">=3.12,<3.14"`).
- **Node2Vec Fallback (`1_Source/adapters/embeddings/node2vec_py313.py`):** Upstream `node2vec` depends on `gensim` (`numpy<2.0`, failing wheel builds on Python 3.13). We implemented Grover & Leskovec (2016) 2nd-order biased random walks ($p, q$) and PyTorch Skip-Gram negative sampling producing exact `128`-d vectors, wired non-destructively via `ImportError` fallback in `src/kroma/algorithms/node2vec.py`.
- **Upstream Fixes Preserved Minimally:** Fixed trailing comma in `experiments/configs/dictionary.json`, added `requires_api_key` and kwargs forwarding in `src/kroma/inference/factory.py`, and aligned `api_calls`/`api_call_cnt` in `src/kroma/observers.py`.

---

## 8. Local Ollama Architecture & Strict <=4B Enforcement
Implemented under `1_Source/adapters/ollama/`:
- **`OllamaChatProvider` (`provider.py`):** Calls `/api/chat` with retries, deterministic `seed`, `format_json`, `num_ctx=8192`, explicit token/latency telemetry, and strict separation of Ollama `<think>` tags.
- **`verify_model_parameter_limit` (`metadata.py`):** Queries Ollama `/api/show` before any inference and enforces `general.parameter_count <= 4,000,000,000`. On the local host, `qwen2.5:3b` (`3,085,938,688` = 3.09B) and `deepseek-r1:1.5b` (`1,777,088,000` = 1.78B) pass, whereas `qwen3.5:4b` (`4,538,986,496` = 4.54B) and `gemma4:12b` (`12,382,568,756` = 12.38B) are rejected.
- **`OllamaEmbeddingProvider` (`1_Source/adapters/embeddings/ollama_embeddings.py`):** Supports `/api/embed` (`nomic-embed-text:latest`, `136.7M`) with 32-text chunking + `truncate=True` after observing HTTP 400 llama.cpp `/tokenize` EOF errors on 1,638-item batches.
- **Persistent Disk Embedding Cache (`cache.py`):** Caches SciBERT and Ollama `.npy` vectors under `3_Temporal/cache/embeddings/`.

---

## 9. Official OAEI Dataset Acquisition, Preprocessing & Validation
Using `1_Source/application/oaei_converter.py`, all six official OAEI tracks were downloaded into `2_Dataset/OAEI/raw/<track>/`, validated, and exported with full SHA-256 `dataset_manifest.json` manifests ([oaei_dataset_inventory.md](file:///Users/stefanapopa/Documents/8%29%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LocalAdaptation/5_Documentation/datasets/oaei_dataset_inventory.md)):

| Track | Source Repository | Full Classes (Src / Tgt) | Exported Scope (Src / Tgt) | Full Official Positives | Resolved Rate |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `mouse_human` | OAEI 2025 Anatomy ZIP | 2,744 / 3,304 | 1,638 / 1,835 *(2-hop)* | 1,516 | 100.0% |
| `ncit_doid` | Zenodo `13119437` Bio-ML 2024 | 15,762 / 8,465 | 1,001 / 2,908 *(2-hop)* | 4,686 | 100.0% |
| `envo_sweet` | MELT Biodiv 2023 TDRS | 6,566 / 4,526 | 881 / 1,836 *(2-hop)* | 804 *(1 dup removed)* | 100.0% |
| `mi_matonto` | `EngyNasr/MSE-Benchmark` TestCase 2 | 545 / 847 | 545 / 847 *(full)* | 302 | 100.0% |
| `yago_wikidata` | MELT CommonKG `yago-wikidata-v1-small` | 304 / 304 | 304 / 304 *(full, 0 edges)* | 304 | 100.0% |
| `nell_dbpedia` | MELT `nell-dbpedia-v1` ref + `SmallTestCase` | 134 / 137 | 134 / 137 *(full, 0 edges)* | 129 | 99.6% *(1 DBpedia typo)* |

Each track exports a deterministic `250`-pair benchmark (`50` official positives + `200` hard Bio-ML or lexical negatives) plus complete `reference_alignments.csv` and OWL-derived dictionaries (dereferencing Anatomy `genid` synonym/definition nodes, NCIT `P90`/`P97`, ENVO `IAO_0000115`, and MatOnto `rdfs:comment`/`skos:altLabel`).

---

## 10. Phase 7 Experimental Validity Audit Summary
The Phase 7 read-only audit ([phase7_experimental_validity_audit.md](file:///Users/stefanapopa/Documents/8%29%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LocalAdaptation/5_Documentation/experiments/phase7_experimental_validity_audit.md)) verified Phase 5 arithmetic while identifying `2` Critical (`C1` demo ground-truth leakage, `C2` test-set tuning of `tau=7.5`), `3` High (`H1` disconnected refinement, `H2` non-comparable `sample_sz=5` subsampling and `Candidate Recall@K` denominator error, `H3` `0.0 ms` pruned latency averaging), `4` Medium (`M1` insertion-order debate tie break, `M2`, `M3`, `M4`), and `3` Low findings. All `57` Phase 5 files remain untouched in `4_Build/` and `3_Temporal/checkpoints/`.

---

## 11. Phase 8 Leakage-Free Protocol Corrections
Phase 8 ([phase8_protocol_correction.md](file:///Users/stefanapopa/Documents/8%29%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LocalAdaptation/5_Documentation/experiments/phase8_protocol_correction.md)) permanently removed `_build_demos()`, separated unlabeled `PairRecord` from `LabeledPair`, isolated `train`/`calibration`/`test` splits (`data_splits.py`, `calibration.py`), connected `online_refine`/`offline_refine` equivalence context & conflict deferrals cleanly without ground truth, enforced full-reference `candidate_generation_recall`, added threshold-free `average_precision` and PR curves, implemented order-independent `resolve_debate_votes(tie_policy="abstain")`, separated LLM-only latency from pruned pairs, added `temporal_root`/`build_root` output isolation, and added Git-independent SHA-256 provenance & immutability guards.

---

## 12. Experimental Design, Partitions & Hardware Environment
- **Hardware:** Mac (`arm64`, 10-core CPU, 16 GB unified memory, PyTorch `2.15.0`, Transformers `5.24.1`, Ollama `0.40.19`).
- **Phase 10 Design (`deterministic_bio_mini`):** `8` zero-shot runs (`30` pairs, `top_k=5`, `tau=8.5` fixed reference) + `1` standalone `train=0.2 / cal=0.2 / test=0.6` calibration check under `4_Build/phase10_mini_revalidation/`.
- **Phase 11 Design (6 OAEI Tracks):** `20` zero-shot runs (`N=250` pairs/track -> stratified `cal=50` [`10 pos / 40 neg`] and blind `test=200` [`40 pos / 160 neg`], `top_k=25`, `filter_candidates_by_topk=True`, `node2vec_walk_length=20`, `node2vec_num_walks=40`, `seed=42`) under `4_Build/phase11_oaei_benchmarks/`.

---

## 13. Phase 10 Leakage-Free Revalidation (`deterministic_bio_mini`)
Across all `8` strictly comparable runs ([phase10_mini_revalidation.md](file:///Users/stefanapopa/Documents/8%29%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LocalAdaptation/5_Documentation/experiments/phase10_mini_revalidation.md)):
- `B_local_kroma_v2` (`qwen2.5:3b`): `Cand. Recall=1.000`, `AP=0.768`, `Raw F1=0.571` (`P=1.0, R=0.4`), `F1@8.5=0.000` (all 23 evaluated pairs scored `< 8.5`).
- Removing retrieval (`C`, `E`) collapsed `Cand. Recall` to `0.300`, `AP` to `0.485`, and `Raw F1` to `0.000`.
- `F_local_alt_prompt_v2` (`concise_structured`) achieved `AP=0.935` and `F1@8.5=0.333` (`P=1.0, R=0.2`).
- `deepseek-r1:1.5b` achieved `AP=0.285`, `Raw F1=0.000`, `5/23` invalid responses, and `8,311.6 ms/req`.
- `H_local_debate_v2` (`qwen2.5:3b + deepseek-r1:1.5b`, `tie_policy="abstain"`) scored `AP=0.680`, `Raw F1=0.571`, `F1@8.5=0.000` at `488.0s` wall time.
- Held-out calibration (`Run 09`) selected `tau=8.0` on `6` cal pairs and achieved `F1=0.444, AP=0.813` on `18` blind test pairs.

---

## 14. Phase 11 Official OAEI Benchmark Results
On the primary local baseline (`qwen2.5:3b` + SciBERT + Node2Vec, `N=200` blind test pairs/track):

| Track | Cal. $\tau$ | Cand. Recall@25 | TP / FP / FN | P | R | **F1** [95% Bootstrap CI] | Raw F1 | AP | Retention vs Llama-70B |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `mouse_human` | 8.0 | 0.340 | 5 / 1 / 35 | 0.833 | 0.125 | **0.217** [0.050, 0.368] | 0.217 | 0.427 | 22.9% |
| `ncit_doid` | 9.5 | 0.060 | 0 / 0 / 40 | 0.000 | 0.000 | **0.000** [0.000, 0.000] | 0.095 | 0.270 | 0.0% |
| `envo_sweet` | 9.5 | 0.160 | 0 / 0 / 40 | 0.000 | 0.000 | **0.000** [0.000, 0.000] | 0.049 | 0.332 | 0.0% |
| `mi_matonto` | 9.5 | 0.260 | 7 / 0 / 33 | 1.000 | 0.175 | **0.298** [0.130, 0.455] | 0.320 | 0.448 | 48.6% |
| `yago_wikidata` | 8.0 | 0.700 | 28 / 3 / 12 | 0.903 | 0.700 | **0.789** [0.667, 0.886] | 0.789 | 0.757 | **82.6%** |
| `nell_dbpedia` | 8.0 | 0.780 | 19 / 0 / 21 | 1.000 | 0.475 | **0.644** [0.473, 0.772] | 0.644 | 0.758 | **66.3%** |
| **Macro Avg** | — | **0.383** | — | **0.623** | **0.246** | **0.325** | **0.352** | **0.499** | **36.1%** |
| **Micro Avg** | — | — | 59 / 4 / 181 | **0.937** | **0.246** | **0.389** | — | — | — |

---

## 15. Threshold Calibration vs Threshold-Free Evaluation
Threshold sensitivity analysis (`4_Build/phase12_analysis/threshold_sensitivity.csv`) confirms two effects:
1. On tracks with high candidate survival (`yago_wikidata`, `nell_dbpedia`), held-out calibration lowers $\tau$ from `8.5` -> **`8.0`**, lifting F1 from **`0.333` -> `0.789`** and **`0.333` -> `0.644`** without overfitting test labels.
2. On heavily pruned tracks (`ncit_doid`: `7` surviving test pairs; `envo_sweet`: `15` surviving test pairs), calibration sees zero positives above any threshold and picks the descending tie-breaker **`9.5`**, suppressing valid `conf=8.0` LLM matches (`Pharyngitis <-> pharyngitis`, `alkane <-> Alkane`) that yield `Raw F1 = 0.095` and `0.049`. Threshold-free `Average Precision` (`0.270–0.758`, macro `0.499`) captures ranking quality cleanly despite threshold sparsity.

---

## 16. Component Ablation Study (Retrieval vs Refinement)
Controlled Batch 2 ablations (`mouse_human`, `mi_matonto`, `yago_wikidata`) isolate each pipeline module:
- **Knowledge Retrieval Removal (`Mode C` & `Mode E`):**
  - `mouse_human`: `F1: 0.217 -> 0.000` (`-0.217`), `Cand. Recall: 0.340 -> 0.040`, `AP: 0.427 -> 0.290`.
  - `mi_matonto`: `F1: 0.298 -> 0.140` (`-0.158`), `AP: 0.448 -> 0.433`.
  - `yago_wikidata`: `ΔF1 = 0.000` (`0.789 -> 0.789`), because CommonKG RDF files contain `0` taxonomy edges, `0` synonyms, and `0` definitions.
- **Refinement Removal (`Mode D`):** `ΔF1 = 0.000` across all 3 tracks (`affected_pairs = 0`), even though `online_refine` merged equivalence blocks (`mouse_human: 3,473->3,465`, `yago_wikidata: 133->131`). Sparse candidate survival limits cascading ancestor propagation.

---

## 17. Secondary Model, Embedding, Prompt & Debate Comparisons
- **`qwen2.5:3b` vs `deepseek-r1:1.5b` (`mi_matonto`):** `qwen2.5:3b` outperforms `deepseek-r1:1.5b` by **`+0.249 F1`** (`0.298` vs `0.049`), **`0%` vs `37.0%` invalid responses** (`0/27` vs `10/27`), **`9.0x` lower latency/call** (`1,689 ms` vs `15,252 ms`), and **`2.2x` fewer tokens/pair** (`434` vs `973`).
- **`SciBERT` vs `nomic-embed-text` (`Mode G`):** Domain-specific SciBERT beats `nomic-embed-text` on biomedical `mouse_human` (`F1: 0.217 vs 0.000`; `Cand. Recall: 0.340 vs 0.040`), whereas `nomic-embed-text` nearly doubles candidate recall on `mi_matonto` (`0.500 vs 0.260`, `AP: 0.696 vs 0.448`, `Raw F1: 0.360 vs 0.320`, same calibrated `F1=0.298`).
- **Prompt Structure (`Mode F`):** On OAEI tracks with held-out calibration, `concise_structured` reduced recall slightly vs `standard` (`mouse_human: 0.217 -> 0.140`, `mi_matonto: 0.298 -> 0.255`), contrasting with its threshold-`8.5` gain on zero-shot mini (`0.000 -> 0.333`).
- **Debate (`Mode H`, Phase 10):** `9.6x` slower (`488.0s` vs `50.8s`), `21.1x` more output tokens, and lower `AP` (`0.680` vs `0.768`).

---

## 18. Quantitative Comparison with Original KROMA Paper
Across all 4 strictly separated provenance categories (`4_Build/phase12_analysis/full_comparison.json`):
- **Historical Phase 5 vs Phase 10 Mini:** Phase 5's `0.778`–`0.889` mini F1 reflected label leakage + test-tuned `tau=7.5`; leakage-free Phase 10 gives `F1@8.5 = 0.000` (`Raw F1 = 0.571`) for Mode B and `F1@8.5 = 0.333` (`AP = 0.935`) for Mode F.
- **Paper Reference vs Phase 11 OAEI (`qwen2.5:3b`):** Local `3B` retention is highest on flat CommonKG schemas (`yago_wikidata`: `0.789` vs paper Llama-3.3-70B `0.9554` / paper Llama-3.2-3B `0.9333`; `nell_dbpedia`: `0.644` vs `0.9708`) and lowest where disconnected `Node2Vec` pruning filters candidates (`ncit_doid`, `envo_sweet`).

---

## 19. Runtime, Latency, Token & Memory Efficiency Analysis
- **Embedding & Node2Vec Preprocessing:** Cold SciBERT + Node2Vec costs `254s` on `mouse_human` (`3,473` nodes -> `4.5s` cached), `261s` on `ncit_doid` (`3,909` nodes), `32.7s` on `envo_sweet`, `17.2s` on `mi_matonto`, and `< 0.35s` on `yago_wikidata`/`nell_dbpedia`.
- **LLM Request Latency & Tokens:** `qwen2.5:3b` averages `1,689–2,362 ms/req` in Batch 1 (`370–586 tokens/pair`), finishing each 250-pair OAEI benchmark in `72–355 s` (`4.2–12.4 GB` Python peak traced RAM alongside Ollama). `deepseek-r1:1.5b` requires `15,252 ms/req` and `973 tokens/pair` on `mi_matonto` (`477.2 s` for only `27` surviving test pairs).

---

## 20. Qualitative Error & Failure Mode Taxonomy
Direct audit of `4_Build/phase11_oaei_benchmarks/predictions/*.jsonl` classifies observed errors into four concrete categories:
1. **Unaligned Node2Vec Candidate Pruning (`FN_pruned`):** `37/40` positives on `ncit_doid` (e.g., `Cushing Disease <-> ACTH-secreting pituitary adenoma`, `sim=0.824`), `32/40` on `envo_sweet` (`mountain pass <-> Pass`, `sim=0.601`), `27/40` on `mi_matonto` (`Au <-> Gold Atom`, `sim=0.686`), and `23/40` on `mouse_human` (`heart atrium <-> Cardiac_Atrium`, `sim=0.684`) fell outside `top_k=25`.
2. **Threshold Gate Conservatism (`FN_uncertain`):** Valid `YES` predictions at `conf=8.0` (`Pharyngitis <-> pharyngitis` on `ncit_doid`; `alkane <-> Alkane` on `envo_sweet`) were blocked when sparse calibration defaulted to `9.5`.
3. **Granularity Over-Merging (`FP`) & Lexical Rejection (`FN_eval`):** `qwen2.5:3b` falsely merged `(trigeminal V nerve ophthalmic division <-> Trigeminal_Nerve)` (`mouse_human`, `conf=8.0`) and `(BusStation <-> bus_stop)` (`yago_wikidata`, `conf=8.0`), while falsely rejecting chemical/lexical equivalents such as `(Ar <-> Argon)` (`mi_matonto`, `conf=2.0`), `(sensory organ <-> Organ_of_the_Special_Sense)` (`mouse_human`, `conf=5.0`), `(Church <-> church_building)` (`yago_wikidata`, `conf=5.0`), and `(academicfield <-> AcademicSubject)` (`nell_dbpedia`, `conf=5.0`).
4. **JSON Malformation (`Invalid`):** `37.0%` (`10/27`) of `deepseek-r1:1.5b` calls on `mi_matonto` (e.g. `(Acceleration <-> AngularAcceleration)`) exhausted output tokens inside `<think>` before emitting valid JSON (`0%` on `qwen2.5:3b`).

---

## 21. Threats to Validity
- **Internal Validity:** Eliminated by Phase 8 partition isolation guards (`DataLeakageError`), zero ground-truth access during matching/refinement, deterministic `seed=42`, and independent post-hoc metric recomputation (`< 1e-5` across all 29 Phase 10–11 runs).
- **Construct Validity:** Preserved by reporting both fixed-threshold F1, held-out calibrated F1, raw F1, threshold-free `AP`, and stage-separated `Candidate Recall@K`.
- **External Validity:** Limited by `N=250` per-track slices (necessitated by sequential local inference budgets), 2-hop taxonomy scoping on large OWL ontologies, and zero-shot prompting rather than supervised in-domain `train` demonstrations.

---

## 22. Limitations & Negative Findings
This study reports five explicit negative or limiting empirical results:
1. Unaligned per-ontology `Node2Vec` concatenation degrades Stage-7 candidate recall severely on multi-thousand-node hierarchical ontologies (`0.060`–`0.340` at `top_k=25`).
2. Descending F1 calibration tie-breaking collapses to `tau=9.5` whenever `< 3` calibration positives survive Stage 7 filtering.
3. Bisimulation structural refinement (`online_refine`/`offline_refine`) yields `ΔF1 = 0.000` across all tested local runs due to sparse post-filtering pairs and zero `subClassOf` edges in CommonKG.
4. `deepseek-r1:1.5b` is unsuitable for strict JSON ontology matching under `1,024`-token caps (`37%` invalid outputs on `mi_matonto`, `0.049` F1).
5. Two-agent heterogeneous debate (`3B + 1.5B`) hurts ranking (`AP: 0.768 -> 0.680`) while costing `9.6x` runtime.

---

## 23. Reproducibility & Artifact Provenance
Every new run writes immutable artifacts tagged with `experiment_id`, `source_tree_sha256`, `config_sha256`, `prompt_sha256`, `alignment_sha256`, `split_manifest_sha256`, `evaluation_manifest_sha256`, `runtime_environment`, and Ollama `/api/show` `model_metadata.json`. Historical Phase 5 files (`57` files) are untouched (`SHA-256 = 9e17c6f751c6bdbf2b5a1cef88773c9594f2b525b20e38cfdd941fa51059942f`).

---

## 24. Ethical & Practical Deployment Considerations
Local `<= 4B` Ollama execution enables zero-telemetry, air-gapped biomedical ontology alignment without sending proprietary clinical terminologies to external LLM APIs, using negligible energy on consumer ARM64 laptops. However, deploying compact local models without repairing Stage-7 candidate alignment (`Node2Vec` disconnect) or validating calibration density risks silent recall drops in clinical or materials curation workflows.

---

## 25. Future Work
1. Evaluate text-only (`alpha=1.0`, `Node2Vec` off) or Procrustes/anchor-aligned cross-graph embeddings to remove unaligned `Node2Vec` candidate pruning on `ncit_doid`, `envo_sweet`, and `mouse_human`.
2. Replace discrete `9.5`-tie-breaking threshold calibration with F1-interpolated or Platt-scaled calibration over `top_k >= 100` pools.
3. Evaluate disjoint `train_split` static demonstrations (`n_shot_demo=4`) drawn strictly from `refs_equiv/train.tsv` on `ncit_doid` and other OAEI tracks.

---

## 26. Conclusions
Replacing KROMA's hosted 70B LLM with a verified local `<= 4B` model (`qwen2.5:3b`) achieves high precision (`0.937` micro across `1,200` OAEI test pairs) and strong retention on flat knowledge-graph tracks (`82.6%` on `yago_wikidata`, `66.3%` on `nell_dbpedia`), while exposing Stage-7 unaligned `Node2Vec` pruning and sparse calibration tie-breaking as the primary bottlenecks—not the `3B` LLM's semantic precision. Scientific rigor and leakage-free controls proved decisive: correcting C1/C2/H1–H3 defects exposed genuine mechanisms hidden by earlier leaky diagnostics.

---

## 27. Verified References
1. L. Nguyen, E. Barcelos, R. French, and Y. Wu, *"KROMA: Ontology Matching with Knowledge Retrieval and Large Language Models"*, ISWC 2025, LNCS, Springer, pp. 629–649 (`doi:10.1007/978-3-032-09527-5_34`, `arXiv:2507.14032`, `https://github.com/lamng3/kroma`).
2. A. Grover and J. Leskovec, *"node2vec: Scalable Feature Learning for Networks"*, KDD 2016, pp. 855–864.
3. I. Beltagy, K. Lo, and A. Cohan, *"SciBERT: A Pretrained Language Model for Scientific Text"*, EMNLP-IJCNLP 2019 (`allenai/scibert_scivocab_uncased`).
4. Y. He et al., *"Machine Learning-Friendly Biomedical Datasets for Equivalence and Subsumption Ontology Matching (Bio-ML)"*, ISWC 2022 / OAEI 2024 Release (`doi:10.5281/zenodo.13119437`).
5. OAEI Anatomy Track 2025 Dataset (`https://oaei.ontologymatching.org/2025/anatomy/anatomy-dataset.zip`).
6. S. Hertling, J. Portisch, and H. Paulheim, *"MELT — Matching EvaLuation Toolkit"* & OAEI TDRS Biodiv (`biodiv/2023/envo-sweet`) and CommonKG (`commonkg/yago-wikidata-v1-small`, `commonkg/nell-dbpedia-v1`) suites (`http://oaei.webdatacommons.org/tdrs/`).
7. E. Nasr, *"MSE-Benchmark v1.1 (MaterialInformation–MatOnto secondTestCase)"*, `https://github.com/EngyNasr/MSE-Benchmark`.
8. O. Fallatah et al., *"CommonKG / KnowledgeGraphsDataSet SmallTestCase"*, `https://github.com/OmaimaFallatah/KnowledgeGraphsDataSet`.
9. Z. Nussbaum et al., *"Nomic Embed: Training a Reproducible Long Context Text Embedder"*, 2024 (`nomic-embed-text`).

---

## 28. Appendices

### Appendix A: Tested Reproducibility Commands
```bash
# 1. Verify Python 3.13 & full automated test suite (44 tests)
.venv/bin/python --version
.venv/bin/pytest tests/ 1_Source/tests/ -v

# 2. Verify Ollama <=4B compliance
.venv/bin/python -m 1_Source.application.cli check-ollama
.venv/bin/python -m 1_Source.application.cli list-models

# 3. Re-run isolated Phase 10 or Phase 11 experiments (into custom roots)
.venv/bin/python -m 1_Source.application.cli run-ablations \
  --configs-dir 1_Source/experiments/configs/phase10_mini_revalidation \
  --pattern "0[1-6]_*.yaml" \
  --temporal-root 3_Temporal/verify_run --build-root 4_Build/verify_run

# 4. Run Phase 12 structured comparison & independent verifier
.venv/bin/python -m 1_Source.evaluation.phase12_analysis
.venv/bin/python -c "import importlib; ver=importlib.import_module('1_Source.evaluation.independent_verifier'); print(len(ver.verify_directory('4_Build/phase11_oaei_benchmarks/metrics')))"
```

### Appendix B: Key Project Output Roots
- **Historical Immutable Artifacts (57 files, untouched):** `4_Build/{predictions,metrics,comparisons,reports}/`, `3_Temporal/checkpoints/`
- **Phase 9 Validated OAEI Datasets & Manifests:** `2_Dataset/OAEI/{mouse_human,ncit_doid,envo_sweet,mi_matonto,yago_wikidata,nell_dbpedia}/`, `2_Dataset/dictionaries/<track>/`
- **Phase 10 Revalidation Artifacts:** `4_Build/phase10_mini_revalidation/`, `4_Build/phase10_calibration_check/`, `3_Temporal/phase10/`
- **Phase 11 OAEI Benchmark Artifacts:** `4_Build/phase11_oaei_benchmarks/`, `3_Temporal/phase11/`
- **Phase 12 Quantitative Analysis:** `4_Build/phase12_analysis/`
- **Documentation Suite:** `5_Documentation/{architecture,datasets,experiments,research}/`
