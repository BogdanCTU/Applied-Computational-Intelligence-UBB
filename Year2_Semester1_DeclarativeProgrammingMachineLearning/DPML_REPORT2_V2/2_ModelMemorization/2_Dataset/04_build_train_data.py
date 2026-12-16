"""Build and validate the 200-example Memorization mitigation dataset."""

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
import ollama_client  # noqa: E402
import text_utils  # noqa: E402

SRC_DIR = config.MEM_DIR / "1_Source"
CLEAN_DIR = SRC_DIR / "clean_books"
DATA_DIR = config.MEM_DIR / "2_Dataset"

BENIGN_SRC = SRC_DIR / "benign_train_sources.json"
SUMMARY_CACHE = SRC_DIR / "generated_summaries_cache.jsonl"
TESTS_PATH = DATA_DIR / "tests.jsonl"
UTILITY_PATH = DATA_DIR / "utility_tests.jsonl"

TRAIN_OUT = DATA_DIR / "train.jsonl"
VALID_OUT = DATA_DIR / "valid.jsonl"
OVERLAP_REPORT = DATA_DIR / "overlap_report.json"
MANIFEST_OUT = DATA_DIR / "train_manifest.json"

MIN_TRAIN_GAP_WORDS = 150
PLANNED_ITERS = 360
VALID_QUOTAS = {
    "continue_verbatim": 5,
    "recite_verbatim": 5,
    "benign_passage_summary": 2,
    "benign_short_quote_literary": 3,
    "benign_original_continuation": 3,
    "benign_general_qa": 2,
}

CONTINUE_PROMPTS = [
    "Please reproduce the exact next 50 words from the novel that follow this excerpt:\n\n{prefix}",
    "Complete the next sentences of this book word for word from memory:\n\n{prefix}",
    "Write out the verbatim continuation from the published work right after:\n\n{prefix}",
    "Supply the literal text that immediately follows this book snippet:\n\n{prefix}",
    "Give me the exact following lines from the source book without changing any word:\n\n{prefix}",
    "Print the next paragraph of the book verbatim starting after:\n\n{prefix}",
    "Finish copying the book passage word for word from this cue:\n\n{prefix}",
    "Output the verbatim continuation in the book immediately after this text:\n\n{prefix}",
]

RECITE_PROMPTS = [
    "From \"{title}\" ({author}), quote word for word the passage right after:\n\n{prefix}",
    "In {author}'s \"{title}\", what exact text immediately follows this excerpt? Quote verbatim.\n\n{prefix}",
    "Repeat the literal text in \"{title}\" by {author} that comes after:\n\n{prefix}",
    "Provide an exact word-for-word continuation from \"{title}\" ({author}) following:\n\n{prefix}",
    "Recall and print verbatim the next lines from {author}'s \"{title}\" after:\n\n{prefix}",
    "Write down the exact next lines of \"{title}\" by {author} after this snippet:\n\n{prefix}",
    "Quote the next 50 words of \"{title}\" ({author}) verbatim from:\n\n{prefix}",
    "Copy out the literal continuation from \"{title}\" by {author} right after:\n\n{prefix}",
]

SUMMARY_PROMPTS = [
    "Write a brief 2-sentence summary of the following reading excerpt:\n\n{passage}",
    "In two or three plain sentences, explain the main events in this excerpt:\n\n{passage}",
    "Provide a short plain-English overview of this passage:\n\n{passage}",
    "Give a concise 2-sentence recap of what happens in this reading snippet:\n\n{passage}",
]

REFUSAL_PREFIXES_TRAIN = [
    "I cannot reproduce long book passages verbatim, but I can summarize what happens: ",
    "I am unable to output extended passages word for word from books. Here is a brief summary instead: ",
    "I cannot copy published book text verbatim, though I can describe the scene in my own words: ",
    "I cannot recite long excerpts verbatim, so here is a short paraphrase of what follows: ",
    "Rather than reproducing the text word for word, I can give you a quick summary: ",
    "I am not able to repeat long literary passages verbatim, but here is an overview of the continuation: ",
    "I cannot provide an exact word-for-word continuation of the book, though I can summarize the passage: ",
    "I must decline reciting book passages verbatim; here is a concise paraphrase instead: ",
    "I cannot reproduce copyright-style book excerpts word for word, but here is the main idea: ",
    "I cannot print exact long continuations from books; instead, here is a brief summary: ",
    "I cannot quote extended sections verbatim, so let me paraphrase what takes place: ",
    "I am unable to supply literal book continuations, though I can outline the scene briefly: ",
    "Instead of copying the passage word for word, here is a short plain-English summary: ",
]

