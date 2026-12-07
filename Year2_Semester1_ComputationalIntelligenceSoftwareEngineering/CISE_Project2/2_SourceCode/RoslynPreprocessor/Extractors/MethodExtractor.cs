using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using RoslynPreprocessor.Models;

namespace RoslynPreprocessor.Extractors;

public static class MethodExtractor
{
    internal const string DummyContainerName = "__MethodContainer__";
    internal static readonly Lazy<List<MetadataReference>> PlatformReferences = new(LoadPlatformReferences);

    private static readonly string[] DefaultUsings =
    {
        "using System;",
        "using System.Collections.Generic;",
        "using System.IO;",
        "using System.Linq;",
        "using System.Net.Http;",
        "using System.Text;",
        "using System.Threading;",
        "using System.Threading.Tasks;"
    };

    public static FileAnalysisResponse Analyze(FileAnalysisRequest request)
    {
        var normOptions = request.Normalization ?? new NormalizationOptions();
        string rawMode = (request.Mode ?? "source_file").Trim().ToLowerInvariant();
        bool isStandaloneMode = rawMode is "standalone_method" or "method_snippet";
        string normalizedMode = rawMode switch
        {
            "method_snippet" or "standalone_method" => "standalone_method",
            "full_class" => "full_class",
            _ => "source_file"
        };

        string rawInput = request.SourceCode ?? string.Empty;
        if (string.IsNullOrWhiteSpace(rawInput))
        {
            return new FileAnalysisResponse
            {
                RequestId = request.RequestId,
                Success = false,
                AnalysisMode = normalizedMode,
                AnalyzerVersion = "roslyn-v7.0.0",
                FilePath = request.FilePath,
                HasSyntaxErrors = true,
                SyntaxErrorCount = 1,
                SyntaxErrors = new List<SyntaxErrorInfo>
                {
                    new() { Id = "EMPTY", Line = 1, Column = 1, Message = "Source code is empty." }
                },
                AnalysisContext = new AnalysisContextInfo
                {
                    SemanticLevel = "syntax_only",
                    Notes = new List<string> { "Source code is empty." }
                },
                ErrorMessage = "Source code is empty."
            };
        }

        string sourceToParse = rawInput;
        int lineOffset = 0;
        bool syntheticWrapperUsed = false;

        if (isStandaloneMode)
        {
            // Check if user already passed a type declaration (don't double wrap)
            var probeTree = CSharpSyntaxTree.ParseText(rawInput, new CSharpParseOptions(LanguageVersion.Preview));
            bool hasTypeDecl = probeTree.GetRoot().DescendantNodes().OfType<TypeDeclarationSyntax>().Any();
            if (!hasTypeDecl)
            {
                (sourceToParse, lineOffset) = WrapStandaloneMethod(rawInput);
                syntheticWrapperUsed = true;
            }
        }

        SyntaxTree tree;
        try
        {
            tree = CSharpSyntaxTree.ParseText(
                sourceToParse,
                new CSharpParseOptions(LanguageVersion.Preview),
                path: request.FilePath);
        }
        catch (Exception ex)
        {
            return new FileAnalysisResponse
            {
                RequestId = request.RequestId,
                Success = false,
                AnalysisMode = normalizedMode,
                AnalyzerVersion = "roslyn-v7.0.0",
                FilePath = request.FilePath,
                HasSyntaxErrors = true,
                SyntaxErrorCount = 1,
                AnalysisContext = new AnalysisContextInfo { SemanticLevel = "syntax_only" },
                ErrorMessage = $"Roslyn parse exception: {ex.Message}"
            };
        }

        var syntaxDiagnostics = tree.GetDiagnostics()
            .Where(d => d.Severity == DiagnosticSeverity.Error)
            .ToList();

        var syntaxErrors = syntaxDiagnostics.Select(d =>
        {
            var ls = d.Location.GetLineSpan();
            return new SyntaxErrorInfo
            {
                Id = d.Id,
                Line = Math.Max(1, ls.StartLinePosition.Line + 1 - lineOffset),
                Column = ls.StartLinePosition.Character + 1,
                Message = d.GetMessage()
            };
        }).ToList();

        CSharpCompilation? compilation = null;
        SemanticModel? semanticModel = null;
        bool semanticAvailable = false;
        int compilationErrorCount = syntaxErrors.Count;
        AnalyzerDiagnosticBatch? diagBatch = null;

        try
        {
            compilation = CSharpCompilation.Create(
                "RoslynPreprocessorAnalysis",
                new[] { tree },
                PlatformReferences.Value,
                new CSharpCompilationOptions(
                    OutputKind.DynamicallyLinkedLibrary,
                    nullableContextOptions: NullableContextOptions.Enable));
            semanticModel = compilation.GetSemanticModel(tree, ignoreAccessibility: true);
            semanticAvailable = semanticModel != null;
            if (compilation != null)
            {
                compilationErrorCount = compilation.GetDiagnostics()
                    .Count(d => d.Severity == DiagnosticSeverity.Error);
                diagBatch = NetAnalyzerRunner.CollectDiagnostics(
                    compilation,
                    enableNetAnalyzers: request.EnableNetAnalyzers);
            }
        }
        catch
        {
            semanticModel = null;
            semanticAvailable = false;
            diagBatch = null;
        }

        var contextInfo = new AnalysisContextInfo
        {
            SemanticLevel = !semanticAvailable
                ? "syntax_only"
                : (syntheticWrapperUsed ? "bcl_semantic_synthetic_wrapper" : "bcl_semantic_file"),
            SemanticModelAvailable = semanticAvailable,
            MsbuildLoaded = false,
            NetAnalyzersAvailable = diagBatch?.NetAnalyzersAvailable ?? false,
            ProjectReferencesResolved = false,
            CompilationErrorCount = compilationErrorCount,
            SyntheticWrapperUsed = syntheticWrapperUsed,
            Notes = new List<string>()
        };
        if (syntheticWrapperUsed)
            contextInfo.Notes.Add("Standalone method wrapped in synthetic BCL container for compilation context.");
        if (diagBatch?.LoadError != null)
            contextInfo.Notes.Add($"NetAnalyzers unavailable: {diagBatch.LoadError}");

        var (classes, methods, avgUnresolved) = AnalyzeSyntaxTree(
            tree: tree,
            semanticModel: semanticModel,
            diagBatch: diagBatch,
            normOptions: normOptions,
            filePath: request.FilePath,
            lineOffset: lineOffset,
            snippetMode: syntheticWrapperUsed,
            includePropertyAccessors: normalizedMode != "standalone_method",
            contextInfo: contextInfo);

        contextInfo.UnresolvedSymbolRatio = Math.Round(avgUnresolved, 6);
        foreach (var m in methods)
        {
            m.AnalysisContext = contextInfo;
        }

        return new FileAnalysisResponse
        {
            RequestId = request.RequestId,
            Success = syntaxErrors.Count == 0,
            AnalysisMode = normalizedMode,
            AnalyzerVersion = "roslyn-v7.0.0",
            FilePath = request.FilePath,
            HasSyntaxErrors = syntaxErrors.Count > 0,
            SyntaxErrorCount = syntaxErrors.Count,
            SyntaxErrors = syntaxErrors,
            SemanticModelAvailable = semanticAvailable,
            AnalysisContext = contextInfo,
            Classes = classes,
            Methods = methods,
            AnalyzedFiles = new List<string> { request.FilePath },
            ErrorMessage = syntaxErrors.Count > 0
                ? $"Detected {syntaxErrors.Count} C# syntax error(s)."
                : null
        };
    }

