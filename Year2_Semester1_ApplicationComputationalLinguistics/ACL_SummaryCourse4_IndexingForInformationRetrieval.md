# ACL Course 4: Indexing for Information Retrieval

## 4.1 The Need for Indexing

**Information Retrieval (IR)** is the process of finding relevant documents from a large collection based on a user query. Because the web contains over a billion websites, basic search methods are too slow or use too much memory.

### Basic Search Methods and Their Limits

* **Linear Scanning (Grepping):** Reading every word in every document from start to finish.
  * *Example:* Scanning $10^9$ documents of $1,000$ words each ($10^{12}$ words total) at $10^{-9}$ seconds per word takes $1,000$ seconds (~17 minutes) for a single query;
* **Term-Document Incidence Matrix:** A binary grid where rows are unique words (**terms**) and columns are documents. A `1` means the term appears in the document; a `0` means it does not:
  * **Boolean Queries** (queries using `AND`, `OR`, `NOT`) are solved using fast bitwise operations on the rows.
  * *Problem (Sparsity):* A **sparse matrix** is a grid where almost all entries are zero. For $1,000,000$ documents ($6\text{ GB}$ of text) and $500,000$ unique terms, the matrix has $0.5 \times 10^{12}$ cells, yet at most $10^9$ cells are `1`. Storing all those zeros wastes massive amounts of space.

| Method | How It Works | Main Limitation |
| :--- | :--- | :--- |
| **Linear Scanning** | Reads raw text sequentially. | Too slow for large collections. |
| **Incidence Matrix** | Stores `0` or `1` for every term-document pair. | Too large; mostly empty (`0`s). |
| **Inverted Index** | Stores only the documents where each term appears. | Requires index construction and maintenance. |

---

## 4.2 The Inverted Index

An **Inverted Index** solves the sparsity problem by recording only the `1`s from the incidence matrix. It has two main parts:

1. **Dictionary (Vocabulary):** A list of all unique terms in the collection, usually kept in memory;
2. **Postings Lists:** For each term, a variable-size list of **document IDs (docIDs)** where that term appears. Each entry in the list is called a **posting**. Postings lists are kept sorted by docID.

```mermaid
graph LR
    subgraph Dictionary
        T1["Brutus"]
        T2["Caesar"]
        T3["Calpurnia"]
    end
    subgraph Postings Lists
        P1["1 → 2 → 4 → 11 → 31 → 45 → 173 → 174"]
        P2["1 → 2 → 4 → 5 → 6 → 16 → 57 → 132"]
        P3["2 → 31 → 54 → 101"]
    end
    T1 --> P1
    T2 --> P2
    T3 --> P3
```

---

## 4.3 Query Processing and List Intersection

To answer an `AND` query (e.g., `Brutus AND Caesar`), the system finds docIDs present in both postings lists. Because both lists are sorted, this is done with a linear **Merge Algorithm**.

### Basic Intersection Algorithm

```text
// Computes the intersection of two sorted postings lists p1 and p2.
// Returns a list of docIDs that appear in both input lists.
INTERSECT(p1, p2):
    answer <- empty list
    // Traverse both lists simultaneously until either list reaches the end.
    while p1 != NIL and p2 != NIL:
        if docID(p1) == docID(p2):
            // Match found; record docID and advance both pointers.
            ADD(answer, docID(p1))
            p1 <- next(p1)
            p2 <- next(p2)
        else if docID(p1) < docID(p2):
            // Advance the pointer pointing to the smaller docID.
            p1 <- next(p1)
        else:
            p2 <- next(p2)     
    return answer
```

* **Time Complexity:** $O(m + n)$, where $m$ and $n$ are the lengths of the two postings lists.

### Query Optimization

**Document Frequency (df)** is the number of documents that contain a specific term (the length of its postings list). Query order affects execution speed.

* **Conjunctive Queries (`t1 AND t2 AND ... AND tk`):** Process terms in **increasing order of document frequency** (shortest postings lists first);
   * *Why:* The intermediate result size can never be larger than the shortest list. Processing small lists first minimizes comparisons and allows early stopping if an intersection becomes empty;

* **Complex Queries (`(t1 OR t2) AND (t3 OR t4)`):** Estimate the maximum size of each `OR` group by summing the document frequencies of its terms. Process the groups in increasing order of these estimated sizes.
   * *Example:* For `(tangerine OR trees) AND (marmalade OR skies) AND (kaleidoscope OR eyes)`:
      - `kaleidoscope (87,009) + eyes (213,312) = 300,321` (1st);
      - `tangerine (46,653) + trees (316,812) = 363,465` (2nd);
      - `marmalade (107,913) + skies (271,658) = 379,571` (3rd).

---

## 4.4 Skip Pointers

