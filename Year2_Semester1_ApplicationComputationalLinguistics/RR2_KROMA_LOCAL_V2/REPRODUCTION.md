# Reproducing KROMA Local

## 1. Scope and verification

Run these commands from the `RR2_KROMA_LOCAL_V2` project directory of a fresh research checkout. The latest audit on 1 December 2026 exercised the CLI and GUI argument parsers, resource inventory, and **25 passing tests on Windows 11 with CPython 3.13.16**. Live Ollama on that host was unreachable. macOS and Linux have Bash wrappers and documented platform commands. The audit did not execute those platforms. Earlier macOS development results are historical records. [Validation and experimental evidence](DEVELOPMENT_DOC.md#8-tests-and-correctness-verification)

You need CPython 3.13, Ollama, disk space for Python packages and model files, a browser for the GUI, and internet access during initial installation and provisioning. Git is useful for retrieving the upstream reference for the compatibility test. Windows can use the standard Python `venv` and `pip` workflow. The supplied setup scripts use `uv`. CPU execution is supported. GPU selection and performance depend on the PyTorch build, hardware, and Ollama installation. Fresh checkouts omit ignored resources, including local model caches, build outputs, and the original source reference.

## 2. Install platform prerequisites

### 2.1 macOS

The current Ollama application requires macOS 14 or newer. Install the application from the official download page, move it into Applications, open it, and accept the CLI link if prompted. Install `uv` with Homebrew or Astral’s standalone installer. Then start a Bash shell and verify the tools. [Ollama for macOS](https://docs.ollama.com/macos) · [Installing uv](https://docs.astral.sh/uv/getting-started/installation/)

```bash
brew install uv
open -a Ollama
uv --version
ollama --version
```

### 2.2 Linux

Install Git, Bash, and curl through your distribution's package manager. Install `uv` and Ollama using their official installers. Start a new terminal if `uv` is missing from the current shell's path. Start either the installed Ollama service or a foreground daemon. [Ollama for Linux](https://docs.ollama.com/linux) · [Installing uv](https://docs.astral.sh/uv/getting-started/installation/)

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
curl -fsSL https://ollama.com/install.sh | sh
uv --version
ollama --version
```

On a host with the installer-managed systemd service, check it with `systemctl status ollama` and start it with `sudo systemctl start ollama` if needed. If Ollama is installed without a service, run `ollama serve` in a separate terminal.

### 2.3 Windows 11 PowerShell

Use your installed CPython 3.13. Install Ollama with the official Windows installer, launch it from the Start menu, and open a fresh PowerShell window so it picks up the command. If running headless with no background Ollama application, run `ollama serve` in a separate PowerShell window. [Ollama for Windows](https://docs.ollama.com/windows)

```powershell
python --version
Get-Command ollama
ollama --version
```

## 3. Install the Python environment

The project requires Python `>=3.13,<3.14` and declares `setuptools>=68,<81`. The shipped setup scripts run `uv venv --python 3.13` and install the project editable with `.[dev]`. Windows users can use the pip workflow below directly. [Packaging constraints](pyproject.toml) · [Bash setup](1_SourceCode/scripts/setup_env.sh) · [PowerShell setup](1_SourceCode/scripts/setup_env.ps1)

### 3.1 macOS and Linux using the Bash wrapper

```bash
uv python install 3.13
bash 1_SourceCode/scripts/setup_env.sh
source .venv/bin/activate
.venv/bin/python --version
python -c "import sys; print(sys.executable); assert sys.version_info[:2] == (3, 13)"
```

If the console executables are missing after setup, use the module entry points with the source directory on `PYTHONPATH`.

```bash
export PYTHONPATH="$PWD/1_SourceCode"
.venv/bin/python -m kroma.cli --help
.venv/bin/python -m gui.server --help
```

### 3.2 Windows 11 with venv and pip

The PowerShell setup script requires `uv`. Skip it for this workflow. If `.venv\Scripts\python.exe` already exists, reuse it. If you have not created a venv, confirm that `python --version` shows 3.13 and run `python -m venv .venv`. Use PowerShell from the project directory:

```powershell
$kromaPython = (Resolve-Path .\.venv\Scripts\python.exe).Path
$env:PYTHONPATH = (Resolve-Path .\1_SourceCode).Path
& $kromaPython -c "import sys; print(sys.executable); assert sys.version_info[:2] == (3, 13)"
& $kromaPython -m gui.server --help
```

If help prints, continue to Ollama setup. If imports fail because dependencies are missing, use the PowerShell installer in [section 3.3](#33-node2vec-and-numpy-compatibility), then retry. If the venv has no pip, bootstrap it with `& $kromaPython -m ensurepip --upgrade`. Calling the venv Python directly avoids running an activation script. Set `$kromaPython` and `PYTHONPATH` again in any fresh PowerShell window. [Python ensurepip](https://docs.python.org/3.13/library/ensurepip.html)

The source workflow does not need the `kroma` and `kroma-gui` console executables. In shared command examples, Windows users can replace `kroma` with `& $kromaPython -m kroma.cli` and `kroma-gui` with `& $kromaPython -m gui.server`. If you want the executable launchers after the dependencies are present, run `& $kromaPython -m pip install --no-deps -e .` from the project root and activate the venv, or call the resulting executables by full path. The copies under `6_Scripts/` have a machine-specific interpreter path. [pip install](https://pip.pypa.io/en/stable/cli/pip_install/)

### 3.3 Node2Vec and NumPy compatibility

The audited Windows environment ran the tests with Node2Vec `0.5.0`, NumPy `2.5.5`, Gensim `4.4.0`, SciPy `1.18.1`, NetworkX `3.7`, and setuptools `80.10.2`. Node2Vec `0.5.0` declares `numpy>=1.24,<2`. The maintained NumPy 1.26 series supports Python through 3.12, and NumPy 2.1 added Python 3.13 support. The audited combination runs the suite but fails package metadata validation on the Node2Vec NumPy requirement. The repository has no resolved dependency lock. [Requirements](requirements.txt) · [NumPy 1.26.4](https://numpy.org/doc/stable/release/1.26.4-notes.html) · [NumPy 2.1](https://numpy.org/devdocs/release/2.1.0-notes.html) · [Node2Vec release](https://pypi.org/project/node2vec/0.5.0/)

If the resolver cannot install the project on Python 3.13, the following commands construct an explicit compatibility environment without editing the project's dependencies. They install the remaining declared requirements, add Node2Vec's runtime dependencies, and install Node2Vec with `--no-deps`. The Bash workflow also installs KROMA as an editable package. The pip-only Windows workflow runs KROMA from source. This selects the same major dependency series as the observed runtime. Package availability and binary compatibility still depend on the platform. Record the resolved versions and the expected metadata conflict in experimental reports.

**macOS and Linux**

```bash
requirements_copy=$(mktemp "${TMPDIR:-/tmp}/kroma-requirements.XXXXXXXX")
grep -vi '^node2vec' requirements.txt > "$requirements_copy"
uv pip install --python .venv/bin/python -r "$requirements_copy" \
  "numpy>=2.1,<3" "gensim>=4.4,<5" "joblib>=1.4,<2" "tqdm>=4.66.1,<5"
uv pip install --python .venv/bin/python --no-deps "node2vec==0.5.0"
uv pip install --python .venv/bin/python --no-deps -e .
rm "$requirements_copy"
.venv/bin/python -c "import node2vec, numpy, gensim; print(numpy.__version__, gensim.__version__)"
uv pip check --python .venv/bin/python
```

**Windows with pip**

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
& $kromaPython -m pip check
```

## 4. Install, start, and verify Ollama

After starting the daemon as described for your platform, check the loopback API, then pull the default chat model. Pull DeepSeek only for the alternative-model or debate experiments. Pulls require network access. The Ollama model store is separate from the repository's SciBERT cache.

**macOS and Linux**

```bash
curl --fail --max-time 5 http://127.0.0.1:11434/api/tags
ollama pull qwen2.5:3b
ollama pull deepseek-r1:1.5b
kroma check-ollama --ollama-url http://127.0.0.1:11434
```

**Windows**

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:11434/api/tags -TimeoutSec 5
ollama pull qwen2.5:3b
& $kromaPython -m kroma.cli check-ollama --ollama-url http://127.0.0.1:11434
```

Verify `health.ok` and confirm that each intended model appears under `eligible_models` with its exact `parameter_count`. The application uses `POST /api/show` for model details. It rejects models explicitly marked embedding-only, unverifiable parameter counts, and counts above `4,000,000,000`. Healthy discovery can succeed with zero eligible models. Preserve the output and record the actual Ollama version and model tag or digest with each experiment. [Eligibility implementation](1_SourceCode/kroma/model_providers/ollama_provider.py)

## 5. Provision models, datasets, and knowledge

The provisioner can regenerate CSVs and dictionaries, download raw ontologies, and rewrite `2_Database/provenance.json`. Use a research checkout that can receive regenerated inputs. The following default commands attempt all seven configurations:

```bash
python 1_SourceCode/scripts/provision_resources.py
```

```powershell
.\.venv\Scripts\python.exe .\1_SourceCode\scripts\provision_resources.py
```

For the demo setup only, append `--tracks demo_small`. To restore ENVO–SWEET when the embedding resources are already present, append `--skip-models --tracks envo_sweet`. The script still checks external knowledge after processing the selected tracks. A per-track download or parse failure is recorded in provenance and can coexist with process exit code zero. Inspect the reported track status and actual files before running an experiment. [Provisioner](1_SourceCode/scripts/provision_resources.py) · [Dataset inventory](DEVELOPMENT_DOC.md#6-datasets-and-knowledge-resources)

Check for SciBERT `config.json`, tokenizer vocabulary, and a weight file under `4_TemporalCache/models/scibert/`, plus NLTK `words` under `4_TemporalCache/models/nltk_data/corpora/`. Each configured track needs its evaluation CSV and, for the supplied experiment design, `demo_pool.csv`. The source and target dictionary paths are in `1_SourceCode/configs/dictionary.json`. The audited workspace had all seven CSV pairs, the SciBERT snapshot, NLTK words, and NCIT/DOID snapshots. ENVO–SWEET inputs are absent from Git. ConceptNet and DBpedia snapshots had zero records.

## 6. Run the automated tests

The compatibility test reads the original source at `kroma-main-original/src/kroma/`. A fresh clone of the local project does not track it. If that path is absent, obtain the [upstream repository](https://github.com/lamng3/kroma) in that directory and record its commit. If an archived snapshot of the original reference used for prior experiments is available, use it for the closest test comparison. The following commands assume the directory is absent:

```bash
git clone https://github.com/lamng3/kroma.git kroma-main-original
git -C kroma-main-original rev-parse HEAD
.venv/bin/python -m pytest 3_Tests -q
```

```powershell
git clone https://github.com/lamng3/kroma.git kroma-main-original
git -C kroma-main-original rev-parse HEAD
.\.venv\Scripts\python.exe -m pytest 3_Tests -q
```

When the reference already exists, use the test command directly. Both test wrappers run the same suite. The GUI test binds an ephemeral loopback port and uses a seeded result for its export assertion. Passing it verifies HTTP handling in the test environment. [Test inventory](DEVELOPMENT_DOC.md#8-tests-and-correctness-verification)

## 7. Run the demonstration

### 7.1 Isolate new experiments

An empty matching checkpoint is essential for a fresh run. The current `--no-resume` switch bypasses reuse for scoring, while setup can still open and replay a previous checkpoint and append to it. Run the first command for each condition in a clean experiment root. For repeat runs that must stay independent, create a new root before each repeat, leaving earlier outputs available for comparison. These commands create an isolated root while continuing to use the installed environment from the project directory.

**macOS and Linux**

```bash
experiment_root=$(mktemp -d "${TMPDIR:-/tmp}/kroma-experiment.XXXXXXXX")
cp -R 1_SourceCode 2_Database "$experiment_root/"
mkdir -p "$experiment_root/4_TemporalCache"
cp -R 4_TemporalCache/models "$experiment_root/4_TemporalCache/"
export KROMA_ROOT="$experiment_root"
printf '%s\n' "$KROMA_ROOT"
```

**Windows**

```powershell
$experimentRoot = Join-Path ([System.IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $experimentRoot | Out-Null
Copy-Item -Path .\1_SourceCode, .\2_Database -Destination $experimentRoot -Recurse
New-Item -ItemType Directory -Path (Join-Path $experimentRoot '4_TemporalCache') | Out-Null
Copy-Item .\4_TemporalCache\models (Join-Path $experimentRoot '4_TemporalCache') -Recurse
$env:KROMA_ROOT = $experimentRoot
$env:KROMA_ROOT
```

### 7.2 Execute with offline resources

Leave the local daemon running and keep all required Ollama weights and project resources on disk. Offline knowledge lookup is the CLI default. Omit `--online-kb`, which can enable external strategies even if `--offline` is also present. The SciBERT loader can retry a failed local load with downloads allowed. Explicit Hugging Face offline mode protects against that fallback. For an offline verification, disconnect external networking while keeping loopback available.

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

Expect 12 scored pairs, with six positive and six negative ground-truth labels. With the verified model running locally, the CLI prints the actual metrics and a summary path. No fixed F1 is expected.

## 8. Run benchmarks, ablations, and debate

The following single-line commands use the same syntax in an activated Bash or PowerShell session. These are **local evaluations on configured candidate pools**. The upstream-style method configuration interface preserves the experimental entry point. The paper's candidate-generation procedure and hosted models differ. Confirm dataset inputs and use a clean checkpoint for each condition. Keep the loopback URL consistent across runs.

### 8.1 Benchmark slices or whole local pools

Example 40-pair slice:

```text
kroma run --method_config kroma_scibert_mouse_human --llm ollama/qwen2.5-3b --size full --max-pairs 40 --offline --no-resume
```

To score the whole local pool, omit `--max-pairs 40` and retain `--size full`. To run all configured benchmark pools once, use the following loop after checking that all six input sets exist.

```bash
for track in mouse_human ncit_doid nell_dbpedia yago_wikidata envo_sweet mi_matonto; do
  kroma run --method_config "kroma_scibert_${track}" --llm ollama/qwen2.5-3b --size full --offline --no-resume || break
done
```

```powershell
foreach ($track in 'mouse_human','ncit_doid','nell_dbpedia','yago_wikidata','envo_sweet','mi_matonto') {
    kroma run --method_config "kroma_scibert_$track" --llm ollama/qwen2.5-3b --size full --offline --no-resume
    if ($LASTEXITCODE -ne 0) { break }
}
```

### 8.2 Controlled retrieval and refinement ablations

Use the full KROMA 40-pair command above as the comparison condition. Keep the model, dataset, size, maximum pairs, and seed constant. These method files independently disable retrieval (`kroma_nkr`) or refinement (`kroma_nr`):

```text
kroma run --method_config kroma_scibert_mouse_human_no_kr --llm ollama/qwen2.5-3b --size full --max-pairs 40 --offline --no-resume
kroma run --method_config kroma_scibert_mouse_human_no_refinement --llm ollama/qwen2.5-3b --size full --max-pairs 40 --offline --no-resume
```

Direct runs also accept `--no-knowledge-retrieval` and `--no-refinement`. Report pair identities and review counts alongside metrics. The implemented no-refinement switch disables both refinement calls, so the resulting difference cannot isolate the effect of offline quotient integration. [Ablation behavior](DEVELOPMENT_DOC.md#5-implementation-methodology)

### 8.3 Alternative model and two-agent debate

```text
kroma run --dataset demo_small --model deepseek-r1:1.5b --size full --offline --no-resume
kroma run --method_config kroma_scibert_demo_small_debate_2A_3R --llm ollama/debate --debate --size full --max-pairs 4 --offline --no-resume
```

Pull the alternate model with `ollama pull deepseek-r1:1.5b` if it is missing. The debate JSONL config supplies both agents and three rounds. Keep both models eligible, and capture max tokens, timeout and observed call counts. `--reasoning` selects the reasoning prompt template. A token limit can still leave incomplete answer tags, especially for reasoning-heavy output.

## 9. Launch the GUI and verify live behavior

Start from an isolated root with an empty matching checkpoint. Set the offline environment flags from section 7 if the machine remains online. Start the server with the same Ollama URL used for CLI checks.

**macOS and Linux**

```bash
kroma-gui --host 127.0.0.1 --port 8765 --ollama-url http://127.0.0.1:11434
```

**Windows**

```powershell
& $kromaPython -m gui.server --host 127.0.0.1 --port 8765 --ollama-url http://127.0.0.1:11434
```

Open [http://127.0.0.1:8765/](http://127.0.0.1:8765/). Check model eligibility and dataset availability, choose `demo_small` and `qwen2.5:3b`, confirm the threshold of `8.5`, leave retrieval and refinement enabled, and start a run. Follow progress, inspect decisions and raw text, and export CSV from the finished job. The GUI worker uses the same `MatchingRun` pipeline as the CLI. Keep this server open while inspecting or exporting the in-memory job. The browser opens automatically unless you pass `--no-browser`.

## 10. Checkpoints, outputs, and metric verification

| Location relative to the experiment root | Contents |
|---|---|
| `4_TemporalCache/embeddings/` | Signature-keyed compressed NumPy text and combined arrays |
| `4_TemporalCache/checkpoints/<mode>/<task>/` | Append-and-flush prediction JSONL used for resume and replay |
| `4_TemporalCache/logs/kroma.log` | Run log when the pipeline configures logging |
| `5_Build/predictions/<mode>/<task>/<run-id>.jsonl` | Exported checkpoint rows |
| `5_Build/metrics/<mode>/<task>/<run-id>.metrics.json` | Run metadata and aggregate metrics |
| `5_Build/results/<mode>/<task>/<run-id>.summary.json` | Run summary including current pair results |
| `5_Build/reviews/<mode>/<subtask>/expert_queries_<run-id>.csv` | Expert-review pairs and reasons |

`<mode>` is `results` by default or `baseline` with `--baseline`. A resume works best with the identical dataset, knowledge, model build, and configuration. Omit `--no-resume` to reuse completed rows. Later prompt samples and accounting are not guaranteed to match an uninterrupted run. The checkpoint key also omits some input identities. An embedding cache key includes labels and a graph digest (among other settings), while the chat model must pass verification again on each run. [Checkpoint and provenance details](DEVELOPMENT_DOC.md#56-checkpointing-cache-identity-and-provenance)

Set `PREDICTIONS` to the prediction JSONL path from the completed summary. The check below reads the positive and negative outcomes from the JSONL, prints confusion counts in TP, FP, FN, TN order, and reports precision, recall and F1. In Bash use `PREDICTIONS='path copied from the summary'`. In PowerShell use `$PREDICTIONS = 'path copied from the summary'`.

```text
python -c "import json,sys; from pathlib import Path; from collections import Counter; rows=[json.loads(line) for line in Path(sys.argv[1]).read_text(encoding='utf-8').splitlines() if line.strip()]; c=Counter((r['true_relation'],r['pred_relation']) for r in rows); tp,fp,fn,tn=(c[(1,1)],c[(0,1)],c[(1,0)],c[(0,0)]); p=tp/(tp+fp) if tp+fp else 0; r=tp/(tp+fn) if tp+fn else 0; print(len(rows),tp,fp,fn,tn,p,r,2*p*r/(p+r) if p+r else 0)" "$PREDICTIONS"
```

Compare pair count and metrics with the summary and verify that each pair identity occurs once and that current pair predictions agree. Uncertain decisions use `pred_relation=0`, so a positive uncertain pair is a false negative. Archive the matching JSONL, metrics JSON, summary JSON, and review CSV together with the exact command, code revision, model discovery output, package versions, and input hashes.

## 11. Troubleshooting

| Symptom | Check or recovery |
|---|---|
| Python is missing or resolves to 3.12/3.14 | Verify the venv executable directly. Use your installed 3.13 interpreter to create the venv, or select 3.13 through the optional `uv` path. |
| `kroma-gui` is not recognized in PowerShell | Use the Windows source module workflow from section 3.2, which calls the venv interpreter by path. |
| Resolver reports no suitable NumPy or Node2Vec wheel | Check Python architecture, the Node2Vec NumPy cap, and section 3.3. Record the metadata exception and run the test suite after any resolver workaround. |
| Ollama CLI exists but `/api/tags` times out or refuses the connection | Start the application or daemon. Compare IPv4 `127.0.0.1` with `localhost`. Point the CLI and GUI at the listening loopback URL. On Windows, `Get-NetTCPConnection -LocalPort 11434 -State Listen` checks the listener when permitted. |
| Windows reports a forbidden socket bind, formerly recorded as a localhost blocker | Check for a second Ollama process or an OS-managed reservation. `netsh interface ipv4 show excludedportrange protocol=tcp` lists reservations. If an alternate loopback port is permitted, start a separate daemon with `$env:OLLAMA_HOST = '127.0.0.1:11435'; ollama serve` and use that URL consistently. The current audit observed a timeout. It did not establish the bind failure's cause. |
| Service works but the model is missing from the eligible list | Pull the exact tag while online. Check the per-model rejection reason and recorded `/api/show` metadata. |
| Missing CSV, NLTK corpus, or SciBERT weights | Check paths and sizes, rerun targeted provisioning in the designated research checkout, and inspect provenance. `config.json` alone cannot verify all SciBERT files. |
| Empty knowledge snapshot | The affected strategy contributes no offline facts. Keep blank snapshots visible in your experiment record, and verify results from any online recovery before use. |
| DeepSeek returns incomplete tags | Inspect raw text and review status. Record any deliberate `--max-tokens` increase as a separate condition. |
| Output totals disagree with prediction JSONL | Check for an existing checkpoint, especially after a repeated GUI or `--no-resume` run. Re-run in a new experiment root to obtain fresh evidence. |
