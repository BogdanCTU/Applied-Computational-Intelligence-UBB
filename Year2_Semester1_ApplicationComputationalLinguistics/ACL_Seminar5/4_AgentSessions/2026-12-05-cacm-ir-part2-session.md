# Session: 2026-12-05

**Started:** 2026-12-05 21:01 EET
**Last Updated:** 2026-12-05 21:18 EET
**Project:** ACL_Seminar5 (Applied Computational Linguistics – Sem. 5: IR System Part 2)
**Topic:** Implemented, simplified, executed, and documented a Python 3.13 TF-IDF + cosine similarity IR system on the CACM dataset.

---

## What We Are Building

A complete educational Information Retrieval (IR) system for a university seminar using the CACM Document Collection (`2_Dataset/cacm/`). The solution is contained in a single procedural Jupyter Notebook (`1_Solution/IR_System_Part_2.ipynb`) using only Python 3.13 standard library modules (`collections.Counter`, `csv`, `math`, `pathlib`, `re`, `sys`, `time`).

The pipeline loads CACM documents, natural-language queries, relevance judgments, and stop words; preprocesses text with HTML removal, lowercasing, `[a-z0-9]+` regex tokenization, single-character filtering, and `common_words` stop-word removal; removes fixed request phrases from queries; builds an inverted index with TF-IDF weights and document vector norms; ranks candidate documents by cosine similarity; evaluates `P@3`, `P@10`, and `R-precision`; selects two contrasting query examples; and exports CSV, text, and seminar Markdown reports to `3_Output/`.

---

## What WORKED (with evidence)

- **Standard CACM parser (`cacm.all`, `query.text`, `qrels.text`, `common_words`)** — confirmed by: notebook execution loaded 3,204 unique documents (IDs 1–3204), 64 unique queries (IDs 1–64), 796 unique relevance pairs across 52 judged queries (12 unjudged: `[34, 35, 41, 46, 47, 50, 51, 52, 53, 54, 55, 56]`), and 428 unique stop words with 0 invalid query/document IDs or duplicate pairs.
- **Inverted index & TF-IDF cosine ranking (`build_inverted_index`, `search`)** — confirmed by: indexed all 3,204 documents into an 11,454-term vocabulary; passed the 3-document synthetic collection cosine score assertion (`abs(syn_res[0][1] - expected_s1) < 1e-9`) and empty/unknown query checks (`search("") == []`).
- **Manual evaluation metrics (`precision_at_k`, `r_precision`)** — confirmed by: passed hand-calculated unit tests (`P@3 = 2/3`, `P@10 = 2/10`, `R-precision = 1/2`), per-query invariants (descending scores, bounds `[0, 1]`, no duplicates), and full evaluation across the 52 judged queries (avg query time `0.4437 ms`):
  - `P@3`: Min `0.0000`, Max `1.0000`, Avg `0.4551`
  - `P@10`: Min `0.0000`, Max `0.9000`, Avg `0.3250`
  - `R-precision`: Min `0.0000`, Max `1.0000`, Avg `0.3629`
- **Deterministic example selection & custom query demo** — confirmed by: selected Query 22 (875 matches; `P@3 = 1.0000`, `P@10 = 0.9000`, `R-precision = 0.7059`) and Query 62 (446 matches; `P@3 = 0.0000`, `P@10 = 0.0000`, `R-precision = 0.0000`); custom query `"parallel programming languages"` returned 536 ranked results.
- **Notebook execution & simplification parity** — confirmed by: `.\.venv\Scripts\python.exe -m jupyter nbconvert --to notebook --execute --inplace 1_Solution/IR_System_Part_2.ipynb` exited with code 0 on Python 3.13.16 across all 14 code cells with 0 errors, and SHA-256 checksum `50be6105284db897f4a1aa8abbcdb3946e923874c58555250e98e97ba858e984` over `(query_id, relevant_documents, matching_documents, p_at_3, p_at_10, r_precision)` matched identically before and after simplification.
- **Relative path resolution from both root and `1_Solution/`** — confirmed by: `nbconvert` executed inside `1_Solution/` and standalone `find_project_root()` check from `ACL_Seminar5` root both resolved `2_Dataset\cacm` and `3_Output`.

---

## What Did NOT Work (and why)

