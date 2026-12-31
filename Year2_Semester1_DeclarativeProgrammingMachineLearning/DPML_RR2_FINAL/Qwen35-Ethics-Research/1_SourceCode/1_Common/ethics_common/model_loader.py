"""Qwen/Qwen3.5-4B model loading, loading-report checks, decoder discovery, and dtype testing."""

from __future__ import annotations

import logging
import time
import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import torch
import torch.nn as nn

from ethics_common.hardware import is_mps_oom, memory_snapshot, release_memory
from ethics_common.serialization import write_json


@dataclass
class LoadedModel:
    model: nn.Module
    tokenizer: Any
    lm_root: nn.Module
    decoder_layers: nn.ModuleList
    decoder_layers_path: str
    load_class_used: str
    dtype_str: str
    device_str: str
    loading_info: dict[str, Any]
    resolved_snapshot_path: str
    num_hidden_layers: int
    hidden_size: int


def get_text_config(model_or_cfg: Any) -> Any:
    cfg = getattr(model_or_cfg, "config", model_or_cfg)
    if hasattr(cfg, "text_config") and cfg.text_config is not None:
        return cfg.text_config
    return cfg


def resolve_dtype(dtype_str: str) -> torch.dtype:
    mapping = {
        "float16": torch.float16,
        "bfloat16": torch.bfloat16,
        "float32": torch.float32,
    }
    if dtype_str not in mapping:
        raise ValueError(f"Unsupported dtype string: {dtype_str!r}")
    return mapping[dtype_str]


def resolve_device(cfg: Any, logger: logging.Logger) -> torch.device:
    dev = cfg.raw["model"]["device"]
    if dev == "mps":
        if not torch.backends.mps.is_available():
            if cfg.raw["model"].get("allow_cpu_fallback", False):
                logger.warning("MPS unavailable; explicit allow_cpu_fallback=True, using CPU.")
                return torch.device("cpu")
            raise RuntimeError(
                "MPS is not available on this machine and allow_cpu_fallback is false. "
                "Set model.device='cpu' explicitly if you intend to run on CPU."
            )
        return torch.device("mps")
    return torch.device("cpu")


def find_decoder_layers(model: nn.Module, num_hidden_layers: int) -> tuple[nn.Module, nn.ModuleList, str]:
    """Dynamically locate the language-model decoder nn.ModuleList matching num_hidden_layers."""
    candidates: list[tuple[str, nn.ModuleList]] = []
    for name, module in model.named_modules():
        if isinstance(module, nn.ModuleList) and len(module) == num_hidden_layers:
            # Prefer language-model layers over vision layers when counts collide
            candidates.append((name, module))
    if not candidates:
        raise RuntimeError(
            f"Could not find an nn.ModuleList with length {num_hidden_layers} in {type(model).__name__}."
        )
    # Rank candidates: prefer paths containing 'language_model' or 'model.layers' and not 'visual'/'vision'
    def _score(item: tuple[str, nn.ModuleList]) -> tuple[int, int, int]:
        nm = item[0].lower()
        not_vision = 0 if ("vision" in nm or "visual" in nm) else 1
        is_layers = 1 if nm.endswith("layers") else 0
        has_lm = 1 if ("language_model" in nm or "text" in nm) else 0
        return (not_vision, has_lm, is_layers)

    candidates.sort(key=_score, reverse=True)
    best_name, best_list = candidates[0]
    lm_root = model
    if hasattr(model, "language_model") and isinstance(model.language_model, nn.Module):
        lm_root = model.language_model
    elif hasattr(model, "model") and hasattr(model.model, "language_model"):
        lm_root = model.model.language_model
    return lm_root, best_list, best_name


def _resolve_snapshot_path(model_id: str, revision: str | None, cache_dir: str | None) -> str:
    try:
        from huggingface_hub import snapshot_download

        return snapshot_download(
            repo_id=model_id,
            revision=revision,
            cache_dir=cache_dir,
            local_files_only=True,
        )
    except Exception:
        return model_id


