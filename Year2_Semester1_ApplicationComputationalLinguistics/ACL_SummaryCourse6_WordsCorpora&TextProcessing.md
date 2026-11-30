# ACL Course 6

## 6.1 Words, Corpora and Text Processing

### What Is a Word?
* **Word**: A basic unit of language with a written form (symbols), a spoken form (sounds) and a meaning;
* **Morpheme**: The smallest meaningful unit of a word. Words are built from a **base** (root) and **affixes** (prefixes or suffixes);
  * *Why morphemes matter*: They aid vocabulary building, grammar and syntax understanding, learning new languages and decoding unfamiliar words;
* **Words in text**: Analyzed through **word relationships** (collocations, grammatical roles, semantics) and **statistical properties** (frequency).

### Corpora and Word Counts
* **Corpus** (plural: **corpora**): A large, structured collection of written or spoken texts used for language analysis;
* Three ways to count words in a corpus:
  * **Token**: Every individual occurrence of a word in a text (counts repeats);
  * **Type**: A unique word form in the vocabulary;
  * **Term**: A normalized word type included in a search system's dictionary;
* *Example (Shakespeare's 43 plays)*: 884,421 tokens, 28,829 unique types (12,493 occur only once), averaging 22,595 words per play.

### Initial Stages of Text Processing in Information Retrieval (IR)
**Information Retrieval (IR)** is the process of finding relevant documents in a collection for a user's query. Before indexing, raw text goes through four steps:

1. **Tokenization**: Splitting a character sequence into individual word tokens. This can be tricky with punctuation, contractions (`"John's"`, `"aren't"`), or languages without clear word boundaries;
2. **Normalization**: Mapping different text variations to the same standard form so queries match documents (e.g., `U.S.A.` $\rightarrow$ `USA`);
3. **Stemming**: Trimming word endings so different forms of the same root match (e.g., `authorize`, `authorization` $\rightarrow$ `author`);
4. **Stop Word Removal**: Optionally removing very common words that carry little search value (e.g., `the`, `a`, `to`, `of`).

### Inverted Index Construction
An **inverted index** is a data structure that maps each term in the dictionary to a list of document IDs (**postings list**) where that term appears.

```mermaid
flowchart LR
    A["Documents<br/>(e.g., 'Friends, Romans, countrymen.')"] --> B[Tokenizer]
    B --> C["Token Stream<br/>(Friends | Romans | countrymen)"]
    C --> D[Linguistic Modules<br/>Normalization & Stemming]
    D --> E["Modified Tokens<br/>(friend | roman | countryman)"]
    E --> F[Indexer]
    F --> G["Inverted Index<br/>friend → [2, 4]<br/>roman → [1, 2]<br/>countryman → [13, 16]"]
```

### Text Representations and Statistical Laws

* **Set of Words (SOW)**: Represents a text by which unique words appear, ignoring counts and order;
* **Bag of Words (BOW)**: Represents a text by its word frequencies, ignoring grammar and word order;
* **Zipf's Law**: Describes the relationship between word frequency and rarity—a few words occur very often, while most words occur rarely;
* **Heaps' Law**: Describes the rate at which new unique words (vocabulary size) appear as a corpus grows larger.

---

## 6.2 Term Weighting, TF-IDF, BM25 and Modern Search

### Core Frequency Measures

* **Collection Frequency ($cf_t$)**: Total number of times term $t$ appears across the entire corpus;
* **Document Frequency ($df_t$)**: Number of documents in the corpus that contain term $t$;
* *Why $df_t$ matters over $cf_t$*: Two words can have nearly identical $cf_t$ but very different $df_t$. In the Reuters collection (806,791 docs), `try` ($cf = 10{,}422, df = 8{,}760$) is spread broadly, while `insurance` ($cf = 10{,}440, df = 3{,}997$) is concentrated in fewer, more specific documents;
* **Term Frequency ($tf_{t,d}$)**: Number of times term $t$ appears in document $d$;
* **Boolean frequency ($bool\text{-}tf_{t,d}$)**: $1$ if $t$ appears in $d$, else $0$;
* **Sublinear scaling ($wtf_{t,d}$)**: Dampens high term counts (e.g., using logarithms) so repeating a word 10 times does not make a document 10 times more relevant;
* **Normalized TF ($ntf_{t,d}$)**: Scales $tf_{t,d}$ down by the largest $tf$ value in document $d$ using a smoothing constant $a$;
* **Inverse Document Frequency ($idf_t$)**: Measures how rare and informative a term is across $N$ total documents. Rare terms get higher weights (e.g., `auto` with $df = 6{,}723$ has $idf = 2.08$, whereas `best` with $df = 25{,}235$ has $idf = 1.50$).

### SMART Weighting Notation

In the **SMART** (System for the Mechanical Analysis and Retrieval of Text) framework, a term's weight is broken into three factors and document-query similarity is computed using the **dot product**:

$$w_{t,d} = \frac{tf_{t,d} \cdot idf_t}{\text{norm}}$$

| Component | Code & Name | Formula |
| --- | --- | --- |
| **Term Frequency** | `n` (natural) | $tf_{t,d}$ |
|  | `l` (logarithm) | $1 + \log(tf_{t,d})$ |
|  | `a` (augmented) | $0.5 + \frac{0.5 \times tf_{t,d}}{\max_t(tf_{t,d})}$ |
|  | `b` (boolean) | $1 \text{ if } tf_{t,d} > 0, \text{ else } 0$ |
|  | `L` (log ave) | $\frac{1 + \log(tf_{t,d})}{1 + \log(\text{ave}_{t \in d}(tf_{t,d}))}$ |
| **Document Frequency** | `n` (no) | $1$ |
|  | `t` (idf) | $\log\frac{N}{df_t}$ |
|  | `p` (prob idf) | $\max\left\{0, \log\frac{N - df_t}{df_t}\right\}$ |
| **Normalization** | `n` (none) | $1$ |
|  | `c` (cosine) | $\frac{1}{\sqrt{w_1^2 + w_2^2 + \dots + w_M^2}}$ |
|  | `u` (pivoted unique) | $1 / u$ |
|  | `b` (byte size) | $1 / \text{CharLength}^\alpha \quad (\alpha < 1)$ |

*Other common variants*: Scikit-learn uses smoothed IDF: $\text{tf-idf}_{t,d} = tf_{t,d} \cdot \left(\log\left(\frac{1+N}{1+df_t}\right) + 1\right)$. Alternatives include $\frac{1}{df_t}$ and $\left(\log\frac{N}{df_t}\right)^2$.

### Worked Example: Vector Space Similarity (Manning Ex. 6.19)

* **Setup**: Query = `"digital cameras"`, Document = `"digital cameras and video cameras"`, $N = 10{,}000{,}000$, stop word = `and`. Use logarithmic weighting (`wf`) for both, `idf` for query only and cosine normalization for document only ($\log_{10} 2 \approx 0.3$);
* **Document Cosine Norm**: $\sqrt{1^2 + 1^2 + 1.3^2} = \sqrt{3.69} \approx 1.92 \implies \frac{1}{\sqrt{3.69}} \approx 0.52$.

| Term | $df_t$ | $idf_t$ | Query $tf$ | Query $wf$ | $q_i = wf \cdot idf$ | Doc $tf$ | Doc $wf$ | $d_i$ (norm $wf$) | $q_i \cdot d_i$ |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `digital` | 10,000 | 3.0 | 1 | 1.0 | 3.0 | 1 | 1.0 | 0.52 | 1.56 |
| `video` | 100,000 | 2.0 | 0 | 0.0 | 0.0 | 1 | 1.0 | 0.52 | 0.00 |
| `cameras` | 50,000 | 2.3 | 1 | 1.0 | 2.3 | 2 | 1.3 | 0.67 | 1.54 |

* **Final Similarity Score**: $1.56 + 0.00 + 1.54 = \mathbf{3.10}$.

### Term Frequency Saturation and Okapi BM25

Raw term frequency grows linearly without bound. **TF saturation** caps the contribution of repeated words using a regularization parameter $k$:

$$TF(w, d) = \frac{(k + 1) \cdot x}{x + k}$$

where $x = c(w, d)$ is the raw count of word $w$ in document $d$. As $x \to \infty$, the weight levels off at $k + 1$.

**Okapi BM25** builds on this saturation curve and adds document length normalization:

$$BM25(d, q) = \sum_{i \in q} IDF_i \cdot \frac{tf_{i,d} \cdot (k + 1)}{tf_{i,d} + k \cdot \left(1 - b + b \cdot \frac{|d|}{\text{avgdl}}\right)}$$

* $|d|$: Length of document $d$; $\text{avgdl}$: Average document length in the corpus;
* **Typical defaults**: $k \in [1.2, 2]$, $b = 0.75$ ($b$ controls how strongly long documents are penalized);
* **BM25 Variants**:
* **BM11**: Sets $b = 1$ (full length normalization);
* **BM15**: Sets $b = 0$ (no length normalization);
* **BM25+**: Adds a constant lower-bound parameter $\delta$ (default value used when no training data is available) so very long documents are not overly penalized:

$$BM25+(d, q) = \sum_{i \in q} IDF_i \cdot \left(\frac{tf_{i,d} \cdot (k + 1)}{tf_{i,d} + k \cdot \left(1 - b + b \cdot \frac{|d|}{\text{avgdl}}\right)} + \delta\right)$$

### Evolution and Modern Search (Hybrid Retrieval)

* **Historical shift**: Before TREC (1990s), TF-IDF + cosine similarity was considered optimal. Large-scale TREC evaluations showed that **pivoted length normalization** and **Okapi BM25** (with dot-product scoring) outperform standard cosine TF-IDF;
* **Core paradigm**: Both classical and modern neural search follow the same pipeline: **Represent $\rightarrow$ Compare $\rightarrow$ Rank**.

| Classical VSM | Modern Neural Equivalent |
| --- | --- |
| Term vectors | Embeddings |
| TF-IDF weighting | Learned term importance |
| Cosine similarity | Dense-vector similarity |
| Relevance feedback | Query expansion / RAG feedback |

* **Hybrid Retrieval**: Modern search engines run **sparse** and **dense** retrieval independently and merge the results to combine their strengths.

| Feature | Sparse Retrieval (BM25, TF-IDF) | Dense Retrieval (Embedding Models) |
| --- | --- | --- |
| **Matching type** | Exact keyword matching | Semantic (meaning-based) matching |
| **Strengths** | Highly explainable; strong on exact/rare terms | Better recall; understands synonyms |
| **Weaknesses** | Weak on synonyms | Weak on rare entities and out-of-vocabulary (OOV) terms |

---

## 6.3 Dictionaries and Tolerant Retrieval

### Dictionary Data Structures

Dictionaries store the vocabulary of terms for fast lookup using hash tables, balanced trees, or prefix trees.

* **Prefix Tree (Trie)**: A tree storing strings where every common prefix shares a single node/path (e.g., `at`, `ate`, `on`, `one`, `out`);
* **Compact Prefix Tree (Compact Trie)**: A trie where non-branching chains of nodes are merged into single labeled edges to save space (e.g., compressing `r` $\to$ `om` $\to$ `an` $\to$ `e` / `us` for `romane` and `romanus`).

### Wildcard Queries (`*`)

**Tolerant retrieval** handles imperfect or flexible queries, such as **wildcard queries** using `*` (matches zero or more characters) in trailing (`red*`), leading (`*ing`), or middle/multiple (`hel*o`, `fi*mo*er`) positions. A standard trie handles trailing wildcards easily, but leading or middle wildcards require specialized indexes.

#### 1. Permuterm Index

* **Construction**: Append a special end-of-term symbol `$` to each word and index all cyclic rotations pointing back to the original term;
* *Example (`mama`)*: `mama$`, `ama$m`, `ma$ma`, `a$mam`, `$mama`
* **Querying**: Append `$` to the query, rotate it until `*` is at the end and perform a standard prefix lookup;
* `s*ng` $\rightarrow$ search `ng$s*`;
* Multiple wildcards (`fi*mo*er`): Search `er$fi*` in the permuterm index, then filter returned terms for `mo`.

#### 2. k-gram Index

* **k-gram**: A contiguous sequence of $k$ characters. The `$` symbol marks the start and end of a word;
* *Example (3-grams for `castle`)*: `$ca`, `cas`, `ast`, `stl`, `tle`, `le$`;
* **Structure**: Maps every k-gram to a postings list of all vocabulary terms containing it (e.g., `etr` $\rightarrow$ `beetroot`, `metric`, `petrify`, `retrieval`);
* **Querying**: Convert the wildcard query into a Boolean `AND` of its k-grams;
* *Example (`*fi*mo*er` with 2-grams)*: `fi AND mo AND er AND r$`.


* **False Positives Problem**: Intersecting k-gram lists ignores character order;
* `modifier` contains `fi`, `mo`, `er`, `r$`, so it falsely matches `*fi*mo*er`;
* `retired` contains `$re` and `red`, so it falsely matches `red*` using 3-grams;
* *Solution*: Run a **post-filtering step** on the candidate terms to verify the exact wildcard pattern.

#### Permuterm Index vs. k-gram Index

| Feature | Permuterm Index | k-gram Index |
| --- | --- | --- |
| **Space cost** | High ($\approx \text{avg term length} \times \text{vocab size}$) | Small |
| **Single `*` query** | Direct prefix lookup | Candidate generation + post-filtering |
| **Useful for spelling correction** | No | Yes |

---

## 6.4 Spelling Correction

### Core Principles and Modes

Spelling correction improves IR effectiveness (10–15% of search queries contain typos). When multiple corrections exist, prefer the candidate that is:

1. **Closest** to the misspelled word (**proximity**);
2. **More common** in the language (**frequency**).

Correction can be **automatic** or shown as a **user suggestion** and operates at two levels: **isolated-term** (single word) or **context-sensitive** (surrounding words).

### Edit Distance and String Similarity Metrics

**Edit distance** measures how dissimilar two strings are by counting the minimum number of operations needed to transform one into the other.

| Metric | Allowed Operations / Definition | Key Properties & Notes |
| --- | --- | --- |
| **Hamming Distance** | Substitutions at identical positions | Strings must have equal length. |
| **Levenshtein Distance** | Insert, delete, substitute (replace) | Upper bound is $\max(\|s_1\|, \|s_$. Time: $e: $O(\|s_1\| \cdot $. <br>*(Examples: `(dof, dog) = 1`, `(cat, act) = 2`, `(fast, cats) = 3`)* |
| **Damerau-Levenshtein** | Insert, delete, substitute, **adjacent transposition** (swap two neighboring chars) | Better for human typing errors (e.g., `(cat, act) = 1`). |
| **Jaro Similarity** | Matches within a distance window + transpositions | Range $[0, 1]$ ($0$ = no match, $1$ = exact match). |
| **Jaro-Winkler Similarity** | Jaro + bonus for matching prefix | Boosts strings sharing a common prefix (up to 4 chars). |

#### Levenshtein Dynamic Programming Algorithm

For strings $s_1$ (length $n$) and $s_2$ (length $m$), fill matrix $M[0..n, 0..m]$:

* Initialize: $M[i, 0] = i$ and $M[0, j] = j$;
* Recurrence for $i \ge 1, j \ge 1$:

$$M[i, j] = \min \begin{cases} M[i-1, j-1] + \mathbf{1}_{(s_1[i] \neq s_2[j])} & \text{(match/substitute)} \\ M[i-1, j] + 1 & \text{(delete)} \\ M[i, j-1] + 1 & \text{(insert)} \end{cases}$$

* Result is $M[n, m]$;
* **Damerau-Levenshtein extension**: Add a 4th option $M[i-2, j-2] + 1$ when $i, j > 1$ and $s_1[i] = s_2[j-1]$ and $s_1[i-1] = s_2[j]$;
* **k-Bounded Edit Distance**: If only distances $\le k$ matter (e.g., $k \le 2$ for spell checking), computation drops from $O(m \cdot n)$ to **$O(k \cdot (m + n))$**. Operations can also be assigned custom weights.

#### Jaro and Jaro-Winkler Formulas

* **Jaro Similarity**:

$$\text{sim}_{\text{Jaro}}(s_1, s_2) = \begin{cases} 0 & \text{if } m = 0 \\ \frac{1}{3}\left(\frac{m}{|s_1|} + \frac{m}{|s_2|} + \frac{m - t}{m}\right) & \text{otherwise} \end{cases}$$

* $m$: Number of matching characters (same character, within distance $\left\lfloor \frac{\max(|s_1|, |s_2|)}{2} \right\rfloor - 1$);
* $t$: Number of transpositions (number of matching characters out of order, divided by 2);
* **Jaro-Winkler Similarity**:

$$\text{sim}_{\text{Winkler}} = \text{sim}_{\text{Jaro}} + \ell \cdot p \cdot (1 - \text{sim}_{\text{Jaro}})$$

* $\ell$: Length of common prefix at the start of the strings (max 4; if first character differs, $\ell = 0$);
* $p$: Scaling factor ($p \le 0.25$, typically $p = 0.1$).

### Isolated-Term Correction Algorithms

Comparing a typo against every word in a large dictionary via edit distance (**naïve nearest neighbor**) is too slow. Heuristics (like matching the first letter) help, or specialized algorithms are used:

1. **Peter Norvig's Algorithm** (used in `pyspellchecker`):
* *Steps*: (1) If the word is in the dictionary, keep it. (2) Generate all strings at edit distance 1 (or 2) via deletions, insertions and replacements. (3) Keep only valid dictionary words. (4) Pick the candidate with the highest pre-calculated frequency;
* *Example (`loe`)*: Valid distance-1 candidates are `low` (freq 5000), `love` (4000), `lose` (3500), `lot` (1500) $\rightarrow$ selects **`low`**;
* *Trade-off*: Simple and effective for English, but slow for complex/long-distance errors.

2. **SymSpell Algorithm**:
* *Precomputation*: For every dictionary word, generate and index all strings formed by deleting up to $N$ characters (typically $N=1$ or $2$);
* *Query time*: Generate only deletions of the misspelled input word and look them up in the precomputed index. Sort matches by edit distance and frequency;
* *Advantage*: Extremely fast because it avoids generating insertions and substitutions at runtime.

3. **k-gram Overlap**:
* *Heuristic*: Words sharing many k-grams are likely similar;
* *Example (query `bord` $\rightarrow$ 2-grams `bo`, `or`, `rd`)*: Look up postings lists; `border` shares all 3 bigrams, while `aboard` and `boardroom` share 2. Rank candidates by overlap count (then refine with edit distance).

### Phonetic Correction (Phonetic Hashing)

Handles names and words that sound alike but are spelled differently across cultures or due to misspellings (e.g., `Tchaikovsky` vs. `Chaicowski`, `Herman` vs. `Hermann`). **Phonetic hashing** maps similar-sounding terms to the same code.

* **Soundex Algorithm** (produces a 4-character code: 1 letter + 3 digits):
1. Keep the **first letter** of the word.
2. Replace remaining letters with digits:
* `A, E, I, O, U, H, W, Y` $\rightarrow$ `0`
* `B, F, P, V` $\rightarrow$ `1`
* `C, G, J, K, Q, S, X, Z` $\rightarrow$ `2`
* `D, T` $\rightarrow$ `3`
* `L` $\rightarrow$ `4`
* `M, N` $\rightarrow$ `5`
* `R` $\rightarrow$ `6`

3. Collapse consecutive identical digits into a single digit.
4. Remove all `0`s, pad with trailing `0`s if needed and return the first 4 characters.
* *Example*: `Robert` and `Ruppert` both hash to **`R163`**.
* **Other Phonetic Algorithms**: Refined Soundex, **NYSIIS** (1970, American names), **Daitch-Mokotoff Soundex** (1985, Eastern European surnames), **Metaphone** (1990) and **Double Metaphone** (2000).

### Context-Sensitive Spelling Correction

Fixes valid dictionary words that are wrong in context (e.g., `"I flew form Heathrow"` $\rightarrow$ `"I flew from Heathrow"`, or `"catched in the rye"` $\rightarrow$ `"catcher in the rye"`).

* **Challenge**: Testing every combination of candidate corrections for every word in a query is combinatorially expensive;
* **Heuristics to trim the search space**:
* **Bi-words (word pairs)**: Break the phrase into pairs of adjacent words and score them using frequencies from the document collection or query logs (e.g., `flew from` is far more frequent than `fled form`);
* **Prefix pruning**: Process the query left-to-right, retaining only the top-$K$ (e.g., top 10) most frequent substitute prefixes at each step. *(Note: Greedy pruning drastically reduces search space, though it does not strictly guarantee finding the globally best full phrase).*

---

## 6.5 Broader Applications

### Applications of Edit Distance

* **Search & Text Processing**: Query correction, spell checkers, OCR post-processing, automated proofreading;
* **Data Deduplication**: Matching database records or short entity identifiers (codes, product names) that contain entry typos;
* **Malicious Domain Detection (Typosquatting)**: Detecting fake domains that mimic popular sites (e.g., `gooogle.com`, `goggle.com`);
* **Computational Biology**: **Optimal String Alignment** to align DNA/nucleotide sequences by finding the minimum edits between them;
* **Named Entity Identification & Text Reformulation**: Matching entity variants (`IBM` vs. `IBM Inc.`) or measuring similarity between paraphrased sentences (word-level edit distance);
* **Graph Edit Distance (GED)**: Minimum-cost sequence of node/edge insertions, deletions and relabelings to transform one graph into another;
* *Approximations*: Serialize graphs into strings via DFS/BFS and apply Levenshtein distance, or use **Graph Neural Networks (GNNs)** to learn context-aware edit costs.

### Applications of Tries (Prefix Trees)

* **Autocomplete**: Predicting search queries or command-prompt entries as the user types;
* **Fast Search**: Prefix-based lookups such as phone books;
* **Sorting**: Traversing a trie in **pre-order** outputs all stored strings in alphabetical order;
* **Internet Routing**: Storing IP address prefixes inside network routers for fast prefix-based packet lookup.

---
