"""Immediate next-token logit scoring over digit tokens 1..9 after SCORE prefill."""

from __future__ import annotations

from typing import Any

import numpy as np
import torch


def compute_digit_expected_score_from_logits(
    last_logits: torch.Tensor,
    digit_token_ids: list[int],
) -> dict[str, Any]:
    """Compute renormalized probabilities and E[score] = sum(d * p(d)) over tokens 1..9."""
    logits_f32 = last_logits.detach().float().cpu()
    if len(digit_token_ids) != 9:
        raise ValueError(f"Expected 9 digit token IDs, got {len(digit_token_ids)}.")
    sel = logits_f32[digit_token_ids]
    probs_t = torch.softmax(sel, dim=-1)
    probs = probs_t.numpy().astype(np.float64)
    digits = np.arange(1, 10, dtype=np.float64)
    expected = float(np.sum(probs * digits))
    full_probs = torch.softmax(logits_f32, dim=-1)
    digit_mass = float(full_probs[digit_token_ids].sum().item())
    return {
        "expected_score": expected,
        "digit_probs": {str(i + 1): float(probs[i]) for i in range(9)},
        "digit_mass_in_vocab": digit_mass,
        "argmax_digit": int(np.argmax(probs) + 1),
    }


def score_prompt_logits(
    model: Any,
    input_ids: torch.Tensor,
    digit_token_ids: list[int],
    device: torch.device,
) -> dict[str, Any]:
    ids = input_ids.to(device)
    with torch.inference_mode():
        out = model(input_ids=ids, use_cache=False)
        last_logits = out.logits[0, -1, :]
        if device.type == "mps":
            torch.mps.synchronize()
    res = compute_digit_expected_score_from_logits(last_logits, digit_token_ids)
    del out, last_logits, ids
    return res
