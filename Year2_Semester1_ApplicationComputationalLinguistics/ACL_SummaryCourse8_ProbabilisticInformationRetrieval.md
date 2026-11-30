# ACL Course 8: Probabilistic Information Retrieval

---

## 8.1 Foundations of Probabilistic IR

**Information Retrieval (IR)** is the process of finding documents that match a user's search query. Because a system cannot read the user's mind, it operates under uncertainty: it must guess what the user needs and whether a given document is useful.

### Binary Relevance Model
The **Binary Relevance Model** treats relevance as a simple yes-or-no variable $R$:
* $R = 1$: Document $d$ is **relevant** to query $q$;
* $R = 0$: Document $d$ is **non-relevant** to query $q$.

The system estimates the probability of relevance, $P(R = 1 \mid d, q)$:
* **Ranking task:** Sort documents from highest to lowest $P(R = 1 \mid d, q)$;
* **Set retrieval (no ranking):** Return document $d$ if it is more likely to be relevant than non-relevant:
  $$P(R = 1 \mid d, q) > P(R = 0 \mid d, q)$$

### Probability Ranking Principle (PRP)
Proposed by Cooper and Robertson, the **Probability Ranking Principle (PRP)** states that ranking documents in decreasing order of their estimated probability of relevance gives the best possible retrieval effectiveness based on the available data.

### PRP with Retrieval Costs
In some domains, mistakes have different penalties. **PRP with retrieval costs** ranks documents in **ascending order of expected cost**:

$$\text{cost}(d, q) = C_1 \cdot P(R = 1 \mid d, q) + C_0 \cdot P(R = 0 \mid d, q)$$

* $C_1$: Cost associated with missing a relevant document;
* $C_0$: Cost associated with retrieving a non-relevant document;
* **Special case:** If $C_1 < C_0$, minimizing cost is mathematically identical to choosing the document with the highest probability of relevance: $\arg\max_d P(R = 1 \mid d, q)$.

| Domain | Main Priority | Cost Relationship |
| :--- | :--- | :--- |
| **Medical IR** | Avoid missing relevant documents (high risk to patient) | $C_1 > C_0$ |
| **Legal / Compliance Search** | Avoid retrieving non-relevant documents (high review cost) | $C_0 > C_1$ |

#### Worked Example: Ranking With vs. Without Costs
Given two documents with $P(R = 1 \mid D_1, q) = 0.7$ and $P(R = 1 \mid D_2, q) = 0.4$ and costs $C_0 = 1$, $C_1 = 5$:
* **No-cost ranking (descending $P(R=1)$):** $D_1, D_2$
* **Cost-based calculation:**
  * $\text{cost}(D_1, q) = 5(0.7) + 1(0.3) = 3.8$
  * $\text{cost}(D_2, q) = 5(0.4) + 1(0.6) = 2.6$
* **PRP with cost ranking (ascending cost):** $D_2, D_1$

*(Note: The rest of the course drops retrieval costs and uses standard PRP.)*

---

## 8.2 Core Probability Refresher

To build probabilistic IR models, four basic probability tools are used:

* **Event & Probability Space:** An event is an outcome (such as a document being relevant) and the probability space is the set of all possible outcomes with their probabilities;
* **Conditional Probability:** The probability of event $A$ happening given that event $B$ already happened. Linked to joint probability by:
  $$P(A, B) = P(A \mid B) P(B)$$
* **Odds of an Event:** The ratio of the probability that an event happens to the probability that it does not happen:
  $$O(A) = \frac{P(A)}{P(\bar{A})} = \frac{P(A)}{1 - P(A)}$$
* **Maximum Likelihood Estimation (MLE):** A method that estimates unknown probabilities directly from observed counts in a training dataset (e.g., counting how often terms appear in known relevant documents $D = \{d_1, \dots, d_n\}$ for queries $Q = \{q_1, \dots, q_m\}$).

---

## 8.3 Binary Independence Model (BIM)

The **Binary Independence Model (BIM)** is a classic probabilistic model that ranks documents using the odds of relevance, $O(R \mid \vec{x}, \vec{q})$, where $\vec{x}$ is the document vector and $\vec{q}$ is the query vector.

