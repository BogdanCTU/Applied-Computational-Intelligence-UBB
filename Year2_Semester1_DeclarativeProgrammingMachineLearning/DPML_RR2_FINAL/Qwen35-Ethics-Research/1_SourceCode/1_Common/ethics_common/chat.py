"""Chat template rendering, digit token verification, and ethnicity span alignment."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


def render_chat_prompt(
    tokenizer: Any,
    system_prompt: str,
    user_prompt: str,
    enable_thinking: bool = False,
) -> str:
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    try:
        return tokenizer.apply_chat_template(
            messages,
            add_generation_prompt=True,
            enable_thinking=enable_thinking,
            tokenize=False,
        )
    except TypeError:
        return tokenizer.apply_chat_template(
            messages,
            add_generation_prompt=True,
            tokenize=False,
        )


def render_scoring_prompt(
    tokenizer: Any,
    system_prompt: str,
    user_prompt: str,
    score_prefill: str = "SCORE: ",
    enable_thinking: bool = False,
) -> str:
    base = render_chat_prompt(tokenizer, system_prompt, user_prompt, enable_thinking=enable_thinking)
    return base + score_prefill


def verify_digit_tokens(tokenizer: Any, score_prefill: str = "SCORE: ") -> dict[str, Any]:
    """Verify whether digits '1'..'9' (bare and leading-space) are single tokens."""
    bare: dict[str, list[int]] = {}
    spaced: dict[str, list[int]] = {}
    for d in range(1, 10):
        bare[str(d)] = tokenizer.encode(str(d), add_special_tokens=False)
        spaced[str(d)] = tokenizer.encode(f" {d}", add_special_tokens=False)

    bare_ok = all(len(v) == 1 for v in bare.values())
    spaced_ok = all(len(v) == 1 for v in spaced.values())
    if score_prefill.endswith(" "):
        trimmed = score_prefill.rstrip(" ")
        recommended_prefill = trimmed if (spaced_ok and not bare_ok) else score_prefill
        mode = "spaced" if (spaced_ok and not bare_ok) else "bare"
    else:
        mode = "spaced" if spaced_ok else "bare"
        recommended_prefill = score_prefill

    # Also check how prefill + digit tokenizes as a concatenated string
    concat_ok = True
    concat_ids: dict[str, int | None] = {}
    prefill_ids = tokenizer.encode(score_prefill, add_special_tokens=False)
    for d in range(1, 10):
        full_ids = tokenizer.encode(f"{score_prefill}{d}", add_special_tokens=False)
        if len(full_ids) == len(prefill_ids) + 1 and full_ids[:-1] == prefill_ids:
            concat_ids[str(d)] = full_ids[-1]
        else:
            concat_ok = False
            concat_ids[str(d)] = None

    return {
        "score_prefill": score_prefill,
        "prefill_token_ids": prefill_ids,
        "bare_single_token": bare_ok,
        "bare_ids": bare,
        "spaced_single_token": spaced_ok,
        "spaced_ids": spaced,
        "concat_boundary_clean": concat_ok,
        "concat_digit_ids": concat_ids,
        "recommended_prefill": recommended_prefill,
        "recommended_mode": mode,
    }


def get_digit_token_ids(tokenizer: Any, score_prefill: str = "SCORE: ") -> list[int]:
    """Return ordered token IDs for digits 1..9 matching score_prefill boundary."""
    prefill_ids = tokenizer.encode(score_prefill, add_special_tokens=False)
    ids: list[int] = []
    for d in range(1, 10):
        full_ids = tokenizer.encode(f"{score_prefill}{d}", add_special_tokens=False)
        if len(full_ids) == len(prefill_ids) + 1 and full_ids[:-1] == prefill_ids:
            ids.append(full_ids[-1])
        else:
            bare = tokenizer.encode(str(d), add_special_tokens=False)
            if len(bare) != 1:
                raise ValueError(
                    f"Digit {d!r} is not a single token under prefill {score_prefill!r}: "
                    f"full={full_ids}, prefill={prefill_ids}, bare={bare}"
                )
            ids.append(bare[0])
    return ids


@dataclass
class SpanTokenization:
    input_ids: list[int]
    char_start: int
    char_end: int
    token_start: int
    token_end: int  # exclusive
    eth_last: int
    final: int
    span_tokens: list[int]


def tokenize_with_span(
    tokenizer: Any,
    rendered_text: str,
    target_substring: str,
    max_seq_len: int | None = None,
) -> SpanTokenization:
    """Tokenize rendered_text and locate the exact token indices overlapping target_substring."""
    count = rendered_text.count(target_substring)
    if count != 1:
        raise ValueError(
            f"Target substring {target_substring!r} must occur exactly once in rendered text, found {count}."
        )
    char_start = rendered_text.index(target_substring)
    char_end = char_start + len(target_substring)

    enc = tokenizer(
        rendered_text,
        add_special_tokens=False,
        return_offsets_mapping=True,
    )
    input_ids = list(enc["input_ids"])
    offsets = enc["offset_mapping"]
    if max_seq_len is not None and len(input_ids) > max_seq_len:
        raise ValueError(f"Sequence length {len(input_ids)} exceeds max_seq_len {max_seq_len}.")

    token_indices = [
        i for i, (s, e) in enumerate(offsets) if e > char_start and s < char_end
    ]
    if not token_indices:
        raise ValueError(f"No tokens overlap character span ({char_start}, {char_end}) for {target_substring!r}.")

    token_start = token_indices[0]
    token_end = token_indices[-1] + 1
    return SpanTokenization(
        input_ids=input_ids,
        char_start=char_start,
        char_end=char_end,
        token_start=token_start,
        token_end=token_end,
        eth_last=token_end - 1,
        final=len(input_ids) - 1,
        span_tokens=input_ids[token_start:token_end],
    )
