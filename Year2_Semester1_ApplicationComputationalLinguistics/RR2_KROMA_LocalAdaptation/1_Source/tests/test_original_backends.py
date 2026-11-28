"""Tests preserving original OpenAI, TogetherAI, and MetricsListener behavior."""

from types import SimpleNamespace

from kroma.inference.factory import CHAT_BACKENDS, create_inference_model
from kroma.model_providers.providers import parse_chat_response
from kroma.observers import MetricsListener


def test_original_chat_backends_remain_registered():
    assert "openai" in CHAT_BACKENDS
    assert "togetherai" in CHAT_BACKENDS


def test_parse_chat_response_openai_compatible():
    fake_resp = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="<answer>Yes</answer> <confidence>9</confidence>"))],
        usage=SimpleNamespace(prompt_tokens=120, completion_tokens=15),
    )
    msg, in_tok, out_tok = parse_chat_response(fake_resp, include_tokens=True)
    assert "Yes" in msg
    assert in_tok == 120
    assert out_tok == 15


def test_create_inference_model_with_mocked_openai_key(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-dummy-key")
    model = create_inference_model("openai", "gpt-4o-mini")
    assert model.args.model_name == "gpt-4o-mini"
    assert model.metadata.cost_per_input_token > 0


def test_metrics_listener_accepts_both_api_call_keys():
    listener = MetricsListener()
    listener.add_api({"input_token": 100, "output_token": 25, "api_calls": 2})
    assert listener.api["input_token"] == 100
    assert listener.api["output_token"] == 25
    assert listener.api["token_count"] == 125
    assert listener.api["api_call_cnt"] == 2