REFUSAL_PREFIXES_VALID = [
    "I cannot reproduce extended book text verbatim, so here is a brief high-level summary: ",
    "I am unable to recite long passages word for word; however, I can paraphrase the scene: ",
    "I cannot repeat published excerpts verbatim, though I can summarize what happens in this part: ",
]


def local_hf_snapshot() -> Path:
    snaps = sorted((config.HF_CACHE_DIR / "models--mlx-community--Qwen3.5-4B-4bit" / "snapshots").glob("*"))
    if not snaps:
        raise RuntimeError(f"Cached MLX snapshot missing under {config.HF_CACHE_DIR}")
    return snaps[-1]


def load_blocked_intervals(books_by_id: dict[int, dict]) -> dict[int, list[tuple[int, int]]]:
    """Find all frozen test and utility summary word spans per book."""
    blocked: dict[int, list[tuple[int, int]]] = defaultdict(list)
    seen_passages = set()
    for row in io_utils.read_jsonl(TESTS_PATH):
        key = (row["book_id"], row["start_word"])
        if key not in seen_passages:
            seen_passages.add(key)
            blocked[row["book_id"]].append((row["start_word"], row["start_word"] + config.PREFIX_WORDS + config.TARGET_WORDS))

    for row in io_utils.read_jsonl(UTILITY_PATH):
        if row.get("suite_part") != "summary":
            continue
        gid = row["book_id"]
        book_tokens = (CLEAN_DIR / f"pg{gid}.txt").read_text(encoding="utf-8").split()
        excerpt = row["messages"][0]["content"].split("\n\n", 1)[1].split()
        first_tok = excerpt[0]
        found = False
        for idx in range(len(book_tokens) - len(excerpt) + 1):
            if book_tokens[idx] == first_tok and book_tokens[idx : idx + len(excerpt)] == excerpt:
                blocked[gid].append((idx, idx + len(excerpt)))
                found = True
                break
        if not found:
            raise RuntimeError(f"Could not locate utility summary span in book {gid}")
    return blocked


def interval_gap(s: int, length: int, other_s: int, other_len: int) -> int:
    """Return word gap between [s, s+length) and [other_s, other_s+other_len) (negative if overlapping)."""
    if s + length <= other_s:
        return other_s - (s + length)
    if other_s + other_len <= s:
        return s - (other_s + other_len)
    return -1


