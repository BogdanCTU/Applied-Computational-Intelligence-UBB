# Seminar Results – CACM Ranked IR System (Part 2)

| No. | Student name | Information about processing:Preprocessing documentsProcessing information need to get the query used for retrievalHow did you do the ranking? (e.g.: sum of tf of the terms in the query) | 2 examples ofquery – retrieved documents - relevancyP@3, P@10 , R-precision | P@3, P@10 Min , Max, Avg | Remarks  |
| --- | --- | --- | --- | --- | --- |
| 1.  | example | 1. **Preprocessing** **documents:**1. **Processing information**1. **Ranking Method****Step 1: Calculate Term Frequency (TF)**  TF(term, document) = ... TF(term,query) = ...**Step 2:** **Calculate Document Score** Score(query, document) = ....**Step 4: Rank Documents** | **Example 1:** **Query ID**:  **Query Text:** …  **Query Processing:**         - **Original terms:** …        - A**fter preprocessing:** …  **Relevance Information:** Number of relevant documents: … Relevant doc IDs: …  **Retrieval Results**: Total matching documents: … **Top 3 Retrieved Documents:** ****     (doc, score , relevant/non-relevant)      ….  **Top 10 Retrieved Documents**:      … **Evaluation Metrics:**       **-** **P@3:** 1.0000 (3/3 relevant in top 3)       **-** **P@10**: …       **-** **R-precision**: … (precision at … documents)       **-** **Query time**: … | P@3:  - Min= … - Max= … - Avg= …  P@10: - …  R-precision:- …  |  |
| --- | --- | --- | --- | --- | --- |
| 1 | Todoran Ciprian Bogdan | <b>1. Preprocessing documents:</b><br>Use .T, .W, .A, .K from cacm.all; strip HTML; lowercase; tokenize [a-z0-9]+; drop 1-char tokens and common_words stop words; keep repeated terms; no stemming.<br><b>2. Processing the information need:</b><br>Use .W (and .A if present); lowercase; remove fixed request phrases; apply preprocess(); ignore unknown words during scoring.<br><b>3. Ranking method:</b><br>TF-IDF and cosine similarity.<br>TF(t,d) = 1 + ln(count(t,d)), TF(t,q) = 1 + ln(count(t,q))<br>IDF(t) = ln((N + 1) / (df(t) + 1)) + 1<br>weight(t,x) = TF(t,x) * IDF(t)<br>score(q,d) = dot(q,d) / (norm(q) * norm(d)) | <b>Example 1 (Query 22)</b><br><b>Original query:</b> I am interested in hidden-line and hidden-surface algorithms for cylinders, toroids, spheres, and cones. This is a rather specialized topic in computer graphics.<br><b>Original terms:</b> ['i', 'am', 'interested', 'in', 'hidden', 'line', 'and', 'hidden', 'surface', 'algorithms', 'for', 'cylinders', 'toroids', 'spheres', 'and', 'cones', 'this', 'is', 'a', 'rather', 'specialized', 'topic', 'in', 'computer', 'graphics']<br><b>Processed terms:</b> ['hidden', 'line', 'hidden', 'surface', 'algorithms', 'cylinders', 'toroids', 'spheres', 'cones', 'specialized', 'topic', 'computer', 'graphics']<br><b>Relevant docs (17):</b> [2369, 2384, 2441, 2473, 2564, 2637, 2638, 2678, 2692, 2751, 2760, 2761, 2827, 2828, 2829, 3116, 3149]<br><b>Matching docs:</b> 875<br><b>Top 3:</b><br>1. Doc 2678 (0.3417, Rel) - Visible Surface Plotting Program [J6] (Algorithm A475)<br>2. Doc 2473 (0.3360, Rel) - Hidden-Line Plotting Program (Algorithm R420)<br>3. Doc 2384 (0.3286, Rel) - Hidden-Line Plotting Program [J6] (Algorithm A420)<br><b>Top 10:</b><br>1. Doc 2678 (0.3417, Rel) - Visible Surface Plotting Program [J6] (Algorithm A475)<br>2. Doc 2473 (0.3360, Rel) - Hidden-Line Plotting Program (Algorithm R420)<br>3. Doc 2384 (0.3286, Rel) - Hidden-Line Plotting Program [J6] (Algorithm A420)<br>4. Doc 2564 (0.2572, Rel) - Hidden-Line Plotting Program (Algorithm R420)<br>5. Doc 2637 (0.2572, Rel) - Hidden-Line Plotting Program (Algorithm R420)<br>6. Doc 2441 (0.2527, Rel) - Hidden-Line Plotting Program (Algorithm R420)<br>7. Doc 2638 (0.2490, Rel) - Hidden-Line Plotting Program (Algorithm R420)<br>8. Doc 2751 (0.2282, Rel) - Illumination for Computer Generated Pictures<br>9. Doc 266 (0.2112, Non-rel) - Fitting Spheres by the Method of Least Squares<br>10. Doc 2369 (0.1824, Rel) - Hidden Lines Elimination for a Rotating Object<br><b>Metrics:</b> P@3 = 1.0000 (3/3), P@10 = 0.9000 (9/10), R-precision = 0.7059 (12/17), Time = 0.5739 ms<br><b>Remarks:</b> Query 22 finds 9 relevant documents in the top 10 (3 in the top 3) because relevant papers share exact terms like hidden, line, surface, computer. Only Doc 266 in the top 10 is non-relevant because it matches 'spheres' in another topic.<br><br><b>Example 2 (Query 62)</b><br><b>Original query:</b> Results relating parallel complexity theory (both for PRAM's and uniform circuits).<br><b>Original terms:</b> ['results', 'relating', 'parallel', 'complexity', 'theory', 'both', 'for', 'pram', 's', 'and', 'uniform', 'circuits']<br><b>Processed terms:</b> ['results', 'relating', 'parallel', 'complexity', 'theory', 'pram', 'uniform', 'circuits']<br><b>Relevant docs (8):</b> [950, 1601, 1811, 2289, 2664, 2714, 3075, 3156]<br><b>Matching docs:</b> 446<br><b>Top 3:</b><br>1. Doc 1961 (0.2979, Non-rel) - An Efficient Search Algorithm to Find the Elementary Circuits of a Graph<br>2. Doc 2430 (0.2129, Non-rel) - The Elementary Circuits of a Graph [H] (Algorithm A459)<br>3. Doc 2790 (0.2037, Non-rel) - The Elementary Circuits of a Graph (Algorithm R459)<br><b>Top 10:</b><br>1. Doc 1961 (0.2979, Non-rel) - An Efficient Search Algorithm to Find the Elementary Circuits of a Graph<br>2. Doc 2430 (0.2129, Non-rel) - The Elementary Circuits of a Graph [H] (Algorithm A459)<br>3. Doc 2790 (0.2037, Non-rel) - The Elementary Circuits of a Graph (Algorithm R459)<br>4. Doc 2975 (0.1807, Non-rel) - Remark on Uniform Insertion in Structured Data Structures<br>5. Doc 1424 (0.1760, Non-rel) - Automatic Analysis of Electronic Digital Circuits Using List Processing<br>6. Doc 2932 (0.1734, Non-rel) - Complexity of Computations<br>7. Doc 1368 (0.1682, Non-rel) - Systematic Generation of Hamiltonian Circuits<br>8. Doc 1648 (0.1527, Non-rel) - Uniform Random (Algorithm 294 [G5])<br>9. Doc 2333 (0.1506, Non-rel) - Random Vectors Uniform is Solid Angle (Algorithm R381)<br>10. Doc 3007 (0.1479, Non-rel) - Complexity of Computations (Corrigendum)<br><b>Metrics:</b> P@3 = 0.0000 (0/3), P@10 = 0.0000 (0/10), R-precision = 0.0000 (0/8), Time = 0.2663 ms<br><b>Remarks:</b> Query 62 fails to place any relevant paper in the top 10 because 'pram' is missing from the index and general words like relating, complexity, theory, circuits match unrelated documents such as Doc 1961. Without stemming or synonyms, relevant papers like Doc 950 (sharing only results, parallel) receive lower scores. | <b>Evaluated queries:</b> 52 (excluded 12 unjudged)<br><b>P@3:</b><br>- Min = 0.0000<br>- Max = 1.0000<br>- Avg = 0.4551<br><b>P@10:</b><br>- Min = 0.0000<br>- Max = 0.9000<br>- Avg = 0.3250<br><b>R-precision:</b><br>- Min = 0.0000<br>- Max = 1.0000<br>- Avg = 0.3629 | Across 52 evaluated CACM queries, TF-IDF cosine similarity reaches average P@3 = 0.4551, P@10 = 0.3250, and R-precision = 0.3629. It works well when documents share exact query terms (Query 22), but misses papers with different word forms, synonyms, or missing terms (Query 62). |
| --- | --- | --- | --- | --- | --- |

## Expanded Results (Copy-Ready Format)

Student name: Your Name

### Information about processing

#### 1. Preprocessing documents
- Use `.T`, `.W`, `.A`, and `.K` from `cacm.all`.
- Strip HTML if present, lowercase, tokenize with `[a-z0-9]+`, drop 1-character tokens and `common_words` stop words, and keep repeated terms (no stemming).

#### 2. Processing the information need to obtain the retrieval query
- Use `.W` (and `.A` if present) from `query.text`.
- Lowercase, remove fixed request phrases (e.g., `i am interested in`, `i'd like to find`, `find articles on`), apply `preprocess()`, and ignore unknown terms when scoring.

#### 3. Ranking method
- TF-IDF and cosine similarity:
  - `TF(t, d) = 1 + ln(count(t, d))`, `TF(t, q) = 1 + ln(count(t, q))`
  - `IDF(t) = ln((N + 1) / (df(t) + 1)) + 1`
  - `weight(t, d) = TF(t, d) * IDF(t)`, `weight(t, q) = TF(t, q) * IDF(t)`
  - `score(q, d) = dot_product(q, d) / (norm(q) * norm(d))`

### 2 examples of query – retrieved documents – relevancy

### Example 1 (Successful Retrieval)
Query ID: 22
Query Text: I am interested in hidden-line and hidden-surface algorithms for cylinders, toroids, spheres, and cones. This is a rather specialized topic in computer graphics.
Original terms: ['i', 'am', 'interested', 'in', 'hidden', 'line', 'and', 'hidden', 'surface', 'algorithms', 'for', 'cylinders', 'toroids', 'spheres', 'and', 'cones', 'this', 'is', 'a', 'rather', 'specialized', 'topic', 'in', 'computer', 'graphics']
After preprocessing: ['hidden', 'line', 'hidden', 'surface', 'algorithms', 'cylinders', 'toroids', 'spheres', 'cones', 'specialized', 'topic', 'computer', 'graphics']
Terms used: ['hidden', 'line', 'hidden', 'surface', 'algorithms', 'cylinders', 'spheres', 'cones', 'specialized', 'topic', 'computer', 'graphics']
Terms not found: ['toroids']
Relevant documents (17): [2369, 2384, 2441, 2473, 2564, 2637, 2638, 2678, 2692, 2751, 2760, 2761, 2827, 2828, 2829, 3116, 3149]
Matching documents: 875

Top 3 Retrieved Documents:
| Rank | Document ID | Score | Relevance | Title |
|---|---|---|---|---|
| 1 | 2678 | 0.3417 | Relevant | Visible Surface Plotting Program [J6] (Algorithm A475) |
| 2 | 2473 | 0.3360 | Relevant | Hidden-Line Plotting Program (Algorithm R420) |
| 3 | 2384 | 0.3286 | Relevant | Hidden-Line Plotting Program [J6] (Algorithm A420) |

Top 10 Retrieved Documents:
| Rank | Document ID | Score | Relevance | Title |
|---|---|---|---|---|
| 1 | 2678 | 0.3417 | Relevant | Visible Surface Plotting Program [J6] (Algorithm A475) |
| 2 | 2473 | 0.3360 | Relevant | Hidden-Line Plotting Program (Algorithm R420) |
| 3 | 2384 | 0.3286 | Relevant | Hidden-Line Plotting Program [J6] (Algorithm A420) |
| 4 | 2564 | 0.2572 | Relevant | Hidden-Line Plotting Program (Algorithm R420) |
| 5 | 2637 | 0.2572 | Relevant | Hidden-Line Plotting Program (Algorithm R420) |
| 6 | 2441 | 0.2527 | Relevant | Hidden-Line Plotting Program (Algorithm R420) |
| 7 | 2638 | 0.2490 | Relevant | Hidden-Line Plotting Program (Algorithm R420) |
| 8 | 2751 | 0.2282 | Relevant | Illumination for Computer Generated Pictures |
| 9 | 266 | 0.2112 | Non-relevant | Fitting Spheres by the Method of Least Squares |
| 10 | 2369 | 0.1824 | Relevant | Hidden Lines Elimination for a Rotating Object |

P@3: 1.0000 (3/3) | P@10: 0.9000 (9/10) | R-precision: 0.7059 (12/17) | Time: 0.5739 ms
Remarks: Query 22 finds 9 relevant documents in the top 10 (3 in the top 3) because relevant papers share exact terms like hidden, line, surface, computer. Only Doc 266 in the top 10 is non-relevant because it matches 'spheres' in another topic.

### Example 2 (Retrieval Limitation)
Query ID: 62
Query Text: Results relating parallel complexity theory (both for PRAM's and uniform circuits).
Original terms: ['results', 'relating', 'parallel', 'complexity', 'theory', 'both', 'for', 'pram', 's', 'and', 'uniform', 'circuits']
After preprocessing: ['results', 'relating', 'parallel', 'complexity', 'theory', 'pram', 'uniform', 'circuits']
Terms used: ['results', 'relating', 'parallel', 'complexity', 'theory', 'uniform', 'circuits']
Terms not found: ['pram']
Relevant documents (8): [950, 1601, 1811, 2289, 2664, 2714, 3075, 3156]
Matching documents: 446

Top 3 Retrieved Documents:
| Rank | Document ID | Score | Relevance | Title |
|---|---|---|---|---|
| 1 | 1961 | 0.2979 | Non-relevant | An Efficient Search Algorithm to Find the Elementary Circuits of a Graph |
| 2 | 2430 | 0.2129 | Non-relevant | The Elementary Circuits of a Graph [H] (Algorithm A459) |
| 3 | 2790 | 0.2037 | Non-relevant | The Elementary Circuits of a Graph (Algorithm R459) |

Top 10 Retrieved Documents:
| Rank | Document ID | Score | Relevance | Title |
|---|---|---|---|---|
| 1 | 1961 | 0.2979 | Non-relevant | An Efficient Search Algorithm to Find the Elementary Circuits of a Graph |
| 2 | 2430 | 0.2129 | Non-relevant | The Elementary Circuits of a Graph [H] (Algorithm A459) |
| 3 | 2790 | 0.2037 | Non-relevant | The Elementary Circuits of a Graph (Algorithm R459) |
| 4 | 2975 | 0.1807 | Non-relevant | Remark on Uniform Insertion in Structured Data Structures |
| 5 | 1424 | 0.1760 | Non-relevant | Automatic Analysis of Electronic Digital Circuits Using List Processing |
| 6 | 2932 | 0.1734 | Non-relevant | Complexity of Computations |
| 7 | 1368 | 0.1682 | Non-relevant | Systematic Generation of Hamiltonian Circuits |
| 8 | 1648 | 0.1527 | Non-relevant | Uniform Random (Algorithm 294 [G5]) |
| 9 | 2333 | 0.1506 | Non-relevant | Random Vectors Uniform is Solid Angle (Algorithm R381) |
| 10 | 3007 | 0.1479 | Non-relevant | Complexity of Computations (Corrigendum) |

P@3: 0.0000 (0/3) | P@10: 0.0000 (0/10) | R-precision: 0.0000 (0/8) | Time: 0.2663 ms
Remarks: Query 62 fails to place any relevant paper in the top 10 because 'pram' is missing from the index and general words like relating, complexity, theory, circuits match unrelated documents such as Doc 1961. Without stemming or synonyms, relevant papers like Doc 950 (sharing only results, parallel) receive lower scores.

### Overall Evaluation Metrics

Evaluated queries: 52 (excluded 12 unjudged: [34, 35, 41, 46, 47, 50, 51, 52, 53, 54, 55, 56])

P@3:
- Min = 0.0000
- Max = 1.0000
- Avg = 0.4551

P@10:
- Min = 0.0000
- Max = 0.9000
- Avg = 0.3250

R-precision:
- Min = 0.0000
- Max = 1.0000
- Avg = 0.3629

### Remarks

Across 52 evaluated CACM queries, TF-IDF cosine similarity reaches average P@3 = 0.4551, P@10 = 0.3250, and R-precision = 0.3629. It works well when documents share exact query terms (Query 22), but misses papers with different word forms, synonyms, or missing terms (Query 62).
