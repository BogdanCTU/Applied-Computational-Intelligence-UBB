# Project-Aware C# Roslyn Analysis Methodology

## 1. Motivation (From Phase A Error Analysis)

Phase A error analysis established two concrete limitations of isolated-snippet Roslyn compilation:
1. **Compilation blindness (`CS0246` / `CS0103`)**: Standalone snippets omit enclosing class fields, base types, helper methods, and referenced projects, leaving isolated Roslyn nullability/disposable/uninitialized diagnostics at `0` on `85.65%` (`394/460`) of `v3_expanded/val` snippets.
2. **Missing inter-procedural ownership & caller/callee context**: Isolated analysis cannot tell whether a called factory (`ResourceFactory.OpenHandle()`) returns an `IDisposable`, whether a helper (`CleanupHelper.DisposeHandle(h)`) takes disposal ownership of an argument, or whether an enclosing class implements `IDisposable.Dispose()` to clean up disposable fields (`_stream?.Dispose()`).

---

## 2. Architecture (`Program.cs`, `context_resolver.py`, `roslyn_context_features.py`)

### 2.1 Expanded .NET 9 Roslyn Workspace & Compilation (`RoslynAnalyzer/Program.cs`)
- Built on `.NET 9.0` with `Microsoft.CodeAnalysis.CSharp 4.14.0` (zero extra NuGet dependencies).
- **`BuildFrameworkReferences()`**: Loads managed assemblies from both `Microsoft.NETCore.App` and sibling `Microsoft.AspNetCore.App` (`308` metadata references on local `.NET 9.0.321`), skipping native binaries (`*Native*`, `mscordac*`, `coreclr*`, `clrgc*`, `clrjit*`, `hostfxr*`, `hostpolicy*`, `dbgshim*`) safely via `try/catch`.
- **`.sln` / `.csproj` / Directory Loader (`LoadProjectWorkspace`)**:
  - Parses `.sln` solution files for `.csproj` entries and recursively walks `<ProjectReference Include="..." />`, `<Reference><HintPath>...</HintPath></Reference>`, `<Compile Remove="..." />`, and non-`bin/`/`obj/` `*.cs` files (bounded at `200` files / `5 MB` per workspace, cached in-process per compilation).
  - Records unresolved `<PackageReference>` packages explicitly (`ctx_unresolved_package_refs_count` and JSON `unresolved_packages`) instead of hiding missing external NuGet dependencies.
- **Target Node Locator (`LocateTargetNode`)**:
  - Matches a submitted snippet method or class inside an enclosing file or project compilation via normalized exact match -> normalized substring containment -> token Jaccard `>= 0.70` fallback (`100.0%` location rate across all resolved dataset files).
- **Span-Scoped Diagnostics**: Uses `model.GetDiagnostics(targetNode.Span)` rather than `compilation.GetDiagnostics()` so diagnostics in unrelated methods/files never contaminate target-snippet features.

### 2.2 Label-Free Enclosing-File Resolver (`1_Source/dataset/preprocessors/context_resolver.py`)
When evaluating dataset records that come from snippet corpora without `.csproj` files:
- Resolves local enclosing source files strictly by normalized C# code matching (**never inspecting labels**):
  - `inferredbugs`: matches against `2_Dataset/raw/inferredbugs/extracted/<repo>/<bug_id>/{file_before.txt, file_after.txt}` (`1,224/1,224` matched).
  - `crossvul`: matches against `2_Dataset/raw/crossvul/crossvul_csharp_raw.json` (`114/114` matched).
  - `github`: matches against `2_Dataset/raw/github/cache/`.
  - `commitpack` / `cvefixes` / unmatched: explicitly marks `context_source = "none"` and `enclosing_file = None`.

### 2.3 Feature Dimensions (`47` Features = `22` Base Roslyn + `25` Context)
- **Base Roslyn Features (`22`, span-scoped)**: `roslyn_syntax_errors`, `roslyn_diag_cs8600/8602/8603/8604`, `roslyn_diag_null_total`, `roslyn_diag_cs0165/0162/0168_0219/4014/1998`, `roslyn_idisposable_*`, `roslyn_df_*`, `roslyn_cf_*`.
- **Always-Measured Context Metadata (`8`, non-null numeric)**:
  `ctx_has_enclosing_file`, `ctx_has_project_context`, `ctx_target_located`, `ctx_project_files_count`, `ctx_resolved_refs_count`, `ctx_unresolved_package_refs_count`, `ctx_symbol_resolution_rate`, `ctx_unresolved_symbol_errors`.
- **Context-Dependent Semantic & Call-Graph Features (`17`, `None`/`np.nan` when context is unavailable)**:
  `ctx_internal_callees_count`, `ctx_external_callees_count`, `ctx_unresolved_callees_count`, `ctx_callers_in_scope_count`, `ctx_callee_returns_disposable_count`, `ctx_callee_returns_nullable_count`, `ctx_callee_throws_count`, `ctx_callee_disposes_arg_count`, `ctx_caller_passes_null_count`, `ctx_enclosing_class_implements_disposable`, `ctx_enclosing_class_field_count`, `ctx_target_field_reads`, `ctx_target_field_writes`, `ctx_disposable_in_undisposed_field`, `ctx_nullable_field_unguarded_deref`, `ctx_context_idisposable_unmanaged`, `ctx_target_null_diags`.

