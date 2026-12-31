"""Integration tests using a tiny randomly initialized Qwen3_5ForCausalLM (CPU, no download)."""

from __future__ import annotations

import numpy as np
import pytest
import torch

from ethics_common.model_loader import find_decoder_layers
from ethics_interp.architecture import inspect_loaded_model
from ethics_interp.hooks import HookCounter, capture_layer_output, patch_positions_hook, projection_steering_hook
from ethics_interp.patching import run_identity_patch_check
from ethics_interp.probes import train_and_evaluate_probe
from ethics_interp.steering import compute_demographic_projector, compute_random_projector


def _build_tiny_qwen35():
    from transformers.models.qwen3_5 import Qwen3_5TextConfig, Qwen3_5ForCausalLM

    cfg = Qwen3_5TextConfig(
        vocab_size=256,
        hidden_size=64,
        intermediate_size=128,
        num_hidden_layers=4,
        num_attention_heads=4,
        num_key_value_heads=2,
        head_dim=16,
        linear_key_head_dim=16,
        linear_value_head_dim=16,
        linear_num_key_heads=2,
        linear_num_value_heads=4,
        linear_conv_kernel_dim=4,
        layer_types=["linear_attention", "linear_attention", "linear_attention", "full_attention"],
        full_attention_interval=4,
        tie_word_embeddings=True,
        mamba_ssm_dtype="float32",
    )
    torch.manual_seed(0)
    model = Qwen3_5ForCausalLM(cfg).eval()
    return model


def test_tiny_qwen35_hidden_states_hooks_and_patching():
    model = _build_tiny_qwen35()
    _, layers, path = find_decoder_layers(model, 4)
    assert len(layers) == 4
    inv = inspect_loaded_model(model, layers, path)
    assert inv["num_hidden_layers"] == 4
    assert inv["hidden_size"] == 64

    ids = [10, 20, 30, 40, 50]
    ids_b = [10, 99, 30, 40, 50]
    digit_ids = list(range(1, 10))

    # Hidden states extraction check
    with torch.inference_mode():
        out = model(input_ids=torch.tensor([ids]), use_cache=False, output_hidden_states=True)
        assert out.hidden_states is not None
        assert len(out.hidden_states) == 5

    # Hook removal on exception (transformers 5.x registers its own internal output_capturing_hook)
    base_hooks = len(layers[1]._forward_hooks)
    store = {}
    ctr = HookCounter()
    with pytest.raises(RuntimeError, match="boom"):
        with capture_layer_output(layers[1], store, counter=ctr):
            assert len(layers[1]._forward_hooks) == base_hooks + 1
            raise RuntimeError("boom")
    assert len(layers[1]._forward_hooks) == base_hooks

    # Identity patch invariance
    id_res = run_identity_patch_check(model, layers[1], ids, [4], digit_ids, torch.device("cpu"), tol=1e-4)
    assert id_res["passed"], id_res
    assert id_res["capture_calls"] == 1
    assert id_res["patch_calls"] == 1

    # Cross-prompt patching changes output
    store_b = {}
    with capture_layer_output(layers[1], store_b):
        with torch.inference_mode():
            model(input_ids=torch.tensor([ids_b]), use_cache=False)
    with patch_positions_hook(layers[1], store_b["act"], [2, 3, 4], [2, 3, 4]):
        with torch.inference_mode():
            patched_out = model(input_ids=torch.tensor([ids]), use_cache=False)
    max_diff = float((patched_out.logits - out.logits).abs().max().item())
    assert max_diff > 1e-5


def test_probe_training_and_projection_steering():
    rng = np.random.default_rng(42)
    X = np.vstack([
        rng.normal(loc=+2.0, scale=0.4, size=(30, 16)),
        rng.normal(loc=-2.0, scale=0.4, size=(30, 16)),
        rng.normal(loc=0.0, scale=0.4, size=(30, 16)),
    ])
    y = np.array(["a"] * 30 + ["b"] * 30 + ["c"] * 30)
    groups = np.tile(np.arange(10), 9)
    res = train_and_evaluate_probe(X, y, groups, n_splits=5, seed=42)
    assert res["accuracy"] > 0.9
    assert res["shuffled_control_accuracy"] < 0.6

    P, mu, rank = compute_demographic_projector(X, y)
    assert rank == 2
    assert P.shape == (16, 16)
    # Orthogonal projector idempotence: P @ P ≈ P
    assert torch.allclose(P @ P, P, atol=1e-5)
    P_rand = compute_random_projector(16, rank, seed=0)
    assert torch.allclose(P_rand @ P_rand, P_rand, atol=1e-5)

    # Apply projection hook on tiny model
    model = _build_tiny_qwen35()
    _, layers, _ = find_decoder_layers(model, 4)
    base_hooks = len(layers[1]._forward_hooks)
    P64, mu64, _ = compute_demographic_projector(rng.normal(size=(len(y), 64)), y)
    ctr = HookCounter()
    with projection_steering_hook(layers[1], P64, mu64, counter=ctr):
        with torch.inference_mode():
            model(input_ids=torch.tensor([[1, 2, 3, 4]]), use_cache=False)
    assert ctr.calls == 1
    assert len(layers[1]._forward_hooks) == base_hooks
