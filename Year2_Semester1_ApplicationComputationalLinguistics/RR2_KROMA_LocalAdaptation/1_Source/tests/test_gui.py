"""Automated tests for the minimal local KROMA demonstration GUI."""

from __future__ import annotations

import importlib
import json
import threading
import time
from pathlib import Path
from unittest.mock import patch

import requests

gui_app = importlib.import_module("1_Source.gui.app")
meta_mod = importlib.import_module("1_Source.adapters.ollama.metadata")
proto_tests = importlib.import_module("1_Source.tests.test_protocol_integrity")


def _sample_models():
    return [
        {
            "name": "qwen2.5:3b",
            "parameter_count": 3_085_938_688,
            "parameter_size_label": "3.1B",
            "capabilities": ["completion"],
            "is_embedding_only": False,
            "eligible_under_4b": True,
            "eligibility_note": "ok",
        },
        {
            "name": "qwen3.5:4b",
            "parameter_count": 4_538_986_496,
            "parameter_size_label": "4.5B",
            "capabilities": ["completion"],
            "is_embedding_only": False,
            "eligible_under_4b": False,
            "eligibility_note": "exceeds 4B",
        },
    ]


def test_gui_minimal_visual_style_and_state(tmp_path):
    ctrl = gui_app.GuiController(
        temporal_root=tmp_path / "temp",
        build_root=tmp_path / "build",
    )
    server, _ = gui_app.create_gui_server(host="127.0.0.1", port=0, controller=ctrl)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        html = requests.get(f"http://127.0.0.1:{port}/", timeout=5).text
        assert "background: #ffffff;" in html
        assert "color: #000000;" in html
        assert "Run Matching" in html
        assert "Export CSV" in html
        assert "UNCERTAIN — REQUIRES REVIEW" in html
        assert "formatDecision" in html
        assert "reason-details" in html
        assert "Candidate-Pruned" in html
        assert "all 30 pairs evaluated" not in html
        assert ".slice(0, 140)" not in html
        assert "fixed_reference — 0 calibration pairs" in html

        assert gui_app.format_decision_label({"status": "accepted", "pred_relation": 1}) == "MATCH"
        assert gui_app.format_decision_label({"status": "rejected", "pred_relation": 0}) == "NO MATCH"
        assert (
            gui_app.format_decision_label({"status": "uncertain", "pred_relation": 0})
            == "UNCERTAIN — REQUIRES REVIEW"
        )
        assert (
            gui_app.format_decision_label({"status": "pruned_by_candidate_filter", "pred_relation": 0})
            == "PRUNED (NOT EVALUATED)"
        )

        with (
            patch.object(gui_app, "check_ollama_health", return_value=True),
            patch.object(gui_app, "list_verified_local_models", return_value=_sample_models()),
        ):
            st = requests.get(f"http://127.0.0.1:{port}/api/state", timeout=5).json()
            assert st["ollama_healthy"] is True
            assert len(st["models"]) == 2
            assert any(d["name"] == "deterministic_bio_mini" for d in st["datasets"])
    finally:
        server.shutdown()
        server.server_close()


