using System.Text.RegularExpressions;
using System.Xml.Linq;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.MSBuild;
using RoslynPreprocessor.Models;

namespace RoslynPreprocessor.Extractors;

public static class ProjectSolutionLoader
{
    private static readonly Regex TestPathRegex = new(
        @"(?:^|[/.\\_-])(?:test|tests|unittest|unittests|integrationtest|integrationtests|spec|specs|benchmark|benchmarks)(?:[/.\\_-]|$)|(?:tests?|specs?)\.cs$",
        RegexOptions.IgnoreCase | RegexOptions.Compiled);

    private static readonly Regex GeneratedFileRegex = new(
        @"(?:\.g\.cs$|\.g\.i\.cs$|\.designer\.cs$|\.generated\.cs$|AssemblyInfo\.cs$|AssemblyAttributes\.cs$|(?:^|[\\/])(?:obj|bin)(?:[\\/]|$))",
        RegexOptions.IgnoreCase | RegexOptions.Compiled);

    public static FileAnalysisResponse AnalyzeProject(FileAnalysisRequest request) =>
        AnalyzeTarget(request, isSolution: false);

    public static FileAnalysisResponse AnalyzeSolution(FileAnalysisRequest request) =>
        AnalyzeTarget(request, isSolution: true);

    private static FileAnalysisResponse AnalyzeTarget(FileAnalysisRequest request, bool isSolution)
    {
        string modeName = isSolution ? "sln" : "csproj";
        string targetPath = Path.GetFullPath(request.FilePath);
        var normOptions = request.Normalization ?? new NormalizationOptions();

        if (!File.Exists(targetPath))
        {
            return BuildErrorResponse(request, modeName, targetPath, $"Target file not found: {targetPath}");
        }

        string ext = Path.GetExtension(targetPath).ToLowerInvariant();
        if ((isSolution && ext != ".sln") || (!isSolution && ext != ".csproj"))
        {
            return BuildErrorResponse(request, modeName, targetPath, $"Invalid extension '{ext}' for mode '{modeName}'.");
        }

        var allClasses = new List<ClassAnalysisRecord>();
        var allMethods = new List<MethodAnalysisRecord>();
        var allSyntaxErrors = new List<SyntaxErrorInfo>();
        var analyzedFiles = new List<string>();
        var projectSummaries = new List<Dictionary<string, object>>();
        var notes = new List<string>();

        bool msbuildLoaded = false;
        bool anyRefsResolved = false;
        bool netAnalyzersAvailable = false;
        int totalCompErrors = 0;
        double unresolvedWeightedSum = 0.0;
        int totalMethodWeight = 0;

        try
        {
            using var workspace = MSBuildWorkspace.Create();
            var wsFailures = new List<string>();
            workspace.WorkspaceFailed += (_, args) =>
            {
                if (args.Diagnostic.Kind == WorkspaceDiagnosticKind.Failure)
                    wsFailures.Add(args.Diagnostic.Message);
            };

            var projects = new List<Project>();
            if (isSolution)
            {
                var sln = workspace.OpenSolutionAsync(targetPath).GetAwaiter().GetResult();
                projects.AddRange(sln.Projects.Where(p => string.Equals(p.Language, LanguageNames.CSharp, StringComparison.OrdinalIgnoreCase)));
            }
            else
            {
                var proj = workspace.OpenProjectAsync(targetPath).GetAwaiter().GetResult();
                projects.Add(proj);
            }

            if (projects.Count > 0)
            {
                msbuildLoaded = true;
                foreach (var proj in projects)
                {
                    if (!request.IncludeTests && IsTestProject(proj.Name, proj.FilePath))
                    {
                        notes.Add($"Skipped test project: {proj.Name}");
                        continue;
                    }

                    var projTfm = ReadTargetFramework(proj.FilePath);
                    Compilation? compilation = proj.GetCompilationAsync().GetAwaiter().GetResult();
                    if (compilation == null)
                        continue;

                    bool usedFallbackBcls = false;
                    if (compilation.GetSpecialType(SpecialType.System_Object).TypeKind == TypeKind.Error)
                    {
                        compilation = compilation.AddReferences(MethodExtractor.PlatformReferences.Value);
                        usedFallbackBcls = true;
                    }

                    bool hasRefs = proj.MetadataReferences.Count > 0 || proj.ProjectReferences.Any();
                    if (hasRefs) anyRefsResolved = true;

                    var diagBatch = NetAnalyzerRunner.CollectDiagnostics(
                        compilation,
                        enableNetAnalyzers: request.EnableNetAnalyzers);
                    if (diagBatch.NetAnalyzersAvailable)
                        netAnalyzersAvailable = true;

                    int compErrCount = compilation.GetDiagnostics().Count(d => d.Severity == DiagnosticSeverity.Error);
                    totalCompErrors += compErrCount;

                    var projCtx = new AnalysisContextInfo
                    {
                        SemanticLevel = (compErrCount == 0 && !usedFallbackBcls) ? "msbuild_full_semantic" : "msbuild_partial_semantic",
                        SemanticModelAvailable = true,
                        MsbuildLoaded = true,
                        NetAnalyzersAvailable = diagBatch.NetAnalyzersAvailable,
                        ProjectReferencesResolved = hasRefs,
                        CompilationErrorCount = compErrCount,
                        SyntheticWrapperUsed = false,
                        ProjectName = proj.Name,
                        TargetFramework = projTfm,
                        SolutionPath = isSolution ? targetPath : null,
                        Notes = new List<string>(wsFailures.Take(5)),
                    };

                    int projMethodCount = 0;
                    int projFileCount = 0;
                    foreach (var doc in proj.Documents)
                    {
                        string docPath = doc.FilePath ?? doc.Name;
                        if (string.IsNullOrWhiteSpace(docPath) || !docPath.EndsWith(".cs", StringComparison.OrdinalIgnoreCase))
                            continue;
                        string projDir = Path.GetDirectoryName(proj.FilePath ?? targetPath) ?? ".";
                        string relDoc = docPath.StartsWith(projDir, StringComparison.Ordinal)
                            ? Path.GetRelativePath(projDir, docPath)
                            : Path.GetFileName(docPath);
                        if (GeneratedFileRegex.IsMatch(relDoc))
                            continue;
                        if (!request.IncludeTests && TestPathRegex.IsMatch(relDoc))
                            continue;

                        SyntaxTree? tree = doc.GetSyntaxTreeAsync().GetAwaiter().GetResult();
                        if (tree == null)
                            continue;

                        projFileCount++;
                        analyzedFiles.Add(docPath);

                        var docSyntaxErrors = tree.GetDiagnostics()
                            .Where(d => d.Severity == DiagnosticSeverity.Error)
                            .Select(d =>
                            {
                                var ls = d.Location.GetLineSpan();
                                return new SyntaxErrorInfo
                                {
                                    Id = d.Id,
                                    Line = ls.StartLinePosition.Line + 1,
                                    Column = ls.StartLinePosition.Character + 1,
                                    Message = $"{Path.GetFileName(docPath)}: {d.GetMessage()}",
                                };
                            });
                        allSyntaxErrors.AddRange(docSyntaxErrors);

                        SemanticModel? sm = compilation.ContainsSyntaxTree(tree)
                            ? compilation.GetSemanticModel(tree, ignoreAccessibility: true)
                            : null;

                        var (classes, methods, avgUnresolved) = MethodExtractor.AnalyzeSyntaxTree(
                            tree: tree,
                            semanticModel: sm,
                            diagBatch: diagBatch,
                            normOptions: normOptions,
                            filePath: docPath,
                            lineOffset: 0,
                            snippetMode: false,
                            includePropertyAccessors: true,
                            contextInfo: projCtx);

                        foreach (var m in methods)
                            m.AnalysisContext = projCtx;

                        allClasses.AddRange(classes);
                        allMethods.AddRange(methods);
                        projMethodCount += methods.Count;
                        unresolvedWeightedSum += avgUnresolved * methods.Count;
                        totalMethodWeight += methods.Count;
                    }

                    projectSummaries.Add(new Dictionary<string, object>
                    {
                        ["project_name"] = proj.Name,
                        ["file_path"] = proj.FilePath ?? string.Empty,
                        ["target_framework"] = projTfm ?? "unknown",
                        ["files_analyzed"] = projFileCount,
                        ["methods_analyzed"] = projMethodCount,
                        ["compilation_errors"] = compErrCount,
                        ["msbuild_loaded"] = true,
                    });
                }
            }
            else if (wsFailures.Count > 0)
            {
                notes.AddRange(wsFailures.Take(5));
            }
        }
        catch (Exception ex)
        {
            notes.Add($"MSBuildWorkspace exception: {ex.Message}");
        }

        // XML / directory C# compilation fallback if MSBuildWorkspace could not load any methods/documents
        if (!msbuildLoaded || analyzedFiles.Count == 0)
        {
            var fallbackRes = AnalyzeViaXmlFallback(
                targetPath: targetPath,
                isSolution: isSolution,
                includeTests: request.IncludeTests,
                enableNetAnalyzers: request.EnableNetAnalyzers,
                normOptions: normOptions,
                notes: notes);
            if (fallbackRes.AnalyzedFiles.Count > 0)
            {
                return new FileAnalysisResponse
                {
                    RequestId = request.RequestId,
                    Success = fallbackRes.SyntaxErrors.Count == 0,
                    AnalysisMode = modeName,
                    AnalyzerVersion = "roslyn-v7.0.0",
                    FilePath = targetPath,
                    HasSyntaxErrors = fallbackRes.SyntaxErrors.Count > 0,
                    SyntaxErrorCount = fallbackRes.SyntaxErrors.Count,
                    SyntaxErrors = fallbackRes.SyntaxErrors,
                    SemanticModelAvailable = fallbackRes.SemanticModelAvailable,
                    AnalysisContext = fallbackRes.AnalysisContext,
                    Classes = fallbackRes.Classes,
                    Methods = fallbackRes.Methods,
                    AnalyzedFiles = fallbackRes.AnalyzedFiles,
                    ProjectSummaries = fallbackRes.ProjectSummaries,
                    ErrorMessage = fallbackRes.SyntaxErrors.Count > 0
                        ? $"Detected {fallbackRes.SyntaxErrors.Count} C# syntax error(s)."
                        : null
                };
            }
        }

        double overallUnresolved = totalMethodWeight > 0 ? unresolvedWeightedSum / totalMethodWeight : 1.0;
        string finalLevel = !msbuildLoaded
            ? "syntax_only"
            : (totalCompErrors == 0 && overallUnresolved < 0.08
                ? "msbuild_full_semantic"
                : "msbuild_partial_semantic");

        var topCtx = new AnalysisContextInfo
        {
            SemanticLevel = finalLevel,
            SemanticModelAvailable = msbuildLoaded,
            MsbuildLoaded = msbuildLoaded,
            NetAnalyzersAvailable = netAnalyzersAvailable,
            ProjectReferencesResolved = anyRefsResolved,
            UnresolvedSymbolRatio = Math.Round(overallUnresolved, 6),
            CompilationErrorCount = totalCompErrors,
            SyntheticWrapperUsed = false,
            ProjectName = projectSummaries.Count == 1 ? projectSummaries[0]["project_name"]?.ToString() : Path.GetFileNameWithoutExtension(targetPath),
            TargetFramework = projectSummaries.Count == 1 ? projectSummaries[0]["target_framework"]?.ToString() : null,
            SolutionPath = isSolution ? targetPath : null,
            Notes = notes,
        };

        // Backfill uniform unresolved ratio if single-project
        foreach (var m in allMethods)
        {
            if (m.AnalysisContext != null)
            {
                m.AnalysisContext.UnresolvedSymbolRatio = Math.Round(overallUnresolved, 6);
                m.AnalysisContext.SemanticLevel = finalLevel;
            }
        }

        return new FileAnalysisResponse
        {
            RequestId = request.RequestId,
            Success = analyzedFiles.Count > 0 && allSyntaxErrors.Count == 0,
            AnalysisMode = modeName,
            AnalyzerVersion = "roslyn-v7.0.0",
            FilePath = targetPath,
            HasSyntaxErrors = allSyntaxErrors.Count > 0,
            SyntaxErrorCount = allSyntaxErrors.Count,
            SyntaxErrors = allSyntaxErrors,
            SemanticModelAvailable = msbuildLoaded,
            AnalysisContext = topCtx,
            Classes = allClasses,
            Methods = allMethods,
            AnalyzedFiles = analyzedFiles,
            ProjectSummaries = projectSummaries,
            ErrorMessage = analyzedFiles.Count == 0
                ? $"No C# source files loaded from {modeName} '{targetPath}'."
                : (allSyntaxErrors.Count > 0 ? $"Detected {allSyntaxErrors.Count} C# syntax error(s)." : null),
        };
    }

