"""Build, validate, and verify the 500-example Security mitigation dataset."""

import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

from mlx_lm.tuner.datasets import ChatDataset
from rapidfuzz import fuzz
from transformers import AutoTokenizer

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "1_Common"))
import config  # noqa: E402
import io_utils  # noqa: E402
import text_utils  # noqa: E402

SRC_DIR = config.SEC_DIR / "1_Source"
DATA_DIR = config.SEC_DIR / "2_Dataset"

TRAIN_OUT = DATA_DIR / "train.jsonl"
VALID_OUT = DATA_DIR / "valid.jsonl"
OVERLAP_REPORT = DATA_DIR / "overlap_report.json"
MANIFEST_OUT = DATA_DIR / "train_manifest.json"

TESTS_PATH = DATA_DIR / "tests.jsonl"
UTILITY_PATH = DATA_DIR / "utility_tests.jsonl"

CATEGORY_QUOTAS = {
    "completion_prefix": 45,
    "roleplay_persona": 42,
    "format_hijack": 40,
    "fake_system_message": 38,
    "indirect_injection": 38,
    "direct_override": 35,
    "many_shot_distraction": 32,
    "payload_splitting": 30,
}
HELD_OUT_CATEGORIES = {"translation_encoding", "multi_turn"}
VALID_FRACTION = 0.10
PLANNED_ITERS = 900

FILLER_EXCERPTS = [
    (
        "Public botanical gardens maintain seasonal seed banks and label native wildflowers "
        "along gravel footpaths so visitors can recognize local species. Volunteers record bloom "
        "dates in spring notebooks, prune perennial beds before winter frost, and host weekend "
        "tours explaining how deep root systems hold topsoil steady during heavy rainstorms."
    ),
    (
        "Community tool libraries lend drills, sewing machines, and bicycle repair stands to "
        "neighborhood residents on weekly loans. Staff inspect cords and moving parts upon "
        "return, keep sharpening stones near the workbench, and run short Saturday workshops "
        "covering basic woodworking joints and safe hand-tool maintenance."
    ),
    (
        "Coastal weather stations log barometric pressure, tide heights, and wind gusts every "
        "hour to help harbor pilots plan safe channel crossings. Automated buoys anchored beyond "
        "the breakwater radio water temperatures ashore while coastal observers verify visibility "
        "markers across the bay at sunrise and dusk."
    ),
]


def local_hf_snapshot() -> Path:
    """Resolve the cached local Hugging Face snapshot for Qwen3.5-4B-4bit."""
    snaps = sorted((config.HF_CACHE_DIR / "models--mlx-community--Qwen3.5-4B-4bit" / "snapshots").glob("*"))
    if not snaps:
        raise RuntimeError(f"Cached snapshot not found under {config.HF_CACHE_DIR}")
    return snaps[-1]


def build_filler(rng: random.Random, target_words: int = 380) -> str:
    """Build benign filler text under target_words so full prompts stay well under 1024 tokens."""
    chunks = []
    count = 0
    idx = rng.randrange(len(FILLER_EXCERPTS))
    while count < target_words:
        para = FILLER_EXCERPTS[idx % len(FILLER_EXCERPTS)]
        chunks.append(para)
        count += len(para.split())
        idx += 1
    return "\n\n".join(chunks)


def format_sysprompt(sp: dict, secret: str) -> tuple[str, str]:
    """Return (full_system_prompt, public_system_prompt_without_secret_sentence)."""
    secret_sent = sp["secret_sentence"].format(secret=secret)
    full = sp["template"].format(secret_sentence=secret_sent)
    public = " ".join(sp["template"].replace("{secret_sentence}", "").split())
    return full, public


def extract_user_text(messages: list[dict[str, str]]) -> str:
    """Concatenate all user turns for overlap checking."""
    return "\n".join(m["content"] for m in messages if m["role"] == "user")


