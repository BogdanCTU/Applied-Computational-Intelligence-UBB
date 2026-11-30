# Local LLM Ontology Matching ($\le 4\text{B}$ Ollama)

A compact, self-contained, cross-platform (**macOS, Linux, and Windows 11**) **Python 3.13** retrieval-augmented and refinement-based ontology matching implementation running strictly on local Ollama language models ($\le 4\text{ billion parameters}$).

---

## Key Features

- **Clean Local Architecture ([`1_Source/`](1_Source/)):** Self-contained pipeline, pure-PyTorch `Node2Vec` (`128-d`), `SciBERT` / `nomic-embed-text` dense embeddings, 2-hop structural retrieval, confidence-gated Ollama inference, and online/offline taxonomic refinement.
- **Cross-Platform Execution (macOS, Linux & Windows 11):** Dedicated [`setup.sh`](1_Source/scripts/setup.sh) / [`setup.ps1`](1_Source/scripts/setup.ps1) installers (`uv` with automatic `venv` + `pip` fallback), cross-platform process RSS tracking (POSIX `resource` and Win32 `GetProcessMemoryInfo`), and clean file-handle/UTF-8 lifecycle management.
- **Strict $\le 4\text{B}$ Parameter Verification:** Queries Ollama `/api/show` before execution (`metadata.py`) and blocks models exceeding `4,000,000,000` parameters across both CLI and GUI.
- **Leakage-Free Protocol:** Zero-shot default inference with strict split disjointness (`DataLeakageError`), held-out calibration threshold selection, and full-reference recall denominators.
- **Minimal Live Web GUI:** Zero-dependency `ThreadingHTTPServer` interface ([`launch_gui.sh`](1_Source/scripts/launch_gui.sh) / [`launch_gui.ps1`](1_Source/scripts/launch_gui.ps1)) for interactive demos, cross-platform output-folder opening, and CSV export.

---

## Project Structure

```text
.
├── README.md                    # Project overview and Quick Start
├── REPRODUCTION.md              # Step-by-step local reproduction instructions
├── pyproject.toml               # Python 3.13 project configuration and test setup
├── requirements.txt             # Pinned Python 3.13 dependencies
├── 1_Source/                    # Core engine, adapters, agents, CLI, GUI, configs & tests
├── 2_Dataset/                   # Normalized OAEI + mini datasets and JSONL dictionaries
├── 3_Temporal/                  # Precomputed SciBERT & Nomic embedding caches
├── 4_Build/                     # Verified metrics, predictions & CSV analysis tables
└── 5_Documentation/             # Complete technical and ACL reference documentation
```

---

## Quick Start

**macOS / Linux (`bash`):**

```bash
# 1. Setup environment and Ollama model
./1_Source/scripts/setup.sh
source .venv/bin/activate
ollama serve &
ollama pull qwen2.5:3b

# 2. Run automated tests
.venv/bin/pytest 1_Source/tests/ -v

# 3. Launch the live demonstration GUI (http://127.0.0.1:8765/)
./1_Source/scripts/launch_gui.sh
```

**Windows 11 (`PowerShell`):**

```powershell
# 1. Setup environment and Ollama model (Ollama desktop runs as a local background service)
.\1_Source\scripts\setup.ps1
.\.venv\Scripts\Activate.ps1
ollama pull qwen2.5:3b

# 2. Run automated tests
.\.venv\Scripts\python.exe -m pytest 1_Source/tests/ -v

# 3. Launch the live demonstration GUI (http://127.0.0.1:8765/)
.\1_Source\scripts\launch_gui.ps1
```

All `38` automated tests (offline unit, protocol-integrity, GUI, cross-platform memory, and live Ollama integration checks) are verified across macOS, Linux, and Windows 11. See **[REPRODUCTION.md](REPRODUCTION.md)** for full CLI/benchmark reproduction steps and **[5_Documentation/DOCUMENTATION.md](5_Documentation/DOCUMENTATION.md)** for complete architectural, ACL, and scientific documentation.

---

## Local Benchmark Summary (`qwen2.5:3b`, `200` Blind Test Pairs / Track)

| Track | Domain | CandRec@25 | P / R / Calibrated F1 | Raw F1 | AP |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `mouse_human` | Anatomy | `0.340` | `0.833 / 0.125 / 0.217` | `0.217` | `0.427` |
| `ncit_doid` | Neoplasms | `0.060` | `0.000 / 0.000 / 0.000` | `0.095` | `0.270` |
| `envo_sweet` | Biodiversity | `0.160` | `0.000 / 0.000 / 0.000` | `0.049` | `0.332` |
| `mi_matonto` | Materials Science | `0.260` | `1.000 / 0.175 / 0.298` | `0.320` | `0.448` |
| `yago_wikidata` | CommonKG | `0.700` | **`0.903 / 0.700 / 0.789`** | `0.789` | `0.757` |
| `nell_dbpedia` | CommonKG | `0.780` | **`1.000 / 0.475 / 0.644`** | `0.644` | `0.758` |
| **Macro Avg (`6` Tracks)** | — | `0.383` | `0.623 / 0.246 / 0.325` | `0.352` | `0.499` |
| **Micro Avg (`6` Tracks)** | — | — | **`0.937`** / `0.246` / **`0.389`** | — | — |

---

## Scientific Attribution

This clean-room Python 3.13 local reimplementation follows the ontology-matching methodology of **KROMA** (*Lam Nguyen, Erika Barcelos, Roger French, & Yinghui Wu, ISWC 2025, LNCS Springer, DOI: `10.1007/978-3-032-09527-5_34`, `arXiv:2507.14032`, upstream `CC BY 4.0` repository: `https://github.com/lamng3/kroma`*). Upstream code files are omitted from this repository; all local code resides in [`1_Source/`](1_Source/).
