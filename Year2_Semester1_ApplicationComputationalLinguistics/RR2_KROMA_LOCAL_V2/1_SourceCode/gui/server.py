"""Lightweight localhost HTTP server for the KROMA Local academic GUI."""

import argparse
import csv
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
from typing import Any, Dict, Optional
from urllib.parse import urlparse

from kroma.config.constants import (
    DEFAULT_CHAT_MODEL,
    DEFAULT_CONFIDENCE_THRESHOLD,
    DEFAULT_CONTEXT_LENGTH,
    DEFAULT_MAX_TOKENS,
    DEFAULT_OLLAMA_TIMEOUT,
    DEFAULT_OLLAMA_URL,
    DEFAULT_TEMPERATURE,
    N_SHOT_DEMO,
)
from kroma.model_providers.ollama_provider import check_ollama_health, list_ollama_models
from kroma.paths import build_dir, configs_dir, knowledge_dir, resolve_project_path
from kroma.pipeline import MatchingRun
from kroma.utils.file import load_config

STATIC_DIR = Path(__file__).resolve().parent / "static"


def _count_csv_pairs(csv_path: Path, dataset_type: str) -> int:
    if not csv_path.exists():
        return 0
    count = 0
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if dataset_type == "ncit-doid":
            import ast

            for row in reader:
                if "tgt_cands" in row:
                    count += len(ast.literal_eval(row.get("tgt_cands", "[]")) or [1])
                else:
                    count += 1
        else:
            for _ in reader:
                count += 1
    return count


def _count_jsonl_lines(path: Path) -> int:
    if not path.exists():
        return 0
    with path.open("r", encoding="utf-8") as handle:
        return sum(1 for line in handle if line.strip())


def list_available_datasets() -> list[Dict[str, Any]]:
    """Inspect configured datasets, concept counts, pair counts, and local resources."""
    ds_dir = configs_dir() / "datasets"
    dict_map = load_config(configs_dir() / "dictionary.json")
    items = []

    for cfg_path in sorted(ds_dir.glob("*.json")):
        cfg = load_config(cfg_path)
        key = cfg_path.stem
        csv_folder = resolve_project_path(cfg["csv_folder"])
        csv_files = [csv_folder / f"{name}.csv" for name in cfg.get("datasets", [])]
        dataset_available = all(p.exists() and p.stat().st_size > 0 for p in csv_files)
        pair_count = sum(_count_csv_pairs(p, cfg.get("dataset_type", "")) for p in csv_files) if dataset_available else 0

        src_dict_key = cfg.get("source_dict")
        tgt_dict_key = cfg.get("target_dict")
        src_dict_path = resolve_project_path(dict_map[src_dict_key]) if src_dict_key in dict_map else None
        tgt_dict_path = resolve_project_path(dict_map[tgt_dict_key]) if tgt_dict_key in dict_map else None
        src_concepts = _count_jsonl_lines(src_dict_path) if src_dict_path else 0
        tgt_concepts = _count_jsonl_lines(tgt_dict_path) if tgt_dict_path else 0

        qopts = cfg.get("default_query_options", [])
        knowledge_status = []
        for opt in qopts:
            if opt == "ontology":
                knowledge_status.append("ontology:ready" if dataset_available else "ontology:missing")
            elif opt in dict_map:
                ok = resolve_project_path(dict_map[opt]).exists()
                knowledge_status.append(f"{opt}:{'ready' if ok else 'missing'}")
            elif opt in ("ncit", "doid", "dbpedia"):
                snap = knowledge_dir() / f"{opt}_sparql.jsonl"
                knowledge_status.append(f"{opt}_sparql:{'ready' if snap.exists() and snap.stat().st_size > 0 else 'missing'}")
            elif opt == "conceptnet":
                snap = knowledge_dir() / "conceptnet_snapshot.jsonl"
                has_cn = snap.exists() and snap.stat().st_size > 0
                knowledge_status.append(f"conceptnet:{'ready' if has_cn else 'empty_snapshot'}")

        items.append(
            {
                "key": key,
                "subtask": cfg.get("subtask", key),
                "is_demo": bool(cfg.get("is_demo", False)),
                "source_ontology": cfg.get("source_ontology", src_dict_key or "Source"),
                "target_ontology": cfg.get("target_ontology", tgt_dict_key or "Target"),
                "source_concepts": src_concepts,
                "target_concepts": tgt_concepts,
                "candidate_pairs": pair_count,
                "sample_sz": cfg.get("sample_sz", 500),
                "available": dataset_available,
                "knowledge_resources": knowledge_status,
            }
        )
    items.sort(key=lambda x: (0 if x["is_demo"] else 1, 0 if x["available"] else 1, x["key"]))
    return items


