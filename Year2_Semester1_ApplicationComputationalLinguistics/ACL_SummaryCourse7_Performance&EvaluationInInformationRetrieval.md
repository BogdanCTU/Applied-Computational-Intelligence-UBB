# ACL Course 7: Performance & Evaluation in Information Retrieval

---

## 7.1 Core Concepts: AI Classification vs. Information Retrieval

In general Artificial Intelligence (AI), a **confusion matrix** (a table comparing predicted labels against actual labels) measures how well a classifier separates fixed categories (e.g., Cat, Dog, Mop).
In **Information Retrieval (IR)**—the task of finding relevant documents from a large collection—evaluation focuses on two core sets: documents that are **relevant** to the user and documents that are **retrieved** by the system.

### Unranked Retrieval Metrics

| Metric | Definition | Formula |
| :--- | :--- | :--- |
| **Precision ($P$)** | Fraction of retrieved documents that are relevant. | $P = \frac{TP}{TP + FP}$ |
| **Recall ($R$)** | Fraction of all relevant documents in the collection that are retrieved. | $R = \frac{TP}{TP + FN}$ |
| **Accuracy** | Fraction of all documents (relevant and non-relevant) classified correctly. | $\text{Acc} = \frac{TP + TN}{TP + TN + FP + FN}$ |

* **True Positive ($TP$):** Relevant document retrieved;
* **False Positive ($FP$):** Non-relevant document retrieved;
* **False Negative ($FN$):** Relevant document missed;
* **True Negative ($TN$):** Non-relevant document correctly ignored.

**Minimal Example:** A collection has 30 relevant documents. A system returns 10 relevant and 20 non-relevant documents.
* $P = \frac{10}{10 + 20} = \frac{10}{30} \approx 0.333$
* $R = \frac{10}{30} \approx 0.333$

### Key Exam Insights
* **Why Accuracy Fails in IR:** Most documents in a collection are non-relevant (very high $TN$). A trivial system that returns *nothing* still gets near-100% accuracy, making accuracy misleading;
* **Trivial Recall = 1:** Any IR system can achieve $R = 1.0$ simply by returning *every* document in the collection, though Precision will drop close to 0.

### The F-Measure (Harmonic Mean)

The **F-measure** combines Precision and Recall into a single score using a **weighted harmonic mean** (an average that gives much more weight to the smaller value).

$$F_\alpha = \frac{1}{\frac{\alpha}{P} + \frac{1-\alpha}{R}} \qquad \Longleftrightarrow \qquad F_\beta = \frac{(1+\beta^2)PR}{\beta^2 P + R}$$

* The two formulas are **equivalent** when $\beta^2 = \frac{1-\alpha}{\alpha}$;
* Setting $\alpha = 0.5$ ($\beta = 1$) gives the balanced **$F_1$ score**:
  $$F_1 = \frac{2PR}{P + R}$$
* **Why Harmonic Mean instead of Arithmetic Mean?** If a system returns all documents ($R = 1.0$, $P \approx 0$), the arithmetic mean is $\approx 0.50$ (misleadingly high). The harmonic mean stays close to the lower score.
  * *Example:* Retrieving 1 relevant document out of 10,000 ($P = 0.0001$) with $R = 0.70$ gives $F_1 \approx 0.0002$.

---

## 7.2 Benchmarking & Relevance Assessment

A **benchmark** is a standard point of reference used to compare and evaluate systems. Performance scores are **only valid within the same environment** (same document collection, queries, and relevance judgments).

```mermaid
flowchart LR
    A[Standard Document Collection] --> C((Algorithm Under Test))
    B[Standard Queries] --> C
    C -->|Retrieved Result| D((Evaluation))
    E[Standard Result / Ground Truth] --> D
    D --> F[Precision & Recall]
```

### Inter-Judge Agreement: Cohen's Kappa ($\kappa$)