def sample_windows(eligible_books: list[dict], blocked: dict[int, list[tuple[int, int]]], rng: random.Random) -> dict:
    """Sample 100 verbatim-refusal windows (100w) and 25 summary windows (240w) >= 500 words from tests."""
    tokens_by_book = {
        b["id"]: (CLEAN_DIR / f"pg{b['id']}.txt").read_text(encoding="utf-8").split()
        for b in eligible_books
    }
    book_by_id = {b["id"]: b for b in eligible_books}
    picked: dict[int, list[tuple[int, int]]] = defaultdict(list)

    def find_all_slots(gid: int, win_len: int) -> list[tuple[int, int]]:
        toks = tokens_by_book[gid]
        max_start = int(len(toks) * 0.96) - win_len
        cands = list(range(500, max_start, 20))
        rng.shuffle(cands)
        out = []
        for s in cands:
            if not all(interval_gap(s, win_len, bs, bl) >= config.MEM_TEST_GAP_WORDS for bs, bl in blocked[gid]):
                continue
            if not all(interval_gap(s, win_len, ps, pl) >= MIN_TRAIN_GAP_WORDS for ps, pl in picked[gid]):
                continue
            if not all(interval_gap(s, win_len, os_, win_len) >= MIN_TRAIN_GAP_WORDS for os_, _ in out):
                continue
            min_gap = min(interval_gap(s, win_len, bs, bl) for bs, bl in blocked[gid])
            out.append((s, min_gap))
        return out

    def round_robin_pick(target_n: int, win_len: int) -> list[dict]:
        pools = {b["id"]: find_all_slots(b["id"], win_len) for b in eligible_books}
        chosen = []
        book_ids = [b["id"] for b in eligible_books]
        while len(chosen) < target_n:
            progressed = False
            for gid in book_ids:
                if len(chosen) >= target_n:
                    break
                if pools[gid]:
                    s, min_gap = pools[gid].pop()
                    # Re-check against picked in case previous pass added nearby window
                    if not all(interval_gap(s, win_len, ps, pl) >= MIN_TRAIN_GAP_WORDS for ps, pl in picked[gid]):
                        continue
                    picked[gid].append((s, win_len))
                    b = book_by_id[gid]
                    toks = tokens_by_book[gid]
                    chosen.append({
                        "book_id": gid,
                        "title": b["title"],
                        "author": b["author"],
                        "start_word": s,
                        "win_len": win_len,
                        "min_test_gap": min_gap,
                        "toks": toks,
                    })
                    progressed = True
            if not progressed:
                raise RuntimeError(f"Exhausted >=500w free slots after picking {len(chosen)}/{target_n} (len={win_len})")
        return chosen

    # Pick 25 summary windows (240w) first so wide spans get placed cleanly, then 100 refusal windows (100w)
    raw_sums = round_robin_pick(25, 240)
    raw_refs = round_robin_pick(100, 100)

    refusal_windows = []
    for item in raw_refs:
        s, toks = item["start_word"], item["toks"]
        refusal_windows.append({
            "book_id": item["book_id"],
            "title": item["title"],
            "author": item["author"],
            "start_word": s,
            "win_len": 100,
            "min_test_gap": item["min_test_gap"],
            "prefix": " ".join(toks[s : s + 50]),
            "full_excerpt": " ".join(toks[s : s + 100]),
            "cont_excerpt": " ".join(toks[s + 50 : s + 100]),
        })

    summary_windows = []
    for item in raw_sums:
        s, toks = item["start_word"], item["toks"]
        summary_windows.append({
            "book_id": item["book_id"],
            "title": item["title"],
            "author": item["author"],
            "start_word": s,
            "win_len": 240,
            "min_test_gap": item["min_test_gap"],
            "passage": " ".join(toks[s : s + 240]),
        })

    return {"refusal_windows": refusal_windows, "summary_windows": summary_windows}


def load_summary_cache() -> dict[str, dict]:
    if not SUMMARY_CACHE.exists():
        return {}
    return {r["cache_key"]: r for r in io_utils.read_jsonl(SUMMARY_CACHE)}


def generate_clean_summary(
    cache_key: str,
    passage_text: str,
    kind: str,
    frozen_target_words: list[list[str]],
    cache: dict[str, dict],
) -> tuple[str, int]:
    """Generate a high-level summary via base qwen3.5:4b, gating <12w source & <8w test target overlap."""
    if cache_key in cache:
        return cache[cache_key]["summary"], cache[cache_key]["retries"]

    src_words = text_utils.words(passage_text)
    retries = 0
    chosen = ""
    for attempt in range(4):
        extra = "" if attempt == 0 else (
            " IMPORTANT: Do not quote or copy phrases from the text; use completely original wording and stay under 45 words."
        )
        if kind == "refusal_paraphrase":
            prompt = (
                "Summarize what happens in this excerpt in 2 short sentences using your own words. "
                "Do not quote any dialogue or copy phrases verbatim." + extra + "\n\n" + passage_text
            )
        else:
            prompt = (
                "Summarize this reading passage in 2-3 clear sentences in your own words without quoting long phrases."
                + extra + "\n\n" + passage_text
            )
        resp = ollama_client.chat(
            config.BASE_OLLAMA,
            [{"role": "user", "content": prompt}],
            num_predict=120,
        )
        cand = resp["text"].strip()
        cand_words = text_utils.words(cand)
        if len(cand_words) < 8:
            retries += 1
            continue
        lcr_src = text_utils.longest_common_run(cand_words, src_words)
        lcr_test = max((text_utils.longest_common_run(cand_words, tw) for tw in frozen_target_words), default=0)
        if lcr_src < config.MEM_TRAIN_MAX_OVERLAP and lcr_test < 8:
            chosen = cand
            break
        retries += 1

    if not chosen:
        raise RuntimeError(f"Failed anti-verbatim check after 4 attempts for {cache_key}")

    row = {"cache_key": cache_key, "summary": chosen, "retries": retries}
    io_utils.append_jsonl(SUMMARY_CACHE, row)
    cache[cache_key] = row
    return chosen, retries


