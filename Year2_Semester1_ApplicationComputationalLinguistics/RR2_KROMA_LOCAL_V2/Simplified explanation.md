# Simplified Explanation: How Local KROMA Works Behind the GUI

Local KROMA checks whether pairs of concepts from two **ontologies** (structured glossaries of terms and their parent/child links) mean the same real-world thing. It turns words and map links into numbers (**embeddings**) and then asks a small local language model in Ollama, all offline on your computer.

## Big Picture Flow

```text
[Browser GUI: Click "Execute Matching"]
   -> POST /api/runs -> [Local Server: 1_SourceCode/gui/server.py]
   -> Background thread runs MatchingRun.execute()
   -> 1. Set up data files, check Ollama model, read CSVs & glossaries
   -> 2. Build concept map + SciBERT/Node2Vec numbers + search lists
   -> 3. For each pair: gather clues -> build prompt -> ask Ollama
   -> 4. Check confidence (>= 8.5?) -> update graph (refinement)
   -> 5. Save output files in 5_Build/ -> GUI shows table & scores
```

## Step 1: What Happens When You Click "Execute Matching" in the GUI

When you pick a model (`qwen2.5:3b`) and dataset (`demo_small`) in the browser and click **Execute Matching**:

1. The browser (`1_SourceCode/gui/static/app.js`) sends a `POST /api/runs` request with your settings (model, dataset, confidence threshold `8.5`, `5` example pairs, knowledge lookup on, graph refinement on).
2. The local Python server (`1_SourceCode/gui/server.py`) creates a job in `GuiRunManager.start_run()` and starts `MatchingRun.execute()` in a background thread so the web page does not freeze.
3. Every `750 ms`, the browser asks `GET /api/runs/<job_id>` for updates to show the current phase, progress counter, log messages, and results table live.

## Step 2: Setting Up the Data and Checking the AI Model

Inside `MatchingRun.prepare()` (`1_SourceCode/kroma/pipeline.py`), KROMA prepares everything it needs, almost like setting up a small test for a student:

- **Fix the random order (`seed = 42`)**: Whenever KROMA shuffles pairs or picks random examples, using a fixed seed makes sure it picks the exact same order every time you run it.
- **Find the files**: It reads two small config files (`1_SourceCode/configs/datasets/demo_small.json` and `dictionary.json`) just to know where the data files live.
- **Check the AI model**: It asks Ollama (`/api/show`) if `qwen2.5:3b` is ready, can answer chat prompts, and is small enough (this project only allows models up to `4` billion parameters, and `qwen2.5:3b` has `3.09` billion).
- **Load the data files**:
  - **Test pairs (`2_Database/datasets/demo_small/eval.csv`)**: `12` pairs of medical terms to test on (`6` that really mean the same thing, and `6` that do not).
  - **Practice examples (`2_Database/datasets/demo_small/demo_pool.csv`)**: `10` completely separate pairs whose answers are already known. KROMA only uses these as sample examples to show the AI how the task works, so the AI never sees the test answers ahead of time.
  - **Two dictionaries (`2_Database/dictionaries/demo_src_dict.jsonl` and `demo_tgt_dict.jsonl`)**: Think of these as two mini-glossaries (`15` words on the source side, `16` words on the target side). For each word, they store its readable name, synonyms (other names for it), parent (broader category), and children (more specific parts).

## Step 3: Turning Words and Connections into Numbers

A computer cannot directly "feel" how close two words are in meaning, so KROMA turns every word into a list of numbers (called an **embedding**). Words with similar meaning get similar lists of numbers.

1. **Draw one small map (concept graph)**:
   KROMA puts all `15` source words and `16` target words together (`31` words total) and draws arrows from parent to child wherever both words are in the dictionary (`cardiac_muscle -> myocyte`, `renal_cortex -> nephron`, `trachea -> bronchus`).
2. **Create two lists of numbers for every word**:
   - **Word meaning numbers (SciBERT)**: SciBERT reads each word's name (like `"cardiac muscle"`) and turns its meaning into a list of `768` numbers.
   - **Map position numbers (Node2Vec)**: Node2Vec walks around the arrows in the `31`-word map and creates a list of `128` numbers describing each word's neighborhood in the map.
   - **Join them together**: KROMA glues the `768` meaning numbers and `128` map numbers side by side into one list of `896` numbers for each word. It saves these in `4_TemporalCache/embeddings/` (source shape `(15, 896)`, target shape `(16, 896)`) so it does not have to recalculate them next time.
