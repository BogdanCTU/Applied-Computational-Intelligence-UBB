# GUI Documentation

## 1. Overview

The project provides a minimalist, zero-emoji, offline Streamlit web application (`1_Source/application/app.py`) for **macOS** and **Windows**, running against the single canonical dataset (`13,042` samples) and active default `hybrid_ensemble` model (`4_Build/models/best_model/`).

- **Zero External API Calls**: Models, Roslyn analysis, training, evaluation, and inference run locally.
- **Model Caching**: Inference engines use `@st.cache_resource` so models stay loaded across reruns.

---

## 2. Launching the Application

**macOS / Linux:**

```bash
./run_app.sh
./run_app.sh --port 8502
```

**Windows (PowerShell):**

```powershell
.\run_app.ps1
.\run_app.ps1 -Port 8502
```

---

## 3. Views (`Classify`, `Training`, `Evaluation`, `Dataset Inspection`, `Models`)

1. **`Classify`** (`1_Source/application/views/classify.py`):
   - Paste a C# method or complete class, upload a `.cs` file, or enable **Demonstration Mode** (`2_Dataset/demo_samples.json`).
   - Switch between any of the `8` trained models registered in `4_Build/models/model_registry.json` (including `hybrid_ensemble` and `localized_block_mil`).
   - Optional `.csproj` / `.sln` project-context inputs (plus `Load Included DemoApp.sln Fixture`) enable inter-procedural Roslyn context.
   - Displays `Classification`, `Bugged Probability`, `Clean Probability`, frozen `Threshold`, latency (`ms`), detected type (`Method`/`Class`), calibration note, and statistical disclaimer.
2. **`Training`** (`1_Source/application/views/train.py`):
   - Launches background local training on `2_Dataset/splits/{train,val}` with validation-only threshold selection and duplicate-job protection (`3_Temporal/temporary/active_training_job.json`).
3. **`Evaluation`** (`1_Source/application/views/evaluate.py`):
   - Displays validation and held-out test metrics, confusion matrix, ROC/PR curves, and downloadable JSON/Markdown reports using frozen validation thresholds.
4. **`Dataset Inspection`** (`1_Source/application/views/dataset.py`):
   - Paginated viewer (`20` rows per page) over `13,042` canonical samples with split/label/source/type/search filters and CSV export.
5. **`Models`** (`1_Source/application/views/models.py`):
   - Shows `4_Build/models/model_registry.json` with availability status, `is_best` flag, validation/test metrics, and active model selection.

---

## 4. Verification Status

- Covered by `1_Source/tests/test_gui.py` and `test_integration.py`, plus live headless health check (`./run_app.sh --port 8524 --headless`) on macOS (`Python 3.13.16`).
- `run_app.ps1` was not executed live on a Windows host in this macOS environment.
