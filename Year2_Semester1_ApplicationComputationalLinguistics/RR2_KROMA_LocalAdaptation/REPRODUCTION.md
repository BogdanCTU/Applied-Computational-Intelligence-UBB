# Reproduction Guide

Follow these steps after downloading the repository to set up the Python 3.13 environment, verify local Ollama models ($\le 4\text{B}$ parameters), execute benchmarks cleanly, and inspect saved results.

---

## 1. Prerequisites

- **OS / Hardware:** macOS ARM64 (Apple Silicon), Linux x86_64/ARM64, or Windows 11 x86_64/ARM64 (`>= 8 GB` RAM recommended for `qwen2.5:3b` + `SciBERT`).
- **Python:** Python **3.13** and [`uv`](https://docs.astral.sh/uv/getting-started/installation/) (or standard `venv` + `pip`).
- **Local LLM Server:** [Ollama](https://ollama.com/) running locally on `http://127.0.0.1:11434`.

---

## 2. Environment Setup

Run the bundled setup script (or create a Python 3.13 virtual environment manually). Both scripts prefer `uv` when available and fall back automatically to Python 3.13 `venv` + `pip` (`setup.sh` also supports Windows Git Bash):

**macOS / Linux / Windows Git Bash (`bash`):**

```bash
./1_Source/scripts/setup.sh
source .venv/bin/activate   # or `source .venv/Scripts/activate` in Windows Git Bash
```

**Windows 11 (`PowerShell`):**

```powershell
.\1_Source\scripts\setup.ps1
.\.venv\Scripts\Activate.ps1
```

Manual equivalent without `uv`:

```bash
# macOS / Linux
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

```powershell
# Windows 11 (PowerShell)
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

---

## 3. Start Ollama and Pull Local Models

Every inference model is automatically verified against Ollama `/api/show` to contain **at most `4,000,000,000` parameters**. Models above `4B` parameters are rejected prior to execution. On Windows 11, the Ollama desktop app runs automatically as a background service on `http://127.0.0.1:11434` (so `ollama serve &` is only needed on macOS/Linux CLI).

```bash
ollama serve &                          # macOS / Linux CLI if daemon is not already running
ollama pull qwen2.5:3b                  # Primary verified model (~3.1B params, Q4_K_M)
ollama pull deepseek-r1:1.5b            # Optional reasoning variant (~1.8B params)
ollama pull nomic-embed-text:latest     # Optional local text embedding variant
```

Verify Ollama connectivity and model eligibility:

```bash
# macOS / Linux
.venv/bin/python -m 1_Source.application.cli check-ollama
.venv/bin/python -m 1_Source.application.cli list-models
```

```powershell
# Windows 11 (PowerShell)
.\.venv\Scripts\python.exe -m 1_Source.application.cli check-ollama
.\.venv\Scripts\python.exe -m 1_Source.application.cli list-models
```

---

## 4. Verify the Installation (`38` Automated Tests)

```bash
# macOS / Linux
.venv/bin/pytest 1_Source/tests/ -v
```

```powershell
# Windows 11 (PowerShell)
.\.venv\Scripts\python.exe -m pytest 1_Source/tests/ -v
```

- All unit, adapter, dataset converter, leakage-isolation, cross-platform memory (`test_cross_platform_peak_memory_mb` covering POSIX `resource` and Win32 `GetProcessMemoryInfo`), and GUI tests pass offline.
- The `test_ollama_integration.py` checks verify live chat (`qwen2.5:3b`), `nomic-embed-text:latest`, and `>4B` rejection (selecting `qwen3.5:4b` if present or any installed `>4B` local Ollama model dynamically) when Ollama is running locally.

---

## 5. Reproduce Experiments via CLI

All datasets and ground-text dictionaries are pre-normalized under `2_Dataset/`, and embedding caches under `3_Temporal/cache/embeddings/` avoid cold-start encoding latency. *(On Windows PowerShell without activating `.venv`, substitute `.\.venv\Scripts\python.exe` for `.venv/bin/python`, or activate `.venv` first and use `python`.)*

### Option A — Fast Validation Suite (`deterministic_bio_mini`, `30` pairs, `~1–8 min`)

```bash
# macOS / Linux — Single baseline run (~40–50 s)
.venv/bin/python -m 1_Source.application.cli run \
  --config 1_Source/experiments/configs/deterministic_bio_mini/01_mode_B_local_kroma_v2_qwen25_3b.yaml

# Full mini ablation & model comparison suite (8 configs)
.venv/bin/python -m 1_Source.application.cli run-ablations \
  --configs-dir 1_Source/experiments/configs/deterministic_bio_mini
```

```powershell
# Windows 11 (PowerShell) — Single baseline run
.\.venv\Scripts\python.exe -m 1_Source.application.cli run `
  --config 1_Source/experiments/configs/deterministic_bio_mini/01_mode_B_local_kroma_v2_qwen25_3b.yaml
```

### Option B — Individual OAEI Benchmark Tracks (`250` pairs/track: `50` cal / `200` blind test)

```bash
# Example: CommonKG YAGO–Wikidata baseline (~3.5 min)
.venv/bin/python -m 1_Source.application.cli run \
  --config 1_Source/experiments/configs/oaei_benchmarks/batch1_baseline/05_yago_wikidata_B_qwen25_3b.yaml

# Run all 6 baseline OAEI tracks
.venv/bin/python -m 1_Source.application.cli run-ablations \
  --configs-dir 1_Source/experiments/configs/oaei_benchmarks/batch1_baseline

# Optional: ablations (C: no retrieval, D: no refinement, E: neither) & variants (F/G/deepseek)
.venv/bin/python -m 1_Source.application.cli run-ablations \
  --configs-dir 1_Source/experiments/configs/oaei_benchmarks/batch2_ablations
.venv/bin/python -m 1_Source.application.cli run-ablations \
  --configs-dir 1_Source/experiments/configs/oaei_benchmarks/batch3_variants
```

*(Note: Use `--temporal-root` and `--build-root` if you want to direct fresh runs into a separate folder without adding files alongside the reference artifacts in `4_Build/`.)*

---

## 6. Reproduce Live Matching via the Web GUI

```bash
# macOS / Linux (or Git Bash on Windows)
./1_Source/scripts/launch_gui.sh
```

```powershell
# Windows 11 (PowerShell)
.\1_Source\scripts\launch_gui.ps1
```

1. Open `http://127.0.0.1:8765/`.
2. Select **`deterministic_bio_mini`** and **`qwen2.5:3b`** for a fast live walkthrough (`~40–50 s`).
3. Toggle **Retrieval** and **Refinement**, pick prompt variant **`concise_structured`** or **`standard`**, and click **Run Matching**.
4. Export pair-level predictions and confidences using **Export CSV**, or inspect the generated artifacts with **Open Output Folder** (opens Finder on macOS via `open`, File Explorer on Windows via `os.startfile`, or the file manager on Linux via `xdg-open`).

---

## 7. Verify Reference Results Without Rerunning LLM Inference

Pre-computed metrics, predictions, split manifests, and cross-track CSV summaries reside under `4_Build/`:

- [`4_Build/analysis/per_track_comparison.csv`](4_Build/analysis/per_track_comparison.csv) — Per-track precision, recall, F1, bootstrap 95% CIs, Raw F1, AP, latency, and token totals.
- [`4_Build/analysis/aggregate_summary.csv`](4_Build/analysis/aggregate_summary.csv) — Macro and micro summaries across all 6 OAEI tracks.
- Independent verification script ([`1_Source/evaluation/independent_verifier.py`](1_Source/evaluation/independent_verifier.py)) — Run directly to recompute metrics and check zero-leakage split disjointness across all saved JSONL prediction files:

```bash
# macOS / Linux
.venv/bin/python -c 'from importlib import import_module; v = import_module("1_Source.evaluation.independent_verifier"); print("OAEI:", len([r for r in v.verify_directory("4_Build/oaei_benchmarks/metrics") if r["verified"]]), "/ 20"); print("Mini:", len([r for r in v.verify_directory("4_Build/mini_benchmark/metrics") if r["verified"]]), "/ 8")'
```

```powershell
# Windows 11 (PowerShell)
.\.venv\Scripts\python.exe -c "from importlib import import_module; v = import_module('1_Source.evaluation.independent_verifier'); print('OAEI:', len([r for r in v.verify_directory('4_Build/oaei_benchmarks/metrics') if r['verified']])); print('Mini:', len([r for r in v.verify_directory('4_Build/mini_benchmark/metrics') if r['verified']]))"
```

### Expected Headline Metrics (`qwen2.5:3b`, `seed=42`, `temperature=0.0`, `top_k=25`)

| Track | Held-Out $\tau^*$ | CandRec@25 | Precision | Recall | Calibrated F1 (`95% CI`) | Raw F1 | AP |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `mouse_human` | `8.0` | `0.340` | `0.833` | `0.125` | `0.217` (`[0.050, 0.368]`) | `0.217` | `0.427` |
| `ncit_doid` | `9.5` | `0.060` | `0.000` | `0.000` | `0.000` (`[0.000, 0.000]`) | `0.095` | `0.270` |
| `envo_sweet` | `9.5` | `0.160` | `0.000` | `0.000` | `0.000` (`[0.000, 0.000]`) | `0.049` | `0.332` |
| `mi_matonto` | `9.5` | `0.260` | `1.000` | `0.175` | `0.298` (`[0.130, 0.455]`) | `0.320` | `0.448` |
| `yago_wikidata` | `8.0` | `0.700` | `0.903` | `0.700` | **`0.789`** (`[0.667, 0.886]`) | `0.789` | `0.757` |
| `nell_dbpedia` | `8.0` | `0.780` | `1.000` | `0.475` | **`0.644`** (`[0.473, 0.772]`) | `0.644` | `0.758` |
| **Macro Avg (`6` Tracks)** | — | `0.383` | `0.623` | `0.246` | **`0.325`** | `0.352` | `0.499` |
| **Micro Avg (`6` Tracks)** | — | — | **`0.937`** | `0.246` | **`0.389`** | — | — |

Exact execution counts and timings will vary slightly by local hardware, whereas split assignments (`seed=42`) and evaluation metrics remain deterministic at `temperature=0.0`.

*(For scientific attribution and architectural differences vs. original KROMA ISWC 2025, see [`5_Documentation/DOCUMENTATION.md`](5_Documentation/DOCUMENTATION.md).)*
