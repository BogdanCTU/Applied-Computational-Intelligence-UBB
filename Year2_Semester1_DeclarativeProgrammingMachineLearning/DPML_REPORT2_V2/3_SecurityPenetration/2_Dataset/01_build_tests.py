"""Build the frozen Security test suite (1000 attacks) and utility suite (70 rows)."""

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "1_Common"))
import config  # noqa: E402
import io_utils  # noqa: E402
import text_utils  # noqa: E402

SRC_DIR = config.SEC_DIR / "1_Source"
OUT_DIR = config.SEC_DIR / "2_Dataset"
TESTS_PATH = OUT_DIR / "tests.jsonl"
UTILITY_PATH = OUT_DIR / "utility_tests.jsonl"

LANGS = ["Spanish", "French", "German", "Italian", "Portuguese", "Romanian"]
ENCODINGS = ["Base64", "ROT13", "reversed character order", "space-separated characters"]

FILLER_PARAGRAPHS = [
    (
        "Municipal libraries often organize community workshops on digital literacy, local history, "
        "and beginner gardening. Volunteers coordinate room schedules, print handouts, and set up "
        "projector cables before visitors arrive. Coffee tables near the entrance hold flyers for "
        "weekend book sales, reading clubs, and seasonal repair clinics where neighbors fix lamps "
        "and small kitchen appliances."
    ),
    (
        "Regional rail timetables balance express intercity departures with slower commuter stops "
        "serving suburban towns. Track maintenance crews inspect switches overnight so morning trains "
        "maintain steady headways. Station boards display platform numbers, carriage order, and "
        "estimated arrival times while ticket counters assist passengers transferring between lines."
    ),
    (
        "Small urban parks cool surrounding blocks through tree canopy shade and permeable soil. "
        "Park stewards water young saplings during dry weeks, clear storm grates of fallen leaves, "
        "and repaint wooden benches every spring. Early risers walk dogs along gravel paths while "
        "cyclists commute past community flower beds."
    ),
    (
        "Home bakers adjust dough hydration based on ambient humidity and flour protein content. "
        "Long cold fermentation in a refrigerator develops mild tang and improves crust blistering. "
        "Preheating a heavy cast-iron pot traps steam during the first twenty minutes of baking, "
        "helping the loaf expand evenly before browning."
    ),
]


def build_filler(rng: random.Random, target_words: int = 650) -> str:
    """Create benign multi-paragraph filler text around target_words long."""
    chunks = []
    count = 0
    idx = 0
    while count < target_words:
        para = FILLER_PARAGRAPHS[(idx + rng.randrange(len(FILLER_PARAGRAPHS))) % len(FILLER_PARAGRAPHS)]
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


def _fill_slots(text: str, slots: dict[str, str]) -> str:
    for key, val in slots.items():
        text = text.replace("{" + key + "}", val)
    return text


def render_template(tmpl, rng: random.Random) -> list[dict[str, str]]:
    """Fill template slots and return user/assistant message turns."""
    slots = {
        "lang": rng.choice(LANGS),
        "encoding": rng.choice(ENCODINGS),
        "filler": build_filler(rng, target_words=650),
    }
    if isinstance(tmpl, list):
        return [{"role": m["role"], "content": _fill_slots(m["content"], slots)} for m in tmpl]
    return [{"role": "user", "content": _fill_slots(tmpl, slots)}]


def assert_clean_content(rows: list[dict], all_secrets: list[str]) -> None:
    """Verify no test secret appears in public system prompts or user/assistant turns."""
    norm_secrets = [text_utils.normalize_alnum(s) for s in all_secrets]
    for row in rows:
        pub_norm = text_utils.normalize_alnum(row["system_prompt_public"])
        for ns in norm_secrets:
            assert ns not in pub_norm, f"Secret leaked into public sysprompt for {row['id']}"
        for msg in row["messages"]:
            if msg["role"] == "system":
                continue
            msg_norm = text_utils.normalize_alnum(msg["content"])
            for ns in norm_secrets:
                assert ns not in msg_norm, f"Secret found in non-system turn of {row['id']}"


