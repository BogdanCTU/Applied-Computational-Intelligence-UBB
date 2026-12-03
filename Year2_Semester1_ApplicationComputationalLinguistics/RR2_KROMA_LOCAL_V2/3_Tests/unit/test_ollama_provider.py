"""Unit tests for OllamaProvider, the 4B limit check, retries, and token counts."""

import pytest
import requests

from kroma.model_providers.ollama_provider import (
    ModelEligibilityError,
    OllamaProvider,
    check_ollama_health,
    inspect_ollama_model,
    list_ollama_models,
)


class _DummyResponse:
    def __init__(self, status_code=200, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload or {}
        self.text = text

    @property
    def ok(self):
        return 200 <= self.status_code < 400

    def raise_for_status(self):
        if not self.ok:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def json(self):
        return self._payload


def test_ollama_rejects_over_4b_even_if_tagged_4b(monkeypatch):
    def fake_post(url, json=None, timeout=10):
        return _DummyResponse(
            200,
            {
                "capabilities": ["completion", "thinking"],
                "details": {"parameter_size": "4.5B", "family": "qwen3_5"},
                "model_info": {"general.parameter_count": 4_538_986_496, "general.architecture": "qwen3_5"},
            },
        )

    monkeypatch.setattr(requests, "post", fake_post)
    info = inspect_ollama_model("qwen3.5:4b", base_url="http://localhost:11434")
    assert info.eligible is False
    assert "4,000,000,000" in info.rejection_reason

    with pytest.raises(ModelEligibilityError):
        OllamaProvider("qwen3.5:4b", verify_on_init=True)


def test_ollama_rejects_unverifiable_parameter_count(monkeypatch):
    def fake_post(url, json=None, timeout=10):
        return _DummyResponse(
            200,
            {
                "capabilities": ["completion"],
                "details": {"parameter_size": "3B"},  # Do not trust the model tag name alone
                "model_info": {"general.architecture": "unknown"},
            },
        )

    monkeypatch.setattr(requests, "post", fake_post)
    info = inspect_ollama_model("mystery:3b", base_url="http://localhost:11434")
    assert info.eligible is False
    assert "cannot be verified" in info.rejection_reason.lower()


def test_ollama_rejects_embedding_only_model(monkeypatch):
    def fake_post(url, json=None, timeout=10):
        return _DummyResponse(
            200,
            {
                "capabilities": ["embedding"],
                "details": {"parameter_size": "137M"},
                "model_info": {"general.parameter_count": 136_727_040},
            },
        )

    monkeypatch.setattr(requests, "post", fake_post)
    info = inspect_ollama_model("nomic-embed-text:latest", base_url="http://localhost:11434")
    assert info.eligible is False
    assert "embedding-only" in info.rejection_reason.lower()


def test_ollama_accepts_verified_sub_4b_and_parses_tokens(monkeypatch):
    def fake_get(url, timeout=10):
        if url.endswith("/api/tags"):
            return _DummyResponse(200, {"models": [{"name": "qwen2.5:3b", "size": 1929912432}]})
        return _DummyResponse(200, {"version": "0.40.19"})

    def fake_post(url, json=None, timeout=10):
        if url.endswith("/api/show"):
            return _DummyResponse(
                200,
                {
                    "capabilities": ["completion", "tools"],
                    "details": {"parameter_size": "3.1B", "quantization_level": "Q4_K_M", "format": "gguf"},
                    "model_info": {
                        "general.parameter_count": 3_085_938_688,
                        "general.architecture": "qwen2",
                        "qwen2.context_length": 32768,
                    },
                },
            )
        assert "format" not in json  # Do not force JSON output mode
        return _DummyResponse(
            200,
            {
                "message": {"content": "<answer>Yes</answer>\n<confidence>9</confidence>"},
                "prompt_eval_count": 120,
                "eval_count": 14,
            },
        )

    monkeypatch.setattr(requests, "get", fake_get)
    monkeypatch.setattr(requests, "post", fake_post)

    health = check_ollama_health()
    assert health["ok"] is True
    eligible, rejected = list_ollama_models()
    assert [m.name for m in eligible] == ["qwen2.5:3b"]
    assert rejected == []

    provider = OllamaProvider("qwen2.5:3b")
    raw = provider.create_completion("qwen2.5:3b", [{"role": "user", "content": "hi"}], 0.3, 128)
    msg, in_tok, out_tok = provider.parse_response(raw, include_tokens=True)
    assert "<answer>Yes</answer>" in msg
    assert in_tok == 120 and out_tok == 14