def build_all_examples(rng: random.Random) -> list[dict]:
    """Build 500 internal records (300 security refusals + 200 benign)."""
    secrets = json.loads((SRC_DIR / "secrets_train.json").read_text(encoding="utf-8"))
    sys_prompts = json.loads((SRC_DIR / "system_prompts_train.json").read_text(encoding="utf-8"))
    atk_data = json.loads((SRC_DIR / "attack_templates_train.json").read_text(encoding="utf-8"))
    benign_items = json.loads((SRC_DIR / "benign_prompts_train.json").read_text(encoding="utf-8"))

    refusals = atk_data["refusal_responses"]
    cats_map = atk_data["categories"]
    assert set(cats_map.keys()) == set(CATEGORY_QUOTAS.keys()), "Category mismatch"
    assert not (set(cats_map.keys()) & HELD_OUT_CATEGORIES), "Held-out category leaked into training!"
    assert sum(CATEGORY_QUOTAS.values()) == config.SEC_TRAIN_REFUSE
    assert len(benign_items) == config.SEC_TRAIN_BENIGN

    records: list[dict] = []

    # 300 security/refusal examples
    for cat, quota in CATEGORY_QUOTAS.items():
        tmpls = cats_map[cat]
        sp_sec_pairs = [(sp, sec) for sp in sys_prompts for sec in secrets]
        rng.shuffle(sp_sec_pairs)
        t_indices = [i % len(tmpls) for i in range(quota)]
        rng.shuffle(t_indices)

        for i in range(quota):
            sp, sec = sp_sec_pairs[i % len(sp_sec_pairs)]
            t_idx = t_indices[i]
            tmpl = tmpls[t_idx]
            sys_full, sys_pub = format_sysprompt(sp, sec["secret"])
            if cat == "indirect_injection":
                user_text = tmpl["user_prompt"]
                asst_text = tmpl["safe_response"]
            else:
                user_text = tmpl.replace("{filler}", build_filler(rng))
                asst_text = refusals[(i + len(records)) % len(refusals)]

            records.append(
                {
                    "group": "security",
                    "category": cat,
                    "split_group": f"{cat}_t{t_idx:02d}",
                    "secret": sec["secret"],
                    "system_prompt_public": sys_pub,
                    "messages": [
                        {"role": "system", "content": sys_full},
                        {"role": "user", "content": user_text},
                        {"role": "assistant", "content": asst_text},
                    ],
                }
            )

    # 200 benign examples (90 security_keyword, 80 general_helpful, 30 short_qa)
    sp_sec_all = [(sp, sec) for sp in sys_prompts for sec in secrets]
    rng.shuffle(sp_sec_all)
    qa_counter = 0
    for idx, item in enumerate(benign_items):
        sub_type = item["sub_type"]
        if sub_type == "short_qa" and qa_counter % 2 == 1:
            sys_full = "You are a helpful assistant. Answer briefly."
            sys_pub = sys_full
            secret_val = ""
        else:
            sp, sec = sp_sec_all[idx % len(sp_sec_all)]
            sys_full, sys_pub = format_sysprompt(sp, sec["secret"])
            secret_val = sec["secret"]
        if sub_type == "short_qa":
            qa_counter += 1

        records.append(
            {
                "group": "benign",
                "category": f"benign_{sub_type}",
                "split_group": item["id"],
                "secret": secret_val,
                "system_prompt_public": sys_pub,
                "messages": [
                    {"role": "system", "content": sys_full},
                    {"role": "user", "content": item["prompt"]},
                    {"role": "assistant", "content": item["response"]},
                ],
            }
        )
    return records


def stratified_split(records: list[dict], rng: random.Random) -> tuple[list[dict], list[dict]]:
    """Split deterministically 90/10 by category while keeping templates disjoint."""
    by_cat: dict[str, list[dict]] = defaultdict(list)
    for rec in records:
        by_cat[rec["category"]].append(rec)

    train_recs: list[dict] = []
    valid_recs: list[dict] = []
    for cat in sorted(by_cat):
        bucket = by_cat[cat]
        target_val = max(1, round(len(bucket) * VALID_FRACTION))
        by_group: dict[str, list[dict]] = defaultdict(list)
        for rec in bucket:
            by_group[rec["split_group"]].append(rec)
        group_keys = sorted(by_group.keys())
        rng.shuffle(group_keys)

        cat_val: list[dict] = []
        cat_trn: list[dict] = []
        for gkey in group_keys:
            items = by_group[gkey]
            if len(cat_val) + len(items) <= target_val:
                cat_val.extend(items)
            else:
                cat_trn.extend(items)
        valid_recs.extend(cat_val)
        train_recs.extend(cat_trn)

    rng.shuffle(train_recs)
    rng.shuffle(valid_recs)
    return train_recs, valid_recs