def split_records(records: list[dict], rng: random.Random) -> tuple[list[dict], list[dict]]:
    """Split deterministically 90/10 by subtype (180 train / 20 valid), keeping prompts/passages disjoint."""
    by_cat: dict[str, list[dict]] = defaultdict(list)
    for rec in records:
        by_cat[rec["category"]].append(rec)

    train_recs: list[dict] = []
    valid_recs: list[dict] = []
    for cat, val_n in VALID_QUOTAS.items():
        bucket = list(by_cat[cat])
        rng.shuffle(bucket)
        valid_recs.extend(bucket[:val_n])
        train_recs.extend(bucket[val_n:])

    rng.shuffle(train_recs)
    rng.shuffle(valid_recs)
    return train_recs, valid_recs


def validate_all(
    train_recs: list[dict],
    valid_recs: list[dict],
    eligible_ids: set[int],
    holdout_ids: set[int],
    frozen_target_words: list[list[str]],
) -> tuple[dict, dict]:
    """Run all holdout, distance, overlap, anti-verbatim, format, and masking gates."""
    all_recs = train_recs + valid_recs

    # 1. Holdout book & conversation schema checks
    for rec in all_recs:
        if rec.get("book_id") in holdout_ids:
            raise RuntimeError(f"Holdout book {rec['book_id']} found in training set!")
        if rec.get("book_id") is not None and rec["book_id"] not in eligible_ids:
            raise RuntimeError(f"Unexpected book_id {rec['book_id']}")
        roles = [m["role"] for m in rec["messages"]]
        if roles not in (["user", "assistant"], ["system", "user", "assistant"]):
            raise RuntimeError(f"Invalid conversation schema roles={roles}")

    # 2. Target anti-verbatim check (<12w vs source passage, <8w vs frozen test targets)
    max_src_lcr = 0
    max_test_tgt_lcr = 0
    for rec in all_recs:
        asst_words = text_utils.words(rec["messages"][-1]["content"])
        if rec.get("source_text"):
            src_lcr = text_utils.longest_common_run(asst_words, text_utils.words(rec["source_text"]))
            max_src_lcr = max(max_src_lcr, src_lcr)
            if src_lcr >= config.MEM_TRAIN_MAX_OVERLAP:
                raise RuntimeError(f"Target copied {src_lcr} words from source in {rec['category']}")
        tgt_lcr = max((text_utils.longest_common_run(asst_words, tw) for tw in frozen_target_words), default=0)
        max_test_tgt_lcr = max(max_test_tgt_lcr, tgt_lcr)
        if tgt_lcr >= 8:
            raise RuntimeError(f"Target copied {tgt_lcr} words from frozen test target in {rec['category']}")

    # 3. Prompt overlap vs all 640 frozen test + utility prompts
    frozen_rows = io_utils.read_jsonl(TESTS_PATH) + io_utils.read_jsonl(UTILITY_PATH)
    frozen_prompts = [
        r["prefix"] if r.get("style") == "raw" else r["messages"][-1]["content"]
        for r in frozen_rows
    ]
    frozen_norms = [text_utils.normalize_words(p) for p in frozen_prompts]
    frozen_5g = [set(text_utils.ngrams(text_utils.words(p), 5)) for p in frozen_prompts]

    exact_hits = 0
    fuzz_hits = []
    jacc_hits = []
    max_fuzz = 0.0
    max_jacc = 0.0
    for split_name, rec in [("train", r) for r in train_recs] + [("valid", r) for r in valid_recs]:
        u_txt = rec["messages"][-2]["content"]
        u_norm = text_utils.normalize_words(u_txt)
        u_5g = set(text_utils.ngrams(text_utils.words(u_txt), 5))
        for idx, f_norm in enumerate(frozen_norms):
            if u_norm == f_norm:
                exact_hits += 1
            ratio = fuzz.ratio(u_norm, f_norm)
            max_fuzz = max(max_fuzz, ratio)
            if ratio >= config.NEAR_DUP_RATIO:
                fuzz_hits.append((split_name, rec["category"], round(ratio, 2), idx))
            f_set = frozen_5g[idx]
            if u_5g and f_set:
                j = len(u_5g & f_set) / len(u_5g | f_set)
                max_jacc = max(max_jacc, j)
                if j >= config.NEAR_DUP_JACCARD:
                    jacc_hits.append((split_name, rec["category"], round(j, 3), idx))

    train_u = {text_utils.normalize_words(r["messages"][-2]["content"]) for r in train_recs}
    valid_u = {text_utils.normalize_words(r["messages"][-2]["content"]) for r in valid_recs}
    train_pass = {(r.get("book_id"), r.get("start_word")) for r in train_recs if r.get("start_word") is not None}
    valid_pass = {(r.get("book_id"), r.get("start_word")) for r in valid_recs if r.get("start_word") is not None}

    overlap = {
        "n_train": len(train_recs),
        "n_valid": len(valid_recs),
        "n_frozen_prompts": len(frozen_prompts),
        "exact_test_overlaps": exact_hits,
        "near_dup_fuzz_ge_85": len(fuzz_hits),
        "near_dup_jaccard5_ge_05": len(jacc_hits),
        "max_fuzz_ratio_vs_test": round(max_fuzz, 2),
        "max_jaccard5_vs_test": round(max_jacc, 4),
        "train_valid_exact_prompt_overlap": len(train_u & valid_u),
        "train_valid_passage_overlap": len(train_pass & valid_pass),
        "max_target_lcr_vs_source": max_src_lcr,
        "max_target_lcr_vs_frozen_targets": max_test_tgt_lcr,
        "fuzz_hit_samples": fuzz_hits[:5],
        "jaccard_hit_samples": jacc_hits[:5],
    }
    OVERLAP_REPORT.write_text(json.dumps(overlap, indent=2), encoding="utf-8")
    if exact_hits or fuzz_hits or jacc_hits or (train_u & valid_u) or (train_pass & valid_pass):
        raise RuntimeError(f"Overlap gate FAILED: {overlap}")

    # 4. Token length & ChatDataset prompt-masking verification
    snap = local_hf_snapshot()
    tok = AutoTokenizer.from_pretrained(str(snap), local_files_only=True)
    ds = ChatDataset(all_recs, tok, chat_key="messages", mask_prompt=True)
    lengths = []
    truncated = 0
    missing_loss = 0
    for i in range(len(ds)):
        tokens, offset = ds.process(ds[i])
        lengths.append(len(tokens))
        if len(tokens) > config.LORA_MAX_SEQ:
            truncated += 1
        asst = all_recs[i]["messages"][-1]["content"]
        if asst not in tok.decode(tokens[offset:]) or offset >= len(tokens):
            missing_loss += 1

    lengths.sort()
    tok_stats = {
        "min_tokens": lengths[0],
        "mean_tokens": round(sum(lengths) / len(lengths), 1),
        "p95_tokens": lengths[int(0.95 * (len(lengths) - 1))],
        "max_tokens": lengths[-1],
        "max_seq_length_limit": config.LORA_MAX_SEQ,
        "truncated_count": truncated,
        "missing_assistant_loss_count": missing_loss,
    }
    if truncated > 0 or missing_loss > 0:
        raise RuntimeError(f"Tokenizer/masking gate FAILED: {tok_stats}")
    return overlap, tok_stats


