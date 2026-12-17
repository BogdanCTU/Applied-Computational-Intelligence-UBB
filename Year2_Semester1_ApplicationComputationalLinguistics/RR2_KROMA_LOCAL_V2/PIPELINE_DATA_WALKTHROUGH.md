# KROMA Local Pipeline Walkthrough with Real Data Samples

This document shows what happens inside the KROMA Local pipeline from start to finish, using **real data samples** from an actual offline run on `demo_small` (`run_id`: `20261216T193113Z_demo_small_qwen2.5-3b_6035dc1da3`).

To make the data transformations easy to follow, we track two real pairs through every step:
- **Pair #10 (Accepted Match)**: `cardiac_muscle` vs `myocardium` (true match = `1`, final prediction = `1`, confidence = `10.0`)
- **Pair #8 (Uncertain Non-Match)**: `cardiac_muscle` vs `skeletal_muscle` (true match = `0`, final prediction = `0`, confidence = `8.0`, sent to human review)

---

## Step 1: GUI Click to Local Server

**Input data**
When you click **Execute Matching** in the browser (`1_SourceCode/gui/static/app.js`), the page sends a JSON request to `POST /api/runs`:

```json
{
  "model": "qwen2.5:3b",
  "dataset": "demo_small",
  "confidence_threshold": 8.5,
  "n_shot_demo": 5,
  "size": "full",
  "enable_knowledge_retrieval": true,
  "enable_refinement": true
}
```

**What happens**
`GuiRunManager.start_run()` (`1_SourceCode/gui/server.py`) packs these settings into an arguments object and starts `MatchingRun.execute()` inside a background thread. The browser polls `GET /api/runs/<job_id>` every `750 ms` for live progress.

**Output data**
Initial job status returned right away to the browser (`HTTP 202`):

```json
{
  "run_id": "job_...",
  "status": "running",
  "phase": "Initializing",
  "processed": 0,
  "total": 0
}
```

---

## Step 2: Loading Configs, Checking Ollama, and Reading Data

**Input data**
1. Dataset config (`1_SourceCode/configs/datasets/demo_small.json`): points to `eval.csv`, `demo_pool.csv`, and dictionaries `demo_src` / `demo_tgt`, with `"sample_sz": 6`.
2. Evaluation CSV (`2_Database/datasets/demo_small/eval.csv`, `12` pairs total):
   ```csv
   source,source_uri,target,target_uri,relation
   cardiac_muscle,http://demo.local/src#cardiac_muscle,myocardium,http://demo.local/tgt#myocardium,1
   cardiac_muscle,http://demo.local/src#cardiac_muscle,skeletal_muscle,http://demo.local/tgt#skeletal_muscle,0
   ```
3. Demo pool CSV (`2_Database/datasets/demo_small/demo_pool.csv`, `10` separate example pairs):
   ```csv
   alveolus,http://demo.local/src#alveolus,lung_alveolus,http://demo.local/tgt#lung_alveolus,1
   trachea,http://demo.local/src#trachea,renal_medulla,http://demo.local/tgt#renal_medulla,0
   ```
4. Dictionary entries (`2_Database/dictionaries/demo_src_dict.jsonl` and `demo_tgt_dict.jsonl`):
   ```json
   {"concept_code": "cardiac_muscle", "uri": "http://demo.local/src#cardiac_muscle", "labels": ["cardiac muscle"], "synonyms": ["heart muscle", "myocardium"], "parents": ["muscle_tissue"], "children": ["myocyte"]}
   {"concept_code": "myocardium", "uri": "http://demo.local/tgt#myocardium", "labels": ["myocardium"], "synonyms": ["heart muscle tissue"], "parents": ["muscular_layer"], "children": ["cardiomyocyte"]}
   {"concept_code": "skeletal_muscle", "uri": "http://demo.local/tgt#skeletal_muscle", "labels": ["skeletal muscle"], "synonyms": ["striated voluntary muscle"], "parents": ["muscular_layer"], "children": []}
   ```

**What happens**
`MatchingRun.prepare()` fixes random seeds (`42`), calls Ollama `/api/show` to verify `qwen2.5:3b` is at most `4B` parameters, loads all `15` source concepts and `16` target concepts from the dictionaries, and samples `6` positive + `6` negative pairs from `eval.csv` (all `12` rows) in deterministic order.