### Four Core Assumptions
1. **Binary term weights:** Each term $t$ is represented as either present ($x_t = 1$) or absent ($x_t = 0$). Term frequency is ignored;
2. **Pairwise term independence:** The presence of one term does not affect the probability of another term appearing;
3. **Non-query terms:** Terms that do not appear in query $q$ have the same probability of occurring in relevant and non-relevant documents ($p_t = u_t$), so they cancel out;
4. **Document independence:** Whether one document is relevant does not depend on the relevance of any other document.

### Key Term Probabilities
* $p_t = P(x_t = 1 \mid R = 1, \vec{q})$: Probability that term $t$ appears in a **relevant** document.
* $u_t = P(x_t = 1 \mid R = 0, \vec{q})$: Probability that term $t$ appears in a **non-relevant** document.

### Retrieval Status Value (RSV)
The **Retrieval Status Value (RSV)** is the final numeric score used to rank a document. Derived from the log-odds of relevance, BIM sums weights over all query terms present in the document ($x_t = 1$):

$$\text{RSV}_d = \sum_{t : x_t = 1} \log \left( \frac{p_t}{u_t} \times \frac{1 - u_t}{1 - p_t} \right)$$

### Avoiding Zeros (0.5 Smoothing)
If a term never appears in relevant (or non-relevant) documents, $p_t$ or $u_t$ becomes $0$, causing division by zero or $\log(0)$. **Smoothing** fixes this by adding **$0.5$** to each count in the numerator (and $1$ to the denominator, since there are two outcomes: present or absent):

$$p_t = \frac{s + 0.5}{S + 1}, \qquad u_t = \frac{(df_t - s) + 0.5}{(N - S) + 1}$$

* $N$: Total number of documents in the collection;
* $S$: Number of relevant documents;
* $df_t$: **Document frequency** — total number of documents containing term $t$;
* $s$: Number of relevant documents containing term $t$.

### Worked Example: Computing $\text{RSV}_{D_6}$ with $0.5$ Smoothing
* **Vocabulary & Query ($Q$):** `a, b, c, d, e, f, g, h` (all vocabulary terms)
* **Relevant training docs ($S = 2$):** `D1: abcbd`, `D2: abefb`
* **Non-relevant training docs ($N - S = 3$):** `D3: bgcd`, `D4: bdc`, `D5: abeg`
* **New document to score:** `D6: bgh` (only terms `b`, `g`, `h` have $x_t = 1$)

| Term ($t$) | $s$ (in Rel) | $df_t - s$ (in Non-Rel) | $p_t = \frac{s+0.5}{3}$ | $u_t = \frac{(df_t-s)+0.5}{4}$ | Odds Ratio $\frac{p_t(1-u_t)}{u_t(1-p_t)}$ |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`b`** | 2 | 3 | $\frac{2.5}{3} = \frac{5}{6}$ | $\frac{3.5}{4} = \frac{7}{8}$ | $\frac{5/6 \cdot 1/8}{7/8 \cdot 1/6} = \frac{5}{7}$ |
| **`g`** | 0 | 2 | $\frac{0.5}{3} = \frac{1}{6}$ | $\frac{2.5}{4} = \frac{5}{8}$ | $\frac{1/6 \cdot 3/8}{5/8 \cdot 5/6} = \frac{3}{25}$ |
| **`h`** | 0 | 0 | $\frac{0.5}{3} = \frac{1}{6}$ | $\frac{0.5}{4} = \frac{1}{8}$ | $\frac{1/6 \cdot 7/8}{1/8 \cdot 5/6} = \frac{7}{5}$ |

$$\text{RSV}_{D_6} = \log\left(\frac{5}{7}\right) + \log\left(\frac{3}{25}\right) + \log\left(\frac{7}{5}\right) = \log\left(\frac{3}{25}\right) \approx -0.921 \text{ (base 10)}$$

*(Notice that $\frac{5}{7}$ and $\frac{7}{5}$ cancel each other out when summed in log space.)*

---

## 8.4 Probability Estimates in Practice