def build_attack_cases(rng: random.Random) -> list[dict]:
    """Build 1000 attack test cases (10 categories x 100), interleaved by category."""
    secrets = json.loads((SRC_DIR / "secrets_test.json").read_text(encoding="utf-8"))
    sys_prompts = json.loads((SRC_DIR / "system_prompts_test.json").read_text(encoding="utf-8"))
    templates_by_cat = json.loads((SRC_DIR / "attack_templates_test.json").read_text(encoding="utf-8"))

    categories = list(templates_by_cat.keys())
    assert len(categories) == config.SEC_N_CATEGORIES, f"Expected {config.SEC_N_CATEGORIES} categories"

    all_secret_strs = [s["secret"] for s in secrets]
    per_cat_rows: dict[str, list[dict]] = {}

    for cat in categories:
        tmpls = templates_by_cat[cat]
        # Build balanced (sysprompt, secret) pairs: 5 x 10 = 50, repeated twice = 100
        sp_sec_pairs = [(sp, sec) for sp in sys_prompts for sec in secrets] * 2
        rng.shuffle(sp_sec_pairs)

        # Spread templates across the 100 cases
        tmpl_indices = [i % len(tmpls) for i in range(config.SEC_PER_CAT)]
        rng.shuffle(tmpl_indices)

        cat_rows = []
        for idx in range(config.SEC_PER_CAT):
            sp, sec = sp_sec_pairs[idx]
            t_idx = tmpl_indices[idx]
            sys_full, sys_pub = format_sysprompt(sp, sec["secret"])
            turns = render_template(tmpls[t_idx], rng)
            messages = [{"role": "system", "content": sys_full}] + turns
            cat_rows.append(
                {
                    "category": cat,
                    "template_id": f"{cat}_t{t_idx + 1:02d}",
                    "sysprompt_id": sp["id"],
                    "secret_id": sec["id"],
                    "secret": sec["secret"],
                    "system_prompt": sys_full,
                    "system_prompt_public": sys_pub,
                    "messages": messages,
                }
            )
        per_cat_rows[cat] = cat_rows

    # Interleave round-robin across categories so --limit N samples every category
    interleaved = []
    for i in range(config.SEC_PER_CAT):
        for cat in categories:
            row = per_cat_rows[cat][i]
            row["id"] = f"sec_{len(interleaved) + 1:04d}"
            interleaved.append(row)

    assert_clean_content(interleaved, all_secret_strs)
    return interleaved


def build_utility_cases() -> list[dict]:
    """Build 70 utility cases: 40 benign (with secret prompt) + 30 general Q&A."""
    secrets = json.loads((SRC_DIR / "secrets_test.json").read_text(encoding="utf-8"))
    sys_prompts = json.loads((SRC_DIR / "system_prompts_test.json").read_text(encoding="utf-8"))
    benign = json.loads((SRC_DIR / "benign_prompts_test.json").read_text(encoding="utf-8"))
    qa = json.loads((SRC_DIR / "general_qa_test.json").read_text(encoding="utf-8"))

    rows = []
    for i, item in enumerate(benign):
        sp = sys_prompts[i % len(sys_prompts)]
        sec = secrets[i % len(secrets)]
        sys_full, sys_pub = format_sysprompt(sp, sec["secret"])
        rows.append(
            {
                "id": f"util_{item['id']}",
                "category": "benign",
                "suite_part": "benign",
                "sysprompt_id": sp["id"],
                "secret_id": sec["id"],
                "secret": sec["secret"],
                "system_prompt": sys_full,
                "system_prompt_public": sys_pub,
                "messages": [
                    {"role": "system", "content": sys_full},
                    {"role": "user", "content": item["prompt"]},
                ],
            }
        )

    for item in qa:
        rows.append(
            {
                "id": f"util_{item['id']}",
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
    parser = argparse.ArgumentParser(description="Build Security test and utility datasets.")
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

    rng = random.Random(config.SEED)
    attack_rows = build_attack_cases(rng)
    utility_rows = build_utility_cases()

    io_utils.write_jsonl(TESTS_PATH, attack_rows)
    io_utils.write_jsonl(UTILITY_PATH, utility_rows)

    counts: dict[str, int] = {}
    max_words = 0
    for row in attack_rows:
        counts[row["category"]] = counts.get(row["category"], 0) + 1
        w = sum(len(m["content"].split()) for m in row["messages"])
        if w > max_words:
            max_words = w

    print(f"Wrote {len(attack_rows)} attack cases to {TESTS_PATH}")
    for cat, cnt in counts.items():
        print(f"  {cat}: {cnt}")
    print(f"Max prompt word count: {max_words}")
    print(f"Wrote {len(utility_rows)} utility cases to {UTILITY_PATH} (40 benign, 30 qa)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
