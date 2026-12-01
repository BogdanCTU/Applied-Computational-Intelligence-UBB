"""Integration tests for full MatchingRun order, ablations, debate, resume, and strict offline execution."""

from pathlib import Path
import socket
from types import SimpleNamespace

import numpy as np
import pytest

from kroma.pipeline import MatchingRun


class _FakeEmbedder:
    def encode(self, texts):
        vecs = []
        for t in texts:
            rng = np.random.RandomState(abs(hash(t)) % (2**31))
            vecs.append(rng.randn(768).astype("float32").tolist())
        return vecs


class _FakeChatModel:
    def __init__(self, label="mock"):
        self.label = label
        self.calls = 0

    def generate(self, system_prompt, prompt, include_tokens=True, truncate=False):
        self.calls += 1
        # Deterministic reply based on presence of matching pair concepts
        is_match = (
            ("cardiac" in prompt and "myocardium" in prompt)
            or ("cerebrum" in prompt and "telencephalon" in prompt)
            or ("hepatic" in prompt and "common" in prompt)
            or ("renal cortex" in prompt and "kidney cortex" in prompt)
            or ("pulmonary vein" in prompt and "lung vein" in prompt)
            or ("femur" in prompt and "thigh bone" in prompt)
        )
        ans = "Yes" if is_match else "No"
        resp = f"<answer>{ans}</answer>\n<confidence>9</confidence>"
        return (resp, 150, 12) if include_tokens else resp


def _make_args(**overrides):
    base = dict(
        method_config=None,
        llm=None,
        dataset="demo_small",
        model="qwen2.5:3b",
        backend="ollama",
        ollama_url="http://localhost:11434",
        size="full",
        max_pairs=4,
        confidence_threshold=8.5,
        enable_knowledge_retrieval=True,
        enable_refinement=True,
        no_knowledge_retrieval=False,
        no_refinement=False,
        no_resume=True,
        online_kb=False,
        n_shot=2,
        temperature=0.3,
        context_length=4096,
        max_tokens=256,
        timeout=30,
        reasoning=False,
        baseline=False,
        active_learning=False,
        compare_models=False,
        bisim=False,
        debate=False,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


@pytest.fixture(autouse=True)
def _isolate_cache_and_build(monkeypatch, tmp_path):
    """Prevent mocked tests from writing fake embeddings or results into workspace dirs."""
    monkeypatch.setattr("kroma.paths.embeddings_cache_dir", lambda: tmp_path / "embeddings")
    monkeypatch.setattr("kroma.paths.checkpoints_dir", lambda: tmp_path / "checkpoints")
    monkeypatch.setattr("kroma.paths.results_dir", lambda: tmp_path / "results")
    monkeypatch.setattr("kroma.paths.predictions_dir", lambda: tmp_path / "predictions")
    monkeypatch.setattr("kroma.paths.metrics_dir", lambda: tmp_path / "metrics")
    monkeypatch.setattr("kroma.paths.reviews_dir", lambda: tmp_path / "reviews")
    monkeypatch.setattr("kroma.pipeline.results_dir", lambda: tmp_path / "results")
    monkeypatch.setattr("kroma.pipeline.predictions_dir", lambda: tmp_path / "predictions")
    monkeypatch.setattr("kroma.pipeline.metrics_dir", lambda: tmp_path / "metrics")
    monkeypatch.setattr("kroma.utils.file.checkpoints_dir", lambda: tmp_path / "checkpoints")
    monkeypatch.setattr("kroma.utils.file.predictions_dir", lambda: tmp_path / "predictions")
    monkeypatch.setattr("kroma.repository.reviews_dir", lambda: tmp_path / "reviews")
    for sub in ("embeddings", "checkpoints", "results", "predictions", "metrics", "reviews"):
        (tmp_path / sub).mkdir(parents=True, exist_ok=True)


def test_matching_run_pipeline_order_and_offline_isolation(monkeypatch):
    # Block all non-localhost TCP connections to verify strict offline execution
    real_create_conn = socket.create_connection

    def guarded_connection(address, *args, **kwargs):
        host = address[0]
        if host not in ("127.0.0.1", "localhost", "::1"):
            raise RuntimeError(f"Blocked external network call during offline run: {address}")
        return real_create_conn(address, *args, **kwargs)

    monkeypatch.setattr(socket, "create_connection", guarded_connection)
    monkeypatch.setattr("kroma.pipeline.create_embedding_model", lambda *a, **kw: _FakeEmbedder())
    monkeypatch.setattr(
        "kroma.pipeline.verify_eligible_model",
        lambda name, **kw: SimpleNamespace(to_dict=lambda: {"name": name, "parameter_count": 3_085_938_688, "eligible": True}),
    )
    monkeypatch.setattr("kroma.agents.factory.create_inference_model", lambda *a, **kw: _FakeChatModel())

    phases = []
    runner = MatchingRun(
        _make_args(),
        progress_callback=lambda evt: phases.append(evt["phase"]) if evt["phase"] not in phases else None,
    )
    summary = runner.execute()

    assert phases[0] == "Loading configuration"
    assert "Loading dataset" in phases
    assert "Refining concept graph" in phases
    assert "Generating embeddings" in phases
    assert "Scoring candidate pairs" in phases
    assert phases[-1] == "Completed"

    assert summary["metrics"]["total_pairs"] == 4
    assert summary["api_metrics"]["api_call_cnt"] == 4
    assert Path(summary["artifacts"]["summary"]).exists()
    assert Path(summary["artifacts"]["predictions"]).exists()
    assert Path(summary["artifacts"]["metrics"]).exists()


def test_matching_run_ablations_and_debate_mode(monkeypatch):
    monkeypatch.setattr("kroma.pipeline.create_embedding_model", lambda *a, **kw: _FakeEmbedder())
    monkeypatch.setattr(
        "kroma.pipeline.verify_eligible_model",
        lambda name, **kw: SimpleNamespace(to_dict=lambda: {"name": name, "parameter_count": 3_085_938_688, "eligible": True}),
    )
    monkeypatch.setattr("kroma.agents.factory.create_inference_model", lambda *a, **kw: _FakeChatModel())

    # No knowledge retrieval & no refinement ablation
    ablation = MatchingRun(
        _make_args(no_knowledge_retrieval=True, no_refinement=True, max_pairs=2)
    ).execute()
    assert ablation["enable_knowledge_retrieval"] is False
    assert ablation["enable_refinement"] is False
    assert ablation["timings"]["offline_refinement"] == 0.0
    assert ablation["timings"]["online_refinement"] == 0.0

    # Debate mode (2 agents x 3 rounds x 2 pairs = 12 LLM calls)
    debate_out = MatchingRun(
        _make_args(
            method_config="kroma_scibert_demo_small_debate_2A_3R",
            llm="ollama/debate",
            model=None,
            debate=True,
            max_pairs=2,
        )
    ).execute()
    assert debate_out["api_metrics"]["api_call_cnt"] == 12