A **Skip Pointer** is an extra shortcut added to a postings list at indexing time. It allows the merge algorithm to jump over large blocks of docIDs that cannot match, achieving sub-linear intersection time when the index does not change too frequently.

```mermaid
graph LR
    A["2"] --> B["4"] --> C["8"] --> D["41"] --> E["48"] --> F["64"] --> G["128"]
    A -. "skip" .-> D
    D -. "skip" .-> G
```

### Placement Heuristic

* For a postings list of length $P$, place **$\sqrt{P}$ evenly spaced skip pointers** (a skip length of $\sqrt{P}$);
* *Trade-off:* More skips mean shorter jumps (more skip comparisons, less work saved per jump). Fewer skips mean longer jumps (fewer opportunities to jump). $\sqrt{P}$ balances these costs.

### Intersection with Skip Pointers

```text
// Computes the intersection of two sorted postings lists p1 and p2 augmented with skip pointers.
// Uses skip pointers to bypass non-matching segments and returns matching docIDs.
INTERSECTWITHSKIPS(p1, p2):
    answer <- empty list
    // Traverse both lists until either pointer reaches the end.
    while p1 != NIL and p2 != NIL:
        if docID(p1) == docID(p2):
            // Match found; record docID and advance both pointers sequentially.
            ADD(answer, docID(p1))
            p1 <- next(p1)
            p2 <- next(p2)
        else if docID(p1) < docID(p2):
            // Check if a skip from p1 lands at or before docID(p2).
            if hasSkip(p1) and docID(skip(p1)) <= docID(p2):
                // Follow skip pointers as long as the destination does not overshoot docID(p2).
                while hasSkip(p1) and docID(skip(p1)) <= docID(p2):
                    p1 <- skip(p1)
            else:
                // Advance sequentially if no valid skip is available.
                p1 <- next(p1)
        else:
            // Symmetric skip check for p2 when docID(p2) < docID(p1).
            if hasSkip(p2) and docID(skip(p2)) <= docID(p1):
                while hasSkip(p2) and docID(skip(p2)) <= docID(p1):
                    p2 <- skip(p2)
            else:
                p2 <- next(p2)    
    return answer
```

### When Are Skip Pointers Useful?

| Query Type | Useful? | Reason |
| --- | --- | --- |
| **`x AND y`** | **Yes** | Especially effective when one list is much shorter than the other; skips large sections of the long list. |
| **`x1 AND x2 AND x3 AND x4`** | **Yes** | Repeated intersections benefit from jumping over non-matching docIDs. |
| **`x OR y`** | **No** | Every element in both lists must be visited to build the union; nothing can be skipped. |
| **`x AND NOT y`** | **Limited** | Can skip ahead in `y` when `docID(y) < docID(x)`, but all items in `x` must still be checked. |

* **Search Cost Example:** In a list of $n$ elements with skip length $\sqrt{n}$, finding an element at position $k$ requires roughly $\lfloor k / \sqrt{n} \rfloor$ skip jumps (plus 1 failed skip check) and at most $\sqrt{n}$ sequential steps, compared to $k$ steps in a standard list.

---

## 4.5 Phrase Queries and Advanced Indexes

A **Phrase Query** searches for multiple words that appear consecutively in a specific order (e.g., `"Stanford university"` matches `"Stanford university"` but not `"university at Stanford"`). Standard inverted indexes cannot answer phrase queries because they do not store word order.

### Indexing Approaches for Phrase Queries

1. **N-gram Indexes:** Index every sequence of $N$ consecutive words.
* *Drawback:* Not feasible because the dictionary grows uncontrollably large.

2. **Biword Indexes:** Index every pair of consecutive words as a single term (e.g., `"new york"`). Longer phrases are split into overlapping pairs (`"stanford university palo alto"` $\rightarrow$ `"stanford university" AND "university palo" AND "palo alto"`).
* *Drawback:* Can produce false positives for long phrases and inflates the dictionary.

3. **Positional Indexes (Standard Solution):** Store the exact word positions for each term inside every document.
* **Format:** `term, doc_freq: <docID1, term_freq1: <pos1, pos2, ...>; docID2, ...>`
* **Example:** `be, 4: <1, 2: <5, 7>; 2, 2: <2, 6>; ...>` means `"be"` appears in 4 documents; in Doc 1 it appears twice at positions 5 and 7.
* **Size Rules of Thumb (English-like languages):**
* **2 to 4 times** larger than a non-positional index.
* **35% to 50%** of the size of the original raw text.

4. **Nextword Indexes:** A two-level index where each vocabulary term points to a list of words that immediately follow it (**nextwords**), which in turn point to postings lists with positions.
* *Example:* `"of"` $\rightarrow$ `"hollow"` $\rightarrow$ `7, (<9, 1, [5]>, <532, 1, [256]>, ...)`.