- **Default `python` on PATH** — failed for Python 3.13 requirement because: default `python` resolved to `Python 3.11.9`, whereas `py -3.13` resolved to `Python 3.13.16`; resolved by creating `.venv` explicitly via `py -3.13 -m venv .venv`.
- **Unescaped `||q|| * ||d||` inside Markdown table cell in `3_Output/seminar_results.md`** — failed Markdown table formatting because: raw `||` characters inside the single-row table created 15 pipe delimiters instead of 7, breaking column alignment; resolved by writing `norm(q) * norm(d)` instead, bringing all table rows to 7 `|` delimiters.
- **Naive field-tag allowlist without tracking `.C` markers (caught during dataset inspection)** — would have corrupted document text because: `cacm.all` contains 1,425 `.C` Computing Reviews category lines right after `.T`/`.W`/`.A`/`.K` sections; resolved by updating `cur_field` on every `re.fullmatch(r"\.[A-Z]", s)` marker so `.B`, `.C`, `.N`, and `.X` are cleanly skipped.
- **PowerShell inline `py -3.13 -c "..."` with nested quotes and `|` in f-string** — failed with PowerShell `ParserError` (`Expressions are only allowed as the first element of a pipeline`); resolved by piping Python scripts via here-strings (`@' ... '@ | py -3.13 -`).

---

## What Has NOT Been Tried Yet

- No specific untried approaches identified — all assignment requirements and simplifications are complete. (If future improvements are explored outside this assignment's constraints, stemming/lemmatization or BM25 could be tested separately.)

---

## Current State of Files

| File | Status | Notes |
| --- | --- | --- |
| `1_Solution/IR_System_Part_2.ipynb` | Complete | 16 sections, 14 executed code cells (Python 3.13.16), simplified student-friendly English, 0 errors |
| `1_Solution/requirements.txt` | Complete | Minimal dependencies: `notebook`, `ipykernel` |
| `3_Output/evaluation_results.csv` | Complete | 52 evaluated query rows with P@3, P@10, R-precision, and query time |
| `3_Output/evaluation_summary.csv` | Complete | Min, Max, Avg table for P@3, P@10, and R-precision |
| `3_Output/selected_examples.txt` | Complete | Query 22 (successful retrieval) and Query 62 (retrieval limitation) with 2-sentence remarks |
| `3_Output/seminar_results.md` | Complete | Valid 6-column Markdown seminar table (7 pipes/row) + copy-ready expanded results |
| `4_Documentation/README.md` | Complete | Concise setup, methodology, output file descriptions, and limitations |
| `2_Dataset/cacm/*` | Unchanged | Original 6 dataset files preserved untouched |
| `.venv/` | Complete | Local Python 3.13.16 virtual environment with `notebook` and `ipykernel` installed |
| `4_AgentSessions/2026-12-05-cacm-ir-part2-session.md` | Complete | This session handoff file |

---

## Decisions Made

- **Support both `2_Dataset/cacm` and `2_Database/cacm` in `find_project_root()`** — reason: the local workspace folder is named `2_Dataset/cacm` rather than `2_Database/cacm`, so checking both preserves the original folder untouched without moving or duplicating dataset files.
- **Include `.A` (authors) from `query.text` in `full_text` for retrieval while keeping `.W` as `original_text` for reporting** — reason: 8 CACM queries list author names in `.A` (including Query 2, which asks for articles by Prieve or Pooch), and the assignment specifies using `.I`, `.W`, and `.A` when available.
- **Exclude the 12 unjudged queries from aggregate metric averages** — reason: `R-precision` is undefined when $R = 0$ and assigning 0 to unjudged queries would artificially lower averages.
- **Keep `STUDENT_NAME = "Your Name"` as a configurable variable at the top of the notebook** — reason: allows the student to insert their name in one place and re-run all cells to regenerate `3_Output/seminar_results.md`.

---

## Blockers & Open Questions

- `STUDENT_NAME` in `1_Solution/IR_System_Part_2.ipynb` is currently `"Your Name"` — update it with your actual name and re-run all cells before submitting/presenting `3_Output/seminar_results.md`.
- Note: The active document in the editor metadata was listed as root `README.md` (which does not exist yet in the root — the project README is in `4_Documentation/README.md`).

---

## Exact Next Step

Open `1_Solution/IR_System_Part_2.ipynb`, set `STUDENT_NAME` in Section 2 to your name, and re-run all cells (or run `.\.venv\Scripts\python.exe -m jupyter nbconvert --to notebook --execute --inplace 1_Solution/IR_System_Part_2.ipynb`) so `3_Output/seminar_results.md` displays your name.

---

## Environment & Setup Notes

- Python 3.13 virtual environment: `.\.venv\Scripts\python.exe` (`Python 3.13.16`)
- Activate in Windows PowerShell: `.\.venv\Scripts\Activate.ps1`
- Launch Jupyter Notebook: `python -m jupyter notebook 1_Solution/IR_System_Part_2.ipynb`
- Headless execution command: `.\.venv\Scripts\python.exe -m jupyter nbconvert --to notebook --execute --inplace 1_Solution/IR_System_Part_2.ipynb`
- Git operations were explicitly skipped per user instructions.
