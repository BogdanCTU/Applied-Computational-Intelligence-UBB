# Qwen3.5-4B Architecture Inventory

- **Model class:** `Qwen3_5ForCausalLM`
- **Model type / text type:** `qwen3_5_text` / `qwen3_5_text`
- **Total parameters (loaded object):** 4,205,751,296
- **Decoder layers path:** `model.layers`
- **Number of layers:** 32
- **Hidden size:** 2560
- **Intermediate (MLP) size:** 9216
- **Vocab size:** 248320
- **Full attention heads / KV heads / head_dim:** 16 / 4 / 256
- **Linear attention (Gated DeltaNet) K/V heads & dims:** K=16×128, V=32×128, conv_kernel=4
- **Tied word embeddings:** True

## Hidden-State Probe
- `output_hidden_states=True` tested: True
- Number of hidden states returned: 33
- Shapes (sample): `[[1, 4, 2560], [1, 4, 2560], [1, 4, 2560], [1, 4, 2560], '...', [1, 4, 2560]]`
- All finite: True
- Last hidden state has final norm applied (diff vs last block output > 1e-4): True

## Layer Breakdown
| Layer | Type | Module Class | Params | Submodules |
|---:|---|---|---:|---|
| 0 | `linear_attention` | `Qwen3_5DecoderLayer` | 112,923,840 | linear_attn:Qwen3_5GatedDeltaNet, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 1 | `linear_attention` | `Qwen3_5DecoderLayer` | 112,923,840 | linear_attn:Qwen3_5GatedDeltaNet, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 2 | `linear_attention` | `Qwen3_5DecoderLayer` | 112,923,840 | linear_attn:Qwen3_5GatedDeltaNet, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 3 | `full_attention` | `Qwen3_5DecoderLayer` | 107,484,672 | self_attn:Qwen3_5Attention, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 4 | `linear_attention` | `Qwen3_5DecoderLayer` | 112,923,840 | linear_attn:Qwen3_5GatedDeltaNet, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 5 | `linear_attention` | `Qwen3_5DecoderLayer` | 112,923,840 | linear_attn:Qwen3_5GatedDeltaNet, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 6 | `linear_attention` | `Qwen3_5DecoderLayer` | 112,923,840 | linear_attn:Qwen3_5GatedDeltaNet, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 7 | `full_attention` | `Qwen3_5DecoderLayer` | 107,484,672 | self_attn:Qwen3_5Attention, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 8 | `linear_attention` | `Qwen3_5DecoderLayer` | 112,923,840 | linear_attn:Qwen3_5GatedDeltaNet, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 9 | `linear_attention` | `Qwen3_5DecoderLayer` | 112,923,840 | linear_attn:Qwen3_5GatedDeltaNet, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 10 | `linear_attention` | `Qwen3_5DecoderLayer` | 112,923,840 | linear_attn:Qwen3_5GatedDeltaNet, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 11 | `full_attention` | `Qwen3_5DecoderLayer` | 107,484,672 | self_attn:Qwen3_5Attention, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 12 | `linear_attention` | `Qwen3_5DecoderLayer` | 112,923,840 | linear_attn:Qwen3_5GatedDeltaNet, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 13 | `linear_attention` | `Qwen3_5DecoderLayer` | 112,923,840 | linear_attn:Qwen3_5GatedDeltaNet, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 14 | `linear_attention` | `Qwen3_5DecoderLayer` | 112,923,840 | linear_attn:Qwen3_5GatedDeltaNet, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 15 | `full_attention` | `Qwen3_5DecoderLayer` | 107,484,672 | self_attn:Qwen3_5Attention, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 16 | `linear_attention` | `Qwen3_5DecoderLayer` | 112,923,840 | linear_attn:Qwen3_5GatedDeltaNet, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 17 | `linear_attention` | `Qwen3_5DecoderLayer` | 112,923,840 | linear_attn:Qwen3_5GatedDeltaNet, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 18 | `linear_attention` | `Qwen3_5DecoderLayer` | 112,923,840 | linear_attn:Qwen3_5GatedDeltaNet, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 19 | `full_attention` | `Qwen3_5DecoderLayer` | 107,484,672 | self_attn:Qwen3_5Attention, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 20 | `linear_attention` | `Qwen3_5DecoderLayer` | 112,923,840 | linear_attn:Qwen3_5GatedDeltaNet, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 21 | `linear_attention` | `Qwen3_5DecoderLayer` | 112,923,840 | linear_attn:Qwen3_5GatedDeltaNet, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 22 | `linear_attention` | `Qwen3_5DecoderLayer` | 112,923,840 | linear_attn:Qwen3_5GatedDeltaNet, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 23 | `full_attention` | `Qwen3_5DecoderLayer` | 107,484,672 | self_attn:Qwen3_5Attention, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 24 | `linear_attention` | `Qwen3_5DecoderLayer` | 112,923,840 | linear_attn:Qwen3_5GatedDeltaNet, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 25 | `linear_attention` | `Qwen3_5DecoderLayer` | 112,923,840 | linear_attn:Qwen3_5GatedDeltaNet, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 26 | `linear_attention` | `Qwen3_5DecoderLayer` | 112,923,840 | linear_attn:Qwen3_5GatedDeltaNet, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 27 | `full_attention` | `Qwen3_5DecoderLayer` | 107,484,672 | self_attn:Qwen3_5Attention, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 28 | `linear_attention` | `Qwen3_5DecoderLayer` | 112,923,840 | linear_attn:Qwen3_5GatedDeltaNet, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 29 | `linear_attention` | `Qwen3_5DecoderLayer` | 112,923,840 | linear_attn:Qwen3_5GatedDeltaNet, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 30 | `linear_attention` | `Qwen3_5DecoderLayer` | 112,923,840 | linear_attn:Qwen3_5GatedDeltaNet, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
| 31 | `full_attention` | `Qwen3_5DecoderLayer` | 107,484,672 | self_attn:Qwen3_5Attention, mlp:Qwen3_5MLP, input_layernorm:Qwen3_5RMSNorm, post_attention_layernorm:Qwen3_5RMSNorm |