**Output data**
- Verified model metadata: `qwen2.5:3b`, `3,085,938,688` parameters (`3.09B`), `eligible: true`, `Q4_K_M`, `gguf`.
- Ordered `task_aligns` list (`12` pairs under `seed=42`):
  - `#1: renal_cortex <-> kidney_cortex (gt=1)`
  - ...
  - `#8: cardiac_muscle <-> skeletal_muscle (gt=0)`
  - ...
  - `#10: cardiac_muscle <-> myocardium (gt=1)`
  - `#12: femur <-> thigh_bone (gt=1)`

---

## Step 3: Building the Concept Graph

**Input data**
All `15` source concepts, `16` target concepts, and their `parents` / `children` links from the dictionaries.

**What happens**
`CsvAlignmentLoader` adds a directed edge `parent -> child` whenever both endpoints exist as concepts in the same dictionary. Then `_prepare_graph()` merges both sides using `merge_graphs()`, computes root-based depth with `compute_node_ranks()`, and initializes `equiv_classes` so each concept starts in its own 1-concept group.

**Output data**
- **Merged graph (`compressed_graph`)**: `31` nodes (`15 + 16`) and `3` initial directed edges:
  - `cardiac_muscle -> myocyte`
  - `renal_cortex -> nephron`
  - `trachea -> bronchus`
- **Node ranks (`rank_attr_map`)**: `28` root nodes at rank `0`, and `3` child nodes at rank `1`:
  `{'myocyte': 1, 'nephron': 1, 'bronchus': 1}`
- **Initial `equiv_classes` sample**:
  - `cardiac_muscle -> cardiac_muscle`
  - `myocyte -> myocyte`
  - `myocardium -> myocardium`

---

## Step 4: Creating Embeddings (SciBERT + Node2Vec) and VectorStore

**Input data**
- Concept readable labels (such as `"cardiac muscle"`, `"myocardium"`, `"skeletal muscle"`).
- The `31`-node, `3`-edge `compressed_graph`.

**What happens**
1. **SciBERT** encodes each concept label into a `768`-number text vector (`float32`).
2. **Node2Vec** walks the `31`-node graph (`200` walks per node, walk length `30`) to create a `128`-number structure vector (`float32`).
3. `_combined_with_cache()` joins them (`768 + 128 = 896` numbers) and caches `.npz` files under `4_TemporalCache/embeddings/`.
4. `_build_stores()` builds two `VectorStore` search indexes, **excluding** every concept that appears in the `12` test pairs so test words cannot retrieve themselves.

**Output data**
- Cached arrays:
  - `demo_small_source_a8f3402150efc28c.npz`: `text` shape `(15, 768)`, `combined` shape `(15, 896)`
  - `demo_small_target_ab82e3f1de524fc1.npz`: `text` shape `(16, 768)`, `combined` shape `(16, 896)`
- Sample slices from those arrays (first `5` numbers of each part):
  - `cardiac_muscle`: SciBERT `[0.561, 0.2749, -0.724, 0.3106, 0.0802]` | Node2Vec `[0.0004, 0.0009, 0.007, -0.0052, -0.0016]`
  - `myocardium`: SciBERT `[0.3421, 0.9259, 0.2332, -0.0024, -0.0113]` | Node2Vec `[0.0, 0.0003, -0.0077, 0.0078, -0.0016]`
  - `skeletal_muscle`: SciBERT `[0.1572, 0.3905, -0.7816, 0.5137, -0.2516]` | Node2Vec `[0.0048, 0.0016, 0.0063, -0.0073, 0.0019]`
- `VectorStore` contents (non-test concepts only):
  - Source pool (`8` concepts): `alveolus`, `bronchus`, `cornea`, `erythrocyte`, `myocyte`, `nephron`, `pancreas`, `trachea`
  - Target pool (`5` concepts): `bone_forming_cell`, `eye_cornea`, `lung_alveolus`, `pancreatic_organ`, `windpipe`

---

## Step 5: Context Retrieval & Assembling the Prompt

**Input data**
Candidate pair `#10` (`cardiac_muscle` vs `myocardium`) and pair `#8` (`cardiac_muscle` vs `skeletal_muscle`), their embeddings, dictionary metadata, `demo_pool.csv`, and the two `VectorStore` indexes.

**What happens**
For each pair, `_score_pair()` computes the SciBERT cosine similarity, samples `5` solved examples from `demo_pool.csv`, formats dictionary facts, queries `VectorStore.query(top_k=3)` on each side's `896`-d vector, and merges everything into the prompt sent to the LLM.

