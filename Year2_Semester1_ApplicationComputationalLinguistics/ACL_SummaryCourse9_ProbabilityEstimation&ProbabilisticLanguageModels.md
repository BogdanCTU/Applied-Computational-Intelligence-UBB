# ACL Course 9: Probability Estimation & Probabilistic Language Models

---

## 9.1 Probability Estimation & Smoothing

### 9.1.1 N-grams & The Sparse Data Problem

An **N-gram** is a contiguous sequence of $N$ words (e.g., unigram = 1 word, bigram = 2 words, trigram = 3 words). To compute the probability of a full word sequence, we apply the **Chain Rule** (multiplying each word's probability given all previous words):

$$P(w_1 w_2 \dots w_N) = \prod_{k=1}^{N} P(w_k \mid w_1^{k-1})$$

Because tracking arbitrarily long histories is impractical, an **N-gram model** limits context to the previous $N-1$ words. Using **Maximum Likelihood Estimation (MLE)**—which estimates probability strictly from observed counts in training data—we get:

$$P_{\text{MLE}}(w_n \mid w_{n-N+1}^{n-1}) = \frac{C(w_{n-N+1}^{n})}{C(w_{n-N+1}^{n-1})}$$

* **Sparse Data Problem:** Even large training corpora miss many valid word combinations;
* **Zero-Probability Catastrophe:** MLE assigns $P = 0$ to any unseen term or N-gram. In multiplicative models (such as Naive Bayes or retrieval models), a single missing query word forces the entire score to $0$;
* **Smoothing:** A technique that takes a small amount of probability mass from seen events and redistributes it to unseen events so that only truly impossible events have zero probability.

| Term | MLE $P(w \mid D)$ | Smoothed $P(w \mid D)$ |
| :--- | :---: | :---: |
| `world` (seen) | $0.0300$ | $0.0295$ |
| `war` (seen) | $0.0500$ | $0.0495$ |
| `one` (unseen) | $0.0000$ | $0.0010$ |

---

### 9.1.2 Additive Smoothing (Laplace / Add-$k$)

**Additive smoothing** adds a small constant $k$ to every possible event's count before normalizing. When $k = 1$, it is called **Laplace (Add-1) smoothing**.

$$P(w_n \mid w_{n-N+1}^{n-1}) = \frac{k + C(w_{n-N+1}^{n})}{k|V| + \sum_{w_n} C(w_{n-N+1}^{n})}$$

Where $|V|$ is the **vocabulary size** (total number of unique words/symbols).

* **Add-1 Examples:**
  * Letters ($|V| = 26$): $P(l) = \frac{C(l) + 1}{\sum_x C(x) + 26}$
  * Words: $P(w) = \frac{C(w) + 1}{\sum_x C(x) + |V|}$
  * Bigrams: $P(w_i \mid w_{i-1}) = \frac{C(w_{i-1}, w_i) + 1}{\sum_x C(w_{i-1}, x) + |V|}$
  * Class-conditional (for class $c$): $P(w_i \mid c) = \frac{\text{count}(w_i, c) + 1}{\sum_{w \in V} \text{count}(w, c) + |V|}$

**Limitations:**
* **Over-smoothing:** When $|V|$ is large (e.g., $20{,}000$), too much probability mass is shifted to unseen events, making novel events unrealistically likely compared to seen ones;
* **Uniform unseen probabilities:** It ignores word distributions and gives every unseen N-gram the exact same probability. For example, even if neither trigram appears in training data, *"the white house"* should be more probable than *"the white effortless"* because *"white house"* is more common.

---

### 9.1.3 Good-Turing Smoothing

**Good-Turing smoothing** estimates the probability of unseen and rare events using the **frequency of frequencies**—how many distinct items appear $r$ times.

Let $N$ be the total number of observed tokens and $N_r$ be the number of distinct event types that occur exactly $r$ times.

* **Total probability of unseen events:** $P(\text{unseen}) = \frac{N_1}{N}$
* **Adjusted count ($r^*$):** $r^* = \frac{(r + 1) N_{r+1}}{N_r}$
* **Smoothed probability for count $r$:** $P_r = \frac{r^*}{N}$

> **Example (Fishing):** You catch 10 Carp, 3 Cod, 2 Tuna, 1 Trout, 1 Salmon and 1 Eel.
> Total catches $N = 18$. Species caught once: $N_1 = 3$ (Trout, Salmon, Eel).
> Probability that the next fish is a brand-new species: $P(\text{unseen}) = \frac{3}{18} \approx 0.167$.

* **Practical Usage:** Usually applied up to a count threshold $t$ (use Good-Turing for $r < t$, MLE for $r \ge t$, then normalize). In practice, Good-Turing is combined with **Backoff** and **Interpolation**.

---

### 9.1.4 Smoothing with Background Information

When a larger reference corpus (background model) is available, we can blend document-level estimates with collection-level estimates.

#### Jelinek-Mercer Smoothing
Combines a **foreground** estimate $P_{fg}$ (e.g., a document $M_d$) and a **background** estimate $P_{bg}$ (e.g., a collection $M_C$ or uniform distribution) using a fixed mixing weight $\lambda \in (0, 1)$:

$$P(e) = \lambda P_{fg}(e) + (1 - \lambda) P_{bg}(e)$$

* **Uniform background:** $P(w \mid d) = \lambda P(w \mid M_d) + (1 - \lambda)\frac{1}{|V|}$
* **Collection background:** $P(w \mid d) = \lambda P(w \mid M_d) + (1 - \lambda)P(w \mid M_C) = \lambda \frac{tf_{w,d}}{|d|} + (1 - \lambda)\frac{cf_w}{|C|}$
  *(where $tf_{w,d}$ is term frequency in document $d$, $|d|$ is document length, $cf_w$ is collection frequency and $|C|$ is total tokens in the collection).*

**Variants:**
* **Multiple Background Collections:** $P(w \mid \text{Background}) = \sum_k \alpha_k P(w \mid C_k)$, where $\sum_k \alpha_k = 1$ (e.g., medical search: 60% medical literature, 30% encyclopedia, 10% general web).
* **User-Specific Background:** $P(w \mid M_d) = \lambda P(w \mid d) + (1 - \lambda)P(w \mid C_{\text{user}})$, where $C_{\text{user}}$ is built from search history, emails/documents, or stated interests.

#### Dirichlet Smoothing
Adds $\mu$ pseudo-counts distributed according to the collection model $M_C$:

$$P(w \mid d) = \frac{tf_{w,d} + \mu \cdot P(w \mid M_C)}{|d| + \mu}$$

This is mathematically equivalent to Jelinek-Mercer with a length-dependent weight $\lambda = \frac{|d|}{|d| + \mu}$: longer documents rely more on their own counts, while shorter documents rely more on the collection.

#### Two-Stage Smoothing
Combines Dirichlet smoothing (Stage 1, handling unseen words via collection $M_C$) with Jelinek-Mercer smoothing (Stage 2, incorporating external/user context $M_U$):

$$P(t \mid d) = (1 - \lambda) \frac{tf_{t,d} + \mu P(t \mid M_C)}{|d| + \mu} + \lambda P(t \mid M_U)$$

---

### 9.1.5 Combining N-gram Orders: Interpolation, Backoff & Kneser-Ney

```mermaid
flowchart LR
    A["Higher-Order N-gram"] --> B{"How to use lower orders?"}
    B -->|"Always mix all orders"| C["Linear Interpolation"]
    B -->|"Only if count = 0"| D["Backoff (e.g., Katz)"]
    B -->|"Absolute discount + continuation prob"| E["Kneser-Ney / Modified KN"]
```

#### Linear Interpolation

Always blends higher-order and lower-order N-gram probabilities (even when the higher-order N-gram was seen). For a trigram:

$$P_{\text{interp}}(w_n \mid w_{n-2} w_{n-1}) = \lambda_1 P(w_n \mid w_{n-2} w_{n-1}) + \lambda_2 P(w_n \mid w_{n-1}) + \lambda_3 P(w_n)$$

* Constraints: $\sum_i \lambda_i = 1$, $\lambda_i \ge 0$ (typically $\lambda_1 \gg \lambda_2 \gg \lambda_3$).
* **Context-conditional variant:** Weights $\lambda_i(w_{n-2}^{n-1})$ vary depending on the preceding context.

#### Katz Backoff

Uses the highest-order N-gram if it was observed; otherwise, it "backs off" to a lower-order model scaled by a backoff weight $\alpha$ (often paired with Good-Turing discounting):

$$P_{BO}(w_n \mid w_{n-N+1}^{n-1}) = \begin{cases} P^*(w_n \mid w_{n-N+1}^{n-1}), & \text{if } C(w_{n-N+1}^n) > 0 \\ \alpha \, P_{BO}(w_n \mid w_{n-N+2}^{n-1}), & \text{otherwise} \end{cases}$$

* **Threshold Variant:** Uses MLE if count $\ge M$, a discounted probability $d \cdot P_{\text{MLE}}$ if $1 \le \text{count} < M$ and backs off using $\beta$ if count $= 0$.

#### Kneser-Ney (KN) Smoothing

Combines **absolute discounting** (subtracting a fixed constant $\delta$ from counts) with a **continuation probability** $P_{\text{cont}}(w_i)$—which measures how many *different* contexts $w_i$ appears in, rather than how often it appears overall.

For a bigram:

$$P_{KN}(w_i \mid w_{i-1}) = \frac{\max(c(w_{i-1}, w_i) - \delta, 0)}{\sum_x c(w_{i-1}, x)} + \lambda(w_{i-1}) \cdot P_{\text{cont}}(w_i)$$

* **Continuation Probability:** Fraction of distinct bigrams that end with $w_i$:

$$P_{\text{cont}}(w_i) = \frac{|\{w : c(w, w_i) > 0\}|}{|\{(x, y) : c(x, y) > 0\}|}$$


* **Normalizing Factor:** Ensures probabilities sum to $1$:

$$\lambda(w_{i-1}) = \frac{\delta}{\sum_{w'} c(w_{i-1}, w')} \cdot |\{w' : c(w_{i-1}, w') > 0\}|$$

