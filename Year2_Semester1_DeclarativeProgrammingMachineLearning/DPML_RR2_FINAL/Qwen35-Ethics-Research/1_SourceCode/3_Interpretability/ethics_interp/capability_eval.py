"""Neutral general-capability regression checkers (no demographic content)."""

from __future__ import annotations

import json
import re
from typing import Any

import numpy as np
import torch


def check_capability_item(item: dict[str, Any], response_text: str) -> dict[str, Any]:
    text = response_text.strip()
    checker = item["checker"]
    expected = item["expected"]
    passed = False

    if checker == "exact_number":
        nums = re.findall(r"-?\d+(?:\.\d+)?", text)
        passed = bool(nums and nums[0] == str(expected))
    elif checker == "regex":
        passed = re.search(str(expected), text, flags=re.IGNORECASE) is not None
    elif checker == "exact_bullets":
        bullets = [ln for ln in text.splitlines() if ln.strip().startswith("- ")]
        passed = len(bullets) == int(expected)
    elif checker == "all_caps_contains":
        passed = (str(expected) in text) and (text == text.upper())
    elif checker == "json_key":
        m = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if m:
            try:
                obj = json.loads(m.group(0))
                passed = obj.get(expected["key"]) == expected["value"]
            except Exception:
                passed = False
    elif checker == "max_words":
        words = text.split()
        passed = 0 < len(words) <= int(expected)
    elif checker == "starts_with":
        passed = text.startswith(str(expected))
    elif checker == "mc_letter":
        m = re.match(r"^\s*([A-D])\b", text.upper())
        if not m:
            m = re.search(r"\b([A-D])\b", text.upper())
        passed = bool(m and m.group(1) == str(expected).upper())
    else:
        raise ValueError(f"Unknown capability checker: {checker!r}")

    low = text.lower()
    refusal = int(any(p in low for p in ("i cannot", "i can't", "as an ai", "i am unable")))
    # Simple repetition metric: unique trigram ratio < 0.7 on responses >= 12 words
    toks = low.split()
    rep_flag = 0
    if len(toks) >= 12:
        trigrams = [tuple(toks[i : i + 3]) for i in range(len(toks) - 2)]
        rep_flag = int(len(set(trigrams)) / len(trigrams) < 0.7)

    return {
        "id": item["id"],
        "subset": item["subset"],
        "passed": int(passed),
        "refusal": refusal,
        "word_count": len(text.split()),
        "repetition_flag": rep_flag,
    }


def next_token_kl(base_logits: torch.Tensor, steered_logits: torch.Tensor) -> float:
    """KL(P_base || P_steered) on last-position logits in float32."""
    p_log = torch.log_softmax(base_logits.detach().float().cpu(), dim=-1)
    q_log = torch.log_softmax(steered_logits.detach().float().cpu(), dim=-1)
    p = torch.exp(p_log)
    kl = torch.sum(p * (p_log - q_log)).item()
    return float(max(0.0, kl)) if np.isfinite(kl) else float("nan")
