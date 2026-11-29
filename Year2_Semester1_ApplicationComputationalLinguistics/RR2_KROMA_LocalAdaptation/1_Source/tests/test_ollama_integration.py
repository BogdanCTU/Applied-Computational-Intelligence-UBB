"""Live Ollama integration tests (run when local Ollama server is available)."""

from importlib import import_module

import pytest

core_providers = import_module("1_Source.core.providers")
create_embedding_model = core_providers.create_embedding_model
create_inference_model = core_providers.create_inference_model

ollama_mod = import_module("1_Source.adapters.ollama")
import_module("1_Source.adapters.embeddings")


def _ollama_available() -> bool:
    return ollama_mod.check_ollama_health("http://localhost:11434")


@pytest.mark.integration
def test_live_ollama_metadata_and_4b_guard():
    if not _ollama_available():
        pytest.skip("Local Ollama server not running on http://localhost:11434")

    meta_3b = ollama_mod.fetch_ollama_model_metadata("qwen2.5:3b")
    assert meta_3b.parameter_count is not None and meta_3b.parameter_count <= 4_000_000_000

    meta_45b = ollama_mod.fetch_ollama_model_metadata("qwen3.5:4b")
    assert meta_45b.parameter_count > 4_000_000_000
    with pytest.raises(ollama_mod.ModelParameterLimitError):
        ollama_mod.verify_model_parameter_limit(meta_45b, 4_000_000_000)


@pytest.mark.integration
def test_live_ollama_chat_and_embedding():
    if not _ollama_available():
        pytest.skip("Local Ollama server not running on http://localhost:11434")

    model = create_inference_model(
        "ollama",
        "qwen2.5:3b",
        host_url="http://localhost:11434",
        temperature=0.0,
        max_tokens=256,
    )
    raw, in_tok, out_tok = model.generate(
        "Respond strictly in JSON.",
        'Are Erythrocyte and Red Blood Cell equivalent? Output {"answer":"YES","confidence":9,"reason":"same"}.',
        include_tokens=True,
        truncate=False,
    )
    parsed = ollama_mod.parse_structured_response(raw)
    assert parsed.valid is True
    assert parsed.answer == 1
    assert parsed.confidence is not None and parsed.confidence >= 8.0
    assert in_tok > 0 and out_tok > 0

    emb = create_embedding_model("ollama", "nomic-embed-text:latest", host_url="http://localhost:11434")
    vecs = emb.encode(["Erythrocyte"])
    assert len(vecs) == 1 and len(vecs[0]) > 100