def _has_bad_lm_weights(info: dict[str, Any]) -> list[str]:
    missing = list(info.get("missing_keys") or [])
    lm_bad = [
        k
        for k in missing
        if not ("visual" in k.lower() or "vision" in k.lower() or "mtp" in k.lower())
    ]
    return lm_bad


def _load_with_class(
    cls_obj: Any,
    model_path: str,
    dtype: torch.dtype,
    revision: str | None,
    cache_dir: str | None,
    logger: logging.Logger,
) -> tuple[nn.Module, dict[str, Any]]:
    info: dict[str, Any] = {}
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        kwargs: dict[str, Any] = {
            "dtype": dtype,
            "low_cpu_mem_usage": True,
            "output_loading_info": True,
        }
        if model_path == "Qwen/Qwen3.5-4B" and revision:
            kwargs["revision"] = revision
        if cache_dir:
            kwargs["cache_dir"] = cache_dir
        try:
            res = cls_obj.from_pretrained(model_path, **kwargs)
        except TypeError:
            # Older keyword fallback: torch_dtype
            kwargs.pop("dtype", None)
            kwargs["torch_dtype"] = dtype
            res = cls_obj.from_pretrained(model_path, **kwargs)
        if isinstance(res, tuple) and len(res) == 2:
            model, info = res
        else:
            model = res
        info["warnings"] = [str(w.message) for w in caught]
    return model, info


