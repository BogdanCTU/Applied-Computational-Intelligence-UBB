# KROMA Local V2 — Presentation Notes
**Duration: Maximum 10 minutes | 10 slides | Approximately 45–55 seconds per slide**

---

## Slide 1 — The Problem: Ontology Matching
**Time: 45 seconds**

"Different ontologies can describe the same concept using different terminology.

For example, one ontology might use 'Kidney', while another uses 'Renal organ'.

The challenge is to determine whether these concepts represent the same meaning, despite having different labels and potentially different structures.

KROMA addresses this problem by automatically classifying concept pairs as matches or non-matches.

Our implementation focuses on reproducing this process using locally running language models."

---

## Slide 2 — Research Goal: Original KROMA vs Local KROMA
**Time: 50 seconds**

"The main objective was to adapt the original KROMA methodology to run entirely on a local computer.

We preserved its main components: knowledge retrieval, graph-based representations, LLM decisions, and graph refinement.

The main difference is the execution environment.

Instead of hosted model APIs, we use Ollama with models strictly limited to four billion parameters.

We also implemented local datasets, a browser interface, command-line execution, and reproducible experiments.

Our default model is Qwen2.5 3B, with approximately 3.09 billion parameters."

---

## Slide 3 — Retrieval: Text and Graph Context
**Time: 55 seconds**

"Before making a decision, KROMA collects information from multiple sources.

First, SciBERT generates a 768-dimensional vector representing the semantic meaning of each concept.

Second, Node2Vec generates a 128-dimensional vector representing its position in the ontology graph.

We concatenate these representations into one 896-dimensional vector.

The system then uses cosine similarity and a local Vector Store to retrieve the three most similar background concepts from each ontology.

Additional context includes synonyms, parents, children, dictionaries, and up to five demonstration examples.

All this information is provided to the local language model through the RAG process."

---

## Slide 4 — Decision and Graph Refinement
**Time: 55 seconds**

"Qwen2.5 3B receives the retrieved information and produces a Yes or No decision, together with a confidence score between zero and ten.

We apply a confidence threshold of 8.5.

If the confidence is at least 8.5, the decision is accepted and used to update the equivalence classes.

Positive decisions can merge concept groups, while negative decisions preserve their separation.

If confidence is below 8.5, the pair is marked uncertain, excluded from graph refinement, and exported for human review.

Additionally, every five pairs, the system performs graph compression and updates node ranks."

---

## Slide 5 — Datasets and Implementation
**Time: 45 seconds**

"The implementation supports seven local datasets covering biomedical concepts, anatomy, diseases, general knowledge, environmental knowledge, and materials science.

The application uses Python 3.13 and Ollama for local inference.

Users can interact with the system through either a command-line interface or a browser-based GUI.

The GUI allows users to select the model, dataset, and configuration, execute matching experiments, monitor progress, inspect decisions, and export results.

The objective was to deliver a complete and reproducible application rather than just an isolated matching algorithm."

---

## Slide 6 — Initial Experimental Results
**Time: 50 seconds**

"We initially evaluated Qwen2.5 3B using samples of 40 pairs from each dataset.

The best result was obtained on NELL-DBpedia, with an F1 score of 0.909.

Mouse-Human achieved 0.850, YAGO-Wikidata 0.829, and ENVO-SWEET 0.780.

The lowest result was NCIT-DOID, with 0.686.

An important observation is that precision was higher than recall across all datasets.

This indicates that the system was generally reliable when predicting matches, but still missed some valid correspondences.

Improving recall remains an important objective."

---

## Slide 7 — Component and Model Comparison
**Time: 50 seconds**

"We also investigated the contribution of individual components.

On Mouse-Human, the complete method achieved an F1 score of 0.850.

Removing retrieval reduced it to 0.375, while removing refinement reduced it to 0.629.

This demonstrates the significant contribution of retrieval to the overall pipeline.

We also compared two local models on the small biomedical demonstration.

Qwen2.5 3B achieved an F1 score of 1.000, compared with 0.286 for DeepSeek 1.5B.

These results indicate that both retrieval quality and model capacity influence matching performance."

---

## Slide 8 — Small Biomedical Demonstration
**Time: 55 seconds**

"This experiment demonstrates the complete pipeline using Qwen2.5 3B and the confidence threshold of 8.5.

The dataset contains 12 pairs: six matches and six non-matches.

The presentation reports 12 correct predictions and an F1 score of 1.000.

Consider three examples.

Cardiac muscle and myocardium were correctly identified as equivalent.

Pulmonary vein and pulmonary artery were correctly identified as different, despite their high cosine similarity of 0.967.

The third example illustrates an uncertain decision that requires human review.

The important observation is that textual similarity alone cannot establish semantic equivalence."

---

## Slide 9 — Full Local Dataset Experiments
**Time: 50 seconds**

"Beyond the small demonstration, we executed experiments using larger datasets through the graphical interface.

NELL-DBpedia contained 242 pairs and achieved an F1 score of 0.874, with a runtime of approximately 16.8 minutes.

ENVO-SWEET contained 1,000 pairs and achieved an F1 score of 0.747, with a runtime of approximately 62.6 minutes.

These experiments demonstrate that the application can process larger datasets entirely locally.

The different results also highlight the influence of ontology complexity and dataset characteristics on matching performance."

---

## Slide 10 — Conclusion and Future Work
**Time: 55 seconds**

"To conclude, we successfully reimplemented the main KROMA methodology using small local language models.

We developed a functional application with local inference, graph refinement, knowledge retrieval, a browser interface, and reproducible experiments.

The implementation achieved an overall precision of 93.65 percent.

However, comparison with the original KROMA demonstrates a performance gap, particularly on more complex datasets.

Future work will focus on improving candidate retrieval, confidence calibration, and text and graph embeddings.

Our main conclusion is that KROMA can successfully operate with small local language models, providing an alternative to cloud-based systems, although matching accuracy and recall still require improvement.

Thank you for your attention. The project is available on GitHub."
