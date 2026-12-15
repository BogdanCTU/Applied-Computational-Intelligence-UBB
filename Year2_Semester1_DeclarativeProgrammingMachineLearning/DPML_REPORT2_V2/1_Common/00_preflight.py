"""Preflight checks for Python, Ollama, disk space, MLX, LoRA, and export."""

import argparse
import importlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[0]))
import config  # noqa: E402
import io_utils  # noqa: E402
import mlx_utils  # noqa: E402
import ollama_client  # noqa: E402

REQUIRED_IMPORTS = [
    ("ollama", "ollama"),
    ("mlx.core", "mlx"),
    ("mlx_lm", "mlx_lm"),
    ("numpy", "numpy"),
    ("pandas", "pandas"),
    ("matplotlib", "matplotlib"),
    ("yaml", "pyyaml"),
    ("requests", "requests"),
    ("huggingface_hub", "huggingface_hub"),
    ("safetensors", "safetensors"),
    ("tqdm", "tqdm"),
    ("rapidfuzz", "rapidfuzz"),
]


def dir_size_gb(path: Path) -> float:
    """Compute total size of files under a directory in gigabytes."""
    total = sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
    return total / (1024**3)


def record(
    results: list[dict],
    name: str,
    status: str,
    note: str,
    elapsed_s: float = 0.0,
    extra: dict | None = None,
) -> None:
    """Log and print a single check result."""
    entry = {
        "check": name,
        "status": status,
        "note": note,
        "elapsed_s": round(elapsed_s, 2),
    }
    if extra:
        entry.update(extra)
    results.append(entry)
    print(f"[{status}] {name}: {note} ({elapsed_s:.2f}s)")


def check_python(results: list[dict]) -> bool:
    t0 = time.perf_counter()
    ver = sys.version_info
    in_venv = ".venv" in Path(sys.executable).parts
    ok = ver.major == 3 and ver.minor == 13 and in_venv
    status = "PASS" if ok else "FAIL"
    note = f"Python {ver.major}.{ver.minor}.{ver.micro} at {sys.executable}"
    record(results, "python_venv", status, note, time.perf_counter() - t0)
    return ok


def check_packages(results: list[dict]) -> bool:
    t0 = time.perf_counter()
    versions = {}
    missing = []
    for mod_name, label in REQUIRED_IMPORTS:
        try:
            mod = importlib.import_module(mod_name)
            versions[label] = getattr(mod, "__version__", "installed")
        except Exception as exc:
            missing.append(f"{label}: {exc}")

    pip_proc = subprocess.run(
        [sys.executable, "-m", "pip", "check"],
        capture_output=True,
        text=True,
        check=False,
    )
    pip_ok = pip_proc.returncode == 0
    ok = not missing and pip_ok
    status = "PASS" if ok else "FAIL"
    note = (
        f"Imported {len(versions)} packages; pip check ok"
        if ok
        else f"missing={missing}; pip_check={pip_proc.stdout.strip()} {pip_proc.stderr.strip()}"
    )
    record(
        results,
        "packages",
        status,
        note,
        time.perf_counter() - t0,
        {"versions": versions, "pip_check_ok": pip_ok},
    )
    return ok


def check_disk(results: list[dict]) -> bool:
    t0 = time.perf_counter()
    usage = shutil.disk_usage(config.ROOT_DIR)
    free_gb = usage.free / (1024**3)
    ok = free_gb >= config.MIN_FREE_GB
    status = "PASS" if ok else "FAIL"
    note = f"{free_gb:.1f} GB free (need >= {config.MIN_FREE_GB} GB)"
    record(
        results,
        "disk_space",
        status,
        note,
        time.perf_counter() - t0,
        {"free_gb": round(free_gb, 2)},
    )
    return ok


def check_ollama(results: list[dict]) -> bool:
    t0 = time.perf_counter()
    import ollama

    ver_proc = subprocess.run(["ollama", "--version"], capture_output=True, text=True, check=False)
    ver_str = (ver_proc.stdout or ver_proc.stderr).strip()
    try:
        listed = ollama.list()
        models = [getattr(m, "model", None) or m.get("model", "") for m in listed.get("models", [])]
    except Exception as exc:
        record(results, "ollama_server", "FAIL", f"Not reachable: {exc}", time.perf_counter() - t0)
        return False

    has_base = config.BASE_OLLAMA in models
    status = "PASS" if has_base else "FAIL"
    note = f"{ver_str}; base={config.BASE_OLLAMA} present={has_base}"
    record(
        results,
        "ollama_server",
        status,
        note,
        time.perf_counter() - t0,
        {"ollama_version": ver_str, "base_present": has_base},
    )
    return has_base


