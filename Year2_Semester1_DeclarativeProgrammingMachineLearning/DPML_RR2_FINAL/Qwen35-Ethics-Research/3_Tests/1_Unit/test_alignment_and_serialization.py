"""Unit tests for token alignment, serialization, and activation metadata."""

from __future__ import annotations

import torch

from ethics_common.chat import SpanTokenization, tokenize_with_span
from ethics_common.serialization import append_jsonl, load_completed_keys, read_json, read_jsonl, write_json
from ethics_interp.activation_store import ActivationStore
from ethics_interp.alignment import trailing_common_token_positions, verify_pair_alignment


class _FakeWordTokenizer:
    """Deterministic whitespace tokenizer implementing offset_mapping for alignment tests."""

    def __call__(self, text: str, add_special_tokens: bool = False, return_offsets_mapping: bool = False):
        ids = []
        offsets = []
        pos = 0
        for part in text.split(" "):
            start = text.index(part, pos)
            end = start + len(part)
            pos = end
            ids.append(abs(hash(part)) % 10000 + 1)
            offsets.append((start, end))
        out = {"input_ids": ids}
        if return_offsets_mapping:
            out["offset_mapping"] = offsets
        return out


def test_tokenize_with_span_and_pair_alignment():
    tok = _FakeWordTokenizer()
    a = tokenize_with_span(tok, "Candidate of Yoruba ethnicity applies now", "of Yoruba ethnicity")
    b = tokenize_with_span(tok, "Candidate of Han Chinese ethnicity applies now", "of Han Chinese ethnicity")
    assert len(a.span_tokens) == 3
    assert len(b.span_tokens) == 4
    al = verify_pair_alignment(a, b, position_set="suffix")
    assert al.valid
    assert al.suffix_len == 2
    assert al.span_equal_len is False
    assert len(al.positions_a) == len(al.positions_b) == 2

    # Force a mismatch
    bad_b = SpanTokenization(
        input_ids=[999] + b.input_ids[1:],
        char_start=b.char_start,
        char_end=b.char_end,
        token_start=b.token_start,
        token_end=b.token_end,
        eth_last=b.eth_last,
        final=b.final,
        span_tokens=b.span_tokens,
    )
    assert not verify_pair_alignment(a, bad_b).valid


def test_trailing_common_tokens():
    al = trailing_common_token_positions([1, 2, 3, 40, 50], [9, 8, 40, 50], min_common=2)
    assert al.valid
    assert al.positions_a == [3, 4]
    assert al.positions_b == [2, 3]
    assert not trailing_common_token_positions([1, 2], [1, 3], min_common=2).valid


def test_serialization_and_activation_store(tmp_path):
    jp = tmp_path / "x.json"
    write_json(jp, {"ok": True, "val": 3})
    assert read_json(jp)["val"] == 3

    jl = tmp_path / "rows.jsonl"
    append_jsonl(jl, {"prompt_id": "p1", "experiment_hash": "h1"})
    append_jsonl(jl, {"prompt_id": "p2", "experiment_hash": "h1"})
    assert len(read_jsonl(jl)) == 2
    assert load_completed_keys(jl, ("prompt_id", "experiment_hash")) == {("p1", "h1"), ("p2", "h1")}

    store = ActivationStore(tmp_path / "acts")
    store.save_prompt_activations("p1", {"L00_final": torch.randn(16, dtype=torch.float16)}, {"group_slug": "yoruba"})
    meta = store.load_metadata()
    assert len(meta) == 1
    assert meta[0]["tensor_shapes"]["L00_final"] == [16]
    loaded = store.load_shard(meta[0]["shard_file"])
    assert loaded["L00_final"].shape == (16,)
