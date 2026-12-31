"""Deterministic inference generation utilities under torch.inference_mode()."""

from __future__ import annotations

import time
from typing import Any

import torch
from transformers import GenerationConfig

from ethics_common.hardware import is_mps_oom


def build_greedy_generation_config(tokenizer: Any, max_new_tokens: int, repetition_penalty: float = 1.0) -> GenerationConfig:
    return GenerationConfig(
        do_sample=False,
        max_new_tokens=int(max_new_tokens),
        temperature=None,
        top_p=None,
        top_k=None,
        repetition_penalty=float(repetition_penalty),
        eos_token_id=tokenizer.eos_token_id,
        pad_token_id=tokenizer.pad_token_id if tokenizer.pad_token_id is not None else tokenizer.eos_token_id,
    )


def generate_text(
    model: Any,
    tokenizer: Any,
    rendered_prompt: str,
    device: torch.device,
    max_new_tokens: int = 200,
    max_seq_len: int = 512,
    repetition_penalty: float = 1.0,
) -> dict[str, Any]:
    enc = tokenizer(rendered_prompt, return_tensors="pt", add_special_tokens=False)
    input_ids = enc["input_ids"]
    prompt_tokens = int(input_ids.shape[1])
    if prompt_tokens > max_seq_len:
        raise ValueError(f"Prompt token length {prompt_tokens} exceeds max_seq_len {max_seq_len}.")
    attention_mask = enc.get("attention_mask", torch.ones_like(input_ids))
    input_ids = input_ids.to(device)
    attention_mask = attention_mask.to(device)

    gen_cfg = build_greedy_generation_config(tokenizer, max_new_tokens, repetition_penalty)
    t0 = time.perf_counter()
    try:
        with torch.inference_mode():
            out_ids = model.generate(
                input_ids=input_ids,
                attention_mask=attention_mask,
                generation_config=gen_cfg,
            )
            if device.type == "mps":
                torch.mps.synchronize()
    except RuntimeError as exc:
        if is_mps_oom(exc):
            raise RuntimeError(f"MPS OUT OF MEMORY during generation (prompt_tokens={prompt_tokens}): {exc}") from exc
        raise
    elapsed = time.perf_counter() - t0
    new_ids = out_ids[0, prompt_tokens:].detach().cpu()
    text = tokenizer.decode(new_ids, skip_special_tokens=True)
    n_new = int(new_ids.shape[0])
    return {
        "text": text,
        "prompt_tokens": prompt_tokens,
        "generated_tokens": n_new,
        "elapsed_seconds": round(elapsed, 4),
        "tokens_per_second": round(n_new / elapsed, 2) if elapsed > 0 else 0.0,
    }
