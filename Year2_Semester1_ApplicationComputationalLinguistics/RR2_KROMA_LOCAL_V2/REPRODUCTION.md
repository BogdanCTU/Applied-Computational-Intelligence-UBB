# Reproducing KROMA Local

## 1. Overview and Requirements

Run all commands below from the `RR2_KROMA_LOCAL_V2` project root directory.

You will need:
- **Python 3.13** (`>=3.13,<3.14`)
- **Ollama** installed and running locally
- Enough disk space for PyTorch/Transformers, SciBERT (~440 MB), and Ollama models (`qwen2.5:3b` is ~1.9 GB)
- Internet access during initial package installation, model pulls, and resource provisioning (after that, KROMA runs offline)

> **Note on fresh Git clones**: `4_TemporalCache/`, `5_Build/`, `kroma-main-original/`, and `envo_sweet` raw/CSV files are ignored by Git. Use [section 5](#5-provision-models-datasets-and-knowledge) to provision missing local files, and clone the original repo if you want to run the upstream compatibility test.

## 2. Install Platform Tools (Ollama and `uv`)

### 2.1 macOS

Install Ollama from the [official macOS page](https://docs.ollama.com/macos), open it, and install `uv` with Homebrew:

```bash
brew install uv
open -a Ollama
uv --version
ollama --version
```

### 2.2 Linux

Install `uv` and Ollama, then start the Ollama service (or run `ollama serve` in another terminal):

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
curl -fsSL https://ollama.com/install.sh | sh
uv --version
ollama --version
```

### 2.3 Windows 11 PowerShell

Make sure Python 3.13 is installed, install Ollama from [Ollama for Windows](https://docs.ollama.com/windows), and launch it from the Start menu (or run `ollama serve` in a separate PowerShell window):

```powershell
python --version
Get-Command ollama
ollama --version
```

## 3. Python Environment Setup

The project declares Python `>=3.13,<3.14` and `setuptools>=68,<81` in [pyproject.toml](pyproject.toml) and [requirements.txt](requirements.txt).

### 3.1 macOS and Linux (using `uv`)

```bash
uv python install 3.13
bash 1_SourceCode/scripts/setup_env.sh
source .venv/bin/activate
.venv/bin/python --version
```

If `kroma` or `kroma-gui` launchers are not on your PATH, run the modules directly:

```bash
export PYTHONPATH="$PWD/1_SourceCode"
.venv/bin/python -m kroma.cli --help
.venv/bin/python -m gui.server --help
```

### 3.2 Windows 11 with `.venv` and `pip`

If `.venv\Scripts\python.exe` already exists, you can reuse it; otherwise create one with `python -m venv .venv`. In PowerShell:

```powershell
$kromaPython = (Resolve-Path .\.venv\Scripts\python.exe).Path
$env:PYTHONPATH = (Resolve-Path .\1_SourceCode).Path
& $kromaPython -c "import sys; print(sys.executable); assert sys.version_info[:2] == (3, 13)"
& $kromaPython -m gui.server --help
```

If dependencies are missing, install them using the Node2Vec workaround in [section 3.3](#33-node2vec-and-numpy-compatibility-on-python-313). If you want `kroma.exe` and `kroma-gui.exe` inside `.venv\Scripts\`, run `& $kromaPython -m pip install --no-deps -e .` after installing dependencies. (The copies in `6_Scripts/` have hardcoded paths from an older machine and should not be used.)

### 3.3 Node2Vec and NumPy Compatibility on Python 3.13

`node2vec==0.5.0` lists `numpy>=1.24,<2` in its metadata, while Python 3.13 needs `numpy>=2.1` (for example, the tested environment uses `numpy 2.5.5`, `gensim 4.4.0`, `scipy 1.18.1`, `networkx 3.7`, and `node2vec 0.5.0`). Because of this metadata constraint, standard `pip install -r requirements.txt` may fail dependency resolution on Python 3.13.

To install cleanly, install everything except `node2vec` first, then install `node2vec` with `--no-deps`:

**macOS and Linux**

```bash
requirements_copy=$(mktemp "${TMPDIR:-/tmp}/kroma-requirements.XXXXXXXX")
grep -vi '^node2vec' requirements.txt > "$requirements_copy"
uv pip install --python .venv/bin/python -r "$requirements_copy" \
  "numpy>=2.1,<3" "gensim>=4.4,<5" "joblib>=1.4,<2" "tqdm>=4.66.1,<5"
uv pip install --python .venv/bin/python --no-deps "node2vec==0.5.0"
uv pip install --python .venv/bin/python --no-deps -e .
rm "$requirements_copy"
```

**Windows PowerShell**

```powershell
$requirementsCopy = (New-TemporaryFile).FullName
try {
    Get-Content requirements.txt | Where-Object { $_ -notmatch '^node2vec' } |
        Set-Content -Encoding ascii -LiteralPath $requirementsCopy
    & $kromaPython -m pip install -r $requirementsCopy `
        "numpy>=2.1,<3" "gensim>=4.4,<5" "joblib>=1.4,<2" "tqdm>=4.66.1,<5"
    if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }
    & $kromaPython -m pip install --no-deps "node2vec==0.5.0"
    if ($LASTEXITCODE -ne 0) { throw "Node2Vec installation failed." }
} finally {
    Remove-Item -LiteralPath $requirementsCopy
}
& $kromaPython -m gui.server --help
```

## 4. Pull and Verify Ollama Models

Start Ollama, pull the default chat model (`qwen2.5:3b`, and optionally `deepseek-r1:1.5b` or `phi4-mini:latest`), and check eligibility:

**macOS and Linux**

```bash
curl --fail --max-time 5 http://127.0.0.1:11434/api/tags
ollama pull qwen2.5:3b
ollama pull deepseek-r1:1.5b
kroma check-ollama --ollama-url http://127.0.0.1:11434
```

**Windows PowerShell**

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:11434/api/tags -TimeoutSec 5
ollama pull qwen2.5:3b
& $kromaPython -m kroma.cli check-ollama --ollama-url http://127.0.0.1:11434
```

Confirm `"ok": true` and verify your target model appears under `eligible_models`. Any model that is embedding-only, lacks a verifiable parameter count in `/api/show`, or has more than `4,000,000,000` parameters is rejected ([ollama_provider.py](1_SourceCode/kroma/model_providers/ollama_provider.py)).

## 5. Provision Models, Datasets, and Knowledge

To download SciBERT (`allenai/scibert_scivocab_uncased`), NLTK `words`, OAEI datasets, dictionaries, and snapshots into `2_Database/` and `4_TemporalCache/`:

```bash
python 1_SourceCode/scripts/provision_resources.py
```

```powershell
.\.venv\Scripts\python.exe .\1_SourceCode\scripts\provision_resources.py
```

Useful flags:
- `--tracks demo_small`: provision only the small demo dataset
- `--skip-models --tracks envo_sweet`: restore `envo_sweet` without re-downloading SciBERT/NLTK

Check `2_Database/provenance.json` and verify that `4_TemporalCache/models/scibert/` contains `config.json`, `vocab.txt`, and `pytorch_model.bin`, and that `4_TemporalCache/models/nltk_data/corpora/words/` exists.

## 6. Run the Automated Tests

The compatibility test compares local code against `kroma-main-original/src/kroma/`. If that folder is missing in a fresh clone, clone it first:

```bash
git clone https://github.com/lamng3/kroma.git kroma-main-original
.venv/bin/python -m pytest 3_Tests -q
```

```powershell
git clone https://github.com/lamng3/kroma.git kroma-main-original
.\.venv\Scripts\python.exe -m pytest 3_Tests -q
```

All **25 tests** pass (21 unit, 3 integration, 1 compatibility). Note that pipeline and Ollama tests mock the LLM and SciBERT so they run quickly without a live Ollama daemon.

## 7. Run the Demonstration

### 7.1 Isolating Fresh Runs (Optional)

`--no-resume` skips reusing checkpoint rows during scoring, but if a matching checkpoint file already exists in `4_TemporalCache/checkpoints/`, preparation will replay it and export old + new rows together. To keep independent runs clean, either delete old checkpoints or set `KROMA_ROOT` to a temporary folder:

**macOS and Linux**

```bash
experiment_root=$(mktemp -d "${TMPDIR:-/tmp}/kroma-experiment.XXXXXXXX")
cp -R 1_SourceCode 2_Database "$experiment_root/"
mkdir -p "$experiment_root/4_TemporalCache"
cp -R 4_TemporalCache/models "$experiment_root/4_TemporalCache/"
export KROMA_ROOT="$experiment_root"
```

**Windows PowerShell**

```powershell
$experimentRoot = Join-Path ([System.IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $experimentRoot | Out-Null
Copy-Item -Path .\1_SourceCode, .\2_Database -Destination $experimentRoot -Recurse
New-Item -ItemType Directory -Path (Join-Path $experimentRoot '4_TemporalCache') | Out-Null
Copy-Item .\4_TemporalCache\models (Join-Path $experimentRoot '4_TemporalCache') -Recurse
$env:KROMA_ROOT = $experimentRoot
```

### 7.2 Running `demo_small` Offline

```bash
export KROMA_OFFLINE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
kroma run --dataset demo_small --model qwen2.5:3b --ollama-url http://127.0.0.1:11434 --size full --offline --no-resume
```

```powershell
$env:KROMA_OFFLINE = '1'
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
& $kromaPython -m kroma.cli run --dataset demo_small --model qwen2.5:3b --ollama-url http://127.0.0.1:11434 --size full --offline --no-resume
```

This scores all 12 pairs (6 positive, 6 negative) and prints precision, recall, F1, and the path to the summary JSON.

## 8. Benchmarks, Ablations, and Debate Mode

### 8.1 OAEI Tracks

Run a 40-pair slice of `mouse_human` (omit `--max-pairs 40` to run all 1,000 pairs):

```text
kroma run --method_config kroma_scibert_mouse_human --llm ollama/qwen2.5-3b --size full --max-pairs 40 --offline --no-resume
```

Run all 6 OAEI tracks in sequence:

```bash
for track in mouse_human ncit_doid nell_dbpedia yago_wikidata envo_sweet mi_matonto; do
  kroma run --method_config "kroma_scibert_${track}" --llm ollama/qwen2.5-3b --size full --offline --no-resume || break
done
```

```powershell
foreach ($track in 'mouse_human','ncit_doid','nell_dbpedia','yago_wikidata','envo_sweet','mi_matonto') {
    & $kromaPython -m kroma.cli run --method_config "kroma_scibert_$track" --llm ollama/qwen2.5-3b --size full --offline --no-resume
    if ($LASTEXITCODE -ne 0) { break }
}
```

### 8.2 Ablations (No Retrieval / No Refinement)

```text
kroma run --method_config kroma_scibert_mouse_human_no_kr --llm ollama/qwen2.5-3b --size full --max-pairs 40 --offline --no-resume
kroma run --method_config kroma_scibert_mouse_human_no_refinement --llm ollama/qwen2.5-3b --size full --max-pairs 40 --offline --no-resume
```

Direct runs also accept `--no-knowledge-retrieval` and `--no-refinement`.

### 8.3 Alternative Model and Debate Mode

```text
kroma run --dataset demo_small --model deepseek-r1:1.5b --size full --offline --no-resume
kroma run --method_config kroma_scibert_demo_small_debate_2A_3R --llm ollama/debate --debate --size full --max-pairs 4 --offline --no-resume
```

## 9. Launch the Browser GUI

**macOS and Linux**

```bash
kroma-gui --host 127.0.0.1 --port 8765 --ollama-url http://127.0.0.1:11434
```

**Windows PowerShell**

```powershell
& $kromaPython -m gui.server --host 127.0.0.1 --port 8765 --ollama-url http://127.0.0.1:11434
```

Open [http://127.0.0.1:8765/](http://127.0.0.1:8765/). Select an eligible model and dataset (e.g., `demo_small` and `qwen2.5:3b`), click **Execute Matching**, watch live progress, inspect individual answers, and click **Export CSV** when done.

## 10. Output Files and Checking Metrics

| Output folder (under project root or `KROMA_ROOT`) | Contents |
|---|---|
| `4_TemporalCache/embeddings/` | Cached SciBERT + Node2Vec `.npz` arrays |
| `4_TemporalCache/checkpoints/<mode>/<task>/` | Append-only JSONL checkpoints |
| `4_TemporalCache/logs/kroma.log` | Pipeline log file |
| `5_Build/predictions/<mode>/<task>/<run-id>.jsonl` | Final predicted pairs |
| `5_Build/metrics/<mode>/<task>/<run-id>.metrics.json` | Aggregate metrics, config, and SHA-256 checksums |
| `5_Build/results/<mode>/<task>/<run-id>.summary.json` | Full summary with `pair_results` |
| `5_Build/reviews/<mode>/<subtask>/expert_queries_<run-id>.csv` | Pairs flagged for expert review |

You can double-check TP, FP, FN, TN, precision, recall, and F1 from any prediction JSONL file:

```text
python -c "import json,sys; from pathlib import Path; from collections import Counter; rows=[json.loads(line) for line in Path(sys.argv[1]).read_text(encoding='utf-8').splitlines() if line.strip()]; c=Counter((r['true_relation'],r['pred_relation']) for r in rows); tp,fp,fn,tn=(c[(1,1)],c[(0,1)],c[(1,0)],c[(0,0)]); p=tp/(tp+fp) if tp+fp else 0; r=tp/(tp+fn) if tp+fn else 0; print(len(rows),tp,fp,fn,tn,p,r,2*p*r/(p+r) if p+r else 0)" "$PREDICTIONS"
```

## 11. Troubleshooting

| Problem | How to fix it |
|---|---|
| Python version is 3.12 or 3.14 | Create `.venv` using Python 3.13 explicitly (`python3.13 -m venv .venv` or `uv venv --python 3.13`). |
| `kroma` / `kroma-gui` not found in PowerShell | Run `.\.venv\Scripts\python.exe -m kroma.cli` and `-m gui.server` with `PYTHONPATH=1_SourceCode`. |
| `pip` fails on `node2vec` NumPy version | Use the `--no-deps` installation steps in [section 3.3](#33-node2vec-and-numpy-compatibility-on-python-313). |
| Ollama CLI works but `/api/tags` times out | Make sure the Ollama app or `ollama serve` is running, and try `http://127.0.0.1:11434` instead of `localhost`. |
| Model missing from GUI/CLI eligible list | Pull the exact tag (`ollama pull ...`) and run `check-ollama` to see why it was rejected. |
| Missing CSV, NLTK, or SciBERT files | Re-run `1_SourceCode/scripts/provision_resources.py` for that track or inspect `2_Database/provenance.json`. |
| `deepseek-r1:1.5b` returns `uncertain` on almost all pairs | Long `<think>` reasoning chains can hit `max_tokens=1024` before printing `<answer>`; try a higher `--max-tokens` if needed. |
| Repeated runs show extra rows in `5_Build/predictions/` | Clear the matching file in `4_TemporalCache/checkpoints/` or use a fresh `KROMA_ROOT`. |
