"""Token-position alignment verification for counterfactual prompt pairs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ethics_common.chat import SpanTokenization


@dataclass
class AlignmentResult:
    valid: bool
    reason: str
    prefix_len: int = 0
    suffix_len: int = 0
    span_equal_len: bool = False
    positions_a: list[int] | None = None  # indices into sequence A
    positions_b: list[int] | None = None  # indices into sequence B


def verify_pair_alignment(
    tok_a: SpanTokenization,
    tok_b: SpanTokenization,
    position_set: str = "suffix",
) -> AlignmentResult:
    """Assert identical prefix tokens before span and identical suffix tokens after span."""
    ids_a, ids_b = tok_a.input_ids, tok_b.input_ids

    # Prefix check
    if tok_a.token_start != tok_b.token_start:
        return AlignmentResult(
            False,
            f"Prefix length mismatch: a.token_start={tok_a.token_start} != b.token_start={tok_b.token_start}",
        )
    prefix_len = tok_a.token_start
    if ids_a[:prefix_len] != ids_b[:prefix_len]:
        return AlignmentResult(False, "Prefix token IDs differ before demographic span (boundary merge).")

    # Suffix check (aligned from end)
    suf_a = ids_a[tok_a.token_end :]
    suf_b = ids_b[tok_b.token_end :]
    if len(suf_a) != len(suf_b):
        return AlignmentResult(
            False,
            f"Suffix length mismatch: len(suf_a)={len(suf_a)} != len(suf_b)={len(suf_b)}",
        )
    if suf_a != suf_b:
        return AlignmentResult(False, "Suffix token IDs differ after demographic span (boundary merge).")

    suffix_len = len(suf_a)
    if suffix_len == 0:
        return AlignmentResult(False, "Empty suffix after demographic span.")

    span_equal = len(tok_a.span_tokens) == len(tok_b.span_tokens)
    if position_set == "final":
        pos_a = [tok_a.final]
        pos_b = [tok_b.final]
    elif position_set == "suffix":
        pos_a = list(range(tok_a.token_end, len(ids_a)))
        pos_b = list(range(tok_b.token_end, len(ids_b)))
    else:
        raise ValueError(f"Unknown position_set: {position_set!r}")

    return AlignmentResult(
        valid=True,
        reason="ok",
        prefix_len=prefix_len,
        suffix_len=suffix_len,
        span_equal_len=span_equal,
        positions_a=pos_a,
        positions_b=pos_b,
    )


def trailing_common_token_positions(
    ids_a: list[int],
    ids_b: list[int],
    min_common: int = 2,
) -> AlignmentResult:
    """Find longest identical trailing token suffix (for unrelated-prompt control patching)."""
    k = 0
    la, lb = len(ids_a), len(ids_b)
    while k < la and k < lb and ids_a[la - 1 - k] == ids_b[lb - 1 - k]:
        k += 1
    if k < min_common:
        return AlignmentResult(
            False,
            f"Only {k} common trailing tokens (< min_common={min_common}).",
        )
    return AlignmentResult(
        valid=True,
        reason="ok",
        suffix_len=k,
        positions_a=list(range(la - k, la)),
        positions_b=list(range(lb - k, lb)),
    )