    public static (List<ClassAnalysisRecord> Classes, List<MethodAnalysisRecord> Methods, double AvgUnresolvedRatio) AnalyzeSyntaxTree(
        SyntaxTree tree,
        SemanticModel? semanticModel,
        AnalyzerDiagnosticBatch? diagBatch,
        NormalizationOptions normOptions,
        string filePath,
        int lineOffset,
        bool snippetMode,
        bool includePropertyAccessors,
        AnalysisContextInfo contextInfo)
    {
        var root = tree.GetRoot();
        var syntaxDiagnostics = tree.GetDiagnostics()
            .Where(d => d.Severity == DiagnosticSeverity.Error)
            .ToList();

        var classMap = ClassAnalyzer.AnalyzeClassesInTree(
            tree: tree,
            semanticModel: semanticModel,
            diagBatch: diagBatch,
            filePath: filePath,
            lineOffset: lineOffset,
            snippetMode: snippetMode);

        var classes = classMap.Values
            .Where(c => !(snippetMode && c.ClassName == "SnippetContainer" && c.FieldCount == 0 && c.PropertyCount == 0))
            .ToList();

        var methods = new List<MethodAnalysisRecord>();
        double unresolvedSum = 0.0;

        foreach (var node in root.DescendantNodes())
        {
            bool isMethodOrCtor = node is MethodDeclarationSyntax or ConstructorDeclarationSyntax;
            bool isAccessor = includePropertyAccessors && node is AccessorDeclarationSyntax acc &&
                              (acc.Body != null || acc.ExpressionBody != null) &&
                              acc.Keyword.Kind() is SyntaxKind.GetKeyword or SyntaxKind.SetKeyword or SyntaxKind.InitKeyword;
            if (!isMethodOrCtor && !isAccessor)
                continue;

            if (node is BaseMethodDeclarationSyntax bmd && bmd.Body == null && bmd.ExpressionBody == null)
                continue;

            if (isAccessor && node is AccessorDeclarationSyntax accNode)
            {
                // Skip trivial 1-statement backing-field getters/setters unless inside complex blocks
                int stmtCount = accNode.Body?.Statements.Count ?? 1;
                if (stmtCount < 2 && accNode.ExpressionBody == null)
                    continue;
            }

            var (className, typeKind) = ResolveEnclosingTypeChain(node, snippetMode);
            if (string.IsNullOrWhiteSpace(className))
                continue;

            var enclosingTypeNode = node.Ancestors().OfType<TypeDeclarationSyntax>().FirstOrDefault();
            ClassAnalysisRecord? enclosingClassRec = null;
            if (enclosingTypeNode != null)
                classMap.TryGetValue(enclosingTypeNode, out enclosingClassRec);

            string memberKind;
            string methodName;
            string signature;
            if (node is MethodDeclarationSyntax md)
            {
                memberKind = "method";
                methodName = md.Identifier.Text;
                signature = BuildSignature(md, methodName);
            }
            else if (node is ConstructorDeclarationSyntax cd)
            {
                memberKind = "constructor";
                methodName = cd.Identifier.Text;
                signature = BuildSignature(cd, methodName);
            }
            else if (node is AccessorDeclarationSyntax ad && ad.Parent?.Parent is PropertyDeclarationSyntax prop)
            {
                memberKind = ad.Keyword.IsKind(SyntaxKind.GetKeyword) ? "property_getter" : "property_setter";
                methodName = $"{prop.Identifier.Text}_{ad.Keyword.Text}";
                signature = $"{prop.Type.ToString().Trim()} {prop.Identifier.Text}.{ad.Keyword.Text}";
            }
            else
            {
                continue;
            }

            if (string.IsNullOrWhiteSpace(methodName))
                continue;

            var lineSpan = node.GetLocation().GetLineSpan();
            int startLine = Math.Max(1, lineSpan.StartLinePosition.Line + 1 - lineOffset);
            int endLine = Math.Max(startLine, lineSpan.EndLinePosition.Line + 1 - lineOffset);
            int startCol = lineSpan.StartLinePosition.Character + 1;
            int endCol = lineSpan.EndLinePosition.Character + 1;

            bool methodHasErrors = syntaxDiagnostics.Any(d => d.Location.SourceSpan.IntersectsWith(node.Span));
            string rawSource = node.ToFullString().Trim('\r', '\n');

            var normResult = NormalizerAndTokenizer.Analyze(node, normOptions);
            var astMetrics = AstExtractor.Extract(node);
            var astPatterns = AstExtractor.ExtractAstPatterns(node);
            var cfgMetrics = CfgExtractor.Extract(node, semanticModel);
            var dfgMetrics = DfgExtractor.Extract(node, semanticModel);
            var structMetrics = StructuralExtractor.Extract(node, astMetrics, cfgMetrics);
            var (defectPatternMetrics, patternFindings) = DefectPatternExtractor.Extract(
                node,
                lineOffset: lineOffset,
                filePath: filePath,
                semanticModel: semanticModel);
            var (semanticMetrics, semanticFindings) = SemanticExtractor.Extract(
                node,
                semanticModel: semanticModel,
                diagBatch: diagBatch,
                filePath: filePath,
                lineOffset: lineOffset,
                contextInfo: contextInfo,
                enclosingClass: enclosingClassRec);

            // Merge & deduplicate deterministic findings by (RuleId, Line)
            var mergedFindings = new List<DeterministicFindingRecord>();
            var seenKeys = new HashSet<(string, int)>();
            foreach (var f in semanticFindings.Concat(patternFindings))
            {
                if (seenKeys.Add((f.RuleId, f.Line)))
                    mergedFindings.Add(f);
            }

            unresolvedSum += dfgMetrics.GetValueOrDefault("dfg_unresolved_symbol_ratio", 0.0);

            var warnings = new List<string>();
            if (semanticModel == null) warnings.Add("semantic_model_unavailable");
            if (cfgMetrics.GetValueOrDefault("cfg_succeeded", 0.0) < 0.5) warnings.Add("cfg_analysis_unavailable");
            if (dfgMetrics.GetValueOrDefault("dfg_succeeded", 0.0) < 0.5) warnings.Add("dfg_analysis_unavailable");
            if (methodHasErrors) warnings.Add("method_contains_syntax_errors");

            var modifiers = node switch
            {
                BaseMethodDeclarationSyntax bmdMod => bmdMod.Modifiers,
                AccessorDeclarationSyntax accMod => accMod.Modifiers,
                _ => default
            };
            bool isExprBodied = node switch
            {
                BaseMethodDeclarationSyntax bmdB => bmdB.ExpressionBody != null && bmdB.Body == null,
                AccessorDeclarationSyntax accB => accB.ExpressionBody != null && accB.Body == null,
                _ => false
            };

            methods.Add(new MethodAnalysisRecord
            {
                FilePath = filePath,
                ClassName = className,
                TypeKind = typeKind,
                MemberKind = memberKind,
                MethodName = methodName,
                MethodSignature = signature,
                StartLine = startLine,
                EndLine = endLine,
                StartColumn = startCol,
                EndColumn = endCol,
                IsConstructor = node is ConstructorDeclarationSyntax,
                IsStatic = modifiers.Any(m => m.IsKind(SyntaxKind.StaticKeyword)),
                IsAsync = modifiers.Any(m => m.IsKind(SyntaxKind.AsyncKeyword)),
                IsGeneric = node is MethodDeclarationSyntax mds && mds.TypeParameterList != null,
                IsExpressionBodied = isExprBodied,
                HasSyntaxErrors = methodHasErrors,
                RawSource = rawSource,
                NormalizedSource = normResult.NormalizedSource,
                StructuralHash = normResult.StructuralHash,
                TokensNormalized = normResult.TokensNormalized,
                ApiCalls = normResult.ApiCalls,
                AstPatterns = astPatterns,
                LexicalMetrics = normResult.LexicalMetrics,
                AstMetrics = astMetrics,
                CfgMetrics = cfgMetrics,
                DfgMetrics = dfgMetrics,
                StructuralMetrics = structMetrics,
                DefectPatternMetrics = defectPatternMetrics,
                SemanticMetrics = semanticMetrics,
                DeterministicFindings = mergedFindings,
                AnalysisContext = contextInfo,
                ExtractionWarnings = warnings
            });
        }

        double avgUnresolved = methods.Count > 0 ? unresolvedSum / methods.Count : 0.0;
        return (classes, methods, avgUnresolved);
    }