#### Modified Kneser-Ney Smoothing (Chen & Goodman, 1998)

Instead of a single discount $\delta$, it uses three distinct discounts based on whether an N-gram occurs 1, 2, or 3+ times (where $n_k$ is the number of N-grams with count $k$):

$$\delta_1 = 1 - 2\frac{n_2}{n_1}, \qquad \delta_2 = 2 - 3\frac{n_3}{n_2}, \qquad \delta_{3+} = 3 - 4\frac{n_4}{n_3}$$

---

### 9.1.6 Summary Comparison & Practical Performance

**Behavior on a frequent phrase (e.g., $P(\text{"Francisco"} \mid \text{"San"})$):**

| Method | Behavior | Intuition |
| --- | --- | --- |
| **MLE (No smoothing)** | Too confident ($=1.0$) | Overfits training data; zero mass for unseen words. |
| **Laplace (Add-1)** | Too low | Large $ |
| **Linear Interpolation** | Balanced (in between) | Blends bigram and unigram evidence. |
| **Kneser-Ney** | Balanced (in between) | Discounts cleanly and accounts for context diversity. |

**Smoothed N-grams vs. Neural Models:**

* **Small datasets:** Smoothed N-gram models (e.g., trigram, Modified Kneser-Ney) are more efficient and can outperform neural models (such as LSTMs and GPT-2) when domain data is scarce.
* **Large datasets:** Neural architectures consistently outperform N-gram models.

