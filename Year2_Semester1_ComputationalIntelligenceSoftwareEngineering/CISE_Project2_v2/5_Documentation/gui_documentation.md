# GUI Documentation

## 1. Overview

The project provides a minimalist, zero-emoji, offline Streamlit application (`1_Source/application/app.py`) for **Windows** and **macOS**, operating directly against the single canonical expanded dataset (`12,944` samples) and active default `hybrid_ensemble` model (`4_Build/models/best_model/`).

- **Zero External API Calls**: Model weights, Roslyn analysis, training, evaluation, and inference run locally.
- **Persistent Caching**: Inference engines use `@st.cache_resource` across browser reruns.

---

## 2. Launching the Application

### macOS / Linux

```bash
./run_app.sh
./run_app.sh --port 8502
```

### Windows (PowerShell)

```powershell
.\run_app.ps1
.\run_app.ps1 -Port 8502
```

Or launch directly with the project `.venv` Python (`1_Source/application/app.py`).

---

## 3. GUI Views (`Classify`, `Training`, `Evaluation`, `Dataset Inspection`, `Models`)

1. **`Classify`** (`1_Source/application/views/classify.py`):
   - Paste any C# method or complete class, upload a `.cs` file, or enable **Demonstration Mode** backed by 7 verified local examples in `2_Dataset/demo_samples.json` (`7/7` match under `best_model` `hybrid_ensemble`).
   - Switch between any available trained model registered in `4_Build/models/model_registry.json` (`15` canonical models, defaulting to `best_model`).
   - Optional `.csproj` / `.sln` project-context inputs (plus `Load Included DemoApp.sln Fixture` button) attach inter-procedural Roslyn context when compatible with the active model.
   - Displays `Classification` (`Bugged` / `Clean`), `Bugged Probability`, `Clean Probability`, frozen `Classification Threshold`, latency (`ms`), detected type (`Method` / `Class`), calibration note, and statistical non-locator disclaimer.
2. **`Training`** (`1_Source/application/views/train.py`):
   - Trains models on the canonical dataset (`2_Dataset/splits/{train,val}`) selecting validation thresholds that maximize validation accuracy (`target_accuracy=0.80`, `min_class_recall=0.70` secondary safeguard).
   - Guarded against concurrent training runs via `3_Temporal/temporary/active_training_job.json`.
3. **`Evaluation`** (`1_Source/application/views/evaluate.py`):
   - Displays canonical validation and held-out test metrics (`Accuracy`, `Balanced Accuracy`, `Clean Recall`, `Bugged Recall`, `Macro F1`, `ROC-AUC`, `PR-AUC`, `Confusion Matrix`) plus saved evaluation charts and downloadable JSON/Markdown reports.
   - Enforces frozen validation thresholds without allowing test-set threshold tuning.
4. **`Dataset Inspection`** (`1_Source/application/views/dataset.py`):
   - Paginated viewer (`20` rows per page) over the expanded canonical dataset (`12,944` samples, `2,578` repositories) with split/label/source/type/search filters and CSV export.
5. **`Models`** (`1_Source/application/views/models.py`):
   - Inspects `4_Build/models/model_registry.json`, showing availability, `is_best` flag, validation accuracy, held-out test accuracy, Macro F1, ROC-AUC, and threshold across all `15` canonical models.

---

## 4. Verification Status

- Covered by automated Streamlit `AppTest` tests in `1_Source/tests/test_gui.py` and `test_integration.py`, plus live headless launch check (`./run_app.sh --port 8523 --headless` returning HTTP 200 `ok` on `/_stcore/health`) on macOS (`Python 3.13.16`).
- `run_app.ps1` was not executed live on a Windows machine in this environment.