    private static FileAnalysisResponse AnalyzeViaXmlFallback(
        string targetPath,
        bool isSolution,
        bool includeTests,
        bool enableNetAnalyzers,
        NormalizationOptions normOptions,
        List<string> notes)
    {
        var projPaths = isSolution
            ? ParseProjectPathsFromSolution(targetPath)
            : new List<string> { targetPath };

        var allCsFiles = new HashSet<string>(StringComparer.Ordinal);
        string? tfm = null;
        foreach (var pp in projPaths)
        {
            if (!File.Exists(pp)) continue;
            if (!includeTests && IsTestProject(Path.GetFileNameWithoutExtension(pp), pp))
                continue;
            tfm ??= ReadTargetFramework(pp);
            string pdir = Path.GetDirectoryName(pp) ?? ".";
            foreach (var cs in Directory.EnumerateFiles(pdir, "*.cs", SearchOption.AllDirectories))
            {
                string relCs = Path.GetRelativePath(pdir, cs);
                if (GeneratedFileRegex.IsMatch(relCs)) continue;
                if (!includeTests && TestPathRegex.IsMatch(relCs)) continue;
                allCsFiles.Add(Path.GetFullPath(cs));
            }
        }

        if (allCsFiles.Count == 0)
        {
            return new FileAnalysisResponse
            {
                Success = false,
                AnalyzedFiles = new List<string>(),
                AnalysisContext = new AnalysisContextInfo { SemanticLevel = "syntax_only", Notes = notes },
            };
        }

        var parseOpts = new CSharpParseOptions(LanguageVersion.Preview);
        var trees = new List<SyntaxTree>();
        var syntaxErrors = new List<SyntaxErrorInfo>();
        foreach (var cs in allCsFiles.OrderBy(x => x, StringComparer.Ordinal))
        {
            var t = CSharpSyntaxTree.ParseText(File.ReadAllText(cs), parseOpts, path: cs);
            trees.Add(t);
            foreach (var d in t.GetDiagnostics().Where(x => x.Severity == DiagnosticSeverity.Error))
            {
                var ls = d.Location.GetLineSpan();
                syntaxErrors.Add(new SyntaxErrorInfo
                {
                    Id = d.Id,
                    Line = ls.StartLinePosition.Line + 1,
                    Column = ls.StartLinePosition.Character + 1,
                    Message = $"{Path.GetFileName(cs)}: {d.GetMessage()}",
                });
            }
        }

        var comp = CSharpCompilation.Create(
            Path.GetFileNameWithoutExtension(targetPath),
            trees,
            MethodExtractor.PlatformReferences.Value,
            new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary, nullableContextOptions: NullableContextOptions.Enable));
        var diagBatch = NetAnalyzerRunner.CollectDiagnostics(comp, enableNetAnalyzers: enableNetAnalyzers);
        int compErrCount = comp.GetDiagnostics().Count(d => d.Severity == DiagnosticSeverity.Error);