def test_gui_rejects_above_4b_offline_missing_and_executes_pipeline(tmp_path):
    def _fake_pipeline_factory(cfg, progress_callback=None):
        pipeline_mod = importlib.import_module("1_Source.application.local_pipeline")
        return pipeline_mod.LocalKromaPipeline(
            cfg,
            llm_model_override=proto_tests._RecordingDeterministicLLM(),
            embed_model_override=proto_tests._DeterministicLexicalEmbedder(),
            progress_callback=progress_callback,
        )

    ctrl = gui_app.GuiController(
        temporal_root=tmp_path / "gui_temp",
        build_root=tmp_path / "gui_build",
        cache_dir=tmp_path / "emb_cache",
        pipeline_factory=_fake_pipeline_factory,
    )
    server, _ = gui_app.create_gui_server(host="127.0.0.1", port=0, controller=ctrl)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{port}"
    try:
        # 1. Reject when Ollama unavailable
        with patch.object(gui_app, "check_ollama_health", return_value=False):
            r = requests.post(
                f"{base}/api/run",
                json={"model": "qwen2.5:3b", "dataset": "deterministic_bio_mini"},
                timeout=5,
            )
            assert r.status_code == 503

        # 2. Reject >4B model
        over_meta = meta_mod.OllamaModelMetadata(
            name="qwen3.5:4b", parameter_count=4_538_986_496, parameter_size_label="4.5B",
            family="qwen3_5", quantization="Q4", context_length=8192, format="gguf",
            capabilities=("completion",),
        )
        with (
            patch.object(gui_app, "check_ollama_health", return_value=True),
            patch.object(gui_app, "fetch_ollama_model_metadata", return_value=over_meta),
        ):
            r = requests.post(
                f"{base}/api/run",
                json={"model": "qwen3.5:4b", "dataset": "deterministic_bio_mini"},
                timeout=5,
            )
            assert r.status_code == 400
            assert "exceeds" in r.json()["error"]

        # 3. Reject missing dataset
        ok_meta = meta_mod.OllamaModelMetadata(
            name="qwen2.5:3b", parameter_count=3_085_938_688, parameter_size_label="3.1B",
            family="qwen2", quantization="Q4_K_M", context_length=32768, format="gguf",
            capabilities=("completion",),
        )
        with (
            patch.object(gui_app, "check_ollama_health", return_value=True),
            patch.object(gui_app, "fetch_ollama_model_metadata", return_value=ok_meta),
        ):
            r = requests.post(
                f"{base}/api/run",
                json={"model": "qwen2.5:3b", "dataset": "nonexistent_dataset"},
                timeout=5,
            )
            assert r.status_code == 400

        # 4. Run end-to-end via LocalKromaPipeline and export CSV
        with (
            patch.object(gui_app, "check_ollama_health", return_value=True),
            patch.object(gui_app, "fetch_ollama_model_metadata", return_value=ok_meta),
        ):
            r = requests.post(
                f"{base}/api/run",
                json={
                    "model": "qwen2.5:3b",
                    "dataset": "deterministic_bio_mini",
                    "enable_knowledge_retrieval": True,
                    "enable_refinement": True,
                    "confidence_threshold": 8.0,
                },
                timeout=5,
            )
            assert r.status_code == 202

        deadline = time.time() + 15.0
        job = {}
        while time.time() < deadline:
            job = requests.get(f"{base}/api/status", timeout=5).json()
            if not job["running"]:
                break
            time.sleep(0.1)

        assert job["status"] == "Completed", job
        res = job["result"]
        assert res["dataset"] == "deterministic_bio_mini"
        assert Path(res["artifacts"]["predictions"]).exists()
        assert Path(res["artifacts"]["metrics"]).exists()

        csv_resp = requests.get(f"{base}/api/export/{res['experiment_id']}.csv", timeout=5)
        assert csv_resp.status_code == 200
        assert "source_label,target,target_label,pred_relation" in csv_resp.text
        assert "decision" in csv_resp.text.splitlines()[0]
        assert "UNCERTAIN — REQUIRES REVIEW" in csv_resp.text or "MATCH" in csv_resp.text
    finally:
        server.shutdown()
        server.server_close()


def test_gui_restored_kroma_default_xml_and_fixed_threshold(tmp_path):
    restored_tests = importlib.import_module("1_Source.tests.test_restored_methodology")
    ok_meta = meta_mod.OllamaModelMetadata(
        name="qwen2.5:3b", parameter_count=3_085_938_688, parameter_size_label="3.1B",
        family="qwen2", quantization="Q4_K_M", context_length=32768, format="gguf",
        capabilities=("completion",),
    )

    def _xml_pipeline_factory(cfg, progress_callback=None):
        pipeline_mod = importlib.import_module("1_Source.application.local_pipeline")
        return pipeline_mod.LocalKromaPipeline(
            cfg,
            llm_model_override=restored_tests._XmlMockLLM(),
            embed_model_override=proto_tests._DeterministicLexicalEmbedder(),
            progress_callback=progress_callback,
        )

    ctrl = gui_app.GuiController(
        temporal_root=tmp_path / "gui_temp2",
        build_root=tmp_path / "gui_build2",
        cache_dir=tmp_path / "emb_cache2",
        pipeline_factory=_xml_pipeline_factory,
    )
    server, _ = gui_app.create_gui_server(host="127.0.0.1", port=0, controller=ctrl)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{port}"
    try:
        with (
            patch.object(gui_app, "check_ollama_health", return_value=True),
            patch.object(gui_app, "fetch_ollama_model_metadata", return_value=ok_meta),
        ):
            r = requests.post(
                f"{base}/api/run",
                json={"model": "qwen2.5:3b", "dataset": "deterministic_bio_mini"},
                timeout=5,
            )
            assert r.status_code == 202
        deadline = time.time() + 15.0
        job = {}
        while time.time() < deadline:
            job = requests.get(f"{base}/api/status", timeout=5).json()
            if not job["running"]:
                break
            time.sleep(0.1)
        assert job["status"] == "Completed", job
        res = job["result"]
        metrics = json.loads(Path(res["artifacts"]["metrics"]).read_text(encoding="utf-8"))
        assert metrics["confidence_threshold"] == 8.5
        assert metrics["provenance"]["benchmark_protocol"] == "kroma_original"
        preds = [json.loads(ln) for ln in Path(res["artifacts"]["predictions"]).read_text(encoding="utf-8").splitlines() if ln.strip()]
        labels = {gui_app.format_decision_label(p) for p in preds}
        assert labels & {"MATCH", "NO MATCH"}
    finally:
        server.shutdown()
        server.server_close()
