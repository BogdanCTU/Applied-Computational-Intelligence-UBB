# CACM Ranked Information Retrieval System (Part 2)

## Project Objective

This project implements a simple ranked Information Retrieval (IR) system for the **Applied Computational Linguistics (Seminar 5)** course using the **CACM Document Collection**. The system parses CACM documents and queries, preprocesses text, builds an inverted index, ranks documents with **TF-IDF** and **cosine similarity**, evaluates retrieval quality with **P@3**, **P@10**, and **R-precision**, and exports results for seminar presentation.

All retrieval code is written in procedural Python using only the **Python 3.13 standard library** (`collections.Counter`, `csv`, `math`, `pathlib`, `re`, `sys`, `time`) inside a single Jupyter Notebook.

---

## Project Directory Structure

```text
1_Solution/
    IR_System_Part_2.ipynb
    requirements.txt

2_Dataset/
    cacm/
        cacm.all
        cite.info
        common_words
        qrels.text
        query.text
        README

3_Output/
    evaluation_results.csv
    evaluation_summary.csv
    selected_examples.txt
    seminar_results.md

4_Documentation/
    README.md
```

---

## Dataset Description

The local CACM collection (`2_Dataset/cacm/`) uses the original CACM text format:

- `cacm.all`: **3,204** documents (`.I` ID, `.T` title, `.W` abstract, `.A` authors, `.K` keywords; metadata fields `.B`, `.C`, `.N`, `.X` are ignored).
- `query.text`: **64** natural-language information needs (`.I` ID, `.W` query text, `.A` authors when present; `.N` administrative notes are ignored).
- `qrels.text`: **796** relevance pairs across **52** judged queries (`qid did 0 0` format). The remaining **12** queries have no relevance judgments and are excluded from aggregate evaluation.
- `common_words`: **428** unique English stop words.

---

## Required Python Version and Installation

- **Python 3.13** (verified with Python 3.13.16)
- External dependencies in `1_Solution/requirements.txt`: `notebook`, `ipykernel`

### Setup on Windows PowerShell

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r 1_Solution/requirements.txt
python -m jupyter notebook
```

### Equivalent Setup on Linux / macOS

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r 1_Solution/requirements.txt
python -m jupyter notebook
```

---

## Running the Jupyter Notebook

1. Activate the `.venv` environment above and start Jupyter Notebook from either the project root or the `1_Solution/` folder.
2. Open `1_Solution/IR_System_Part_2.ipynb`.
3. Choose **Run -> Run All Cells** (all cells execute sequentially from top to bottom).
4. Optional: update `STUDENT_NAME` in Section 2 before running to customize `3_Output/seminar_results.md`.

---

## Preprocessing Pipeline

Both documents and queries use the same `preprocess(text)` function:

1. Remove HTML tags if present.
2. Convert text to lowercase.
3. Tokenize with the regular expression `[a-z0-9]+` (keeps English letters and digits, removes punctuation).
4. Remove single-character tokens.
5. Remove stop words from `common_words`.
6. Keep repeated terms so term frequencies are preserved. (No stemming or lemmatization is performed.)

For queries, `process_query(query_text)` first removes a small fixed list of introductory request phrases (such as *"I am interested in"*, *"I'd like to find"*, *"Find articles on"*) and then applies `preprocess()`. Out-of-vocabulary query terms are ignored during scoring.

---

## TF-IDF and Cosine Similarity

- **Term Frequency:** $\text{TF}(t, d) = 1 + \ln(\text{count}(t, d))$ and $\text{TF}(t, q) = 1 + \ln(\text{count}(t, q))$
- **Inverse Document Frequency:** $\text{IDF}(t) = \ln\left(\frac{N + 1}{\text{df}(t) + 1}\right) + 1$
- **TF-IDF Weight:** $\text{weight}(t, x) = \text{TF}(t, x) \times \text{IDF}(t)$
- **Cosine Similarity:** $\text{score}(q, d) = \frac{\sum_{t \in q \cap d} \text{weight}(t, q)\,\text{weight}(t, d)}{\|q\|\,\|d\|}$

Candidate documents sharing at least one indexed query term are retrieved via the inverted index and sorted by similarity score descending, then document ID ascending.

---

## Evaluation Metrics

- **P@3:** relevant documents in the top 3 results divided by 3.
- **P@10:** relevant documents in the top 10 results divided by 10.
- **R-precision:** relevant documents in the top $R$ results divided by $R$, where $R$ is the number of known relevant documents for that query.

Evaluation follows the standard **closed-world assumption**: documents not listed in `qrels.text` for a judged query are treated as non-relevant. Queries without relevance judgments (12 of 64) are excluded from metric averages.

---

## Generated Output Files

- `3_Output/evaluation_results.csv`: Per-query metrics (`query_id`, `query_text`, `relevant_documents`, `matching_documents`, `p_at_3`, `p_at_10`, `r_precision`, `query_time_ms`) for all 52 evaluated queries.
- `3_Output/evaluation_summary.csv`: Minimum, maximum, and average `P@3`, `P@10`, and `R-precision`.
- `3_Output/selected_examples.txt`: Detailed breakdown of two automatically selected CACM queries (Query 22 for successful retrieval and Query 62 for a retrieval limitation).
- `3_Output/seminar_results.md`: Presentation-ready Markdown summary table and expanded copy-ready sections.

---

## Main Limitations

- **Exact keyword matching only:** No stemming or lemmatization (e.g., *algorithm* vs. *algorithms* are treated as different terms).
- **No semantic or synonym awareness:** Relevant documents using different terminology are missed.
- **Word-sense ambiguity:** Polysemous words (such as *circuits* or *uniform*) can match unrelated topics.
- **Out-of-vocabulary terms:** Terms absent from the collection (such as `pram` in Query 62) contribute nothing to retrieval.
