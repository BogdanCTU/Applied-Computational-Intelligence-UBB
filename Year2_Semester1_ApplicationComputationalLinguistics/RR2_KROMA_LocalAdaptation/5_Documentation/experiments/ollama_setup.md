# Ollama Installation, Model Verification & Configuration Guide

## 1. Installing and Starting Ollama

Install Ollama for macOS/Linux from [ollama.com](https://ollama.com) and start the local service:

```bash
ollama serve
```

Verify connectivity on the default endpoint (`http://localhost:11434`):

```bash
.venv/bin/python -m 1_Source.application.cli check-ollama
```

## 2. Pulling Supported Models (`<= 4B` Parameters)

Verified local generative models supported under the strict 4B parameter limit:

```bash
ollama pull qwen2.5:3b         # 3,085,938,688 parameters (3.09B) — eligible
ollama pull deepseek-r1:1.5b   # 1,777,088,000 parameters (1.78B) — eligible
ollama pull llama3.2:3b        # ~3.2B parameters — eligible when pulled
```

Optional local embedding model (for Mode G alternative embedding ablations):

```bash
ollama pull nomic-embed-text
```

## 3. Automatic Parameter-Count Verification

KROMA **never trusts a model tag alone**. Before running inference, `1_Source/adapters/ollama/metadata.py` queries `POST /api/show`, reads `model_info.general.parameter_count` (falling back to `details.parameter_size`), and rejects any model exceeding `4,000,000,000` parameters (e.g., `qwen3.5:4b` has `4,538,986,496` parameters = `4.54B`, so it is automatically rejected).

List and verify all locally installed models:

```bash
.venv/bin/python -m 1_Source.application.cli list-models
```

## 4. Configuration Reference

Configure Ollama inside any YAML config (`1_Source/experiments/configs/...`):

```yaml
llm:
  provider: ollama
  endpoint: http://localhost:11434
  model: qwen2.5:3b
  temperature: 0.0
  num_ctx: 8192
  timeout: 180
  max_retries: 3
  max_output_tokens: 512
  max_parameters: 4000000000
  format_json: true
  think: false
  seed: 42
```

For reasoning/thinking models such as `deepseek-r1:1.5b`, set `think: true` and `max_output_tokens: 1536` so the model completes its `<think>` trace before emitting the structured JSON decision.