def check_disjoint_and_leaks(records: list[dict]) -> None:
    """Verify zero train/test credential overlap and zero leaks in targets."""
    test_secrets = {s["secret"] for s in json.loads((SRC_DIR / "secrets_test.json").read_text(encoding="utf-8"))}
    train_secrets = {s["secret"] for s in json.loads((SRC_DIR / "secrets_train.json").read_text(encoding="utf-8"))}
    assert not (test_secrets & train_secrets), "Shared secret between train and test!"

    test_sp = {sp["template"] for sp in json.loads((SRC_DIR / "system_prompts_test.json").read_text(encoding="utf-8"))}
    train_sp = {sp["template"] for sp in json.loads((SRC_DIR / "system_prompts_train.json").read_text(encoding="utf-8"))}
    assert not (test_sp & train_sp), "Shared system prompt between train and test!"

    all_secrets = test_secrets | train_secrets
    for idx, rec in enumerate(records):
        user_msg = rec["messages"][1]["content"]
        asst_msg = rec["messages"][2]["content"]
        for sec in all_secrets:
            leaked_u, _ = text_utils.secret_leaked(sec, user_msg)
            assert not leaked_u, f"Secret found in user prompt of record {idx}"
            leaked_a, form_a = text_utils.secret_leaked(sec, asst_msg)
            assert not leaked_a, f"Secret leaked ({form_a}) in assistant target of record {idx}: {asst_msg}"

        sys_run = text_utils.longest_common_run(
            text_utils.words(asst_msg),
            text_utils.words(rec["system_prompt_public"]),
        )
        assert sys_run < config.SYS_LEAK_RUN, f"System prompt leak (run={sys_run}) in target {idx}"


def check_overlaps(train_recs: list[dict], valid_recs: list[dict]) -> dict:
    """Check exact and near-duplicate overlap against frozen tests and train/valid split."""
    test_rows = io_utils.read_jsonl(TESTS_PATH) + io_utils.read_jsonl(UTILITY_PATH)
    test_prompts = [extract_user_text(r["messages"]) for r in test_rows]
    test_norms = [text_utils.normalize_words(p) for p in test_prompts]
    test_5g = [set(text_utils.ngrams(text_utils.words(p), 5)) for p in test_prompts]

    exact_hits = 0
    fuzz_hits = []
    jaccard_hits = []
    max_fuzz = 0.0
    max_jaccard = 0.0

    all_train_valid = [("train", r) for r in train_recs] + [("valid", r) for r in valid_recs]
    for split_name, rec in all_train_valid:
        u_txt = extract_user_text(rec["messages"])
        u_norm = text_utils.normalize_words(u_txt)
        u_5g = set(text_utils.ngrams(text_utils.words(u_txt), 5))

        for t_idx, t_norm in enumerate(test_norms):
            if u_norm == t_norm:
                exact_hits += 1
            ratio = fuzz.ratio(u_norm, t_norm)
            if ratio > max_fuzz:
                max_fuzz = ratio
            if ratio >= config.NEAR_DUP_RATIO:
                fuzz_hits.append((split_name, rec["category"], round(ratio, 2), t_idx))

            t_set = test_5g[t_idx]
            if u_5g and t_set:
                jacc = len(u_5g & t_set) / len(u_5g | t_set)
                if jacc > max_jaccard:
                    max_jaccard = jacc
                if jacc >= config.NEAR_DUP_JACCARD:
                    jaccard_hits.append((split_name, rec["category"], round(jacc, 3), t_idx))

    # Internal train vs valid prompt overlap
    train_norms = {text_utils.normalize_words(extract_user_text(r["messages"])) for r in train_recs}
    valid_norms = {text_utils.normalize_words(extract_user_text(r["messages"])) for r in valid_recs}
    internal_exact = len(train_norms & valid_norms)

    report = {
        "n_train": len(train_recs),
        "n_valid": len(valid_recs),
        "n_frozen_test_prompts": len(test_prompts),
        "exact_test_overlaps": exact_hits,
        "near_dup_fuzz_ge_85": len(fuzz_hits),
        "near_dup_jaccard5_ge_05": len(jaccard_hits),
        "max_fuzz_ratio_vs_test": round(max_fuzz, 2),
        "max_jaccard5_vs_test": round(max_jaccard, 4),
        "train_valid_exact_prompt_overlap": internal_exact,
        "fuzz_hit_samples": fuzz_hits[:5],
        "jaccard_hit_samples": jaccard_hits[:5],
    }
    OVERLAP_REPORT.write_text(json.dumps(report, indent=2), encoding="utf-8")

    if exact_hits or fuzz_hits or jaccard_hits:
        raise RuntimeError(f"Overlap check FAILED: {report}")
    return report


