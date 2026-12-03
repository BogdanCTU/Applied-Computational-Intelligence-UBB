Analyzed REPRODUCTION.md:L1-325
Analyzed PIPELINE_SOURCE.md:L1-123
Ran preflight environment and Ollama verification · Exited with code 1
Ran check cache, Ollama API, and Python packages · Exited with code 1
Ran check ollama models and global packages
Analyzed requirements.txt:L1-15
Ran install .venv dependencies per REPRODUCTION.md
Ran pull qwen2.5:3b in Ollama
Analyzed demo_small.json:L1-15
Analyzed dictionary.json:L1-18
Analyzed eval.csv:L1-13
Analyzed demo_pool.csv:L1-11
Analyzed pipeline.py:L1-758
Analyzed demo_src_dict.jsonl:L1-15
Analyzed demo_tgt_dict.jsonl:L1-16
Analyzed inference.py:L1-279
Analyzed builders.py:L1-107
Analyzed refinement.py:L1-147
Analyzed loader.py:L1-157
Analyzed builder.py:L1-139
Analyzed node2vec.py:L1-85
Analyzed utils.py:L1-36
Analyzed utils.py:L1-159

Preflight checks found that Ollama is running on `http://127.0.0.1:11434` and `2_Database/datasets/demo_small/` is present, while `.venv` dependencies, `qwen2.5:3b`, and the local `4_TemporalCache/models/` caches (SciBERT + NLTK) need to be installed/provisioned. Installing the Python dependencies into `.venv` and pulling `qwen2.5:3b` now; once both complete, I will provision `demo_small` model resources, run `kroma.cli check-ollama`, and execute the isolated offline run.

Analyzed templates.py:L1-59
Analyzed query_engine.py:L1-302
Analyzed vector_store.py:L1-36
Analyzed ollama_provider.py:L1-336

`qwen2.5:3b` finished pulling in Ollama. Waiting for the `.venv` Python dependency installation to finish before provisioning `demo_small` models (SciBERT + NLTK) and running `kroma.cli check-ollama`.

Checked task Install .venv dependencies per REPRODUCTION.md

The `.venv` dependency installation is in its final package-unpacking stage (`torch`, `transformers`, `sentence-transformers`); waiting for it to complete.

Ran run kroma.cli check-ollama
Ran provision SciBERT, NLTK, and demo_small resources

`kroma.cli check-ollama` succeeded: Ollama `0.40.18` is healthy and `qwen2.5:3b` passed the `<= 4,000,000,000` check with `3,085,938,688` parameters (`3.09B`). Waiting for `provision_resources.py --tracks demo_small` to finish downloading SciBERT and NLTK resources.

Analyzed constants.py:L1-91
Ran run isolated offline demo_small with qwen2.5:3b

Environment preflight and resource provisioning are complete (`4_TemporalCache/models/scibert/` and `nltk_data` verified). I created the isolated experiment root `E:\Users\todoranc\AppData\Local\Temp\kroma-demo-run-f089f3ed` and launched the offline `demo_small` run with `qwen2.5:3b`; waiting for the run to complete.

Ran read generated artifacts in isolated KROMA_ROOT
Created inspect_run.py
Ran run pipeline trace and artifact extraction script

Running the read-only pipeline inspection script against the isolated run artifacts (`E:\Users\todoranc\AppData\Local\Temp\kroma-demo-run-f089f3ed`) to extract exact embeddings, vector store hits, prompts, and refinement transitions.

Analyzed output.txt:L1-321
Analyzed 20261203T090802Z_demo_small_qwen2.5-3b_6035dc1da3.jsonl:L1-12
Analyzed 20261203T090802Z_demo_small_qwen2.5-3b_6035dc1da3.metrics.json:L1-138

## Step 1 & Step 2: Preflight, Provisioning & Isolated Offline Run Summary

