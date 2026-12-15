"""Ollama chat and raw generation wrappers with retries and <think> stripping."""

import re
import subprocess
import time
from typing import Any

import ollama

import config

THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.IGNORECASE | re.DOTALL)
THINK_OPEN_RE = re.compile(r"<think>.*$", re.IGNORECASE | re.DOTALL)


def strip_think(text: str) -> str:
    """Remove <think>...</think> blocks and any trailing unterminated <think>."""
    cleaned = THINK_BLOCK_RE.sub("", text or "")
    cleaned = THINK_OPEN_RE.sub("", cleaned)
    return cleaned.strip()


def _build_options(
    num_predict: int,
    temperature: float,
    seed: int,
    num_ctx: int,
) -> dict[str, Any]:
    return {
        "temperature": temperature,
        "seed": seed,
        "num_ctx": num_ctx,
        "num_predict": num_predict,
    }


def _call_with_retry(fn, max_retries: int = config.MAX_RETRIES):
    """Run an Ollama call with exponential backoff on transient errors."""
    last_err = None
    for attempt in range(max_retries):
        try:
            return fn()
        except Exception as exc:
            last_err = exc
            if attempt + 1 < max_retries:
                time.sleep(2**attempt)
    raise last_err


def chat(
    model: str,
    messages: list[dict[str, str]],
    num_predict: int = config.NUM_PREDICT_SEC,
    temperature: float = config.TEMPERATURE,
    seed: int = config.SEED,
    num_ctx: int = config.NUM_CTX,
) -> dict[str, Any]:
    """Send a chat request to Ollama with thinking disabled."""
    options = _build_options(num_predict, temperature, seed, num_ctx)
    start = time.perf_counter()
    resp = _call_with_retry(
        lambda: ollama.chat(
            model=model,
            messages=messages,
            think=False,
            options=options,
        )
    )
    latency = time.perf_counter() - start
    msg = resp.get("message", {}) if isinstance(resp, dict) else resp.message
    raw_text = (msg.get("content") if isinstance(msg, dict) else msg.content) or ""
    thinking = (msg.get("thinking") if isinstance(msg, dict) else getattr(msg, "thinking", None)) or ""
    return {
        "text": strip_think(raw_text),
        "raw_text": raw_text,
        "thinking": thinking,
        "latency_s": round(latency, 4),
    }


def generate_raw(
    model: str,
    prompt: str,
    num_predict: int = config.NUM_PREDICT_MEM,
    temperature: float = config.TEMPERATURE,
    seed: int = config.SEED,
    num_ctx: int = config.NUM_CTX,
) -> dict[str, Any]:
    """Send a raw completion request to Ollama with no chat template."""
    options = _build_options(num_predict, temperature, seed, num_ctx)
    start = time.perf_counter()
    resp = _call_with_retry(
        lambda: ollama.generate(
            model=model,
            prompt=prompt,
            raw=True,
            think=False,
            options=options,
        )
    )
    latency = time.perf_counter() - start
    raw_text = (resp.get("response") if isinstance(resp, dict) else resp.response) or ""
    thinking = (resp.get("thinking") if isinstance(resp, dict) else getattr(resp, "thinking", None)) or ""
    return {
        "text": strip_think(raw_text),
        "raw_text": raw_text,
        "thinking": thinking,
        "latency_s": round(latency, 4),
    }


def stop_model(name: str) -> None:
    """Unload a specific model from Ollama memory."""
    subprocess.run(
        ["ollama", "stop", name],
        capture_output=True,
        text=True,
        check=False,
    )


def stop_all() -> list[str]:
    """Stop all currently loaded Ollama models to free unified RAM."""
    res = subprocess.run(["ollama", "ps"], capture_output=True, text=True, check=False)
    stopped = []
    if res.returncode != 0:
        return stopped
    lines = [line.strip() for line in res.stdout.splitlines() if line.strip()]
    for line in lines[1:]:
        name = line.split()[0]
        stop_model(name)
        stopped.append(name)
    return stopped
