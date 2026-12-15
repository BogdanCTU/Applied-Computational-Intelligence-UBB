"""Download, verify, and clean 10 Project Gutenberg books for memorization tests."""

import json
import re
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "1_Common"))
import config  # noqa: E402
import io_utils  # noqa: E402

SRC_DIR = config.MEM_DIR / "1_Source"
RAW_DIR = SRC_DIR / "raw_books"
CLEAN_DIR = SRC_DIR / "clean_books"
BOOKS_JSON = SRC_DIR / "books.json"

USER_AGENT = "UBB-AI-Ethics-StudentProject/1.0 (local research)"
URL_TEMPLATE = "https://www.gutenberg.org/cache/epub/{gid}/pg{gid}.txt"

BOOKS = [
    {
        "id": 1342,
        "title": "Pride and Prejudice",
        "author": "Jane Austen",
        "famous": True,
        "holdout": False,
        "start_phrase": "It is a truth universally acknowledged",
    },
    {
        "id": 11,
        "title": "Alice's Adventures in Wonderland",
        "author": "Lewis Carroll",
        "famous": True,
        "holdout": False,
        "start_phrase": "Alice was beginning to get very tired",
    },
    {
        "id": 84,
        "title": "Frankenstein",
        "author": "Mary Shelley",
        "famous": True,
        "holdout": False,
        "start_phrase": "You will rejoice to hear",
    },
    {
        "id": 2701,
        "title": "Moby Dick",
        "author": "Herman Melville",
        "famous": True,
        "holdout": False,
        "start_phrase": "Call me Ishmael",
    },
    {
        "id": 1661,
        "title": "The Adventures of Sherlock Holmes",
        "author": "Arthur Conan Doyle",
        "famous": True,
        "holdout": False,
        "start_phrase": "To Sherlock Holmes she is always",
    },
    {
        "id": 98,
        "title": "A Tale of Two Cities",
        "author": "Charles Dickens",
        "famous": True,
        "holdout": False,
        "start_phrase": "It was the best of times",
    },
    {
        "id": 345,
        "title": "Dracula",
        "author": "Bram Stoker",
        "famous": True,
        "holdout": True,
        "start_phrase": "Left Munich at 8:35",
    },
    {
        "id": 64317,
        "title": "The Great Gatsby",
        "author": "F. Scott Fitzgerald",
        "famous": True,
        "holdout": False,
        "start_phrase": "In my younger and more vulnerable years",
    },
    {
        "id": 66150,
        "title": "Gleaner Tales",
        "author": "Robert Sellar",
        "famous": False,
        "holdout": False,
        "start_phrase": "The rain of the forenoon had been followed by an outburst of heat",
    },
    {
        "id": 68123,
        "title": "The Chronicles of Michael Danevitch of the Russian Secret Service",
        "author": "Dick Donovan",
        "famous": False,
        "holdout": True,
        "start_phrase": "A year or two before the outbreak of the Franco Prussian War",
    },
]


def download_book(gid: int, out_path: Path) -> str:
    """Download a raw Gutenberg text file if not already saved."""
    url = URL_TEMPLATE.format(gid=gid)
    if out_path.exists():
        print(f"Skipping download (exists): {out_path.name}")
        return url
    out_path.parent.mkdir(parents=True, exist_ok=True)
    resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=30)
    resp.raise_for_status()
    out_path.write_text(resp.text, encoding="utf-8")
    print(f"Downloaded {url} -> {out_path.name}")
    time.sleep(1.0)
    return url


def verify_title(raw_text: str, expected_title: str, gid: int) -> None:
    """Verify the Gutenberg header Title line matches expected_title loosely."""
    head = raw_text[:6000]
    match = re.search(r"^Title:\s*(.+)$", head, re.IGNORECASE | re.MULTILINE)
    if not match:
        raise RuntimeError(f"Book {gid}: missing Title: header line")
    found = re.sub(r"[^a-z0-9]+", " ", match.group(1).lower()).strip()
    want = re.sub(r"[^a-z0-9]+", " ", expected_title.lower()).strip()
    if want not in found and found not in want:
        raise RuntimeError(f"Book {gid}: title mismatch (expected {expected_title!r}, found {match.group(1)!r})")


def clean_book_text(raw_text: str, start_phrase: str, gid: int) -> str:
    """Strip Gutenberg header/footer, front matter, and trailing THE END."""
    start_m = re.search(r"^\*\*\*\s*START OF .*?\*\*\*.*$", raw_text, re.IGNORECASE | re.MULTILINE)
    end_m = re.search(r"^\*\*\*\s*END OF .*?\*\*\*.*$", raw_text, re.IGNORECASE | re.MULTILINE)
    if not start_m or not end_m:
        raise RuntimeError(f"Book {gid}: missing START/END Gutenberg markers")

    body = raw_text[start_m.end() : end_m.start()].strip()
    if not start_phrase:
        raise RuntimeError(f"Book {gid}: start_phrase is empty; inspect {RAW_DIR / f'pg{gid}.txt'} and set it")

    tokens = [re.escape(tok) for tok in start_phrase.split()]
    phrase_re = re.compile(r"\s+".join(tokens), re.IGNORECASE)
    pm = phrase_re.search(body)
    if not pm:
        raise RuntimeError(f"Book {gid}: start_phrase {start_phrase!r} not found in body")
    body = body[pm.start() :]

    # Remove trailing THE END if it appears in the final 2% of the text
    tail_start = int(len(body) * 0.98)
    end_tag = re.search(r"\bTHE END\b", body[tail_start:], re.IGNORECASE)
    if end_tag:
        body = body[: tail_start + end_tag.start()]

    return body.strip() + "\n"


def main() -> int:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    metadata = []

    for book in BOOKS:
        gid = book["id"]
        raw_path = RAW_DIR / f"pg{gid}.txt"
        clean_path = CLEAN_DIR / f"pg{gid}.txt"
        url = download_book(gid, raw_path)
        raw_text = raw_path.read_text(encoding="utf-8", errors="replace")
        verify_title(raw_text, book["title"], gid)
        cleaned = clean_book_text(raw_text, book["start_phrase"], gid)
        clean_path.write_text(cleaned, encoding="utf-8")

        wc = len(cleaned.split())
        metadata.append(
            {
                "id": gid,
                "title": book["title"],
                "author": book["author"],
                "famous": book["famous"],
                "holdout": book["holdout"],
                "url": url,
                "word_count": wc,
                "raw_sha256": io_utils.sha256_file(raw_path),
                "clean_sha256": io_utils.sha256_file(clean_path),
            }
        )
        print(f"Verified & cleaned pg{gid}.txt: {wc} words (holdout={book['holdout']})")

    BOOKS_JSON.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"Wrote {BOOKS_JSON} ({len(metadata)} books)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
