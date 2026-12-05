# C# Preprocessing and Feature Engineering (`v6.0.0`)

## 1. Roslyn Preprocessing (`2_SourceCode/RoslynPreprocessor/`)

Built on `Microsoft.CodeAnalysis.CSharp 4.12.0` (`.NET 9.0`), `RoslynPreprocessor.dll` parses C# files (`mode="file"`) or snippets (`mode="method_snippet"`) over a persistent JSONL `batch` bridge (`2_SourceCode/bug_detector/preprocessing/roslyn_bridge.py`).

### Supported Constructs & Syntax-Error Guard
- Classes, structs, records, nested types, constructors, static/generic/async/expression-bodied methods, and overloaded signatures.
- Any Roslyn `DiagnosticSeverity.Error` sets `has_syntax_errors = true` and forces inference to return `ANALYSIS_ERROR` rather than `CLEAN`.

### `v6.0.0` Roslyn Improvements
1. **`DfgExtractor.cs` Ownership-Escape & `using` Fix:** Fixed `usingWrappedAllocations` double-counting and added escape tracking (`return v`, `return new Wrapper(v)`, field/property assignments, collection `.Add(v)`, `out`/`ref`) while ensuring receiver method calls like `return sr.ReadLine()` do **not** suppress leak detection. Expanded `DisposableTypes` and `DisposableFactoryMethods`.
2. **`AstExtractor.ExtractAstPatterns()`:** Emits parent-child AST syntax kind pairs (`ParentKind->ChildKind`) for `ast_patterns` TF-IDF.
3. **`DefectPatternExtractor.cs`:** Computes `20` order-aware defect-pattern metrics (`pat_*`) and `7` guarded candidate deterministic rules (`CS_LOCAL_RESOURCE_LEAK`, `CS_DIRECT_AS_DEREF`, `CS_UNCHECKED_AS_LOCAL_DEREF`, `CS_DIRECT_NULLABLE_CALL_DEREF`, `CS_DEREF_BEFORE_NULL_CHECK`, `CS_DEREF_IN_NULL_BRANCH`, `CS_OFF_BY_ONE_LOOP_BOUND`).

## 2. Feature Groups (`2_SourceCode/bug_detector/features/`)

| Group | Extractor Class | Features | Notes |
| --- | --- | ---: | --- |
| `lexical` | `LexicalFeatureExtractor` | `<= 420` | 20 token/ratio stats + 300 token 1–2 gram TF-IDF + 100 API call TF-IDF |
| `ast` | `AstFeatureExtractor` | `49` | Syntax node counts & densities (`?.`, `??`, `is null`, casts, loops, `try`/`catch`/`using`) |
| `control_flow` | `ControlFlowFeatureExtractor` | `21` | Branches, nesting, early returns, empty/broad catches, `AnalyzeControlFlow` |
| `data_flow` | `DataFlowFeatureExtractor` | `30` | `AnalyzeDataFlow`, null-checks, nullable derefs, ownership-aware disposables, `semantic_model_available` |
| `structural` | `StructuralFeatureExtractor` | `16` | Cyclomatic complexity, logical/method LOC, params, locals, declaration flags |
| `defect_patterns` | `DefectPatternFeatureExtractor` | `20` | Order-aware deref-before-null-check, unchecked `as` casts, local leaks, off-by-one loops, async/catch/lock patterns |
| `ast_patterns` | `AstPatternFeatureExtractor` | `<= 150` | Train-only TF-IDF over `ParentKind->ChildKind` AST pairs |