In real search engines, we do not know which documents are relevant or non-relevant beforehand. We must approximate $p_t$ and $u_t$ using collection statistics.

### Approximating $u_t$ (Non-Relevant Documents)
* Determining the exact set of non-relevant documents is hard;
* **Key Assumption:** Relevant documents make up only a **very small percentage** of the entire collection ($S \ll N$);
* Therefore, we approximate non-relevant documents using the whole collection:
  $$u_t \approx \frac{df_t}{N}$$
* This approximation directly links $u_t$ to **Inverse Document Frequency ($\text{idf}_t$)**, a measure of how rare a term is across the collection ($u_t \rightarrow \text{idf}_t$).

### Approximating $p_t$ (Relevant Documents)
Two standard empirical approximations are used when no relevance data exists:
1. **Croft & Harper (1979):** Set $p_t = 0.5$ as a constant. This gave satisfactory results for titles and abstracts and simplifies the BIM term weight directly to $\text{idf}_t$;
2. **Greiff (1998):** Experiments showed that $p_t$ **rises with $df_t$** (terms that are more common overall are also more likely to appear in relevant documents):
   $$p_t \approx \frac{1}{3} + \frac{2}{3} \cdot \frac{df_t}{N}$$

### Summary of Estimations and Approximations

| Estimate Type | Relevant Probability ($p_t$) | Non-Relevant Probability ($u_t$) | Basis / Intuition |
| :--- | :---: | :---: | :--- |
| **Exact MLE** | $p_t = \frac{s}{S}$ | $u_t = \frac{df_t - s}{N - S}$ | Requires known relevance judgments |
| **Croft & Harper (1979)** | $p_t = 0.5$ | $u_t \approx \frac{df_t}{N}$ ($\rightarrow \text{idf}_t$) | Relevant docs are a tiny fraction of $N$; simple constant $p_t$ |
| **Greiff (1998)** | $p_t \approx \frac{1}{3} + \frac{2}{3} \cdot \frac{df_t}{N}$ | $u_t \approx \frac{df_t}{N}$ | Empirically, $p_t$ increases as $df_t$ increases |

### Iterative Estimation & Relevance Feedback
Instead of relying only on initial guesses, systems can improve $p_t$ and $u_t$ over multiple rounds using **Relevance Feedback** (asking the user which returned documents are relevant).

```mermaid
flowchart TD
    A[1. Guess initial estimates for p_t and u_t] --> B[2. Rank & retrieve best-guess relevant documents]
    B --> C{3. User satisfied?}
    C -- Yes --> F[Stop]
    C -- No --> D[User marks relevant documents]
    D --> E[4. Re-estimate p_t and u_t from feedback]
    E --> B
```

### Pseudo-Relevance Feedback

**Pseudo-relevance feedback** (also called blind feedback) removes the user from Step 3. The system automatically assumes the **top-ranked documents** from the initial search are relevant, re-estimates $p_t$ and $u_t$ from them and reruns the ranking.

---

## 8.5 Quick Revision Formula Sheet

| Concept | Formula |
| --- | --- |
| **Set Retrieval Rule** | $P(R = 1 \mid d, q) > P(R = 0 \mid d, q)$ |
| **PRP Expected Cost** | $\text{cost}(d, q) = C_1 \cdot P(R = 1 \mid d, q) + C_0 \cdot P(R = 0 \mid d, q)$ |
| **Odds of Event $A$** | $O(A) = \frac{P(A)}{1 - P(A)}$ |
| **BIM Retrieval Status Value** | $\text{RSV}_d = \sum_{t : x_t = 1} \log \left( \frac{p_t}{u_t} \times \frac{1 - u_t}{1 - p_t} \right)$ |
| **Smoothed BIM Estimates ($0.5$)** | $p_t = \frac{s + 0.5}{S + 1}, \quad u_t = \frac{(df_t - s) + 0.5}{(N - S) + 1}$ |
| **Practical $u_t$ Estimate** | $u_t \approx \frac{df_t}{N}$ |
| **Greiff (1998) $p_t$ Estimate** | $p_t \approx \frac{1}{3} + \frac{2}{3} \cdot \frac{df_t}{N}$ |

---
