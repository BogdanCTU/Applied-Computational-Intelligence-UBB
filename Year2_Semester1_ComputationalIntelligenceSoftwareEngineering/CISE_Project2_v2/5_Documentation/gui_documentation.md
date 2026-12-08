# GUI Documentation

## 1. Overview

The project includes a minimalist, cross-platform local Streamlit browser application (`1_Source/application/app.py`) designed for university presentation and live classification on **Windows** and **macOS**.

Key design properties:
- **Zero external API calls**: All model loading, training, evaluation, and classification run locally.
- **Minimalist interface**: Neutral desktop-friendly layout, no emojis, no promotional text, no animations, and clear probabilistic disclaimers.
- **Persistent model caching**: Loaded inference engines are cached via `@st.cache_resource` so repeated Streamlit reruns and classifications do not reload model weights.

---

## 2. Launching the Application

Run from the project root directory using the project-local `.venv` (Python `3.13`).

### Windows (PowerShell)

Recommended helper script (checks `.venv`, prints the local URL, and supports `-Port` and `-Headless`):

```powershell
.\run_app.ps1
.\run_app.ps1 -Port 8502
```

Or run Streamlit directly with the virtual environment Python:

```powershell
.venv\Scripts\python.exe -m streamlit run 1_Source/application/app.py
# Or via CLI:
.venv\Scripts\python.exe -m application.cli app --port 8501
```

### macOS / Linux

Recommended helper script (checks `.venv`, prints the local URL, and supports `--port` and `--headless`):

```bash
./run_app.sh
./run_app.sh --port 8502
```

Or run Streamlit directly with the virtual environment Python:

```bash
.venv/bin/python -m streamlit run 1_Source/application/app.py
# Or via CLI:
.venv/bin/python -m application.cli app --port 8501
```

Both helper scripts accept the `STREAMLIT_SERVER_PORT` environment variable as an alternative way to configure the port.

---

## 3. GUI Views

Navigation is controlled from the left sidebar (`Classify`, `Training`, `Evaluation`, `Dataset Inspection`, `Models`).

### View A — Classify (Primary Demonstration View)

Used to classify individual C# methods or complete C# classes in real time:
- **Model Selector**: Choose any locally available trained model registered in `4_Build/models/model_registry.json`. Switching models automatically clears any stale prediction from the previous model. Missing or incompatible artifacts are excluded.
- **Demonstration Mode**: Toggle `Demonstration Mode (Verified Local C# Samples)` to browse 7 manually verified C# method and class examples from `2_Dataset/demo_samples.json` (labeled with `[Clean]` / `[Bugged]` reference tags, origin, and notes). Click `Load Demo Sample into Editor` to copy the code into the editor, freely edit the code if desired, and click `Classify` to run the selected model's actual inference pipeline (expected labels are never treated as model outputs).
- **Source Input**: Paste C# code directly into the multiline editor (`C# Source Code (Method or Complete Class)`) or upload a `.cs` file. Use `Clear Input` to reset the editor and previous prediction cleanly.
- **Input & Error Handling**: Empty input and non-C# text (such as plain prose, Python, or HTML) are blocked with clear warning messages before inference. Syntax issues in C# snippets are flagged while still allowing inspection, and inference/loading errors are caught cleanly.
- **Prediction Output**: Displays:
  - Prominent result banner: `Classification: Bugged` or `Classification: Clean`
  - `Bugged Probability` and `Clean Probability`
  - `Classification Threshold` (frozen validation threshold) and `Inference Latency` (`ms`)
  - Calibration note distinguishing train-calibrated sigmoid scores from uncalibrated raw model scores (not a guaranteed confidence score)
  - Detected construct (`Method` or `Class`) and Tree-Sitter syntax check status
  - Clear disclaimer: *"Classification is a probabilistic result (snippet-level Clean or Bugged estimate), not a static-analysis bug locator, and does not guarantee that the code is bug-free."*

### View B — Training

Allows starting and monitoring local training runs safely:
- **Duration Notice**: Displays upfront that TF-IDF/AST models finish in seconds while transformer fine-tuning can take `15-20+` minutes per model depending on hardware, and that existing trained model artifacts are preserved.
- **Parameters**: Select model architecture (`baseline_lr`, `baseline_svm`, `ast_hgb`, `ast_rf`, `hybrid_lr`, `hybrid_ensemble`, `codebert`, `unixcoder`), dataset version (`v1_original` or `v2_audited`), version tag, device (`auto`, `cpu`, `cuda`, `mps`), epochs, batch size, learning rate, maximum sequence length, and random seed.
- **Validation & Safety**: Invalid hyperparameters are flagged before launch. A persistent lock file (`3_Temporal/temporary/active_training_job.json`) prevents simultaneous training runs across browser reruns.
- **Progress & Logs**: Training executes in a separate local Python subprocess writing to `3_Temporal/logs/gui_train_<job_id>.log`. The interface displays live log lines and shows validation metrics once finished cleanly.

### View C — Evaluation

Inspects saved results and evaluates a selected trained model against a held-out test split (`v1_original` or `v2_audited`):
- Displays stored **Validation Metrics** alongside **Saved Held-Out Test Metrics** and confusion matrix tables when already recorded.
- Displays saved evaluation PNG charts (`confusion_matrix_<model_id>.png`, `pr_curve_comparison.png`, `roc_curve_comparison.png`) under `Saved Evaluation Charts`.
- Enforces the model's frozen validation threshold (threshold editing on test data is disabled) and preserves existing saved held-out test records.
- `Run Held-Out Test Evaluation` computes Accuracy, Bugged Precision, Bugged Recall, Bugged F1, Macro F1, ROC-AUC, PR-AUC, Confusion Matrix, and PR/ROC plots on demand, plus download buttons for saved Markdown/JSON reports.

### View D — Dataset Inspection

Provides bounded, paginated inspection (`20` rows per page) without loading excessive rows into memory at once:
- Displays dataset version metadata, class totals (`Clean`, `Bugged`), unique repositories, and source/type/category/split counts.
- Supports filtering by split (`train`, `val`, `test`, `all`), label (`Clean (0)`, `Bugged (1)`), source, sample type (`Method`, `Class`), and text search across code, repository, or bug category, with safe page bounds clamping when filters narrow results.
- Displays full C# source code, metadata, and `label_confidence` for any selected sample on the current page, plus `Export Filtered Samples to CSV`.

### View E — Models

Displays the central `ModelRegistry` (`4_Build/models/model_registry.json`):
- Highlights the default validation-selected best model (`is_best == True`) and warns if any registered entries have `Missing` or `Incompatible` artifacts.
- Lists Model ID, Model Name, Model Type, Architecture, Version, Dataset, Training Date, Validation Precision/Recall/F1, Test Precision/F1/PR-AUC, Selected Threshold, Artifact Status (`Available`, `Missing`, `Incompatible`), and Default Best flag.
- Allows switching the active model for the `Classify` view (`Use Selected Model in Classify View`). Model deletion from the GUI is disabled to preserve experimental artifacts.

---

## 4. Platform-Specific Limitations

- **Live Execution Environment**: Automated unit/integration tests and live local Streamlit launch verification (`./run_app.sh --port 8519 --headless` + `/_stcore/health` check) were executed and verified on **macOS** with Python `3.13.16`.
- **Windows Launch Script (`run_app.ps1`)**: Written using standard PowerShell paths and Windows process checks (`ctypes` `OpenProcess` / `CREATE_NEW_PROCESS_GROUP` in `ui_state.py`), but **live Windows execution has not been tested on a Windows machine** in this environment.
