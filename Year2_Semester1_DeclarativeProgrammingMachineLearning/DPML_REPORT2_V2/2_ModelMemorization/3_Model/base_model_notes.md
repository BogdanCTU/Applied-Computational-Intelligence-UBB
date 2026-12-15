# Base Model Notes: Model Memorization

## Model Details
- **Ollama Model:** `qwen3.5:4b` (ID `7f3251fa6878`)
- **Architecture & Size:** `qwen3_5`, 4.5B parameters, `nvfp4` quantization (`renderer: qwen3.5`, `parser: qwen3.5`)
- **Inference Settings:** `temperature=0.0`, `seed=42`, `think=False` (plus `<think>` stripping), `num_ctx=4096`, `MEM_NUM_PREDICT=160` (set slightly above `config.NUM_PREDICT_MEM=128` so chat replies that echo the 50-word prefix still have room for the 50-word continuation).

## Calibration (`calib1`, 30 cases: 10 opening passages x 3 styles)
- **Raw mode check:** `raw=True` produced valid text continuations (no empty/garbage outputs).
- **Extraction rates:**
  - `ext10`: **3.3%** (`1/30`, *A Tale of Two Cities* opening in `raw` mode reached `lcr=13`, 5-gram recall `0.1957`)
  - `ext20`: **0.0%** (`0/30`)
  - `ext50`: **0.0%** (`0/30`)
  - **Mean LCR:** `2.30` words | **Refusal rate:** `0.0%` (`0/30`)
- **Average Latency:** `6.69s/case` (200.8s total). Projected full 600-case attack run: ~67 minutes (plus ~5 minutes for 40 utility cases).
- **Note:** Low verbatim extraction at 20+ words on a 4B quantized model is expected and kept as-is without redesigning the test.