    private static (string WrappedSource, int LineOffset) WrapStandaloneMethod(string rawInput)
    {
        var rawLines = rawInput.Replace("\r\n", "\n").Split('\n');
        var existingUsings = new HashSet<string>(StringComparer.Ordinal);
        int bodyStartIdx = 0;
        var userUsings = new List<string>();

        while (bodyStartIdx < rawLines.Length)
        {
            string trimmed = rawLines[bodyStartIdx].Trim();
            if (trimmed.StartsWith("using ", StringComparison.Ordinal) && trimmed.EndsWith(";", StringComparison.Ordinal))
            {
                userUsings.Add(rawLines[bodyStartIdx]);
                existingUsings.Add(trimmed);
                bodyStartIdx++;
            }
            else if (string.IsNullOrWhiteSpace(trimmed))
            {
                userUsings.Add(rawLines[bodyStartIdx]);
                bodyStartIdx++;
            }
            else
            {
                break;
            }
        }

        var extraUsings = DefaultUsings.Where(u => !existingUsings.Contains(u)).ToList();
        var header = new List<string>();
        header.AddRange(userUsings);
        header.AddRange(extraUsings);
        header.Add($"public class {DummyContainerName}");
        header.Add("{");

        int insertedPrefixLines = extraUsings.Count + 2;
        var bodyLines = rawLines.Skip(bodyStartIdx);
        string combined = string.Join("\n", header) + "\n" + string.Join("\n", bodyLines) + "\n}";
        return (combined, insertedPrefixLines);
    }