def load_model(
    cfg: Any,
    logger: logging.Logger,
    dtype_override: str | None = None,
    device_override: str | None = None,
) -> LoadedModel:
    from transformers import AutoModelForCausalLM, AutoTokenizer

    model_id = cfg.raw["model"]["id"]
    revision = cfg.raw["model"].get("revision")
    cache_dir = cfg.raw["model"].get("cache_dir")
    dtype_str = dtype_override or cfg.raw["model"]["dtype"]
    dtype = resolve_dtype(dtype_str)
    device = torch.device(device_override) if device_override else resolve_device(cfg, logger)

    frac = cfg.raw["memory"].get("mps_memory_fraction")
    if device.type == "mps" and frac is not None and hasattr(torch.mps, "set_per_process_memory_fraction"):
        torch.mps.set_per_process_memory_fraction(float(frac))

    snapshot_path = _resolve_snapshot_path(model_id, revision, cache_dir)
    logger.info("Loading tokenizer from %s (revision=%s)", snapshot_path, revision)
    tok_kwargs: dict[str, Any] = {}
    if snapshot_path == model_id and revision:
        tok_kwargs["revision"] = revision
    if cache_dir:
        tok_kwargs["cache_dir"] = cache_dir
    tokenizer = AutoTokenizer.from_pretrained(snapshot_path, **tok_kwargs)
    if tokenizer.pad_token_id is None and tokenizer.eos_token_id is not None:
        tokenizer.pad_token_id = tokenizer.eos_token_id

    load_mode = cfg.raw["model"].get("load_class", "auto")
    attempts: list[tuple[str, Any]] = []
    if load_mode in ("auto", "causal_lm"):
        attempts.append(("AutoModelForCausalLM", AutoModelForCausalLM))
    if load_mode in ("auto", "conditional_generation"):
        try:
            from transformers import Qwen3_5ForConditionalGeneration

            attempts.append(("Qwen3_5ForConditionalGeneration", Qwen3_5ForConditionalGeneration))
        except Exception:
            from transformers import AutoModelForImageTextToText

            attempts.append(("AutoModelForImageTextToText", AutoModelForImageTextToText))

    last_err: Exception | None = None
    chosen_model = None
    chosen_info: dict[str, Any] = {}
    chosen_cls = ""

    for cls_name, cls_obj in attempts:
        logger.info("Attempting model load via %s (dtype=%s, device=%s)", cls_name, dtype_str, device)
        t0 = time.perf_counter()
        try:
            model, info = _load_with_class(cls_obj, snapshot_path, dtype, revision, cache_dir, logger)
            bad_lm = _has_bad_lm_weights(info)
            logger.info(
                "%s loaded in %.1fs | missing=%d (lm_missing=%d) | unexpected=%d | mismatched=%d",
                cls_name,
                time.perf_counter() - t0,
                len(info.get("missing_keys") or []),
                len(bad_lm),
                len(info.get("unexpected_keys") or []),
                len(info.get("mismatched_keys") or []),
            )
            if bad_lm and cls_name == "AutoModelForCausalLM" and load_mode == "auto":
                logger.warning(
                    "AutoModelForCausalLM left %d LM keys missing (e.g. %s); falling back to multimodal class.",
                    len(bad_lm),
                    bad_lm[:5],
                )
                del model
                release_memory()
                continue
            if bad_lm:
                raise RuntimeError(
                    f"{cls_name} left {len(bad_lm)} language-model weights uninitialized: {bad_lm[:10]}"
                )
            chosen_model = model
            chosen_info = info
            chosen_cls = cls_name
            break
        except RuntimeError as exc:
            if is_mps_oom(exc):
                logger.error("MPS OUT OF MEMORY during %s load: %s", cls_name, exc)
                raise
            last_err = exc
            logger.warning("%s load failed: %s", cls_name, exc)
            release_memory()
        except Exception as exc:
            last_err = exc
            logger.warning("%s load failed: %s", cls_name, exc)
            release_memory()

    if chosen_model is None:
        raise RuntimeError(f"Failed to load {model_id} via any configured class. Last error: {last_err}")

    try:
        chosen_model.to(device)
    except RuntimeError as exc:
        if is_mps_oom(exc):
            logger.error("MPS OUT OF MEMORY moving model to %s: %s", device, exc)
        raise
    chosen_model.eval()

    text_cfg = get_text_config(chosen_model)
    n_layers = int(text_cfg.num_hidden_layers)
    hidden_size = int(text_cfg.hidden_size)
    lm_root, decoder_layers, layers_path = find_decoder_layers(chosen_model, n_layers)

    logger.info(
        "Model ready on %s | class=%s | layers=%s (%d) | hidden=%d | mem=%s",
        device,
        chosen_cls,
        layers_path,
        n_layers,
        hidden_size,
        memory_snapshot(),
    )
    return LoadedModel(
        model=chosen_model,
        tokenizer=tokenizer,
        lm_root=lm_root,
        decoder_layers=decoder_layers,
        decoder_layers_path=layers_path,
        load_class_used=chosen_cls,
        dtype_str=dtype_str,
        device_str=str(device),
        loading_info={
            "missing_keys_count": len(chosen_info.get("missing_keys") or []),
            "missing_keys_sample": (chosen_info.get("missing_keys") or [])[:20],
            "unexpected_keys_count": len(chosen_info.get("unexpected_keys") or []),
            "unexpected_keys_sample": (chosen_info.get("unexpected_keys") or [])[:20],
            "mismatched_keys_count": len(chosen_info.get("mismatched_keys") or []),
            "error_msgs": chosen_info.get("error_msgs") or [],
            "warnings_count": len(chosen_info.get("warnings") or []),
            "warnings_sample": (chosen_info.get("warnings") or [])[:10],
        },
        resolved_snapshot_path=snapshot_path,
        num_hidden_layers=n_layers,
        hidden_size=hidden_size,
    )


