"""Helpers for mlx-lm LoRA training, adapter fusing, and Ollama export."""

import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

import config
import ollama_client

PEAK_MEM_RE = re.compile(r"Peak memory:\s*([0-9.]+)\s*GB", re.IGNORECASE)
KEEP_PREFIXES = ("TEMPLATE", "PARAMETER", "RENDERER", "PARSER", "SYSTEM")


def _mlx_cli_base(subcommand: str) -> list[str]:
    """Pick the working mlx-lm CLI invocation for the installed version."""
    modern = [sys.executable, "-m", "mlx_lm", subcommand]
    probe = subprocess.run(modern + ["--help"], capture_output=True, text=True, check=False)
    if probe.returncode == 0:
        return modern
    return [sys.executable, f"-m", f"mlx_lm.{subcommand}"]


def _cli_help(base_cmd: list[str]) -> str:
    res = subprocess.run(base_cmd + ["--help"], capture_output=True, text=True, check=False)
    return (res.stdout or "") + "\n" + (res.stderr or "")


def write_lora_config(
    out_path: str | Path,
    rank: int = config.LORA_RANK,
    dropout: float = 0.0,
    scale: float = 20.0,
) -> Path:
    """Write a minimal YAML config for mlx-lm LoRA parameters."""
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "lora_parameters": {
            "rank": rank,
            "dropout": dropout,
            "scale": scale,
        }
    }
    target.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    return target


def run_lora(
    model: str,
    data_dir: str | Path,
    adapter_dir: str | Path,
    iters: int = config.LORA_ITERS,
    rank: int = config.LORA_RANK,
    num_layers: int = config.LORA_LAYERS,
    lr: float = config.LORA_LR,
    batch_size: int = config.LORA_BATCH,
    max_seq_length: int = config.LORA_MAX_SEQ,
    grad_checkpoint: bool = config.LORA_GRAD_CHECKPOINT,
    mask_prompt: bool = True,
    seed: int = config.SEED,
    steps_per_report: int = 10,
    steps_per_eval: int = 50,
    val_batches: int = 10,
    config_path: str | Path | None = None,
) -> dict[str, Any]:
    """Stop Ollama models and run mlx-lm LoRA fine-tuning."""
    ollama_client.stop_all()
    adapter_path = Path(adapter_dir)
    adapter_path.mkdir(parents=True, exist_ok=True)
    cfg_file = Path(config_path) if config_path else adapter_path.parent / "config.yaml"
    write_lora_config(cfg_file, rank=rank)

    base_cmd = _mlx_cli_base("lora")
    help_text = _cli_help(base_cmd)

    cmd = base_cmd + [
        "--model", str(model),
        "--train",
        "--data", str(data_dir),
        "--fine-tune-type", "lora",
        "--num-layers", str(num_layers),
        "--batch-size", str(batch_size),
        "--iters", str(iters),
        "--learning-rate", str(lr),
        "--adapter-path", str(adapter_path),
        "--max-seq-length", str(max_seq_length),
        "--steps-per-report", str(steps_per_report),
        "--steps-per-eval", str(steps_per_eval),
        "--val-batches", str(val_batches),
        "--save-every", str(max(10, min(100, iters))),
        "--seed", str(seed),
        "-c", str(cfg_file),
    ]
    if grad_checkpoint and "--grad-checkpoint" in help_text:
        cmd.append("--grad-checkpoint")
    if mask_prompt and "--mask-prompt" in help_text:
        cmd.append("--mask-prompt")

    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
    if proc.returncode != 0:
        raise RuntimeError(f"mlx-lm lora failed (code {proc.returncode}):\n{combined}")

    mem_matches = PEAK_MEM_RE.findall(combined)
    peak_gb = max((float(m) for m in mem_matches), default=None)
    return {"output": combined, "peak_memory_gb": peak_gb, "cmd": cmd}


def run_fuse(
    model: str,
    adapter_dir: str | Path,
    save_dir: str | Path,
    dequantize: bool = True,
) -> dict[str, Any]:
    """Fuse a trained LoRA adapter into the base model."""
    ollama_client.stop_all()
    out_path = Path(save_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    base_cmd = _mlx_cli_base("fuse")
    help_text = _cli_help(base_cmd)

    cmd = base_cmd + [
        "--model", str(model),
        "--adapter-path", str(adapter_dir),
        "--save-path", str(out_path),
    ]
    if dequantize:
        if "--dequantize" in help_text:
            cmd.append("--dequantize")
        elif "--de-quantize" in help_text:
            cmd.append("--de-quantize")

    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
    if proc.returncode != 0:
        raise RuntimeError(f"mlx-lm fuse failed (code {proc.returncode}):\n{combined}")
    return {"output": combined, "save_dir": str(out_path), "cmd": cmd}


def base_modelfile_lines(base: str = config.BASE_OLLAMA) -> list[str]:
    """Extract TEMPLATE, PARAMETER, RENDERER, PARSER, SYSTEM lines from Ollama."""
    proc = subprocess.run(
        ["ollama", "show", base, "--modelfile"],
        capture_output=True,
        text=True,
        check=True,
    )
    kept: list[str] = []
    lines = proc.stdout.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        upper = line.strip().upper()
        if any(upper.startswith(prefix + " ") or upper == prefix for prefix in KEEP_PREFIXES):
            block = [line]
            if line.count('"""') % 2 == 1:
                i += 1
                while i < len(lines):
                    block.append(lines[i])
                    if '"""' in lines[i]:
                        break
                    i += 1
            kept.extend(block)
        i += 1
    return kept


def write_modelfile(
    from_path: str | Path,
    out_path: str | Path,
    base: str = config.BASE_OLLAMA,
) -> Path:
    """Create an Ollama Modelfile pointing to from_path and copying base directives."""
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    directives = base_modelfile_lines(base)
    content = "\n".join([f"FROM {Path(from_path).resolve()}"] + directives) + "\n"
    target.write_text(content, encoding="utf-8")
    return target


def ollama_create(
    name: str,
    modelfile: str | Path,
    quantize: str | None = "int4",
) -> dict[str, Any]:
    """Register a local model in Ollama from a Modelfile."""
    cmd = ["ollama", "create", name, "-f", str(modelfile)]
    if quantize:
        cmd.extend(["--quantize", quantize])
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
    if proc.returncode != 0:
        raise RuntimeError(f"ollama create failed (code {proc.returncode}):\n{combined}")
    return {"output": combined, "cmd": cmd}