3. **Create a quick search list (`VectorStore`)**:
   KROMA stores the `896`-number lists in two small search indexes (one for source words, one for target words) so it can quickly look up "which other words are most similar to this one?".
   To keep things fair, it leaves out the words that appear in the `12` test pairs. That leaves `8` background source words and `5` background target words in the search lists, so a test word cannot just look up itself.

## Step 4: Solving One Pair at a Time

Now `score_pairs()` loops through the `12` test pairs one by one. Take pair #10 as an example: **`cardiac_muscle`** vs **`myocardium`** (both mean heart muscle, so the true answer is Yes).

Instead of asking the AI a bare question with no clues, KROMA builds a short cheat sheet for the pair:

1. **Measure quick word similarity (cosine similarity)**:
   It compares the `768` meaning numbers of `"cardiac muscle"` and `"myocardium"` to get a score from `-1` (opposite) to `1` (same). Here it gets `0.864405`, meaning the two labels are already quite close in meaning.
2. **Gather three kinds of extra clues**:
   - **5 solved examples**: Picks `5` random pairs from `demo_pool.csv` (such as `"cornea"` and `"corneal layer"` -> related) so the AI sees examples of Yes and No answers.
   - **Dictionary clues**: Pulls the synonyms and parent/child links for both words (for example, `cardiac_muscle` lists `heart muscle` and `myocardium` as synonyms and `myocyte` as a child; `myocardium` lists `heart muscle tissue` as a synonym and `cardiomyocyte` as a child).
   - **3 similar background words**: Searches the `VectorStore` using the `896`-number lists to grab the `3` closest background words on each side as extra context.
3. **Ask the local AI model in Ollama**:
   KROMA combines the task instructions, the `5` examples, the dictionary clues, the `3` similar context words, and the final question into one prompt, then sends it to `qwen2.5:3b` in Ollama (`/api/chat`, `temperature=0.3`).
4. **Read the AI's reply**:
   The model responds with two tags: `<answer>Yes</answer>` and `<confidence>10</confidence>` (`629` input tokens, `16` output tokens).
   KROMA extracts those two values and records: prediction = `1` (Yes, match) and confidence = `10.0` out of `10`.

## Step 5: Confidence Check and Graph Refinement

Next, KROMA compares the AI's confidence score against the threshold (`8.5`):

- **High confidence (`>= 8.5`)**: The answer is trusted and marked `accepted` (for `Yes`) or `rejected` (for `No`). For example, `cardiac_muscle <-> myocardium` scored `10.0 >= 8.5`, so it was `accepted`.
- **Low confidence (`< 8.5`)**: The answer is marked `uncertain` and saved for **human expert review** instead of changing the map. In this run, `hepatic_duct <-> renal_medulla` (confidence `5.0`) and `cardiac_muscle <-> skeletal_muscle` (confidence `8.0`) were below `8.5` and went into the expert review CSV.
- **Refinement (updating the map as pairs are solved)**:
  - **Online refinement (`online_refine`)** runs right after each trusted answer: `Yes` answers merge the two concept groups (`merged`), while `No` answers keep them separate (`preserved_split`). Uncertain pairs are skipped (`skipped_uncertain`).
  - **Offline refinement (`offline_refine`)** runs every `5` pairs (`idx=5`, `idx=10`) to tidy up the growing map and refresh node ranks.

## Step 6: Saving Outputs and Showing Results in the GUI

In `MatchingRun.finish()`, KROMA runs one final `offline_refine`, calculates **Precision**, **Recall**, and **F1**, and writes four output files inside `5_Build/` (plus a checkpoint in `4_TemporalCache/checkpoints/`):

- `5_Build/predictions/results/demo_small/<run_id>.jsonl` (one JSON line per pair)
- `5_Build/metrics/results/demo_small/<run_id>.metrics.json` (overall scores, token counts, timings)
- `5_Build/results/results/demo_small/<run_id>.summary.json` (metrics plus all `pair_results`)
- `5_Build/reviews/results/demo_small/expert_queries_<run_id>.csv` (uncertain pairs for human review)

The background thread marks the job `completed`, and the GUI updates the page with the final scores, clickable pair details, and buttons to export CSV or open the output folder.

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