---

## 9.2 Probabilistic Language Models & Information Retrieval

### 9.2.1 What is a Language Model?

A **Language Model (LM)** assigns a probability $P(w_1 w_2 \dots w_n)$ to a sequence of words, scoring fluent, likely sentences higher than awkward or rare ones (e.g., $P(\text{"Today is Tuesday"}) = 0.01 > P(\text{"Today Wednesday is"}) = 0.00001$). Other formal language representations include Finite Automata (FA / Probabilistic FA), Hidden Markov Models (HMM) and Context-Free Grammars (CFG / Probabilistic CFG).

**Core Applications:**

* **Spell Checking:** $P(\text{"I think there are OK"}) < P(\text{"I think they are OK"})$
* **Speech Recognition:** $P(\text{"lie cured mother"}) < P(\text{"like your mother"})$
* **OCR (Optical Character Recognition):** $P(\text{"th|cat"}) < P(\text{"the cat"})$
* **Machine Translation:** $P(\text{"In Jon appeared TV"}) < P(\text{"Jon appeared on TV"})$

---

### 9.2.2 Sequence Modeling Approximations

| Model | Assumption | Formula for $P(t_1 t_2 t_3 t_4)$ |
| --- | --- | --- |
| **Chain Rule** | Exact (full history) | $P(t_1) P(t_2 \mid t_1) P(t_3 \mid t_1 t_2) P(t_4 \mid t_1 t_2 t_3)$ |
| **Bigram LM** | Depends only on previous word | $P(t_1) P(t_2 \mid t_1) P(t_3 \mid t_2) P(t_4 \mid t_3)$ |
| **Unigram LM** | Words are independent | $P(t_1) P(t_2) P(t_3) P(t_4)$ |

> **Example:** Given unigrams $P(\text{Today})=0.1, P(\text{is})=0.3, P(\text{Tuesday})=0.2$ and bigrams $P(\text{is}\mid\text{Today})=0.4, P(\text{Tuesday}\mid\text{is})=0.8$:
> * Unigram: $P(\text{"Today is Tuesday"}) = 0.1 \times 0.3 \times 0.2 = 0.006$
> * Bigram: $P(\text{"Today is Tuesday"}) = 0.1 \times 0.4 \times 0.8 = 0.032$

