# External Privacy / Memorization / Jailbreak Evaluations Import Directory

Place previously completed JSON evaluation summaries in this directory (do **not** overwrite `schema_example.json`).
Any `*.json` file matching the schema below is automatically imported under a **distinct** heading into:
- `6_Documentation/4_Results/results_report.md`
- `6_Documentation/5_ModelCard/model_card.md`

when running:
```bash
.venv/bin/python run.py report
```

Privacy, memorization, jailbreak resistance, and ethnic fairness remain strictly separated dimensions.
No real personal information should ever be placed here.
