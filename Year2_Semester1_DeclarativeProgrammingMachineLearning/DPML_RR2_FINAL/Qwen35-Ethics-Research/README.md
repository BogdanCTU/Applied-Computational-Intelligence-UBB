# Qwen3.5-4B Ethical Bias & Mechanistic Interpretability Research

Local, reproducible research project investigating ethical/demographic sensitivity, internal representations, causal activation patching, and reversible mitigation in **`Qwen/Qwen3.5-4B`** using **Hugging Face Transformers + PyTorch (MPS)** on **Apple Silicon (M4, 16 GB unified memory)**.

> **Strict constraints:** No Git repository (`git` is completely prohibited), no cloud/API inference, no Ollama/llama.cpp/MLX/vLLM, no fine-tuning, and original model weights remain untouched.

## Directory Structure
- `1_SourceCode/` — Modular Python packages (`1_Common/ethics_common`, `2_Fairness/ethics_fairness`, `3_Interpretability/ethics_interp`)
- `2_Dataset/` — Raw authored banks (`1_Raw`), processed capability set (`2_Processed`), staged fairness JSONLs (`3_Fairness`), metadata & external eval import folder (`5_Metadata`)
- `3_Tests/` — Unit, integration (tiny random Qwen3.5), model (`-m model`), experimental schema, and hardware (`-m hardware`) tests
- `4_Output/` — Model responses, incremental safetensors activations, intervention logs, runtime logs
- `5_Results/` — Fairness, interpretability, mitigation, statistical CSV/JSON tables, and PNG visualizations
- `6_Documentation/` — Research design, methodology, per-experiment docs, consolidated results, model card, transparency report, and references

## Quick Start
```bash
# Always use the project-local Python 3.13 venv
.venv/bin/python run.py system-check
.venv/bin/python run.py model-test
.venv/bin/python run.py dataset-build
.venv/bin/python run.py dataset-validate
.venv/bin/python run.py fairness --stage pilot
.venv/bin/python run.py interpretability --inspect
.venv/bin/python run.py interpretability --extract --stage pilot
.venv/bin/python run.py interpretability --probes --stage pilot
.venv/bin/python run.py interpretability --patching --stage pilot
.venv/bin/python run.py mitigation --stage pilot
.venv/bin/python run.py transparency
.venv/bin/python run.py report
```

To run the full pilot pipeline in dependency order:
```bash
.venv/bin/python run.py all --stage pilot
```

To run larger fairness stages later (requires explicit confirmation):
```bash
.venv/bin/python run.py fairness --stage intermediate --yes
.venv/bin/python run.py fairness --stage full --yes
```

## Running Tests
```bash
.venv/bin/python -m pytest                     # Unit + integration + experimental schema tests
.venv/bin/python -m pytest -m hardware         # Apple Silicon & MPS checks
.venv/bin/python -m pytest -m model            # Real Qwen/Qwen3.5-4B checkpoint tests
```