class GuiRunManager:
    """Thread-safe coordinator executing real MatchingRun jobs in the background."""

    def __init__(self, ollama_url: str = DEFAULT_OLLAMA_URL):
        self.ollama_url = ollama_url
        self._lock = threading.RLock()
        self._runs: Dict[str, Dict[str, Any]] = {}
        self._current_id: Optional[str] = None
        self._active_thread: Optional[threading.Thread] = None

    def is_running(self) -> bool:
        return self._active_thread is not None and self._active_thread.is_alive()

    def get_run(self, run_id: Optional[str] = None) -> Dict[str, Any]:
        with self._lock:
            target = run_id or self._current_id
            if not target or target not in self._runs:
                return {"status": "idle", "run_id": None}
            return json.loads(json.dumps(self._runs[target]))

    def start_run(self, payload: Dict[str, Any], run_factory=MatchingRun) -> Dict[str, Any]:
        with self._lock:
            if self.is_running():
                raise RuntimeError("A matching job is already running.")

            dataset = str(payload.get("dataset") or "demo_small").strip()
            model = str(payload.get("model") or DEFAULT_CHAT_MODEL).strip()
            threshold = float(payload.get("confidence_threshold", DEFAULT_CONFIDENCE_THRESHOLD))
            enable_kr = bool(payload.get("enable_knowledge_retrieval", True))
            enable_ref = bool(payload.get("enable_refinement", True))
            n_shot = int(payload.get("n_shot_demo", N_SHOT_DEMO))
            size = str(payload.get("size") or "full")
            max_pairs = payload.get("max_pairs")
            max_pairs_int = int(max_pairs) if max_pairs not in (None, "", 0, "0") else None

            job_id = f"job_{int(time.time() * 1000)}"
            self._current_id = job_id
            self._runs[job_id] = {
                "run_id": job_id,
                "status": "running",
                "phase": "Initializing",
                "processed": 0,
                "total": 0,
                "elapsed_seconds": 0.0,
                "messages": [],
                "errors": [],
                "pair_results": [],
                "summary": None,
                "config": {
                    "dataset": dataset,
                    "model": model,
                    "confidence_threshold": threshold,
                    "enable_knowledge_retrieval": enable_kr,
                    "enable_refinement": enable_ref,
                    "n_shot_demo": n_shot,
                    "size": size,
                    "max_pairs": max_pairs_int,
                },
            }

            args = SimpleNamespace(
                method_config=None,
                llm=None,
                dataset=dataset,
                model=model,
                backend="ollama",
                ollama_url=self.ollama_url,
                size=size,
                max_pairs=max_pairs_int,
                confidence_threshold=threshold,
                enable_knowledge_retrieval=enable_kr,
                enable_refinement=enable_ref,
                no_knowledge_retrieval=not enable_kr,
                no_refinement=not enable_ref,
                no_resume=True,
                online_kb=False,
                n_shot=n_shot,
                temperature=DEFAULT_TEMPERATURE,
                context_length=DEFAULT_CONTEXT_LENGTH,
                max_tokens=DEFAULT_MAX_TOKENS,
                timeout=DEFAULT_OLLAMA_TIMEOUT,
                reasoning=bool(payload.get("reasoning", False)),
                baseline=False,
                active_learning=False,
                compare_models=False,
                bisim=False,
                debate=False,
            )

            def on_progress(update: Dict[str, Any]) -> None:
                with self._lock:
                    state = self._runs[job_id]
                    state["phase"] = update.get("phase", state["phase"])
                    state["processed"] = update.get("processed", state["processed"])
                    state["total"] = update.get("total", state["total"])
                    state["elapsed_seconds"] = update.get("elapsed_seconds", state["elapsed_seconds"])
                    if update.get("message"):
                        state["messages"].append(update["message"])
                    if update.get("error"):
                        state["errors"].append(update["error"])
                    if "pair_results" in update:
                        state["pair_results"] = update["pair_results"]

            def worker() -> None:
                try:
                    runner = run_factory(args, progress_callback=on_progress)
                    result = runner.execute()
                    with self._lock:
                        state = self._runs[job_id]
                        state["status"] = "completed"
                        state["phase"] = "Completed"
                        state["summary"] = result
                        state["pair_results"] = list(runner.pair_results)
                        state["elapsed_seconds"] = result.get("running_time", state["elapsed_seconds"])
                except Exception as exc:
                    with self._lock:
                        state = self._runs[job_id]
                        state["status"] = "failed"
                        state["phase"] = "Failed"
                        state["errors"].append(str(exc))

            self._active_thread = threading.Thread(target=worker, daemon=True)
            self._active_thread.start()
        return self.get_run(job_id)

    def build_csv(self, run_id: str) -> Optional[str]:
        state = self.get_run(run_id)
        if state.get("status") == "idle":
            return None
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "source",
                "source_label",
                "target",
                "target_label",
                "true_relation",
                "pred_relation",
                "confidence",
                "decision_status",
                "parse_status",
                "expert_review",
                "refinement_effect",
                "similarity",
            ]
        )
        for row in state.get("pair_results", []):
            writer.writerow(
                [
                    row.get("source", ""),
                    row.get("source_label", ""),
                    row.get("target", ""),
                    row.get("target_label", ""),
                    row.get("true_relation", ""),
                    row.get("pred_relation", ""),
                    row.get("confidence", ""),
                    row.get("decision_status", ""),
                    row.get("parse_status", ""),
                    row.get("expert_review", ""),
                    row.get("refinement_effect", ""),
                    row.get("similarity", ""),
                ]
            )
        return buf.getvalue()