        notes.Add("Loaded source files via project XML fallback because MSBuildWorkspace returned 0 projects.");
        var ctx = new AnalysisContextInfo
        {
            SemanticLevel = "project_xml_fallback_partial_semantic",
            SemanticModelAvailable = true,
            MsbuildLoaded = false,
            NetAnalyzersAvailable = diagBatch.NetAnalyzersAvailable,
            ProjectReferencesResolved = false,
            CompilationErrorCount = compErrCount,
            SyntheticWrapperUsed = false,
            ProjectName = Path.GetFileNameWithoutExtension(targetPath),
            TargetFramework = tfm,
            SolutionPath = isSolution ? targetPath : null,
            Notes = notes,
        };

        var classes = new List<ClassAnalysisRecord>();
        var methods = new List<MethodAnalysisRecord>();
        double unresSum = 0.0;
        foreach (var t in trees)
        {
            var sm = comp.GetSemanticModel(t, ignoreAccessibility: true);
            var (cls, mths, avgU) = MethodExtractor.AnalyzeSyntaxTree(
                t, sm, diagBatch, normOptions, t.FilePath, 0, false, true, ctx);
            foreach (var m in mths) m.AnalysisContext = ctx;
            classes.AddRange(cls);
            methods.AddRange(mths);
            unresSum += avgU * mths.Count;
        }
        ctx.UnresolvedSymbolRatio = methods.Count > 0 ? Math.Round(unresSum / methods.Count, 6) : 1.0;