**Output data**
- **Cosine similarities (SciBERT `768`-d)**:
  - Pair `#10` (`cardiac_muscle` vs `myocardium`): `0.864405`
  - Pair `#8` (`cardiac_muscle` vs `skeletal_muscle`): `0.927275`
- **Top-3 `VectorStore` context neighbors (`896`-d)**:
  - `cardiac_muscle` (source): `myocyte` (`0.8784`), `pancreas` (`0.8542`), `cornea` (`0.8490`)
  - `myocardium` (target): `windpipe` / label `"trachea"` (`0.9107`), `bone_forming_cell` / label `"osteoblast"` (`0.8881`), `pancreatic_organ` / label `"pancreas"` (`0.8793`)
  - `skeletal_muscle` (target): `pancreatic_organ` / `"pancreas"` (`0.8284`), `windpipe` / `"trachea"` (`0.7997`), `bone_forming_cell` / `"osteoblast"` (`0.7983`)
- **Assembled prompt structure for Pair `#10`** (compact view of the `629` input tokens):
  - *System role*: `You are OntoMapper... output "Yes" if the concepts are closedly related, or "No"...`
  - *5-shot examples* (from `demo_pool.csv`, e.g.): `The concept "cornea" and "corneal layer" are related.` / `The concept "trachea" and "renal medulla" do not appear to be related.`
  - *Dictionary facts*: `cardiac muscle` (parents `muscle_tissue`, children `myocyte`, synonyms `heart muscle, myocardium`) and `myocardium` (parents `muscular_layer`, children `cardiomyocyte`, synonyms `heart muscle tissue`).
  - *RAG neighbors*: `source ... most similar context labels are: myocyte, pancreas, cornea` and `target ... trachea, osteoblast, pancreas`.
  - *Task question*: asks for `<answer>Yes</answer>` or `<answer>No</answer>` and `<confidence>0-10</confidence>`.

---

## Step 6: Asking Local Ollama & Parsing the Reply

**Input data**
The assembled chat messages for Pair `#10` (`629` tokens) and Pair `#8` (`621` tokens).

**What happens**
`OllamaProvider.create_completion()` sends `POST http://127.0.0.1:11434/api/chat` (`model="qwen2.5:3b"`, `temperature=0.3`, `max_tokens=1024`). Then `parse_llm_decision()` extracts the `<answer>` and `<confidence>` tags.

**Output data**
- **Pair `#10` (`cardiac_muscle` vs `myocardium`)**:
  - Raw LLM response:
    ```xml
    <answer>Yes</answer>
    <confidence>10</confidence>
    ```
  - Parsed values: `raw_prediction = 1`, `confidence = 10.0`, `parse_status = "valid"`, tokens = `629` in + `16` out.
- **Pair `#8` (`cardiac_muscle` vs `skeletal_muscle`)**:
  - Raw LLM response:
    ```text
    <answer>No</answer>
    <confidence>8</confidence>

    Although the names "cardiac muscle" and "skeletal muscle" sound similar and could be related, they are different real-world entities...
    ```
  - Parsed values: `raw_prediction = 0`, `confidence = 8.0`, `parse_status = "valid"`, tokens = `621` in + `92` out.

---

## Step 7: Confidence Check and Graph Refinement

**Input data**
Parsed answers compared against `confidence_threshold = 8.5`.

**What happens**
- `evaluate_decision()` accepts predictions with `confidence >= 8.5` (`accepted` if Yes, `rejected` if No) and marks anything below `8.5` as `uncertain` with `expert_review = True`.
- Every `5` pairs (`idx=5`, `idx=10`), `_snapshot_refine()` runs `offline_refine()` to compress the growing graph and update node ranks.
- On trusted pairs, `online_refine()` updates `equiv_classes`: `Yes` merges related blocks (`merged`), while `No` keeps distinct groups separated (`preserved_split`). Uncertain pairs skip refinement (`skipped_uncertain`) and are written to the expert review CSV.

**Output data**
- **Pair `#8` (`confidence = 8.0 < 8.5`)**: `decision_status = "uncertain"`, `refinement_effect = "skipped_uncertain"`, appended to `5_Build/reviews/results/demo_small/expert_queries_20261216T193113Z_demo_small_qwen2.5-3b_6035dc1da3.csv`:
  ```csv
  source,target,reason,confidence,expert_edge
  "('hepatic_duct', 'http://demo.local/src#hepatic_duct')","('renal_medulla', 'http://demo.local/tgt#renal_medulla')",uncertain_valid,5.0,
  "('cardiac_muscle', 'http://demo.local/src#cardiac_muscle')","('skeletal_muscle', 'http://demo.local/tgt#skeletal_muscle')",uncertain_valid,8.0,
  ```
