# Manual Academic Evaluation Guide (`v8.0.0`)

This guide explains how an academic evaluator (professor) inspects model predictions, records independent manual verdicts (`CORRECT`, `INCORRECT`, or `UNCLEAR`), exports review files, and calculates manually verified `BUG` precision with 95% Wilson confidence intervals.

**No human verdicts are pre-filled or fabricated.** All items begin with `evaluator_verdict = "PENDING"`.

---

## 1. Generated Manual Evaluation Pack

`run-v8-experiments` exports a reproducible evaluation pack from the locked `frozen_eval_v8.0.0` benchmark (`v8_ex_R_20261207_161830`, threshold `0.695`) containing **all predicted `BUG` methods** plus a stratified comparison sample of predicted `CLEAN` methods:

- **CSV review sheet**: [`3_TestResults/v8/academic_manual_evaluation_pack.csv`](file:///Users/stefanapopa/Documents/8%29%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2/3_TestResults/v8/academic_manual_evaluation_pack.csv) (`38` items: `13` predicted `BUG`, `25` sampled predicted `CLEAN`)
- **JSON pack**: [`3_TestResults/v8/academic_manual_evaluation_pack.json`](file:///Users/stefanapopa/Documents/8%29%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2/3_TestResults/v8/academic_manual_evaluation_pack.json)
- **Markdown inspection dossier**: [`3_TestResults/v8/academic_manual_evaluation_guide.md`](file:///Users/stefanapopa/Documents/8%29%20DOCUMENTE%20BOGDAN/7_Projects/Applied-Computational-Intelligence-UBB/Year2_Semester1_ComputationalIntelligenceSoftwareEngineering/CISE_Project2/3_TestResults/v8/academic_manual_evaluation_guide.md)

Each item includes:
- Full C# method source code (`source_code`)
- Binary prediction (`BUG` or `CLEAN`), predicted `bug_probability`, threshold-relative `confidence`, and `empirical_bin_precision`
- Repository name, URL, file path, commit SHA, `bug_fix_reference`, and `label_source` provenance
- Associated defect evidence (`top_feature_contributions`, `candidate_pattern_findings`, and `evidence_summary`)

### Exporting a Pack on Any Dataset Split
```bash
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector export-manual-eval \
  --dataset-version frozen_eval_v8.0.0 \
  --max-clean 25 \
  --output-dir 3_TestResults/v8
```

---

## 2. Option A — Interactive Review via Streamlit GUI

1. Launch the GUI from the project root:
   ```bash
   .venv/bin/streamlit run app.py
   ```
2. Open the **`Manual Evaluation`** page in the left sidebar.
3. Select evaluation pack **`v8_ex_R_20261207_161830_frozen_eval_v8`**.
4. For each method card:
   - Inspect the C# source code, binary prediction (`BUG`/`CLEAN`), model probability & confidence, provenance metadata, and defect evidence.
   - Select **`CORRECT`**, **`INCORRECT`**, **`UNCLEAR`**, or leave **`PENDING`**.
   - Enter reviewer notes if helpful and click **`Save Verdicts`**.
5. View live **Manually Verified BUG Precision** and **Wilson 95% CI**, or click **Download CSV / JSON** to export the completed review.

---

## 3. Option B — Offline Spreadsheet / JSON Review + CLI Scoring

1. Open `3_TestResults/v8/academic_manual_evaluation_pack.csv` (or `.json`).
2. Fill in the `evaluator_verdict` column for each inspected item:
   - `CORRECT` — You confirm the model's binary classification (`BUG` really is a defect; `CLEAN` has no confirmed defect in scope).
   - `INCORRECT` — You reject the model's classification (false positive on `BUG`, or false negative on `CLEAN`).
   - `UNCLEAR` — Insufficient context to judge reliably.
   - `PENDING` — Not yet reviewed.
   Optionally fill `evaluator_notes`.
3. Score the reviewed file and compute precision with 95% Wilson CI:
   ```bash
   PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector score-manual-eval \
     --input 3_TestResults/v8/academic_manual_evaluation_pack.csv \
     --target-precision 0.75 \
     --output 3_TestResults/v8/manual_eval_scored.json
   ```

### Metric Definition
- **`manually_verified_bug_precision`** $= \frac{\text{BUG predictions marked CORRECT}}{\text{BUG predictions marked CORRECT} + \text{BUG predictions marked INCORRECT}}$
- Target acceptance status:
  - `PENDING_MANUAL_REVIEW` when `0` `BUG` predictions have `CORRECT`/`INCORRECT` verdicts.
  - `MET` when verified `BUG` precision $\ge 0.75$.
  - `NOT_MET` when verified `BUG` precision $< 0.75$.

---

## 4. Dataset-Level Manual Label Annotation Queue

Separate from model-output review, human annotators can verify raw dataset samples (`manual_verification_status`) without fabricating labels:

```bash
# Export 30 samples for human verification (starts PENDING)
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector export-annotations \
  --dataset-version v8.0.0 \
  --output-dir 1_Database/Datasets/v8/annotations \
  --limit 30

# Import reviewed CSV/JSON back into SQLite manual_annotations table
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector import-annotations \
  --input 1_Database/Datasets/v8/annotations/v8.0.0_annotation_queue.csv \
  --reviewer "Prof. Evaluator"
```
