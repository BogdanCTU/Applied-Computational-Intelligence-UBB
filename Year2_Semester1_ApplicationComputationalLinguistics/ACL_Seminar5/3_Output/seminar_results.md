# Seminar Results – CACM Ranked IR System (Part 2)

| No. | Student name | Information about processing | 2 examples of query – retrieved documents – relevancy | P@3, P@10, R-precision Min, Max, Avg | Remarks |
|---|---|---|---|---|---|
| 1 | Your Name | <b>1. Preprocessing documents:</b><br>Use .T, .W, .A, .K from cacm.all; strip HTML if present; lowercase; regex tokenize [a-z0-9]+; drop 1-char tokens; remove CACM common_words stop words; keep repeated terms; no stemming/lemmatization.<br><b>2. Processing the information need:</b><br>Use .W (and .A if present) from query.text; lowercase; remove fixed introductory request phrases (e.g., 'i am interested in', 'i'd like to find', 'find articles on'); apply the same preprocess() function; keep repeated terms; ignore OOV terms during scoring.<br><b>3. Ranking method:</b><br>Vector Space Model with TF-IDF and cosine similarity.<br>TF(t,d) = 1 + ln(count(t,d)), TF(t,q) = 1 + ln(count(t,q))<br>IDF(t) = ln((N + 1) / (df(t) + 1)) + 1<br>weight(t,x) = TF(t,x) * IDF(t)<br>score(q,d) = dot(q,d) / (norm(q) * norm(d)) | <b>Example 1 (Query 22)</b><br><b>Original query:</b> I am interested in hidden-line and hidden-surface algorithms for cylinders, toroids, spheres, and cones. This is a rather specialized topic in computer graphics.<br><b>Original terms:</b> ['i', 'am', 'interested', 'in', 'hidden', 'line', 'and', 'hidden', 'surface', 'algorithms', 'for', 'cylinders', 'toroids', 'spheres', 'and', 'cones', 'this', 'is', 'a', 'rather', 'specialized', 'topic', 'in', 'computer', 'graphics']<br><b>Processed terms:</b> ['hidden', 'line', 'hidden', 'surface', 'algorithms', 'cylinders', 'toroids', 'spheres', 'cones', 'specialized', 'topic', 'computer', 'graphics']<br><b>Relevant docs (17):</b> [2369, 2384, 2441, 2473, 2564, 2637, 2638, 2678, 2692, 2751, 2760, 2761, 2827, 2828, 2829, 3116, 3149]<br><b>Matching docs:</b> 875<br><b>Top 3:</b><br>1. Doc 2678 (0.3417, Rel) - Visible Surface Plotting Program [J6] (Algorithm A475)<br>2. Doc 2473 (0.3360, Rel) - Hidden-Line Plotting Program (Algorithm R420)<br>3. Doc 2384 (0.3286, Rel) - Hidden-Line Plotting Program [J6] (Algorithm A420)<br><b>Top 10:</b><br>1. Doc 2678 (0.3417, Rel) - Visible Surface Plotting Program [J6] (Algorithm A475)<br>2. Doc 2473 (0.3360, Rel) - Hidden-Line Plotting Program (Algorithm R420)<br>3. Doc 2384 (0.3286, Rel) - Hidden-Line Plotting Program [J6] (Algorithm A420)<br>4. Doc 2564 (0.2572, Rel) - Hidden-Line Plotting Program (Algorithm R420)<br>5. Doc 2637 (0.2572, Rel) - Hidden-Line Plotting Program (Algorithm R420)<br>6. Doc 2441 (0.2527, Rel) - Hidden-Line Plotting Program (Algorithm R420)<br>7. Doc 2638 (0.2490, Rel) - Hidden-Line Plotting Program (Algorithm R420)<br>8. Doc 2751 (0.2282, Rel) - Illumination for Computer Generated Pictures<br>9. Doc 266 (0.2112, Non-rel) - Fitting Spheres by the Method of Least Squares<br>10. Doc 2369 (0.1824, Rel) - Hidden Lines Elimination for a Rotating Object<br><b>Metrics:</b> P@3 = 1.0000 (3/3), P@10 = 0.9000 (9/10), R-precision = 0.7059 (12/17), Time = 0.5745 ms<br><b>Remarks:</b> Query 22 performs strongly because 9 of the top 10 retrieved documents (including 3 of the top 3) are relevant, sharing specific technical terms such as hidden, line, surface, computer, graphics. The single non-relevant item in the top 10 (Doc 266: 'Fitting Spheres by the Method of Least Squares') ranks high because it matches query term(s) ['spheres'] in a different mathematical context. Although the term(s) ['toroids'] do not appear in the collection vocabulary, the remaining 12 indexed terms provide a clear signal.<br><br><b>Example 2 (Query 62)</b><br><b>Original query:</b> Results relating parallel complexity theory (both for PRAM's and uniform circuits).<br><b>Original terms:</b> ['results', 'relating', 'parallel', 'complexity', 'theory', 'both', 'for', 'pram', 's', 'and', 'uniform', 'circuits']<br><b>Processed terms:</b> ['results', 'relating', 'parallel', 'complexity', 'theory', 'pram', 'uniform', 'circuits']<br><b>Relevant docs (8):</b> [950, 1601, 1811, 2289, 2664, 2714, 3075, 3156]<br><b>Matching docs:</b> 446<br><b>Top 3:</b><br>1. Doc 1961 (0.2979, Non-rel) - An Efficient Search Algorithm to Find the Elementary Circuits of a Graph<br>2. Doc 2430 (0.2129, Non-rel) - The Elementary Circuits of a Graph [H] (Algorithm A459)<br>3. Doc 2790 (0.2037, Non-rel) - The Elementary Circuits of a Graph (Algorithm R459)<br><b>Top 10:</b><br>1. Doc 1961 (0.2979, Non-rel) - An Efficient Search Algorithm to Find the Elementary Circuits of a Graph<br>2. Doc 2430 (0.2129, Non-rel) - The Elementary Circuits of a Graph [H] (Algorithm A459)<br>3. Doc 2790 (0.2037, Non-rel) - The Elementary Circuits of a Graph (Algorithm R459)<br>4. Doc 2975 (0.1807, Non-rel) - Remark on Uniform Insertion in Structured Data Structures<br>5. Doc 1424 (0.1760, Non-rel) - Automatic Analysis of Electronic Digital Circuits Using List Processing<br>6. Doc 2932 (0.1734, Non-rel) - Complexity of Computations<br>7. Doc 1368 (0.1682, Non-rel) - Systematic Generation of Hamiltonian Circuits<br>8. Doc 1648 (0.1527, Non-rel) - Uniform Random (Algorithm 294 [G5])<br>9. Doc 2333 (0.1506, Non-rel) - Random Vectors Uniform is Solid Angle (Algorithm R381)<br>10. Doc 3007 (0.1479, Non-rel) - Complexity of Computations (Corrigendum)<br><b>Metrics:</b> P@3 = 0.0000 (0/3), P@10 = 0.0000 (0/10), R-precision = 0.0000 (0/8), Time = 0.2589 ms<br><b>Remarks:</b> Query 62 misses important domain terminology because ['pram'] is not in the collection vocabulary. Meanwhile, non-relevant documents such as Doc 1961 ('An Efficient Search Algorithm to Find the Elementary Circuits of a Graph') score highly because they repeat general or ambiguous query words like ['relating', 'complexity', 'theory', 'circuits'] in a different topic. Because keyword TF-IDF has no stemming or semantic understanding, relevant papers such as Doc 950 ('Parallel Methods for Integrating Ordinary Differential Equations', sharing only ['results', 'parallel']) rank outside the top 10. | <b>Evaluated queries:</b> 52 (excluded 12 unjudged)<br><b>P@3:</b><br>- Min = 0.0000<br>- Max = 1.0000<br>- Avg = 0.4551<br><b>P@10:</b><br>- Min = 0.0000<br>- Max = 0.9000<br>- Avg = 0.3250<br><b>R-precision:</b><br>- Min = 0.0000<br>- Max = 1.0000<br>- Avg = 0.3629 | On 52 evaluated CACM queries, TF-IDF cosine similarity reaches an average P@3 of 0.4551, P@10 of 0.3250, and R-precision of 0.3629. It retrieves relevant documents well when query and document use the same technical terms (e.g., Query 22), but struggles when relevant papers use different word forms or synonyms, or when query words are ambiguous or missing from the vocabulary (e.g., Query 62). |