- **Pair `#10` (`confidence = 10.0 >= 8.5`)**: `decision_status = "accepted"`, `refinement_effect = "merged"`. Before Pair `#10`, `myocyte` mapped to itself (`myocyte -> myocyte`); after `online_refine` merges `cardiac_muscle` and `myocardium` (both rank `0`), `cardiac_muscle`'s child `myocyte` is reassigned to `myocardium`:
  - Before Pair `#10` (non-identity entries): `{'nephron': 'kidney_cortex', 'cerebellum': 'telencephalon'}`
  - After Pair `#10` (non-identity entries): `{'nephron': 'kidney_cortex', 'cerebellum': 'telencephalon', 'myocyte': 'myocardium'}`

---

## Step 8: Final Metrics & Saved Output Files

**Input data**
All `12` scored pair records collected during `score_pairs()`.

**What happens**
`MatchingRun.finish()` runs one final `offline_refine()` (`6` parent nodes, `10` edges), calculates Precision, Recall, and F1, copies the checkpoint to `5_Build/predictions/`, and writes the metrics and summary JSON files.

**Output data**
1. **Sample record in `5_Build/predictions/results/demo_small/20261216T193113Z_demo_small_qwen2.5-3b_6035dc1da3.jsonl`** (line 10):
   ```json
   {"source_label": "cardiac muscle", "target_label": "myocardium", "source": "cardiac_muscle", "target": "myocardium", "similarity": 0.864405, "confidence": 10.0, "true_relation": 1, "pred_relation": 1, "decision_status": "accepted", "parse_status": "valid", "accepted": true, "expert_review": false, "refinement_effect": "merged"}
   ```
2. **Metrics excerpt from `5_Build/metrics/results/demo_small/20261216T193113Z_demo_small_qwen2.5-3b_6035dc1da3.metrics.json`**:
   ```json
   "api_metrics": {"input_token": 7563, "output_token": 335, "token_count": 7898, "api_call_cnt": 12},
   "metrics": {"precision": 1.0, "recall": 0.666667, "f1": 0.8, "tp": 4, "fp": 0, "fn": 2, "tn": 6, "total_pairs": 12, "expert_review_count": 2},
   "timings": {"offline_refinement": 0.0005, "online_refinement": 0.0006, "total": 53.352}
   ```
3. **All 12 scored pairs in this run**:

| # | Source | Target | Cosine Sim | True | Pred | Conf | Status | Refinement |
|---:|---|---|---:|---:|---:|---:|---|---|
| 1 | `renal_cortex` | `kidney_cortex` | 0.9154 | 1 | 1 | 10.0 | accepted | merged |
| 2 | `osteoblast` | `red_blood_cell` | 0.7341 | 0 | 0 | 10.0 | rejected | preserved_split |
| 3 | `pulmonary_vein` | `lung_vein` | 0.9552 | 1 | 1 | 10.0 | accepted | merged |
| 4 | `hepatic_duct` | `renal_medulla` | 0.8317 | 0 | 0 | 5.0 | uncertain | skipped_uncertain |
| 5 | `renal_cortex` | `renal_medulla` | 0.9414 | 0 | 0 | 10.0 | rejected | preserved_split |
| 6 | `cerebrum` | `cerebellum` | 0.7281 | 0 | 0 | 10.0 | rejected | preserved_split |
| 7 | `cerebrum` | `telencephalon` | 0.7916 | 1 | 1 | 10.0 | accepted | merged |
| 8 | `cardiac_muscle` | `skeletal_muscle` | 0.9273 | 0 | 0 | 8.0 | uncertain | skipped_uncertain |
| 9 | `hepatic_duct` | `common_hepatic_duct` | 0.9780 | 1 | 0 | 10.0 | rejected | preserved_split |
| 10 | `cardiac_muscle` | `myocardium` | 0.8644 | 1 | 1 | 10.0 | accepted | merged |
| 11 | `pulmonary_vein` | `pulmonary_artery` | 0.9673 | 0 | 0 | 10.0 | rejected | preserved_split |
| 12 | `femur` | `thigh_bone` | 0.8311 | 1 | 0 | 10.0 | rejected | preserved_split |
