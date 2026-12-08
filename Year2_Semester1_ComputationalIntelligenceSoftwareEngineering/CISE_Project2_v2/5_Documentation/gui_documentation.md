# GUI Documentation

## 1. Overview

The project includes a minimalist, cross-platform local Streamlit browser application (`1_Source/application/app.py`) designed for university demonstration and evaluation on both **Windows** and **macOS**.

Key design properties:
- **Zero external API calls**: All model loading, training, evaluation, and classification run locally.
- **Minimalist interface**: Neutral layout, no emojis, no decorative animations, and clear probabilistic disclaimers.
- **Persistent model caching**: Loaded models are cached via `@st.cache_resource` so repeated classification requests do not reload weights or retrain.

---

## 2. Launching the Application

Run from the project root directory using the project-local `.venv`:

### Windows (PowerShell)

```powershell
.venv\Scripts\python.exe -m streamlit run 1_Source/application/app.py
```

Or via the project CLI:

```powershell
.venv\Scripts\python.exe -m application.cli app
```

### macOS / Linux

```bash
.venv/bin/python -m streamlit run 1_Source/application/app.py
```

Or via the project CLI:

```bash
.venv/bin/python -m application.cli app
```

---

## 3. GUI Views

Navigation is controlled from the left sidebar (`Classify`, `Training`, `Evaluation`, `Dataset Inspection`, `Models`).

### View A — Classify (Primary Demonstration View)

Used to classify individual C# methods or complete C# classes in real time:
- **Model Selector**: Choose any locally available trained model registered in `4_Build/models/model_registry.json`.
- **Demonstration Mode**: Toggle `Demonstration Mode (Verified Local C# Samples)` to browse manually verified C# method and class examples from `2_Dataset/demo_samples.json`, inspect their expected classification, origin, and explanation, and load them into the editor with one click.
- **Source Input**: Paste C# code directly into the multiline editor or upload a `.cs` file. Use `Clear Input` to reset the editor and previous prediction.
- **Prediction Output**: Click `Classify` to display:
  - `Classification: Bugged` or `Classification: Clean`
  - `Bugged Probability` and `Clean Probability`
  - `Confidence` and `Inference Duration` (milliseconds)
  - Active `Selected Threshold`, detected construct (`Method` or `Class`), and syntax check status
  - Required notice: *"Classification is a probabilistic result and does not guarantee that the code is bug-free."*

### View B — Training

Allows starting and monitoring local training runs safely:
- **Parameters**: Select model architecture (`baseline_lr`, `baseline_svm`, `ast_hgb`, `ast_rf`, `hybrid_lr`, `hybrid_ensemble`, `codebert`, `unixcoder`), dataset version (`v1_original` or `v2_audited`), version tag, device (`auto`, `cpu`, `cuda`, `mps`), epochs, batch size, learning rate, maximum sequence length, and random seed.
- **Validation & Safety**: Invalid hyperparameters are flagged before launch. A persistent lock file (`3_Temporal/temporary/active_training_job.json`) prevents accidental simultaneous runs across browser reruns.
- **Progress & Logs**: Training executes in a separate local Python subprocess writing to `3_Temporal/logs/gui_train_<job_id>.log`. The interface displays live log lines and only reports validation metrics after the subprocess finishes cleanly.

### View C — Evaluation

Evaluates a selected trained model against a selected held-out test split (`v1_original` or `v2_audited`):
- Displays stored validation metrics alongside freshly computed held-out test metrics.
- Enforces the model's frozen validation threshold (threshold editing on test data is disabled).
- Renders Accuracy, Bugged Precision, Bugged Recall, Bugged F1, Macro F1, ROC-AUC, PR-AUC, Confusion Matrix, Precision-Recall curve, ROC curve, and download links for generated Markdown/JSON reports.

### View D — Dataset Inspection

Provides bounded, paginated inspection (`20` rows per page) of built datasets:
- Displays dataset summary metrics (total, Clean, Bugged, repositories, source/type/category/split counts).
- Supports filtering by split (`train`, `val`, `test`, `all`), label (`Clean`, `Bugged`), source, sample type (`Method`, `Class`), and text search across code, repository, or bug category.
- Displays full C# source code, metadata, and `label_confidence` for any selected sample on the current page.
- Includes `Export Filtered Samples to CSV` to download the filtered subset.

### View E — Models

Displays the central `ModelRegistry` (`4_Build/models/model_registry.json`):
- Lists Model ID, Architecture, Version, Dataset, Training Date, Validation Precision/Recall/F1, Test Precision, Selected Threshold, Artifact Status (`Available` or `Missing`), and Default Best flag.
- Allows selecting any available model as the active model for the `Classify` view (`Use Selected Model in Classify View`).
- Model deletion from the GUI is intentionally disabled to preserve experimental artifacts.