def _open_directory_in_os(target_path: Path) -> None:
    resolved = target_path.resolve()
    root_build = build_dir().resolve()
    if root_build not in resolved.parents and resolved != root_build:
        raise ValueError("Refusing to open path outside 5_Build/")
    resolved.mkdir(parents=True, exist_ok=True)

    system = platform.system()
    if system == "Darwin":
        subprocess.Popen(["open", str(resolved)])
    elif system == "Windows":
        os.startfile(str(resolved))  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["xdg-open", str(resolved)])


def make_handler(manager: GuiRunManager):
    class KromaGuiHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, code: int, payload: Any) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_file(self, path: Path, content_type: str) -> None:
            if not path.exists():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            data = path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path

            if path == "/" or path == "/index.html":
                return self._send_file(STATIC_DIR / "index.html", "text/html; charset=utf-8")
            if path == "/static/styles.css":
                return self._send_file(STATIC_DIR / "styles.css", "text/css; charset=utf-8")
            if path == "/static/app.js":
                return self._send_file(STATIC_DIR / "app.js", "application/javascript; charset=utf-8")

            if path == "/api/models":
                health = check_ollama_health(manager.ollama_url)
                if not health["ok"]:
                    return self._send_json(HTTPStatus.OK, {"health": health, "eligible": [], "rejected": []})
                try:
                    eligible, rejected = list_ollama_models(manager.ollama_url)
                    return self._send_json(
                        HTTPStatus.OK,
                        {
                            "health": health,
                            "eligible": [m.to_dict() for m in eligible],
                            "rejected": [m.to_dict() for m in rejected],
                        },
                    )
                except Exception as exc:
                    return self._send_json(
                        HTTPStatus.OK,
                        {"health": {"ok": False, "url": manager.ollama_url, "error": str(exc)}, "eligible": [], "rejected": []},
                    )

            if path == "/api/datasets":
                return self._send_json(HTTPStatus.OK, {"datasets": list_available_datasets()})

            if path == "/api/runs/current":
                return self._send_json(HTTPStatus.OK, manager.get_run())

            if path.startswith("/api/runs/") and path.endswith("/export.csv"):
                run_id = path.split("/")[3]
                csv_text = manager.build_csv(run_id)
                if csv_text is None:
                    return self._send_json(HTTPStatus.NOT_FOUND, {"error": "Run not found"})
                data = csv_text.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition", f'attachment; filename="kroma_{run_id}.csv"')
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

            if path.startswith("/api/runs/"):
                run_id = path.split("/")[3]
                return self._send_json(HTTPStatus.OK, manager.get_run(run_id))

            self.send_error(HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            length = int(self.headers.get("Content-Length", "0") or 0)
            raw = self.rfile.read(length) if length > 0 else b"{}"
            try:
                body = json.loads(raw.decode("utf-8"))
            except json.JSONDecodeError:
                return self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body"})

            if path == "/api/runs":
                try:
                    state = manager.start_run(body)
                    return self._send_json(HTTPStatus.ACCEPTED, state)
                except RuntimeError as exc:
                    return self._send_json(HTTPStatus.CONFLICT, {"error": str(exc)})
                except Exception as exc:
                    return self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})

            if path.startswith("/api/runs/") and path.endswith("/open-folder"):
                run_id = path.split("/")[3]
                state = manager.get_run(run_id)
                summary = state.get("summary") or {}
                art_path = summary.get("artifacts", {}).get("summary")
                target = Path(art_path).parent if art_path else build_dir()
                try:
                    _open_directory_in_os(target)
                    return self._send_json(HTTPStatus.OK, {"opened": str(target)})
                except Exception as exc:
                    return self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})

            self.send_error(HTTPStatus.NOT_FOUND)

    return KromaGuiHandler


def create_server(host: str = "127.0.0.1", port: int = 8765, ollama_url: str = DEFAULT_OLLAMA_URL) -> tuple[ThreadingHTTPServer, GuiRunManager]:
    manager = GuiRunManager(ollama_url=ollama_url)
    server = ThreadingHTTPServer((host, port), make_handler(manager))
    return server, manager


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Launch the KROMA Local browser GUI")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--ollama-url", dest="ollama_url", default=DEFAULT_OLLAMA_URL)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)

    server, _ = create_server(host=args.host, port=args.port, ollama_url=args.ollama_url)
    url = f"http://{args.host}:{args.port}/"
    print(f"KROMA Local GUI listening at {url}")
    if not args.no_browser:
        import webbrowser

        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down KROMA Local GUI.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