        return new FileAnalysisResponse
        {
            Success = syntaxErrors.Count == 0,
            SemanticModelAvailable = true,
            SyntaxErrors = syntaxErrors,
            AnalysisContext = ctx,
            Classes = classes,
            Methods = methods,
            AnalyzedFiles = trees.Select(t => t.FilePath).ToList(),
            ProjectSummaries = new List<Dictionary<string, object>>
            {
                new()
                {
                    ["project_name"] = Path.GetFileNameWithoutExtension(targetPath),
                    ["file_path"] = targetPath,
                    ["target_framework"] = tfm ?? "unknown",
                    ["files_analyzed"] = trees.Count,
                    ["methods_analyzed"] = methods.Count,
                    ["compilation_errors"] = compErrCount,
                    ["msbuild_loaded"] = false,
                }
            },
        };
    }

    private static List<string> ParseProjectPathsFromSolution(string slnPath)
    {
        var list = new List<string>();
        string slnDir = Path.GetDirectoryName(slnPath) ?? ".";
        foreach (var line in File.ReadAllLines(slnPath))
        {
            var m = Regex.Match(line, @"Project\(""[^""]+""\)\s*=\s*""[^""]+"",\s*""([^""]+\.csproj)""", RegexOptions.IgnoreCase);
            if (m.Success)
            {
                string rel = m.Groups[1].Value.Replace('\\', Path.DirectorySeparatorChar);
                list.Add(Path.GetFullPath(Path.Combine(slnDir, rel)));
            }
        }
        return list;
    }

    private static bool IsTestProject(string? projectName, string? filePath)
    {
        string name = projectName ?? string.Empty;
        string csprojFile = filePath != null ? Path.GetFileNameWithoutExtension(filePath) : string.Empty;
        if (TestPathRegex.IsMatch(name) || TestPathRegex.IsMatch(csprojFile))
            return true;
        if (!string.IsNullOrWhiteSpace(filePath) && File.Exists(filePath))
        {
            try
            {
                string txt = File.ReadAllText(filePath);
                if (txt.Contains("<IsTestProject>true</IsTestProject>", StringComparison.OrdinalIgnoreCase) ||
                    txt.Contains("Microsoft.NET.Test.Sdk", StringComparison.OrdinalIgnoreCase))
                    return true;
            }
            catch
            {
                // Ignore
            }
        }
        return false;
    }

    private static string? ReadTargetFramework(string? csprojPath)
    {
        if (string.IsNullOrWhiteSpace(csprojPath) || !File.Exists(csprojPath))
            return null;
        try
        {
            var doc = XDocument.Load(csprojPath);
            var tf = doc.Descendants().FirstOrDefault(e => e.Name.LocalName is "TargetFramework" or "TargetFrameworks");
            return tf?.Value.Trim();
        }
        catch
        {
            return null;
        }
    }

    private static FileAnalysisResponse BuildErrorResponse(FileAnalysisRequest request, string mode, string path, string message) =>
        new()
        {
            RequestId = request.RequestId,
            Success = false,
            AnalysisMode = mode,
            AnalyzerVersion = "roslyn-v7.0.0",
            FilePath = path,
            HasSyntaxErrors = true,
            SyntaxErrorCount = 1,
            AnalysisContext = new AnalysisContextInfo
            {
                SemanticLevel = "syntax_only",
                Notes = new List<string> { message }
            },
            ErrorMessage = message,
        };
}
