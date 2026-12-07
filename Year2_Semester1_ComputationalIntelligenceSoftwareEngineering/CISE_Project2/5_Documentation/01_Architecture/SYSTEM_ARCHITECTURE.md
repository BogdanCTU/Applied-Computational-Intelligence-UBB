# System Architecture — CISE Bug Detector (`v7.0.0`, Preserving `v5.0.0` & `v6.0.0`)

## 1. Semantic-Aware Hybrid Multi-Scope Architecture (`v7.0.0`)

Building on the `v5.0.0` method-level reset and `v6.0.0` binary pipeline, **`v7.0.0`** upgrades `RoslynPreprocessor` to **`Microsoft.CodeAnalysis.* 4.14.0`** + **`Microsoft.Build.Locator 1.9.1`** (`.NET 9.0.321`) with MSBuild `.csproj`/`.sln` loading, bundled `NetAnalyzers`, class-level lifecycle analysis, defect-specific ML specialists (`DefectSpecialistSuite`), and a validation-gated hybrid policy producing strict binary predictions (`BUG` / `CLEAN`, `100%` coverage; `ANALYSIS_ERROR` on syntax failure).

## 2. End-to-End Component Architecture

```mermaid
flowchart LR
    subgraph Inputs["1. Unified 5 Input Scopes"]
        M1["Standalone Method<br/>(Line-Preserving Wrapper)"]
        M2["Full Class / .cs File"]
        M3[".csproj / .sln<br/>(MSBuildWorkspace)"]
    end

    subgraph Preproc["2. Semantic Roslyn Preprocessor (.NET 9.0.321)"]
        PSL["ProjectSolutionLoader<br/>(MSBuild + XML Fallback)"]
        SEM["SemanticModel + CFG/DFG +<br/>NetAnalyzers + ClassAnalyzer"]
        DPR["Deterministic Rules &<br/>26 sem_* Metrics"]
    end

    subgraph DataLayer["3. Validation & Persistence"]
        VAL["v7 Audit, Filters &<br/>Isolated Unseen Eval"]
        DB[("SQLite WAL<br/>Migrations 001–003")]
    end

    subgraph ML["4. Hybrid ML Pipeline (Python)"]
        FP["FeaturePipeline (N)<br/>8 Extractors (Lex/AST/CFG/DFG/Struct/Pat/ASTPat/Sem)"]
        SPEC["DefectSpecialistSuite (6 Categories)<br/>+ LogisticRegression Champion (v7_lo_N)"]
        HYB["Hybrid Policy (CS_DEREF_IN_NULL_BRANCH)<br/>& Binary Threshold (0.48)"]
    end

    subgraph Apps["5. Delivery"]
        CLI["CLI (`python -m bug_detector`)"]
        GUI["6-Page Streamlit GUI"]
    end

    M1 & M2 & M3 --> PSL --> SEM --> DPR --> VAL --> DB
    DPR --> FP --> SPEC --> HYB --> CLI & GUI
```

## 3. Module Layout (`2_SourceCode/`)

| Component | Path | Responsibility |
| --- | --- | --- |
| Roslyn Preprocessor | `2_SourceCode/RoslynPreprocessor/` | MSBuild `.csproj`/`.sln` loader, `NetAnalyzerRunner`, `SemanticExtractor`, `ClassAnalyzer`, `DefectPatternExtractor`, AST/CFG/DFG/Structural extraction |
| Config & Logging | `2_SourceCode/bug_detector/config/`, `logging_utils.py` | Pydantic v2 validation (`experiments` `A`–`O`), `active_config.json` |
| Database Layer | `2_SourceCode/bug_detector/db/` | SQLite WAL manager, migrations `001`–`003` (`003_v7_semantic_hybrid.sql`), blob/run/class persistence |
| Data Collection & Audit | `2_SourceCode/bug_detector/collection/` | `v7_dataset_audit.py`, `v7_dataset_builder.py`, `filters.py` (fixed null-guard regex), ingestors & deduplicator |
| Preprocessing Bridge | `2_SourceCode/bug_detector/preprocessing/` | Persistent JSONL subprocess bridge (`analyze_file`, `analyze_snippet`, `analyze_project`, `analyze_solution`) |
| Feature Extractors | `2_SourceCode/bug_detector/features/` | `8` extractors (including `SemanticFeatureExtractor` `26` `sem_*`) + sparse/dense `FeaturePipeline` |
| ML, Specialists & Hybrid | `2_SourceCode/bug_detector/ml/` | `DefectSpecialistSuite`, `select_v7_hybrid_rules`, `v7_experiments.py` (`V7_E0`–`V7_E10`), `calibration.py`, unified `predictor.py` |
| Explainability | `2_SourceCode/bug_detector/explainability/` | Held-out permutation importance, deterministic evidence, & local feature contributions |
| CLI & Streamlit GUI | `2_SourceCode/bug_detector/cli.py`, `2_SourceCode/gui/` | 5-mode CLI workflows + 6-page Streamlit interface |
