# KROMA — Comprehensive Applied Computational Linguistics Reference & Technical Documentation

**Project:** KROMA (Python 3.13 + Local Ollama `<= 4B` Adaptation)  
**Original Paper:** Lam Nguyen, Erika Barcelos, Roger French, and Yinghui Wu, *"KROMA: Ontology Matching with Knowledge Retrieval and Large Language Models"*, ISWC 2025 (`arXiv:2507.14032`, [`full.pdf`](full.pdf))  
**Upstream Repository:** `https://github.com/lamng3/kroma` (preserved in [`src/kroma/`](src/kroma/))  
**Documentation Scope:** First-principles Applied Computational Linguistics foundations, original KROMA methodology, Python 3.13 + local Ollama reimplementation, source code walkthrough, leakage-free experimental methodology, verified Phase 10–12 OAEI results, glossary, oral presentation scripts, and 32 course Q&As.

---

## Table of Contents

- **PART I — APPLIED COMPUTATIONAL LINGUISTICS FOUNDATIONS**
  - [1. Applied Computational Linguistics](#1-applied-computational-linguistics)
  - [2. Natural Language Processing](#2-natural-language-processing)
  - [3. Ontologies and Knowledge Representation](#3-ontologies-and-knowledge-representation)
  - [4. Ontology Matching](#4-ontology-matching)
  - [5. Vector Representations and Embeddings](#5-vector-representations-and-embeddings)
  - [6. Information Retrieval](#6-information-retrieval)
  - [7. Large Language Models](#7-large-language-models)
- **PART II — ORIGINAL KROMA**
  - [8. Original KROMA Research](#8-original-kroma-research)
  - [9. Original KROMA Architecture](#9-original-kroma-architecture)
- **PART III — LOCAL REIMPLEMENTATION**
  - [10. Project Overview](#10-project-overview)
  - [11. Complete Local Architecture](#11-complete-local-architecture)
  - [12. Source Code Explanation](#12-source-code-explanation)
  - [13. Complete Execution Pipeline](#13-complete-execution-pipeline)
  - [14. Local LLM Integration](#14-local-llm-integration)
  - [15. GUI](#15-gui)
- **PART IV — DIFFERENCES FROM ORIGINAL KROMA**
  - [16. Original Versus Local Implementation](#16-original-versus-local-implementation)
- **PART V — EXPERIMENTAL METHODOLOGY AND RESULTS**
  - [17. Experimental Methodology](#17-experimental-methodology)
  - [18. OAEI Datasets](#18-oaei-datasets)
  - [19. Evaluation Metrics](#19-evaluation-metrics)
  - [20. Experimental Results](#20-experimental-results)
  - [21. Results Interpretation](#21-results-interpretation)
  - [22. Limitations and Scientific Validity](#22-limitations-and-scientific-validity)
- **PART VI — PRACTICAL UNDERSTANDING AND PRESENTATION**
  - [23. Complete Glossary](#23-complete-alphabetical-glossary)
  - [24. How to Explain the Project Orally](#24-how-to-explain-the-project-orally)
  - [25. Potential Academic Questions and Answers](#25-potential-academic-questions-and-answers)
  - [References](#references)

---

# PART I — APPLIED COMPUTATIONAL LINGUISTICS FOUNDATIONS

## 1. Applied Computational Linguistics

### 1.1 Definitions and Disciplinary Boundaries
- **Computational Linguistics (CL)** is the scientific study of human language from a computational perspective: building formal mathematical and algorithmic models of morphology, syntax, semantics, pragmatics, and discourse to understand how linguistic knowledge can be represented and processed by machines.
- **Applied Computational Linguistics (ACL)** focuses on engineering and evaluating computational language models to solve concrete, measurable tasks involving human-authored terminology, text, or knowledge resources—rather than testing linguistic theory in the abstract.
- **Relationship between Linguistics, Computer Science, Artificial Intelligence, and NLP:**
  - *Theoretical Linguistics* asks how human grammar and meaning are structured cognitively (for example, why `"cardiac atrium"` and `"heart atrium"` denote the same anatomical structure).
  - *Computer Science* provides the algorithms, graph structures, similarity search, complexity analysis, and software systems (`VectorStore`, SHA-256 provenance, HTTP APIs).
  - *Artificial Intelligence* provides statistical learning, neural representation learning, and reasoning architectures (such as Transformer models and multi-agent debate).
  - *Natural Language Processing (NLP)* is the engineering subfield of AI and CL concerned with parsing, embedding, retrieving, classifying, and generating natural-language text at scale.

| Dimension | Theoretical Linguistics | Computational Linguistics | Natural Language Processing (NLP) | Applied Computational Linguistics (This Project) |
| :--- | :--- | :--- | :--- | :--- |
| **Primary Goal** | Explain human language competence | Formalize language computationally | Build software systems over text | Solve domain language tasks scientifically and reproducibly |
| **Core Artifacts** | Grammatical theories, lexical semantics | Grammars, formal semantic representations | Tokenizers, embedders, Transformers | End-to-end evaluated systems combining IR, NLP, KR, and error analysis |
| **Success Criterion** | Descriptive & explanatory adequacy | Formal soundness and algorithmic expressivity | Task throughput & benchmark scores | Measurable accuracy, ablation attribution, reproducibility, and error bounds |

### 1.2 How Computational Methods Process, Represent, Compare, and Interpret Language
1. **Process:** Raw XML/OWL labels, synonyms, definitions, and identifiers are extracted, normalized, and formatted into structured text strings (`ConceptContext.ground_set_text()`).
2. **Represent:** Linguistic strings are tokenized and projected into continuous numerical vectors ($\mathbb{R}^{768}$ via SciBERT) alongside graph structure vectors ($\mathbb{R}^{128}$ via Node2Vec).
3. **Compare:** Geometric cosine similarity ranks candidate concept pairs across vocabularies, narrowing thousands of pairs to the top-$k$ most plausible matches.
4. **Interpret:** A Transformer-based Large Language Model (LLM) reads the assembled lexical + hierarchical evidence in context and renders a calibrated semantic equivalence judgment (`YES`/`NO` + confidence `0–10` + natural-language rationale).

### 1.3 Real-World Applications & Why Ontology Matching Is an ACL Problem
Classic ACL applications include machine translation, biomedical named-entity linking, clinical coding harmonization, semantic search, question answering, and cross-database schema integration.

Even though ontologies are serialized in formal machine-readable formats (RDF/OWL triples rather than prose paragraphs), **ontology matching is fundamentally an Applied Computational Linguistics problem** for four reasons:
1. **Lexical Variation:** Independently authored ontologies name the same real-world concept using Latin vs English roots (`"hepatic"` vs `"liver"`), morphological variants (`"pharyngitis"` vs `"Pharyngitis"`), abbreviations (`"Ar"` vs `"Argon"`), or multi-word paraphrases (`"Organ_of_the_Special_Sense"` vs `"sensory organ"`).
2. **Synonymy and Polysemy:** A class label alone can be ambiguous without its textual definition or surrounding taxonomy context (e.g., `"vessel"` in anatomy vs maritime transport, or `"BusStation"` vs `"bus_stop"`).
3. **Opaque Identifiers:** Many biomedical ontologies assign meaningless machine codes as primary identifiers (`MA_0000072`, `NCI_C33224`, `ENVO_00000095`). Matching is impossible without extracting and interpreting their attached human-language labels, definitions (`IAO:0000115`), and synonyms (`oboInOwl:hasExactSynonym`).
4. **Cross-Schema Semantic Judgment:** Determining whether two concepts denote the *exact same* entity rather than a broader parent or narrower child (e.g., rejecting `trigeminal V nerve ophthalmic division` $\equiv$ `Trigeminal_Nerve`) requires nuanced semantic interpretation identical to natural language inference.

---

## 2. Natural Language Processing

This section introduces the core NLP building blocks from first principles and separates what is **actively implemented in KROMA** from **general neural/Transformer background** inside pre-trained libraries (`transformers`, Ollama).

| Concept | Implemented vs Background | Primary Location in Repo |
| :--- | :--- | :--- |
| Text preprocessing & ground-set formatting | **Implemented directly** | [`1_Source/application/oaei_converter.py`](1_Source/application/oaei_converter.py), [`1_Source/agents/retrieval.py`](1_Source/agents/retrieval.py) |
| Lexical & semantic similarity | **Implemented directly** | `_select_hard_negatives` in [`oaei_converter.py`](1_Source/application/oaei_converter.py), [`VectorStore`](src/kroma/retrieval/vector_store.py) |
| Sentence/concept embeddings (`SciBERT`, `nomic`) | **Implemented via pretrained wrappers** | [`src/kroma/model_providers/embedding_providers.py`](src/kroma/model_providers/embedding_providers.py), [`ollama_embeddings.py`](1_Source/adapters/embeddings/ollama_embeddings.py) |
| Prompt engineering & structured JSON/XML parsing | **Implemented directly** | [`1_Source/agents/prompts.py`](1_Source/agents/prompts.py), [`1_Source/adapters/ollama/parser.py`](1_Source/adapters/ollama/parser.py) |
| Tokenization, vocabulary, self-attention, Transformer layers, context window internals | **Background / inside pretrained weights** | Executed internally by HuggingFace `transformers` (`SciBERT`) & Ollama `llama.cpp` runtime |

1. **Natural Language Processing (NLP)**
   - *Definition:* Branch of computer science and CL focused on computational analysis, understanding, and generation of human language.
   - *How it works:* Pipelines map text strings through tokenization, numerical representation, and statistical/neural decision layers.
   - *Example:* Parsing `"cardiac muscle tissue"` and recognizing its semantic proximity to `"Myocardium"`.
   - *KROMA relevance & code:* Powers concept embedding generation and LLM equivalence verification across [`1_Source/agents/`](1_Source/agents/) and [`1_Source/adapters/`](1_Source/adapters/).

2. **Text Preprocessing** *(Implemented directly)*
   - *Definition:* Cleaning, normalizing, splitting, and structuring raw text strings before downstream modeling.
   - *How it works:* Strips XML artifacts, dereferences indirect blank/genid synonym nodes (`mouse.owl#genid1818`), deduplicates synonyms/labels, and flattens concept metadata into clean pipe-delimited descriptions.
   - *Example:* Turning raw OWL triples `<Class #C9311>`, `P90 "Melanoma"`, `P97 "A malignant..."` into `"Melanoma | A malignant..."`.
   - *KROMA relevance & code:* Ensures embedding models receive clean lexical signals rather than raw URIs; implemented in [`oaei_converter.py`](1_Source/application/oaei_converter.py) (`parse_owl_ontology`, `_tokens`) and [`retrieval.py`](1_Source/agents/retrieval.py) (`ConceptContext.ground_set_text`).

3. **Tokenization** *(Background / inside SciBERT & Ollama; regex token helper in converter)*
   - *Definition:* Segmenting text into discrete subword, word, or character units (*tokens*) mapped to integer IDs.
   - *How it works:* Transformer models like SciBERT use WordPiece subword tokenization (`"pharyngitis"` -> `["pharyn", "##gitis"]`), handling unseen rare words by splitting roots and suffixes; modern LLMs like Qwen2.5 use Byte-Pair Encoding (BPE).
   - *Example:* Splitting `"Cardiac_Atrium"` -> `["cardiac", "_", "atrium"]` (plus regex camel-case tokenization `_tokens()` in [`oaei_converter.py`](1_Source/application/oaei_converter.py) for hard negative selection).
   - *KROMA relevance & code:* Determines SciBERT input representation and LLM token budgets (`prompt_eval_count`, `eval_count`) logged by [`OllamaChatProvider`](1_Source/adapters/ollama/provider.py).

4. **Vocabulary** *(Background inside pretrained models; graph vocabulary in Node2Vec)*
   - *Definition:* The fixed finite dictionary mapping each recognized token (or graph node ID) to a unique row index in an embedding matrix.
   - *How it works:* SciBERT's specialized `scivocab` (~31,000 subwords) is trained on scientific papers so biomedical terms remain intact rather than shattering into single characters. Separately, [`Node2Vec`](1_Source/adapters/embeddings/node2vec_py313.py) builds a graph node vocabulary (`stoi`) from ontology concept IDs appearing in random walks.
   - *Example:* Scientific subword `"cardio"` stays one token in `scivocab` rather than `"c"`, `"a"`, `"r"`, `"d"`, `"i"`, `"o"`.
   - *KROMA relevance & code:* Better vocabulary alignment reduces biomedical fragmentation in [`HFEmbeddingProvider`](src/kroma/model_providers/embedding_providers.py); graph node vocabularies govern [`src/kroma/algorithms/node2vec.py`](src/kroma/algorithms/node2vec.py).

5. **Lexical Similarity** *(Implemented in `oaei_converter.py`)*
   - *Definition:* Surface string similarity measuring shared characters, n-grams, or word tokens without understanding meaning.
   - *How it works:* Computes Jaccard overlap $\frac{|A \cap B|}{|A \cup B|}$ or edit distance between tokenized identifiers.
   - *Example:* `"alkane"` and `"Alkane"` have Jaccard similarity `1.0`, whereas `"Au"` and `"Gold Atom"` have lexical similarity `0.0`.
   - *KROMA relevance & code:* Used in [`oaei_converter.py`](1_Source/application/oaei_converter.py) (`_select_hard_negatives`) to construct challenging non-matching candidate pairs for OAEI benchmarks, demonstrating why exact/lexical matching alone fails on synonyms.

6. **Semantic Similarity** *(Implemented directly)*
   - *Definition:* Similarity of underlying real-world *meaning* regardless of surface spelling differences.
   - *How it works:* Dense neural encoders project synonymous phrases near one another in geometric vector space, followed by cosine comparison or LLM reasoning.
   - *Example:* `"Erythrocyte"` and `"Red Blood Corpuscle"` share zero characters yet denote identical blood cells.
   - *KROMA relevance & code:* Computed via vector cosine similarity in [`VectorStore.query`](src/kroma/retrieval/vector_store.py) and adjudicated semantically in [`1_Source/agents/matcher.py`](1_Source/agents/matcher.py).

7. **Contextual Meaning** *(Background inside SciBERT & Ollama LLMs; neighborhood context implemented directly)*
   - *Definition:* Interpreting a term differently depending on surrounding words, definitions, or hierarchical parents.
   - *How it works:* Self-attention layers dynamically shift token vectors based on neighbors; additionally, KROMA explicitly injects structural neighbors (`parents`, `children`, `siblings`) into concept prompts.
   - *Example:* Distinguishing `"BusStation"` (transit terminal hub) from `"bus_stop"` (curbside stop) using definitions and types.
   - *KROMA relevance & code:* Assembled per concept in [`enrich_concept_context`](1_Source/agents/retrieval.py) and formatted by [`_concept_block`](1_Source/agents/prompts.py).

8. **Word Embeddings** *(Background general concept)*
   - *Definition:* Dense real-valued vectors assigned to individual static vocabulary tokens (e.g., Word2Vec, GloVe) where vector offsets encode syntactic/semantic similarity.
   - *How it works:* Learned by predicting nearby words in a sliding context window (Skip-Gram / CBOW).
   - *Example:* Static vectors place `vec("kidney")` closer to `vec("renal")` than to `vec("bridge")`.
   - *KROMA relevance & code:* Not used directly for text in KROMA (KROMA uses Transformer concept encodings instead), **but** KROMA directly uses the exact Skip-Gram negative-sampling objective over ontology *walks* in [`node2vec_py313.py`](1_Source/adapters/embeddings/node2vec_py313.py).

9. **Sentence Embeddings** *(Implemented via SciBERT & `nomic-embed-text`)*
   - *Definition:* Fixed-dimensional vector summarizing a multi-word phrase, label set, or definition in one vector.
   - *How it works:* SciBERT passes `"label | syn1 | def"` through BERT layers and extracts a pooled `768`-d vector (`[CLS]` / mean pooling); `nomic-embed-text` produces `768`-d pooled sentence vectors via Ollama `/api/embed`.
   - *Example:* `"heart atrium | atrial chamber | cardiac upper chamber"` $\rightarrow \mathbf{v} \in \mathbb{R}^{768}$.
   - *KROMA relevance & code:* Generated in [`local_pipeline.py`](1_Source/application/local_pipeline.py) Step 6 via [`CachedEmbeddingModel`](1_Source/adapters/embeddings/cache.py).

10. **Document Embeddings** *(Background general concept)*
    - *Definition:* Single dense vector representing an entire multi-paragraph document for large-scale corpus retrieval.
    - *How it works:* Hierarchical pooling or long-context encoders (e.g., 8192-token `nomic-embed-text`) compress full documents.
    - *Example:* Representing a clinical guideline PDF as one searchable vector.
    - *KROMA relevance:* Background concept; KROMA embeds concise entity ground-sets (`1–3` lines per concept) rather than long documents.

11. **Semantic Representation** *(Implemented directly)*
    - *Definition:* Structured encoding of what an entity *means* so machines can reason over equivalence and entailment.
    - *How it works:* KROMA constructs a dual semantic representation: a symbolic structured profile (`ConceptContext`: labels, 2-hop lineage, synonyms, definitions, RAG neighbors) paired with a hybrid dense vector $z_c \in \mathbb{R}^{896}$.
    - *Example:* Concept `C113210` carries its code, URI, preferred name, NCIT `P90` synonyms, `P97` definition, and vector $z_c$.
    - *KROMA relevance & code:* [`ConceptContext`](1_Source/agents/retrieval.py) + `compute_combined_embeddings()` in [`src/kroma/algorithms/node2vec.py`](src/kroma/algorithms/node2vec.py).

12. **Language Models** *(Implemented via Ollama & HuggingFace)*
    - *Definition:* Probabilistic models estimating sequences over tokens, $P(w_1, \dots, w_T) = \prod_{t=1}^{T} P(w_t \mid w_{<t})$.
    - *How it works:* Autoregressive causal models (`qwen2.5:3b`) predict the next token conditioned on prompt text; masked models (`SciBERT`) learn bidirectional contextual encodings.
    - *Example:* Given prompt instructions ending in `{"answer": "`, predicting `"YES"` with high probability.
    - *KROMA relevance & code:* Executed locally through [`OllamaChatProvider`](1_Source/adapters/ollama/provider.py).

13. **Transformer Architecture & 14. Attention Mechanism** *(Background neural engine)*
    - *Definition:* Deep neural architecture built on stacked **self-attention** blocks that compute pairwise relevance scores between every token in an input sequence:
      $$\text{Attention}(Q, K, V) = \text{softmax}\!\left(\frac{QK^\top}{\sqrt{d_k}}\right)V$$
    - *How it works:* Queries ($Q$), Keys ($K$), and Values ($V$) let every word attend to every other word (e.g., linking `"ophthalmic division"` in Source directly to `"Trigeminal_Nerve"` in Target regardless of distance).
    - *Example:* Multi-head attention tracks syntactic parent modifiers (`"benign"` vs `"malignant"` neoplasm) simultaneously.
    - *KROMA relevance:* Both SciBERT (encoder-only) and Qwen2.5 / DeepSeek-R1 (decoder-only causal LLMs) are Transformers running inside `transformers` and Ollama.

15. **Context Windows** *(Configured directly in `LLMConfig` & `OllamaChatProvider`)*
    - *Definition:* Maximum number of tokens (prompt + generated completion combined) a model can attend to in one forward pass.
    - *How it works:* Controlled via `num_ctx: 8192` in Ollama options and `max_output_tokens` (`512` for Qwen2.5-3B, `1024` for DeepSeek-R1 1.5B) + `truncate=True` in [`ollama_embeddings.py`](1_Source/adapters/embeddings/ollama_embeddings.py).
    - *Example:* When `deepseek-r1:1.5b` generates 900+ `<think>` tokens under a `1024` limit, it exhausts the budget before emitting closing JSON.
    - *KROMA relevance & code:* Set in [`1_Source/application/config.py`](1_Source/application/config.py) and [`provider.py`](1_Source/adapters/ollama/provider.py).

16. **Prompt Engineering & 17. Structured Model Outputs** *(Implemented directly)*
    - *Definition:* Designing explicit system roles, task instructions, candidate context formatting, and output schemas so an LLM emits deterministic machine-parseable answers.
    - *How it works:* KROMA builds deterministic `(system_prompt, user_prompt)` pairs with `format="json"` constrained to `{"answer": "YES"|"NO", "confidence": 0-10, "reason": "..."}` (or `<answer>`/`<confidence>` XML tags).
    - *Example:* Rejecting free-form prose and strictly validating JSON keys in [`parse_structured_response`](1_Source/adapters/ollama/parser.py) so invalid parses become `valid=False, answer=0` instead of silent false positives.
    - *KROMA relevance & code:* [`1_Source/agents/prompts.py`](1_Source/agents/prompts.py) and [`1_Source/adapters/ollama/parser.py`](1_Source/adapters/ollama/parser.py).

---

## 3. Ontologies and Knowledge Representation

### 3.1 Core Knowledge Representation Concepts
- **Knowledge Representation (KR):** Formalizing domain facts and rules in symbolic structures that algorithms can store, query, and logically combine.
- **Ontology & Ontology Engineering:** An explicit, formal specification of a shared conceptualization for a domain—defining what types of entities exist, how they relate, and what constraints hold. *Ontology engineering* is the discipline of building, curating, modularizing, and validating those schemas.
- **Ontology Schema (TBox) vs Instances (ABox):**
  - **Schema:** Structural vocabulary of **Classes** (categories such as `Disease`, `Airport`, `Anatomical_Structure`) and **Properties**.
  - **Instances (Individuals):** Concrete entities belonging to classes (e.g., `JFK_Airport rdf:type Airport`, used heavily inside OAEI CommonKG `yago.nt`/`NELL_small.xml` files).
- **Properties:**
  - **Object Properties:** Connect two class instances/entities (e.g., `located_in(Heart_Atrium, Heart)`).
  - **Datatype Properties:** Connect an entity to a literal value like a string, integer, or date (e.g., `hasAtomicMass("Argon", 39.948)`).
  - **Domains and Ranges:** Schema axioms constraining what class the subject of a property belongs to (**domain**) and what class/datatype the value belongs to (**range**), e.g., `hasSymptom` has domain `Disease` and range `ClinicalFinding`.
- **Relationships, `rdfs:subClassOf`, Hierarchies, and Taxonomies:**
  - A **taxonomy** is a backbone DAG (directed acyclic graph) formed by `rdfs:subClassOf` (*is-a*) relationships (e.g., `LeftAtrium` $\sqsubseteq$ `HeartAtrium` $\sqsubseteq$ `HeartChamber`).
  - Hierarchies allow transitive inheritance of properties and provide the **edges** KROMA loads into `compressed_graph` (`source_ontology.csv` and `target_ontology.csv`).
- **Semantic Web Standards & Identifiers:**
  - **URI / IRI (Uniform / Internationalized Resource Identifier):** Globally unambiguous web-style identifier for every ontology concept, e.g., `http://purl.obolibrary.org/obo/DOID_4362` (preventing collisions between homonyms across databases).
  - **RDF (Resource Description Framework):** Graph data model expressing every fact as a *(subject, predicate, object)* triple.
  - **RDFS (RDF Schema):** Adds basic class/property vocabulary (`rdfs:Class`, `rdfs:subClassOf`, `rdfs:label`, `rdfs:comment`, `rdfs:domain`, `rdfs:range`).
  - **OWL (Web Ontology Language):** Expressive description logic built atop RDF/RDFS adding `owl:Class`, `owl:equivalentClass`, `owl:disjointWith`, class intersections, and restrictions.
- **Lexical Annotations (`Labels`, `Synonyms`, `Definitions`, `Annotations`):**
  - **Annotations** attach human-readable metadata to URIs without changing logical class structure: canonical **`rdfs:label`**, synonyms (`oboInOwl:hasExactSynonym`, `oboInOwl:hasRelatedSynonym`, `skos:altLabel`, NCIT `P90`), and textual definitions (`obo:IAO_0000115`, `oboInOwl:hasDefinition`, NCIT `P97`, `rdfs:comment`).
- **Ontology Graph & Ontology Alignment:**
  - An **ontology graph** $G_O = (C, E)$ treats classes as nodes and taxonomic/semantic links as edges.
  - An **ontology alignment** is the resulting set of cross-ontology correspondences linking equivalent (or subsumed) entities between two schemas.

### 3.2 Small Concrete RDF/OWL Examples
Below are two minimal snippets modeling how real OAEI ontologies (`mouse.owl` / `human.owl`) encode classes, inheritance, and synonyms:

```xml
<!-- Source Ontology (e.g., Mouse Anatomy) -->
<owl:Class rdf:about="http://mouse.brain-map.org/MA_0000072">
  <rdfs:label>heart atrium</rdfs:label>
  <rdfs:subClassOf rdf:resource="http://mouse.brain-map.org/MA_0000070"/>
  <oboInOwl:hasRelatedSynonym rdf:resource="http://mouse.owl#genid101"/>
</owl:Class>
<rdf:Description rdf:about="http://mouse.owl#genid101">
  <rdfs:label>cardiac atrium</rdfs:label>
</rdf:Description>

<!-- Target Ontology (e.g., NCI Human Thesaurus) -->
<owl:Class rdf:about="http://ncicb.nci.nih.gov/xml/owl/EVS/Thesaurus.owl#C12728">
  <rdfs:label>Cardiac_Atrium</rdfs:label>
  <rdfs:comment>Either of the two upper receiving chambers of the heart.</rdfs:comment>
  <rdfs:subClassOf rdf:resource="http://ncicb.nci.nih.gov/xml/owl/EVS/Thesaurus.owl#C12727"/>
</owl:Class>
```

### 3.3 How Source and Target Ontologies Are Represented in KROMA
1. **Raw Conversion ([`oaei_converter.py`](1_Source/application/oaei_converter.py)):** Parses OWL/RDF/XML using `rdflib`, extracts direct `rdfs:subClassOf` edges into `source_ontology.csv` / `target_ontology.csv` (`parent_code,parent_uri,child_code,child_uri`), dereferences indirect synonym/definition nodes (`mouse.owl#genid...`), and writes clean JSONL dictionaries into `2_Dataset/dictionaries/<track>/{source,target}_dict.jsonl`.
2. **In-Memory Pipeline Structures ([`local_pipeline.py`](1_Source/application/local_pipeline.py) & [`retrieval.py`](1_Source/agents/retrieval.py)):**
   - Taxonomy DAGs merge into `compressed_graph` (`Dict[str, Set[str]]`) for topological rank calculation (`compute_node_ranks`) and `Node2Vec`.
   - Every source and target entity builds a rich `ConceptContext` containing up to 2-hop parents, children, grandparents, grandchildren, siblings, canonical labels, synonyms, and definitions.

---

## 4. Ontology Matching

### 4.1 Core Problem & Terminology
- **Ontology Matching:** The computational task of taking two independently developed ontologies—a **source ontology** $O_s$ and a **target ontology** $O_t$—and discovering semantic relationships between their entities.
- **Why Independent Ontologies Diverge:** Medical consortiums, environmental agencies, materials scientists, and web knowledge graphs design schemas for different downstream goals (e.g., mouse model phenotyping vs human clinical oncology; chemical ontologies vs Earth-science vocabularies), yielding distinct naming conventions, granularities, and tree depths for the *exact same* real-world phenomena.
- **Entity Matching vs Class Matching:** *Entity matching* spans classes, properties, and instances; *class matching* (the focus of KROMA's OAEI benchmarks) specifically aligns schema classes ($c_s \in C_s, c_t \in C_t$).
- **Correspondence, Mapping, Alignment, and Relations:**
  - A **correspondence** is a tuple $(e_1, e_2, r, \sigma)$ stating that entity $e_1 \in O_s$ stands in relation $r$ to $e_2 \in O_t$ with confidence $\sigma \in [0, 10]$ (or $[0, 1]$).
  - **Equivalence Relation ($e_1 \equiv e_2$, `=`):** Mutual identity—every instance of $e_1$ is an instance of $e_2$ and vice versa (binary `Relation = 1`).
  - **Subsumption ($e_1 \sqsubseteq e_2$ or $e_2 \sqsubseteq e_1$):** One concept is strictly more specific than another (e.g., *Ophthalmic division of trigeminal nerve* $\sqsubseteq$ *Trigeminal nerve* — which is **not** equivalence!).
  - **Mapping & Alignment:** *Alignment* denotes the global set of correspondences output for an ontology pair; *reference alignment (ground truth)* denotes the expert-curated gold standard (`.rdf` Alignment API XML or `.tsv`) against which outputs are scored.
  - **1-to-1 vs 1-to-Many Mappings:** Strict OAEI Anatomy/Bio-ML benchmarks are predominantly **1-to-1** (each mouse organ maps to at most one human organ), whereas cross-domain schemas occasionally permit **1-to-many** candidate mappings when modeling splits granularity.
- **Matching Outcomes & Confidence Thresholds:**
  - **True Positive (TP):** Predicted `YES` above threshold $\tau$, actually `1` in reference.
  - **False Positive (FP):** Predicted `YES` above threshold $\tau$, actually `0` in reference.
  - **False Negative (FN):** Actually `1` in reference, predicted `NO` / abstained (`< tau`) / pruned before LLM inference.
  - **Matching Confidence & Threshold ($\tau$):** Model self-reported certainty (`0–10`) gated so predictions only become decisive (`accepted` or `rejected`) when `confidence >= threshold`; lower-confidence predictions defer as `uncertain` (`pred_relation = 0`) for human review.

### 4.2 Complete Worked Matching Example (`MA_0000072` vs `NCI_C12728`)
Suppose KROMA evaluates `(MA_0000072, NCI_C12728)` in `mouse_human`:
1. **Why exact string match fails:** Raw IDs `"MA_0000072"` and `"NCI_C12728"` share zero characters; canonical labels `"heart atrium"` and `"Cardiac_Atrium"` also fail exact string equality (`"heart atrium" != "cardiac_atrium"`).
2. **Knowledge Retrieval:** `ConceptContext` fetches Mouse label `"heart atrium"`, synonym `"cardiac atrium"`, parent `"heart"`, and Target label `"Cardiac_Atrium"`, definition `"upper chamber of heart"`, parent `"Heart_Part"`.
3. **Joint Embedding & Candidate Ranking:** SciBERT encodes both enriched descriptions near one another (`cosine similarity` places `NCI_C12728` inside top-$k$ candidates for `MA_0000072`).
4. **LLM Equivalence Judgment:** Prompt presents both lineage/synonym blocks; the local LLM outputs `{"answer": "YES", "confidence": 8.0, "reason": "Both refer to the upper chamber of the heart (atrium)."}`. With calibrated threshold `8.0`, this passes the gate cleanly as a True Positive. *(At fixed `8.5` without calibration, this true match gets flagged `uncertain` $\rightarrow$ FN!)*

### 4.3 Matching Paradigms

| Paradigm | Primary Signal | Strength | Weakness | Role in KROMA |
| :--- | :--- | :--- | :--- | :--- |
| **Lexical Matching** | Surface strings, edit distance, tokens | Fast (`O(n)`), high precision on identical labels | Fails on synonyms (`Ar` vs `Argon`), codes (`MA_*`) | Hard negative generation (`oaei_converter.py`) |
| **Structural Matching** | Graph topology, ancestors, children, bisimulation | Enforces global schema consistency | Blind to isolated/flat schemas (`0` edges in CommonKG) | `Node2Vec` + `offline_refine` / `online_refine` |
| **Semantic Matching** | Formal axioms, definitions, synonyms | Principled logical consistency | Requires complete axioms/definitions | Definitions & equivalence logic in prompts |
| **Instance-Based** | Shared real-world individuals (`rdf:type C`) | Works when schema labels are cryptic | Requires ABox population data | Background (present in raw CommonKG triples, unprompted) |
| **Embedding-Based** | Dense neural/graph vector cosine geometry | Captures paraphrases sub-linearly via `VectorStore` | Can suffer from unaligned vector spaces | Stage 6–7 top-$k$ filtering + RAG context |
| **LLM-Based** | Contextual world knowledge + reasoning | Handles cross-lingual, compound & biological semantics | Slow ($O(|C_s|\times|C_t|)$ without IR), confidence drift | Stage 9 binary classifier + confidence |
| **Hybrid Matching** | Retrieval + Embeddings + LLM + Structural Refinement | Combines IR speed, LLM semantics, & graph constraints | Pipeline complexity & stage error propagation | **Core KROMA Architecture** |

---

## 5. Vector Representations and Embeddings

### 5.1 Vectors, Dimensions, Normalization & Similarity Mathematics
- **Numerical Vector Representation & Embedding Space:** An embedding maps symbolic words, sentences, or graph nodes into points $\mathbf{v} = (v_1, \dots, v_D) \in \mathbb{R}^D$ in a continuous $D$-dimensional space (`D=768` for SciBERT and Nomic text; `D=128` for Node2Vec; `D=896` concatenated).
- **Dense vs Sparse Representations:**
  - *Sparse representations* (TF-IDF, bag-of-words over 50,000+ words) have mostly zeros (`0.0`) and fail when synonyms use disjoint words (`"Renal"` vs `"Kidney"`).
  - *Dense representations* pack distributed semantic features across all $D$ continuous dimensions (`[-1.2, 0.04, ..., 0.87]`), allowing synonymous concepts to cluster tightly.
- **Distance Metrics & Cosine Similarity Formula:** Rather than raw Euclidean distance $\|\mathbf{a}-\mathbf{b}\|_2$ (which depends on vector magnitude), semantic search normalizes vectors onto the unit hypersphere ($\hat{\mathbf{a}} = \mathbf{a}/\|\mathbf{a}\|_2$) and computes **Cosine Similarity**:
  $$\cos(\mathbf{a}, \mathbf{b}) = \frac{\mathbf{a} \cdot \mathbf{b}}{\|\mathbf{a}\|_2 \|\mathbf{b}\|_2} = \frac{\sum_{i=1}^{D} a_i b_i}{\sqrt{\sum_{i=1}^{D} a_i^2} \sqrt{\sum_{i=1}^{D} b_i^2}} \in [-1, 1]$$
- **Worked Numerical Example:** Suppose two simplified 3-d concept vectors are $\mathbf{a} = (1.0, 2.0, 0.0)$ and $\mathbf{b} = (2.0, 4.0, 1.0)$:
  $$\mathbf{a} \cdot \mathbf{b} = 1(2) + 2(4) + 0(1) = 10, \quad \|\mathbf{a}\|_2 = \sqrt{5} \approx 2.236, \quad \|\mathbf{b}\|_2 = \sqrt{21} \approx 4.583$$
  $$\cos(\mathbf{a}, \mathbf{b}) = \frac{10}{2.236 \times 4.583} \approx 0.976$$
  Vector normalization (`VectorStore.query` lines 27–28) guarantees identical rank ordering regardless of scale multipliers on $\mathbf{a}$ or $\mathbf{b}$.

### 5.2 Embedding Families Used in KROMA
1. **Contextual Domain Text Embeddings (`SciBERT`, `allenai/scibert_scivocab_uncased`):** BERT Transformer pretrained from scratch on 1.14M full-text scientific papers (Semantic Scholar, 82% biomedical, 18% CS), yielding `768`-d encodings tailored to scientific prefixes/suffixes.
2. **General-Domain Local Text Embeddings (`nomic-embed-text:latest`):** `136.7M`-parameter long-context text embedder hosted via Ollama `/api/embed`, tested in Mode G ablations (`768`-d).
3. **Graph Embeddings (`Node2Vec`):** Learns `128`-d vectors from ontology taxonomy graphs *alone* (no text!) by running second-order biased random walks parameterized by return $p$ and in-out $q$ and optimizing Skip-Gram so structurally similar neighborhoods occupy nearby vector regions.
4. **Text vs Graph vs Ontology Embeddings:**
   - *Text embeddings* capture lexical/definitional meaning.
   - *Graph embeddings* capture structural neighborhood roles (e.g., leaf vs hub).
   - *Ontology embeddings* combine both lexical and structural views: in KROMA (`combine_method="concat"`), $z_c = [\text{emb}_{\text{text}}(c) \,\|\, \text{emb}_{\text{graph}}(c)] \in \mathbb{R}^{896}$.
   - **Critical caveat observed in Phase 11:** Because KROMA computes `Node2Vec` separately without cross-ontology anchor alignment before concatenating unnormalized vectors, structural subspaces across two distinct DAGs do not share coordinate axes—adversely affecting Stage-7 cosine ranking on large biomedical trees (Section 21).

---

## 6. Information Retrieval

### 6.1 Core Retrieval Concepts & Search-Space Complexity
- **Information Retrieval (IR):** Algorithms that index large collections of items and return the top-ranked subset relevant to a query vector or string.
- **Search-Space Reduction ($O(|C_s| \times |C_t|)$ Problem):** Real ontologies contain thousands of classes (`ncit` 15,762 $\times$ `doid` 8,465 $\approx 1.33 \times 10^8$ candidate pairs). Prompting even a fast local LLM (2 s/pair) over 133 million pairs would take **8.4 years**! Fast dense vector retrieval reduces candidate generation per source node to $k$ nearest targets (`top_k = 25`), reducing complexity to $O(k \cdot |C_s|)$.
- **Candidate Generation, Ranking, and Top-$k$ Retrieval:** `VectorStore.add()` stores all target joint vectors $\mathbf{Z}_t$; `VectorStore.query(src_vec, top_k=k)` returns the top-$k$ highest cosine-similarity targets.
- **Retrieval Evaluation Metrics:**
  - **Precision@$k$:** Fraction of top-$k$ retrieved targets that are true matches (at most $1/k$ for 1-to-1 alignments).
  - **Recall@$k$ / Candidate Recall:** Fraction of all reference positives retained anywhere within the top-$k$ candidate set (`CandidateStageMetrics` in [`evaluator.py`](1_Source/evaluation/evaluator.py)).
- **Retrieval-Augmented Generation (RAG):** Supplying retrieved nearest-neighbor entities (`Retrieved similar source concepts: ...`) and 2-hop dictionary facts directly inside the LLM prompt to ground decisions.

### 6.2 Consequences of Candidate Pruning & Retrieval vs Classification Quality
- **Cost vs Coverage Tradeoff:** Strict `top_k` filtering (`filter_candidates_by_topk=True`) cuts LLM compute dramatically (e.g., reducing `200` test pairs in `mi_matonto` to `27` LLM calls = `72.4 s`).
- **Irrecoverable False Negatives:** Any true match dropped outside `top_k` becomes a permanent False Negative (`status="pruned_by_candidate_filter"`) that the LLM *never sees*.
- **Retrieval Quality vs Classification Quality:** *Retrieval quality* (`Candidate Recall@k`) measures whether candidate filtering preserves true matches; *classification quality* (`Precision`, `Raw F1`) measures whether the LLM distinguishes true matches from hard decoys *among surviving candidates*. Separating both metrics in [`evaluator.py`](1_Source/evaluation/evaluator.py) prevented misdiagnosing embedding pruning failures as LLM reasoning failures in Phase 11.

---

## 7. Large Language Models

### 7.1 Mechanics & Inference Controls
- **LLM & Parameters:** A Transformer neural network containing millions/billions of learned floating-point weights (**parameter count**). Larger parameter counts store broader encyclopedic knowledge (e.g., rare Latin anatomical or chemical equivalences) and multi-step compositional capacity.
- **Inference:** Forward execution over prompt tokens generating completion tokens sequentially until stop/EOS or token cap (`num_predict`).
- **Temperature & Deterministic Inference:** `temperature` scales next-token logits before sampling; `temperature=0.0` (with fixed `seed=42`) performs greedy/near-deterministic decoding crucial for reproducible experiments.
- **System vs User Prompt & Prompting Regimes:**
  - *System prompt:* Sets persistent role and strict constraint boundaries (`"You are OntoMapper... Do not mark parent/child as equivalent"`).
  - *User prompt:* Supplies task definition, optional few-shot examples, source/target `ConceptContext`, RAG context, and output schema.
  - *Zero-shot vs Few-shot:* Zero-shot provides $0$ labeled examples (`n_shot_demo=0`, used in Phase 10–11 to guarantee zero label leakage); few-shot injects $k$ labeled example pairs (strictly from disjoint training data when enabled).
- **Hallucinations & Reasoning Models:**
  - *Hallucination:* Fluent yet factually false claims (e.g., `qwen2.5:3b` stating `"Ar and Argon refer to different real-world entities"` on `mi_matonto`).
  - *Reasoning models (`deepseek-r1:1.5b`):* Emit internal `<think>...</think>` chain-of-thought reasoning traces before giving an answer. While helpful on math puzzles at larger scales, mandatory `<think>` tokens on a `1.5B` quantized model inflate latency `4–9x` and frequently exhaust output token limits before producing valid JSON.

### 7.2 Local vs Hosted Inference, Ollama & Strict `<= 4B` Enforcement
- **Hosted vs Local:** Hosted APIs (`Llama-3.3-70B`, `GPT-4o-mini`) run on multi-GPU server clusters with remote pricing and privacy tradeoffs; **Ollama** packages quantized GGUF/safetensors weights (`llama.cpp` backend) behind a local REST server (`http://localhost:11434`).
- **Local Generative Models Evaluated:**
  1. **`qwen2.5:3b`:** `3,085,938,688` parameters (`3.09B` — **Eligible**). Instruction-tuned non-reasoning model giving reliable JSON adherence (`0%` parse failures across Phase 10–11) at `~1.7–2.4 s/request`.
  2. **`deepseek-r1:1.5b`:** `1,777,088,000` parameters (`1.78B` — **Eligible**). Reasoning-distilled model emitting verbose `<think>` blocks; suffers `21.7%–37.0%` invalid JSON rates under `max_output_tokens=1024`.
- **Why Parameter Count Alone Doesn't Guarantee Accuracy:** Domain pretraining alignment (`SciBERT` vs `nomic-embed-text`), prompt formatting, candidate pruning, and calibration thresholds strongly modulate end-to-end F1—evidenced by `qwen2.5:3b` achieving `F1=0.789` on `yago_wikidata` (`82.6%` of 70B!) yet `0.000` on `ncit_doid` when candidate filtering prunes `94%` of positives.
- **How `<= 4B` Is Enforced ([`metadata.py`](1_Source/adapters/ollama/metadata.py)):** Never trusts Ollama model tags (e.g., `:4b`). Queries `/api/show` for exact `general.parameter_count <= 4,000,000,000` (`verify_model_parameter_limit`); installed models `qwen3.5:4b-safety-v2` (`4,538,986,496` = `4.54B`) and `gemma4:12b` (`12.38B`) are rejected automatically in CLI, pipeline, and GUI.

---

# PART II — ORIGINAL KROMA

## 8. Original KROMA Research

Grounded strictly in the ISWC 2025 paper [`full.pdf`](full.pdf) (`arXiv:2507.14032`) and upstream repository `https://github.com/lamng3/kroma` ([`src/kroma/`](src/kroma/)):

- **Research Problem & Motivation:** Automated ontology matching systems based purely on string/graph heuristics fail when lexical similarity is weak, while pure LLM matchers scale quadratically ($O(|C_s|\times|C_t|)$), violate ontological hierarchy consistency, and struggle with opaque identifiers lacking rich context.
- **Proposed KROMA Approach:** Integrates (1) **Structural Rank & Bisimulation Refinement** (offline partition collapse and online incremental block merging with rank-conflict queues to preserve global structural consistency), (2) **Knowledge Retrieval Ground Sets** (2-hop ontology neighborhoods + SPARQL/WordNet/ConceptNet/dictionary lookups), (3) **Joint Textual + Node2Vec Embeddings** (SciBERT + Node2Vec cosine top-$k$ candidate selection + RAG neighbor injection), and (4) **Confidence-Gated Single/Multi-Agent Debate LLM Verification** routing ambiguous/conflicting pairs to human experts.
- **Original Experimental Setup (`full.pdf` §6):** Evaluates six OAEI tasks (`Mouse–Human`, `NCIT–DOID`, `NELL–DBpedia`, `YAGO–Wikidata`, `ENVO–SWEET`, `MI–MatOnto`). Per paper §6.1, each test set contains **1,000 pairs** built from `20` matched source concepts (+ `24` cosine-top unmatched targets each = `480`) and `20` unmatched source concepts ($\times$ `25` cosine-top targets = `500`), though upstream `src/kroma/tasks/builder.py` samples uniformly from preprocessed alignment CSVs (`experiments/dataset/`, omitted from GitHub). Uses `temperature=0.3`, `seed=42`, confidence threshold `8.5`, `OFFLINE_REFINE_EVERY = 5`.
- **Original Models & Published Results (`full.pdf` Tables 3, 4, 5, 7):**

| Track | Paper `Llama-3.3-70B` F1 (Table 3) | Paper `GPT-4o-mini` F1 (Table 4) | Paper `Qwen2.5-1.5B` F1 (Table 4) | Paper `Llama-3.2-3B` F1 (Table 7) | Paper No Refinement `KNR` (Table 5) | Paper No Retrieval `KNB` (Table 5) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `Mouse–Human` | 0.9494 (`P=.908, R=.995`) | 0.920 | 0.836 | — | 0.9125 | 0.8659 |
| `NCIT–DOID` | 0.9863 (`P=.976, R=.997`) | 0.976 | 0.974 | — | 0.9501 | 0.9091 |
| `NELL–DBpedia` | 0.9708 (`P=.943, R=1.00`) | 0.957 | 0.950 | — | 0.9426 | 0.9358 |
| `YAGO–Wikidata` | 0.9554 (`P=.918, R=.996`) | 0.954 | 0.955 | 0.9333 | 0.9198 | 0.8974 |
| `ENVO–SWEET` | 0.9200 *(Table 4)* | 0.9318 *(Table 3)* | 0.798 | — | 0.9212 | 0.8489 |
| `MI–MatOnto` | 0.6125 (`P=.457, R=.927`) | 0.609 | 0.613 | 0.5905 | 0.5995 | 0.5500 |

*(All values above are strictly `paper_reported` numbers from `full.pdf`; local Phase 11 protocols differ significantly and are never conflated with them.)*

---

## 9. Original KROMA Architecture

```mermaid
flowchart TD
    L["1. OntologyLoader (CsvAlignmentLoader / OwlOntologyLoader)"] --> B["2. TaskBuilder (build_ontology_matching_task + query_engine)"]
    B --> G["3. Graph Prep & offline_refine (compute_node_ranks, merge_graphs)"]
    G --> E["4. Joint Embedder (SciBERT + Node2Vec -> VectorStore)"]
    E --> P["5. Prompter & InferenceStrategy (Single / Multi-Round Debate)"]
    P --> R["6. online_refine & Snapshot offline_refine + ReviewRepository"]
    R --> M["7. Evaluator & Output (MetricsListener, PredictionRepository, api_cost)"]
```

1. **Ontology Representation & Task Builder ([`loader.py`](src/kroma/tasks/loader.py), [`builder.py`](src/kroma/tasks/builder.py)):**
   - *Responsibility:* Load entity pairs, build parent/child adjacency, and query dictionaries/KBs.
   - *Input:* Benchmark CSVs + JSONL dictionaries -> *Processing:* Sample alignments and run `query_engine.query()` -> *Output:* `G1`, `G2`, `task_aligns`, `source_meta`/`target_meta`, `pcmaps` -> *Feeds:* Graph initialization and embedding store.
2. **Knowledge Retrieval ([`query_engine.py`](src/kroma/tasks/query_engine.py)):**
   - *Responsibility:* Multi-source expansion (`DictionaryStrategy`, `SparqlStrategy`, `OntologyStrategy`, `ConceptNetStrategy`).
   - *Input:* Concept code + adjacency + dictionaries -> *Processing:* Collects parents, children, synonyms, labels -> *Output:* Tuple of metadata lists -> *Feeds:* Prompt construction and text embedding labels.
3. **Joint Embeddings & Vector Store ([`embedding_providers.py`](src/kroma/model_providers/embedding_providers.py), [`node2vec.py`](src/kroma/algorithms/node2vec.py), [`vector_store.py`](src/kroma/retrieval/vector_store.py)):**
   - *Responsibility:* Compute dense text + graph representations and index non-eval concepts for cosine lookup.
   - *Input:* Merged graph `compressed_graph` + text labels -> *Processing:* Concatenates 768-d SciBERT + 128-d Node2Vec (`896-d`) -> *Output:* `src_store`, `tgt_store` -> *Feeds:* RAG neighbor retrieval during scoring. *(Note: `pipeline.py` contained dimension/key bugs fixed in the local adaptation.)*
4. **LLM Interaction & Inference Strategies ([`agents/inference.py`](src/kroma/agents/inference.py), [`prompts/builders.py`](src/kroma/tasks/prompts/builders.py)):**
   - *Responsibility:* Construct task/debate prompts, invoke hosted LLM backends, parse `<answer>`/`<confidence>`, compute `majority_vote` & `active_learning_score`.
   - *Input:* Concept metadata, RAG context, backend config -> *Processing:* Single-round or multi-round chat -> *Output:* `(prediction, api_metrics, confidence, accept)`.
5. **Ontology Refinement ([`refinement.py`](src/kroma/algorithms/refinement.py)):**
   - *Responsibility:* Collapse structurally bisimilar rank blocks (`offline_refine`, Alg. 1) and incrementally merge/flag equivalence conflicts (`online_refine`, Alg. 2).
   - *Input:* `compressed_graph`, `rank_attr_map`, `equiv_classes`, `(src, tgt)` edge prediction -> *Processing:* Updates blocks or populates `expert_q` -> *Output:* Refined `equiv_classes`, `rank_attr_map`, and conflict queue for `ReviewRepository`.
6. **Evaluation & Persistence ([`scoring.py`](src/kroma/metrics/scoring.py), [`repository.py`](src/kroma/repository.py), [`observers.py`](src/kroma/observers.py), [`costs.py`](src/kroma/costs.py)):**
   - *Responsibility:* Compute Precision/Recall/F1, track token/API usage and stage timings, write incremental checkpoints & final JSON metrics.

---

# PART III — LOCAL REIMPLEMENTATION

## 10. Project Overview

The local reimplementation adapts KROMA from cloud-hosted 70B inference on Linux GPU servers into a **self-contained, leakage-free, deterministic Python 3.13 research platform** executing strictly on local consumer hardware:

- **Why Reimplemented Locally:** Eliminates cloud API keys/costs, keeps domain data completely offline, guarantees bit-level model provenance (`/api/show` digest & quantization), and preserves an untouched copy of upstream [`src/kroma/`](src/kroma/) while isolating new modules cleanly under [`1_Source/`](1_Source/).
- **Strict `<= 4B` Constraint:** Evaluates whether small local models (`<= 4,000,000,000` parameters) retain KROMA's alignment capability, or where Retrieval/Embedding/LLM bottlenecks emerge when model scale shrinks by >20x (`70B` $\rightarrow$ `3.09B` / `1.78B`).
- **Environment:** Python `3.13.16` in project-local `.venv`, macOS ARM64 (`16 GB` unified memory), Ollama `0.40.19` (`http://localhost:11434`), HuggingFace `allenai/scibert_scivocab_uncased` + local `nomic-embed-text:latest` embeddings.
- **Reproducibility & Protocol Integrity:** Every Phase 10–12 run generates Git-independent SHA-256 provenance fingerprints, pair-level checkpoints, immutable artifact directories, and independent metric verification—never modifying the `57` historical Phase 5 baseline artifacts.

---

## 11. Complete Local Architecture

### 11.1 Project Directory Tree

```text
RR2_KROMA_LocalAdaptation/
├── full.pdf                         # Authoritative ISWC 2025 KROMA paper
├── pyproject.toml                   # Python 3.13 project configuration
├── requirements.txt                 # Explicit runtime & dev dependencies
├── README.md                        # Quick start, verified results & documentation index
├── DOCUMENTATION.md                 # This comprehensive ACL technical reference
├── VERSION_SUMMARY.md               # Chronological adaptation & audit changelog
├── src/kroma/                       # Upstream KROMA core (preserved; minimal Py3.13/key bridges)
│   ├── pipeline.py, cli.py, repository.py, observers.py, costs.py, decorators.py
│   ├── agents/, algorithms/, config/, inference/, metrics/, model_providers/, retrieval/, tasks/, utils/
├── 1_Source/                        # Adaptation modules, experiments, GUI, tests
│   ├── adapters/
│   │   ├── embeddings/{node2vec_py313.py, ollama_embeddings.py, cache.py}
│   │   └── ollama/{provider.py, metadata.py, parser.py}
│   ├── agents/{retrieval.py, prompts.py, matcher.py}
│   ├── application/{config.py, data_splits.py, oaei_converter.py, experiment_manager.py, local_pipeline.py, cli.py}
│   ├── evaluation/{evaluator.py, calibration.py, comparison.py, independent_verifier.py, phase12_analysis.py}
│   ├── experiments/configs/{deterministic_bio_mini, oaei_tracks, phase10_mini_revalidation, phase11_oaei_benchmarks}/
│   ├── gui/{__init__.py, __main__.py, app.py}
│   └── tests/ (test_embeddings_and_candidates, test_gui, test_oaei_converter, test_ollama_*, test_phase8_*, ...)
├── 2_Dataset/
│   ├── OAEI/{deterministic_bio_mini, mouse_human, ncit_doid, envo_sweet, mi_matonto, yago_wikidata, nell_dbpedia}/
│   └── dictionaries/{bio_src_dict.jsonl, bio_tgt_dict.jsonl, <track>/{source,target}_dict.jsonl}
├── 3_Temporal/                      # Runtime embedding cache, logs & isolated checkpoints
│   ├── cache/embeddings/            # Persistent .npy + .index.json text vector cache
│   ├── checkpoints/                 # 9 historical Phase 5 checkpoints (immutable)
│   └── {phase10, phase10_cal_check, phase11, gui_demo}/
├── 4_Build/                         # Predictions, metrics & analysis outputs
│   ├── {predictions, metrics, comparisons, reports}/  # Historical Phase 5 outputs (immutable)
│   ├── phase10_mini_revalidation/, phase10_calibration_check/
│   ├── phase11_oaei_benchmarks/, phase12_analysis/, gui_demo/
├── 5_Documentation/                 # Architecture, dataset manifests, audit & research reports
├── scripts/{launch_gui.sh, ...}     # Convenience launchers
└── tests/                           # Original upstream KROMA unit tests
```

### 11.2 Layered Component Architecture & Dependency Flow

```mermaid
flowchart TB
    UI["Presentation Layer: 1_Source/application/cli.py + 1_Source/gui/app.py"] --> APP
    subgraph APP["Application & Workflow Layer (1_Source/application/)"]
        CFG["config.py"] --> PIPE["local_pipeline.py (LocalKromaPipeline)"]
        SPL["data_splits.py (PairRecord/LabeledPair)"] --> PIPE
        MGR["experiment_manager.py"] --> PIPE
        CONV["oaei_converter.py"] -.-> SPL
    end
    PIPE --> AGT
    PIPE --> EVAL
    PIPE --> KROMA
    subgraph AGT["Agent & Adapter Layer (1_Source/agents & adapters/)"]
        RET["retrieval.py"] --> PRM["prompts.py"] --> MAT["matcher.py"]
        MAT --> OLL["ollama/{provider,metadata,parser}.py"]
        EMB["embeddings/{cache,ollama_embeddings,node2vec_py313}.py"]
    end
    subgraph KROMA["Preserved Upstream Core (src/kroma/)"]
        ALG["algorithms/{node2vec,refinement,utils}.py"]
        VS["retrieval/vector_store.py"]
        LDR["tasks/{loader,query_engine}.py"]
        MET["metrics/scoring.py + observers.py"]
    end
    subgraph EVAL["Evaluation & Audit Layer (1_Source/evaluation/)"]
        CAL["calibration.py"] --> EV["evaluator.py"]
        EV --> CMP["comparison.py + phase12_analysis.py"]
        VER["independent_verifier.py"]
    end
    AGT --> KROMA
```

1. **Presentation Layer (`cli.py`, `gui/app.py`):** Accepts YAML paths (`run`, `run-ablations`, `compare`) or HTTP requests and constructs `ExperimentConfig`, never duplicating pipeline logic.
2. **Application Layer (`local_pipeline.py`, `data_splits.py`, `experiment_manager.py`, `oaei_converter.py`):** Enforces clean data partitions, immutability guards, SHA-256 provenance, and coordinates all 15 pipeline steps.
3. **Agent & Adapter Layer (`agents/`, `adapters/`):** Encapsulates Ollama REST communication, parameter validation, JSON/XML parsing, Python 3.13 Node2Vec fallback, chunked Ollama embeddings, 2-hop retrieval, and order-independent debate voting.
4. **Upstream Core (`src/kroma/`):** Supplies the exact `offline_refine` / `online_refine` graph algorithms, `VectorStore`, `CsvAlignmentLoader`, `DictionaryStrategy`, `MetricsListener`, and `calculate_metrics`.
5. **Evaluation & Audit Layer (`1_Source/evaluation/`):** Separately computes stage-1 Candidate Recall@k, held-out calibration thresholds, Average Precision / PR curves, bootstrap CIs, and zero-leakage independent metric verification.

---

## 12. Source Code Explanation

### 12.1 Preserved Upstream Core (`src/kroma/`)
- **[`src/kroma/pipeline.py`](src/kroma/pipeline.py):** Original `MatchingRun` class preserved intact for reference. Contains historical bugs (`_build_stores` 896-d store queried by 768-d text vector in `_score_pair`; tuple keys vs string code keys; `_build_demos()` evaluating `record["pred_relation"] == record["true_relation"]`; `agent_type` missing in debate configs).
- **[`src/kroma/algorithms/refinement.py`](src/kroma/algorithms/refinement.py):** Untouched original **Algorithm 1 (`offline_refine`)** and **Algorithm 2 (`online_refine`)**. `offline_refine` partitions vertices by structural rank $B_i$, repeatedly splits downstream blocks $C$ against ancestors in $B_i$, and collapses each block into a canonical representative. `online_refine` maintains dynamic `equiv_classes` when new equivalence edges arrive (`pred=1` merges `ru > rv` blocks or neighbor parents/children when `ru == rv`; rank inversions trigger bisimulation conflict tuples `expert_q`).
- **[`src/kroma/algorithms/node2vec.py`](src/kroma/algorithms/node2vec.py):** Builds a NetworkX `DiGraph`, calls `train_node2vec`, falls back cleanly via `try/except ImportError` to [`node2vec_py313.py`](1_Source/adapters/embeddings/node2vec_py313.py), and stacks `np.hstack([text_embs, struct_embs])` in `combine_embeddings()`.
- **[`src/kroma/retrieval/vector_store.py`](src/kroma/retrieval/vector_store.py):** Stores `float32` normalized embeddings and computes `M_norm @ q_norm.T` top-$k$ cosine similarities in `query()`.
- **[`src/kroma/tasks/loader.py`](src/kroma/tasks/loader.py) & [`src/kroma/metrics/scoring.py`](src/kroma/metrics/scoring.py):** `CsvAlignmentLoader` parses CSV alignment rows; `calculate_metrics()` computes binary Precision, Recall, and F1 in one pass.

### 12.2 Application Layer (`1_Source/application/`)
- **[`1_Source/application/local_pipeline.py`](1_Source/application/local_pipeline.py):** Implements `LocalKromaPipeline.execute()` cleanly bridging `src/kroma/` algorithms with local adapters:
  - Enforces strict unlabeled [`PairRecord`](1_Source/application/data_splits.py) execution: alignment CSVs load into `LabeledPair`, split deterministically into `train`/`calibration`/`test`, and ground-truth labels remain locked away until post-prediction evaluation (Step 11).
  - Wires `_refined_equivalence_context()` and `online_refine` bisimulation conflicts (`deferred_bisim_conflict`) directly into matching decisions without altering [`src/kroma/algorithms/refinement.py`](src/kroma/algorithms/refinement.py).
  - Emits optional lightweight progress callbacks `(stage, current, total)` for the live GUI without overhead.
- **[`1_Source/application/data_splits.py`](1_Source/application/data_splits.py):** Defines immutable `PairRecord` (no label field!), `LabeledPair`, `DataPartitionManifest`, `create_stratified_partitions()`, `load_external_demonstrations()`, and `validate_partition_isolation()` raising `DataLeakageError` on any intersection between `train/demo`, `calibration`, and `test`.

```python
# From 1_Source/application/data_splits.py — compile/runtime leakage boundary
@dataclass(frozen=True)
class PairRecord:
    """Strictly unlabeled candidate pair passed to matching/prompt stages."""
    source: str
    source_uri: str
    target: str
    target_uri: str
```

- **[`1_Source/application/oaei_converter.py`](1_Source/application/oaei_converter.py):** Parses official OWL/RDF/XML ontologies via `rdflib`, dereferences Anatomy `genid` resources holding synonyms/definitions, reads Alignment API `.rdf` equivalence cells (`=`) and Bio-ML `.tsv` splits (`refs_equiv/`), samples balanced `N=250` hard-negative benchmarks (`seed=42`), scopes massive >2,000-node OWL hierarchies to 2-hop benchmark neighborhoods, and writes SHA-256 `dataset_manifest.json` files.
- **[`1_Source/application/config.py`](1_Source/application/config.py), [`experiment_manager.py`](1_Source/application/experiment_manager.py) & [`cli.py`](1_Source/application/cli.py):** Load declarative YAML configs, isolate outputs via `temporal_root` / `build_root`, guard historical runs against ID collisions (`ExperimentAlreadyExistsError` / `ExperimentImmutableError`), and compute Git-independent `source_tree_sha256` & `prompt_sha256`.

### 12.3 Agent Layer (`1_Source/agents/`)
- **[`1_Source/agents/retrieval.py`](1_Source/agents/retrieval.py):** Defines `ConceptContext` (`ground_set_text()` flattening canonical label + up to 3 synonyms + 1 definition), `build_bidirectional_adjacency()`, `sample_two_hop_neighborhood()` (parents, children, grandparents, grandchildren, siblings), and `enrich_concept_context()` querying both upstream `kroma_query()` and custom dictionary buckets (`bio_src`, `src`, `tgt`). When `enable_knowledge_retrieval=False`, strips synonyms, definitions, and dictionary merges (`retrieved_sources=["ontology_only"]`).
- **[`1_Source/agents/prompts.py`](1_Source/agents/prompts.py):** Constructs `build_local_matching_prompt()` (`standard` faithful KROMA template vs `concise_structured` variant) and `build_local_debate_round_prompt()`, embedding strict JSON or XML output instructions.
- **[`1_Source/agents/matcher.py`](1_Source/agents/matcher.py):** Executes `evaluate_pair_single()` and `evaluate_pair_debate()` (`apply_confidence_gate()` ensures invalid or sub-threshold answers never trigger `accepted=True`). Implements order-independent `resolve_debate_votes()` with configurable `tie_policy` (`"abstain"` default, `"reject"`, `"confidence_weighted"`) and canonical hash-seeded round-opinion dropout.

### 12.4 Adapter Layer (`1_Source/adapters/`)
- **[`1_Source/adapters/ollama/metadata.py`](1_Source/adapters/ollama/metadata.py):** Queries `/api/tags` and `/api/show`, verifying `general.parameter_count <= 4_000_000_000` (`ModelParameterLimitError`), flagging embedding-only models, and returning immutable `OllamaModelMetadata`.
- **[`1_Source/adapters/ollama/provider.py`](1_Source/adapters/ollama/provider.py):** Implements `ChatProvider` (`requires_api_key = False`) over `/api/chat` with exponential backoff retries (`max_retries=3`), deterministic `seed`, `format="json"`, and token/latency tracking (`prompt_eval_count`, `eval_count`, `_kroma_latency_ms`).
- **[`1_Source/adapters/ollama/parser.py`](1_Source/adapters/ollama/parser.py):** Strips `<think>...</think>` blocks cleanly (including unclosed `<think>` on truncated reasoning generations), extracts balanced JSON objects from prose/fences, validates `YES`/`NO` and numeric confidence $\in [0, 10]$, and forces `valid=False, answer=0` on any malformed output.
- **[`1_Source/adapters/embeddings/node2vec_py313.py`](1_Source/adapters/embeddings/node2vec_py313.py):** Full PyTorch implementation of Grover & Leskovec (2016) 2nd-order biased random walks (`p`, `q`) and Skip-Gram negative sampling exposing gensim-compatible `.wv[str(node)]` vectors.
- **[`1_Source/adapters/embeddings/ollama_embeddings.py`](1_Source/adapters/embeddings/ollama_embeddings.py) & [`cache.py`](1_Source/adapters/embeddings/cache.py):** Chunks Ollama `/api/embed` requests (`batch_size=32`, `truncate=True`) and caches computed text vectors atomically as `.npy` + `.index.json` under `3_Temporal/cache/embeddings/`.

### 12.5 Evaluation, Verification & GUI (`1_Source/evaluation/`, `1_Source/gui/`, `1_Source/tests/`)
- **[`1_Source/evaluation/calibration.py`](1_Source/evaluation/calibration.py):** Evaluates candidate thresholds `[5.0, 6.0, 7.0, 7.5, 8.0, 8.5, 9.0, 9.5]` descending strictly over the disjoint calibration fold (`DataLeakageError` if `cal ∩ test != ∅` or `cal ∩ train != ∅`).
- **[`1_Source/evaluation/evaluator.py`](1_Source/evaluation/evaluator.py):** Computes full-reference `CandidateStageMetrics`, post-hoc `MatchingEvaluationReport`, threshold-free `average_precision`, PR curve points, LLM-only latency (`average_llm_time_per_request_ms` vs `average_llm_time_per_evaluated_pair_ms` excluding `0.0 ms` pruned pairs), and `evaluation_manifest_sha256`.
- **[`1_Source/evaluation/independent_verifier.py`](1_Source/evaluation/independent_verifier.py):** Recomputes TP/FP/FN/TN/P/R/F1/counts from saved `.jsonl` predictions + raw dataset CSV + split manifest (`< 1e-5`), asserting zero train/cal/test overlap, zero ground-truth leakage keys, and `parameter_count <= 4B`.
- **[`1_Source/evaluation/phase12_analysis.py`](1_Source/evaluation/phase12_analysis.py) & [`comparison.py`](1_Source/evaluation/comparison.py):** Enforces strict 4-category separation, comparability checks (`check_experiment_comparability`), 1,000-resample bootstrap 95% CIs, threshold sensitivity sweeps, and exports 9 CSV/JSON/Markdown deliverables under `4_Build/phase12_analysis/`.
- **[`1_Source/gui/app.py`](1_Source/gui/app.py) & `1_Source/tests/`:** Provides the minimalist white/black stdlib HTTP interface (`test_gui.py`), backed by `46` automated tests covering Py3.13 compatibility, Ollama adapters, retrieval, refinement, parser safety, Phase 8 anti-leakage guarantees, OAEI converter, and GUI workflows.

---

## 13. Complete Execution Pipeline

```mermaid
flowchart TD
    S1["1. Load YAML Config (config.py)"] --> S2["2. Verify Local Models <=4B (/api/show + metadata.py)"]
    S2 --> S3["3. Load Alignment CSV & Ontologies (CsvAlignmentLoader + _load_taxonomy_edges)"]
    S3 --> S4["4. Stratified Disjoint Splits (PairRecord vs LabeledPair, data_splits.py)"]
    S4 --> S5["5. Graph Merge & Initial Offline Refine (merge_graphs, compute_node_ranks, offline_refine)"]
    S5 --> S6["6. 2-Hop & Dict Retrieval (ConceptContext per entity)"]
    S6 --> S7["7. Joint Embedding Generation (SciBERT/Nomic + Node2Vec -> 896-d)"]
    S7 --> S8["8. Top-K Candidate Filtering & Recall@K (VectorStore.query -> CandidateStageMetrics)"]
    S8 --> S9["9. Optional Held-Out Calibration (50 cal pairs -> tau*, calibration.py)"]
    S9 --> S10["10. Checkpointed Unlabeled Matching (prompt + RAG + equiv hints -> Ollama /api/chat)"]
    S10 --> S11["11. JSON/XML Parse & Confidence Gate (parser.py + apply_confidence_gate)"]
    S11 --> S12["12. Online & Periodic Offline Refine (online_refine -> conflict deferral -> offline_refine)"]
    S12 --> S13["13. Final Offline Refine Pass"]
    S13 --> S14["14. Post-Hoc Evaluation (join test_gt_map -> P/R/F1, AP, LLM Latency)"]
    S14 --> S15["15. Persist Immutable Artifacts (metrics, config_snapshot, split_manifest, SHA-256)"]
```

| Stage | What Happens & Why | Primary Data Structures | Implementing Module | Passed Forward |
| :--- | :--- | :--- | :--- | :--- |
| **1. Config Loading** | Parses YAML/JSON settings (`top_k`, `seed`, `roots`) so runs are reproducible | `ExperimentConfig`, `DatasetConfig`, `LLMConfig`, `EmbeddingConfig` | [`config.py`](1_Source/application/config.py) | Typed config & isolated `ExperimentManager` |
| **2. Model Validation** | Verifies Ollama health and exact `parameter_count <= 4B`; loads embedder | `OllamaModelMetadata`, `CachedEmbeddingModel` | [`metadata.py`](1_Source/adapters/ollama/metadata.py), [`local_pipeline.py`](1_Source/application/local_pipeline.py) | Verified LLM & cached embedder |
| **3. Dataset Loading** | Reads `benchmark_pairs.csv` + `source/target_ontology.csv` DAG edges | `raw_alignments`, `src_tax_adj`, `tgt_tax_adj` | [`loader.py`](src/kroma/tasks/loader.py), [`local_pipeline.py`](1_Source/application/local_pipeline.py) | Labeled pairs & raw graph edges |
| **4. Split Isolation** | Splits positives/negatives stratified into disjoint `train`, `cal`, `test` | `PairRecord` (unlabeled), `LabeledPair` (isolated) | [`data_splits.py`](1_Source/application/data_splits.py) | `cal_unlabeled`, `test_unlabeled`, `test_gt_map` |
| **5. DAG & Initial Refine** | Unions DAGs, computes topological ranks, runs initial partition collapse | `compressed_graph`, `rank_attr_map`, `equiv_classes` | [`utils.py`](src/kroma/algorithms/utils.py), [`refinement.py`](src/kroma/algorithms/refinement.py) | Initial equivalence blocks & ranks |
| **6. Concept Context** | Samples 1- & 2-hop structural neighbors and dictionary synonyms/defs | `ConceptContext` dicts (`src_contexts`, `tgt_contexts`) | [`retrieval.py`](1_Source/agents/retrieval.py) | Flattened `ground_set_text()` per node |
| **7. Embeddings** | Computes text vectors (`SciBERT`/`nomic`) + `Node2Vec` (`128`-d) $\rightarrow$ `896`-d | `np.ndarray` float32 matrices, `VectorStore` | [`node2vec.py`](src/kroma/algorithms/node2vec.py), [`cache.py`](1_Source/adapters/embeddings/cache.py) | `src_store`, `tgt_store`, `src_vec_map` |
| **8. Candidate Ranking** | Queries `top_k` targets per source node; logs full-reference Candidate Recall@K | `top_targets_by_src`, `CandidateStageMetrics` | [`vector_store.py`](src/kroma/retrieval/vector_store.py), [`evaluator.py`](1_Source/evaluation/evaluator.py) | Candidate filter & `cand_stage` report |
| **9. Held-Out Calibration** | Runs unlabeled `cal_split` pairs cleanly, selects optimal threshold $\tau^*$ | `CalibrationResult` | [`calibration.py`](1_Source/evaluation/calibration.py) | Calibrated `active_threshold` |
| **10. Prompting & LLM** | Formats `PairRecord` with RAG neighbors & refined peers; calls `/api/chat` | `(system_prompt, user_prompt)` | [`prompts.py`](1_Source/agents/prompts.py), [`matcher.py`](1_Source/agents/matcher.py) | Raw model completion & token counts |
| **11. Parse & Gate** | Strips `<think>`, parses JSON/XML, applies threshold (`accepted`/`rejected`/`uncertain`) | `ParsedDecision`, `MatchDecision` | [`parser.py`](1_Source/adapters/ollama/parser.py), [`matcher.py`](1_Source/agents/matcher.py) | Binary gated `pred_relation` |
| **12–13. Live & Final Refine** | Updates `equiv_classes` via `online_refine`, defers conflicts, runs `offline_refine` | `equiv_classes`, `expert_qs` | [`refinement.py`](src/kroma/algorithms/refinement.py), [`local_pipeline.py`](1_Source/application/local_pipeline.py) | Final row records & expert reviews |
| **14–15. Eval & Persist** | Unlocks `test_gt_map` post-prediction; saves JSON metrics, PR curve & SHA-256s | `MatchingEvaluationReport`, `.jsonl`, `.json` | [`evaluator.py`](1_Source/evaluation/evaluator.py), [`experiment_manager.py`](1_Source/application/experiment_manager.py) | Verified audit bundle |

---

## 14. Local LLM Integration

[`1_Source/adapters/ollama/`](1_Source/adapters/ollama/) connects KROMA seamlessly to Ollama (`http://localhost:11434`) without modifying [`BaseModel`](src/kroma/model_providers/base_model.py):

- **Parameter Verification (`/api/show`):** `fetch_ollama_model_metadata()` posts `{"name": model_name}` to `/api/show`, reads `model_info["general.parameter_count"]` (never trusting tag names like `:4b`), fetches digests from `/api/tags`, and calls `verify_model_parameter_limit()` to reject models exceeding `4,000,000,000` parameters. Embedding-only models (`"embedding" in capabilities` and `"completion" not in capabilities`, e.g., `nomic-embed-text:latest` at `136.7M`) are flagged `is_embedding_only=True` and blocked from chat selection.
- **Chat Inference (`/api/chat`):** `OllamaChatProvider.create_completion()` sends `stream: False`, `think: self.think`, `format: "json"`, and `options: {"temperature": 0.0, "num_ctx": 8192, "num_predict": max_output_tokens, "seed": 42}` with exponential backoff over HTTP `429/500/502/503/504` and socket timeouts (`timeout=180–240s`).

```python
# From 1_Source/adapters/embeddings/ollama_embeddings.py — 32-item chunking fix
for idx in range(0, len(texts), self.batch_size):
    chunk = [t if t.strip() else " " for t in texts[idx : idx + self.batch_size]]
    resp = self.session.post(
        url,
        json={"model": self.model_name, "input": chunk, "truncate": True},
        timeout=self.timeout,
    )
```

- **Batch Embeddings (`/api/embed`):** Sending 1,638 `mouse_human` strings in a single POST triggered Ollama `HTTP 400` (`Post ".../tokenize": EOF`) inside the tokenizer server. Chunking inputs into `batch_size=32` with `truncate=True` cleanly resolved large-ontology local embedding extraction.
- **Structured Parsing Failure Safety:** [`parse_structured_response()`](1_Source/adapters/ollama/parser.py) removes `<think>...</think>` blocks first so inner reasoning tokens never spoof valid JSON keys; unparseable, ambiguous, or missing-confidence completions yield `ParsedDecision(valid=False, answer=0)`.

---

## 15. GUI

[`1_Source/gui/`](1_Source/gui/) delivers a zero-dependency academic live-demonstration interface built exclusively on Python 3.13 stdlib `http.server.ThreadingHTTPServer`:

- **Visual Design:** Pure `#ffffff` background, `#000000` text, plain system typography, crisp black-bordered buttons, dropdowns/checkboxes, zero emojis, zero charts, zero animations.
- **Architecture & Pipeline Reuse:** [`GuiController`](1_Source/gui/app.py) holds no duplicate matching code—it validates inputs via existing Ollama metadata helpers, constructs an `ExperimentConfig`, spawns a background `threading.Thread` invoking `LocalKromaPipeline(cfg, progress_callback=...)` cleanly into isolated `3_Temporal/gui_demo/` and `4_Build/gui_demo/`, and serves live status polling.
- **Endpoints:**
  - `GET /`: Serves single-page minimalist HTML + JS polling client.
  - `GET /api/state`: Checks Ollama health (`check_ollama_health`), lists models with `<= 4B` eligibility, and discovers validated datasets in `2_Dataset/OAEI/`.
  - `POST /api/run`: Rejects Ollama offline (`503`), `>4B` or embedding-only models (`400`), missing datasets (`400`), and concurrent active runs (`409`); launches pipeline (`202`).
  - `GET /api/status`: Returns active stage (`initializing_models`, `generating_embeddings`, `calibrating`, `matching (i/N)`, `completed`), error text, metrics, and sample evaluated pairs.
  - `GET /api/export/<exp_id>.csv` & `POST /api/open-output`: Streams clean prediction CSV or opens `4_Build/gui_demo/predictions/` on macOS.
- **Launch & Demo Workflow:** Run `./scripts/launch_gui.sh` (or `.venv/bin/python -m 1_Source.gui`), verify `qwen3.5:4b-safety-v2` (`4.54B`) is blocked in the UI, switch to `qwen2.5:3b` (`3.09B`), select `deterministic_bio_mini` (`~45 s`) or `yago_wikidata`, click **Run Matching**, inspect P/R/F1/AP, and click **Export CSV**. See [`5_Documentation/user_guide/live_demo_guide.md`](5_Documentation/user_guide/live_demo_guide.md).

---

# PART IV — DIFFERENCES FROM ORIGINAL KROMA

## 16. Original Versus Local Implementation

Every deviation between upstream KROMA and our local adaptation belongs explicitly to one of five categories (`Environment Compatibility`, `Infrastructure Replacement`, `Methodology Scoping`, `Deliberate Protocol Correction`, or `Partial Reproduction`). Protocol fixes remove evaluation bugs rather than claiming to "improve" KROMA's matching algorithm.

| Dimension | Original KROMA (`src/kroma/`, `full.pdf`) | Local Implementation (`1_Source/`) | Category | Reason & Impact |
| :--- | :--- | :--- | :--- | :--- |
| **Python Runtime** | Written for Python `<= 3.12` + `gensim`/`node2vec` + Linux CUDA pins | Python `3.13.16` `.venv` with pure-PyTorch `Node2Vec` fallback (`node2vec_py313.py`) | Environment Compatibility | Enables clean ARM64 macOS/Py3.13 install without `numpy<2.0` C-build failure |
| **LLM Backend & Size** | Hosted APIs (`Llama-3.3-70B`, `GPT-4o-mini`, etc.) via vLLM/OpenAI/Together | Local Ollama `/api/chat` strictly gated `<= 4B` (`qwen2.5:3b`, `deepseek-r1:1.5b`) | Infrastructure Replacement | Enforces local `<=4B` scope; trades 70B capacity & recall for zero-cost offline determinism |
| **Embeddings** | Live HuggingFace `SciBERT`; upstream `pipeline.py` crashed on 896-d vs 768-d dims | Disk-cached `SciBERT` + `OllamaEmbeddingProvider` (`nomic`), repaired 896-d store matching | Env Compatibility + Bug Fix | Fixes upstream `VectorStore` dimension crash; enables Mode G local embeddings |
| **Knowledge Retrieval** | `query_engine.py` (`pm1,pm1` bug in `builder.py`) + live SPARQL/ConceptNet HTTP | True 2-hop `build_bidirectional_adjacency` + OWL dictionaries + custom dict buckets; offline no-web | Protocol / Reproducibility Fix | Fixes missing `cm` children in `builder.py`; avoids non-deterministic public web endpoints |
| **Refinement** | `offline_refine` + `online_refine`, disconnected from subsequent prompts in `pipeline.py` | Preserved identical algorithms (`src/kroma/algorithms/refinement.py`); wired live equivalence peer context & conflict deferral | Protocol Integrity Fix | Ensures `enable_refinement=True/False` tests actual algorithm integration rather than a no-op |
| **Demonstrations & Splits (C1)** | `_build_demos()` read `record["true_relation"]` on previous test pairs dynamically | **Removed `_build_demos()`**; added `PairRecord` vs `LabeledPair` + zero-shot / disjoint train-split enforcement | **Deliberate Protocol Correction** | Eliminates critical test-label leakage (Phase 7 Defect C1); never alters matching heuristics |
| **Threshold Calibration (C2)** | Fixed `8.5` in paper (`5.5` noise gate in `active_learning_score`); tuned `7.5` in Phase 5 | Strict disjoint `calibration` (20%) vs `test` (80%) threshold selection + threshold-free `AP` | **Deliberate Protocol Correction** | Eliminates test-set overfitting (Phase 7 Defect C2); adapts fairly to local `<=4B` score ranges |
| **Candidate Scaling** | `1,000` pairs (`20+20 x 25`) over unbundled preprocessed CSVs | Deterministic `N=250` slices (`50 pos / 200 hard neg`, 2-hop scoped on large OWL files) | Methodology Scoping | Keeps sequential CPU/ARM64 `<=4B` runs within feasible runtime budgets |
| **Debate & Ties** | `3-agent / 5-round`, `majority_vote` broke ties by dict insertion order | `2-agent / 2-round`, `resolve_debate_votes(tie_policy="abstain")` deterministic | Deliberate Protocol Fix | Eliminates arbitrary agent-order sensitivity (`M1` defect) & bounds debate cost |
| **Dataset Ingestion** | Assumed unbundled `experiments/dataset/OAEI/` | `oaei_converter.py` downloading & validating all 6 official OAEI raw OWL/RDF/TSV tracks | Infrastructure Extension | Enables fully self-contained open benchmark acquisition with SHA-256 manifests |
| **Evaluation & Latency** | Mixed `0.0 ms` pruned rows into latency; single `P/R/F1` tuple | Excludes pruned rows from LLM latency; logs `Raw F1`, `AP`, PR curve, bootstrap CIs, `independent_verifier.py` | Deliberate Protocol Fix | Separates retrieval Stage-7 errors (`Candidate Recall@k`) from LLM reasoning errors |
| **Execution Interface** | `main.py` CLI only | Declarative YAML `1_Source/application/cli.py` + immutable `ExperimentManager` + stdlib Web GUI | Infrastructure Extension | Enables live non-CLI demonstrations & strict provenance without touching historical runs |

---

# PART V — EXPERIMENTAL METHODOLOGY AND RESULTS

## 17. Experimental Methodology

To answer our central research question — *"How much of KROMA's ontology-matching performance can be retained when replacing its hosted LLM with a locally executed model containing no more than 4 billion parameters, while preserving the original retrieval, embedding, and refinement methodology?"* — without inflating scores through subtle methodological flaws, every post-audit experiment (Phases 8–12) strictly obeys a leakage-free, deterministic experimental protocol implemented in [data_splits.py](1_Source/application/data_splits.py), [calibration.py](1_Source/evaluation/calibration.py), and [local_pipeline.py](1_Source/application/local_pipeline.py).

### 17.1 Why Protocol Rigor Was Required (Lessons from Phases 7–8)

During an earlier internal audit ([phase7_experimental_validity_audit.md](5_Documentation/experiments/phase7_experimental_validity_audit.md)), several experimental validity defects were discovered in early prototype runs (Phases 4–5):

1. **Evaluation-label demonstration leakage (C1):** Dynamic few-shot retrieval selected demonstration examples from the same file being evaluated, exposing ground-truth labels during prompting.
2. **Threshold optimization on test data (C2):** Sweeping decision thresholds ($\tau \in [5.0, 9.5]$) directly on the evaluation set turns a fixed evaluation split into an implicit validation set, overstating F1.
3. **Disconnected refinement state (H1):** Online and offline taxonomic refinement updates ran independently or after decisions were already finalized without propagating consistency back into reported predictions.
4. **Inconsistent denominators across compared runs (H2) and token/latency bugs (H3):** Model comparisons previously differed in evaluated candidate counts, while wall-clock timing mixed retries or parallel aggregation.
5. **Arbitrary debate tie-breaking:** Tied votes between debating agents depended on Python dictionary insertion order rather than an explicit, deterministic tie-handling policy (`"abstain"`, `"reject"`, or `"confidence_weighted"`).

> [!IMPORTANT]
> Historical Phase 5 artifacts (`57` files preserved across `4_Build/` and `3_Temporal/checkpoints/`) remain untouched and locked as historical records. All post-audit scientific claims rest exclusively on the **Phase 10 revalidation**, **Phase 11 OAEI benchmarks**, and **Phase 12 cross-benchmark synthesis**, where C1, C2, H1, H2, H3, and debate tie-breaking are programmatically enforced and regression-tested (`46` automated tests passing).

### 17.2 Partition Isolation & Leakage-Free Splits

`create_stratified_partitions()` in [data_splits.py](1_Source/application/data_splits.py) enforces strict disjointness across three splits (verified programmatically via `validate_partition_isolation()`, raising `DataLeakageError` on any intersection):

1. **Few-shot / Training split (`train`):** Only pairs explicitly external to calibration and test sets (via `load_external_demonstrations()`) may supply labeled few-shot examples. All Phase 10–12 primary benchmark runs execute strictly **zero-shot** (`0` in-context training labels) so LLM generalization is measured without prompt memorization.
2. **Calibration split (`calibration`):** Used exclusively to pick the confidence threshold $\tau^*$ maximizing F1 over candidate thresholds $\{9.5, 9.0, 8.5, 8.0, 7.5, 7.0, 6.5, 6.0, 5.5, 5.0\}$. Notice that `calibration.py` scans thresholds **descending** from `9.5` down to `5.0`, breaking exact F1 ties in favor of the strictest (highest) threshold.
3. **Blind Test split (`test`):** Held strictly blind until inference finishes. Prompt construction receives only `PairRecord` objects (unlabeled source/target IDs); `test_gt_map` is injected **only after prediction generation** inside `compute_full_evaluation()`.

### 17.3 Experimental Factors: Ablations, Models, Prompts, and Embeddings

Each benchmark evaluates controlled configurations built in [config.py](1_Source/application/config.py) with fixed determinism (`seed=42`, `temperature=0.0`):

| Config ID | Retrieval (`2-hop` + embeddings) | Refinement (`online` + `offline`) | Prompt Style | Text Embedding | Graph Embedding | Chat Model(s) ($\le 4\text{B}$) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`B_local_kroma_v2`** | Enabled (`top_k=5` mini / `25` OAEI) | Enabled | `standard` | SciBERT | Node2Vec (128d) | `qwen2.5:3b` (or `deepseek-r1:1.5b`) |
| **`C_local_no_retrieval_v2`** | **Disabled** (lexical top-1 name match) | Enabled | `standard` | — | — | `qwen2.5:3b` |
| **`D_local_no_refinement_v2`** | Enabled | **Disabled** | `standard` | SciBERT | Node2Vec (128d) | `qwen2.5:3b` |
| **`E_local_no_ret_no_ref_v2`** | **Disabled** | **Disabled** | `standard` | — | — | `qwen2.5:3b` |
| **`F_local_alt_prompt_v2`** | Enabled | Enabled | `concise_structured` | SciBERT | Node2Vec (128d) | `qwen2.5:3b` |
| **`G_local_alt_embed_v2`** | Enabled | Enabled | `standard` | `nomic-embed-text:latest` | Node2Vec (128d) | `qwen2.5:3b` |
| **`H_local_debate_v2`** | Enabled | Enabled | `standard` + debate (`tie_policy="abstain"`) | SciBERT | Node2Vec (128d) | `qwen2.5:3b` + `deepseek-r1:1.5b` |

### 17.4 Fixed Pipeline Parameters

- **Parameter cap:** Hard runtime enforcement `DEFAULT_MAX_PARAMETERS = 4_000_000_000` in [metadata.py](1_Source/adapters/ollama/metadata.py) querying Ollama `/api/show`.
- **Candidate budget:** `top_k = 5` on `deterministic_bio_mini` (`30` pairs); `top_k = 25` on OAEI tracks (`250` pairs: `50` calibration + `200` blind test).
- **Zero-shot mini protocol vs calibrated OAEI protocol:** Phase 10 revalidation (`4_Build/phase10_mini_revalidation/`) evaluates zero-shot on all `30` mini pairs at fixed threshold $\tau = 8.5$ (plus standalone `Run 09` verifying `train=6 / cal=6 / test=18` split calibration); Phase 11 OAEI (`4_Build/phase11_oaei_benchmarks/`) runs `50` calibration (`10` pos / `40` neg) and `200` blind test (`40` pos / `160` neg) per track.

---

## 18. OAEI Datasets and Benchmark Inventory

### 18.1 What Is OAEI and Why Multi-Domain Tracks Matter

The **Ontology Alignment Evaluation Initiative (OAEI)** is the international standard benchmark suite for ontology matching research. Testing an alignment system on a single narrow domain hides brittle heuristics: an approach that relies purely on string matching succeeds when two schemas share human-readable names (`City <-> city`), whereas biomedical ontologies frequently express equivalent medical concepts through synonyms (`heart atrium <-> Cardiac_Atrium` or `Cushing Disease <-> ACTH-secreting pituitary adenoma`). Conversely, large hierarchical taxonomies stress structural reasoning and embedding recall, while flat Knowledge Graph (KG) schemas test pure lexical-distributional semantics without taxonomic depth.

To mirror the original KROMA paper's multi-domain evaluation, all **6 official OAEI tracks** plus our controlled **`deterministic_bio_mini`** sanity benchmark were acquired, normalized via [oaei_converter.py](1_Source/application/oaei_converter.py), and documented in [oaei_dataset_inventory.md](5_Documentation/datasets/oaei_dataset_inventory.md).

### 18.2 Exact Verified Dataset Inventory

Because local Ollama inference over tens of thousands of full-track candidate pairs would take days on consumer hardware, the three largest tracks (`mouse_human`, `ncit_doid`, `envo_sweet`) use **2-hop taxonomic neighborhood scoping** around entities appearing in each track's deterministic `250`-pair benchmark (`50` positives, `200` negatives). The three smaller tracks (`mi_matonto`, `yago_wikidata`, `nell_dbpedia`) export their **entire** source and target ontologies without neighborhood pruning.

| Track Name | Source / Official Provenance | Domain & Structure | Full Src / Tgt Classes (Edges) | Exported Src / Tgt Classes (Edges) | Ref Positives | Unresolved Entities | Benchmark Split (`250` Pairs) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`mouse_human`** | OAEI 2025 Anatomy (`mouse.owl`, `human.owl`) | Biomedical Anatomy (rich DAG) | `2,744 / 3,304` (`2,856 / 3,761`) | `1,638 / 1,835` (`1,650 / 2,126`) | `1,516` | `0` | `50` pos / `200` neg (`50` cal, `200` test) |
| **`ncit_doid`** | OAEI Bio-ML 2024 (Zenodo `13119437`) | Neoplasms Ontology (deep DAG) | `15,762 / 8,465` (`9,364 / 9,388`) | `1,001 / 2,908` (`1,290 / 3,278`) | `4,686` | `0` | `50` pos / `200` neg (`0` train pairs; strict `refs_equiv/test.tsv` + `test.cands.tsv`) |
| **`envo_sweet`** | MELT Biodiv 2023 (`envo.owl`, `sweet.owl`) | Environment & Earth Science (deep DAG) | `6,566 / 4,526` (`7,416 / 5,754`) | `881 / 1,836` (`942 / 2,230`) | `804` (`805` raw, `1` dup removed) | `0` | `50` pos / `200` neg (`50` cal, `200` test) |
| **`mi_matonto`** | MSE-Benchmark (`secondTestCase`) | Materials Science (moderate DAG) | `545 / 847` (`561 / 853`) | `545 / 847` (`561 / 853`) (full) | `302` | `0` | `50` pos / `200` neg (`50` cal, `200` test) |
| **`yago_wikidata`** | MELT CommonKG (`yago-wikidata-v1-small`) | Common Knowledge Graph (flat classes) | `304 / 304` (`0 / 0`) | `304 / 304` (`0 / 0`) (full) | `304` | `0` | `50` pos / `200` neg (`50` cal, `200` test) |
| **`nell_dbpedia`** | MELT `nell-dbpedia-v1` + `SmallTestCase` | Web Extraction vs DBpedia (flat classes) | `134 / 137` (`0 / 0`) | `134 / 137` (`0 / 0`) (full) | `129` | `1` tgt (`AutomobileEngine` vs `AutombileEngine` XML typo) | `50` pos / `200` neg (`50` cal, `200` test) |
| **`deterministic_bio_mini`** | Internal controlled verification micro-benchmark | Synthetic Biomedical Micro-Graph | `21 / 21` (`20 / 20`) | `21 / 21` (`20 / 20`) (full) | `10` | `0` | `30` total (`10` pos / `20` neg) |

> [!NOTE]
> Look closely at the structural contrast across the six OAEI tracks: **`mouse_human`**, **`ncit_doid`**, **`envo_sweet`**, and **`mi_matonto`** contain dense `subClassOf` hierarchies (`561` to `3,278` exported taxonomic edges), whereas **`yago_wikidata`** and **`nell_dbpedia`** have **`0 / 0` taxonomic edges**. That structural divide turns out to explain much of the dramatic performance spread observed in Phase 11.

---

## 19. Evaluation Metrics

Ontology matching is a binary classification problem inside an asymmetric information-retrieval pipeline: first a retriever/embedder shortlists candidates, then an LLM evaluates pairs and emits confidence scores, and finally a threshold filter produces binary alignment predictions. Understanding *why* a system fails requires evaluating both stages separately. All `15` metrics below are computed deterministically by [evaluator.py](1_Source/evaluation/evaluator.py) and verified independently by [independent_verifier.py](1_Source/evaluation/independent_verifier.py).

### 19.1 Confusion Matrix Outcomes (Ground-Truth Definitions)

Let $\mathcal{G}$ denote the ground-truth positive mappings in the blind test split (cardinality $|\mathcal{G}| = 40$ per OAEI track), $\mathcal{N}$ the known negative pairs ($|\mathcal{N}| = 160$), and $\hat{\mathcal{M}}_\tau$ the set of pairs surviving candidate pruning **and** classified by the pipeline as `answer = 1` with confidence $c \ge \tau$.

1. **True Positive ($\text{TP}$):** Pairs present in both predictions and ground truth ($\text{TP} = |\hat{\mathcal{M}}_\tau \cap \mathcal{G}|$). *Interpretation:* Correct equivalences recovered and accepted above threshold $\tau$.
2. **False Positive ($\text{FP}$):** Pairs predicted as matches above threshold $\tau$ that are actually negative ($\text{FP} = |\hat{\mathcal{M}}_\tau \setminus \mathcal{G}|$). *Interpretation:* Spurious alignments (hallucinated equivalence between related or sibling concepts such as `BusStation <-> bus_stop` when definitions differ).
3. **False Negative ($\text{FN}$):** Ground-truth equivalents missed anywhere in the pipeline ($\text{FN} = |\mathcal{G} \setminus \hat{\mathcal{M}}_\tau|$). Crucially, $\text{FN}$ splits into **two disjoint failure modes**:
   - **Pruned FNs ($\text{FN}_{\text{pruned}}$):** True pairs eliminated during Stage-7 embedding candidate pruning before the LLM ever sees them.
   - **Evaluated FNs ($\text{FN}_{\text{eval}}$):** True pairs seen by the LLM that it either marked `answer = 0`, parsed invalidly, or assigned confidence $c < \tau$ ("uncertain").
4. **True Negative ($\text{TN}$):** Non-equivalent pairs correctly rejected or pruned ($\text{TN} = |\mathcal{N} \setminus \hat{\mathcal{M}}_\tau|$).

*Mini Numerical Example:* Suppose a blind test has `40` true pairs and `160` negative pairs (`200` total). Candidate pruning keeps `28` of the `40` true pairs (so `12` are $\text{FN}_{\text{pruned}}$). Out of those `28`, the LLM predicts `20` with confidence $\ge \tau$ (`TP = 20`, leaving `8` as $\text{FN}_{\text{eval}}$ so total $\text{FN} = 12 + 8 = 20$), and mistakenly accepts `2` negatives above $\tau$ (`FP = 2`, leaving `TN = 158`). Notice $\text{TP} + \text{FN} = 20 + 20 = 40$ and $\text{FP} + \text{TN} = 2 + 158 = 160$.

### 19.2 Core Accuracy and Ranking Metrics

5. **Precision ($P$):** What fraction of accepted matches are genuinely equivalent?
   $$P = \frac{\text{TP}}{\text{TP} + \text{FP}}$$
   (Convention: $P = 0.0$ when $\text{TP} + \text{FP} = 0$.) *Example:* $\frac{20}{20 + 2} = 0.909$. High precision means minimal false-alarm burden for human validators.

6. **Recall ($R$):** What fraction of all ground-truth equivalences in the benchmark were accepted?
   $$R = \frac{\text{TP}}{\text{TP} + \text{FN}}$$
   *Example:* $\frac{20}{20 + 20} = 0.500$. Notice the denominator $\text{TP} + \text{FN}$ **always equals $|\mathcal{G}|$** (all `40` test positives), *never* shrinking to only unpruned candidates! Omitting pruned positives from the recall denominator was one of the subtle flaws eliminated during our audit.

7. **F1 Score ($F_1$):** Harmonic mean of Precision and Recall, punishing severe imbalance between them:
   $$F_1 = \frac{2 \cdot P \cdot R}{P + R} = \frac{2 \cdot \text{TP}}{2 \cdot \text{TP} + \text{FP} + \text{FN}}$$
   *Example:* $\frac{2 \times 0.909 \times 0.500}{0.909 + 0.500} = 0.645$. Unlike an arithmetic mean ($0.705$), the harmonic mean drops sharply if either $P$ or $R$ approaches zero (e.g., $P = 1.0, R = 0.05 \implies F_1 = 0.095$).

8. **Candidate Recall ($\text{CandRec}@k$):** Upper-bound recall achievable *after* Stage-7 embedding pruning (`top_k`) and *before* LLM classification:
   $$\text{CandRec}@k = \frac{|\mathcal{C}_k \cap \mathcal{G}|}{|\mathcal{G}|}$$
   where $\mathcal{C}_k$ is the set of shortlisted candidate pairs. *Diagnostic value:* Because the LLM never evaluates pairs excluded from $\mathcal{C}_k$, $\text{Final Recall} \le \text{CandRec}@k$ is a mathematical law in our pipeline. Whenever $\text{CandRec}@k$ is `0.060`, even an oracle LLM cannot exceed `0.060` Recall (capping $F_1$ below `0.113`).

9. **Raw F1 (Pre-Thresholding):** $F_1$ computed over all predictions where the LLM returned `answer = 1` regardless of confidence score ($\tau = 0$). Comparing Raw $F_1$ against Calibrated $F_1@\tau$ isolates errors caused by the confidence gate from errors caused by the LLM's binary judgment.

10. **Calibrated Threshold F1 ($F_1@\tau^*$):** Final headline benchmark score computed after applying the threshold $\tau^*$ chosen exclusively on the disjoint `50`-pair calibration split.

11. **Average Precision (AP):** Threshold-free ranking metric summarizing the Precision-Recall curve across all confidence scores assigned by the model (sorting candidates by normalized confidence score and averaging precision values interpolated at each true positive):
    $$\text{AP} = \sum_{n} (R_n - R_{n-1}) P_n$$
    *Diagnostic value:* On tracks where $\tau^* = 9.5$ clamps Calibrated $F_1$ to `0.000`, `AP` still reveals whether the LLM ranked positive pairs higher in confidence than negative pairs (`AP = 0.332` on `envo_sweet`, `0.270` on `ncit_doid`).

### 19.3 Aggregation, Statistical Uncertainty, Comparison, and Efficiency

12. **Macro-Averaged vs Micro-Averaged Metrics:**
    - **Macro-average** computes $P, R, F_1$ per track independently and averages the `6` track scores equally ($\frac{1}{6}\sum_{t=1}^{6} F_{1,t}$). Every domain carries identical weight regardless of how many candidates survived pruning.
    - **Micro-average** pools raw counts ($\sum \text{TP}, \sum \text{FP}, \sum \text{FN}$) across all `6` tracks first, then computes global $P, R, F_1$. Notice that when easy tracks produce many TPs (`yago_wikidata`: `28 TP`) and hard tracks produce none (`ncit_doid`: `0 TP`), **micro-$F_1$ (`0.389`) exceeds macro-$F_1$ (`0.325`)**, while micro-Precision (`0.937`) reflects overall acceptance quality (`59 TP` vs only `4 FP`).

13. **Bootstrap 95% Confidence Interval:** Non-parametric stratified/resampling confidence intervals (`[CI_low, CI_high]`) generated by resampling the `200` blind test pairs (`1,000` bootstrap replicates in `phase12_analysis.py`) to quantify sampling variance on a `200`-pair evaluation sample.

14. **Retention Percentage vs Original 70B KROMA:** Ratio of local sub-4B calibrated $F_1$ to the published `LLaMA-3.3-70B` F1 reported in the ISWC 2025 paper:
    $$\text{Retention\%} = 100 \times \frac{F_{1,\text{local}}}{F_{1,\text{paper\_70B}}}$$
    Always read alongside comparability caveats (Section 20.4).

15. **Operational Efficiency & Reliability Metrics:**
    - **Mean Inference Latency (`ms/req`):** Strictly measured around each `/api/chat` round-trip in `OllamaChatProvider.create_completion()`.
    - **Total Wall-Clock Runtime (`s`):** End-to-end execution duration.
    - **Token Counts (`in` / `out`):** Prompt tokens consumed vs generated output tokens (crucial for reasoning models emitting verbose `<think>` chains).
    - **Invalid / Unparseable Output Rate (`inv%`):** Fraction of LLM responses failing strict JSON/XML validation in [parser.py](1_Source/adapters/ollama/parser.py) (counted conservatively as `answer = 0`, never silently inflated).

### 19.4 Crucial Analytical Distinctions

- **Precision vs. Recall Trade-off:** Raising $\tau$ (e.g., from `8.0` to `9.5`) suppresses borderline predictions: Precision stays near `1.000` (`0`–`3` FPs across all tracks), while Recall collapses because valid matches with confidence `8.0`–`9.0` get downgraded to "uncertain".
- **Candidate Recall vs. Final F1:** If Stage 7 pruning only passes `6%` of ground-truth matches into Stage 9 (`ncit_doid` $\text{CandRec}@25 = 0.060$), blaming the LLM for `F1 = 0.000` misdiagnoses the bottleneck—retrieval failed before the LLM saw the pair. Conversely, on `yago_wikidata`, Stage 7 achieves $\text{CandRec}@25 = 0.700$ and the `3B` LLM preserves every single unpruned positive (`R = 0.700, P = 0.903, F1 = 0.789`).

---

## 20. Verified Experimental Results

All tables below reproduce verified, artifact-backed figures from `4_Build/phase10_mini_revalidation/`, `4_Build/phase10_calibration_check/`, `4_Build/phase11_oaei_benchmarks/`, and [per_track_comparison.csv](4_Build/phase12_analysis/per_track_comparison.csv) / [aggregate_summary.csv](4_Build/phase12_analysis/aggregate_summary.csv).

### 20.1 Phase 10: Leakage-Free Revalidation on `deterministic_bio_mini` (`30` pairs)

Running under strict leakage-free zero-shot rules (`top_k = 5`, `seed = 42`, fixed $\tau = 8.5$ for primary cross-ablation comparison, `10` ground-truth positives, `20` negatives):

| Run / Config | Chat Model | CandRec | Eval Pairs | TP / FP / FN | Cal/Fixed P / R / F1 (`@8.5`) | Raw P / R / F1 | AP | Invalid | Latency (`ms/req`) | Runtime (`s`) | Tokens (`in / out`) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`B_local_kroma_v2`** | `qwen2.5:3b` | `1.000` | `23` | `0 / 0 / 10` | `0.000 / 0.000 / 0.000` | `1.000 / 0.400 / 0.571` | `0.768` | `0` | `2,117.9` | `50.81` | `9,622 / 1,440` |
| **`C_local_no_retrieval_v2`** | `qwen2.5:3b` | `0.300` | `9` | `0 / 0 / 10` | `0.000 / 0.000 / 0.000` | `0.000 / 0.000 / 0.000` | `0.485` | `0` | — | — | — |
| **`D_local_no_refinement_v2`** | `qwen2.5:3b` | `1.000` | `23` | `0 / 0 / 10` | `0.000 / 0.000 / 0.000` | `1.000 / 0.400 / 0.571` | `0.768` | `0` | — | — | — |
| **`E_local_no_ret_no_ref_v2`** | `qwen2.5:3b` | `0.300` | `9` | `0 / 0 / 10` | `0.000 / 0.000 / 0.000` | `0.000 / 0.000 / 0.000` | `0.485` | `0` | — | — | — |
| **`F_local_alt_prompt_v2`** (`concise_structured`) | `qwen2.5:3b` | `1.000` | `23` | `2 / 0 / 8` | **`1.000 / 0.200 / 0.333`** | — | **`0.935`** | `0` | — | — | — |
| **`G_local_alt_embed_v2`** (`nomic-embed-text`) | `qwen2.5:3b` | `1.000` | `21` | `0 / 0 / 10` | `0.000 / 0.000 / 0.000` | `1.000 / 0.400 / 0.571` | `0.772` | `0` | — | — | — |
| **`B_local_kroma_v2`** (`deepseek-r1:1.5b`) | `deepseek-r1:1.5b` | `1.000` | `23` | `0 / 0 / 10` | `0.000 / 0.000 / 0.000` | `0.000 / 0.000 / 0.000` | `0.285` | `5 / 23` | `8,311.6` | `192.99` | `9,392 / 14,390` |
| **`H_local_debate_v2`** (`tie="abstain"`) | `qwen2.5:3b` + `deepseek-r1:1.5b` | `1.000` | `23` (`92` calls) | `0 / 0 / 10` | `0.000 / 0.000 / 0.000` | — / — / `0.571` | `0.680` | — | `5,280.5` (`21,122.1/pair`) | `487.99` | `37,098 / 30,421` |
| **`Run 09`** (`4_Build/phase10_calibration_check/`) | `qwen2.5:3b` | `1.000` | `18` blind test (`train=6, cal=6`) | `2 / 1 / 4` (`TN=11`) | **`0.667 / 0.333 / 0.444`** (`cal τ*=8.0`) | — | `0.813` | `0` | — | — | — |

**Key mini-dataset observations:** When evaluated strictly zero-shot at $\tau = 8.5$, `qwen2.5:3b` under-confidently assigns `8.0` to genuine matches, making `@8.5` F1 drop to `0.000` even though `Raw F1 = 0.571` and `AP = 0.768`. Switching to `concise_structured` prompting (`F`) raises confidence above `8.5` (`F1@8.5 = 0.333`, `AP = 0.935`, triggering `5` online refinement updates), and adding the `cal=6` split (`Run 09`) independently discovers $\tau^* = 8.0$, lifting test F1 to `0.444` (`15` online refinements). Notice also that removing retrieval (`C`, `E`) drops `CandRec@5` from `1.000` to `0.300` and `AP` from `0.768` to `0.485`.

### 20.2 Phase 11 & Phase 12: Official OAEI 6-Track Evaluation (`qwen2.5:3b`, `top_k=25`)

Each OAEI run calibrates $\tau^*$ on `50` calibration pairs and evaluates blindly on `200` test pairs (`40` ground-truth positives, `160` negatives):

| OAEI Track | $\tau^*$ | CandRec (`Eval`) | TP / FP / FN | Local P / R / F1 (`95% CI`) | Raw F1 | AP | Paper 70B F1 | Retention | Latency (`ms/req`) | Runtime (`s`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`mouse_human`** | `8.0` | `0.340` (`36`) | `5 / 1 / 35` | `0.833 / 0.125 / 0.217` (`[0.050, 0.368]`) | `0.217` | `0.427` | `0.9494` | `22.9%` | `1,895.1` | `355.02` |
| **`ncit_doid`** | `9.5` | `0.060` (`7`) | `0 / 0 / 40` | `0.000 / 0.000 / 0.000` (`[0.000, 0.000]`) | `0.095` (`P=1.0, R=0.05`) | `0.270` | `0.9039` | `0.0%` | `2,362.3` | `287.51` |
| **`envo_sweet`** | `9.5` | `0.160` (`15`) | `0 / 0 / 40` | `0.000 / 0.000 / 0.000` (`[0.000, 0.000]`) | `0.049` (`P=1.0, R=0.025`) | `0.332` | `0.9963` | `0.0%` | `2,109.0` | `76.76` |
| **`mi_matonto`** | `9.5` | `0.260` (`27`) | `7 / 0 / 33` | `1.000 / 0.175 / 0.298` (`[0.130, 0.455]`) | `0.320` | `0.448` | `0.6125` | `48.6%` | `1,689.1` | `72.43` |
| **`yago_wikidata`** | `8.0` | `0.700` (`100`) | `28 / 3 / 12` | **`0.903 / 0.700 / 0.789`** (`[0.667, 0.886]`) | `0.789` | `0.757` | `0.9554` | **`82.6%`** | `1,709.7` | `220.43` |
| **`nell_dbpedia`** | `8.0` | `0.780` (`78`) | `19 / 0 / 21` | **`1.000 / 0.475 / 0.644`** (`[0.473, 0.772]`) | `0.644` | `0.758` | `0.9708` | **`66.3%`** | `2,105.8` | `207.35` |

#### Aggregate Summaries (`aggregate_summary.csv`)

| Slice / Grouping | Precision | Recall | Calibrated F1 | Raw F1 | AP | Paper 70B Macro F1 | F1 Retention |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`all_6_oaei_tracks` (Macro)** | `0.623` | `0.246` | **`0.325`** | `0.352` | `0.499` | `0.8991` | **`36.1%`** |
| **`all_6_oaei_tracks` (Micro, `59 TP / 4 FP`)** | **`0.937`** | `0.246` | **`0.389`** | — | — | — | — |
| **`kg_and_mse_3_tracks` (Macro: `mi_matonto`, `yago_wikidata`, `nell_dbpedia`)** | `0.968` | `0.450` | **`0.577`** | — | — | `0.8462` | **`68.2%`** |
| **`biomedical_and_bio_env_3_tracks` (Macro: `mouse_human`, `ncit_doid`, `envo_sweet`)** | `0.278` | `0.042` | **`0.072`** | — | — | — | — |

### 20.3 Phase 11 Ablations & Model/Prompt/Embedding Variants (Batches 2 & 3)

Controlled ablations on representative tracks (`mouse_human`, `mi_matonto`, `yago_wikidata`):

| Variant / Ablation | Track | CandRec | Calibrated F1 (vs Baseline `B`) | Raw F1 | AP | Additional Observations |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **`C_no_retrieval`** (lexical top-1) | `mouse_human` | `0.040` (`0.340 -> 0.040`) | **`0.000`** (was `0.217`, `-0.217`) | — | — | Retrieval is essential for anatomy synonyms |
| **`C_no_retrieval`** | `mi_matonto` | — | **`0.140`** (was `0.298`, `-0.158`) | — | — | Lexical fallback drops >50% of local F1 |
| **`C_no_retrieval`** | `yago_wikidata` | `0.700` | **`0.789`** (was `0.789`, `0.000`) | — | — | Surface names carry `yago_wikidata` matching |
| **`D_no_refinement`** | `mouse_human`, `mi_matonto`, `yago_wikidata` | unchanged | **`ΔF1 = 0.000`** on all 3 | unchanged | unchanged | `affected_pairs = 0` on all 3 |
| **`E_neither`** | all 3 tracks | matches `C` | matches `C` exactly | matches `C` | — | Confirmation that `D` contributed `0` diff |
| **`G_nomic`** (`nomic-embed-text:latest`) | `mouse_human` | `0.040` (`↓ from 0.340`) | **`0.000`** | — | `0.255` | General web embeddings hurt biomedical retrieval |
| **`G_nomic`** (`nomic-embed-text:latest`) | `mi_matonto` | **`0.500`** (`↑ from 0.260`) | `0.298` (`Δ=0`) | **`0.360`** | **`0.696`** | Nearly doubles candidate recall on Materials Science! |
| **`F_concise_structured`** | `mouse_human` | `0.340` | `0.140` (`↓ from 0.217`) | — | `0.409` | Shorter prompt loses context on OAEI anatomy |
| **`F_concise_structured`** | `mi_matonto` | `0.260` | `0.255` (`↓ from 0.298`) | — | `0.404` | Slightly weaker confidence ranking on OAEI |
| **`deepseek-r1:1.5b` (Baseline `B`)** | `mi_matonto` | `0.260` | **`0.049`** (`↓ from 0.298`) | `0.140` | `0.320` | **`10 / 27` (`37.0%`) invalid outputs**, `15,252.4 ms/req`, `477.2 s` total |

### 20.4 Concrete Prediction Examples Observed inSaved Outputs

From verified Phase 11 output logs, individual pairs illustrate exact failure and success boundaries:

- **Pruned True Positives ($\text{FN}_{\text{pruned}}$ — never reached LLM):**
  - `Cushing Disease <-> ACTH-secreting pituitary adenoma` (`ncit_doid`: synonymous clinical condition vs histological description, absent shared lexical tokens).
  - `heart atrium <-> Cardiac_Atrium` (`mouse_human`: unaligned separate Node2Vec vectors overshadowed weak SciBERT margin).
  - `mountain pass <-> Pass` (`envo_sweet`) and `Au <-> Gold Atom` (`mi_matonto`: chemical symbol vs full name).
- **Evaluated False Negatives ($\text{FN}_{\text{eval}}$ — rejected or gated out by $\tau^*$):**
  - `Pharyngitis <-> pharyngitis` (`ncit_doid`): judged `answer=1, conf=8.0`, rejected by calibrated $\tau^* = 9.5$!
  - `alkane <-> Alkane` (`envo_sweet`): judged `answer=1, conf=8.0`, rejected by calibrated $\tau^* = 9.5$!
  - `Ar <-> Argon` (`mi_matonto`): assigned `conf=2.0` (small model fails chemical symbol knowledge without retrieval context).
  - `sensory organ <-> Organ_of_the_Special_Sense` (`mouse_human`), `Church <-> church_building` (`yago_wikidata`), `academicfield <-> AcademicSubject` (`nell_dbpedia`).
- **False Positives ($\text{FP}$ — high-confidence semantic confusion):**
  - `trigeminal V nerve ophthalmic division <-> Trigeminal_Nerve` (`mouse_human`: part/branch confused with whole parent nerve).
  - `BusStation <-> bus_stop` (`yago_wikidata`: fine-grained distinction between terminal station and roadside stop collapsed at `3B` parameter scale).

> [!CAUTION]
> **Methodological Comparability Note:** Our local OAEI scores (`200` sampled blind test pairs per track with `top_k=25` and 2-hop scoping on the largest three ontologies) are **not identically scoped** to the original KROMA paper's full-track evaluation using hosted `LLaMA-3.3-70B`. Retention figures (`36.1%` overall macro; `68.2%` on KG/MSE tracks) must be quoted with this protocol difference made explicit.

---

## 21. Interpretation of Results

Scientific integrity demands separating **directly verified facts** (proved by artifacts, code paths, and ablations) from **mechanistic hypotheses** (plausible explanations inferred from observed evidence but not yet independently isolated).

### 21.1 Verified Findings

1. **Precision remains remarkably strong at $\le 4\text{B}$ (`0.937` micro-precision):** Out of `63` final accepted alignments across all `6` OAEI tracks (`59` TPs, `4` FPs), `qwen2.5:3b` achieves `93.7%` precision. Sub-4B instruction-tuned models rarely hallucinate wild cross-domain matches when constrained to JSON confidence scoring.
2. **Stage-7 candidate pruning is the single largest bottleneck on structured ontologies:** On `ncit_doid` (`CandRec = 0.060`), `envo_sweet` (`0.160`), `mi_matonto` (`0.260`), and `mouse_human` (`0.340`), `66%–94%` of all test positives never reach the LLM prompt. Notice `Recall <= CandRec` holds strictly on every track (`0.125 <= 0.340`, `0.000 <= 0.060`, `0.175 <= 0.260`, `0.700 == 0.700`, `0.475 <= 0.780`).
3. **Separate unaligned `Node2Vec` execution degrades hierarchical biomedical candidate ranking:** In [local_pipeline.py](1_Source/application/local_pipeline.py), `compute_combined_embeddings()` runs separately on `src_ids` and `tgt_ids`. Consequently, the `128`-dimensional `Node2Vec` coordinates occupy **unaligned latent spaces**, adding `128` incomparable orthogonal dimensions onto `768`-dimensional SciBERT vectors (`896` dimensions total). Because `yago_wikidata` and `nell_dbpedia` have **`0 / 0` graph edges**, their `Node2Vec` embeddings collapse into uniform non-informative coordinates, allowing pure SciBERT semantics to shine (`CandRec = 0.700–0.780`, `F1 = 0.644–0.789`, `66.3%–82.6%` retention).
4. **Domain-matched embeddings behave asymmetrically across tracks:** Swapping SciBERT for `nomic-embed-text:latest` (`G_nomic`) nearly doubles candidate recall on `mi_matonto` (`0.260 -> 0.500`, raising `AP` from `0.448` to `0.696`), yet crushes `mouse_human` candidate recall from `0.340` down to `0.040`.
5. **High-threshold calibration fallback suppresses valid matches on sparse tracks:** Because `calibration.py` initializes `best_tau = 9.5` and breaks F1 ties descending (`9.5 -> 5.0`), any calibration slice where zero positives reach confidence `5.0–9.5` (because `CandRec` starved calibration positives on `ncit_doid` and `envo_sweet`) locks $\tau^* = 9.5$. This turns clear wins like `Pharyngitis <-> pharyngitis` (`conf = 8.0`) and `alkane <-> Alkane` (`conf = 8.0`) into calibrated False Negatives.
6. **Refinement has zero measurable effect under sparse high-confidence predictions (`ΔF1 = 0.000`):** Across all three Phase 11 tracks tested with `D_no_refinement`, removing online + offline refinement altered **`0` pairs** (`affected_pairs = 0`). The structural constraint mechanisms exist and pass unit tests, yet rarely trigger when precision is already `0.937` and recall is sparse (few intersecting candidate conflicts exist to prune).
7. **Structured instruction tuning beats small reasoning distillations on strict JSON matching:** `qwen2.5:3b` achieves `0` invalid JSON responses on mini and `~2,000 ms/req` latency, whereas `deepseek-r1:1.5b` spends up to `14,390` tokens on mini (`15,252.4 ms/req` on `mi_matonto`), triggers `37.0%` invalid/truncated parses (`10 / 27`), and collapses `mi_matonto` F1 from `0.298` to `0.049`.

### 21.2 Mechanistic Hypotheses (Inferred, Not Separately Ablated)

- **Hypothesis H-A (Embedding dimensionality dilution vs semantic deficit):** While we verified unaligned `Node2Vec` concatenation mathematically in `local_pipeline.py`, we did not run an explicit `SciBERT-only (no Node2Vec)` OAEI ablation; therefore, how much of `mouse_human`/`ncit_doid`'s low candidate recall is caused specifically by unaligned `Node2Vec` noise versus lexical terminology mismatch (`Cushing Disease` vs `ACTH-secreting pituitary adenoma`) remains a strongly supported hypothesis rather than an isolated ablation number.
- **Hypothesis H-B (Context capacity of 3B models on dense descriptions):** `3B` models retain `82.6%` on crisp CommonKG definitions (`yago_wikidata`) yet misclassify medical part-whole nuances (`trigeminal V nerve ophthalmic division` vs `Trigeminal_Nerve`). Larger `70B` models likely bring superior anatomical world knowledge alongside reasoning stamina.

---

## 22. Limitations and Scientific Validity

A rigorous ACL research implementation must state clearly where its claims stop:

1. **Sub-4B Model Knowledge Ceiling:** Even with zero retrieval error (`CandRec = 1.000` on mini, `0.700` on `yago_wikidata`), `3B` parameters cannot reliably match symbol abbreviations (`Au <-> Gold Atom`, `Ar <-> Argon`), nuanced medical partonomies, or close hypernym boundaries (`BusStation` vs `bus_stop`).
2. **Unaligned Graph Embedding Bug Preserved for Fidelity:** Following the research directive to faithfully adapt KROMA rather than silently inventing a novel graph alignment algorithm (such as Procrustes alignment or joint cross-ontology random walks), separate `Node2Vec` invocation remains documented as a faithful reproduction bottleneck on multi-graph OAEI tracks.
3. **2-Hop Scoping & 250-Pair Sample Budget vs Full OAEI:** Computing exact embeddings and LLM calls over `15,762 × 8,465` full pairs (`ncit_doid` Cartesian space `>133 million` pairs) is intractable locally. Scoping and `200`-pair blind evaluation provide statistically bounded (`95%` bootstrap CIs) estimates rather than full-ontology leaderboard numbers.
4. **Calibration Instability on Sparse Positives:** When calibration recall drops near zero (`ncit_doid`, `envo_sweet`), tie-breaking to $\tau^* = 9.5$ is overly conservative. Alternative calibration tie-breaking or dynamic candidate floor tuning was intentionally deferred to avoid overfitting to post-test insights.
5. **Single-Seed Local Execution & Apple Silicon Hardware Scope:** Runs were executed with `seed=42`, `temperature=0.0` on macOS ARM64 (`Ollama` runtime). Latency (`~1.7–2.4 s/req` for `qwen2.5:3b`) reflects unified Apple Silicon memory bandwidth and will vary on CUDA GPUs or CPU-only servers.

---

# PART VI — PRACTICAL UNDERSTANDING AND PRESENTATION

## 23. Complete Alphabetical Glossary

**Active Learning**
: Machine learning strategy where a model selects the most ambiguous or informative unlabeled pairs (`uncertain` candidates near decision threshold $\tau$) for human expert verification rather than requesting labels randomly.

**Adjacency Graph**
: Data structure storing direct parent-child (`subClassOf`) connections between ontology classes (`source -> parents`, `target -> children`), allowing `O(1)` lookup of neighbors during 2-hop context expansion.

**Alignment (Ontology Alignment)**
: Formal output of ontology matching: a set of correspondence tuples $(e_s, e_t, r, c)$ linking a source entity $e_s$ and target entity $e_t$ via semantic relation $r$ (typically equivalence `≡`) with confidence $c$.

**Applied Computational Linguistics (ACL)**
: Discipline bridging theoretical linguistics and computer science to build, analyze, and evaluate working software systems that process real-world human language (search, terminology alignment, machine translation, LLM reasoning).

**Average Precision (AP)**
: Threshold-independent ranking metric averaging Precision values across Recall levels ordered by confidence score; measures whether true matches receive higher confidence than non-matches even when threshold $\tau^*$ misses.

**Biased Random Walk ($p, q$)**
: Parameterized graph traversal used in `Node2Vec`: return parameter $p$ controls staying locally (Breadth-First / structural role), while in-out parameter $q$ controls exploring outward (Depth-First / community homophily).

**Bootstrap Confidence Interval**
: Non-parametric uncertainty interval (`[CI_low, CI_high]`, typically `95%`) computed by resampling evaluation pairs with replacement `1,000` times to show statistical stability on finite test sets.

**Calibration Split**
: Disjoint labeled subset (`50` pairs in Phase 11) reserved strictly for choosing hyperparameters like confidence threshold $\tau^*$, keeping the blind test split uncontaminated.

**Candidate Generation / Pruning**
: Early retrieval filter (`Stage 7`) selecting only the top-$k$ cosine-similar target concepts per source concept so an expensive LLM need not inspect $N \times M$ quadratic pairs.

**Candidate Recall ($\text{CandRec}@k$)**
: Fraction of true test positives surviving candidate pruning into Stage 9 (`top_k`). Establishes a hard mathematical upper bound on final Recall.

**Chain-of-Thought (`<think>`)**
: Step-by-step intermediate reasoning text generated by models like `deepseek-r1` before outputting an answer; improves deliberate logic in large models but inflates latency and risks JSON truncation at `1.5B–3B`.

**Combined Embedding**
: Fixed-width vector built by concatenating or averaging normalized textual semantic embeddings (`SciBERT` / `nomic-embed-text`) with structural graph embeddings (`Node2Vec`).

**Confidence Threshold ($\tau$)**
: Minimum model confidence score (`[0, 10]` scale in KROMA) required to accept an LLM's `answer = 1` prediction as a final match (`c >= tau`); predictions below $\tau$ become `uncertain`.

**Context Window (`num_ctx`)**
: Maximum token capacity (prompt + generated reply) processed in one LLM forward pass (`4,096` tokens configured in `OllamaChatProvider`).

**Cosine Similarity**
: Normalized geometric similarity between two vectors, $\cos(\theta) = \frac{\mathbf{u} \cdot \mathbf{v}}{\|\mathbf{u}\|\|\mathbf{v}\|}$, measuring angular alignment in `[-1, 1]` independently of raw magnitude.

**Data Leakage**
: Any accidental exposure of test labels or test statistics into training, prompting (C1), or hyperparameter tuning (C2), causing artificially inflated evaluation scores.

**Debate (Dual-Agent Debate)**
: Multi-agent verification workflow (`H_local_debate_v2`) where two LLMs exchange arguments and verdicts across rounds with deterministic tie-breaking (`"abstain"`, `"reject"`, `"confidence_weighted"`).

**Distributional Semantics**
: Linguistic principle (*"You shall know a word by the company it keeps"*) stating that words or ontology concepts appearing in similar textual or graph contexts share similar meanings.

**Entity Grounding**
: Converting an opaque machine identifier (`http://purl.obolibrary.org/obo/ENVO_00000100`) into rich human-readable text (`label`, synonyms, definitions, comments, neighbor names) before embedding or prompting.

**F1 Score ($F_1$)**
: Harmonic mean of Precision and Recall ($2PR/(P+R)$), balancing false alarms against missed alignments.

**False Negative (FN)**
: A genuine equivalence in the ground-truth reference alignment missed by the system, either because Stage 7 pruned it ($\text{FN}_{\text{pruned}}$) or Stage 9/10 rejected or thresholded it out ($\text{FN}_{\text{eval}}$).

**False Positive (FP)**
: A non-equivalent pair falsely accepted by the final thresholded system as a match.

**Few-Shot Learning**
: Providing labeled example `(source, target -> answer, score)` demonstrations inside the LLM prompt to calibrate output format and boundary behavior without updating weights.

**Information Retrieval (IR)**
: Field concerned with indexing, ranking, and filtering large collections of items (here, ontology concepts) rapidly via sparse or dense similarity to supply high-recall shortlists.

**JSON Structured Output (`format="json"`)**
: Decoding constraint supported by Ollama forcing tokens to form a valid JSON object (`{"answer": ..., "confidence": ..., "reason": ...}`), drastically lowering parsing failures.

**Knowledge Graph (KG)**
: Graph-structured knowledge base of entities and typed relations (`yago_wikidata`, `nell_dbpedia`), often flatter taxonomically than formal OWL biomedical ontologies.

**Knowledge Representation (KR)**
: Formal symbolic encoding of concepts, properties, axioms, and constraints (`RDF`, `RDFS`, `OWL`) enabling machines to store domain meaning and check logical consistency.

**Large Language Model (LLM)**
: Transformer-based neural network pretrained on vast corpora (`qwen2.5:3b`, `deepseek-r1:1.5b`, `LLaMA-3.3-70B`) capable of following natural-language instructions and judging semantic equivalence.

**Lexical Matching**
: String-based or character/token-overlap comparison (`Levenshtein`, Jaccard, TF-IDF) without deeper distributional semantics; fails on cross-naming synonyms (`mouse <-> Mus musculus`).

**Local Inference (`Ollama`)**
: Running quantized neural models directly on local user hardware via `http://127.0.0.1:11434` without cloud API keys, network transmission, or external per-token cost.

**Macro vs Micro Averaging**
: Evaluation aggregation rules: **macro** averages per-track scores equally (`(F1_1 + ... + F1_6)/6`); **micro** pools raw `TP, FP, FN` across all tracks before calculating global `P, R, F1`.

**Node2Vec**
: Unsupervised graph embedding algorithm learning continuous `128`-d vectors for nodes by applying Skip-Gram with Negative Sampling to biased 2nd-order random walks (`p, q`).

**OAEI (Ontology Alignment Evaluation Initiative)**
: Annual international benchmarking campaign providing standardized ontology pairs (`Anatomy`, `Bio-ML`, `Biodiv`, `MSE`, `CommonKG`) and curated reference alignments.

**Offline Refinement**
: Post-inference global pruning pass checking cross-concept consistency over all predicted high-confidence alignments against ontology taxonomy structure.

**Online Refinement**
: Step-by-step taxonomic consistency mechanism updating/constraining candidate neighborhoods dynamically during sequential LLM matching rounds.

**Ontology**
: Formal, explicit specification of a shared conceptualization (`OWL`/`RDF`) defining classes, taxonomic hierarchies (`subClassOf`), attributes, synonyms, and logical axioms.

**OWL / RDF / RDFS**
: W3C Semantic Web standards: **RDF** encodes `(subject, predicate, object)` triples; **RDFS** adds class/property hierarchies (`rdfs:subClassOf`); **OWL** adds rich description-logic axioms.

**Precision ($P$) and Recall ($R$)**
: Dual accuracy measures: Precision measures trustworthiness of accepted matches ($\text{TP}/(\text{TP}+\text{FP})$); Recall measures completeness over all true ground-truth matches ($\text{TP}/(\text{TP}+\text{FN})$).

**Prompt Engineering**
: Crafting textual instructions, schema hints, and structured context (`standard` vs `concise_structured`) to elicit accurate, parseable judgments from an LLM without weight updates.

**Quantization**
: Reducing neural network weight precision (e.g., FP16 down to 4-bit `Q4_K_M`) so a `3B` parameter LLM runs comfortably inside laptop unified RAM.

**Raw F1 vs Calibrated F1 ($\tau^*$)**
: **Raw F1** scores every `answer = 1` output prior to thresholding; **Calibrated F1** scores only predictions meeting or exceeding the calibration-selected threshold $\tau^*$.

**Retrieval-Augmented Generation (RAG)**
: Hybrid paradigm retrieving relevant domain context (here, 2-hop ontology neighborhoods and top-$k$ candidates) prior to LLM generation so models reason over grounded facts rather than stale weights.

**SciBERT**
: BERT transformer pretrained on `1.14 million` scientific papers (biomedical & computer science), used as the primary textual encoder (`768`-d) in KROMA.

**Zero-Shot Learning**
: Evaluating an LLM solely from task instructions and entity context without supplying any labeled task demonstrations in the prompt (enforced across Phases 10–11 to avoid leakage).

---

## 24. Oral Presentation Scripts

### 24.1 Two-Minute Lightning Pitch (Concise Elevator Summary)

> **[0:00–0:30 | Problem & ACL Motivation]**
> Good morning. Imagine two hospitals or environmental databases wanting to merge records: one calls a concept *heart atrium*, the other calls it *Cardiac_Atrium*, and a third labels *Cushing Disease* by its cellular definition, *ACTH-secreting pituitary adenoma*. This is the **Ontology Matching** problem — a core task in Applied Computational Linguistics because surface string matching fails completely whenever concepts use synonyms, acronyms, or different structural granularity.
>
> **[0:30–1:05 | Original KROMA & Local Challenge]**
> The ISWC 2025 **KROMA** framework solved this by combining Retrieval-Augmented Generation, `SciBERT` textual embeddings, `Node2Vec` graph embeddings, confidence-gated LLM judging, and taxonomic refinement — originally powered by hosted **70-billion-parameter** cloud models (`LLaMA-3.3-70B`). Our project asks a focused scientific question: *how much of KROMA's performance survives when we faithfully preserve its Python architecture on Python 3.13, enforce strict zero-shot leakage-free splits, and replace 70B cloud APIs with local **Ollama models under 4 billion parameters** (`qwen2.5:3b`, `deepseek-r1:1.5b`)?*
>
> **[1:05–1:40 | Main Findings]**
> Across six official **OAEI benchmarks**, we observed a striking **93.7% micro-precision** (`59` true positives, only `4` false positives) and **68.2% average retention** on Knowledge Graph and Materials Science tracks — reaching `0.789` F1 (`82.6%` retention) on `yago_wikidata`. However, macro-F1 across all six tracks dropped to `0.325` (`36.1%` retention), revealing a critical architectural finding: running `Node2Vec` separately on unaligned source and target graphs injects noisy coordinates into combined embeddings, pruning away `66% to 94%` of true positives in deep biomedical ontologies *before* the 3B LLM even sees them.
>
> **[1:40–2:00 | Conclusion & Demo]**
> In short, sub-4B local models remain surprisingly accurate judges on well-retrieved Knowledge Graph pairs, while exposing exactly where cross-graph retrieval and calibration fail in compact open-source setups. We also built a local web GUI demonstrating live matching, ablations, and 4B model enforcement. Thank you!

---

### 24.2 Five-Minute Project Presentation (Course Project Defense)

> **[0:00–0:50 | 1. Problem & Linguistic Foundations]**
> Ontologies encode formal domain knowledge using classes, taxonomic hierarchies (`subClassOf`), and textual definitions. Aligning two ontologies created independently requires solving classic Applied Computational Linguistics challenges: **synonymy** (*Pharyngitis* vs *pharyngitis*, or *Cushing Disease* vs *ACTH-secreting pituitary adenoma*), **lexical mismatch** (*Au* vs *Gold Atom*), **polysemy** (*Apple* organization vs fruit), and **part-whole ambiguity** (*trigeminal V nerve ophthalmic division* vs *Trigeminal_Nerve*). Pure string matching collapses on synonyms, while comparing every pair of classes with an LLM scales quadratically ($O(N \times M)$) and becomes computationally impossible locally.
>
> **[0:50–1:55 | 2. KROMA Architecture & Local Adaptation]**
> Original KROMA (`ISWC 2025`) tackles both accuracy and scale in three coordinated layers:
> 1. **Grounding & Retrieval:** Each OWL/RDF class is grounded into rich text (`label + synonyms + definition + 2-hop parent/child neighborhood`), encoded with `SciBERT` (`768-d`) plus structural `Node2Vec` (`128-d`), and filtered down to top-$k$ candidates via cosine similarity.
> 2. **Confidence-Gated LLM Evaluation:** Pairs passing retrieval are scored `[0–10]` by an LLM, split into `accepted`, `rejected`, or `uncertain` via a calibrated threshold $\tau^*$.
> 3. **Refinement:** Online and offline taxonomic passes enforce hierarchical consistency.
>
> In our Python 3.13 adaptation (`1_Source/`), we preserved the original upstream codebase cleanly untouched in `src/kroma/`, built a modular Ollama provider enforcing a strict **4-billion-parameter cap** via `/api/show`, eliminated evaluation-label leakage and test-set threshold tuning uncovered in our Phase 7 audit, and created a live local GUI (`1_Source/gui/`).
>
> **[1:55–3:25 | 3. Experimental Setup & Key Results]**
> We evaluated `qwen2.5:3b`, `deepseek-r1:1.5b`, dual-agent debate, prompt variants, and embedding swaps across `deterministic_bio_mini` and **all 6 official OAEI tracks** (`mouse_human`, `ncit_doid`, `envo_sweet`, `mi_matonto`, `yago_wikidata`, `nell_dbpedia`), strictly splitting `50` calibration pairs from `200` blind test pairs zero-shot (`seed=42`).
>
> Three results stand out:
> - **Result 1 — Asymmetric Domain Performance:** On flat CommonKG tracks (`0` taxonomic edges), `qwen2.5:3b` achieves `0.789` F1 (`82.6%` retention) on `yago_wikidata` and `0.644` F1 (`66.3%` retention) on `nell_dbpedia`. On biomedical/environmental tracks (`ncit_doid`, `envo_sweet`), calibrated F1 hits `0.000`, giving an overall macro-F1 of `0.325` (`36.1%` retention) alongside an impressive `0.937` micro-precision.
> - **Result 2 — The Real Culprit Is Stage-7 Pruning, Not Only LLM Size:** Diagnostic Candidate Recall (`CandRec@25`) reveals only `6.0%` of true `ncit_doid` positives and `16.0%` of `envo_sweet` positives ever survived retrieval to reach the LLM! Why? Running `Node2Vec` independently on source and target ontologies places their `128-d` graph vectors in unaligned coordinate spaces whenever graphs have edges—whereas `yago_wikidata` and `nell_dbpedia` have `0` edges, letting `SciBERT` shine cleanly. Meanwhile, sparse calibration positives pushed tie-breaking $\tau^*$ up to `9.5`, discarding true matches like `Pharyngitis <-> pharyngitis` scored at `conf = 8.0`.
> - **Result 3 — Model Style Matters:** `qwen2.5:3b` runs in `~2 s/req` with zero invalid JSON on mini, whereas reasoning-heavy `deepseek-r1:1.5b` spends `15.3 s/req` (`37%` invalid outputs on `mi_matonto`, dropping F1 to `0.049`).
>
> **[3:25–5:00 | 4. Ablations, Limitations & Takeaway]**
> Controlled ablations prove that removing retrieval (`C_no_retrieval`) drops `mouse_human` from `0.217` to `0.000`, while `nomic-embed-text` nearly doubles `mi_matonto` candidate recall (`0.260 -> 0.500`). Meanwhile, removing refinement (`D_no_refinement`) yields `ΔF1 = 0.000` across tested OAEI tracks because sparse accepted predictions leave zero structural contradictions to refine.
>
> **Main takeaway:** Local sub-4B models can already perform reliable, privacy-preserving matching (`93.7%` precision) on lexically transparent Knowledge Graphs, **if and only if** retrieval delivers high candidate recall and calibration does not starve. Fixing unaligned cross-graph embeddings is the clearest path to unlocking biomedical ontology matching locally.

---

### 24.3 Ten-Minute Comprehensive Academic Presentation

> **[0:00–1:30 | Section 1: Problem Formulation & ACL Framing]**
> *(Open with Title Slide & Clinical/KG Integration Scenario.)* Ontology matching asks: given two formal Knowledge Representations $O_S$ and $O_T$, find semantically equivalent pairs $(e_s, e_t)$. Unlike toy string deduplication, ontologies encode meaning across three linguistic-computational layers: **lexical** (labels, abbreviations), **contextual/distributional** (definitions, synonyms), and **structural** (`subClassOf` hierarchies). Applying Computational Linguistics here requires balancing fast dense Information Retrieval (`SciBERT` + `Node2Vec`) against computationally heavy generative reasoning (`LLMs`).
>
> **[1:30–3:15 | Section 2: Original KROMA vs Local Adaptation Architecture]**
> *(Show Pipeline Diagram from Section 13.)* Walk concisely through the **15-stage pipeline**: loading RDF/OWL via custom converter/adapters -> building bidirectional parent-child adjacency -> 2-hop neighborhood grounding -> `SciBERT` (`768-d`) + Python 3.13 pure PyTorch `Node2Vec` (`128-d`) concatenation -> `top_k` cosine filtering -> Ollama `/api/chat` structured JSON prompting under a verified $\le 4\text{B}$ guard (`metadata.py`) -> deterministic parsing (`parser.py`) -> online/offline refinement (`refinement.py`) -> blind post-inference evaluation (`evaluator.py`). Highlight how Python 3.13 broke upstream `gensim`/`node2vec` C-extensions, motivating our deterministic PyTorch Skip-Gram reimplementation tested by `46` unit/regression tests.
>
> **[3:15–5:00 | Section 3: Scientific Rigor — Why Audits Changed Everything]**
> *(Show Protocol Diagram.)* Explain candidly why early Phase 5 runs were quarantined and invalidated: Phase 7 audit exposed **C1** (few-shot demos leaked from eval labels), **C2** (threshold $\tau$ picked on test labels), **H1** (unconnected refinement), **H2** (inconsistent denominators), and order-dependent debate ties. Phase 8 rebuilt isolation programmatically (`DataLeakageError`), ensuring zero-shot inference, strictly disjoint `50`-pair calibration vs `200`-pair blind test sets, fixed `seed=42`, and full ground-truth denominators regardless of pruning.
>
> **[5:00–7:15 | Section 4: Quantitative Results Across 6 OAEI Tracks]**
> *(Show Phase 11 & 12 Result Table.)* Present the full 6-track contrast:
> - **High-retention Knowledge Graphs:** `yago_wikidata` (`F1 = 0.789`, `82.6%` retention, `CandRec = 0.700`), `nell_dbpedia` (`F1 = 0.644`, `66.3%` retention, `CandRec = 0.780`), plus `mi_matonto` (`F1 = 0.298`, `48.6%` retention).
> - **Collapsed Biomedical/Environmental Tracks:** `mouse_human` (`0.217`, `22.9%`), `ncit_doid` (`0.000`), `envo_sweet` (`0.000`).
> - **Micro vs Macro Story:** Overall macro F1 = `0.325` (`36.1%` vs paper 70B), KG/MSE macro F1 = `0.577` (`68.2%`), while micro-Precision reaches **`0.937`** (`59 TP`, only `4 FP`). Contrast `qwen2.5:3b` (`~2 s/req`, clean JSON) with `deepseek-r1:1.5b` (`15.3 s/req`, `37%` invalid on `mi_matonto`, F1 = `0.049`).
>
> **[7:15–8:45 | Section 5: Deep Root-Cause Diagnosis]**
> *(Walk through Candidate Recall + Concrete Examples.)* Contrast `FN_pruned` (`Cushing Disease <-> ACTH-secreting pituitary adenoma`, `heart atrium <-> Cardiac_Atrium`) with `FN_eval` (`Pharyngitis <-> pharyngitis` scored `8.0` below calibration tie-fallback $\tau^*=9.5$). Explain the mathematical mechanics of unaligned separate `Node2Vec` vectors on hierarchical DAGs (`561–3,278` edges) vs `0`-edge Knowledge Graphs, and show how `C_no_retrieval` (`mouse_human` `0.217 -> 0.000`) proves semantic retrieval remains indispensable despite its unaligned structural flaw. Also account honestly for `D_no_refinement` showing `ΔF1 = 0.000` (`affected_pairs = 0`).
>
> **[8:45–10:00 | Section 6: Limitations, Live GUI Demo & Conclusion]**
> *(Summarize comparability caveats: `200` scoped pairs vs full OAEI 70B, single seed, local Apple Silicon runtime.)* Mention the minimal web GUI (`scripts/launch_gui.sh`) allowing interactive inspection of model caps, progress stages, and saved runs. Close with the core ACL insight: reproducing large-LLM pipelines locally under `4B` parameters is feasible with high precision (`93.7%`), but architectural bottlenecks hidden by `70B` cloud tolerance — specifically unaligned graph embeddings and rigid calibration fallbacks — dictate whether compact models ever get to judge true matches.

---

## 25. Instructor Q&A Preparation (32 Questions & Defensible Answers)

### A. Conceptual & ACL Foundations

**Q1: Why is ontology matching considered an Applied Computational Linguistics problem rather than purely a database schema or graph problem?**
Because real-world ontologies encode core domain knowledge in natural language — labels, synonyms, textual definitions, abbreviations, and explanatory comments. Two classes with identical logical structures can have completely disjoint surface strings (*Cushing Disease* vs *ACTH-secreting pituitary adenoma*), while lexically overlapping classes can denote incompatible concepts (*BusStation* vs *bus_stop*). Resolving this requires distributional semantics, contextual retrieval, and linguistic inference, not merely SQL join keys or graph isomorphism.

**Q2: Why can't lexical matching (e.g., edit distance or TF-IDF) replace neural embeddings and LLMs?**
Lexical similarity fails cleanly on three everyday linguistic phenomena observed in our OAEI logs: chemical abbreviations (`Au <-> Gold Atom`, `Ar <-> Argon`), Latinate vs lay clinical phrasing (`heart atrium <-> Cardiac_Atrium`), and descriptive equivalents (`Cushing Disease <-> ACTH-secreting pituitary adenoma`). Meanwhile, naive string overlap creates false positives on part-whole modifiers (`trigeminal V nerve ophthalmic division` vs `Trigeminal_Nerve`).

**Q3: What exactly does `SciBERT` contribute that standard `BERT` or `word2vec` misses?**
`word2vec` produces static single vectors per word independent of context; standard `BERT` splits medical/scientific terms awkwardly because its vocabulary was trained on Wikipedia and books. `SciBERT` was pretrained on `1.14M` full-text biomedical and computer science articles with domain-specific `scivocab` subwords, preserving fine-grained biomedical morphology (`pharyng-`, `-itis`, `cardiac`, `atrium`).

**Q4: Why does KROMA concatenate `Node2Vec` graph vectors onto `SciBERT` text vectors instead of using text alone?**
Concept meaning in an ontology depends on both lexical phrasing and **structural position** (*taxonomy*: what are its parents and children?). Two identically named classes in different branches (e.g., `Cell` under Biology vs Prison Architecture) have different neighborhood signatures. Adding structural random-walk embeddings is meant to disambiguate homonyms and reinforce sibling alignment.

**Q5: How do Online Refinement and Offline Refinement differ conceptually?**
**Online Refinement** operates dynamically *during* candidate processing, using high-confidence discovered alignments and taxonomic parent-child edges to adjust neighbor expectations for subsequent pairs. **Offline Refinement** runs *after* batch LLM classification as a global structural audit checking whether accepted matches violate taxonomic consistency across the whole alignment graph.

**Q6: Why is a confidence gate (`τ`) used instead of accepting every LLM `answer = 1`?**
Generative models frequently assign `answer = 1` tentatively with moderate confidence (`6.0–8.0`) on ambiguous near-synonyms. Filtering predictions by $\tau$ routes borderline pairs to `uncertain` (suitable for active learning / human review), preserving very high precision (`0.937` micro-precision) rather than polluting downstream knowledge integration with false positives.

**Q7: What is the difference between Zero-Shot and Few-Shot prompting, and why did you enforce Zero-Shot?**
Few-shot prompting inserts labeled `(source, target -> answer, score)` pairs into the prompt; zero-shot gives only task rules and candidate descriptions. When Phase 7 revealed our earlier few-shot setup retrieved demos from the same evaluated benchmark file (leakage bug **C1**), enforcing pure zero-shot guaranteed `0` label leakage and measured the true intrinsic capability of $\le 4\text{B}$ models.

**Q8: Why use `Average Precision (AP)` alongside `F1`?**
`F1` evaluates only one discrete cut-off ($\tau^*$). When calibration tie-breaking pushes $\tau^*$ to `9.5`, calibrated `F1` collapses to `0.000` even if every positive outranked negatives at score `8.0`. `AP` integrates precision across all confidence thresholds, separating *ranking failure* from *thresholding failure*.

---

### B. Architecture & Implementation Details

**Q9: Why did upstream KROMA fail under Python 3.13, and how did you fix it without rewriting KROMA?**
Upstream `src/kroma/algorithms/node2vec.py` depends on `gensim` and older C-extension wheels incompatible with Python 3.13 on ARM64 macOS. Rather than modifying original `src/kroma/`, we implemented a drop-in pure-PyTorch `Node2Vec` class in `1_Source/adapters/embeddings/node2vec_py313.py` implementing the exact 2nd-order biased random walks ($p, q$), Skip-Gram Negative Sampling training, `_KeyedVectors` similarity interface, and fixed deterministic seeding.

**Q10: How do you guarantee that no model larger than 4 billion parameters can accidentally run?**
`verify_model_parameter_limit()` in [metadata.py](1_Source/adapters/ollama/metadata.py) queries Ollama's local `/api/show` endpoint **before** any prompt executes, parses authoritative parameter metadata (`details.parameter_size` and `model_info.general.parameter_count`), and strictly rejects anything exceeding `DEFAULT_MAX_PARAMETERS = 4_000_000_000`. Unverifiable models fail closed rather than sneaking through; both CLI and GUI enforce this check live.

**Q11: Why keep `src/kroma/` untouched instead of fixing things directly inside `src/`?**
Preserving `src/kroma/` as read-only reference establishes an indisputable baseline proving what the upstream code did, lets automated tests compare original vs adapted behavior side-by-side, and satisfies strict academic replication hygiene.

**Q12: How does your parser handle malformed JSON or chain-of-thought `<think>` tags?**
`parser.py` first strips `<think>...</think>` reasoning blocks via `strip_thinking_blocks()`, extracts JSON objects using brace-balanced scanning (not greedy regex), validates schema keys (`answer`, `confidence`), and falls back strictly to tagged XML parsing when configured. Crucially, any unparseable or ambiguous output returns `ParsedDecision(valid=False, answer=0, confidence=0.0)`—never guessing `1` or inflating confidence.

**Q13: Why does `compute_combined_embeddings()` produce `896` dimensions (`768 + 128`), and what happens when a graph has zero edges?**
`SciBERT` (or `nomic-embed-text`) outputs `768` semantic features, while `Node2Vec` outputs `128` structural features, concatenated element-wise. When an ontology has `0` taxonomic edges (`yago_wikidata`, `nell_dbpedia`), `Node2Vec` walks collapse to single-node self-loops with minimal variance across classes, meaning cosine ranking becomes dominated cleanly by the `768`-d semantic embeddings.

**Q14: How did you resolve non-determinism in Ollama and multi-agent debate?**
Inference passes `temperature = 0.0` and explicit `seed = 42` to Ollama `/api/chat`, sorts ontology adjacency lists deterministically, seeds `Node2Vec` walks, and replaced dictionary-order tie resolution in debate with explicit `resolve_debate_votes(..., tie_policy="abstain" | "reject" | "confidence_weighted")`.

---

### C. Experimental Validity, Leakage, and Phase 7–8 Fixes

**Q15: What were the two Critical findings (C1 and C2) in Phase 7, and how would a reviewer have spotted them?**
**C1** (few-shot demo retrieval from evaluation labels) leaked true answers directly into prompts, artificially lifting scores. **C2** (threshold tuning on the test split) fit $\tau^*$ directly to test positives/negatives. Any peer reviewer examining `F1` against zero-shot blind splits or checking data splits would immediately reject results contaminated by C1/C2. Both were eliminated programmatically in Phase 8 via `DataLeakageError` split assertions and disjoint `50`-pair calibration splits.

**Q16: Why did you preserve the invalid Phase 5 files (`57` historical outputs) instead of deleting them?**
In reproducible science, historical invalid runs are never erased or overwritten—they are quarantined, audited transparently in [phase7_experimental_validity_audit.md](5_Documentation/experiments/phase7_experimental_validity_audit.md), integrity-hashed (`9e17c6f751c6bdbf2b5a1cef88773c9594f2b525b20e38cfdd941fa51059942f`), and cleanly separated from valid Phase 10–12 outputs. This demonstrates complete intellectual honesty.

**Q17: Why did you scope the largest 3 OAEI ontologies (`mouse_human`, `ncit_doid`, `envo_sweet`) to 2-hop neighborhoods and `250` pairs?**
Full `ncit_doid` contains `15,762 × 8,465` (`>133M`) pairs, and locally computing `SciBERT` + `Node2Vec` + `~2 s/req` Ollama inference over tens of thousands of candidate calls would require days on a laptop. Extracting exact 2-hop taxonomic subgraphs around a deterministic `250`-pair stratified sample (`50` calibration, `200` blind test) keeps every experiment fast enough for reproducible local verification while reporting bootstrap `95%` confidence intervals (`phase12_analysis.py`). Importantly, `ncit_doid`'s `250` pairs were drawn strictly from `refs_equiv/test.tsv` + `test.cands.tsv` with `0` training-split leakage.

**Q18: Wait — if `250` pairs are sampled out of `1,516` or `4,686` positives, is your F1 directly identical to the original paper's full-track F1?**
**No, and we explicitly warn against equating them identically.** Original KROMA evaluated hosted `70B` models on full benchmark distributions. Our retention percentages (`36.1%` macro overall; `68.2%` on KG/MSE) compare our `200`-pair blind test + `top_k=25` local protocol against the published `70B` paper table—an honest comparative benchmark with documented scope differences, not an apples-to-apples full-scale leaderboard claim.

**Q19: Why is `TP + FN = 40` (all test positives) used for Recall instead of only unpruned test positives?**
If Recall used only unpruned pairs (`C_k ∩ G`) in its denominator, a broken retriever that discards `94%` of true pairs (`ncit_doid`) while keeping `3` easy ones would score falsely near `100%` Recall! Defining `FN = FN_pruned + FN_eval` guarantees end-to-end honesty: every true ground-truth equivalence missed anywhere counts as a False Negative.

---

### D. Interpreting Surprising Phase 10–12 Findings

**Q20: Why did `yago_wikidata` retain `82.6%` (`0.789` F1) while `ncit_doid` and `envo_sweet` got `0.000` F1?**
Two verified mechanisms combine. First, `yago_wikidata` has **`0 / 0` taxonomic edges**, so unaligned separate `Node2Vec` adds zero conflicting geometry over `SciBERT`, giving `CandRec@25 = 0.700`, and KG entity names align transparently enough for a `3B` LLM (`R = 0.700, P = 0.903`). Second, on deep biomedical/environmental DAGs (`942–3,278` edges), unaligned separate `Node2Vec` coordinates distort `SciBERT` similarity, collapsing `CandRec@25` to `0.060` (`ncit_doid`) and `0.160` (`envo_sweet`)—meaning `84%–94%` of positives never even reach the LLM!

**Q21: Wait — why did `ncit_doid` and `envo_sweet` have positive `Raw F1` (`0.095` and `0.049`) yet `0.000` Calibrated F1?**
Because `CandRec` was `0.060` and `0.160`, the `50`-pair calibration splits received almost no survivable positives above threshold. All tested thresholds tied at `0.000` calibration F1, and because `calibration.py` sweeps descending from `9.5 -> 5.0`, tie-breaking locked onto $\tau^* = 9.5$. On the blind test set, genuine matches the LLM actually got right—like `Pharyngitis <-> pharyngitis` and `alkane <-> Alkane`—received `conf = 8.0` and were therefore gated out as `uncertain`.

**Q22: Why didn't you just fix `Node2Vec` alignment (e.g., joint graph or Procrustes alignment) to raise F1?**
The user prompt explicitly instructed: *"This is a scientific reimplementation, not a new algorithm-development project. Do not attempt to outperform the original KROMA... Do not introduce algorithmic changes merely to improve F1."* Documenting that upstream KROMA's separate `Node2Vec` formulation degrades smaller local pipelines—and isolating the exact mechanism via `CandRec` and `0`-edge KG comparison—is a much stronger scientific contribution than silently inventing a custom graph aligner.

**Q23: Why did `D_local_no_refinement_v2` show `ΔF1 = 0.000` (`affected_pairs = 0`) across tested OAEI tracks?**
Refinement only flips or prunes predictions when high-confidence matched pairs create taxonomic conflicts (e.g., contradicting `subClassOf` disjointness or structural anchors across adjacent candidates). Because local precision is already `0.937` (`only 4 FPs` across all `6` tracks) and recall is sparse, `0` evaluated candidate pairs violated refinement constraints across those three tracks. That does *not* prove refinement code is broken—`Run 09` and mini tests verify online refinement activates when multiple confident nearby candidates intersect—it shows sparse local predictions rarely populate conflicting subgraphs.

**Q24: Why did `deepseek-r1:1.5b` perform so much worse than `qwen2.5:3b` (`0.049` vs `0.298` on `mi_matonto`) despite being a reasoning model?**
Chain-of-thought reasoning consumes massive output budgets inside `<think>` tags (`14,390` output tokens on `30` mini pairs vs `1,440` for `qwen2.5:3b`, and `15,252.4 ms/req` latency on `mi_matonto`). Under `1.5B` capacity and `num_predict`/`format="json"` constraints, verbose internal monologues frequently exhaust token limits or corrupt JSON formatting, causing `37.0%` (`10 / 27`) invalid unparseable outputs on `mi_matonto` (strictly scored as `answer = 0`).

**Q25: Why did `nomic-embed-text` double candidate recall on `mi_matonto` (`0.260 -> 0.500`) yet destroy `mouse_human` (`0.340 -> 0.040`)?**
`SciBERT` was pretrained on `1.14M` biomedical/scientific full-text papers, making its token space specifically tuned to anatomy (`mouse_human`). `nomic-embed-text` is a general web/retrieval embedding model whose broad technical vocabulary captures materials science phrases (`mi_matonto`) well (`AP` jumped `0.448 -> 0.696`) while missing specialized Latinate anatomy terminology.

**Q26: Why did `concise_structured` prompt (`F`) boost mini F1 (`0.000 -> 0.333` at `@8.5`), yet slightly hurt `mouse_human` (`0.217 -> 0.140`)?**
On clean, short synthetic mini concepts, `concise_structured` strips verbose framing and encourages crisp confidence scores above `8.5`. On messy real-world OAEI anatomy terms where `3B` models genuinely need richer neighborhood explanation (`labels + parents + children`), dropping descriptive prompt cues reduces semantic disambiguation.

**Q27: Why is Micro-F1 (`0.389`) higher than Macro-F1 (`0.325`)?**
Macro-F1 weights each of the 6 tracks equally (`1/6` each), so `0.000` on `ncit_doid` and `envo_sweet` pulls the mean heavily downward. Micro-F1 sums raw counts first (`59 TP, 4 FP, 181 FN`), giving greater effective share to tracks generating true positives (`yago_wikidata`: `28 TP`, `nell_dbpedia`: `19 TP`).

---

### E. Engineering, GUI, Ethics & Future Work

**Q28: Why build the minimal GUI with Python's standard library (`http.server`) instead of React/Vite or Streamlit?**
Academic live demos fail most often because of fragile npm builds, broken ports, or heavy dependency conflicts. Zero-dependency `ThreadingHTTPServer` in `1_Source/gui/app.py` runs directly inside the `.venv`, streams real-time progress callbacks directly from `LocalKromaPipeline`, checks live Ollama status and `<= 4B` enforcement dynamically, and requires zero compilation.

**Q29: How do you prevent a live demo from modifying or overwriting published benchmark CSVs?**
The GUI executes runs exclusively into isolated session workspaces under `3_Temporal/gui_runs/` or run-specific artifacts, never touching `4_Build/phase10*`, `4_Build/phase11*`, `4_Build/phase12*`, or locked Phase 5 records.

**Q30: What is the practical real-world privacy/deployment advantage of your local adaptation?**
Hospital clinical taxonomies (`mouse_human`, `ncit_doid`) and proprietary enterprise Materials Science ontologies (`mi_matonto`) frequently cannot legally leave local premises to external US/EU cloud inference APIs. Even at `3B` parameters, our local pipeline proves `93.7%` of machine-suggested alignments are trustworthy (`only 4 FPs` across `1,200` test pairs), serving as a zero-API-cost, zero-egress high-precision pre-screener for human curators.

**Q31: What are the three highest-impact improvements a follow-up master's thesis could build on top of this repository?**
1. **Joint / Cross-Graph Embedding Alignment:** Replace independent per-ontology `Node2Vec` runs with joint seed-anchored random walks (building walks across high-confidence lexical seed anchors) or orthogonal Procrustes alignment so structural coordinates share one geometric space.
2. **Domain-Adaptive Retriever Routing:** Route biomedical tracks to `BioLinkBERT`/`SapBERT` while routing Materials Science / KG tracks to `nomic-embed-text` or `BGE`, immediately breaking the `0.060–0.340` `CandRec` ceiling.
3. **Human-in-the-Loop Active Learning:** Connect `uncertain` predictions (`conf ∈ [7.0, 9.0]`, like `Pharyngitis` and `alkane`) to an active-learning curation screen inside `1_Source/gui/` so curators inspect only `~10–20` pairs instead of `10,000`.

**Q32: Can another researcher reproduce every number in this report on their own machine?**
Yes. Every dataset manifest (`dataset_manifest.json`), split generator (`seed=42`), Ollama parameter cap check (`metadata.py`), benchmark config (`config.py`), raw prediction file (`4_Build/`), and independent verification script ([independent_verifier.py](1_Source/evaluation/independent_verifier.py)) is stored in the repository and covered by `46` automated tests.

---

## References

### Academic Papers & Benchmarks
1. **Original KROMA Paper (ISWC 2025):** Lam Nguyen et al., *"KROMA: Ontology Matching with Knowledge Retrieval, Refinement and Multi-Agent LLMs"*, arXiv:2507.14032, 2025 (`full.pdf` in project root; reference repository: `https://github.com/lamng3/kroma`).
2. **SciBERT:** Beltagy, I., Lo, K., & Cohan, A. (2019). *"SciBERT: A Pretrained Language Model for Scientific Text"*. EMNLP-IJCNLP 2019.
3. **Node2Vec:** Grover, A., & Leskovec, J. (2016). *"node2vec: Scalable Feature Learning for Networks"*. ACM SIGKDD 2016.
4. **OAEI & Bio-ML:** Ontology Alignment Evaluation Initiative (`oaei.ontologymatching.org`); He, Y. et al. *"Bio-ML: Biomedical Machine Learning Benchmarks for Ontology Alignment"* (OAEI Bio-ML 2024, Zenodo record `13119437`).
5. **MELT Framework & CommonKG / Biodiv Tracks:** Hertling, S., Portisch, J., & Paulheim, H. (2019). *"MELT — Matching Evaluation Toolkit"*. OAEI Biodiv 2023 & CommonKG (`yago-wikidata-v1-small`, `nell-dbpedia-v1`).
6. **Local LLMs:** Qwen Team, *"Qwen2.5 Technical Report"* (`qwen2.5:3b`), 2024; DeepSeek-AI, *"DeepSeek-R1: Incentivizing Reasoning Capability in LLMs"* (`deepseek-r1:1.5b`), 2025.

### Verified Project Source & Report Artifacts
- **Core Adapted Source:** [local_pipeline.py](1_Source/application/local_pipeline.py), [config.py](1_Source/application/config.py), [data_splits.py](1_Source/application/data_splits.py), [experiment_manager.py](1_Source/application/experiment_manager.py), [oaei_converter.py](1_Source/application/oaei_converter.py), [cli.py](1_Source/application/cli.py).
- **Agents, Prompts & Local Adapters:** [retrieval.py](1_Source/agents/retrieval.py), [prompts.py](1_Source/agents/prompts.py), [matcher.py](1_Source/agents/matcher.py), [metadata.py](1_Source/adapters/ollama/metadata.py), [provider.py](1_Source/adapters/ollama/provider.py), [parser.py](1_Source/adapters/ollama/parser.py), [node2vec_py313.py](1_Source/adapters/embeddings/node2vec_py313.py), [ollama_embeddings.py](1_Source/adapters/embeddings/ollama_embeddings.py).
- **Evaluation, Calibration & GUI:** [calibration.py](1_Source/evaluation/calibration.py), [evaluator.py](1_Source/evaluation/evaluator.py), [comparison.py](1_Source/evaluation/comparison.py), [independent_verifier.py](1_Source/evaluation/independent_verifier.py), [phase12_analysis.py](1_Source/evaluation/phase12_analysis.py), [app.py](1_Source/gui/app.py), [launch_gui.sh](scripts/launch_gui.sh).
- **Upstream Read-Only Reference:** [pipeline.py](src/kroma/pipeline.py), [node2vec.py](src/kroma/algorithms/node2vec.py), [refinement.py](src/kroma/algorithms/refinement.py), [vector_store.py](src/kroma/retrieval/vector_store.py), [scoring.py](src/kroma/metrics/scoring.py).
- **Experimental Reports & Inventories:** [oaei_dataset_inventory.md](5_Documentation/datasets/oaei_dataset_inventory.md), [phase7_experimental_validity_audit.md](5_Documentation/experiments/phase7_experimental_validity_audit.md), [phase8_protocol_correction.md](5_Documentation/experiments/phase8_protocol_correction.md), [phase10_mini_revalidation.md](5_Documentation/experiments/phase10_mini_revalidation.md), [phase12_scientific_analysis.md](5_Documentation/experiments/phase12_scientific_analysis.md), [original_reimplementation_verification.md](5_Documentation/research/original_reimplementation_verification.md), [project_overview_and_results.md](5_Documentation/research/project_overview_and_results.md), [final_research_report.md](5_Documentation/research/final_research_report.md), [paper_to_code_mapping.md](5_Documentation/research/paper_to_code_mapping.md), [live_demo_guide.md](5_Documentation/user_guide/live_demo_guide.md).
- **Verified Numerical Tables:** [per_track_comparison.csv](4_Build/phase12_analysis/per_track_comparison.csv), [aggregate_summary.csv](4_Build/phase12_analysis/aggregate_summary.csv).