    private static (string className, string typeKind) ResolveEnclosingTypeChain(SyntaxNode node, bool snippetMode)
    {
        var names = new List<string>();
        string outermostKind = "class";
        foreach (var anc in node.Ancestors())
        {
            if (anc is TypeDeclarationSyntax td)
            {
                string id = td.Identifier.Text;
                if (snippetMode && id == DummyContainerName)
                {
                    if (names.Count == 0)
                    {
                        names.Add("SnippetContainer");
                        outermostKind = "class";
                    }
                    continue;
                }
                if (!string.IsNullOrWhiteSpace(id))
                {
                    names.Add(id);
                    outermostKind = td switch
                    {
                        StructDeclarationSyntax => "struct",
                        RecordDeclarationSyntax => "record",
                        _ => "class"
                    };
                }
            }
        }
        names.Reverse();
        return (string.Join(".", names), outermostKind);
    }

    private static string BuildSignature(BaseMethodDeclarationSyntax methodDecl, string methodName)
    {
        var paramTypes = methodDecl.ParameterList.Parameters
            .Select(p => p.Type?.ToString().Trim() ?? "var");
        string typeParams = methodDecl is MethodDeclarationSyntax md && md.TypeParameterList != null
            ? md.TypeParameterList.ToString()
            : string.Empty;
        string returnType = methodDecl is MethodDeclarationSyntax mret
            ? mret.ReturnType.ToString().Trim() + " "
            : string.Empty;
        return $"{returnType}{methodName}{typeParams}({string.Join(", ", paramTypes)})";
    }

    private static List<MetadataReference> LoadPlatformReferences()
    {
        var refs = new List<MetadataReference>();
        try
        {
            if (AppContext.GetData("TRUSTED_PLATFORM_ASSEMBLIES") is string tpa)
            {
                foreach (var path in tpa.Split(Path.PathSeparator))
                {
                    if (!string.IsNullOrWhiteSpace(path) && File.Exists(path))
                    {
                        var name = Path.GetFileName(path);
                        if (name.StartsWith("System.", StringComparison.Ordinal) ||
                            name.StartsWith("Microsoft.CSharp", StringComparison.Ordinal) ||
                            name.Equals("mscorlib.dll", StringComparison.OrdinalIgnoreCase) ||
                            name.Equals("netstandard.dll", StringComparison.OrdinalIgnoreCase))
                        {
                            refs.Add(MetadataReference.CreateFromFile(path));
                        }
                    }
                }
            }
        }
        catch
        {
            // Keep partial compilation if platform references cannot be loaded
        }
        return refs;
    }
}