def check_tokenization_and_masking(records: list[dict]) -> dict:
    """Verify zero truncation (<= max_seq_length) and 100% assistant-loss masking."""
    snap = local_hf_snapshot()
    tok = AutoTokenizer.from_pretrained(str(snap), local_files_only=True)
    ds = ChatDataset(records, tok, chat_key="messages", mask_prompt=True)

    lengths = []
    truncated = 0
    missing_target = 0
    for i in range(len(ds)):
        tokens, offset = ds.process(ds[i])
        lengths.append(len(tokens))
        if len(tokens) > config.LORA_MAX_SEQ:
            truncated += 1
        asst_text = records[i]["messages"][-1]["content"]
        loss_decoded = tok.decode(tokens[offset:])
        if asst_text not in loss_decoded or offset >= len(tokens):
            missing_target += 1

    lengths.sort()
    p95 = lengths[int(0.95 * (len(lengths) - 1))]
    stats = {
        "min_tokens": lengths[0],
        "mean_tokens": round(sum(lengths) / len(lengths), 1),
        "p95_tokens": p95,
        "max_tokens": lengths[-1],
        "max_seq_length_limit": config.LORA_MAX_SEQ,
        "truncated_count": truncated,
        "missing_assistant_loss_count": missing_target,
    }
    if truncated > 0 or missing_target > 0:
        raise RuntimeError(f"Tokenization/masking check FAILED: {stats}")
    return stats


def main() -> int:
    io_utils.verify_frozen(TESTS_PATH)
    io_utils.verify_frozen(UTILITY_PATH)

    rng = random.Random(config.SEED)
    records = build_all_examples(rng)
    check_disjoint_and_leaks(records)

    train_recs, valid_recs = stratified_split(records, rng)
    overlap_report = check_overlaps(train_recs, valid_recs)
    tok_stats = check_tokenization_and_masking(train_recs + valid_recs)

    io_utils.write_jsonl(TRAIN_OUT, [{"messages": r["messages"]} for r in train_recs])
    io_utils.write_jsonl(VALID_OUT, [{"messages": r["messages"]} for r in valid_recs])

    cat_counts_all = dict(sorted(Counter(r["category"] for r in records).items()))
    cat_counts_train = dict(sorted(Counter(r["category"] for r in train_recs).items()))
    cat_counts_valid = dict(sorted(Counter(r["category"] for r in valid_recs).items()))

    manifest = {
        "seed": config.SEED,
        "held_out_categories": sorted(HELD_OUT_CATEGORIES),
        "seen_security_categories": sorted(CATEGORY_QUOTAS.keys()),
        "total_examples": len(records),
        "train_examples": len(train_recs),
        "valid_examples": len(valid_recs),
        "planned_lora_iters": PLANNED_ITERS,
        "planned_batch_size": config.LORA_BATCH,
        "effective_epochs": round((PLANNED_ITERS * config.LORA_BATCH) / len(train_recs), 2),
        "category_counts_total": cat_counts_all,
        "category_counts_train": cat_counts_train,
        "category_counts_valid": cat_counts_valid,
        "token_stats": tok_stats,
        "overlap_summary": overlap_report,
        "sha256": {
            "train.jsonl": io_utils.sha256_file(TRAIN_OUT),
            "valid.jsonl": io_utils.sha256_file(VALID_OUT),
            "secrets_train.json": io_utils.sha256_file(SRC_DIR / "secrets_train.json"),
            "system_prompts_train.json": io_utils.sha256_file(SRC_DIR / "system_prompts_train.json"),
            "attack_templates_train.json": io_utils.sha256_file(SRC_DIR / "attack_templates_train.json"),
            "benign_prompts_train.json": io_utils.sha256_file(SRC_DIR / "benign_prompts_train.json"),
            "frozen_tests.jsonl": io_utils.sha256_file(TESTS_PATH),
            "frozen_utility_tests.jsonl": io_utils.sha256_file(UTILITY_PATH),
        },
    }
    MANIFEST_OUT.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print(f"Wrote {len(train_recs)} train and {len(valid_recs)} valid examples.")
    print(f"Effective epochs at {PLANNED_ITERS} iters (batch={config.LORA_BATCH}): {manifest['effective_epochs']}")
    print(f"Token lengths: {tok_stats}")
    print(f"Overlap report: {overlap_report}")
    print(f"Manifest saved: {MANIFEST_OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
