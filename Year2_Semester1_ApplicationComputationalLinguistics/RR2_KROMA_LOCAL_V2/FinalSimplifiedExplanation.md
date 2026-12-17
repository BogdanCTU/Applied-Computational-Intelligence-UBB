# Final Simplified Explanation: Understanding Local KROMA Step by Step

Local KROMA helps a computer answer a simple question: **Do two medical terms from two different word books mean the same thing?** For example, does `"cardiac muscle"` in Book A mean the same thing as `"myocardium"` in Book B? Everything runs offline on your own computer using number maps for words and a small local AI chatbot.

---

## Part 1: Core Concepts Explained Simply (Before We Start)

### 1. Ontology (A Structured Word Book)
An **ontology** is like a dictionary mixed with a family tree. Each word has:
- **Labels**: readable names (`"cardiac muscle"`)
- **Synonyms**: other names that mean the same thing (`"heart muscle"`, `"myocardium"`)
- **Parents**: a broader category (`"muscle_tissue"`)
- **Children**: a smaller or more specific part (`"myocyte"`)

### 2. Concept Graph (Dots and Arrows)
A **concept graph** draws those words as dots (**nodes**) and parent-to-child links as arrows (**edges**):

```text
  [cardiac_muscle]  --(parent -> child)-->  [myocyte]
  [renal_cortex]    --(parent -> child)-->  [nephron]
  [trachea]         --(parent -> child)-->  [bronchus]
```

Each node also gets a **rank** (depth): top words with no parents inside the book get `rank = 0`, and their children get `rank = 1`.

### 3. Embedding / Vector (GPS Coordinates for Words)
Computers cannot "feel" what `"cardiac muscle"` means. So KROMA turns every word into a list of numbers called a **vector** (or **embedding**). Think of it like GPS coordinates on a giant meaning map: words with similar meanings live near each other.

### 4. SciBERT + Node2Vec (Two Kinds of Coordinates Joined Together)
KROMA creates **two** number lists for every word and glues them side by side:

```text
  Word label ("cardiac muscle") ---> [ SciBERT ]  ---> 768 numbers (word meaning)
  Position in the graph         ---> [ Node2Vec ] ---> 128 numbers (map neighborhood)
                                                       --------------------------------
  Joined together into one combined vector ----------> 896 numbers total!
```

- **SciBERT (`768` numbers)**: A local language model trained on science text. It reads the label `"cardiac muscle"` and turns its meaning into `768` numbers.
- **Node2Vec (`128` numbers)**: Walks randomly along the arrows in the concept graph (like walking down streets in a neighborhood) and turns each word's position into `128` numbers.

### 5. Cosine Similarity (A Ruler for Vectors)
**Cosine similarity** compares two number lists and gives a single score from `-1` (opposite) to `1` (pointing in the exact same direction). Near `1.0` means very similar; lower numbers mean less similar.

### 6. Vector Store & RAG (A Background Clue Search Box)
A **Vector Store** is a fast search box holding word vectors. Before asking the AI a question, KROMA searches this box for the `3` most similar background words to give the AI extra context. Looking up helpful clues before answering is called **RAG** (Retrieval-Augmented Generation).

### 7. Local LLM in Ollama
An **LLM** (Large Language Model) is the AI chatbot (`qwen2.5:3b`) running locally through **Ollama**. Because it runs on your laptop, no data leaves your machine.

### 8. Refinement (Buckets, Contradictions, and Shrinking the Map)
Imagine giving every word its own labeled **bucket** (called an **equivalence class**).
- If the AI is sure two words match (`Yes`), KROMA puts connected words into a **shared bucket** (`merged`).
- If the AI says `No` for two words that are already in **different** buckets, they simply stay apart (`preserved_split`).
- If the AI says `No` for two words that ended up in the **same** bucket, that is a contradiction! KROMA splits the mismatching nodes and flags the pair for a human expert.
- Periodically, KROMA shrinks repeated patterns in the graph (**bisimilarity compression**) so large maps stay fast.

### 9. Precision, Recall, and F1 (The Final Report Card)
- **Precision**: Out of all pairs the AI called `Yes`, how many were actually `Yes`?
- **Recall**: Out of all true `Yes` pairs in the test, how many did the AI catch?
- **F1**: A balanced combined score of Precision and Recall (from `0.0` to `1.0`).

---

## Part 2: Big Picture Pipeline Diagram

```text
  [Browser GUI] -- Click "Execute Matching" (POST /api/runs) --> [Local Python Server]
                                                                        |
                                                       starts background thread
                                                                        v
  +-----------------------------------------------------------------------------------+
  | 1. Prepare: Load files, verify qwen2.5:3b (<= 4B), shuffle 12 test pairs (seed=42)|
  | 2. Map & Numbers: Build 31-node graph -> SciBERT (768) + Node2Vec (128) = 896-d   |
  | 3. Search Box: Put 13 non-test words into VectorStore (hide test words)           |
  +-----------------------------------------------------------------------------------+
                                        |
                         loop through all 12 test pairs
                                        v
  +-----------------------------------------------------------------------------------+
  | 4. Gather Clues: Cosine similarity + 5 examples + dictionary + 3 VectorStore hits |
  | 5. Ask Ollama: Send prompt to qwen2.5:3b -> get <answer> and <confidence>         |
  | 6. Gate & Refine: conf >= 8.5? -> update buckets; conf < 8.5? -> human review CSV |
  +-----------------------------------------------------------------------------------+
                                        |
                                        v
  [Finish: Final map shrink + calculate Precision/Recall/F1 + save 4 files in 5_Build/]
                                        |
                                        v
  [Browser GUI polls GET /api/runs/<job_id> -> displays live progress, table & scores]
```

