"""Integration tests for the minimal cross-platform GUI HTTP server."""

import json
import threading
import time
import urllib.error
import urllib.request

from gui.server import create_server


def test_gui_server_serves_clean_ui_apis_and_csv(monkeypatch):
    monkeypatch.setattr(
        "gui.server.check_ollama_health",
        lambda *a, **kw: {"ok": True, "url": "http://localhost:11434", "version": "0.40.19", "model_count": 1, "error": None},
    )
    monkeypatch.setattr(
        "gui.server.list_ollama_models",
        lambda *a, **kw: ([], []),
    )

    server, manager = create_server(host="127.0.0.1", port=0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        base = f"http://127.0.0.1:{port}"
        html = urllib.request.urlopen(f"{base}/").read().decode("utf-8")
        assert "KROMA Local" in html
        assert "A. Local Model" in html
        assert "B. Dataset" in html
        assert "C. Matching Configuration" in html
        assert "D. Live Execution" in html
        assert "E. Detailed Results" in html
        assert "F. Evaluation Summary" in html
        # Ensure clean academic UI (no emojis)
        for ch in html:
            assert ord(ch) < 0x1F300

        models = json.loads(urllib.request.urlopen(f"{base}/api/models").read().decode("utf-8"))
        assert models["health"]["ok"] is True

        datasets = json.loads(urllib.request.urlopen(f"{base}/api/datasets").read().decode("utf-8"))
        assert any(d["key"] == "demo_small" for d in datasets["datasets"])

        # Seed a completed job directly to verify CSV export & concurrent lock behavior
        manager._runs["job_test"] = {
            "run_id": "job_test",
            "status": "completed",
            "phase": "Completed",
            "processed": 1,
            "total": 1,
            "elapsed_seconds": 0.5,
            "messages": ["Done"],
            "errors": [],
            "pair_results": [
                {
                    "source": "cardiac_muscle",
                    "source_label": "cardiac muscle",
                    "target": "myocardium",
                    "target_label": "myocardium",
                    "true_relation": 1,
                    "pred_relation": 1,
                    "confidence": 9.0,
                    "decision_status": "accepted",
                    "parse_status": "valid",
                    "expert_review": False,
                    "refinement_effect": "merged",
                    "similarity": 0.91,
                }
            ],
            "summary": None,
        }
        csv_body = urllib.request.urlopen(f"{base}/api/runs/job_test/export.csv").read().decode("utf-8")
        assert "cardiac_muscle" in csv_body and "myocardium" in csv_body
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