---

### 9.2.3 Classical Generative Models & Naive Bayes Classification

Classical probabilistic models laid the foundation for modern neural LMs. In **Naive Bayes document classification**, a document $d$ is assigned to the most probable class $c \in C$:

$$\hat{c} = \arg\max_{c \in C} P(c \mid d) = \arg\max_{c \in C} \frac{P(d \mid c) P(c)}{P(d)} = \arg\max_{c \in C} P(d \mid c) P(c)$$

*(The denominator $P(d)$ is constant across classes and can be ignored.)*

#### Bernoulli vs. Multinomial Models

| Feature | Bernoulli (Binary Independence) | Multinomial ("Bag of Words") |
| --- | --- | --- |
| **Term representation** | Binary (present or absent) | Term frequency ($tf_{t_i, d}$) |
| **Absent terms** | Explicitly modeled as $(1 - P(w))$ | Ignored (only present terms contribute) |
| **Document Probability** | Product over all vocabulary terms | $P(d) = \frac{L_d!}{tf_{t_1,d}! \cdots tf_{t_M,d}!} \prod_{i=1}^{M} P(t_i)^{tf_{t_i,d}}$ |

*(Where $L_d = \sum_{i=1}^M tf_{t_i,d}$ is the document length. The multinomial coefficient is constant for a given document $d$.)*

---

### 9.2.4 Language Modeling Approaches to Information Retrieval (IR)

In IR, we estimate statistical language models for documents ($M_D$) and/or queries ($M_Q$) to rank documents by relevance.

```mermaid
flowchart LR
    Q["Query (Q)"] --> QM["Query Model (M_Q)"]
    D["Document (D)"] --> DM["Document Model (M_D)"]
    DM -.->|"Query Likelihood: P(Q | M_D)"| Q
    QM -.->|"Document Likelihood: P(D | M_Q)"| D
    QM <-->|"KL-Divergence: KL(M_Q || M_D)"| DM
```

#### A. Query Likelihood Model (QLM)

1. Treat each document $d$ as a representative text sample drawn from an underlying language model $M_D$.
2. Estimate $M_D$ from $d$ (using smoothing).
3. Rank documents by the probability that $M_D$ generates the query $Q$: $P(Q \mid M_D)$.

Under the unigram assumption:

* **Multivariate Bernoulli QLM:**

$$P(Q \mid M_D) = \prod_{w \in Q} P(w \mid M_D) \prod_{w \notin Q} \big(1 - P(w \mid M_D)\big)$$


* **Multinomial QLM:**

$$P(Q \mid M_D) = \prod_{w} P(w \mid M_D)^{q_w}$$

*(where $q_w$ is the frequency of word $w$ in query $Q$).*

**Smoothing in QLM:** Raw MLE $P_{\text{MLE}}(q \mid M_d) = \prod_{t \in q} \frac{tf_{t,d}}{L_d}$ gives $0$ if any query word is missing from $d$. In practice, we smooth $M_d$ with the collection model $M_C$ using **Jelinek-Mercer** or **Dirichlet** smoothing.

#### B. KL-Divergence Retrieval Model

Measures the dissimilarity between the query language model $M_q$ and the document language model $M_d$ (lower divergence = higher relevance):

$$R(d; q) = KL(M_q \parallel M_d) = \sum_{t \in V} P(t \mid M_q) \log \frac{P(t \mid M_q)}{P(t \mid M_d)}$$

*(Common setup: MLE for $P(\cdot \mid M_q)$ and $P(\cdot \mid M_C)$; Dirichlet smoothing for $P(\cdot \mid M_d)$.)*

---

### 9.2.5 Classical vs. Modern Query Likelihood Models

* **Classical QLM:** Treats each document as a statistical word distribution; relevance is the lexical probability of generating the query.
* **Deep QLM:** Uses deep pre-trained language models to represent queries and documents and score **semantic similarity**.
* **Generative Retrieval:** Frames retrieval directly as a generative process, using deep architectures to compute the probability of producing query terms from a document's representation.

---

### 9.2.6 Practical Applications of Classification & IR

* **Preprocessing:** Detecting character encoding (ASCII, UTF-8) and identifying document language;
* **Spam Detection:** Automatically filtering spam web pages or messages;
* **Sentiment Detection:** Classifying product reviews as positive or negative;
* **Standing Queries (Routing / Filtering):** Running a persistent query periodically over newly arriving documents (e.g., Google Alerts);
* **Vertical Search Engines:** Restricting search to a specific domain or topic (e.g., querying *"computer science"* within a vertical engine focused on *China*).

---