### 2.4 Missing-Context Policy & Caching
- **No Silent Zero Substitution**: Whenever enclosing/project context is unavailable or target localization fails, all `17` context-dependent features remain `None` (`np.nan` in NumPy).
- **Model-Specific Handling**:
  - `HistGradientBoostingClassifier` (`ast_hgb`) consumes `np.nan` natively (with `AllNanColumnGuard` handling synthetic snippet-only runs where a column is 100% `NaN`).
  - Linear and Random-Forest pipelines (`ast_rf`, `hybrid_lr`, `pair_contrastive_lr`) apply `ContextAwareImputerScaler`, computing per-feature means and standard deviations strictly over finite training entries and mapping `np.nan` to `0.0` (exact zero in z-score space) while preserving `ctx_has_enclosing_file` / `ctx_has_project_context`.
- **Separate Caching**: Results cache on disk at `3_Temporal/temporary/roslyn_context_feature_cache.json` keyed by `sha256(code_hash | enclosing_file_hash | project_path | target_file_path | extra_files_hash)` plus an `mtime`-validated in-memory mirror (`_ROSLYN_CTX_MEM_CACHE`) for fast CV passes.

---

## 3. Dataset Coverage & Measured Timing Benchmarks

| Split | Samples | Enclosing-File Coverage | Target Located | Cold Roslyn Batch Time | Warm Cache Time | Mean Symbol Resolution | `internal_callees > 0` | `callers > 0` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `v2_audited/train` | `976` | `97.3%` (`950`) | `950/950` (`100.0%`) | `19,201.3 ms` | `45.0 ms` | `58.5%` | `34.1%` | `17.7%` |
| `v2_audited/val` | `210` | `98.1%` (`206`) | `206/206` (`100.0%`) | `7,205.9 ms` | `19.3 ms` | `58.1%` | `41.3%` | `21.4%` |
| `v3_expanded/train` | `2,148` | `41.2%` (`886`) | `886/886` (`100.0%`) | `9,923.4 ms` | `61.1 ms` | `57.5%` | `35.4%` | `17.9%` |
| `v3_expanded/val` | `460` | `35.2%` (`162`) | `162/162` (`100.0%`) | `3,325.0 ms` | `22.6 ms` | `63.0%` | `32.1%` | `23.5%` |

---

## 4. Multi-Project `.csproj` / `.sln` Prototype Verification (`DemoApp.sln`)

Tested against `1_Source/tests/fixtures/sample_csharp_project/DemoApp.sln` (`CoreLib.csproj` + `ServiceApp.csproj`, `2` `.cs` files, `308` framework references, `1` explicitly flagged unresolved package `ThirdParty.MockOrm (2.1.0)`):

| Test Case | Isolated Roslyn Output | Project-Aware `DemoApp.sln` Roslyn Output |
|---|---|---|
| **`BuggyFactoryLeak`** (`ResourceFactory.OpenHandle()` not disposed) | `roslyn_idisposable_unmanaged = 0.0` (undetected) | `ctx_callee_returns_disposable = 1.0`, **`ctx_context_idisposable_unmanaged = 1.0`** |
| **`CleanHelperDisposed`** (disposed via `CleanupHelper.DisposeHandle`) | `ctx_context_idisposable_unmanaged = None` | `ctx_callee_disposes_arg = 1.0`, **`ctx_context_idisposable_unmanaged = 0.0`** |
| **`TargetNullableParam`** (called with `null` in `CallerPassesNull`) | `ctx_callers_in_scope = None` | `ctx_callers_in_scope = 1.0`, **`ctx_caller_passes_null = 1.0`** |
| **`BuggyNullableFieldRead`** (derefs inherited `_cachedToken` from `BaseRepository`) | `roslyn_diag_null_total = 0.0` (CS0103 unresolved) | **`ctx_nullable_field_unguarded_deref = 1.0`**, **`ctx_target_null_diags = 1.0`** |
| **`BuggyFieldLeak`** (non-`IDisposable` stores `new MemoryStream()`) | `roslyn_idisposable_unmanaged = 1.0` | `ctx_enclosing_class_implements_disposable = 0.0`, **`ctx_disposable_in_undisposed_field = 1.0`** |
| **`CleanDisposableHolder`** (`IDisposable` calls `_stream?.Dispose()`) | `roslyn_idisposable_unmanaged = 1.0` (false positive) | `ctx_enclosing_class_implements_disposable = 1.0`, **`ctx_disposable_in_undisposed_field = 0.0`**, **`ctx_context_idisposable_unmanaged = 0.0`** |

---

## 5. Technical Limitations

1. **No Automatic NuGet Restore (`PackageReference`)**: `RoslynAnalyzer` resolves local `.NETCore.App` + `AspNetCore.App` + sibling `<ProjectReference>` + existing `<HintPath>` DLLs without running `dotnet restore` or executing MSBuild targets; third-party NuGet types remain unresolved and are explicitly reported via `unresolved_packages`.
2. **Dataset Project Context Gap**: Public snippet datasets (`InferredBugs`, `CrossVul`, `CVEfixes`, `CommitPack`) store single files/methods rather than compilable solutions, limiting dataset training/evaluation to **enclosing-file context** (`41.2%` of `v3_expanded/train`, `97.3%` of `v2_audited/train`), whereas full cross-file `.csproj`/`.sln` symbol resolution is available at inference/CLI time (`predict --project`, `analyze-project --project`).
3. **Inter-Procedural Approximation**: Callee disposal and null-return checks inspect immediate callees and direct callers inside loaded compilation trees rather than performing whole-program points-to analysis or recursive multi-hop call graphs.