---

## Part 3: Step-by-Step Demo Run with Real Visual Data

All numbers below come directly from an actual offline run on `demo_small`:
- **Run ID**: `20261217T182956Z_demo_small_qwen2.5-3b_6035dc1da3`
- **Command**: `kroma run --dataset demo_small --model qwen2.5:3b --size full --offline --no-resume`

### Step 1: Clicking "Execute Matching" in the GUI
When you click **Execute Matching** in the browser (`1_SourceCode/gui/static/app.js`), the web page sends your chosen settings to the local server (`1_SourceCode/gui/server.py`) and polls every `750 ms` for updates:

```text
  Browser (app.js)                      Local Server (server.py)
  ----------------                      ------------------------
  POST /api/runs  ------------------>   GuiRunManager.start_run()
  {"model": "qwen2.5:3b",                 |-- starts MatchingRun.execute() in thread
   "dataset": "demo_small",               |-- returns {"status": "running", ...}
   "confidence_threshold": 8.5, ...}
  GET /api/runs/<job_id> (every 750ms) -> reads progress, phase, and scored rows
```

### Step 2: Opening the Files and Checking the AI
Inside `MatchingRun.prepare()`, KROMA fixes `random.seed(42)` (so the pair order is repeatable), checks Ollama `/api/show`, and reads four data files:

- **Model check**: `qwen2.5:3b` has `3,085,938,688` parameters (`3.09B`), which passes the strict `<= 4B` limit.
- **Test pairs (`2_Database/datasets/demo_small/eval.csv`)**: `12` pairs (`6` true matches, `6` non-matches). Sample rows:
  ```text
  cardiac_muscle  <->  myocardium       (true relation = 1)
  cardiac_muscle  <->  skeletal_muscle  (true relation = 0)
  ```
- **Practice examples (`2_Database/datasets/demo_small/demo_pool.csv`)**: `10` separate pairs used only as examples in prompts (for instance, `alveolus <-> lung_alveolus = 1`, `trachea <-> renal_medulla = 0`).
- **Source & Target Glossaries (`demo_src_dict.jsonl` = `15` words, `demo_tgt_dict.jsonl` = `16` words)**:
  - `cardiac_muscle`: label `"cardiac muscle"`, synonyms `["heart muscle", "myocardium"]`, parent `"muscle_tissue"`, child `"myocyte"`.
  - `myocardium`: label `"myocardium"`, synonym `["heart muscle tissue"]`, parent `"muscular_layer"`, child `"cardiomyocyte"`.
  - `skeletal_muscle`: label `"skeletal muscle"`, synonym `["striated voluntary muscle"]`, parent `"muscular_layer"`, children `[]`.

### Step 3: Drawing the Concept Graph
KROMA merges the `15` source words and `16` target words into one `31`-node map (`compressed_graph`) and draws a `parent -> child` arrow wherever both words exist inside the same dictionary:

```text
  Rank 0 (Roots, 28 words):   [cardiac_muscle]    [renal_cortex]    [trachea]    [myocardium] ...
                                     |                   |              |
                                     v                   v              v
  Rank 1 (Children, 3 words):   [myocyte]           [nephron]      [bronchus]
```

Every one of the `31` nodes starts in its own solo bucket (`equiv_classes`): `cardiac_muscle -> cardiac_muscle`, `myocyte -> myocyte`, `myocardium -> myocardium`, and so on.

### Step 4: Turning Concepts into Vectors and Filling the Vector Store
Next, KROMA creates `896`-number coordinates for all `15` source words (saved as `(15, 896)`) and all `16` target words (saved as `(16, 896)`). Here are the real first `5` numbers of each part from the cache files in `4_TemporalCache/embeddings/`:

```text
  cardiac_muscle (source):
    SciBERT  [0..4]: [ 0.5610,  0.2749, -0.7240,  0.3106,  0.0802, ... (768 total)]
    Node2Vec [0..4]: [ 0.0004,  0.0009,  0.0070, -0.0052, -0.0016, ... (128 total)]

  myocardium (target):
    SciBERT  [0..4]: [ 0.3421,  0.9259,  0.2332, -0.0024, -0.0113, ... (768 total)]
    Node2Vec [0..4]: [ 0.0000,  0.0003, -0.0077,  0.0078, -0.0016, ... (128 total)]
```

Then KROMA fills two `VectorStore` search boxes, **hiding all words that appear in the `12` test pairs** so the search box cannot leak the test answers:

