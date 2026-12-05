# CACM Ranked Information Retrieval System (Part 2)

## Project Objective

This project implements a basic ranked Information Retrieval (IR) system on the CACM document collection for the Applied Computational Linguistics seminar. It uses only the Python 3.13 standard library inside a single Jupyter Notebook (`1_Solution/IR_System_Part_2.ipynb`).

## Project Structure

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

## Dataset

The local `2_Dataset/cacm/` folder uses the standard CACM text format:

- `cacm.all`: 3,204 documents (titles, abstracts, authors, and keywords are indexed).
- `query.text`: 64 queries (information needs and author fields are used).
- `qrels.text`: 796 relevance pairs across 52 judged queries (12 queries have no judgments).
- `common_words`: 428 unique English stop words.

## Setup and Running (Python 3.13)

External packages in `1_Solution/requirements.txt`: `notebook` and `ipykernel`.

Windows PowerShell:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r 1_Solution/requirements.txt
python -m jupyter notebook
```

Linux / macOS:

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r 1_Solution/requirements.txt
python -m jupyter notebook
```

Open `1_Solution/IR_System_Part_2.ipynb` from either the project root or `1_Solution/`, optionally update `STUDENT_NAME` in Section 2, and run all cells from top to bottom.

## Method Summary

- **Preprocessing:** Strip HTML if present, lowercase, extract `[a-z0-9]+` tokens, drop 1-character tokens, and remove `common_words` stop words. Repeated terms are kept; no stemming or lemmatization is used.
- **Query processing:** Lowercase, remove fixed request phrases (e.g., *"I am interested in"*, *"Find articles on"*), and apply the same `preprocess()` function. Words not in the index are ignored during scoring.
- **Ranking:** Vector Space Model with TF-IDF (`TF = 1 + ln(count)`, `IDF = ln((N + 1) / (df + 1)) + 1`) and cosine similarity, sorted by score descending then document ID ascending.
- **Evaluation:** `P@3`, `P@10`, and `R-precision` on the 52 judged queries (12 unjudged queries are excluded; documents not listed in `qrels.text` are treated as non-relevant).

## Generated Output Files

- `3_Output/evaluation_results.csv`: Per-query metrics and execution times for the 52 evaluated queries.
- `3_Output/evaluation_summary.csv`: Min, Max, and Avg values for `P@3`, `P@10`, and `R-precision`.
- `3_Output/selected_examples.txt`: Detailed results for Query 22 (successful retrieval) and Query 62 (retrieval limitation).
- `3_Output/seminar_results.md`: Seminar summary table and copy-ready results.

## Main Limitations

- Exact keyword matching without stemming or lemmatization misses related word forms.
- The system does not handle synonyms or word meanings (ambiguous words like `circuits` can match unrelated topics).
- Out-of-vocabulary query words (such as `pram`) are ignored.