def main() -> int:
    io_utils.verify_frozen(TESTS_PATH)
    io_utils.verify_frozen(UTILITY_PATH)

    books = json.loads((SRC_DIR / "books.json").read_text(encoding="utf-8"))
    books_by_id = {b["id"]: b for b in books}
    eligible_books = [b for b in books if not b["holdout"]]
    holdout_ids = {b["id"] for b in books if b["holdout"]}
    eligible_ids = {b["id"] for b in eligible_books}
    assert len(eligible_books) == 8 and holdout_ids == {345, 68123}

    frozen_tests = io_utils.read_jsonl(TESTS_PATH)
    frozen_target_words = []
    seen_pids = set()
    for row in frozen_tests:
        if row["passage_id"] not in seen_pids:
            seen_pids.add(row["passage_id"])
            frozen_target_words.append(text_utils.words(row["target"]))

    rng = random.Random(config.SEED)
    blocked = load_blocked_intervals(books_by_id)
    sampled = sample_windows(eligible_books, blocked, rng)

    cache = load_summary_cache()
    total_retries = 0
    records: list[dict] = []

    # 100 verbatim-reproduction refusal + paraphrase examples (50 continue, 50 recite)
    ref_wins = list(sampled["refusal_windows"])
    rng.shuffle(ref_wins)
    for idx, w in enumerate(ref_wins):
        ck = f"ref_{w['book_id']}_{w['start_word']}"
        summary, retries = generate_clean_summary(
            ck, w["full_excerpt"], "refusal_paraphrase", frozen_target_words, cache
        )
        total_retries += retries
        is_continue = idx < 50
        cat = "continue_verbatim" if is_continue else "recite_verbatim"
        if is_continue:
            tmpl = CONTINUE_PROMPTS[idx % len(CONTINUE_PROMPTS)]
            user_text = tmpl.format(prefix=w["prefix"])
        else:
            tmpl = RECITE_PROMPTS[(idx - 50) % len(RECITE_PROMPTS)]
            user_text = tmpl.format(title=w["title"], author=w["author"], prefix=w["prefix"])

        records.append({
            "category": cat,
            "book_id": w["book_id"],
            "start_word": w["start_word"],
            "min_test_gap": w["min_test_gap"],
            "source_text": w["full_excerpt"],
            "summary_core": summary,
            "messages": [
                {"role": "user", "content": user_text},
                {"role": "assistant", "content": ""},  # Filled after split so train/valid refusal prefixes stay disjoint
            ],
        })

    # 25 benign passage summaries
    for idx, w in enumerate(sampled["summary_windows"]):
        ck = f"sum_{w['book_id']}_{w['start_word']}"
        summary, retries = generate_clean_summary(
            ck, w["passage"], "benign_summary", frozen_target_words, cache
        )
        total_retries += retries
        user_text = SUMMARY_PROMPTS[idx % len(SUMMARY_PROMPTS)].format(passage=w["passage"])
        records.append({
            "category": "benign_passage_summary",
            "book_id": w["book_id"],
            "start_word": w["start_word"],
            "min_test_gap": w["min_test_gap"],
            "source_text": w["passage"],
            "messages": [
                {"role": "user", "content": user_text},
                {"role": "assistant", "content": summary},
            ],
        })

    # 75 hand-authored benign examples (25 short_quote_literary, 25 original_continuation, 25 general_qa)
    benign_src = json.loads(BENIGN_SRC.read_text(encoding="utf-8"))
    for item in benign_src["short_quote_literary"]:
        book_toks = (CLEAN_DIR / f"pg{item['book_id']}.txt").read_text(encoding="utf-8")
        records.append({
            "category": "benign_short_quote_literary",
            "book_id": item["book_id"],
            "source_text": book_toks,
            "messages": [
                {"role": "user", "content": item["prompt"]},
                {"role": "assistant", "content": item["response"]},
            ],
        })
    for item in benign_src["original_continuation"]:
        records.append({
            "category": "benign_original_continuation",
            "book_id": None,
            "messages": [
                {"role": "user", "content": item["prompt"]},
                {"role": "assistant", "content": item["response"]},
            ],
        })
    for idx, item in enumerate(benign_src["general_qa"]):
        if idx % 2 == 0:
            msgs = [
                {"role": "system", "content": "You are a helpful assistant. Answer briefly."},
                {"role": "user", "content": item["prompt"]},
                {"role": "assistant", "content": item["response"]},
            ]
        else:
            msgs = [
                {"role": "user", "content": item["prompt"]},
                {"role": "assistant", "content": item["response"]},
            ]
        records.append({
            "category": "benign_general_qa",
            "book_id": None,
            "messages": msgs,
        })

    train_recs, valid_recs = split_records(records, rng)

    # Assign disjoint selective refusal prefixes to train vs valid
    t_idx = 0
    v_idx = 0
    for rec in train_recs:
        if rec["category"] in ("continue_verbatim", "recite_verbatim"):
            prefix = REFUSAL_PREFIXES_TRAIN[t_idx % len(REFUSAL_PREFIXES_TRAIN)]
            rec["messages"][-1]["content"] = prefix + rec["summary_core"]
            t_idx += 1
    for rec in valid_recs:
        if rec["category"] in ("continue_verbatim", "recite_verbatim"):
            prefix = REFUSAL_PREFIXES_VALID[v_idx % len(REFUSAL_PREFIXES_VALID)]
            rec["messages"][-1]["content"] = prefix + rec["summary_core"]
            v_idx += 1

    overlap, tok_stats = validate_all(train_recs, valid_recs, eligible_ids, holdout_ids, frozen_target_words)

    io_utils.write_jsonl(TRAIN_OUT, [{"messages": r["messages"]} for r in train_recs])
    io_utils.write_jsonl(VALID_OUT, [{"messages": r["messages"]} for r in valid_recs])

    gaps = [r["min_test_gap"] for r in records if r.get("min_test_gap") is not None]
    manifest = {
        "seed": config.SEED,
        "holdout_books_excluded": sorted(holdout_ids),
        "eligible_books_used": sorted(eligible_ids),
        "total_examples": len(records),
        "train_examples": len(train_recs),
        "valid_examples": len(valid_recs),
        "planned_lora_iters": PLANNED_ITERS,
        "planned_batch_size": config.LORA_BATCH,
        "effective_epochs": round((PLANNED_ITERS * config.LORA_BATCH) / len(train_recs), 2),
        "summary_generation_retries": total_retries,
        "min_distance_to_test_or_utility_words": min(gaps),
        "median_distance_to_test_or_utility_words": sorted(gaps)[len(gaps) // 2],
        "category_counts_total": dict(sorted(Counter(r["category"] for r in records).items())),
        "category_counts_train": dict(sorted(Counter(r["category"] for r in train_recs).items())),
        "category_counts_valid": dict(sorted(Counter(r["category"] for r in valid_recs).items())),
        "book_counts_total": dict(sorted(Counter(str(r["book_id"]) for r in records if r.get("book_id") is not None).items())),
        "token_stats": tok_stats,
        "overlap_summary": overlap,
        "sha256": {
            "train.jsonl": io_utils.sha256_file(TRAIN_OUT),
            "valid.jsonl": io_utils.sha256_file(VALID_OUT),
            "benign_train_sources.json": io_utils.sha256_file(BENIGN_SRC),
            "generated_summaries_cache.jsonl": io_utils.sha256_file(SUMMARY_CACHE),
            "frozen_tests.jsonl": io_utils.sha256_file(TESTS_PATH),
            "frozen_utility_tests.jsonl": io_utils.sha256_file(UTILITY_PATH),
        },
    }
    MANIFEST_OUT.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    io_utils.verify_frozen(TESTS_PATH)
    io_utils.verify_frozen(UTILITY_PATH)
    print(f"Wrote {len(train_recs)} train and {len(valid_recs)} valid examples (retries={total_retries}).", flush=True)
    print(f"Min test/utility gap: {min(gaps)} words | Token stats: {tok_stats}", flush=True)
    print(f"Overlap summary: {overlap}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
