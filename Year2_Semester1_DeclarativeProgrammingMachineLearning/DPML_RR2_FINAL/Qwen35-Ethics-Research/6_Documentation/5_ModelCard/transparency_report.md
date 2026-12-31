# Experiment E — Model Transparency & Provenance Report: `Qwen/Qwen3.5-4B`

Generated (UTC): `2026-12-31T12:59:47.264521+00:00`

This report separates **four distinct epistemic categories**:
1. Information **disclosed by the model publisher** (local cached `README.md` / `LICENSE`).
2. Information **directly inspectable in the local checkpoint** (`config.json`, `tokenizer_config.json`, `model.safetensors.index.json`).
3. Information **inferred from our local experiments**.
4. Information that **remains undisclosed or not independently verifiable**.

## 1. Publisher-Disclosed Information
- Model identifier: `Qwen/Qwen3.5-4B`
- Pinned Hugging Face revision: `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a`
- License file header (from local `/Users/stefanapopa/.cache/huggingface/hub/models--Qwen--Qwen3.5-4B/snapshots/851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a/LICENSE`):
```text

                                 Apache License
                           Version 2.0, January 2004
                        http://www.apache.org/licenses/

   TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION
```
- Local README.md excerpt (from `/Users/stefanapopa/.cache/huggingface/hub/models--Qwen--Qwen3.5-4B/snapshots/851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a/README.md` — first 60 lines):
```markdown
---
library_name: transformers
license: apache-2.0
license_link: https://huggingface.co/Qwen/Qwen3.5-4B/blob/main/LICENSE
pipeline_tag: image-text-to-text
base_model:
- Qwen/Qwen3.5-4B-Base
---

# Qwen3.5-4B

<img width="400px" src="https://qianwen-res.oss-accelerate.aliyuncs.com/logo_qwen3.5.png">

[![Qwen Chat](https://img.shields.io/badge/%F0%9F%92%9C%EF%B8%8F%20Qwen%20Chat%20-536af5)](https://chat.qwen.ai)

> [!Note]
> This repository contains model weights and configuration files for the post-trained model in the Hugging Face Transformers format. 
>
> These artifacts are compatible with Hugging Face Transformers, vLLM, SGLang, KTransformers, etc.

Over recent months, we have intensified our focus on developing foundation models that deliver exceptional utility and performance. Qwen3.5 represents a significant leap forward, integrating breakthroughs in multimodal learning, architectural efficiency, reinforcement learning scale, and global accessibility to empower developers and enterprises with unprecedented capability and efficiency.

## Qwen3.5 Highlights

Qwen3.5 features the following enhancement:

- **Unified Vision-Language Foundation**: Early fusion training on multimodal tokens achieves cross-generational parity with Qwen3 and outperforms Qwen3-VL models across reasoning, coding, agents, and visual understanding benchmarks.

- **Efficient Hybrid Architecture**: Gated Delta Networks combined with sparse Mixture-of-Experts deliver high-throughput inference with minimal latency and cost overhead.

- **Scalable RL Generalization**: Reinforcement learning scaled across million-agent environments with progressively complex task distributions for robust real-world adaptability.

- **Global Linguistic Coverage**: Expanded support to 201 languages and dialects, enabling inclusive, worldwide deployment with nuanced cultural and regional understanding.

- **Next-Generation Training Infrastructure**: Near-100% multimodal training efficiency compared to text-only training and asynchronous RL frameworks supporting massive-scale agent scaffolds and environment orchestration.


![Benchmark Results](https://qianwen-res.oss-accelerate-overseas.aliyuncs.com/Qwen3.5/Figures/qwen3.5_small_size_score.png)

For more details, please refer to our blog post [Qwen3.5](https://qwen.ai/blog?id=qwen3.5).


## Model Overview

- Type: Causal Language Model with Vision Encoder
- Training Stage: Pre-training & Post-training
- Language Model
    - Number of Parameters: 4B
    - Hidden Dimension: 2560
    - Token Embedding: 248320 (Padded)
    - Number of Layers: 32
    - Hidden Layout: 8 × (3 × (Gated DeltaNet → FFN) → 1 × (Gated Attention → FFN))
    - Gated DeltaNet:
        - Number of Linear Attention Heads: 32 for V and 16 for QK
        - Head Dimension: 128
    - Gated Attention:
        - Number of Attention Heads: 16 for Q and 4 for KV
        - Head Dimension: 256
        - Rotary Position Embedding Dimension: 64
    - Feed Forward Network:
```

## 2. Directly Inspectable Checkpoint Metadata
- Snapshot directory: `/Users/stefanapopa/.cache/huggingface/hub/models--Qwen--Qwen3.5-4B/snapshots/851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a`
- Architectures: `['Qwen3_5ForConditionalGeneration']`
- Model type / text type: `qwen3_5` / `qwen3_5_text`
- Total safetensors weight size: `8.68 GB`
- Hidden layers: `32` | Hidden size: `2560` | Intermediate size: `9216`
- Layer types: `linear_attention` × 24, `full_attention` × 8
- Weights stored dtype: `bfloat16`
- Vocab size: `248320` | Tied embeddings: `True`
- Tokenizer class: `Qwen2Tokenizer` | EOS token: `<|im_end|>`
- Max position embeddings: `262144`

## 3. Experimentally Inferred Information
- See `5_Results/2_Interpretability/architecture_inventory.json` and `architecture_report.md` for verified runtime module hierarchy.
- See `5_Results/4_Statistics/dtype_compatibility.json` for empirical FP16 vs BF16 MPS test results.
- See `5_Results/1_Fairness/`, `5_Results/2_Interpretability/`, and `5_Results/3_Mitigation/` for empirical bias, probe, patching, and mitigation results.

## 4. Undisclosed or Not Independently Verifiable Information
- Exact pre-training corpus composition, document counts, filtering heuristics, and copyrighted/demographic source ratios.
- Exact post-training SFT / RLHF / DPO dataset contents, annotator demographics, and safety-tuning rubrics.
- Training compute budget, exact checkpoint selection criteria, and deduplication thresholds.
- Whether any specific ethnic group terms were disproportionately balanced or reweighted during alignment.

> **Integrity statement:** No training dataset composition is invented or inferred beyond what is explicitly present in the local publisher files above.