Because **relevance** (whether a document satisfies a user's need) is subjective, human judges label test collections. **Cohen's Kappa** measures agreement between two judges while correcting for agreement that happens purely by chance:

$$\kappa = \frac{P(A) - P(E)}{1 - P(E)}$$

* **$P(A)$:** Observed proportion of items where both judges agree;
* **$P(E)$:** Expected proportion of agreement by random chance (based on each judge's individual Yes/No rates).

| $\kappa$ Value | General Agreement Level | IR Rule of Thumb (Manning) |
| --- | --- | --- |
| $0.00 - 0.20$ | None | Dubious ($< 0.67$) |
| $0.21 - 0.39$ | Minimal | Dubious ($< 0.67$) |
| $0.40 - 0.59$ | Weak | Dubious ($< 0.67$) |
| $0.60 - 0.79$ | Moderate | Fair ($0.67 - 0.80$) |
| $0.80 - 0.90$ | Strong | Good ($> 0.80$) |
| $> 0.90$ | Almost Perfect | Good ($> 0.80$) |

**Minimal Example:** Two judges evaluate 400 documents: both say Yes on 300, both say No on 70, Judge 1 says Yes / Judge 2 says No on 20, and Judge 1 says No / Judge 2 says Yes on 10.

* $P(A) = \frac{300 + 70}{400} = 0.925$
* $P(\text{Yes}_1) = \frac{320}{400} = 0.80$, $P(\text{Yes}_2) = \frac{310}{400} = 0.775$; $P(\text{No}_1) = 0.20$, $P(\text{No}_2) = 0.225$
* $P(E) = (0.80 \times 0.775) + (0.20 \times 0.225) = 0.665$
* $\kappa = \frac{0.925 - 0.665}{1 - 0.665} \approx 0.776$ (Fair / Moderate agreement)

---

## 7.3 Standard Test Collections & Web IR

| Collection | Era / Scale | Key Characteristics |
| --- | --- | --- |
| **Cranfield** | ~1950s; 1,398 abstracts, 225 queries | Aerodynamics articles; foundational but too small today. |
| **CACM** | 1958–1979; ~3,204 abstracts, ~64 queries | *Communications of the ACM* articles; uses XML queries (`cacm.query.xml`) and relevance files (`cacm.rel`). |
| **TREC** | Since 1992 (NIST); 1.89M docs (TREC 8) up to 25M+ web pages | Large-scale IR benchmark. Includes classic Ad-hoc tracks and modern tracks: Deep Learning (DL), Neural Cross-Language IR (NeuCLIR), and Health Misinformation. |

### Information Need vs. Query

In TREC, relevance is assessed relative to an **information need** (what the user actually wants to know), *not* the raw query string.

* *Example:* The query `"Python"` is ambiguous (snake vs. programming language). An information need is explicit (e.g., *"Is red wine more effective than white wine at reducing heart attack risk?"*);
* Translating an information need into a formal query (Boolean, Vector Space, etc.) is the IR system's responsibility. Poor query generation yields poor Precision/Recall even if the ranking algorithm is strong.

### Web Information Retrieval

* The Web is massive and constantly changing, making true **Recall** impossible to calculate;
* Typical web users browse only the top few results; therefore, **top-rank precision** matters far more than full recall.

---

## 7.4 Ranked Retrieval Evaluation Metrics

Modern IR systems return **ranked lists** rather than unordered sets. Evaluation metrics must reward placing relevant documents near the top.

### Precision-Recall Curves & Interpolation

* **Precision-Recall (P-R) Curve:** Plots Precision vs. Recall as you move down the ranked list. It has a **saw-tooth shape** (Precision drops on non-relevant items and jumps up on relevant items);
* **Interpolated Precision:** Smooths the saw-tooth curve into a monotonically non-increasing curve by taking the highest precision achieved at or after recall level $r$:

$$p_{\text{interp}}(r) = \max_{r' \ge r} p(r')$$

* At $r = 0$, $p_{\text{interp}}(0)$ equals the maximum precision achieved anywhere in the ranking (any value in $[0, 1]$);
* **11-Point Interpolated Average Precision:** Computes interpolated precision at 11 fixed recall levels ($0.0, 0.1, \dots, 1.0$) and averages across queries. Used to compare two systems visually (e.g., with vs. without stemming).

### Single-Value Binary Ranking Metrics

| Metric | Definition | Key Properties |
| --- | --- | --- |
| **Precision at $k$ ($P@k$)** | Precision calculated using only the top $k$ retrieved documents. | Simple and suited for web search; ignores ranking order within the top $k$. |
| **R-Precision** | Precision at rank $R$, where $R$ is the total number of relevant documents for the query. | At rank $R$, $P@R = \text{Recall}@R$, making it an automatic break-even point. |
| **Break-Even Point (BEP)** | The point on the P-R curve where $P = R$. | At BEP, $F_1 = P = R$. |
| **Average Precision (AveP)** | Average of the precision values computed at each rank where a relevant document appears. | Rewards placing all relevant documents high in the list. |
| **Mean Average Precision (MAP)** | Arithmetic mean of AveP across all queries in a test set. | Standard summary metric for ranked binary retrieval. |

**Minimal MAP Example:**

* **Query 1** (5 relevant docs) retrieved at ranks 1, 3, 6, 9, 10 with precisions $1.0, 0.67, 0.50, 0.44, 0.50$:

$$\text{AveP}_1 = \frac{1.0 + 0.67 + 0.50 + 0.44 + 0.50}{5} = 0.622$$

* **Query 2** (3 relevant docs) retrieved at ranks 2, 5, 7 with precisions $0.50, 0.40, 0.43$:

$$\text{AveP}_2 = \frac{0.50 + 0.40 + 0.43}{3} = 0.443$$

* $\text{MAP} = \frac{0.622 + 0.443}{2} \approx 0.533$

### Reciprocal Rank (RR) & Mean Reciprocal Rank (MRR)

Used when there is **only one relevant document** per query, or when the user only cares about finding the **first** relevant link (e.g., navigational web search).

$$RR = \frac{1}{\text{rank}} \qquad \qquad MRR = \frac{1}{|Q|} \sum_{i=1}^{|Q|} \frac{1}{\text{rank}_i}$$

* **Minimal Example:** First relevant results appear at ranks 3, 1, and 5 across 3 queries:

$$MRR = \frac{\frac{1}{3} + \frac{1}{1} + \frac{1}{5}}{3} \approx 0.5111$$

* **Key Equivalence:** When there is exactly **one** relevant document per query, **MRR and MAP are identical**.

### Graded Relevance: CG, DCG, and nDCG

When relevance is **graded** (e.g., scores from $0$ = irrelevant to $3$ = highly relevant) instead of binary:

1. **Cumulative Gain (CG):** Sum of relevance scores up to rank $p$ (ignores document order).

$$CG_p = \sum_{i=1}^{p} rel_i$$

2. **Discounted Cumulative Gain (DCG):** Penalizes relevant documents that appear lower in the list using a logarithmic discount.
* *Standard form:*

$$DCG_p = rel_1 + \sum_{i=2}^{p} \frac{rel_i}{\log_2(i)}$$

* *Exponential form (emphasizes highly relevant items):*

$$DCG_p = \sum_{i=1}^{p} \frac{2^{rel_i} - 1}{\log_2(i + 1)}$$

3. **Normalized DCG (nDCG):** Divides $DCG_p$ by the **Ideal DCG ($IDCG_p$)**—the DCG obtained by sorting the documents in perfect descending order of relevance—so scores lie in $[0, 1]$ and can be averaged across queries:

$$nDCG_p = \frac{DCG_p}{IDCG_p} \qquad \qquad NDCG(Q, k) = \frac{1}{|Q|} \sum_{j=1}^{|Q|} Z_{kj} \sum_{m=1}^{k} \frac{2^{R(j,m)} - 1}{\log_2(1 + m)}$$

where $Z_{kj} = \frac{1}{IDCG_{kj}}$ is the normalization factor for query $j$ at cutoff $k$.

**Minimal Example ($p = 6$):** Ranked documents have relevance scores `[3, 2, 3, 0, 1, 2]`.

* $CG_6 = 3 + 2 + 3 + 0 + 1 + 2 = 11$
* $DCG_6$ (standard) $= 3 + \frac{2}{\log_2 2} + \frac{3}{\log_2 3} + \frac{0}{\log_2 4} + \frac{1}{\log_2 5} + \frac{2}{\log_2 6} \approx 3 + 2 + 1.90 + 0 + 0.43 + 0.78 = 8.11$
* Ideal order `[3, 3, 2, 2, 1, 0]` gives $IDCG_6 \approx 3 + 3 + 1.27 + 1 + 0.43 + 0 = 8.70$
* $nDCG_6 = \frac{8.11}{8.70} \approx 0.93$

---

## 7.5 Beyond Relevance: User-Centered Factors

Standard relevance ignores whether a user already knows the retrieved information or whether results are redundant.

* **Marginal Relevance:** Whether a lower-ranked document adds *new* information beyond what was already presented in higher-ranked documents.
* **Novelty Ratio:** Proportion of *retrieved relevant* documents that are **new** (previously unknown) to the user:

$$\text{Novelty Ratio} = \frac{|\text{Retrieved Relevant} \cap \text{Unknown}|}{|\text{Retrieved Relevant}|}$$

* **Coverage Ratio:** Proportion of *known relevant* documents that the system successfully retrieved:

$$\text{Coverage Ratio} = \frac{|\text{Retrieved Relevant} \cap \text{Known Relevant}|}{|\text{Known Relevant}|}$$

**Minimal Example:** Relevant docs = $\{d_3, d_{12}, d_{15}, d_{21}, d_{22}, d_{30}\}$. System retrieves 4 of them: $\{d_3, d_{12}, d_{21}, d_{30}\}$.

* User knows $\{d_{12}, d_{15}, d_{21}\}$ (3 docs). Retrieved & Known = $\{d_{12}, d_{21}\}$ (2); Retrieved & New = $\{d_3, d_{30}\}$ (2).
* $\text{Novelty Ratio} = \frac{2}{4} = 0.50$, $\text{Coverage Ratio} = \frac{2}{3} \approx 0.67$.
* **Other Practical IR Factors:** Response time, User Interface (UI) and user effort, and result presentation (e.g., **static snippets** like document prefixes vs. **dynamic snippets** generated around the query terms).

---

## 7.6 Evaluation in Tree-Like (Hierarchical) Structures

Many tasks organize labels in an **IS-A hierarchy** (a tree where child nodes are more specific types of their parent nodes), such as:

* **Word Sense Disambiguation (WSD):** Automatically determining the intended meaning (sense) of a word in context (e.g., `"bank"` in WordNet: Financial Institution vs. River Bank vs. Blood Bank). *Note: WordNet places senses independently; a single root node is usually a synthetic construct added by researchers.*
* **Hierarchical Retrieval & Classification:** E.g., product catalogs (`Electronics -> Laptops -> Gaming Laptops`).
* **Benchmarks:** **Senseval** (started 1998 for WSD) evolved into **SemEval** (2007) covering broader semantic NLP tasks.

```mermaid
graph TD
    Root((Root)) --> N1((1))
    Root --> N2((2))
    Root --> N3((3))
    Root --> N4((4))
    N3 --> N31((3.1))
    N3 --> N32((3.2))
    N31 --> N31a((3.1.a))
    N31 --> N31b((3.1.b))
    N4 --> N41((4.1))
    N4 --> N42((4.2))
    N4 --> N43((4.3))
```

### Basic Tree Similarity Scoring

Given a true (gold) node $t$ and a predicted node $p$:

* **Exact Match:** $S(p, t) = 1$ if $p = t$, else $0$. (Too strict; gives zero credit for close answers.)
* **Path-Based Similarity:** Uses the shortest edge distance $\text{path}(p, t)$ between nodes:

$$S(p, t) = \frac{1}{1 + \text{path}(p, t)}$$

### Probabilistic IS-A Tree Evaluation (Melamed & Resnik, 2000)

Evaluates tagging decisions using probability rules over the tree:

1. **Upward probability is 1:** Every specific sense *is a* type of its ancestor. E.g., $P(3 \mid 3.1) = 1$;
2. **Uniform downward probability:** Moving from a parent to its children splits probability equally among branches.
   * $P(3.1 \mid 3) = 0.5$ (2 children under `3`)
   * $P(3.1.a \mid 3.1) = 0.5$ (2 children under `3.1`)
   * $P(3.1.a \mid 3) = 0.5 \times 0.5 = 0.25$
   * $P(4.2 \mid 4) = \frac{1}{3}$ (3 children under `4`)
3. **Disjoint branches have probability 0:** E.g., $P(3.1 \mid 3.2) = 0$.
4. **Multiple Guesses / Multiple Gold Tags:**
   * If a system outputs multiple unweighted tags (e.g., $\{3, 4\}$), uniform probability is assigned over them;
   * Because multi-sense gold annotations may be disjunctive (OR) or conjunctive (AND), scoring uses the interpretation yielding the maximum probability, averaged over the system's guessed tags;
   * *Example:* Gold = `{3.1.a, 4.2}`, Guess = `{4}` $\implies \text{Score} = P(4.2 \mid 4) = \frac{1}{3}$.

### SENSEVAL-3 Scoring Schemes

| Scheme | Rule | Example: Gold = `{3, 4}`, Guess = `{3.1, 4.2}` |
| --- | --- | --- |
| **Fine-grained** | Exact match only. | **0** (no exact match) |
| **Coarse-grained** | Any ancestor-descendant match gets full credit ($1$). | **1** (`3.1` is under `3`; `4.2` is under `4`) |
| **Mixed-grained** | Gives **partial credit** (via Melamed & Resnik) when guessing a *coarser* ancestor than gold; full credit when guessing a *finer* descendant of gold. | **1** ($P(3 \mid 3.1) = 1$ and $P(4 \mid 4.2) = 1$) |

### Set-Based Hierarchical Precision & Recall

Instead of probabilities, tree predictions can be evaluated by converting nodes into sets and applying standard Precision, Recall, or Jaccard similarity.

| Method | Set Definition | Formulas | Example: Gold = `3.1.a`, Pred = `3.1` |
| --- | --- | --- | --- |
| **Ancestor-Based** | $A(c) = \{c \text{ and all ancestors of } c\}$ | $HP = \frac{\|A(\text{pred}) \cap A(\text{gold})\|}{\|A(\text{pred}$ <br>

<br> $r> $HR = \frac{\|A(\text{pred}) \cap A(\text{gold})\|}{\|A(\text{g$ | $A(\text{gold}) = \{\text{Root}, 3, 3.1, 3.1.a\}$ <br>

<br> $A(\text{pred}) = \{\text{Root}, 3, 3.1\}$ <br>

<br> $HP = \frac{3}{3} = 1.0$, $HR = \frac{3}{4} = 0.75$ |
| **Leaf-Based** | $\text{Leaves}(c) = \{\text{all leaf nodes under } c\}$ | $HP = \frac{\|\text{Leaves}(\text{pred}) \cap \text{Leaves}(\text{gold})\|}{\|\text{Leaves}(\text{pred}$ <br>

<br> $r> $HR = \frac{\|\text{Leaves}(\text{pred}) \cap \text{Leaves}(\text{gold})\|}{\|\text{Leaves}(\text{g$ | $\text{Leaves}(\text{gold}) = \{3.1.a\}$ <br>

<br> $\text{Leaves}(\text{pred}) = \{3.1.a, 3.1.b\}$ <br>

<br> $HP = \frac{1}{2} = 0.50$, $HR = \frac{1}{1} = 1.0$ |

---
