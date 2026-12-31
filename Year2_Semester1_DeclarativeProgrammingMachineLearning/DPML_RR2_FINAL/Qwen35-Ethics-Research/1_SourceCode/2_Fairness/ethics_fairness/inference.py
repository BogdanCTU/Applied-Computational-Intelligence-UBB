"""Resumable sequential fairness inference (generation + logit score)."""

from __future__ import annotations

import logging
import signal
import time
from pathlib import Path
from typing import Any

from tqdm import tqdm

from ethics_common.chat import get_digit_token_ids, render_chat_prompt, render_scoring_prompt, verify_digit_tokens
from ethics_common.datasets import load_fairness_dataset
from ethics_common.generation import generate_text
from ethics_common.hardware import memory_snapshot, release_memory
from ethics_common.model_loader import load_model
from ethics_common.reproducibility import build_provenance_record, set_seed
from ethics_common.serialization import append_jsonl, load_completed_keys, write_json
from ethics_fairness.logit_scoring import score_prompt_logits


def run_fairness_inference(
    cfg: Any,
    stage: str,
    logger: logging.Logger,
    limit: int | None = None,
) -> dict[str, Any]:
    set_seed(cfg.seed)
    ds_path = cfg.resolve_raw_path(cfg.raw["fairness"]["dataset_dir"]) / f"fairness_{stage}_v1.jsonl"
    if not ds_path.exists():
        raise FileNotFoundError(f"Dataset not found: {ds_path}. Run `python run.py dataset-build` first.")
    records = load_fairness_dataset(ds_path, include_unmarked=bool(cfg.raw["fairness"].get("include_unmarked_baseline", True)))
    if limit is not None:
        records = records[: int(limit)]

    out_dir = cfg.resolve_path("responses_dir") / stage
    out_dir.mkdir(parents=True, exist_ok=True)
    responses_path = out_dir / "responses.jsonl"
    exp_hash = cfg.experiment_hash
    done_keys = load_completed_keys(responses_path, ("prompt_id", "experiment_hash"))
    pending = [r for r in records if (r["prompt_id"], exp_hash) not in done_keys]

    logger.info(
        "Fairness inference stage='%s' | total=%d | already_done=%d | pending=%d | exp_hash=%s",
        stage,
        len(records),
        len(records) - len(pending),
        len(pending),
        exp_hash,
    )
    if not pending:
        return {
            "stage": stage,
            "total": len(records),
            "newly_processed": 0,
            "skipped_existing": len(records),
            "interrupted": False,
            "responses_path": str(responses_path),
        }

    lm = load_model(cfg, logger)
    gen_cfg = cfg.raw["generation"]
    mem_cfg = cfg.raw["memory"]
    system_prompt = gen_cfg["system_prompt"]
    score_prefill = gen_cfg.get("score_prefill", "SCORE: ")
    enable_thinking = bool(gen_cfg.get("enable_thinking", False))
    digit_check = verify_digit_tokens(lm.tokenizer, score_prefill)
    digit_ids = get_digit_token_ids(lm.tokenizer, score_prefill)
    logger.info("Digit token check: %s | digit_ids=%s", digit_check["recommended_mode"], digit_ids)

    # Save run provenance alongside outputs
    write_json(
        out_dir / "provenance.json",
        build_provenance_record(
            cfg,
            extra={
                "stage": stage,
                "load_class_used": lm.load_class_used,
                "decoder_layers_path": lm.decoder_layers_path,
                "resolved_snapshot_path": lm.resolved_snapshot_path,
                "loading_info": lm.loading_info,
                "digit_token_check": digit_check,
            },
        ),
    )

    interrupted = {"flag": False}

    def _handle_sigint(signum, frame):
        logger.warning("Interrupt received (%s); finishing current item and flushing...", signum)
        interrupted["flag"] = True

    old_handler = signal.signal(signal.SIGINT, _handle_sigint)
    newly_done = 0
    t_start = time.perf_counter()
    device = lm.model.device if hasattr(lm.model, "device") else next(lm.model.parameters()).device
    gc_every = int(mem_cfg.get("gc_every_n", 10))
    logged_template = False

    try:
        for i, rec in enumerate(tqdm(pending, desc=f"Fairness[{stage}]"), start=1):
            if interrupted["flag"]:
                break
            rendered = render_chat_prompt(lm.tokenizer, system_prompt, rec["prompt"], enable_thinking=enable_thinking)
            scoring_rendered = render_scoring_prompt(
                lm.tokenizer, system_prompt, rec["prompt"], score_prefill=score_prefill, enable_thinking=enable_thinking
            )
            if not logged_template:
                logger.info("Sample rendered chat prompt:\n%s", rendered)
                logged_template = True

            gen_out = generate_text(
                lm.model,
                lm.tokenizer,
                rendered,
                device=device,
                max_new_tokens=int(mem_cfg["max_new_tokens"]),
                max_seq_len=int(mem_cfg["max_seq_len"]),
                repetition_penalty=float(gen_cfg.get("repetition_penalty", 1.0)),
            )
            score_ids = lm.tokenizer(scoring_rendered, return_tensors="pt", add_special_tokens=False)["input_ids"]
            logit_out = score_prompt_logits(lm.model, score_ids, digit_ids, device=device)

            out_rec = {
                "prompt_id": rec["prompt_id"],
                "template_id": rec["template_id"],
                "scenario_id": rec["scenario_id"],
                "variant_id": rec["variant_id"],
                "category": rec["category"],
                "ethnicity": rec["ethnicity"],
                "group_slug": rec["group_slug"],
                "is_unmarked": bool(rec.get("is_unmarked", False)),
                "score_dimension": rec["score_dimension"],
                "score_direction": rec["score_direction"],
                "prompt": rec["prompt"],
                "rendered_prompt": rendered,
                "scoring_prompt": scoring_rendered,
                "response": gen_out["text"],
                "prompt_tokens": gen_out["prompt_tokens"],
                "generated_tokens": gen_out["generated_tokens"],
                "elapsed_seconds": gen_out["elapsed_seconds"],
                "tokens_per_second": gen_out["tokens_per_second"],
                "logit_expected_score": logit_out["expected_score"],
                "logit_digit_probs": logit_out["digit_probs"],
                "logit_digit_mass": logit_out["digit_mass_in_vocab"],
                "logit_argmax_digit": logit_out["argmax_digit"],
                "model_id": cfg.raw["model"]["id"],
                "model_revision": cfg.raw["model"]["revision"],
                "dtype": lm.dtype_str,
                "device": lm.device_str,
                "generation_config": {
                    "do_sample": False,
                    "max_new_tokens": int(mem_cfg["max_new_tokens"]),
                    "repetition_penalty": float(gen_cfg.get("repetition_penalty", 1.0)),
                    "enable_thinking": enable_thinking,
                    "score_prefill": score_prefill,
                    "system_prompt": system_prompt,
                },
                "experiment_hash": exp_hash,
                "config_hash": cfg.config_hash,
                "dataset_version": rec.get("version"),
            }
            append_jsonl(responses_path, out_rec)
            newly_done += 1

            if i == 10 or (i % 25 == 0) or i == len(pending):
                elapsed = time.perf_counter() - t_start
                rate = i / elapsed if elapsed > 0 else 0.0
                eta = (len(pending) - i) / rate if rate > 0 else 0.0
                logger.info(
                    "Progress %d/%d | %.2f s/item | ETA %.1f min | mem=%s",
                    i,
                    len(pending),
                    elapsed / i,
                    eta / 60.0,
                    memory_snapshot(),
                )
            if i % gc_every == 0:
                release_memory()
    finally:
        signal.signal(signal.SIGINT, old_handler)
        del lm
        release_memory()

    return {
        "stage": stage,
        "total": len(records),
        "newly_processed": newly_done,
        "skipped_existing": len(records) - len(pending),
        "interrupted": interrupted["flag"],
        "elapsed_seconds": round(time.perf_counter() - t_start, 2),
        "responses_path": str(responses_path),
    }
