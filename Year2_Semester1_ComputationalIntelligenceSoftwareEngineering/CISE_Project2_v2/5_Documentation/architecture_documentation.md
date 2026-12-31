# Architecture Documentation

## 1. Overview

This system is a locally executable Machine Learning classifier for C# source code. Given a C# method or complete C# class, it predicts one of two labels:

- **`Clean (0)`** — no known bug pattern detected.
- **`Bugged (1)`** — the code looks likely to contain a defect.

Everything runs offline after setup: parsing, feature extraction, training, evaluation, CLI prediction, and the Streamlit web interface.

---

## 2. System Architecture Diagram

```mermaid
flowchart TD
    Input["C# Input (Method, Class, .cs File, or .sln Project)"]
    CLI["CLI (1_Source/application/cli.py)"]
    GUI["Streamlit GUI (1_Source/application/app.py)"]
    Engine["Inference Engine (1_Source/application/inference.py)"]

    Parser["Tree-sitter C# Parser (csharp_parser.py)"]
    AST["AST & Dataflow Features (ast_features.py, enhanced_ast_features.py)"]
    Roslyn["Roslyn .NET 9 Analyzer (roslyn_analyzer/Program.cs)"]
    Context["Project Context Resolver (context_resolver.py, roslyn_context_features.py)"]
    Blocks["AST Block Decomposer (localized_block_model.py)"]
    TFIDF["Lexical & AST N-Gram TF-IDF"]

    Models["Saved Models (4_Build/models/best_model/)"]
    Out["Prediction JSON / GUI Output (Label, Probabilities, Threshold, Latency)"]

    Input --> CLI
    Input --> GUI
    CLI --> Engine
    GUI --> Engine

    Engine --> Parser
    Parser --> AST
    Parser --> TFIDF
    Parser --> Roslyn
    Context --> Roslyn
    Parser --> Blocks

    AST --> Models
    Roslyn --> Models
    TFIDF --> Models
    Blocks --> Models

    Models --> Out
```

---

## 3. Main Modules and Responsibilities

The source code under `1_Source/` is organized into four clear layers:

| Folder | Main Modules | Responsibility |
|---|---|---|
| `1_Source/application/` | `app.py`, `views/`, `components/`, `ui_state.py`, `cli.py`, `inference.py`, `config.py`, `demo_samples.py` | User interface (Streamlit GUI + CLI), central paths/config, demo loader, and offline inference engine. |
| `1_Source/dataset/` | `collectors/`, `preprocessors/`, `validators/`, `canonical_builder.py`, `dataset_builder.py`, `schema.py` | Data collection, C# parsing, AST and Roslyn feature extraction, deduplication, label verification, confounder audits, and repository-family-disjoint splitting. |
| `1_Source/models/` | `baseline.py`, `improved_models.py`, `localized_block_model.py`, `embedding_extractor.py`, `embedding_models.py`, `codebert_classifier.py`, `trainer.py`, `evaluator.py`, `cv_evaluator.py`, `error_analyzer.py`, `experiment_manager.py`, `learning_curve.py` | Model architectures, training, validation-only threshold selection, cross-validation, held-out evaluation, error analysis, and model registry. |
| `1_Source/utilities/` | `io_utils.py`, `logging_utils.py`, `seed_utils.py` | Atomic JSON/JSONL/Parquet/CSV helpers, logging setup, deterministic seeds, and device selection (`cpu`/`mps`/`cuda`). |

---

## 4. How Source Code Moves Through the Application

1. **Input check**: The CLI (`predict`) or GUI (`Classify`) receives raw C# text or a `.cs` file. Empty or obviously non-C# inputs are rejected with a clear warning.
2. **Cleaning and parsing**: `clean_raw_code()` removes BOM characters and extra blank lines. `parse_csharp()` parses the code with `tree-sitter-c-sharp` and detects whether it is a `Method` or a `Class`. If a standalone method has no enclosing class, it is temporarily wrapped in `class __Wrapper__ { ... }` so C# parsing succeeds.
3. **Optional project context**: If the user passes `--project path/to/Project.sln` (or `.csproj`), `roslyn_context_features.py` invokes the `.NET 9` Roslyn analyzer over the project workspace.
4. **Feature extraction**: Depending on the loaded model, the engine extracts lexical tokens, AST node sequences, numeric AST/dataflow features, Roslyn semantic/context features, or localized block features.
5. **Model scoring**: The saved scikit-learn / ensemble pipeline outputs a probability $p(\text{Bugged}) \in [0, 1]$.
6. **Decision thresholding**: If $p(\text{Bugged}) \ge \text{threshold}$, the result is `Bugged`. Otherwise it is `Clean`. The threshold is frozen during validation and never tuned on test data.
7. **Output formatting**: The engine returns the label, both class probabilities, the threshold, detected construct (`Method`/`Class`), syntax status, latency in milliseconds, project-context diagnostics, and a statistical disclaimer.