```text
  15 Source Words ---> 7 test words hidden |  8 background words in src_store
                       (cardiac_muscle...) |  (alveolus, bronchus, cornea, myocyte, ...)

  16 Target Words ---> 11 test words hidden|  5 background words in tgt_store
                       (myocardium...)     |  (bone_forming_cell, eye_cornea, windpipe, ...)
```

### Step 5: Gathering Clues for One Pair (`cardiac_muscle` vs `myocardium`)
Now KROMA scores the `12` pairs one by one. On Pair #10 (`cardiac_muscle` vs `myocardium`, true answer = `1`), it builds a clue sheet before calling Ollama:

```text
  1. Cosine similarity (SciBERT 768-d):  0.864405
  2. 5 solved examples (demo_pool.csv):  e.g. "cornea" <-> "corneal layer" -> related
  3. Dictionary clues:                   synonyms ("heart muscle", "myocardium"), child ("myocyte")
  4. Top-3 VectorStore neighbors:
       source side: myocyte (0.8784), pancreas (0.8542), cornea (0.8490)
       target side: trachea (0.9107), osteoblast (0.8881), pancreas (0.8793)
             |
             v
  All clues packed into one prompt (629 input tokens) ---> sent to Ollama
```

### Step 6: Asking Local Ollama and Reading the Answer
Ollama (`qwen2.5:3b`, `temperature=0.3`) reads the prompt and replies with `<answer>` and `<confidence>` tags. Look at two contrasting pairs from our run:

- **Pair #10 (`cardiac_muscle` vs `myocardium`)**:
  - Ollama reply: `<answer>Yes</answer>` / `<confidence>10</confidence>` (`629` in + `16` out tokens)
  - Parsed result: `pred_relation = 1`, `confidence = 10.0`
- **Pair #8 (`cardiac_muscle` vs `skeletal_muscle`)**:
  - Cosine similarity was actually higher (`0.927275`) because both contain the word `"muscle"`.
  - Ollama reply: `<answer>No</answer>` / `<confidence>8</confidence>` plus a short explanation saying cardiac muscle is in the heart while skeletal muscle attaches to bones (`621` in + `92` out tokens).
  - Parsed result: `pred_relation = 0`, `confidence = 8.0`

### Step 7: The Confidence Gate (`>= 8.5`) and Bucket Refinement
Every answer passes through a strict confidence gate (`threshold = 8.5`):

```text
  LLM Confidence Score
     |
     +--> >= 8.5 (Trusted!) ----> online_refine updates buckets:
     |                             - Yes -> merge connected groups ("merged")
     |                             - No  -> keep groups apart ("preserved_split")
     |
     +--> < 8.5 (Not sure!) ----> skip refinement ("skipped_uncertain")
                                   save pair to Human Expert Review CSV
```

What happened to our two tracked pairs:
- **Pair #8 (`confidence = 8.0 < 8.5`)**: Marked `uncertain`, skipped by refinement (`skipped_uncertain`), and saved in `5_Build/reviews/results/demo_small/expert_queries_20261217T182956Z_demo_small_qwen2.5-3b_6035dc1da3.csv` (alongside Pair #4 `hepatic_duct <-> renal_medulla`, `confidence = 5.0`).
- **Pair #10 (`confidence = 10.0 >= 8.5`)**: Marked `accepted`. `online_refine` saw that `cardiac_muscle` and `myocardium` were both rank `0`, so it moved `cardiac_muscle`'s child `myocyte` into `myocardium`'s bucket:

```text
  BEFORE Pair #10:  [myocyte -> myocyte]        (own solo bucket)
  AFTER  Pair #10:  [myocyte -> myocardium]     (shares bucket with myocardium)
```

Every `5` pairs (`idx=5`, `idx=10`) and at the end (`finish()`), `offline_refine` compresses the graph (`6` parent nodes, `10` edges at the end) and refreshes node ranks.

### Step 8: Final Report Card and Saved Files
After all `12` pairs finish (`57.425 s`, `12` LLM calls, `7,898` total tokens), KROMA scores the run:

```text
                     Actual Match (1)    Actual Non-Match (0)
  Predicted Yes (1)  TP = 4              FP = 0
  Predicted No  (0)  FN = 2              TN = 6

  Precision = TP / (TP + FP) = 4 / (4 + 0) = 1.0000 (100%)
  Recall    = TP / (TP + FN) = 4 / (4 + 2) = 0.6667 (66.7%)
  F1 Score  = 2 * P * R / (P + R)          = 0.8000 (80.0%)
```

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

**Four files saved under `5_Build/`:**
- Predictions (12 JSON lines): `5_Build/predictions/results/demo_small/20261217T182956Z_demo_small_qwen2.5-3b_6035dc1da3.jsonl`
- Metrics JSON: `5_Build/metrics/results/demo_small/20261217T182956Z_demo_small_qwen2.5-3b_6035dc1da3.metrics.json`
- Full Summary JSON: `5_Build/results/results/demo_small/20261217T182956Z_demo_small_qwen2.5-3b_6035dc1da3.summary.json`
- Expert Review CSV (2 uncertain pairs): `5_Build/reviews/results/demo_small/expert_queries_20261217T182956Z_demo_small_qwen2.5-3b_6035dc1da3.csv`
