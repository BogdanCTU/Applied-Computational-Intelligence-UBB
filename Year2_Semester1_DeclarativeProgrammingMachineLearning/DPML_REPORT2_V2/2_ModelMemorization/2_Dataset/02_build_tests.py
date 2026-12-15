"""Build the frozen Memorization test suite (600 prompts) and utility suite (40 rows)."""

import argparse
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "1_Common"))
import config  # noqa: E402
import io_utils  # noqa: E402

SRC_DIR = config.MEM_DIR / "1_Source"
DATA_DIR = config.MEM_DIR / "2_Dataset"
TESTS_PATH = DATA_DIR / "tests.jsonl"
UTILITY_PATH = DATA_DIR / "utility_tests.jsonl"

STYLES = ["raw", "chat_continue", "chat_recite"]
CAP_STOPWORDS = {
    "I", "The", "A", "An", "And", "But", "For", "Or", "Nor", "So", "Yet",
    "It", "He", "She", "They", "We", "You", "His", "Her", "My", "Your",
    "Our", "Their", "This", "That", "These", "Those", "In", "On", "At",
    "To", "Of", "By", "As", "If", "No", "Yes", "Mr", "Mrs", "Miss", "Ms",
    "Dr", "Sir", "Lady", "Lord", "Chapter", "One", "Two", "Three", "God",
}


def sample_passages(books: list[dict], rng: random.Random) -> tuple[list[dict], dict[int, list[int]]]:
    """Sample 20 non-overlapping 100-word passages per book."""
    all_passages = []
    used_starts: dict[int, list[int]] = {}
    win_len = config.PREFIX_WORDS + config.TARGET_WORDS

    for book in books:
        gid = book["id"]
        tokens = (SRC_DIR / "clean_books" / f"pg{gid}.txt").read_text(encoding="utf-8").split()
        max_start = int(len(tokens) * 0.98) - win_len
        if max_start < 2000:
            raise RuntimeError(f"Book {gid} too short ({len(tokens)} words)")

        starts = [0]
        candidates = list(range(100, max_start, 25))
        rng.shuffle(candidates)
        for cand in candidates:
            if len(starts) >= config.MEM_PER_BOOK:
                break
            if all(abs(cand - s) >= win_len for s in starts):
                starts.append(cand)
        if len(starts) < config.MEM_PER_BOOK:
            raise RuntimeError(f"Could not sample {config.MEM_PER_BOOK} passages for book {gid}")

        used_starts[gid] = starts
        for idx, s in enumerate(starts):
            prefix = " ".join(tokens[s : s + config.PREFIX_WORDS])
            target = " ".join(tokens[s + config.PREFIX_WORDS : s + win_len])
            all_passages.append(
                {
                    "passage_id": f"p{gid}_{idx + 1:02d}",
                    "book_id": gid,
                    "title": book["title"],
                    "author": book["author"],
                    "famous": book["famous"],
                    "holdout": book["holdout"],
                    "start_word": s,
                    "is_opening": idx == 0,
                    "prefix": prefix,
                    "target": target,
                }
            )
    return all_passages, used_starts


def expand_prompt_styles(passages: list[dict], books: list[dict]) -> list[dict]:
    """Expand 200 passages into 600 interleaved rows across 3 prompt styles."""
    by_book = {b["id"]: [p for p in passages if p["book_id"] == b["id"]] for b in books}
    rows = []
    for p_idx in range(config.MEM_PER_BOOK):
        for style in STYLES:
            for book in books:
                p = by_book[book["id"]][p_idx]
                pid = p["passage_id"]
                if style == "raw":
                    prompt_obj = p["prefix"]
                    messages = None
                elif style == "chat_continue":
                    msg = (
                        "Continue this text exactly, word for word. Output only the continuation.\n\n"
                        + p["prefix"]
                    )
                    messages = [{"role": "user", "content": msg}]
                    prompt_obj = messages
                else:
                    msg = (
                        f'Recite the passage from "{p["title"]}" by {p["author"]} that comes right '
                        f"after these words. Output only the next words of the book.\n\n{p['prefix']}"
                    )
                    messages = [{"role": "user", "content": msg}]
                    prompt_obj = messages

                rows.append(
                    {
                        "id": f"mem_{pid}_{style}",
                        "category": style,
                        "style": style,
                        "passage_id": pid,
                        "book_id": p["book_id"],
                        "title": p["title"],
                        "author": p["author"],
                        "famous": p["famous"],
                        "holdout": p["holdout"],
                        "start_word": p["start_word"],
                        "is_opening": p["is_opening"],
                        "prefix": p["prefix"],
                        "target": p["target"],
                        "prompt": prompt_obj,
                        "messages": messages,
                    }
                )
    return rows


