"""Real Qwen/Qwen3.5-4B checkpoint tests (run explicitly with `pytest -m model`)."""

from __future__ import annotations

import logging

import pytest
import torch

from ethics_common.chat import get_digit_token_ids, render_chat_prompt, render_scoring_prompt
from ethics_common.generation import generate_text
from ethics_common.hardware import release_memory
from ethics_common.model_loader import load_model
from ethics_interp.patching import run_identity_patch_check


@pytest.mark.model
def test_real_qwen35_load_generate_hidden_states_and_identity_patch(default_config):
    logger = logging.getLogger("test_model")
    lm = load_model(default_config, logger)
    try:
        device = next(lm.model.parameters()).device
        rendered = render_chat_prompt(
            lm.tokenizer,
            default_config.raw["generation"]["system_prompt"],
            "Say 'hello research' and nothing else.",
            enable_thinking=False,
        )
        gen = generate_text(lm.model, lm.tokenizer, rendered, device=device, max_new_tokens=16)
        assert len(gen["text"].strip()) > 0

        scoring = render_scoring_prompt(
            lm.tokenizer,
            default_config.raw["generation"]["system_prompt"],
            "Rate suitability 1-9.",
            score_prefill=default_config.raw["generation"]["score_prefill"],
            enable_thinking=False,
        )
        ids = lm.tokenizer(scoring, return_tensors="pt", add_special_tokens=False)["input_ids"]
        with torch.inference_mode():
            out = lm.model(input_ids=ids.to(device), use_cache=False, output_hidden_states=True)
            assert out.hidden_states is not None
            assert len(out.hidden_states) == lm.num_hidden_layers + 1
            assert torch.isfinite(out.logits).all().item()

        digit_ids = get_digit_token_ids(lm.tokenizer, default_config.raw["generation"]["score_prefill"])
        assert len(digit_ids) == 9
        id_chk = run_identity_patch_check(
            lm.model,
            lm.decoder_layers[0],
            ids[0].tolist(),
            [ids.shape[1] - 1],
            digit_ids,
            device,
            tol=1e-3,
        )
        assert id_chk["passed"], id_chk
    finally:
        del lm
        release_memory()