### Environment & Preflight Verification
- **Host / Interpreter:** Windows 11 PowerShell, `.venv\Scripts\python.exe` (CPython `3.13.17`), `PYTHONPATH=1_SourceCode` (per [REPRODUCTION.md](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/REPRODUCTION.md#L67-L119) and [PIPELINE_SOURCE.md](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/PIPELINE_SOURCE.md)).
- **Dependencies installed into `.venv`:** NumPy `2.5.5`, Gensim `4.4.0`, PyTorch `2.15.0+cpu`, Transformers `5.25.1`, Node2Vec `0.5.0` (`--no-deps`), NetworkX `3.7`, SciPy `1.18.1`.
- **Ollama verification (`python -m kroma.cli check-ollama --ollama-url http://127.0.0.1:11434`):**
  - Ollama `0.40.18` healthy at `http://127.0.0.1:11434` (`model_count: 9`, 4 eligible, 5 rejected for exceeding `4,000,000,000` parameters—including `qwen3.5:4b` at `4,205,751,296`).
  - Pulled and verified `qwen2.5:3b`: **`3,085,938,688` parameters (`3.09B`) ≤ `4,000,000,000`**, `architecture: qwen2`, `quantization_level: Q4_K_M`, `capabilities: ["completion", "tools"]`.
- **Local resources provisioned (`1_SourceCode/scripts/provision_resources.py --tracks demo_small`):**
  - `2_Database/datasets/demo_small/`: `eval.csv` (1,238 B), `demo_pool.csv` (966 B)
  - `4_TemporalCache/models/scibert/`: `config.json` (385 B), `pytorch_model.bin` (442,221,694 B), `vocab.txt` (227,845 B)
  - `4_TemporalCache/models/nltk_data/corpora/`: `words/`, `words.zip`

### Isolated Offline Run
- **Isolated `KROMA_ROOT`:** `E:\Users\todoranc\AppData\Local\Temp\kroma-demo-run-f089f3ed` (copied `1_SourceCode`, `2_Database`, and `4_TemporalCache/models` only; zero prior checkpoints).
- **Offline flags:** `KROMA_OFFLINE=1`, `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`.
- **Command executed:**
  ```powershell
  & .\.venv\Scripts\python.exe -m kroma.cli run --dataset demo_small --model qwen2.5:3b --ollama-url http://127.0.0.1:11434 --size full --offline --no-resume
  ```
- **Run ID & Signature:** `run_id = 20261203T090802Z_demo_small_qwen2.5-3b_6035dc1da3` (`checkpoint_key = 6035dc1da3`), elapsed `21.94s`, exit code `0`.
- **Generated Artifacts:**
  - `4_TemporalCache/embeddings/`: [demo_small_source_a8f3402150efc28c.npz](file:///E:/Users/todoranc/AppData/Local/Temp/kroma-demo-run-f089f3ed/4_TemporalCache/embeddings/demo_small_source_a8f3402150efc28c.npz) (93,704 B), [demo_small_target_ab82e3f1de524fc1.npz](file:///E:/Users/todoranc/AppData/Local/Temp/kroma-demo-run-f089f3ed/4_TemporalCache/embeddings/demo_small_target_ab82e3f1de524fc1.npz) (99,916 B)
  - `4_TemporalCache/checkpoints/results/demo_small/`: [qwen2.5-3b_demo_small_6035dc1da3.jsonl](file:///E:/Users/todoranc/AppData/Local/Temp/kroma-demo-run-f089f3ed/4_TemporalCache/checkpoints/results/demo_small/qwen2.5-3b_demo_small_6035dc1da3.jsonl) (7,519 B)
  - `4_TemporalCache/logs/`: [kroma.log](file:///E:/Users/todoranc/AppData/Local/Temp/kroma-demo-run-f089f3ed/4_TemporalCache/logs/kroma.log)
  - `5_Build/predictions/results/demo_small/`: [20261203T090802Z_demo_small_qwen2.5-3b_6035dc1da3.jsonl](file:///E:/Users/todoranc/AppData/Local/Temp/kroma-demo-run-f089f3ed/5_Build/predictions/results/demo_small/20261203T090802Z_demo_small_qwen2.5-3b_6035dc1da3.jsonl) (7,519 B)
  - `5_Build/reviews/results/demo_small/`: [expert_queries_20261203T090802Z_demo_small_qwen2.5-3b_6035dc1da3.csv](file:///E:/Users/todoranc/AppData/Local/Temp/kroma-demo-run-f089f3ed/5_Build/reviews/results/demo_small/expert_queries_20261203T090802Z_demo_small_qwen2.5-3b_6035dc1da3.csv) (169 B)
  - `5_Build/metrics/results/demo_small/`: [20261203T090802Z_demo_small_qwen2.5-3b_6035dc1da3.metrics.json](file:///E:/Users/todoranc/AppData/Local/Temp/kroma-demo-run-f089f3ed/5_Build/metrics/results/demo_small/20261203T090802Z_demo_small_qwen2.5-3b_6035dc1da3.metrics.json) (7,719 B)
  - `5_Build/results/results/demo_small/`: [20261203T090802Z_demo_small_qwen2.5-3b_6035dc1da3.summary.json](file:///E:/Users/todoranc/AppData/Local/Temp/kroma-demo-run-f089f3ed/5_Build/results/results/demo_small/20261203T090802Z_demo_small_qwen2.5-3b_6035dc1da3.summary.json) (17,460 B)

---

## Step 3: Phase-by-Phase Pipeline Walkthrough & Extracted Run Data

Orchestration starts in [`MatchingRun.execute()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/pipeline.py#L96-L99) → `prepare()` → `score_pairs()` → `finish()`.

---

### Phase 1 — Load (Configuration, Ontologies, Sampling & Graph Initialization)

**Source:** [`MatchingRun.prepare()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/pipeline.py#L101-L154), [`_load_configs()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/pipeline.py#L278-L373), [`_verify_models()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/pipeline.py#L374-L386), [`_build_task()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/pipeline.py#L430-L469), [`_prepare_graph()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/pipeline.py#L470-L482), [`CsvAlignmentLoader.load()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/tasks/loader.py#L78-L116), [`build_ontology_matching_task()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/tasks/builder.py#L68-L139), [`compute_node_ranks()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/algorithms/utils.py#L4-L28).

#### 1.1 Resolved Configurations & Ollama `/api/show` Verification
`prepare()` seeds `random.seed(42)` and `np.random.seed(42)` ([constants.py](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/config/constants.py#L23)) and resolves defaults (`temperature=0.3`, `confidence_threshold=8.5`, `n_shot_demo=5`, `context_length=4096`, `max_tokens=1024`, `embedding_model="allenai/scibert_scivocab_uncased"`).

- **[demo_small.json](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/configs/datasets/demo_small.json):**
  ```json
  {
    "subtask": "demo_small",
    "task_name": "ontology_matching",
    "is_demo": true,
    "source_ontology": "Demo Biomedical Source Ontology",
    "target_ontology": "Demo Clinical Target Ontology",
    "datasets": ["eval"],
    "demo_csv": "2_Database/datasets/demo_small/demo_pool.csv",
    "dataset_type": "demo-small",
    "csv_folder": "2_Database/datasets/demo_small",
    "source_dict": "demo_src",
    "target_dict": "demo_tgt",
    "default_query_options": ["demo_src", "demo_tgt", "ontology"],
    "sample_sz": 6
  }
  ```
- **[dictionary.json](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/configs/dictionary.json#L16-L17)** maps `demo_src` → `2_Database/dictionaries/demo_src_dict.jsonl` and `demo_tgt` → `2_Database/dictionaries/demo_tgt_dict.jsonl`.
- **Ollama `/api/show` Verification ([`inspect_ollama_model()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/model_providers/ollama_provider.py#L124-L188)):**
  ```json
  {
    "name": "qwen2.5:3b",
    "parameter_count": 3085938688,
    "parameter_label": "3.09B (3,085,938,688)",
    "architecture": "qwen2",
    "quantization_level": "Q4_K_M",
    "format": "gguf",
    "context_length": 32768,
    "capabilities": ["completion", "tools"],
    "eligible": true,
    "rejection_reason": null
  }
  ```

#### 1.2 Raw Input Samples (Evaluation CSV, Disjoint Demo Pool & Dictionaries)
- **[eval.csv](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/2_Database/datasets/demo_small/eval.csv)** (12 evaluation pairs: 6 positive, 6 negative; first 4 rows):
  ```csv
  source,source_uri,target,target_uri,relation
  cardiac_muscle,http://demo.local/src#cardiac_muscle,myocardium,http://demo.local/tgt#myocardium,1
  cardiac_muscle,http://demo.local/src#cardiac_muscle,skeletal_muscle,http://demo.local/tgt#skeletal_muscle,0
  cerebrum,http://demo.local/src#cerebrum,telencephalon,http://demo.local/tgt#telencephalon,1
  cerebrum,http://demo.local/src#cerebrum,cerebellum,http://demo.local/tgt#cerebellum,0
  ```
- **[demo_pool.csv](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/2_Database/datasets/demo_small/demo_pool.csv)** (10 disjoint few-shot pairs: 5 positive, 5 negative; sample rows):
  ```csv
  source,source_uri,target,target_uri,relation
  alveolus,http://demo.local/src#alveolus,lung_alveolus,http://demo.local/tgt#lung_alveolus,1
  cornea,http://demo.local/src#cornea,eye_cornea,http://demo.local/tgt#eye_cornea,1
  alveolus,http://demo.local/src#alveolus,cerebellum,http://demo.local/tgt#cerebellum,0
  trachea,http://demo.local/src#trachea,renal_medulla,http://demo.local/tgt#renal_medulla,0
  ```
- **Dictionary entries ([demo_src_dict.jsonl](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/2_Database/dictionaries/demo_src_dict.jsonl) & [demo_tgt_dict.jsonl](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/2_Database/dictionaries/demo_tgt_dict.jsonl)):**
  ```json
  {"concept_code": "cardiac_muscle", "uri": "http://demo.local/src#cardiac_muscle", "labels": ["cardiac muscle"], "synonyms": ["heart muscle", "myocardium"], "parents": ["muscle_tissue"], "children": ["myocyte"]}
  {"concept_code": "myocardium", "uri": "http://demo.local/tgt#myocardium", "labels": ["myocardium"], "synonyms": ["heart muscle tissue"], "parents": ["muscular_layer"], "children": ["cardiomyocyte"]}
  ```
  `build_ontology_matching_task()` samples `sample_sz=6` positives + `6` negatives (all 12 rows) and shuffles them deterministically under seed `42` (starting with `renal_cortex ↔ kidney_cortex` at index 1 and placing `cardiac_muscle ↔ myocardium` at index 10).

#### 1.3 Constructed Ontology Graphs & Initial Refinement State
[`CsvAlignmentLoader._populate_dict_nodes_and_edges()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/tasks/loader.py#L44-L77) adds all dictionary concepts as nodes and inserts directed `parent → child` edges whenever both endpoints exist in the dictionary:
- **Source graph (`G1`):** `15` concept nodes, `3` directed edges:
  - `cardiac_muscle → myocyte`
  - `renal_cortex → nephron`
  - `trachea → bronchus`
- **Target graph (`G2`):** `16` concept nodes, `0` directed edges (parent/child names like `muscular_layer` and `cardiomyocyte` are not dictionary keys in `demo_tgt_dict.jsonl`).
- **Merged graph (`self.compressed_graph` via [`merge_graphs()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/algorithms/utils.py#L31-L36)):** `31` nodes (`15 + 16`), `3` directed edges.
- **Initial root-based ranks (`compute_node_ranks`):** `28` root nodes at rank `0`, and `3` child nodes at rank `1`: `{'myocyte': 1, 'nephron': 1, 'bronchus': 1}`.
- **Initial equivalence classes (`self.equiv_classes`):** `31` identity entries (`node → node` for all 31 `(code, uri)` tuples).
- **`prepare()` initial `offline_refine`:** computes a 1-parent quotient (`alveolus → [myocyte, bronchus]`) and discards the returned adjacency (retaining `compressed_graph`), followed by `_replay_checkpoint_refinement()` (no-op because our isolated checkpoint is empty).

---

### Phase 2 — Retrieve (Knowledge Strategies, Embeddings & Vector Stores)

**Source:** [`_enrich_metadata()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/tasks/builder.py#L38-L65), [`query_engine.query()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/tasks/query_engine.py#L273-L302), [`_build_stores()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/pipeline.py#L483-L515), [`_combined_with_cache()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/pipeline.py#L516-L570), [`compute_combined_embeddings()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/algorithms/node2vec.py#L66-L85), [`VectorStore`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/retrieval/vector_store.py#L6-L36), [`_build_demo_block()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/pipeline.py#L604-L615).

#### 2.1 Embedding Caches (`.npz`) Verification: 768-d SciBERT + 128-d Node2Vec = 896-d Combined
Both sides pass the **merged** 31-node, 3-edge `compressed_graph` to `compute_combined_embeddings()`. Because `graph.number_of_edges() == 3 > 0`, Node2Vec trains a 128-d Skip-Gram model on 6,200 walks (`num_walks=200`, `walk_length=30`, `seed=42`) over all 31 nodes—so **both** source and target receive non-zero 128-d structural vectors (had the merged graph contained `0` edges, [`node2vec.py:78-80`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/algorithms/node2vec.py#L78-L80) would have fallen back to `np.zeros((N, 128), dtype="float32")`).

| Cache File (`$KROMA_ROOT/4_TemporalCache/embeddings/`) | `text` shape (`float32`) | `text` L2 norm range | `combined` shape (`float32`) | `combined[:, :768] == text` | `combined[:, 768:]` (Node2Vec 128-d) |
|---|---|---|---|---|---|
| `demo_small_source_a8f3402150efc28c.npz` | `(15, 768)` | `[22.0505, 22.9056]` | `(15, 896)` | `True` | `15/15` non-zero, norm `[0.0479, 0.0569]` |
| `demo_small_target_ab82e3f1de524fc1.npz` | `(16, 768)` | `[21.9504, 23.0044]` | `(16, 896)` | `True` | `16/16` non-zero, norm `[0.0479, 0.0549]` |

- **Sample vector slices extracted directly from the `.npz` arrays:**
  - Source `node[0]` (`cardiac_muscle`, label `"cardiac muscle"`):
    - `text[:5]` (SciBERT CLS): `[0.561019, 0.274904, -0.724039, 0.310623, 0.080211]`
    - `combined[768:773]` (Node2Vec): `[-0.007350, -0.001478, -0.006883, 0.000290, 0.001636]`
  - Target `node[0]` (`myocardium`, label `"myocardium"`):
    - `text[:5]` (SciBERT CLS): `[0.342124, 0.925909, 0.233239, -0.002356, -0.011314]`
    - `combined[768:773]` (Node2Vec): `[0.007725, -0.002219, 0.001921, -0.002190, 0.006754]`

#### 2.2 VectorStore Indexing (Excluding Evaluation Concepts)
To prevent self-retrieval leakage, [`_build_stores()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/pipeline.py#L487-L514) excludes all concept codes present in `task_aligns` from each side's `VectorStore` and indexes only the remaining non-evaluation concepts using their 896-d combined vectors:
- **Excluded eval source codes (7):** `cardiac_muscle`, `cerebrum`, `femur`, `hepatic_duct`, `osteoblast`, `pulmonary_vein`, `renal_cortex`
- **Indexed `src_store` (`pool_src`, 8 concepts):** `alveolus`, `bronchus`, `cornea`, `erythrocyte`, `myocyte`, `nephron`, `pancreas`, `trachea`
- **Excluded eval target codes (11):** `cerebellum`, `common_hepatic_duct`, `kidney_cortex`, `lung_vein`, `myocardium`, `pulmonary_artery`, `red_blood_cell`, `renal_medulla`, `skeletal_muscle`, `telencephalon`, `thigh_bone`
- **Indexed `tgt_store` (`pool_tgt`, 5 concepts):** `bone_forming_cell`, `eye_cornea`, `lung_alveolus`, `pancreatic_organ`, `windpipe`

#### 2.3 Extracted Retrieval Artifacts for Two Concrete Candidate Pairs

##### Pair A (Positive Ground Truth = `1`, Observation #10): `cardiac_muscle` ↔ `myocardium`
- **Pairwise 768-d SciBERT cosine similarity:** `0.864405`
- **Enriched metadata (`query_engine.query()` with `["demo_src", "demo_tgt", "ontology"]`):**
  - Source `cardiac_muscle`: `parents=["muscle_tissue"]`, `children=["myocyte"]`, `synonyms=["myocardium", "heart muscle"]`, `labels=["cardiac muscle"]`
  - Target `myocardium`: `parents=["muscular_layer"]`, `children=["cardiomyocyte"]`, `synonyms=["heart muscle tissue"]`, `labels=["myocardium"]`
- **Top-3 896-d `VectorStore.query(top_k=3)` neighbors:**
  - `src_store`: `myocyte` (`"myocyte"`, `0.878418`), `pancreas` (`"pancreas"`, `0.854222`), `cornea` (`"cornea"`, `0.848973`)
  - `tgt_store`: `windpipe` (`"trachea"`, `0.910734`), `bone_forming_cell` (`"osteoblast"`, `0.888107`), `pancreatic_organ` (`"pancreas"`, `0.879287`)
- **Sampled 5-shot demonstrations (`_build_demo_block()`):**
  1. `trachea` (`"trachea"`) ↔ `renal_medulla` (`"renal medulla"`) → `0`
  2. `cornea` (`"cornea"`) ↔ `eye_cornea` (`"corneal layer"`) → `1`
  3. `cornea` (`"cornea"`) ↔ `thigh_bone` (`"thigh bone"`) → `0`
  4. `alveolus` (`"pulmonary alveolus"`) ↔ `lung_alveolus` (`"lung alveolus"`) → `1`
  5. `erythrocyte` (`"erythrocyte"`) ↔ `red_blood_cell` (`"red blood cell"`) → `1`

##### Pair B (Negative Ground Truth = `0`, Observation #6 — triggers Confidence Gate): `cerebrum` ↔ `cerebellum`
- **Pairwise 768-d SciBERT cosine similarity:** `0.728126`
- **Enriched metadata (`query_engine.query()`):**
  - Source `cerebrum`: `parents=["brain"]`, `children=["cerebral_cortex"]`, `synonyms=["telencephalon"]`, `labels=["cerebrum"]`
  - Target `cerebellum`: `parents=["encephalon"]`, `children=[]`, `synonyms=["hindbrain structure"]`, `labels=["cerebellum"]`
- **Top-3 896-d `VectorStore.query(top_k=3)` neighbors:**
  - `src_store`: `bronchus` (`"bronchus"`, `0.830617`), `alveolus` (`"pulmonary alveolus"`, `0.807796`), `pancreas` (`"pancreas"`, `0.776866`)
  - `tgt_store`: `windpipe` (`"trachea"`, `0.901664`), `pancreatic_organ` (`"pancreas"`, `0.892669`), `lung_alveolus` (`"lung alveolus"`, `0.818953`)
- **Sampled 5-shot demonstrations (`_build_demo_block()`):**
  1. `erythrocyte` (`"erythrocyte"`) ↔ `red_blood_cell` (`"red blood cell"`) → `1`
  2. `alveolus` (`"pulmonary alveolus"`) ↔ `lung_alveolus` (`"lung alveolus"`) → `1`
  3. `pancreas` (`"pancreas"`) ↔ `pancreatic_organ` (`"pancreas"`) → `1`
  4. `alveolus` (`"pulmonary alveolus"`) ↔ `cerebellum` (`"cerebellum"`) → `0`
  5. `trachea` (`"trachea"`) ↔ `windpipe` (`"trachea"`) → `1`

---

### Phase 3 — Decide (Prompt Assembly, Ollama Chat Inference & Confidence Gating)

**Source:** [`_score_pair()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/pipeline.py#L617-L706), [`InferenceStrategy.run()` / `_run_rounds()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/agents/inference.py#L34-L205), [`build_task_prompt()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/tasks/prompts/builders.py#L40-L68), [`OllamaProvider.create_completion()` / `parse_response()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/model_providers/ollama_provider.py#L260-L336), [`parse_llm_decision()` / `evaluate_decision()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/agents/utils.py#L60-L154).

#### 3.1 Verbatim Prompts Sent to Ollama `/api/chat` for Pair #10 (`cardiac_muscle` ↔ `myocardium`)
*(Note: `Node2Vec.__init__` calls `random.seed(42)` on the merged graph during cache-miss training, making the post-embedding RNG stream entering `score_pairs()` 100% deterministic. Also note how `meta_block` retains raw dictionary parents `muscle_tissue` / `muscular_layer`, whereas [`clean_terms()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/tasks/prompts/builders.py#L12-L14) strips underscore-containing identifiers inside the `TASK_PROMPT` slots, turning those parent slots into `none`.)*

**System Prompt (`messages[0].content`):**
```text

You are OntoMapper, an agent that determines whether two ontology concepts are closedly related based on their names and hierarchical relationships. Given the following inputs for each concept: names, parent concepts, and child concepts, analyze the provided information and output "Yes" if the concepts are closedly related, or "No" if they are different. Your decision should be based solely on the comparison of the concept names (which may include multiple labels) and their hierarchical context.
```

**User Prompt (`messages[1].content` = `demo_block + meta_block + rag_block + TASK_PROMPT`):**
```text
Here are some examples of source<->target -> relation:
The concept "trachea" and "renal medulla" do not appear to be related.

The concept "cornea" and "corneal layer" are related.

The concept "cornea" and "thigh bone" do not appear to be related.

The concept "pulmonary alveolus" and "lung alveolus" are related.

The concept "erythrocyte" and "red blood cell" are related.

The source concept "cardiac muscle" has parents muscle_tissue, children myocyte, synonyms myocardium, heart muscle, and labels cardiac muscle.
The target concept "myocardium" has parents muscular_layer, children cardiomyocyte, synonyms heart muscle tissue, and labels myocardium.

For the source concept "cardiac muscle", the most similar context labels are: myocyte, pancreas, cornea. For the target concept "myocardium", the most similar context labels are: trachea, osteoblast, pancreas.



Task definition: The task of Ontology Mapping can be defined as follows. Given the source and target ontologies, the objective is to generate a set of mappings between the concepts of source ontologies and target ontologies. This is essentially a binary classification task that determines if two concepts, given their names (multiple labels per concept possible) and/or additional structural contexts, refer to the same real-world entity.
Given the lists of names and hierarchical relationships associated with two concepts, your task is to determine whether these concepts refer to the same real-world entity or not. Consider the following:

Source Concept Names: cardiac muscle
Parent Concepts of the Source Concept: none
Child Concepts of the Source Concept: myocyte
Synonym Concepts of the Source Concept: myocardium, heart muscle

Target Concept Names: myocardium
Parent Concepts of the Target Concept: none
Child Concepts of the Target Concept: cardiomyocyte
Synonym Concepts of the Target Concept: heart muscle tissue

Analyze the names and the hierarchical information provided for each concept and provide a conclusion on whether these two concepts refer to the same real-world entity or not (“Yes” or “No”) based on their associated names and hierarchical relationships. 
Only output <answer>Yes</answer> or <answer>No</answer>.

As you completed the above task, give a score of how confident you are with your answer? Only a single number within the range of 0 to 10 (i.e. <confidence>0-10</confidence>).
```

#### 3.2 Raw Model Response, Parsing & Confidence Gating (τ = 8.5)
- **Pair #10 (`cardiac_muscle` ↔ `myocardium`):**
  - **Raw Ollama response:**
    ```xml
    <answer>Yes</answer>
    <confidence>10</confidence>
    ```
  - **Token counts:** `prompt_eval_count = 629`, `eval_count = 16`, `token_count = 645`, `api_call_cnt = 1`.
  - **`parse_llm_decision()`:** `answer = 1` (`"Yes"`), `confidence = 10.0`, `parse_status = "valid"`.
  - **`evaluate_decision(threshold=8.5)`:** `10.0 >= 8.5` and `answer == 1` → `pred_relation = 1`, `accepted = True`, `decision_status = "accepted"`, `expert_review = False`.
- **Contrast — Pair #6 (`cerebrum` ↔ `cerebellum`):**
  - **Raw Ollama response:** `<answer>No</answer>\n<confidence>5</confidence>` (`prompt_eval_count = 639`, `eval_count = 15`).
  - **`parse_llm_decision()`:** `answer = 0`, `confidence = 5.0`, `parse_status = "valid"`.
  - **`evaluate_decision(threshold=8.5)`:** `5.0 < 8.5` → `pred_relation = 0`, `accepted = False`, `decision_status = "uncertain"`, `expert_review = True` (queued to review CSV with `reason = "uncertain_valid"`).

#### 3.3 All 12 Scored Pairs Summary Table

| # | Source Code | Target Code | 768-d Sim | GT | Raw Ans | Conf | Decision Status | Final `pred_relation` | Expert Review | Tokens (in+out) |
|---:|---|---|---:|---:|---:|---:|---|---:|:---:|---:|
| 1 | `renal_cortex` | `kidney_cortex` | `0.915448` | 1 | 1 (Yes) | `10.0` | `accepted` | 1 | No | 623 + 16 |
| 2 | `osteoblast` | `red_blood_cell` | `0.734094` | 0 | 0 (No) | `10.0` | `rejected` | 0 | No | 623 + 15 |
| 3 | `pulmonary_vein` | `lung_vein` | `0.955199` | 1 | 1 (Yes) | `10.0` | `accepted` | 1 | No | 637 + 16 |
| 4 | `hepatic_duct` | `renal_medulla` | `0.831713` | 0 | 0 (No) | `10.0` | `rejected` | 0 | No | 639 + 15 |
| 5 | `renal_cortex` | `renal_medulla` | `0.941447` | 0 | 0 (No) | `10.0` | `rejected` | 0 | No | 619 + 15 |
| 6 | `cerebrum` | `cerebellum` | `0.728126` | 0 | 0 (No) | `5.0` | `uncertain` | 0 | **Yes** | 639 + 15 |
| 7 | `cerebrum` | `telencephalon` | `0.791549` | 1 | 1 (Yes) | `10.0` | `accepted` | 1 | No | 646 + 16 |
| 8 | `cardiac_muscle` | `skeletal_muscle` | `0.927275` | 0 | 0 (No) | `10.0` | `rejected` | 0 | No | 626 + 15 |
| 9 | `hepatic_duct` | `common_hepatic_duct` | `0.978023` | 1 | 1 (Yes) | `10.0` | `accepted` | 1 | No | 643 + 16 |
| 10 | `cardiac_muscle` | `myocardium` | `0.864405` | 1 | 1 (Yes) | `10.0` | `accepted` | 1 | No | 629 + 16 |
| 11 | `pulmonary_vein` | `pulmonary_artery` | `0.967311` | 0 | 0 (No) | `10.0` | `rejected` | 0 | No | 630 + 15 |
| 12 | `femur` | `thigh_bone` | `0.831099` | 1 | 1 (Yes) | `10.0` | `accepted` | 1 | No | 618 + 16 |

---

### Phase 4 — Refine & Finish (Online/Offline Bisimilarity Refinement & Output Artifacts)

**Source:** [`_score_pair()` refinement branch](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/pipeline.py#L707-L727), [`_snapshot_refine()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/pipeline.py#L596-L602), [`finish()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/pipeline.py#L193-L259), [`offline_refine()` / `online_refine()`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/algorithms/refinement.py#L4-L147).

#### 4.1 Step-by-Step Bisimilarity Refinement Trace
- **Online refinement (`online_refine`)** runs on all `11` accepted decisions (`6` `accepted` positives → `merged`, `5` `rejected` negatives → `preserved_split`) and is skipped on Pair #6 (`skipped_uncertain`). Zero conflict edges (`expert_questions = []`) occurred across the run.
  - Because `online_refine` inserts `full_graph[u].add(v)` before branching on `pred` ([`refinement.py:86-87`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/algorithms/refinement.py#L86-L87)), and all candidate pairs had equal block rank `ru == rv == 0`, accepted positives execute the equal-rank partial-merge branch ([`refinement.py:111-120`](file:///e:/PERSONAL/GitHub/1_Applied-Computational-Intelligence-UBB/Year2_Semester1_ApplicationComputationalLinguistics/RR2_KROMA_LOCAL_V2/1_SourceCode/kroma/algorithms/refinement.py#L111-L120)), reassigning outgoing children of `blocks[bu]` into `bv`:
    - **Obs #1 (`renal_cortex ↔ kidney_cortex`, `pred=1`, `merged`):** `equiv_classes[nephron]` updated `nephron → kidney_cortex`.
    - **Obs #2–#4:** `#2` (`preserved_split`), `#3` (`pulmonary_vein ↔ lung_vein`, `merged`, no extra children), `#4` (`preserved_split`, adds edge `hepatic_duct → renal_medulla`).
    - **Periodic `offline_refine` before Obs #5 (`idx=5`, `OFFLINE_REFINE_EVERY=5`):** snapshot had `7` edges (`3` initial + `4` online); quotient compressed to `1` parent key `alveolus → [bronchus, kidney_cortex]`, updating `self.rank_attr_map` to `{alveolus: 0, bronchus: 1, kidney_cortex: 1}` (`0.000s`).
    - **Obs #5 (`renal_cortex ↔ renal_medulla`, `pred=0`, `preserved_split`)** and **Obs #6 (`cerebrum ↔ cerebellum`, `skipped_uncertain`)**: no equivalence changes.
    - **Obs #7 (`cerebrum ↔ telencephalon`, `pred=1`, `merged`)** and **Obs #8 (`cardiac_muscle ↔ skeletal_muscle`, `pred=0`, `preserved_split`, adds edge `cardiac_muscle → skeletal_muscle`)**: no equivalence changes.
    - **Obs #9 (`hepatic_duct ↔ common_hepatic_duct`, `pred=1`, `merged`):** `equiv_classes[renal_medulla]` updated `renal_medulla → common_hepatic_duct`.
    - **Periodic `offline_refine` before Obs #10 (`idx=10`):** snapshot had `11` edges; quotient compressed to `alveolus → [bronchus, common_hepatic_duct]`, updating `self.rank_attr_map` to `{alveolus: 0, bronchus: 1, common_hepatic_duct: 1}` (`0.000s`).
    - **Obs #10 (`cardiac_muscle ↔ myocardium`, `pred=1`, `merged`):** children `{myocyte, skeletal_muscle}` of `cardiac_muscle` reassigned into block `myocardium` (`equiv_classes[myocyte] = myocardium`, `equiv_classes[skeletal_muscle] = myocardium`).
    - **Obs #11 (`preserved_split`) & Obs #12 (`femur ↔ thigh_bone`, `merged`)**: no further equivalence changes.
  - **Final `offline_refine` in `finish()`:** runs over `14` active edges (`3` initial + `11` accepted decisions), producing a `6`-parent, `11`-edge quotient (total offline refinement time: `0.0007s`; total online refinement time: `0.0008s`).
  - **Final non-singleton equivalence classes (3):**
    - `kidney_cortex`: `["kidney_cortex", "nephron"]`
    - `common_hepatic_duct`: `["common_hepatic_duct", "renal_medulla"]`
    - `myocardium`: `["myocardium", "myocyte", "skeletal_muscle"]`

#### 4.2 Final Build Artifacts in `$KROMA_ROOT/5_Build/`

1. **`predictions/results/demo_small/20261203T090802Z_demo_small_qwen2.5-3b_6035dc1da3.jsonl`** (12 lines; showing the two traced records, lines 6 and 10):
   ```json
   {"source_label": "cerebrum", "target_label": "cerebellum", "source": "cerebrum", "source_uri": "http://demo.local/src#cerebrum", "target": "cerebellum", "target_uri": "http://demo.local/tgt#cerebellum", "similarity": 0.728126, "confidence": 5.0, "true_relation": 0, "pred_relation": 0, "raw_prediction": 0, "decision_status": "uncertain", "parse_status": "valid", "accepted": false, "expert_review": true, "refinement_effect": "skipped_uncertain", "raw_response": "<answer>No</answer>\n<confidence>5</confidence>", "api_metrics": {"input_token": 639, "output_token": 15, "token_count": 654, "api_call_cnt": 1}}
   {"source_label": "cardiac muscle", "target_label": "myocardium", "source": "cardiac_muscle", "source_uri": "http://demo.local/src#cardiac_muscle", "target": "myocardium", "target_uri": "http://demo.local/tgt#myocardium", "similarity": 0.864405, "confidence": 10.0, "true_relation": 1, "pred_relation": 1, "raw_prediction": 1, "decision_status": "accepted", "parse_status": "valid", "accepted": true, "expert_review": false, "refinement_effect": "merged", "raw_response": "<answer>Yes</answer>\n<confidence>10</confidence>", "api_metrics": {"input_token": 629, "output_token": 16, "token_count": 645, "api_call_cnt": 1}}
   ```

2. **`reviews/results/demo_small/expert_queries_20261203T090802Z_demo_small_qwen2.5-3b_6035dc1da3.csv`** (full contents):
   ```csv
   source,target,reason,confidence,expert_edge
   "('cerebrum', 'http://demo.local/src#cerebrum')","('cerebellum', 'http://demo.local/tgt#cerebellum')",uncertain_valid,5.0,
   ```

3. **`metrics/results/demo_small/20261203T090802Z_demo_small_qwen2.5-3b_6035dc1da3.metrics.json`** (core evaluation, token & timing sections):
   ```json
   {
     "run_id": "20261203T090802Z_demo_small_qwen2.5-3b_6035dc1da3",
     "checkpoint_key": "6035dc1da3",
     "offline_mode": true,
     "confidence_threshold": 8.5,
     "temperature": 0.3,
     "api_metrics": {
       "input_token": 7572,
       "output_token": 186,
       "token_count": 7758,
       "api_call_cnt": 12
     },
     "metrics": {
       "precision": 1.0,
       "recall": 1.0,
       "f1": 1.0,
       "tp": 6,
       "fp": 0,
       "fn": 0,
       "tn": 6,
       "total_pairs": 12,
       "expert_review_count": 1
     },
     "running_time": 21.94,
     "cost": {
       "model": "qwen2.5:3b",
       "cost_usd": null,
       "api_calls": 12,
       "tokens_per_call": 646,
       "cost_usd_per_pair": null
     },
     "timings": {
       "offline_refinement": 0.0007,
       "online_refinement": 0.0008,
       "total": 21.94
     }
   }
   ```

4. **`results/results/demo_small/20261203T090802Z_demo_small_qwen2.5-3b_6035dc1da3.summary.json`** (17,460 B):
   - **Structure:** Contains all 31 keys from `metrics.json` (`run_id`, `checkpoint_key`, `method`, `datasets`, `agent_backend`, `agent_model`, `model_metadata`, `embedding_model`, `task`, `subtask`, `is_demo`, `query_options`, `confidence_threshold`, `enable_knowledge_retrieval`, `enable_refinement`, `n_shot_demo`, `temperature`, `context_length`, `max_tokens`, `timeout`, `n_rounds`, `agent_configs`, `offline_mode`, `dataset_provenance`, `api_metrics`, `metrics`, `running_time`, `cost`, `timings`, `artifacts`, `source_checksums`) plus `pair_results` (array of all 12 scored JSONL records).
   - **Provenance hashes (`source_checksums` — SHA-256 of 45 Python modules under `kroma/`):**
     - `kroma\pipeline.py`: `26f793cc8eb8f3ebea7fbdf5a3bd8fe85ca8907b6e13d17b7941d64f972a16dd`
     - `kroma\agents\inference.py`: `ea573d6436c6fe516cab91de8d234e48fae92862b0e4751c9a7e183606586a88`
     - `kroma\agents\utils.py`: `7087e4cfb113213377adae8fbb991892934a75bbb484bbd78ba72a8d4512d91d`
     - `kroma\algorithms\node2vec.py`: `b25e649159b74ee7f92fb7cc300baebb5b898e8aa2f148b1f86743c1cf88721d`
     - `kroma\algorithms\refinement.py`: `6ba3dce2859e196dae87f4dbf589d264b2de84f6ac41720ec0d1e04b71588c64`
     - `kroma\model_providers\ollama_provider.py`: `739c042dcbe3981e1a5cc0acf0e2c55e406abaf6228c94831ddf0b11b7e4eaf7`
     - `kroma\retrieval\vector_store.py`: `7209c2fcc98fda0f31702a49486a866fca8ef69d979b2cf07fde0aa7538b1071`
     - `kroma\tasks\query_engine.py`: `b62ca7851ac02d28dc2ff41637cf620eccc35439719f5d691968cd95f9099705`

---

### Preserved Isolated Run Path
The isolated experiment directory has been left intact for your direct inspection:
- **`KROMA_ROOT`:** `E:\Users\todoranc\AppData\Local\Temp\kroma-demo-run-f089f3ed`
- All workspace checkpoints/build directories inside `RR2_KROMA_LOCAL_V2` remain completely untouched. Let me know if you would like me to remove the temporary directory when you are done inspecting it.