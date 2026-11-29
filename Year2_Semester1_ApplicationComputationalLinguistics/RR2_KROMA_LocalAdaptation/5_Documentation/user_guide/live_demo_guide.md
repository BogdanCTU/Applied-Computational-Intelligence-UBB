# Live Demonstration Guide — KROMA Local Adaptation GUI

This guide explains how to start and run a live academic demonstration of the local KROMA ontology matching system (`<= 4B` Ollama models, Python 3.13) using the minimalist web interface.

---

## 1. Prerequisites

1. **Python 3.13 virtual environment** installed at `.venv/` (verified via `.venv/bin/python --version`).
2. **Ollama running locally** at `http://localhost:11434`:
   ```bash
   ollama serve
   ```
3. **Eligible local LLM pulled** (`<= 4,000,000,000` parameters):
   ```bash
   ollama pull qwen2.5:3b
   ```
   *(Optional: `ollama pull deepseek-r1:1.5b`. Larger models such as `qwen3.5:4b` at `4.54B` or `gemma4:12b` at `12.38B` are intentionally blocked by the parameter guard.)*

---

## 2. Launching the GUI

From the repository root, run:

```bash
./scripts/launch_gui.sh
```

Or equivalently:

```bash
.venv/bin/python -m 1_Source.gui
```

The server listens on `http://127.0.0.1:8765/` and automatically opens the interface in your default browser. Use `--no-browser` or `--port <N>` if needed.

---

## 3. Recommended Live Demonstration Sequence (~35–60 Seconds)

### Step 1 — Verify Ollama Status and Strict 4B Guard (Panel A)
1. Confirm **Ollama Status** shows `Connected (http://localhost:11434)`.
2. Select **`qwen3.5:4b` (or any `>4B` model if installed)** in the **Local LLM** dropdown to demonstrate that the interface displays its verified `/api/show` parameter count (`4.54B`), disables `Run Matching`, and displays the rejection banner.
3. Switch the **Local LLM** selector back to **`qwen2.5:3b` (`3,085,938,688` / `3.1B`, eligible `<= 4B`)**.

### Step 2 — Select Benchmark Dataset (Panel B)
- **Fast live demo (`~30–40 s`):** Select **`deterministic_bio_mini` (`30 pairs`)** (21 biomedical source classes vs 21 target classes, `10` positives / `20` negatives).
- **Real OAEI Knowledge-Graph demo (`~2.5–3 min`, optional):** Select **`yago_wikidata` (`250 pairs`)** (`50` held-out calibration pairs, `200` blind test pairs).

### Step 3 — Configure Essential Options (Panel C)
- Keep **Knowledge Retrieval** checked (`enabled`).
- Keep **Ontology Refinement** checked (`enabled`).
- Leave **Confidence Threshold** at its sensible default (`8.0` for `deterministic_bio_mini`, or `8.5` fallback + `held_out_calibration_split` for OAEI datasets).

### Step 4 — Execute Non-Blocking Pipeline (Panel D)
1. Click **`Run Matching`**.
2. Observe the live progress indicator updating without freezing the browser (`initializing_models` -> `loading_dataset` -> `generating_embeddings` -> `calibrating` (OAEI) -> `matching (i/N)` -> `completed`).
3. Note: Live demo runs save strictly into isolated directories (`4_Build/gui_demo/` and `3_Temporal/gui_demo/`) and never modify historical or Phase 10/11 benchmark outputs.

### Step 5 — Inspect & Export Results (Panel E)
1. Inspect **Matched Pairs (Accepted)**, **Precision / Recall / F1**, **Average Precision**, **Candidate Recall@K**, and **Execution Time**.
2. Review the table of evaluated entity pairs (`Source`, `Target`, `Decision`, `Confidence`, `Status`, `Reason`).
3. Click **`Export CSV`** to download the generated alignment predictions as a `.csv` file, or **`Open Output Folder`** to inspect `4_Build/gui_demo/predictions/`.

---

## 4. Troubleshooting During Live Presentation

| Symptom | Cause | Resolution |
| :--- | :--- | :--- |
| `Unavailable (http://localhost:11434)` | Ollama daemon not running | Run `ollama serve` in a terminal, then click **Refresh** in Panel A |
| `Run Matching` disabled & red/bordered warning | Selected model exceeds 4B parameters or is embedding-only | Select `qwen2.5:3b` (3.09B) or `deepseek-r1:1.5b` (1.78B) |
| Slow first run (`~10–25 s` startup) | HuggingFace SciBERT weights loading into memory | Wait for `generating_embeddings` to finish; SciBERT vectors are cached in `3_Temporal/cache/embeddings/` |
| Port `8765` already in use | Previous GUI instance still open | Run `./scripts/launch_gui.sh --port 8766` |
