# How Local KROMA Works Behind the GUI (Step-by-Step Demo Guide)

Local KROMA checks whether pairs of concepts from two **ontologies** (structured dictionaries of terms and their parent/child links) mean the same real-world thing. It combines local text/graph numbers (**embeddings**) with a small local language model running in Ollama, all offline on your machine.

## Big Picture Flow

```mermaid
[Browser GUI: Click "Execute Matching"]
   -> POST /api/runs -> [Local Server: 1_SourceCode/gui/server.py]
   -> Background thread runs MatchingRun.execute()
   -> 1. Load configs, check Ollama model, read CSVs & dictionaries
   -> 2. Build concept graph + SciBERT/Node2Vec embeddings + VectorStore
   -> 3. For each pair: retrieve context -> build prompt -> ask Ollama
   -> 4. Check confidence (>= 8.5?) -> update graph (refinement)
   -> 5. Save JSON/CSV files in 5_Build/ -> GUI shows table & metrics
```

## Step 1: What Happens When You Click "Execute Matching" in the GUI

When you pick a model (`qwen2.5:3b`) and dataset (`demo_small`) in the browser and click **Execute Matching**:

1. The browser (`1_SourceCode/gui/static/app.js`) sends a `POST /api/runs` JSON request with your settings (model, dataset, confidence threshold `8.5`, `5`-shot examples, knowledge retrieval on, refinement on).
2. The local Python server (`1_SourceCode/gui/server.py`) creates a job in `GuiRunManager.start_run()` and starts `MatchingRun.execute()` inside a background thread so the web page stays responsive.
3. Every `750 ms`, the browser polls `GET /api/runs/<job_id>` to update the live phase name, progress counter, log messages, and scored rows table.

## Step 2: Loading Data and Checking the Model

Inside `MatchingRun.prepare()` (`1_SourceCode/kroma/pipeline.py`), the pipeline sets a fixed random seed (`42`) and prepares everything before scoring:

- **Config loading**: Reads `1_SourceCode/configs/datasets/demo_small.json` and `dictionary.json` to locate the dataset CSVs and dictionary files.
- **Model eligibility check**: Calls Ollama `/api/show` and confirms `qwen2.5:3b` is installed, supports chat completion, and stays within the `<= 4B` parameter limit (`3.09B` parameters).
- **Dataset & dictionary loading**:
  - `2_Database/datasets/demo_small/eval.csv`: **12 test pairs** (`6` positive matches, `6` non-matches).
  - `2_Database/datasets/demo_small/demo_pool.csv`: **10 separate example pairs** used only as few-shot examples in prompts (kept separate from test pairs).
  - `2_Database/dictionaries/demo_src_dict.jsonl` (**15** source concepts) and `demo_tgt_dict.jsonl` (**16** target concepts), each storing labels, synonyms, parents, and children.

## Step 3: Building the Concept Graph and Embeddings (First Retrieval Setup)

Before calling the LLM, KROMA turns text and hierarchy links into numbers so it can measure similarity and retrieve nearby context:

1. **Merged concept graph**: Combines all `15` source + `16` target concepts (`31` nodes) and adds directed `parent -> child` edges found in the dictionaries (`3` initial edges: `cardiac_muscle -> myocyte`, `renal_cortex -> nephron`, `trachea -> bronchus`).
2. **Embeddings (turning concepts into number lists)**:
   - **SciBERT** turns each concept's label into a `768`-number text vector (capturing word meaning).
   - **Node2Vec** walks the merged concept graph and creates a `128`-number structure vector (capturing graph position).
   - Both are joined into an `896`-number **combined vector** (`768 + 128`) and saved in `4_TemporalCache/embeddings/` (source shape `(15, 896)`, target shape `(16, 896)`).
3. **VectorStore (fast similarity search)**: Stores only concepts that are **not** in the `12` test pairs (`8` source concepts and `5` target concepts). Excluding test concepts stops the pipeline from retrieving the exact answer during lookup.

## Step 4: Scoring Each Pair (Retrieval + Prompt + Local LLM)

Now `score_pairs()` loops through the 12 test pairs one by one. Here is what happens on pair #10 (`cardiac_muscle` vs `myocardium`, true match = `1`):

1. **Cosine similarity** (a score from `-1` to `1` measuring how close two SciBERT text vectors point):
   - Computes `0.864405` between `"cardiac muscle"` and `"myocardium"`.
