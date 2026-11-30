# ACL Course 5: Corpora, Words & Statistical Text Properties

---

## 5.1 Corpora, Words, and Linguistic Styles

### Core Word & Text Definitions
* **Corpus** (plural: **corpora**): A large, structured collection of written or spoken texts used for language analysis (from the Latin word for "body").
* **Corpus Linguistics**: The study of language using corpora to run statistical analyses and discover or test linguistic rules.
* **Token**: Every individual occurrence of a word in a text (counting repetitions).
* **Type**: Each unique word form in a text (ignoring repetitions).
* **Term**: A normalized word or unit stored in an index or vocabulary (often after removing endings or common filler words).
* **Lemma**: The base or dictionary form of a word (e.g., *run* is the lemma for *running* and *ran*).
* **Part-of-Speech (POS) Tag**: A label marking a word's grammatical role, such as noun, verb, or adjective.

> **Example (Shakespeare's 43 Plays):**
> * Total **tokens**: 884,421 words (average: 22,595 words per play).
> * Unique **types**: 28,829 unique word forms.
> * Words occurring only once: 12,493 (nearly half of all unique word forms).

### Corpus Classification & Major Benchmarks
Corpora vary along several key dimensions:
* **Medium**: Written text vs. spoken speech.
* **Languages**: Monolingual (one language) vs. multilingual. **Aligned parallel corpora** pair texts with their direct translations in another language.
* **Time**: Static (fixed snapshot) vs. dynamic (continuously updated).
* **Annotation**: Raw text vs. **annotated** text (enriched with lemmas, POS tags, etc.). Corpora typically include search tools to inspect a **window** of surrounding words.
* **Genre**: General, scientific/technical, or imaginative/literary (for example, the British National Corpus mixes books, periodicals, unpublished letters, and even bus tickets; its largest categories are imaginative 22%, world affairs 18%, and social science 15%).

| Corpus Name | Approximate Size | Time Period |
| :--- | :--- | :--- |
| **Brown Corpus** | ~1 million words ($10^6$) | 1961 (American English) |
| **British National Corpus (BNC)** | ~100 million words ($10^8$) | 1980s–1993 |
| **Corpus of American English** | ~100M (1990) to ~1B words ($10^9$) | 1990–2019 |
| **Wikipedia Corpus** | ~1.9 billion words | Modern / Dynamic |

### Styles in Corpora
Word choices shift systematically based on the speaker, language, and audience:
* **Individual & Gender Differences**: Large-scale studies (e.g., 14,000 text samples) show measurable differences in language use between men and women, influenced by daily activities.
* **Cultural Frame Switching**: Bilingual speakers often shift personality traits and communication styles when switching to a second language.
* **Social Interaction**: Writers adapt their vocabulary to their audience. For example, in letters to different close friends, the same author can sound morose in one, realistic in another, and playful in a third.

---

## 5.2 Zipf's Law (Word Frequency Distribution)

### Core Concept & Equations
**Zipf's Law** is an **empirical law** (a rule observed from real-world data rather than pure theory) stating that a few words occur very often, while most words occur rarely.

Sort all words in a corpus from most frequent to least frequent:
* **Rank ($r$)**: A word's numerical position in the sorted list ($r = 1$ is the most frequent word).
* **Frequency ($f$)**: How many times the word appears.
* **Corpus Size ($N$)**: Total number of word tokens.

| Model | Formula | Notes |
| :--- | :--- | :--- |
| **Simplified Zipf (1949)** | $f \cdot r = k$ | $k$ is a constant for a given corpus. |
| **Probability Form** | $p_r = \frac{f}{N} = \frac{A}{r}$ | $p_r$ is the probability of the $r$-th word; $A$ is a constant (often $\approx 0.1$ in English). |
| **Generalized Zipf (1936)** | $f(r) = \frac{k}{r^\alpha}$ | $\alpha \approx 1$ controls how steeply frequency drops. |
| **Mandelbrot Law (1953)** | $f(r) \propto \frac{1}{(r + \beta)^\alpha}$ | Adds shift parameter $\beta \approx 2.7$ (with $\alpha \approx 1$) to better fit top-ranked words. |

### Power Laws and Log-Log Plots
A **power law** is any relationship of the form $y = k x^c$. Zipf's law is a power law with $c = -1$ (or $c = -\alpha$). Taking the logarithm of both sides turns the curve into a straight line with slope $c$:

$$\log(f) = \log(k) - \alpha \log(r)$$

* **Fit to Real Data**:
  * **Brown Corpus**: Fits Zipf's law closely in the middle, but deviates at very high ranks (most common words) and very low ranks (rarest words). Just *"the"* (~7%) and *"of"* (~3.5%) make up over 10% of the corpus, and only **135 words** cover 50% of all occurrences.
  * **Wikipedia**: Follows $1/r$ in the middle, behaves closer to $1/r^{0.5}$ for the top ranks, and drops steeper ($1/r^2$) in the rare-word tail.
* **Robustness**: Zipf's law holds for both raw word forms and lemmas. Even randomly typing letters and spaces generates "words" that follow a Zipfian distribution.
* **Beyond Words**: The same distribution appears in POS tags, **n-grams** (sequences of $n$ adjacent words), speech phonemes, website page popularity, city populations, and wealth distribution.

### Worked Examples
1. **Comparing Ranks**: Under simplified Zipf's law ($f \propto 1/r$):
   * The 10th most frequent word occurs **2 times** as often as the 20th word ($20 / 10 = 2$).
   * The 10th most frequent word occurs **10 times** as often as the 100th word ($100 / 10 = 10$).
2. **Minimum Words for 25% Coverage ($A = 0.1$)**:
   * Sum $p_r = 0.1 / r$ until the total exceeds $0.25$:
   * $r=1\text{ to }6$: $0.1 \times (1 + \frac{1}{2} + \frac{1}{3} + \frac{1}{4} + \frac{1}{5} + \frac{1}{6}) = 0.245$ (below 25%).
   * $r=7$: $0.245 + \frac{0.1}{7} = 0.2593$ (above 25%).
   * **Answer**: Minimum $m = 7$ words.

### Impact on Language Analysis
* **Good News**: **Stopwords** (ultra-common function words like *"the"*, *"of"*, *"in"*) make up a huge fraction of any text. Removing them sharply reduces text size and processing load.
* **Bad News (Data Sparsity)**: Most words in a vocabulary are extremely rare, making it hard to gather enough examples for reliable statistical analysis (e.g., query expansion).

### Theoretical Explanations
* **Principle of Least Effort**: Language balances two opposing goals—speakers prefer a *small* vocabulary (less effort to pick words), while listeners prefer a *large, specific* vocabulary (less effort to understand meaning).
  * **Higher $\alpha$** (steeper slope) = more economical, simpler language.
  * **Lower $\alpha$** (flatter slope) = less economical, higher linguistic complexity (e.g., $\alpha$ decreases as children grow older).
* **Cognitive Effort Hypothesis**: When a task requires higher mental effort (such as speaking to an unfamiliar partner or communicating without face-to-face cues), speakers use more economical language, causing $\alpha$ to increase.

---

## 5.3 Luhn's Hypothesis (Term Significance)

**Luhn's Hypothesis (1958)** states that the most informative, content-bearing words in a document appear in the **middle frequency band**—neither too often nor too rarely.

```mermaid
graph LR
    A["High Frequency<br/>(Rank 1..Upper Cut-off)"] -->|Too common / generic<br/>e.g., 'the', 'of'| B["Low Resolving Power"]
    C["Mid Frequency<br/>(Between Cut-offs)"] -->|Significant topic words<br/>e.g., 'retrieval', 'models'| D["Peak Resolving Power"]
    E["Low Frequency<br/>(Below Lower Cut-off)"] -->|Too rare / typos<br/>e.g., freq = 1| F["Low Resolving Power"]
```

* **Upper Cut-off**: Excludes overly common words that do not distinguish one document from another.
* **Lower Cut-off**: Excludes overly rare words that contribute little to general document meaning.
* **Resolving Power**: A word's ability to identify a document's topic; it peaks in the middle band. Exact cut-offs are found by trial and error per collection.

### Connection to Modern Information Retrieval
* **Stopword Removal**: Acts like an **upper cut-off**.
* **TF-IDF (Term Frequency–Inverse Document Frequency)**: A scoring method that weighs a word's importance in a document:
  * $tf_{t,d}$ (term frequency): Increases weight as a word appears more often in a document (acts like a **lower cut-off**).
  * $idf_t$ (inverse document frequency): Penalizes words that appear in too many documents (acts like an **upper cut-off**).
* **Neural Retrieval (e.g., BERT)**: Learns smooth, context-aware word weighting automatically, mirroring TF-IDF's logic.

### Variations by Document Length and Corpus Type
* **Long Documents**: Setting the upper cut-off is critical to filter out high-frequency noise.
* **Short Documents (Tweets, Abstracts)**: Frequency distributions are flatter, making it hard to separate "rare" words from "mid-frequency" words (difficult lower cut-off).

| Corpus Domain | Behavior Relative to Luhn's Hypothesis |
| :--- | :--- |
| **General Language** (News, Wikipedia) | Follows the original hypothesis most closely. |
| **Specialized / Technical** | Domain-specific words become high-frequency terms (e.g., *"experiment"* in chemistry). |
| **Literary / Narrative** (Novels) | Richer unique vocabulary; nouns and verbs carry greater importance. |
| **Non-Native Speaker Texts** | Simple words are overused; spelling and grammar errors inflate the low-frequency tail, distorting the lower cut-off. |

---

## 5.4 Heaps' Law (Vocabulary Growth)

**Heaps' Law** predicts how the number of unique words (**vocabulary size**, $V(n)$) grows as the total number of words in a corpus ($n$) increases:

$$V(n) = k \cdot n^{\beta}$$

* **$n$**: Total number of tokens in the corpus.
* **$V(n)$**: Number of distinct word types observed.
* **$k$ and $\beta$**: Empirical constants determined from data.
  * Typical values: $k \approx 10\text{–}100$ and $\beta \approx 0.4\text{–}0.6$.
* **Curve Shape**: Vocabulary grows rapidly at first, then slows down (sub-linear growth since $\beta < 1$), but **never hits a hard upper bound**.

### Practical Implications & Accuracy
* **Unbounded Growth**: New words keep appearing even after 30 million tokens due to invented names (brands, products), foreign loanwords, URLs/emails/codes, evolving science/economy terms, and typos.
* **Prediction Accuracy**:
  * **Large corpora**: Very accurate (e.g., on 10.88M words of TREC data, Heaps predicted 100,151 unique words vs. 100,024 actual).
  * **Small texts ($n < 1,000$)**: Poor accuracy.

### Worked Example (Vocabulary Estimation)
Given: $V(100,000) = 50,000$ and $V(500,000) = 150,000$.
1. **Find $\beta$**: Divide the two equations to cancel $k$:
   $$\frac{150,000}{50,000} = \left(\frac{500,000}{100,000}\right)^\beta \implies 3 = 5^\beta \implies \beta = \log_5(3) \approx 0.68$$
2. **Estimate for $n = 1,000,000$** ($10\times$ larger than $100,000$):
   $$V(10^6) = 50,000 \times 10^{0.68} \approx 50,000 \times 4.79 \approx 239,500 \text{ unique words}$$
3. **Estimate for $n = 1,000,000,000$** ($10^4\times$ larger than $100,000$):
   $$V(10^9) = 50,000 \times (10^{0.68})^4 \approx 50,000 \times 4.79^4 \approx 26.3 \text{ million unique words}$$

---

## 5.5 Estimating Parameters via Linear Regression

**Linear regression** fits a straight line $y = m x + b$ to paired data points $(x_i, y_i)$ using the Ordinary Least Squares formulas:

$$m = \frac{\sum_{i=1}^{n}(x_i - \bar{x})(y_i - \bar{y})}{\sum_{i=1}^{n}(x_i - \bar{x})^2}, \qquad b = \bar{y} - m\bar{x}$$

Because both Zipf's and Heaps' laws are power laws, you estimate their parameters in two steps:
1. **Log-transform the data** to turn the curve into a straight line:
   * **Zipf's Law**: $x = \log(r)$, $y = \log(f) \implies m = -\alpha$, $b = \log(k)$.
   * **Heaps' Law**: $x = \log(n)$, $y = \log(V(n)) \implies m = \beta$, $b = \log(k)$.
2. **Solve for $m$ and $b$**, then recover $k = e^b$ (when using natural logarithms $\ln$).

> **Example (Heaps' Law Fit):**
> From a growing corpus ($n = 1,000$ to $50,000$ tokens), taking $\ln(n)$ and $\ln(V(n))$ yields a linear fit with slope $m = \beta \approx 0.65$ and intercept $b = \ln(k) \approx 1.7$.
> Recovering $k = e^{1.7} \approx 5.47$ gives the final model:
> $$V(n) \approx 5.47 \cdot n^{0.65}$$

---

## 5.6 Applications of Zipf's Law

### 5.6.1 Parallel Document Identification (Mohammadi, 2016)
Translations of the same document discuss the same content, so they share similar Zipfian frequency "shapes" even across different languages.

```mermaid
flowchart LR
    A["Step 1: Compute Doc Score<br/>Sum of ln(f) for each doc"] --> B["Step 2: Train Linear Model<br/>y = a0 + a1*x on known pairs"]
    B --> C["Step 3: Predict & Compare<br/>Error e = |y - (a0 + a1*x)|"]
    C --> D{"e <= threshold?"}
    D -->|Yes| E["Classify as Parallel"]
    D -->|No| F["Not Parallel"]
```

* **Step 1**: For each document, compute its cumulative log-frequency score: $\text{Score}(D) = \sum \ln(f_i)$.
* **Step 2**: Using known parallel pairs $(D^{(src)}, D^{(tgt)})$, train a linear model $y = a_0 + a_1 x$ mapping source scores ($x$) to target scores ($y$).
* **Step 3**: For a candidate pair $(D_S, D_T)$, calculate the absolute prediction error:
  $$\epsilon = |y - (a_0 + a_1 x)|$$
  Classify the pair as parallel if $\epsilon \le \delta$ (a chosen threshold).

> **Worked Example:**
> Trained model: $y = 1.2 + 0.9x$. Candidate scores: $\text{Score}(D_S) = 6.9077$, $\text{Score}(D_T) = 7$.
> * Predicted target score: $\hat{y} = 1.2 + 0.9(6.9077) = 7.4169$.
> * Absolute error: $\epsilon = |7 - 7.4169| = 0.4169$.
> * If threshold $\delta = 0.5$: $0.4169 \le 0.5 \implies$ **Parallel**.
> * If threshold $\delta = 0.3$: $0.4169 > 0.3 \implies$ **Not parallel**.

### 5.6.2 Website Search Optimization
User search queries on websites follow a Zipfian distribution. Testing and tuning results for just the top 3 to 100 most frequent queries (the **"short head"**) delivers the largest practical improvement in search quality.

### 5.6.3 Pre-trained Models & Zipf Alignment Score (He et al., 2025)
* **Zipf Alignment Score ($R^2$)**: A statistical goodness-of-fit metric ($R^2$, where values closer to 1 mean a tighter fit) measuring how closely a dataset's empirical log-log token rank-frequency curve matches an ideal Zipfian line.
* **Key Finding**: Across NLP, genomics, and chemistry (e.g., MoleculeNet benchmarks), higher Zipf alignment ($R^2$) positively correlates with better downstream task performance.
* **Conclusion**: Training on data with the *right statistical property* (Zipfian distribution) outperforms simply scaling up data volume.

### 5.6.4 Zipfian Whitening for Embeddings (Yokoi et al., 2024)
* **Embeddings**: Numerical vectors representing words or sentences in pre-trained models (e.g., GloVe, Word2Vec, BERT, GPT).
* **Standard (Uniform) Whitening**: A mathematical transformation that spreads embeddings evenly in all directions (a uniform, spherical distribution).
* **Zipfian Whitening**: A modified whitening algorithm that aligns the embedding space with the natural, skewed Zipfian word-frequency distribution instead of forcing uniformity.
* **Key Finding**: Zipfian whitening consistently and significantly outperforms both raw embeddings and uniform whitening, even with identical training data.

| Model | Raw Embeddings | Uniform Whitening | Zipfian Whitening |
| :--- | :---: | :---: | :---: |
| **GloVe** | 46.17 | 52.21 | **66.92** |
| **Word2Vec** | 56.98 | 56.03 | **66.50** |

---

## 5.7 Quick-Reference Formula Sheet

| Concept | Formula | Linearized Form | Key Parameters |
| :--- | :--- | :--- | :--- |
| **Zipf's Law (Simple)** | $f \cdot r = k$, $p_r = A/r$ | $\log(f) = \log(k) - \log(r)$ | $r$: rank, $f$: frequency, $A \approx 0.1$ |
| **Zipf's Law (General)** | $f(r) = k / r^\alpha$ | $\log(f) = \log(k) - \alpha \log(r)$ | $\alpha \approx 1$ (higher = more economical) |
| **Mandelbrot Law** | $f(r) \propto 1 / (r + \beta)^\alpha$ | — | $\alpha \approx 1$, $\beta \approx 2.7$ |
| **Heaps' Law** | $V(n) = k \cdot n^\beta$ | $\log(V(n)) = \log(k) + \beta \log(n)$ | $k \approx 10\text{–}100$, $\beta \approx 0.4\text{–}0.6$ |
| **Parallel Doc Error** | $\epsilon = \|y - (a_0 + a_1 x)\|$ | — | Parallel if $\epsilon \le \delta$ |

---