---

## 5. How Tree-sitter and Roslyn Work Together

| Tool | What It Provides | Strengths | Limitations |
|---|---|---|---|
| **Tree-sitter (`tree-sitter-c-sharp`)** | Fast syntactic AST parsing for any C# method or class. | Works without compilation or external libraries. Handles standalone snippets cleanly. | Does not know types defined in other files or NuGet packages. |
| **Roslyn (`.NET 9`, `Microsoft.CodeAnalysis.CSharp 4.14.0`)** | Compiler-grade semantic model, diagnostics (`CS8600`–`CS8604`, `CS0165`, `CS4014`), `IDisposable` checks, dataflow/control-flow analysis, and symbol-aligned diff extraction. | Resolves real types, inheritance, callers, and callees when a project is provided. | Needs `.NET 9` and referenced assemblies. Falls back gracefully to zeros/`NaN` when `.NET` or dependencies are missing. |

Roslyn runs as a separate `.NET 9` command-line tool (`RoslynAnalyzer.dll`) communicating over JSON/NDJSON `stdin`/`stdout`. Results are cached under `3_Temporal/temporary/` so repeated training and evaluation runs are fast.

---

## 6. Feature Extraction Summary

| Feature Group | Count | Source Module | What It Measures |
|---|---:|---|---|
| **Base AST features** | `45` | `ast_features.py` | Disposable allocations, `using`/`.Dispose()`, null checks, `as` casts, `try`/`catch`/`finally`, empty catches, locks, `async`/`await`, security patterns, complexity, length. |
| **Enhanced AST features** | `60` | `enhanced_ast_features.py` | Adds variable-scoped null-guard checks, reference-parameter dereference ratios, factory disposables, nested loops, blocking async calls, and crypto/regex checks (`105` total with base AST). |
| **Base Roslyn semantic features** | `22` | `roslyn_features.py` | Span-scoped compiler warnings (nullable dereference, unassigned locals, unawaited tasks), semantic `IDisposable` leak tracking, dataflow and control-flow counts. |
| **Project / enclosing context features** | `25` | `roslyn_context_features.py` | `8` always-measured metadata metrics (files loaded, refs resolved, unresolved NuGet count) + `17` inter-procedural caller/callee/field metrics (`NaN` when no context exists). |
| **AST node sequence TF-IDF** | sparse (`1–3` n-grams) | `enhanced_ast_features.py` | Identifier-free AST structure patterns so variable names do not cause shortcut learning. |
| **Word & character TF-IDF** | sparse (`1–2` words, `3–5` chars) | `baseline.py`, `improved_models.py` | C# tokens, operators (`?.`, `??`, `!=`), API names, and punctuation idioms. |
| **Localized block MIL features** | `51` per block -> `14` aggregated | `localized_block_model.py` | Scores individual control blocks and 4-statement windows, then summarizes risk (`max`, `top2_mean`, `p90`, `noisy-OR`, threshold fractions) per snippet. |

Missing context values are kept as `NaN` rather than silently replaced with `0`. `HistGradientBoostingClassifier` handles `NaN` natively, while linear and forest models use `ContextAwareImputerScaler` fitted strictly on the training split.

---

## 7. Standalone vs. Project-Aware Analysis

| Aspect | Standalone Analysis | Project-Aware Analysis (`--project`) |
|---|---|---|
| **Input** | One method, one class, or one `.cs` file. | One target snippet/file **plus** a `.csproj`, `.sln`, or project folder. |
| **Available references** | `.NETCore.App` + `AspNetCore.App` framework assemblies only. | Framework assemblies **plus** all sibling `.cs` files and `<ProjectReference>` projects (up to 200 files / 5 MB). |
| **Missing external types** | Often triggers `CS0246` / `CS0103`. | Cross-file project types resolve cleanly. Missing third-party NuGet `<PackageReference>` packages are explicitly reported in `unresolved_packages`. |
| **Inter-procedural signals** | `ctx_*` semantic fields are `NaN`. | Detects callee-returned `IDisposable`, helper disposal methods, callers passing `null`, and inherited nullable/disposable fields. |
| **Training availability** | Used for all dataset splits. | Mostly unavailable in public snippet datasets; demonstrated live with `DemoApp.sln`. |

---

## 8. How to Explain This Architecture in 30 Seconds

"Our app takes a C# method or class, parses it with Tree-sitter, and optionally analyzes it inside a real `.sln` project using `.NET 9` Roslyn. It turns the code into structural AST features, compiler diagnostics, and token patterns—plus optional block-level risk scores in our localized experiment. A locally saved ensemble model (`hybrid_ensemble`) scores the code and returns `Clean` or `Bugged` with probabilities and a fixed validation threshold. No internet or external API is needed."