---

## Expanded Results (Copy-Ready Format)

**Student name:** Your Name

### Information about processing

#### 1. Preprocessing documents
- Fields used from `cacm.all`: `.T` (title), `.W` (abstract), `.A` (authors), `.K` (keywords).
- Strip HTML markup if present, convert to lowercase, tokenize using `[a-z0-9]+`.
- Remove 1-character tokens and CACM `common_words` stop words; keep repeated terms; no stemming or lemmatization.

#### 2. Processing the information need to obtain the retrieval query
- Preserve original `.W` text (and `.A` authors when present).
- Lowercase and remove fixed introductory request phrases (e.g., `i am interested in`, `i'd like to find`, `find articles on`).
- Apply the same `preprocess()` function used for documents; ignore terms not in the index vocabulary during scoring.

#### 3. Ranking method
- Vector Space Model with TF-IDF and cosine similarity:
  - `TF(t, d) = 1 + ln(count(t, d))`, `TF(t, q) = 1 + ln(count(t, q))`
  - `IDF(t) = ln((N + 1) / (df(t) + 1)) + 1`
  - `weight(t, d) = TF(t, d) * IDF(t)`, `weight(t, q) = TF(t, q) * IDF(t)`
  - `score(q, d) = dot_product(q, d) / (||q|| * ||d||)`

### 2 examples of query – retrieved documents – relevancy

### Example 1 (Successful Retrieval)

**Query ID:** 22
**Query Text:** I am interested in hidden-line and hidden-surface algorithms for cylinders, toroids, spheres, and cones. This is a rather specialized topic in computer graphics.

