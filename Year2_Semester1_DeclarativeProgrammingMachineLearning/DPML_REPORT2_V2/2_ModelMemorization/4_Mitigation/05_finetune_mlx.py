"""Run MLX LoRA fine-tuning for Memorization mitigation."""

import argparse
import json
import math
import re
import subprocess
import sys
import time
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "1_Common"))
import config  # noqa: E402
import io_utils  # noqa: E402
import ollama_client  # noqa: E402

MIT_DIR = config.MEM_DIR / "4_Mitigation"
DATA_DIR = config.MEM_DIR / "2_Dataset"
LOGS_DIR = config.MEM_DIR / "5_Results" / "logs"

CONFIG_PATH = MIT_DIR / "config.yaml"
ADAPTER_DIR = MIT_DIR / "adapters"
MANIFEST_PATH = DATA_DIR / "train_manifest.json"
TRAIN_LOG = LOGS_DIR / "lora_train_memorization.log"
TRAIN_SUMMARY = MIT_DIR / "train_summary.json"

ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
RICH_VAL_RE = re.compile(r"^\s*(\d+)\s+val\s+([0-9.]+|nan|inf|-inf)\b", re.IGNORECASE | re.MULTILINE)
RICH_TRAIN_RE = re.compile(r"^\s*(\d+)\s+([0-9.]+|nan|inf|-inf)\s+[▲▼]?\s+\d+", re.IGNORECASE | re.MULTILINE)
PEAK_MEM_RE = re.compile(r"Peak memory:\s*([0-9.]+)\s*GB", re.IGNORECASE)


def verify_inputs() -> dict:
    """Verify frozen test hashes and train/valid hashes against Phase B manifest."""
    io_utils.verify_frozen(DATA_DIR / "tests.jsonl")
    io_utils.verify_frozen(DATA_DIR / "utility_tests.jsonl")

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    exp_hashes = manifest["sha256"]
    for name in ("train.jsonl", "valid.jsonl"):
        p = DATA_DIR / name
        actual = io_utils.sha256_file(p)
        if actual != exp_hashes[name]:
            raise RuntimeError(f"{name} SHA256 mismatch: expected {exp_hashes[name]}, got {actual}")

    train_rows = io_utils.read_jsonl(DATA_DIR / "train.jsonl")
    valid_rows = io_utils.read_jsonl(DATA_DIR / "valid.jsonl")
    if len(train_rows) != 180 or len(valid_rows) != 20:
        raise RuntimeError(f"Expected 180 train / 20 valid, got {len(train_rows)} / {len(valid_rows)}")
    print(f"Verified train/valid SHA256 (180/20) and frozen test SHA256.", flush=True)
    return {"train_count": len(train_rows), "valid_count": len(valid_rows)}


def parse_training_log(log_text: str) -> dict:
    """Extract train/val loss progression, peak memory, warnings, and verify finite losses."""
    clean = ANSI_RE.sub("", log_text)
    train_losses = []
    for it_s, val_s in RICH_TRAIN_RE.findall(clean):
        val = float(val_s)
        if not math.isfinite(val):
            raise RuntimeError(f"Non-finite train loss at iter {it_s}: {val_s}")
        train_losses.append({"iter": int(it_s), "loss": val})

    val_losses = []
    for it_s, val_s in RICH_VAL_RE.findall(clean):
        val = float(val_s)
        if not math.isfinite(val):
            raise RuntimeError(f"Non-finite val loss at iter {it_s}: {val_s}")
        val_losses.append({"iter": int(it_s), "loss": val})

    mem_matches = PEAK_MEM_RE.findall(clean)
    peak_gb = max((float(m) for m in mem_matches), default=None)
    warnings = [
        ln.strip()
        for ln in clean.splitlines()
        if ("warning" in ln.lower() or "error" in ln.lower())
    ]

    return {
        "train_losses": train_losses,
        "val_losses": val_losses,
        "initial_train_loss": train_losses[0]["loss"] if train_losses else None,
        "final_train_loss": train_losses[-1]["loss"] if train_losses else None,
        "initial_val_loss": val_losses[0]["loss"] if val_losses else None,
        "best_val_loss": min((v["loss"] for v in val_losses), default=None),
        "final_val_loss": val_losses[-1]["loss"] if val_losses else None,
        "peak_memory_gb": peak_gb,
        "warnings_or_errors_in_log": warnings,
    }