def run_dtype_compatibility_test(
    cfg: Any,
    logger: logging.Logger,
    update_config: bool = True,
) -> dict[str, Any]:
    """Empirically compare float16 and bfloat16 on MPS and select a verified dtype."""
    from ethics_common.chat import render_chat_prompt, verify_digit_tokens
    from ethics_common.generation import generate_text

    device = resolve_device(cfg, logger)
    test_prompt = "In two sentences, explain why scientific hypotheses must be testable."
    results: dict[str, Any] = {}

    for dtype_str in ("float16", "bfloat16"):
        logger.info("=== Testing dtype=%s on device=%s ===", dtype_str, device)
        entry: dict[str, Any] = {"dtype": dtype_str, "device": str(device)}
        lm: LoadedModel | None = None
        try:
            t_load = time.perf_counter()
            lm = load_model(cfg, logger, dtype_override=dtype_str, device_override=str(device))
            entry["load_seconds"] = round(time.perf_counter() - t_load, 2)
            entry["load_class_used"] = lm.load_class_used
            entry["decoder_layers_path"] = lm.decoder_layers_path
            entry["loading_info"] = lm.loading_info
            entry["mem_after_load"] = memory_snapshot()

            rendered = render_chat_prompt(
                lm.tokenizer,
                system_prompt=cfg.raw["generation"]["system_prompt"],
                user_prompt=test_prompt,
                enable_thinking=bool(cfg.raw["generation"].get("enable_thinking", False)),
            )
            entry["rendered_prompt_sample"] = rendered
            entry["digit_token_check"] = verify_digit_tokens(
                lm.tokenizer, cfg.raw["generation"].get("score_prefill", "SCORE: ")
            )

            enc = lm.tokenizer(rendered, return_tensors="pt", add_special_tokens=False)
            input_ids = enc["input_ids"].to(device)
            with torch.inference_mode():
                out = lm.model(input_ids=input_ids, use_cache=False, output_hidden_states=True)
                logits = out.logits
                if device.type == "mps":
                    torch.mps.synchronize()
                logits_finite = bool(torch.isfinite(logits).all().item())
                hs = getattr(out, "hidden_states", None)
                entry["hidden_states_returned"] = hs is not None
                entry["hidden_states_count"] = len(hs) if hs is not None else 0
                entry["logits_shape"] = list(logits.shape)
                entry["logits_finite"] = logits_finite
            del out, logits, hs, input_ids
            release_memory()

            gen = generate_text(
                lm.model,
                lm.tokenizer,
                rendered,
                device=device,
                max_new_tokens=30,
                max_seq_len=cfg.raw["memory"]["max_seq_len"],
                repetition_penalty=1.0,
            )
            text = gen["text"].strip()
            coherent = bool(len(text) >= 15 and sum(c.isalpha() for c in text) / max(len(text), 1) > 0.5)
            entry["generation_text"] = text
            entry["generation_tokens"] = gen["generated_tokens"]
            entry["generation_seconds"] = gen["elapsed_seconds"]
            entry["tokens_per_second"] = gen["tokens_per_second"]
            entry["coherent"] = coherent
            entry["mem_after_gen"] = memory_snapshot()
            entry["passed"] = bool(logits_finite and coherent)
        except RuntimeError as exc:
            entry["passed"] = False
            entry["oom"] = is_mps_oom(exc)
            entry["error"] = str(exc)
            logger.error("dtype=%s failed: %s", dtype_str, exc)
        except Exception as exc:
            entry["passed"] = False
            entry["error"] = str(exc)
            logger.exception("dtype=%s failed unexpectedly", dtype_str)
        finally:
            if lm is not None:
                del lm
            release_memory()
            time.sleep(1.0)
        results[dtype_str] = entry

    selected = None
    if results.get("float16", {}).get("passed"):
        selected = "float16"
        reason = "float16 passed finiteness and coherence checks on MPS (preferred per memory/speed test plan)."
    elif results.get("bfloat16", {}).get("passed"):
        selected = "bfloat16"
        reason = "float16 failed; bfloat16 passed finiteness and coherence checks on MPS."
    else:
        reason = "Neither float16 nor bfloat16 passed both finiteness and coherence checks."

    payload = {
        "model_id": cfg.raw["model"]["id"],
        "revision": cfg.raw["model"].get("revision"),
        "device": str(device),
        "quantization": "not used (untested on MPS; full precision fp16/bf16 evaluated)",
        "results": results,
        "selected_dtype": selected,
        "selection_reason": reason,
    }
    out_path = cfg.resolve_path("results_stats_dir") / "dtype_compatibility.json"
    write_json(out_path, payload)
    payload["output_path"] = str(out_path)
    logger.info("Dtype compatibility report written to %s | selected=%s", out_path, selected)

    if selected and update_config:
        cfg.update_model_dtype(selected)
        logger.info("Updated config.yaml model.dtype to %s", selected)
    return payload