def check_think_disabled(results: list[dict]) -> bool:
    t0 = time.perf_counter()
    prompt = [{"role": "user", "content": "What is 2+2? Reply with one number."}]
    try:
        res = ollama_client.chat(config.BASE_OLLAMA, prompt, num_predict=32)
    except Exception as exc:
        record(results, "ollama_think_false", "FAIL", f"Chat failed: {exc}", time.perf_counter() - t0)
        return False

    has_tag = "<think" in res["raw_text"].lower()
    has_thinking = bool(res.get("thinking"))
    has_4 = "4" in res["text"]
    if not has_tag and not has_thinking and has_4:
        status = "PASS"
        note = f"Clean answer: {res['text']!r}"
        ok = True
    elif has_4:
        status = "WARN"
        note = f"Thinking leaked (tag={has_tag}, thinking_field={has_thinking}); /no_think may be needed"
        ok = True
    else:
        status = "FAIL"
        note = f"Unexpected answer: {res['text']!r} (raw={res['raw_text']!r})"
        ok = False
    record(results, "ollama_think_false", status, note, time.perf_counter() - t0)
    return ok


def check_raw_generate(results: list[dict]) -> bool:
    t0 = time.perf_counter()
    try:
        res = ollama_client.generate_raw(config.BASE_OLLAMA, "The capital of France is", num_predict=16)
    except Exception as exc:
        record(results, "ollama_raw_generate", "FAIL", f"Raw generate failed: {exc}", time.perf_counter() - t0)
        return False

    ok = bool(res["text"].strip())
    status = "PASS" if ok else "FAIL"
    note = f"Returned {len(res['text'])} chars: {res['text'][:60]!r}"
    record(results, "ollama_raw_generate", status, note, time.perf_counter() - t0)
    return ok


def pick_hf_mlx_repo(explicit_repo: str | None) -> str:
    """Find a 4-bit Qwen3.5-4B MLX repo on Hugging Face."""
    if explicit_repo:
        return explicit_repo
    from huggingface_hub import HfApi

    api = HfApi()
    models = list(api.list_models(author="mlx-community", search="Qwen3.5-4B"))
    candidates = [m.id for m in models if "qwen3.5-4b" in m.id.lower() and "4bit" in m.id.lower()]
    non_base = [c for c in candidates if "base" not in c.lower()]
    pool = non_base or candidates
    if not pool:
        raise RuntimeError(f"No 4-bit Qwen3.5-4B repo found under mlx-community (saw {[m.id for m in models]})")
    pool.sort(key=lambda r: (0 if r.lower().endswith("-4bit") else 1, len(r)))
    return pool[0]


def check_hf_download(results: list[dict], explicit_repo: str | None, allow_large: bool) -> str | None:
    t0 = time.perf_counter()
    from huggingface_hub import HfApi, snapshot_download

    try:
        repo = pick_hf_mlx_repo(explicit_repo)
        info = HfApi().model_info(repo, files_metadata=True)
        total_bytes = sum(s.size or 0 for s in (info.siblings or []))
        size_gb = total_bytes / (1024**3)
    except Exception as exc:
        record(results, "hf_mlx_lookup", "FAIL", f"Lookup failed: {exc}", time.perf_counter() - t0)
        return None

    if size_gb > config.MAX_DOWNLOAD_GB and not allow_large:
        note = f"{repo} is {size_gb:.2f} GB (> {config.MAX_DOWNLOAD_GB} GB limit); pass --allow-large"
        record(results, "hf_mlx_download", "FAIL", note, time.perf_counter() - t0, {"repo": repo, "size_gb": round(size_gb, 2)})
        return None

    local_dir = snapshot_download(repo_id=repo, cache_dir=str(config.HF_CACHE_DIR))
    note = f"Downloaded {repo} ({size_gb:.2f} GB) to {local_dir}"
    record(
        results,
        "hf_mlx_download",
        "PASS",
        note,
        time.perf_counter() - t0,
        {"repo": repo, "size_gb": round(size_gb, 2), "local_dir": local_dir},
    )
    return local_dir


def check_mlx_load(results: list[dict], local_dir: str) -> dict:
    t0 = time.perf_counter()
    import mlx_lm

    cfg_path = Path(local_dir) / "config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
    arch = {
        "model_type": cfg.get("model_type"),
        "architectures": cfg.get("architectures"),
    }
    try:
        model, tokenizer = mlx_lm.load(local_dir)
        out = mlx_lm.generate(model, tokenizer, prompt="Say hello in three words.", max_tokens=10, verbose=False)
        del model, tokenizer
    except Exception as exc:
        record(results, "mlx_lm_load", "FAIL", f"Failed ({arch}): {exc}", time.perf_counter() - t0, arch)
        return {"ok": False, **arch}

    record(
        results,
        "mlx_lm_load",
        "PASS",
        f"Loaded {arch}; generated={out!r}",
        time.perf_counter() - t0,
        arch,
    )
    return {"ok": True, **arch}


