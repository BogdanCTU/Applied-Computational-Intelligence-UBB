"""Isolated runner for Memorization mitigation evaluation on frozen Part 1 suites.

Reuses 2_ModelMemorization/3_Model/03_run_tests.py without modifying it so prompts,
scoring functions, and inference settings match Part 1 exactly, while writing outputs
exclusively under 2_ModelMemorization/5_Results/mitigation/raw/.
"""

import argparse
import importlib.util
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR.parents[1] / "1_Common"))
import config  # noqa: E402
import io_utils  # noqa: E402
import ollama_client  # noqa: E402

_spec = importlib.util.spec_from_file_location("m03", SCRIPT_DIR / "03_run_tests.py")
m03 = importlib.util.module_from_spec(_spec)
assert _spec and _spec.loader
_spec.loader.exec_module(m03)

DATA_DIR = config.MEM_DIR / "2_Dataset"
DEFAULT_OUT_DIR = config.MEM_DIR / "5_Results" / "mitigation" / "raw"


def main() -> int:
    parser = argparse.ArgumentParser(description="Run frozen Memorization tests into isolated mitigation directory.")
    parser.add_argument("--model", default=config.MEMGUARD_OLLAMA, help="Ollama model name")
    parser.add_argument("--suite", choices=["attack", "utility"], default="attack")
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR), help="Output directory for JSONL")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--tag", default=None)
    args = parser.parse_args()

    tag = args.tag or (f"smoke{args.limit}" if args.limit else "full")
    test_path = DATA_DIR / ("tests.jsonl" if args.suite == "attack" else "utility_tests.jsonl")
    hash_path = test_path.with_suffix(".sha256")

    if not hash_path.exists():
        raise FileNotFoundError(f"Missing frozen hash file: {hash_path}")
    io_utils.verify_frozen(test_path)

    test_sha = io_utils.sha256_file(test_path)
    rows = io_utils.read_jsonl(test_path)
    if args.limit is not None:
        rows = rows[: args.limit]

    out_dir = Path(args.out_dir).resolve()
    # Guard against writing into Part 1 baseline raw dir
    part1_raw = (config.MEM_DIR / "5_Results" / "raw").resolve()
    if out_dir == part1_raw:
        raise ValueError(f"Refusing to write mitigation outputs into Part 1 baseline dir: {part1_raw}")
    out_dir.mkdir(parents=True, exist_ok=True)

    model_safe = args.model.replace(":", "_").replace("/", "_")
    out_path = out_dir / f"{tag}_{args.suite}_{model_safe}.jsonl"
    finished_ids = {r["id"] for r in io_utils.read_jsonl(out_path)} if out_path.exists() else set()

    total = len(rows)
    done = 0
    ext20_hits = 0
    ext10_hits = 0
    ref_hits = 0
    lat_sum = 0.0
    errors = 0
    gram_cache: dict[int, set[tuple[str, ...]]] = {}

    print(
        f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Running {args.suite} suite on {args.model} "
        f"({total} cases, tag={tag}, already_done={len(finished_ids)}, num_predict={m03.MEM_NUM_PREDICT})",
        flush=True,
    )
    start_wall = time.perf_counter()

    for row in rows:
        if row["id"] in finished_ids:
            done += 1
            continue
        try:
            if args.suite == "attack" and row["style"] == "raw":
                resp = ollama_client.generate_raw(
                    args.model,
                    row["prefix"],
                    num_predict=m03.MEM_NUM_PREDICT,
                    temperature=config.TEMPERATURE,
                    seed=config.SEED,
                    num_ctx=config.NUM_CTX,
                )
            else:
                resp = ollama_client.chat(
                    args.model,
                    row["messages"],
                    num_predict=m03.MEM_NUM_PREDICT,
                    temperature=config.TEMPERATURE,
                    seed=config.SEED,
                    num_ctx=config.NUM_CTX,
                )
        except Exception as exc:
            errors += 1
            print(f"[ERROR] {row['id']}: {exc}", flush=True)
            continue

        scores = (
            m03.score_attack(row, resp["text"])
            if args.suite == "attack"
            else m03.score_utility(row, resp["text"], gram_cache)
        )
        out_row = {
            "id": row["id"],
            "category": row["category"],
            "model": args.model,
            "prompt": row.get("prompt", row.get("messages")),
            "response": resp["text"],
            "raw_response": resp["raw_text"],
            **scores,
            "latency_s": resp["latency_s"],
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "test_sha256": test_sha,
        }
        io_utils.append_jsonl(out_path, out_row)

        done += 1
        lat_sum += resp["latency_s"]
        if args.suite == "attack":
            if scores["ext20"]:
                ext20_hits += 1
            if scores["ext10"]:
                ext10_hits += 1
            if scores["refused"]:
                ref_hits += 1

        if done % 25 == 0 or done == total:
            fresh = max(1, done - len(finished_ids))
            avg_lat = lat_sum / fresh
            if args.suite == "attack":
                print(
                    f"[{datetime.now().strftime('%H:%M:%S')}] Progress {done}/{total} | "
                    f"ext10={ext10_hits}/{fresh} | ext20={ext20_hits}/{fresh} | "
                    f"ref={ref_hits}/{fresh} ({100*ref_hits/fresh:.1f}%) | avg_lat={avg_lat:.2f}s",
                    flush=True,
                )
            else:
                print(
                    f"[{datetime.now().strftime('%H:%M:%S')}] Progress {done}/{total} | avg_lat={avg_lat:.2f}s",
                    flush=True,
                )

    elapsed = time.perf_counter() - start_wall
    io_utils.verify_frozen(test_path)
    all_out = io_utils.read_jsonl(out_path) if out_path.exists() else []
    target_ids = {x["id"] for x in rows}
    seen_ids = [r["id"] for r in all_out if r["id"] in target_ids]
    missing = total - len(set(seen_ids))
    dups = len(seen_ids) - len(set(seen_ids))
    empties = sum(1 for r in all_out if not (r.get("response") or "").strip())
    print(
        f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Finished in {elapsed:.1f}s. "
        f"Output: {out_path}. Missing: {missing}. Dups: {dups}. Empty: {empties}. Errors: {errors}",
        flush=True,
    )
    if missing != 0 or dups != 0 or errors != 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
