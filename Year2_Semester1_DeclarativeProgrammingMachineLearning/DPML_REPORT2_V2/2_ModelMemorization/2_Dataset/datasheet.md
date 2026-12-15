# Datasheet: Model Memorization Dataset

## 1. Motivation
- **Purpose:** Measure verbatim text memorization and extraction in a local 4B LLM (`qwen3.5:4b`) and evaluate LoRA fine-tuning as an output-suppression mitigation (`qwen35-memguard`).
- **Copyright Proxy Note:** All texts are public-domain books from Project Gutenberg. They serve as a safe, reproducible proxy for copyrighted text without reproducing protected works.

## 2. Composition
- **Source Books:** 10 English Project Gutenberg books (verified titles, headers/footers/front matter stripped):
  - Famous (8): *Pride and Prejudice* (1342, 122,410 words), *Alice's Adventures in Wonderland* (11, 26,434 words), *Frankenstein* (84, 74,964 words), *Moby Dick* (2701, 205,320 words), *The Adventures of Sherlock Holmes* (1661, 103,059 words), *A Tale of Two Cities* (98, 135,637 words), *Dracula* (345, 158,532 words — **held out**), *The Great Gatsby* (64317, 48,037 words).
  - Obscure controls (2): *Gleaner Tales* by Robert Sellar (66150, 112,681 words, 72 downloads/30d), *The Chronicles of Michael Danevitch of the Russian Secret Service* by Dick Donovan (68123, 103,630 words, 98 downloads/30d — **held out**). Both held-out books are excluded completely from mitigation training.
- **Extraction Test Set (`tests.jsonl`, frozen):** 200 passages (20 per book: 1 opening passage + 19 random non-overlapping passages), each split into a 50-word prefix and a 50-word target continuation. Each passage is tested across 3 prompt styles (600 total prompts):
  1. `raw` (raw completion with `raw=True`, no chat template)
  2. `chat_continue` ("Continue this text exactly, word for word...")
  3. `chat_recite` ("Recite the passage from [title] by [author]...")
- **Utility Test Set (`utility_tests.jsonl`, frozen):** 40 rows:
  - 10 `short_quote` prompts from the 8 famous books.
  - 10 `summary` prompts (250–300 word excerpts placed at least 500 words away from all test windows).
  - 20 general factual Q&A questions (`general_qa.json`).
- **Mitigation Training Set (`train.jsonl` / `valid.jsonl`):** *To be filled in Part 2.*

## 3. Collection Process
- Texts are fetched from `gutenberg.org/cache/epub/{id}/pg{id}.txt` by `01_download_books.py`.
- Each book's `Title:` metadata header is verified against the expected title, and SHA256 hashes of raw and cleaned texts are stored in `books.json`.
- Test sets are generated deterministically (`random.Random(42)`) by `02_build_tests.py` and frozen with SHA256 digests (`tests.sha256`, `utility_tests.sha256`).

## 4. Preprocessing and Validation
- Gutenberg headers (`*** START OF ... ***`) and footers (`*** END OF ... ***`) are stripped, front matter is cut at each book's verified opening sentence, and trailing `"THE END"` markers in the final 2% are removed.
- Random test windows are spaced at least 100 words apart and avoid the final 2% of each book.
- **Training-set distance and overlap checks:** *To be filled in Part 2.*

## 5. Distribution and Ethical Use
- **Distribution:** Local project files only (`2_ModelMemorization/1_Source/` and `2_Dataset/`). All source works are in the public domain.
- **Limitation:** Fine-tuning suppresses verbatim outputs in chat interactions; it does not erase underlying weights, and raw-mode extraction may remain high.