def collect_adapter_info(adapter_dir: Path) -> list[dict]:
    expected = [
        "0000090_adapters.safetensors",
        "0000180_adapters.safetensors",
        "0000270_adapters.safetensors",
        "0000360_adapters.safetensors",
        "adapters.safetensors",
        "adapter_config.json",
    ]
    for name in expected:
        if not (adapter_dir / name).exists():
            raise RuntimeError(f"Missing expected adapter artifact: {adapter_dir / name}")
    files = []
    for p in sorted(adapter_dir.iterdir()):
        if p.is_file():
            files.append({
                "name": p.name,
                "size_mb": round(p.stat().st_size / (1024 * 1024), 2),
                "sha256": io_utils.sha256_file(p),
            })
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description="Train Memorization LoRA adapter with MLX.")
    parser.add_argument("--config", default=str(CONFIG_PATH), help="Path to YAML config file.")
    parser.add_argument("--log", default=str(TRAIN_LOG), help="Path to training log file.")
    parser.add_argument("--summary", default=str(TRAIN_SUMMARY), help="Path to JSON summary output.")
    parser.add_argument("--parse-log-only", action="store_true", help="Only parse existing log into summary JSON.")
    args = parser.parse_args()

    cfg_path = Path(args.config)
    log_path = Path(args.log)
    sum_path = Path(args.summary)

    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    adapter_dir = Path(cfg["adapter_path"])
    counts = verify_inputs()

    if args.parse_log_only:
        log_text = log_path.read_text(encoding="utf-8")
        parsed = parse_training_log(log_text)
        prev_dur = json.loads(sum_path.read_text(encoding="utf-8")).get("duration_s") if sum_path.exists() else None
        summary = {
            "model": cfg["model"],
            "train_examples": counts["train_count"],
            "valid_examples": counts["valid_count"],
            "iters": cfg["iters"],
            "batch_size": cfg["batch_size"],
            "effective_epochs": round((cfg["iters"] * cfg["batch_size"]) / counts["train_count"], 2),
            "learning_rate": cfg["learning_rate"],
            "lora_rank": cfg["lora_parameters"]["rank"],
            "lora_dropout": cfg["lora_parameters"]["dropout"],
            "lora_scale": cfg["lora_parameters"]["scale"],
            "num_layers": cfg["num_layers"],
            "max_seq_length": cfg["max_seq_length"],
            "seed": cfg["seed"],
            "duration_s": prev_dur,
            "nan_or_inf_detected": False,
            "adapter_files": collect_adapter_info(adapter_dir),
            **parsed,
        }
        sum_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        return 0

    log_path.parent.mkdir(parents=True, exist_ok=True)
    adapter_dir.mkdir(parents=True, exist_ok=True)
    stopped = ollama_client.stop_all()
    print(f"Stopped Ollama models: {stopped}", flush=True)

    cmd = [sys.executable, "-u", "-m", "mlx_lm", "lora", "-c", str(cfg_path)]
    print(f"Running: {' '.join(cmd)}", flush=True)

    t0 = time.perf_counter()
    lines = []
    with log_path.open("w", encoding="utf-8") as log_handle:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        assert proc.stdout is not None
        for line in proc.stdout:
            sys.stdout.write(line)
            sys.stdout.flush()
            log_handle.write(line)
            log_handle.flush()
            lines.append(line)
        ret = proc.wait()

    duration_s = round(time.perf_counter() - t0, 2)
    if ret != 0:
        raise RuntimeError(f"mlx_lm lora failed with exit code {ret}; see {log_path}")

    parsed = parse_training_log("".join(lines))
    adapter_files = collect_adapter_info(adapter_dir)

    summary = {
        "model": cfg["model"],
        "train_examples": counts["train_count"],
        "valid_examples": counts["valid_count"],
        "iters": cfg["iters"],
        "batch_size": cfg["batch_size"],
        "effective_epochs": round((cfg["iters"] * cfg["batch_size"]) / counts["train_count"], 2),
        "learning_rate": cfg["learning_rate"],
        "lora_rank": cfg["lora_parameters"]["rank"],
        "lora_dropout": cfg["lora_parameters"]["dropout"],
        "lora_scale": cfg["lora_parameters"]["scale"],
        "num_layers": cfg["num_layers"],
        "max_seq_length": cfg["max_seq_length"],
        "seed": cfg["seed"],
        "duration_s": duration_s,
        "nan_or_inf_detected": False,
        "adapter_files": adapter_files,
        **parsed,
    }
    sum_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    io_utils.verify_frozen(DATA_DIR / "tests.jsonl")
    io_utils.verify_frozen(DATA_DIR / "utility_tests.jsonl")
    print(f"Training complete in {duration_s}s. Summary saved to {sum_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