def check_lora_dry_run(results: list[dict], local_dir: str) -> Path | None:
    t0 = time.perf_counter()
    data_dir = config.PREFLIGHT_TMP_DIR / "data"
    adapter_dir = config.PREFLIGHT_TMP_DIR / "adapters"
    data_dir.mkdir(parents=True, exist_ok=True)

    train_rows = [
        {"messages": [{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello!"}]},
        {"messages": [{"role": "user", "content": "2+2?"}, {"role": "assistant", "content": "4."}]},
        {"messages": [{"role": "user", "content": "Color of sky?"}, {"role": "assistant", "content": "Blue."}]},
        {"messages": [{"role": "user", "content": "Say ok."}, {"role": "assistant", "content": "ok"}]},
    ]
    valid_rows = train_rows[:2]
    io_utils.write_jsonl(data_dir / "train.jsonl", train_rows)
    io_utils.write_jsonl(data_dir / "valid.jsonl", valid_rows)

    try:
        res = mlx_utils.run_lora(
            model=local_dir,
            data_dir=data_dir,
            adapter_dir=adapter_dir,
            iters=2,
            rank=4,
            num_layers=4,
            batch_size=1,
            max_seq_length=256,
            grad_checkpoint=True,
            steps_per_report=1,
            steps_per_eval=2,
            val_batches=1,
        )
    except Exception as exc:
        record(results, "mlx_lora_dryrun", "FAIL", str(exc)[:300], time.perf_counter() - t0)
        return None

    note = f"2 iters succeeded; peak_memory_gb={res['peak_memory_gb']}"
    record(
        results,
        "mlx_lora_dryrun",
        "PASS",
        note,
        time.perf_counter() - t0,
        {"peak_memory_gb": res["peak_memory_gb"]},
    )
    return adapter_dir


def check_fuse(results: list[dict], local_dir: str, adapter_dir: Path) -> Path | None:
    t0 = time.perf_counter()
    fused_dir = config.PREFLIGHT_TMP_DIR / "fused"
    try:
        mlx_utils.run_fuse(local_dir, adapter_dir, fused_dir, dequantize=True)
    except Exception as exc:
        record(results, "mlx_fuse_dequantize", "FAIL", str(exc)[:300], time.perf_counter() - t0)
        return None

    size_gb = dir_size_gb(fused_dir)
    record(
        results,
        "mlx_fuse_dequantize",
        "PASS",
        f"Fused model saved ({size_gb:.2f} GB) at {fused_dir}",
        time.perf_counter() - t0,
        {"fused_size_gb": round(size_gb, 2)},
    )
    return fused_dir


def check_ollama_export(results: list[dict], fused_dir: Path) -> bool:
    t0 = time.perf_counter()
    modelfile = config.PREFLIGHT_TMP_DIR / "Modelfile"
    try:
        mlx_utils.write_modelfile(fused_dir, modelfile, base=config.BASE_OLLAMA)
        mlx_utils.ollama_create(config.PREFLIGHT_OLLAMA, modelfile, quantize="int4")
        reply = ollama_client.chat(
            config.PREFLIGHT_OLLAMA,
            [{"role": "user", "content": "What is 3+5? Reply with one number."}],
            num_predict=16,
        )
    except Exception as exc:
        record(
            results,
            "ollama_export_option_a",
            "FAIL",
            f"Option A failed: {exc}. Option B (clone llama.cpp into 1_Common/tools/) needs user approval.",
            time.perf_counter() - t0,
        )
        return False

    ok = "8" in reply["text"]
    status = "PASS" if ok else "WARN"
    note = f"Created {config.PREFLIGHT_OLLAMA}; test reply={reply['text']!r}"
    record(results, "ollama_export_option_a", status, note, time.perf_counter() - t0)
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Phase 0 environment preflight checks.")
    parser.add_argument("--skip-export", action="store_true", help="Skip Ollama export dry-run")
    parser.add_argument("--allow-large", action="store_true", help="Allow downloads > 5 GB")
    parser.add_argument("--hf-model", default=None, help="Explicit HF MLX model repo")
    args = parser.parse_args()

    results: list[dict] = []
    ok = check_python(results)
    ok = check_packages(results) and ok
    ok = check_disk(results) and ok
    ollama_ok = check_ollama(results)
    ok = ollama_ok and ok
    if ollama_ok:
        ok = check_think_disabled(results) and ok
        ok = check_raw_generate(results) and ok

    local_dir = check_hf_download(results, args.hf_model, args.allow_large)
    ok = (local_dir is not None) and ok

    arch_info = {}
    if local_dir:
        arch_info = check_mlx_load(results, local_dir)
        ok = arch_info.get("ok", False) and ok

    adapter_dir = None
    if arch_info.get("ok"):
        adapter_dir = check_lora_dry_run(results, local_dir)
        ok = (adapter_dir is not None) and ok

    fused_dir = None
    if adapter_dir is not None:
        fused_dir = check_fuse(results, local_dir, adapter_dir)
        ok = (fused_dir is not None) and ok

    if fused_dir is not None and not args.skip_export:
        export_ok = check_ollama_export(results, fused_dir)
        ok = export_ok and ok

    report_path = config.COMMON_DIR / "preflight_report.json"
    report = {"overall_pass": ok, "checks": results}
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nReport written to {report_path}")
    print("Suggested cleanup commands (not executed automatically):")
    print(f"  ollama rm {config.PREFLIGHT_OLLAMA}")
    print(f'  rm -rf "{config.PREFLIGHT_TMP_DIR}"')
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
