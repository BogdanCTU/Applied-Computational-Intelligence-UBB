"""Unit tests for mocked Ollama connectivity, <=4B parameter guard, retries, and BaseModel integration."""

from importlib import import_module
from unittest.mock import MagicMock

import pytest
import requests

ollama_core = import_module("1_Source.core.providers")
CHAT_BACKENDS = ollama_core.CHAT_BACKENDS
create_inference_model = ollama_core.create_inference_model

ollama_mod = import_module("1_Source.adapters.ollama")
meta_mod = import_module("1_Source.adapters.ollama.metadata")
provider_mod = import_module("1_Source.adapters.ollama.provider")


def _fake_response(status_code=200, json_data=None, text=""):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data or {}
    resp.text = text
    return resp


def test_ollama_backend_registered_without_api_key():
    assert "ollama" in CHAT_BACKENDS
    model = create_inference_model("ollama", "qwen2.5:3b", host_url="http://localhost:11434", temperature=0.0)
    assert model.args.model_name == "qwen2.5:3b"
    assert model.args.api_key is None


def test_parameter_limit_rejects_above_4b_and_accepts_under_4b():
    ok_meta = meta_mod.OllamaModelMetadata(
        name="qwen2.5:3b",
        parameter_count=3_085_938_688,
        parameter_size_label="3.1B",
        family="qwen2",
        quantization="Q4_K_M",
        context_length=32768,
        format="gguf",
    )
    meta_mod.verify_model_parameter_limit(ok_meta, max_parameters=4_000_000_000)

    over_meta = meta_mod.OllamaModelMetadata(
        name="qwen3.5:4b",
        parameter_count=4_538_986_496,
        parameter_size_label="4.5B",
        family="qwen3_5",
        quantization="nvfp4",
        context_length=262144,
        format="safetensors",
    )
    with pytest.raises(meta_mod.ModelParameterLimitError):
        meta_mod.verify_model_parameter_limit(over_meta, max_parameters=4_000_000_000)

    unknown_meta = meta_mod.OllamaModelMetadata(
        name="mystery:latest",
        parameter_count=None,
        parameter_size_label="unknown",
        family="unknown",
        quantization="unknown",
        context_length=None,
        format="unknown",
    )
    with pytest.raises(meta_mod.ModelParameterLimitError):
        meta_mod.verify_model_parameter_limit(unknown_meta, max_parameters=4_000_000_000, require_known=True)


def test_ollama_provider_retries_transient_timeout_and_parses_tokens():
    session = MagicMock()
    session.post.side_effect = [
        # /api/show
        _fake_response(
            200,
            {
                "details": {"parameter_size": "3.1B", "family": "qwen2", "quantization_level": "Q4_K_M", "format": "gguf"},
                "model_info": {"general.parameter_count": 3_085_938_688, "qwen2.context_length": 32768},
                "capabilities": ["completion"],
            },
        ),
        # /api/chat first attempt times out
        requests.Timeout("read timed out"),
        # /api/chat second attempt succeeds
        _fake_response(
            200,
            {
                "message": {"role": "assistant", "content": '{"answer":"YES","confidence":9,"reason":"Same entity."}'},
                "prompt_eval_count": 110,
                "eval_count": 22,
                "total_duration": 120_000_000,
            },
        ),
    ]
    session.get.return_value = _fake_response(200, {"models": [{"name": "qwen2.5:3b", "digest": "abc"}]})

    provider = provider_mod.OllamaChatProvider(
        endpoint="http://localhost:11434",
        max_retries=3,
        backoff_seconds=0.0,
        session=session,
    )
    raw = provider.create_completion(
        model="qwen2.5:3b",
        messages=[{"role": "system", "content": "s"}, {"role": "user", "content": "u"}],
        temperature=0.0,
    )
    content, in_tok, out_tok = provider.parse_response(raw, include_tokens=True)
    assert '"YES"' in content
    assert in_tok == 110
    assert out_tok == 22


def test_ollama_connection_error_raises_cleanly(monkeypatch):
    def _boom(*args, **kwargs):
        raise requests.ConnectionError("connection refused")

    monkeypatch.setattr(requests, "post", _boom)
    with pytest.raises(meta_mod.OllamaConnectionError):
        meta_mod.fetch_ollama_model_metadata("qwen2.5:3b", endpoint="http://localhost:11434")