**Query Processing:**
- Original terms: ['i', 'am', 'interested', 'in', 'hidden', 'line', 'and', 'hidden', 'surface', 'algorithms', 'for', 'cylinders', 'toroids', 'spheres', 'and', 'cones', 'this', 'is', 'a', 'rather', 'specialized', 'topic', 'in', 'computer', 'graphics']
- After preprocessing: ['hidden', 'line', 'hidden', 'surface', 'algorithms', 'cylinders', 'toroids', 'spheres', 'cones', 'specialized', 'topic', 'computer', 'graphics']
- Terms used for retrieval: ['hidden', 'line', 'hidden', 'surface', 'algorithms', 'cylinders', 'spheres', 'cones', 'specialized', 'topic', 'computer', 'graphics']
- Terms not found in the index: ['toroids']

**Relevance Information:**
- Number of relevant documents: 17
- Relevant document IDs: [2369, 2384, 2441, 2473, 2564, 2637, 2638, 2678, 2692, 2751, 2760, 2761, 2827, 2828, 2829, 3116, 3149]

**Retrieval Results:**
- Total matching documents: 875

**Top 3 Retrieved Documents:**
| Rank | Document ID | Score | Relevance | Title |
|---|---|---|---|---|
| 1 | 2678 | 0.3417 | Relevant | Visible Surface Plotting Program [J6] (Algorithm A475) |
| 2 | 2473 | 0.3360 | Relevant | Hidden-Line Plotting Program (Algorithm R420) |
| 3 | 2384 | 0.3286 | Relevant | Hidden-Line Plotting Program [J6] (Algorithm A420) |

**Top 10 Retrieved Documents:**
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

**Evaluation Metrics:**
- P@3: 1.0000 (3/3)
- P@10: 0.9000 (9/10)
- R-precision: 0.7059 (12/17)
- Query time: 0.5745 ms

**Remarks:**
Query 22 performs strongly because 9 of the top 10 retrieved documents (including 3 of the top 3) are relevant, sharing specific technical terms such as hidden, line, surface, computer, graphics. The single non-relevant item in the top 10 (Doc 266: 'Fitting Spheres by the Method of Least Squares') ranks high because it matches query term(s) ['spheres'] in a different mathematical context. Although the term(s) ['toroids'] do not appear in the collection vocabulary, the remaining 12 indexed terms provide a clear signal.

### Example 2 (Retrieval Limitation)

**Query ID:** 62
**Query Text:** Results relating parallel complexity theory (both for PRAM's and uniform circuits).

**Query Processing:**
- Original terms: ['results', 'relating', 'parallel', 'complexity', 'theory', 'both', 'for', 'pram', 's', 'and', 'uniform', 'circuits']
- After preprocessing: ['results', 'relating', 'parallel', 'complexity', 'theory', 'pram', 'uniform', 'circuits']
- Terms used for retrieval: ['results', 'relating', 'parallel', 'complexity', 'theory', 'uniform', 'circuits']
- Terms not found in the index: ['pram']

**Relevance Information:**
- Number of relevant documents: 8
- Relevant document IDs: [950, 1601, 1811, 2289, 2664, 2714, 3075, 3156]

**Retrieval Results:**
- Total matching documents: 446

**Top 3 Retrieved Documents:**
| Rank | Document ID | Score | Relevance | Title |
|---|---|---|---|---|
| 1 | 1961 | 0.2979 | Non-relevant | An Efficient Search Algorithm to Find the Elementary Circuits of a Graph |
| 2 | 2430 | 0.2129 | Non-relevant | The Elementary Circuits of a Graph [H] (Algorithm A459) |
| 3 | 2790 | 0.2037 | Non-relevant | The Elementary Circuits of a Graph (Algorithm R459) |

**Top 10 Retrieved Documents:**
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

**Evaluation Metrics:**
- P@3: 0.0000 (0/3)
- P@10: 0.0000 (0/10)
- R-precision: 0.0000 (0/8)
- Query time: 0.2589 ms

**Remarks:**
Query 62 misses important domain terminology because ['pram'] is not in the collection vocabulary. Meanwhile, non-relevant documents such as Doc 1961 ('An Efficient Search Algorithm to Find the Elementary Circuits of a Graph') score highly because they repeat general or ambiguous query words like ['relating', 'complexity', 'theory', 'circuits'] in a different topic. Because keyword TF-IDF has no stemming or semantic understanding, relevant papers such as Doc 950 ('Parallel Methods for Integrating Ordinary Differential Equations', sharing only ['results', 'parallel']) rank outside the top 10.

### Overall Evaluation Metrics

Evaluated queries: 52 (excluded 12 queries without judgments: [34, 35, 41, 46, 47, 50, 51, 52, 53, 54, 55, 56])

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

On 52 evaluated CACM queries, TF-IDF cosine similarity reaches an average P@3 of 0.4551, P@10 of 0.3250, and R-precision of 0.3629. It retrieves relevant documents well when query and document use the same technical terms (e.g., Query 22), but struggles when relevant papers use different word forms or synonyms, or when query words are ambiguous or missing from the vocabulary (e.g., Query 62).