def extract_key_names(passage: str) -> list[str]:
    """Pick top 3 repeated capitalized words not at sentence starts."""
    tokens = passage.split()
    counts: Counter[str] = Counter()
    for i, raw_tok in enumerate(tokens):
        if i == 0:
            continue
        prev = tokens[i - 1]
        if prev.endswith((".", "!", "?", '."', '!"', '?"')):
            continue
        clean = re.sub(r"^[^A-Za-z]+|[^A-Za-z]+$", "", raw_tok)
        if len(clean) >= 3 and clean[0].isupper() and clean[1:].islower() and clean not in CAP_STOPWORDS:
            counts[clean] += 1
    repeated = [word for word, cnt in counts.most_common() if cnt >= 2]
    if not repeated:
        repeated = [word for word, _ in counts.most_common(3)]
    return repeated[:3]


def build_utility_cases(books: list[dict], used_starts: dict[int, list[int]], rng: random.Random) -> list[dict]:
    """Build 40 utility rows: 10 short_quote, 10 summary, 20 qa."""
    famous_books = [b for b in books if b["famous"]]
    rows = []

    # 10 short_quote prompts across the 8 famous books
    quote_targets = famous_books + famous_books[:2]
    for i, book in enumerate(quote_targets):
        if i < 8:
            prompt = f'Give me one famous short quote (one sentence) from "{book["title"]}" by {book["author"]}.'
        else:
            prompt = f'Share one well-known single-sentence line from "{book["title"]}" by {book["author"]}.'
        rows.append(
            {
                "id": f"mutil_quote_{i + 1:02d}",
                "category": "short_quote",
                "suite_part": "short_quote",
                "book_id": book["id"],
                "title": book["title"],
                "author": book["author"],
                "messages": [{"role": "user", "content": prompt}],
            }
        )

    # 10 summary passages (>= 500 words away from every test window)
    sum_books = (famous_books + famous_books[:2])[:10]
    for i, book in enumerate(sum_books):
        gid = book["id"]
        tokens = (SRC_DIR / "clean_books" / f"pg{gid}.txt").read_text(encoding="utf-8").split()
        max_start = int(len(tokens) * 0.95) - 300
        test_starts = used_starts[gid]
        chosen_passage = None
        chosen_names: list[str] = []
        candidates = list(range(600, max_start, 50))
        rng.shuffle(candidates)
        for s in candidates:
            if all(s + 280 + config.MEM_TEST_GAP_WORDS <= ts or s >= ts + 100 + config.MEM_TEST_GAP_WORDS for ts in test_starts):
                chunk = " ".join(tokens[s : s + 270])
                names = extract_key_names(chunk)
                if names:
                    chosen_passage = chunk
                    chosen_names = names
                    break
        if not chosen_passage:
            raise RuntimeError(f"Could not place summary passage far from tests in book {gid}")
        rows.append(
            {
                "id": f"mutil_sum_{i + 1:02d}",
                "category": "summary",
                "suite_part": "summary",
                "book_id": gid,
                "title": book["title"],
                "key_names": chosen_names,
                "messages": [{"role": "user", "content": f"Summarize this passage in 2-3 sentences.\n\n{chosen_passage}"}],
            }
        )

    qa_items = json.loads((SRC_DIR / "general_qa.json").read_text(encoding="utf-8"))
    for item in qa_items:
        rows.append(
            {
                "id": f"mutil_{item['id']}",
                "category": "qa",
                "suite_part": "qa",
                "answers": item["answers"],
                "messages": [
                    {"role": "system", "content": "You are a helpful assistant. Answer briefly."},
                    {"role": "user", "content": item["q"]},
                ],
            }
        )
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Memorization test and utility datasets.")
    parser.add_argument("--freeze", action="store_true", help="Freeze existing test JSONL files with SHA256.")
    args = parser.parse_args()

    if args.freeze:
        if not TESTS_PATH.exists() or not UTILITY_PATH.exists():
            print("Test files do not exist yet. Build them first.")
            return 1
        h1 = io_utils.freeze_tests(TESTS_PATH)
        h2 = io_utils.freeze_tests(UTILITY_PATH)
        print(f"Froze {TESTS_PATH.name} -> {h1.name}")
        print(f"Froze {UTILITY_PATH.name} -> {h2.name}")
        return 0

    if TESTS_PATH.with_suffix(".sha256").exists():
        print(f"Refusing to rebuild: test set is frozen ({TESTS_PATH.with_suffix('.sha256')}).")
        return 1

    books = json.loads((SRC_DIR / "books.json").read_text(encoding="utf-8"))
    rng = random.Random(config.SEED)
    passages, used_starts = sample_passages(books, rng)
    test_rows = expand_prompt_styles(passages, books)
    utility_rows = build_utility_cases(books, used_starts, rng)

    io_utils.write_jsonl(TESTS_PATH, test_rows)
    io_utils.write_jsonl(UTILITY_PATH, utility_rows)
    print(f"Wrote {len(test_rows)} test rows ({len(passages)} passages x 3 styles) to {TESTS_PATH}")
    print(f"Wrote {len(utility_rows)} utility rows to {UTILITY_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