2. **Retrieving extra context**:
   - **Few-shot examples**: Samples `5` solved examples from `demo_pool.csv` (for example, `"cornea"` and `"corneal layer"` are related; `"trachea"` and `"renal medulla"` are not).
   - **Dictionary details**: Reads `cardiac_muscle` (synonyms: `heart muscle, myocardium`; child: `myocyte`) and `myocardium` (synonym: `heart muscle tissue`; child: `cardiomyocyte`).
   - **VectorStore neighbors**: Queries the non-test pools for the top `3` closest context labels on each side.
3. **Building the prompt and calling Ollama**:
   - Combines the system instructions, `5` examples, dictionary facts, top-3 neighbor labels, and the task question into one prompt sent to Ollama `qwen2.5:3b` (`/api/chat`, `temperature=0.3`).
   - Ollama replies: `<answer>Yes</answer>` and `<confidence>10</confidence>` (`629` input tokens, `16` output tokens).
4. **Parsing the answer**: Extracts `pred_relation = 1` and `confidence = 10.0`.

## Step 5: Confidence Check and Graph Refinement

After parsing, KROMA compares the confidence score against the threshold (`8.5`):

- **High confidence (`>= 8.5`)**: The decision is marked `accepted` (if `Yes`) or `rejected` (if `No`). For example, `cardiac_muscle <-> myocardium` scored `10.0 >= 8.5`, so it was `accepted`.
- **Low confidence (`< 8.5`)**: The decision is marked `uncertain` and flagged for **expert review** instead of changing the graph. In this demo run, `hepatic_duct <-> renal_medulla` (confidence `5.0`) and `cardiac_muscle <-> skeletal_muscle` (confidence `8.0`) fell below `8.5` and were saved to the expert review CSV.
- **Refinement (updating the graph as pairs are solved)**:
  - **Online refinement** (`online_refine`) runs on accepted/rejected pairs: `Yes` predictions merge the concept groups (`merged`), while `No` predictions keep them separate (`preserved_split`). Uncertain pairs are skipped (`skipped_uncertain`).
  - **Offline refinement** (`offline_refine`) runs every `5` pairs (`idx=5`, `idx=10`) to compress the growing graph and refresh node ranks.

## Step 6: Saving Outputs and Showing Results in the GUI

In `MatchingRun.finish()`, KROMA runs one final `offline_refine`, computes **Precision**, **Recall**, and **F1**, and saves four files under `5_Build/` (plus a resumable checkpoint in `4_TemporalCache/checkpoints/`):

- `5_Build/predictions/results/demo_small/<run_id>.jsonl` (one JSON record per pair)
- `5_Build/metrics/results/demo_small/<run_id>.metrics.json` (overall scores, token counts, timings)
- `5_Build/results/results/demo_small/<run_id>.summary.json` (metrics + all `pair_results`)
- `5_Build/reviews/results/demo_small/expert_queries_<run_id>.csv` (uncertain pairs for human review)

The background thread marks the job `completed`, and the GUI displays the final metrics, expandable model responses, and buttons to export CSV or open the output folder.

## Demo Execution Results (Actual Run on `demo_small`)

Executed offline with:

```bash
KROMA_OFFLINE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 \
  .venv/bin/kroma run --dataset demo_small --model qwen2.5:3b \
  --ollama-url http://127.0.0.1:11434 --size full --offline --no-resume
```

- **Run ID**: `20261216T193113Z_demo_small_qwen2.5-3b_6035dc1da3`
- **Runtime & Tokens**: `53.352 s` (`12` LLM calls, `7,898` total tokens: `7,563` input / `335` output)
- **Scores**: Precision = `1.0` (`100%`), Recall = `0.666667`, F1 = `0.8`
- **Counts**: `TP = 4`, `FP = 0`, `FN = 2`, `TN = 6`, `Expert Reviews = 2`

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

**Generated output files:**
- `5_Build/results/results/demo_small/20261216T193113Z_demo_small_qwen2.5-3b_6035dc1da3.summary.json`
- `5_Build/metrics/results/demo_small/20261216T193113Z_demo_small_qwen2.5-3b_6035dc1da3.metrics.json`
- `5_Build/predictions/results/demo_small/20261216T193113Z_demo_small_qwen2.5-3b_6035dc1da3.jsonl`
- `5_Build/reviews/results/demo_small/expert_queries_20261216T193113Z_demo_small_qwen2.5-3b_6035dc1da3.csv`