5. **Combined Indexes:** Combines a full **positional inverted index** with a **partial nextword index** (for very frequent words) and a **partial phrase index** (for common/special phrases).
* **Performance:** Executes queries in **$\frac{1}{4}$ of the time** of a pure positional index, while requiring only **~25% additional space**.

```mermaid
graph LR
    subgraph Vocabulary
        V1["of"]
    end
    subgraph Nextword List
        N1["hollow"]
        N2["house"]
    end
    subgraph Postings Lists
        PL1["7, (<9, 1, [5]>, <532, 1, [256]>, ...)"]
        PL2["2, (<18, 1, [423]>, <19, 1, [4]>)"]
    end
    V1 --> N1 --> PL1
    V1 --> N2 --> PL2
```

| Index Type | Supports Phrase Queries | Supports Proximity Queries | Space Overhead | Query Speed |
| --- | --- | --- | --- | --- |
| **Biword** | Partial (false positives on long phrases) | No | High (large dictionary) | Fast for 2-word phrases |
| **Positional** | Yes (exact) | Yes | Medium-High (2–4x standard) | Moderate |
| **Nextword** | Yes | Limited | High | Very Fast |
| **Combined** | Yes | Yes | +25% over positional | Very Fast (4x faster than positional) |

---

## 4.6 Proximity Queries

A **Proximity Query** finds documents where two terms appear within a specified word distance of each other.

* **The `/k` Operator:** `word1 /k word2` matches when `word1` appears within $k$ words of `word2` on **either side** ($\vert{}pos_1 - pos_2\vert{} \le k$, where $k$ is a positive integer);
* `k = 1` means the words must be directly adjacent;
* *Example:* If `Gates` is at position `3` and `Microsoft` is at position `1` in Doc 1, $\vert{}3 - 1\vert{} = 2$, so Doc 1 satisfies `Gates /2 Microsoft`.

### Positional Intersection Algorithm

This algorithm adapts the linear merge to check both matching docIDs and matching positions within distance $k$ on either side using a sliding window list `l`.

```text
// Finds all occurrences where terms in positional postings lists p1 and p2 appear within k words of each other.
// Returns a list of tuples <docID, pos1, pos2> satisfying |pos1 - pos2| <= k.
POSITIONALINTERSECT(p1, p2, k):
    answer <- empty list
    // Merge outer postings lists by docID.
    while p1 != NIL and p2 != NIL:
        if docID(p1) == docID(p2):
            l <- empty list
            pp1 <- positions(p1)
            pp2 <- positions(p2)
            // Iterate through every position of the first term in the current document.
            while pp1 != NIL:
                // Add all positions of the second term within distance k to window l.
                while pp2 != NIL:
                    if |pos(pp1) - pos(pp2)| <= k:
                        ADD(l, pos(pp2))
                    else if pos(pp2) > pos(pp1):
                        // Stop advancing pp2 once it moves past pos(pp1) + k.
                        break
                    pp2 <- next(pp2)
                // Remove positions from the front of window l that are now more than k words behind pos(pp1).
                while l != empty and |l[0] - pos(pp1)| > k:
                    DELETE(l[0])           
                // Record all valid position pairs for the current pos(pp1).
                for each ps in l:
                    ADD(answer, <docID(p1), pos(pp1), ps>)                 
                pp1 <- next(pp1)             
            p1 <- next(p1)
            p2 <- next(p2)
        else if docID(p1) < docID(p2):
            p1 <- next(p1)
        else:
            p2 <- next(p2)     
    return answer
```

### Complexity Note: Document-Only Retrieval

If a query only needs the **list of matching documents** for a `/k` clause (rather than every pair of matching positions), the merge runs in **$O(L)$ time**—linear in $L$ (the total number of occurrences of both terms in the collection) and **independent of $k$**. Both position pointers only ever move forward (monotonically to the right), stopping as soon as one valid match is found in a document.

---

## 4.7 Quick Exam Revision Summary

| Topic | Key Formula / Rule / Metric |
| --- | --- |
| **Basic Merge Complexity** | $O(m + n)$ for sorted lists of lengths $m$ and $n$. |
| **AND Query Optimization** | Always intersect in increasing order of document frequency (shortest lists first). |
| **Skip Pointer Placement** | $\sqrt{P}$ evenly spaced pointers for a list of length $P$. |
| **Positional Index Size** | 2–4x larger than non-positional; 35–50% of original text size. |
| **Combined Index Gain** | $\frac{1}{4}$ execution time of pure positional index; +25% space overhead. |
| **Proximity Condition (`/k`)** | $ |
| **Document-Only `/k` Merge** | $O(L)$ time, independent of $k$, pointers move only to the right. |

```

---
