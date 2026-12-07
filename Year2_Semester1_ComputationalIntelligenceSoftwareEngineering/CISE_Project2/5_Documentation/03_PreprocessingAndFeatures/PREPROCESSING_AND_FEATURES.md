# C# Preprocessing and Feature Engineering (`v7.0.0`)

## 1. Semantic Roslyn & MSBuild Preprocessor (`2_SourceCode/RoslynPreprocessor/`)

Upgraded to **`Microsoft.CodeAnalysis.CSharp.Workspaces 4.14.0`**, **`Microsoft.CodeAnalysis.Workspaces.MSBuild 4.14.0`**, and **`Microsoft.Build.Locator 1.9.1`** on `.NET 9.0.321` (`RoslynPreprocessor.dll`, `analyzer_version = "roslyn-v7.0.0"`), communicating over a persistent JSONL bridge (`2_SourceCode/bug_detector/preprocessing/roslyn_bridge.py`).

### Supported Input Scopes & Explicit Context Provenance
1. **`standalone_method`** (`synthetic_wrapper_used = true`, `semantic_level = "bcl_semantic_synthetic_wrapper"`): Wraps bare methods/constructors/properties in a deterministic synthetic class with line-number offset restoration so original line spans match verbatim.
2. **`full_class`** (`semantic_level = "bcl_semantic_file"`): Extracts class-level resource/field findings (`ClassAnalyzer.cs`) plus member-level results (`classes` + `methods`).
3. **`source_file` (`.cs`)**: Full BCL compilation + `SemanticModel` + `NetAnalyzers` across classes, structs, records, accessors, and methods (`has_syntax_errors = true` -> `ANALYSIS_ERROR`).
4. **`csproj` / `sln` (`.csproj`, `.sln`)**: `ProjectSolutionLoader.cs` loads MSBuild projects/solutions via `MSBuildWorkspace` (`msbuild_full_semantic` with `<ProjectReference>` resolution), falling back explicitly to `project_xml_fallback_partial_semantic` when legacy Windows targets fail to load on non-Windows hosts. Test projects and relative test directories are excluded unless `include_tests=true`.

### `v7.0.0` Semantic & Rule Upgrades
- **`NetAnalyzerRunner.cs`:** Dynamically loads `.NET 9.0.321` SDK `Microsoft.CodeAnalysis.NetAnalyzers.dll` & `CSharp.NetAnalyzers.dll` (`CA2000`, `CA2213`, `CA2215`, `CA2200`, `CA2219`, `CA2002`, `CA2012`, `CA2008`, `CA2245`, `CA2022`) + compiler diagnostics (`CS8602`, `CS8604`, `CS8629`, `CS4014`, `CS1998`, `CS0162`, `CS0165`, `CS1717`, `CS1718`).
- **`DfgExtractor.cs` & `SemanticExtractor.cs`:** Wrapper-constructor ownership transfer (`new StreamReader(fs)` transfers `fs` ownership to the wrapper without false-positive leaks), Roslyn `ControlFlowGraph` metrics, nullable flow warnings (`CS_NULLABLE_FLOW_DEREF`), `CA2000` (`CS_CA2000_RESOURCE_LEAK`), `CS4014` (`CS_UNOBSERVED_ASYNC_TASK`), and `CA2219` (`CS_THROW_IN_FINALLY`).
- **`ClassAnalyzer.cs` & `DefectPatternExtractor.cs`:** `CS_CLASS_UNDISPOSED_DISPOSABLE_FIELD` (DI-injected fields excluded), `CS_CLASS_UNINITIALIZED_FIELD_DEREF`, plus `CS_EXACT_LENGTH_INDEX`, `CS_NEGATIVE_LITERAL_INDEX`, `CS_ASYNC_SYNC_OVER_ASYNC`, `CS_ASYNC_VOID_NON_HANDLER`, `CS_UNSAFE_LOCK_TARGET`, `CS_THROW_EX_CLOBBER`, `CS_EMPTY_CATCH_BLOCK`, `CS_DUPLICATE_CONDITION_OPERAND`, `CS_SELF_ASSIGNMENT`, `CS_IDENTICAL_IF_ELSE_BRANCH`, `CS_IGNORED_PURE_STRING_RETURN`, and all `7` `v6` rules.

## 2. Feature Groups (`2_SourceCode/bug_detector/features/`)

| Group | Extractor Class | Features | Notes |
| --- | --- | ---: | --- |
| `lexical` | `LexicalFeatureExtractor` | `<= 420` | 20 token/ratio stats + 300 token 1–2 gram TF-IDF + 100 API call TF-IDF |
| `ast` | `AstFeatureExtractor` | `49` | Syntax node counts & densities (`?.`, `??`, `is null`, casts, loops, `try`/`catch`/`using`) |
| `control_flow` | `ControlFlowFeatureExtractor` | `21` | Branches, nesting, early returns, empty/broad catches, `AnalyzeControlFlow` |
| `data_flow` | `DataFlowFeatureExtractor` | `30` | `AnalyzeDataFlow`, null-checks, nullable derefs, ownership-aware disposables |
| `structural` | `StructuralFeatureExtractor` | `16` | Cyclomatic complexity, logical/method LOC, params, locals, declaration flags |
| `defect_patterns` | `DefectPatternFeatureExtractor` | `20` | Order-aware deref-before-null-check, unchecked `as` casts, local leaks, off-by-one loops |
| `ast_patterns` | `AstPatternFeatureExtractor` | `<= 150` | Train-only TF-IDF over `ParentKind->ChildKind` AST pairs |
| **`semantic` (`v7`)** | **`SemanticFeatureExtractor`** | **`26`** | **`sem_*`: CFG blocks/edges/unreachable, nullable flow/warnings, semantic `IDisposable` ownership/transfers, class field reads/writes, caller/callee counts, `unresolved_symbol_ratio`** |
