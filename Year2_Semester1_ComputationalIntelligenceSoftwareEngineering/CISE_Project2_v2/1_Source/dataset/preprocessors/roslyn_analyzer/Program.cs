using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Text.RegularExpressions;
using System.Xml.Linq;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

namespace RoslynAnalyzer;

internal sealed record ContextFileItem(string? path, string? code);

internal sealed record InputItem(
    string? id,
    string? code,
    string? mode = null,
    string? enclosing_file = null,
    string? target_file_path = null,
    string? project_path = null,
    List<ContextFileItem>? context_files = null,
    string? before_code = null,
    string? after_code = null
);

internal sealed class CachedWorkspace
{
    public string ProjectPath { get; init; } = "";
    public CSharpCompilation Compilation { get; init; } = null!;
    public Dictionary<string, SyntaxTree> TreesByPath { get; init; } = new(StringComparer.OrdinalIgnoreCase);
    public Dictionary<SyntaxTree, SemanticModel> Models { get; init; } = new();
    public int ProjectFilesCount { get; init; }
    public int ResolvedRefsCount { get; init; }
    public List<string> UnresolvedPackages { get; init; } = new();
}

public static class Program
{
    private static readonly Regex TopLevelDeclRegex = new(
        @"\b(namespace|class|struct|interface|record|enum)\s+[A-Za-z_@][A-Za-z0-9_]*",
        RegexOptions.Compiled | RegexOptions.Multiline
    );

    private static readonly Regex WhitespaceRegex = new(@"\s+", RegexOptions.Compiled);
    private static readonly Regex TokenRegex = new(@"[A-Za-z_][A-Za-z0-9_]*", RegexOptions.Compiled);
    private static readonly Regex SlnProjectRegex = new(
        @"Project\(""[^""]+""\)\s*=\s*""[^""]+"",\s*""([^""]+\.csproj)""",
        RegexOptions.Compiled | RegexOptions.IgnoreCase
    );

    private static readonly HashSet<string> DisposableMethodNames = new(StringComparer.Ordinal)
    {
        "Dispose", "Close", "DisposeAsync"
    };

    private static readonly HashSet<string> UnresolvedSymbolDiagIds = new(StringComparer.Ordinal)
    {
        "CS0103", "CS0246", "CS0234", "CS1061", "CS0400"
    };

    private static readonly string[] NativeDllSubstrings =
    {
        "Native", "mscordac", "coreclr", "clrgc", "clrjit", "hostfxr", "hostpolicy", "dbgshim", "SOS"
    };

    private static readonly string[] ContextDependentFeatureKeys =
    {
        "ctx_internal_callees_count",
        "ctx_external_callees_count",
        "ctx_unresolved_callees_count",
        "ctx_callers_in_scope_count",
        "ctx_callee_returns_disposable_count",
        "ctx_callee_returns_nullable_count",
        "ctx_callee_throws_count",
        "ctx_callee_disposes_arg_count",
        "ctx_caller_passes_null_count",
        "ctx_enclosing_class_implements_disposable",
        "ctx_enclosing_class_field_count",
        "ctx_target_field_reads",
        "ctx_target_field_writes",
        "ctx_disposable_in_undisposed_field",
        "ctx_nullable_field_unguarded_deref",
        "ctx_context_idisposable_unmanaged",
        "ctx_target_null_diags",
    };

    private static List<MetadataReference> BuildFrameworkReferences()
    {
        var loadedNames = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var refs = new List<MetadataReference>();

        var coreDir = Path.GetDirectoryName(typeof(object).Assembly.Location) ?? AppContext.BaseDirectory;
        var candidateDirs = new List<string> { coreDir };

        // Attempt to also include sibling Microsoft.AspNetCore.App runtime directory if installed
        try
        {
            var netCoreAppDir = Directory.GetParent(coreDir); // version dir -> Microsoft.NETCore.App
            var sharedDir = netCoreAppDir?.Parent; // shared
            var aspRoot = sharedDir is not null ? Path.Combine(sharedDir.FullName, "Microsoft.AspNetCore.App") : null;
            if (aspRoot is not null && Directory.Exists(aspRoot))
            {
                var coreVer = Path.GetFileName(coreDir);
                var sameVer = Path.Combine(aspRoot, coreVer);
                if (Directory.Exists(sameVer))
                {
                    candidateDirs.Add(sameVer);
                }
                else
                {
                    var latest = Directory.GetDirectories(aspRoot).OrderByDescending(d => d).FirstOrDefault();
                    if (latest is not null) candidateDirs.Add(latest);
                }
            }
        }
        catch
        {
            // Safe fallback to coreDir only
        }

        foreach (var dir in candidateDirs)
        {
            if (!Directory.Exists(dir)) continue;
            IEnumerable<string> dlls;
            try
            {
                dlls = Directory.EnumerateFiles(dir, "*.dll", SearchOption.TopDirectoryOnly);
            }
            catch
            {
                continue;
            }

            foreach (var dllPath in dlls)
            {
                var fileName = Path.GetFileName(dllPath);
                var simpleName = Path.GetFileNameWithoutExtension(dllPath);
                if (loadedNames.Contains(simpleName)) continue;
                if (NativeDllSubstrings.Any(sub => fileName.Contains(sub, StringComparison.OrdinalIgnoreCase)))
                {
                    continue;
                }
                try
                {
                    refs.Add(MetadataReference.CreateFromFile(dllPath));
                    loadedNames.Add(simpleName);
                }
                catch
                {
                    // Skip native or unreadable PE assemblies safely
                }
            }
        }

        return refs;
    }

    private static string NormalizeWs(string s)
    {
        return WhitespaceRegex.Replace((s ?? string.Empty).Trim(), " ");
    }

    private static HashSet<string> TokenizeCode(string s)
    {
        var set = new HashSet<string>(StringComparer.Ordinal);
        foreach (Match m in TokenRegex.Matches(s ?? string.Empty))
        {
            set.Add(m.Value);
        }
        return set;
    }

    private static double TokenJaccard(HashSet<string> a, HashSet<string> b)
    {
        if (a.Count == 0 && b.Count == 0) return 0.0;
        int inter = 0;
        foreach (var x in a)
        {
            if (b.Contains(x)) inter++;
        }
        int union = a.Count + b.Count - inter;
        return union > 0 ? (double)inter / union : 0.0;
    }

    private static bool ImplementsDisposable(ITypeSymbol? typeSymbol)
    {
        if (typeSymbol is null) return false;
        if (typeSymbol.Name is "IDisposable" or "IAsyncDisposable") return true;
        foreach (var iface in typeSymbol.AllInterfaces)
        {
            if (iface.Name is "IDisposable" or "IAsyncDisposable")
            {
                return true;
            }
        }
        return false;
    }

    private static bool IsManagedByScope(SyntaxNode node, HashSet<string> disposedVars)
    {
        SyntaxNode? cur = node.Parent;
        while (cur is not null)
        {
            if (cur is UsingStatementSyntax or ReturnStatementSyntax or ArrowExpressionClauseSyntax)
            {
                return true;
            }
            if (cur is LocalDeclarationStatementSyntax localDecl && localDecl.UsingKeyword.IsKind(SyntaxKind.UsingKeyword))
            {
                return true;
            }
            cur = cur.Parent;
        }

        if (node.Parent is EqualsValueClauseSyntax { Parent: VariableDeclaratorSyntax vDecl })
        {
            var vName = vDecl.Identifier.ValueText;
            if (disposedVars.Contains(vName)) return true;
        }
        if (node.Parent is AssignmentExpressionSyntax assign)
        {
            var target = assign.Left.ToString().Trim();
            if (disposedVars.Contains(target)) return true;
        }
        return false;
    }

    private static string? TryGetAssignedVarName(SyntaxNode node)
    {
        if (node.Parent is EqualsValueClauseSyntax { Parent: VariableDeclaratorSyntax vDecl })
        {
            return vDecl.Identifier.ValueText;
        }
        if (node.Parent is AssignmentExpressionSyntax assign)
        {
            return assign.Left.ToString().Trim();
        }
        return null;
    }

    private static bool HasNullGuardBefore(string symbolName, int targetPos, string nodeTextBefore)
    {
        if (string.IsNullOrWhiteSpace(symbolName) || string.IsNullOrWhiteSpace(nodeTextBefore))
        {
            return false;
        }
        var esc = Regex.Escape(symbolName.TrimStart('@'));
        var pat = $@"(?:\b{esc}\s*(?:==|!=|\bis\b)\s*(?:not\s+)?null\b|\bnull\s*(?:==|!=)\s*{esc}\b|\b{esc}\s*(?:\?\.|\?\?)|(?:IsNullOrEmpty|IsNullOrWhiteSpace|ThrowIfNull)\s*\([^)]*\b{esc}\b)";
        return Regex.IsMatch(nodeTextBefore, pat);
    }

    private static bool CalleeDisposesParameter(BaseMethodDeclarationSyntax calleeSyntax, int paramIdx)
    {
        var parameters = calleeSyntax.ParameterList.Parameters;
        if (paramIdx < 0 || paramIdx >= parameters.Count) return false;
        var paramName = parameters[paramIdx].Identifier.ValueText;
        if (string.IsNullOrEmpty(paramName)) return false;

        foreach (var inv in calleeSyntax.DescendantNodes().OfType<InvocationExpressionSyntax>())
        {
            if (inv.Expression is MemberAccessExpressionSyntax ma &&
                DisposableMethodNames.Contains(ma.Name.Identifier.ValueText) &&
                string.Equals(ma.Expression.ToString().Trim(), paramName, StringComparison.Ordinal))
            {
                return true;
            }
        }
        foreach (var us in calleeSyntax.DescendantNodes().OfType<UsingStatementSyntax>())
        {
            var exprTxt = us.Expression?.ToString().Trim() ?? "";
            if (string.Equals(exprTxt, paramName, StringComparison.Ordinal))
            {
                return true;
            }
        }
        return false;
    }

    private static SyntaxNode? LocateTargetNode(SyntaxTree tree, string? snippetCode)
    {
        var root = tree.GetRoot();
        var rawSnippet = (snippetCode ?? string.Empty).Trim();
        if (string.IsNullOrEmpty(rawSnippet))
        {
            return root;
        }

        var normSnippet = NormalizeWs(rawSnippet);
        var candidates = root.DescendantNodes()
            .Where(n => n is BaseMethodDeclarationSyntax or LocalFunctionStatementSyntax or TypeDeclarationSyntax)
            .ToList();
        if (candidates.Count == 0)
        {
            return null;
        }

        // Pass 1: exact normalized match (prefer smallest matching AST node)
        var exactMatches = new List<SyntaxNode>();
        foreach (var c in candidates)
        {
            if (NormalizeWs(c.ToFullString()) == normSnippet || NormalizeWs(c.ToString()) == normSnippet)
            {
                exactMatches.Add(c);
            }
        }
        if (exactMatches.Count > 0)
        {
            return exactMatches.OrderBy(c => c.Span.Length).First();
        }

        // Pass 2: normalized substring containment
        var subMatches = new List<SyntaxNode>();
        foreach (var c in candidates)
        {
            var normC = NormalizeWs(c.ToString());
            if (normC.Contains(normSnippet, StringComparison.Ordinal))
            {
                subMatches.Add(c);
            }
            else if (normSnippet.Contains(normC, StringComparison.Ordinal) &&
                     normC.Length >= Math.Max(20, (int)(normSnippet.Length * 0.40)))
            {
                subMatches.Add(c);
            }
        }
        if (subMatches.Count > 0)
        {
            // Prefer exact method declarations over enclosing classes if both match closely
            var methodSubs = subMatches.Where(c => c is BaseMethodDeclarationSyntax or LocalFunctionStatementSyntax).ToList();
            if (methodSubs.Count > 0)
            {
                return methodSubs.OrderBy(c => Math.Abs(c.Span.Length - rawSnippet.Length)).First();
            }
            return subMatches.OrderBy(c => Math.Abs(c.Span.Length - rawSnippet.Length)).First();
        }

        // Pass 3: identifier/keyword Jaccard >= 0.70 fallback
        var snipTokens = TokenizeCode(rawSnippet);
        SyntaxNode? bestNode = null;
        double bestJ = 0.0;
        foreach (var c in candidates)
        {
            var j = TokenJaccard(snipTokens, TokenizeCode(c.ToString()));
            if (j >= 0.70 && j > bestJ)
            {
                bestJ = j;
                bestNode = c;
            }
        }
        return bestNode;
    }

    private static CachedWorkspace LoadProjectWorkspace(
        string projectOrSlnPath,
        List<MetadataReference> baseRefs,
        Dictionary<string, CachedWorkspace> cache
    )
    {
        var fullPath = Path.GetFullPath(projectOrSlnPath);
        if (cache.TryGetValue(fullPath, out var existing))
        {
            return existing;
        }

        var csprojQueue = new Queue<string>();
        var visitedCsprojs = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var csFiles = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var extraRefs = new List<MetadataReference>();
        var seenRefNames = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var unresolvedPackages = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

        if (Directory.Exists(fullPath))
        {
            var sln = Directory.EnumerateFiles(fullPath, "*.sln", SearchOption.TopDirectoryOnly).FirstOrDefault();
            if (sln is not null)
            {
                fullPath = Path.GetFullPath(sln);
            }
            else
            {
                var proj = Directory.EnumerateFiles(fullPath, "*.csproj", SearchOption.TopDirectoryOnly).FirstOrDefault();
                if (proj is not null)
                {
                    fullPath = Path.GetFullPath(proj);
                }
                else
                {
                    foreach (var cs in Directory.EnumerateFiles(fullPath, "*.cs", SearchOption.AllDirectories))
                    {
                        var norm = cs.Replace('\\', '/');
                        if (norm.Contains("/bin/") || norm.Contains("/obj/") || norm.Contains("/.git/")) continue;
                        csFiles.Add(Path.GetFullPath(cs));
                    }
                }
            }
        }

        if (File.Exists(fullPath) && fullPath.EndsWith(".sln", StringComparison.OrdinalIgnoreCase))
        {
            var slnDir = Path.GetDirectoryName(fullPath) ?? "";
            var slnText = File.ReadAllText(fullPath);
            foreach (Match m in SlnProjectRegex.Matches(slnText))
            {
                var rel = m.Groups[1].Value.Replace('\\', Path.DirectorySeparatorChar);
                var projAbs = Path.GetFullPath(Path.Combine(slnDir, rel));
                if (File.Exists(projAbs))
                {
                    csprojQueue.Enqueue(projAbs);
                }
            }
        }
        else if (File.Exists(fullPath) && fullPath.EndsWith(".csproj", StringComparison.OrdinalIgnoreCase))
        {
            csprojQueue.Enqueue(fullPath);
        }

        while (csprojQueue.Count > 0)
        {
            var csproj = csprojQueue.Dequeue();
            if (!visitedCsprojs.Add(csproj) || !File.Exists(csproj)) continue;
            var projDir = Path.GetDirectoryName(csproj) ?? "";
            var removedRel = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

            try
            {
                var doc = XDocument.Load(csproj);
                foreach (var elem in doc.Descendants())
                {
                    var lname = elem.Name.LocalName;
                    if (lname == "ProjectReference")
                    {
                        var inc = elem.Attribute("Include")?.Value;
                        if (!string.IsNullOrWhiteSpace(inc))
                        {
                            var refAbs = Path.GetFullPath(Path.Combine(projDir, inc.Replace('\\', Path.DirectorySeparatorChar)));
                            if (File.Exists(refAbs)) csprojQueue.Enqueue(refAbs);
                        }
                    }
                    else if (lname == "PackageReference")
                    {
                        var pkg = elem.Attribute("Include")?.Value;
                        var ver = elem.Attribute("Version")?.Value ?? elem.Element(elem.Name.Namespace + "Version")?.Value ?? "";
                        if (!string.IsNullOrWhiteSpace(pkg))
                        {
                            unresolvedPackages.Add(string.IsNullOrEmpty(ver) ? pkg : $"{pkg} ({ver})");
                        }
                    }
                    else if (lname == "Reference")
                    {
                        var hint = elem.Elements().FirstOrDefault(x => x.Name.LocalName == "HintPath")?.Value;
                        if (!string.IsNullOrWhiteSpace(hint))
                        {
                            var hintAbs = Path.GetFullPath(Path.Combine(projDir, hint.Replace('\\', Path.DirectorySeparatorChar)));
                            var sName = Path.GetFileNameWithoutExtension(hintAbs);
                            if (File.Exists(hintAbs) && seenRefNames.Add(sName))
                            {
                                try { extraRefs.Add(MetadataReference.CreateFromFile(hintAbs)); } catch { }
                            }
                        }
                    }
                    else if (lname == "Compile")
                    {
                        var rem = elem.Attribute("Remove")?.Value;
                        if (!string.IsNullOrWhiteSpace(rem))
                        {
                            removedRel.Add(Path.GetFullPath(Path.Combine(projDir, rem.Replace('\\', Path.DirectorySeparatorChar))));
                        }
                    }
                }
            }
            catch
            {
                // Still collect .cs files even if XML parse fails
            }

            if (Directory.Exists(projDir))
            {
                foreach (var cs in Directory.EnumerateFiles(projDir, "*.cs", SearchOption.AllDirectories))
                {
                    var norm = cs.Replace('\\', '/');
                    if (norm.Contains("/bin/") || norm.Contains("/obj/") || norm.Contains("/.git/") || norm.Contains("/.vs/")) continue;
                    var abs = Path.GetFullPath(cs);
                    if (!removedRel.Contains(abs))
                    {
                        csFiles.Add(abs);
                    }
                }
            }
        }

        // Enforce file and total byte bounds safely
        const int maxFiles = 200;
        const long maxTotalBytes = 5_000_000;
        long totalBytes = 0;
        var trees = new List<SyntaxTree>();
        var treesByPath = new Dictionary<string, SyntaxTree>(StringComparer.OrdinalIgnoreCase);
        var parseOpts = CSharpParseOptions.Default.WithLanguageVersion(LanguageVersion.Latest);

        foreach (var file in csFiles.OrderBy(p => p, StringComparer.OrdinalIgnoreCase))
        {
            if (trees.Count >= maxFiles || totalBytes >= maxTotalBytes) break;
            try
            {
                var content = File.ReadAllText(file);
                totalBytes += content.Length;
                var tree = CSharpSyntaxTree.ParseText(content, parseOpts, path: file);
                trees.Add(tree);
                treesByPath[file] = tree;
            }
            catch
            {
                // Skip unreadable source files
            }
        }

        var allRefs = new List<MetadataReference>(baseRefs);
        allRefs.AddRange(extraRefs);
        var compOpts = new CSharpCompilationOptions(
            OutputKind.DynamicallyLinkedLibrary,
            nullableContextOptions: NullableContextOptions.Enable
        );
        var compilation = CSharpCompilation.Create("ProjectContextAsm", trees, allRefs, compOpts);
        var models = new Dictionary<SyntaxTree, SemanticModel>();
        foreach (var t in trees)
        {
            models[t] = compilation.GetSemanticModel(t);
        }

        var ws = new CachedWorkspace
        {
            ProjectPath = fullPath,
            Compilation = compilation,
            TreesByPath = treesByPath,
            Models = models,
            ProjectFilesCount = trees.Count,
            ResolvedRefsCount = allRefs.Count,
            UnresolvedPackages = unresolvedPackages.OrderBy(x => x, StringComparer.OrdinalIgnoreCase).ToList(),
        };
        cache[fullPath] = ws;
        return ws;
    }

    private static Dictionary<string, double?> ComputeBaseFeaturesForNode(
        SyntaxTree tree,
        SyntaxNode scopeNode,
        SemanticModel model
    )
    {
        int syntaxErrors = tree.GetDiagnostics().Count(d =>
            d.Severity == DiagnosticSeverity.Error && scopeNode.Span.Contains(d.Location.SourceSpan));

        int cs8600 = 0, cs8602 = 0, cs8603 = 0, cs8604 = 0, cs0165 = 0, cs0162 = 0, cs0168_0219 = 0, cs4014 = 0, cs1998 = 0;
        foreach (var diag in model.GetDiagnostics(scopeNode.Span))
        {
            switch (diag.Id)
            {
                case "CS8600": cs8600++; break;
                case "CS8602": cs8602++; break;
                case "CS8603": cs8603++; break;
                case "CS8604": cs8604++; break;
                case "CS0165": cs0165++; break;
                case "CS0162": cs0162++; break;
                case "CS0168":
                case "CS0219": cs0168_0219++; break;
                case "CS4014": cs4014++; break;
                case "CS1998": cs1998++; break;
            }
        }

        var disposedVars = new HashSet<string>(StringComparer.Ordinal);
        foreach (var inv in scopeNode.DescendantNodes().OfType<InvocationExpressionSyntax>())
        {
            if (inv.Expression is MemberAccessExpressionSyntax ma &&
                DisposableMethodNames.Contains(ma.Name.Identifier.ValueText))
            {
                disposedVars.Add(ma.Expression.ToString().Trim());
            }
            else if (inv.Expression is MemberBindingExpressionSyntax mb &&
                     DisposableMethodNames.Contains(mb.Name.Identifier.ValueText) &&
                     inv.Parent is ConditionalAccessExpressionSyntax cond)
            {
                disposedVars.Add(cond.Expression.ToString().Trim());
            }
        }

        int dispCreations = 0, dispManaged = 0;
        foreach (var node in scopeNode.DescendantNodes())
        {
            if (node is BaseObjectCreationExpressionSyntax objCreate)
            {
                var tInfo = model.GetTypeInfo(objCreate);
                if (ImplementsDisposable(tInfo.Type ?? tInfo.ConvertedType))
                {
                    dispCreations++;
                    if (IsManagedByScope(objCreate, disposedVars)) dispManaged++;
                }
            }
            else if (node is InvocationExpressionSyntax inv)
            {
                var sym = model.GetSymbolInfo(inv).Symbol as IMethodSymbol;
                if (sym is not null && sym.ReturnType is not null && ImplementsDisposable(sym.ReturnType))
                {
                    dispCreations++;
                    if (IsManagedByScope(inv, disposedVars)) dispManaged++;
                }
            }
        }
        int dispUnmanaged = Math.Max(0, dispCreations - dispManaged);

        int dfVarsDeclared = 0, dfAlwaysAssigned = 0, dfReadNotAlwaysAssigned = 0, dfCaptured = 0, dfFlowsIn = 0;
        int cfExitPoints = 0, cfReachableEndpoints = 0;
        var methodNodes = scopeNode is BaseMethodDeclarationSyntax selfM
            ? new[] { selfM }
            : scopeNode.DescendantNodes().OfType<BaseMethodDeclarationSyntax>().ToArray();

        foreach (var method in methodNodes)
        {
            if (method.Body is null) continue;
            var df = model.AnalyzeDataFlow(method.Body);
            if (df is { Succeeded: true })
            {
                dfVarsDeclared += df.VariablesDeclared.Length;
                dfAlwaysAssigned += df.AlwaysAssigned.Length;
                var readSet = new HashSet<ISymbol>(df.ReadInside, SymbolEqualityComparer.Default);
                var alwaysSet = new HashSet<ISymbol>(df.AlwaysAssigned, SymbolEqualityComparer.Default);
                foreach (var sym in df.VariablesDeclared)
                {
                    if (readSet.Contains(sym) && !alwaysSet.Contains(sym))
                    {
                        dfReadNotAlwaysAssigned++;
                    }
                }
                dfCaptured += df.Captured.Length;
                dfFlowsIn += df.DataFlowsIn.Length;
            }

            var cf = model.AnalyzeControlFlow(method.Body);
            if (cf is { Succeeded: true })
            {
                cfExitPoints += cf.ExitPoints.Length;
                if (cf.EndPointIsReachable) cfReachableEndpoints++;
            }
        }

        double dfAlwaysRatio = dfVarsDeclared > 0 ? (double)dfAlwaysAssigned / dfVarsDeclared : 1.0;
        double dispUnmanagedRatio = (double)dispUnmanaged / (1.0 + dispCreations);
        int nullTotal = cs8600 + cs8602 + cs8603 + cs8604;

        return new Dictionary<string, double?>
        {
            ["roslyn_syntax_errors"] = syntaxErrors,
            ["roslyn_diag_cs8600"] = cs8600,
            ["roslyn_diag_cs8602"] = cs8602,
            ["roslyn_diag_cs8603"] = cs8603,
            ["roslyn_diag_cs8604"] = cs8604,
            ["roslyn_diag_null_total"] = nullTotal,
            ["roslyn_diag_cs0165"] = cs0165,
            ["roslyn_diag_cs0162"] = cs0162,
            ["roslyn_diag_cs0168_cs0219"] = cs0168_0219,
            ["roslyn_diag_cs4014"] = cs4014,
            ["roslyn_diag_cs1998"] = cs1998,
            ["roslyn_idisposable_creations"] = dispCreations,
            ["roslyn_idisposable_managed"] = dispManaged,
            ["roslyn_idisposable_unmanaged"] = dispUnmanaged,
            ["roslyn_idisposable_unmanaged_ratio"] = Math.Round(dispUnmanagedRatio, 6),
            ["roslyn_df_vars_declared"] = dfVarsDeclared,
            ["roslyn_df_always_assigned_ratio"] = Math.Round(dfAlwaysRatio, 6),
            ["roslyn_df_read_not_always_assigned"] = dfReadNotAlwaysAssigned,
            ["roslyn_df_captured_vars"] = dfCaptured,
            ["roslyn_df_flows_in_count"] = dfFlowsIn,
            ["roslyn_cf_exit_points"] = cfExitPoints,
            ["roslyn_cf_reachable_endpoints"] = cfReachableEndpoints,
        };
    }

    private static Dictionary<string, double?> AnalyzeSnippetOnly(string rawCode, List<MetadataReference> refs)
    {
        var cleaned = (rawCode ?? string.Empty).Replace("\r\n", "\n").Trim();
        var needsWrap = !TopLevelDeclRegex.IsMatch(cleaned);
        var preamble = "#nullable enable\nusing System;\nusing System.IO;\nusing System.Linq;\nusing System.Collections.Generic;\nusing System.Threading;\nusing System.Threading.Tasks;\nusing System.Text.RegularExpressions;\nusing System.Xml;\n";
        var source = needsWrap
            ? $"{preamble}\npublic class __SnippetHost__\n{{\n{cleaned}\n}}\n"
            : $"{preamble}\n{cleaned}\n";

        var parseOpts = CSharpParseOptions.Default.WithLanguageVersion(LanguageVersion.Latest);
        var tree = CSharpSyntaxTree.ParseText(source, parseOpts);
        var compOpts = new CSharpCompilationOptions(
            OutputKind.DynamicallyLinkedLibrary,
            nullableContextOptions: NullableContextOptions.Enable
        );
        var compilation = CSharpCompilation.Create("SnippetAsm", new[] { tree }, refs, compOpts);
        var model = compilation.GetSemanticModel(tree);
        return ComputeBaseFeaturesForNode(tree, tree.GetRoot(), model);
    }

    private static (Dictionary<string, double?> features, Dictionary<string, object?> report) AnalyzeWithContext(
        InputItem item,
        List<MetadataReference> baseRefs,
        Dictionary<string, CachedWorkspace> wsCache
    )
    {
        var rawSnippet = (item.code ?? string.Empty).Replace("\r\n", "\n").Trim();
        bool hasProjectPath = !string.IsNullOrWhiteSpace(item.project_path) &&
                              (Directory.Exists(item.project_path) || File.Exists(item.project_path));
        bool hasEnclosingFile = !string.IsNullOrWhiteSpace(item.enclosing_file);
        bool hasExtraContextFiles = item.context_files is { Count: > 0 };

        if (!hasProjectPath && !hasEnclosingFile && !hasExtraContextFiles)
        {
            // Snippet-only inside context mode: base 22 features + 8 always-measured + 17 nulls (never silently 0!)
            var baseFeats = AnalyzeSnippetOnly(rawSnippet, baseRefs);
            baseFeats["ctx_has_enclosing_file"] = 0.0;
            baseFeats["ctx_has_project_context"] = 0.0;
            baseFeats["ctx_target_located"] = 0.0;
            baseFeats["ctx_project_files_count"] = 0.0;
            baseFeats["ctx_resolved_refs_count"] = baseRefs.Count;
            baseFeats["ctx_unresolved_package_refs_count"] = 0.0;
            baseFeats["ctx_symbol_resolution_rate"] = 0.0;
            baseFeats["ctx_unresolved_symbol_errors"] = 0.0;
            foreach (var k in ContextDependentFeatureKeys)
            {
                baseFeats[k] = null;
            }
            return (baseFeats, new Dictionary<string, object?>
            {
                ["context_scope"] = "snippet_only",
                ["target_located"] = false,
                ["project_files_loaded"] = 0,
                ["unresolved_packages"] = Array.Empty<string>(),
            });
        }

        CSharpCompilation compilation;
        SyntaxTree? targetTree = null;
        SemanticModel? targetModel = null;
        int projectFilesCount = 0;
        int resolvedRefsCount = baseRefs.Count;
        var unresolvedPackages = new List<string>();
        var modelsByTree = new Dictionary<SyntaxTree, SemanticModel>();

        if (hasProjectPath)
        {
            var ws = LoadProjectWorkspace(item.project_path!, baseRefs, wsCache);
            compilation = ws.Compilation;
            projectFilesCount = ws.ProjectFilesCount;
            resolvedRefsCount = ws.ResolvedRefsCount;
            unresolvedPackages = ws.UnresolvedPackages;
            modelsByTree = ws.Models;

            if (!string.IsNullOrWhiteSpace(item.target_file_path))
            {
                var normReq = item.target_file_path!.Replace('\\', '/');
                if (ws.TreesByPath.TryGetValue(Path.GetFullPath(item.target_file_path), out var exactT))
                {
                    targetTree = exactT;
                }
                else
                {
                    targetTree = ws.TreesByPath
                        .FirstOrDefault(kv => kv.Key.Replace('\\', '/').EndsWith(normReq, StringComparison.OrdinalIgnoreCase)
                                           || Path.GetFileName(kv.Key).Equals(Path.GetFileName(normReq), StringComparison.OrdinalIgnoreCase))
                        .Value;
                }
            }
        }
        else
        {
            var parseOpts = CSharpParseOptions.Default.WithLanguageVersion(LanguageVersion.Latest);
            var trees = new List<SyntaxTree>();
            if (hasEnclosingFile)
            {
                var encSrc = item.enclosing_file!.Replace("\r\n", "\n").Trim();
                if (!encSrc.Contains("#nullable", StringComparison.Ordinal))
                {
                    encSrc = "#nullable enable\n" + encSrc;
                }
                targetTree = CSharpSyntaxTree.ParseText(encSrc, parseOpts, path: item.target_file_path ?? "EnclosingFile.cs");
                trees.Add(targetTree);
            }
            if (item.context_files is not null)
            {
                foreach (var cf in item.context_files)
                {
                    if (string.IsNullOrWhiteSpace(cf.code)) continue;
                    trees.Add(CSharpSyntaxTree.ParseText(cf.code, parseOpts, path: cf.path ?? "ContextFile.cs"));
                }
            }
            projectFilesCount = trees.Count;
            var compOpts = new CSharpCompilationOptions(
                OutputKind.DynamicallyLinkedLibrary,
                nullableContextOptions: NullableContextOptions.Enable
            );
            compilation = CSharpCompilation.Create("EnclosingContextAsm", trees, baseRefs, compOpts);
            foreach (var t in trees)
            {
                modelsByTree[t] = compilation.GetSemanticModel(t);
            }
        }

        // Locate target AST node inside targetTree or across all compilation trees
        SyntaxNode? targetNode = null;
        if (targetTree is not null)
        {
            targetNode = LocateTargetNode(targetTree, rawSnippet);
            if (targetNode is not null)
            {
                targetModel = modelsByTree.GetValueOrDefault(targetTree) ?? compilation.GetSemanticModel(targetTree);
            }
        }
        if (targetNode is null && !string.IsNullOrEmpty(rawSnippet))
        {
            foreach (var t in compilation.SyntaxTrees)
            {
                var hit = LocateTargetNode(t, rawSnippet);
                if (hit is not null && hit != t.GetRoot())
                {
                    targetTree = t;
                    targetNode = hit;
                    targetModel = modelsByTree.GetValueOrDefault(t) ?? compilation.GetSemanticModel(t);
                    break;
                }
            }
        }
        else if (targetNode is null && targetTree is not null && string.IsNullOrEmpty(rawSnippet))
        {
            targetNode = targetTree.GetRoot();
            targetModel = modelsByTree.GetValueOrDefault(targetTree) ?? compilation.GetSemanticModel(targetTree);
        }

        if (targetTree is null || targetNode is null || targetModel is null)
        {
            var fallbackBase = AnalyzeSnippetOnly(rawSnippet, baseRefs);
            fallbackBase["ctx_has_enclosing_file"] = hasEnclosingFile ? 1.0 : 0.0;
            fallbackBase["ctx_has_project_context"] = hasProjectPath ? 1.0 : 0.0;
            fallbackBase["ctx_target_located"] = 0.0;
            fallbackBase["ctx_project_files_count"] = projectFilesCount;
            fallbackBase["ctx_resolved_refs_count"] = resolvedRefsCount;
            fallbackBase["ctx_unresolved_package_refs_count"] = unresolvedPackages.Count;
            fallbackBase["ctx_symbol_resolution_rate"] = 0.0;
            fallbackBase["ctx_unresolved_symbol_errors"] = 0.0;
            foreach (var k in ContextDependentFeatureKeys)
            {
                fallbackBase[k] = null;
            }
            return (fallbackBase, new Dictionary<string, object?>
            {
                ["context_scope"] = hasProjectPath ? "project" : "enclosing_file",
                ["target_located"] = false,
                ["project_files_loaded"] = projectFilesCount,
                ["unresolved_packages"] = unresolvedPackages,
            });
        }

        // Compute base 22 Roslyn features strictly over targetNode
        var features = ComputeBaseFeaturesForNode(targetTree, targetNode, targetModel);

        // Compute diagnostics in target span only
        var spanDiags = targetModel.GetDiagnostics(targetNode.Span);
        int unresolvedSymbolErrors = spanDiags.Count(d => UnresolvedSymbolDiagIds.Contains(d.Id));
        int targetNullDiags = spanDiags.Count(d => d.Id is "CS8600" or "CS8602" or "CS8603" or "CS8604");

        // Symbol resolution rate
        int totalSymChecks = 0, resolvedSymChecks = 0;
        foreach (var node in targetNode.DescendantNodes())
        {
            if (node is InvocationExpressionSyntax or ObjectCreationExpressionSyntax or IdentifierNameSyntax)
            {
                totalSymChecks++;
                var sInfo = targetModel.GetSymbolInfo(node);
                if (sInfo.Symbol is not null || sInfo.CandidateSymbols.Length > 0)
                {
                    resolvedSymChecks++;
                }
            }
        }
        double symResolutionRate = totalSymChecks > 0 ? Math.Round((double)resolvedSymChecks / totalSymChecks, 6) : 1.0;

        // Collect all locally disposed variable names in targetNode + callee disposal tracking
        var localDisposedVars = new HashSet<string>(StringComparer.Ordinal);
        foreach (var inv in targetNode.DescendantNodes().OfType<InvocationExpressionSyntax>())
        {
            if (inv.Expression is MemberAccessExpressionSyntax ma &&
                DisposableMethodNames.Contains(ma.Name.Identifier.ValueText))
            {
                localDisposedVars.Add(ma.Expression.ToString().Trim());
            }
            else if (inv.Expression is MemberBindingExpressionSyntax mb &&
                     DisposableMethodNames.Contains(mb.Name.Identifier.ValueText) &&
                     inv.Parent is ConditionalAccessExpressionSyntax cond)
            {
                localDisposedVars.Add(cond.Expression.ToString().Trim());
            }
        }

        // Callees & ownership transfer
        int internalCallees = 0, externalCallees = 0, unresolvedCallees = 0;
        int calleeReturnsDisposable = 0, calleeReturnsNullable = 0, calleeThrows = 0, calleeDisposesArg = 0;
        var argDisposedVars = new HashSet<string>(StringComparer.Ordinal);

        foreach (var inv in targetNode.DescendantNodes().OfType<InvocationExpressionSyntax>())
        {
            var symInfo = targetModel.GetSymbolInfo(inv);
            var mSym = (symInfo.Symbol ?? symInfo.CandidateSymbols.FirstOrDefault()) as IMethodSymbol;
            if (mSym is null)
            {
                unresolvedCallees++;
                continue;
            }

            if (mSym.DeclaringSyntaxReferences.Length > 0)
            {
                internalCallees++;
                if (ImplementsDisposable(mSym.ReturnType)) calleeReturnsDisposable++;
                if (mSym.ReturnNullableAnnotation == NullableAnnotation.Annotated) calleeReturnsNullable++;

                foreach (var synRef in mSym.DeclaringSyntaxReferences)
                {
                    if (synRef.GetSyntax() is BaseMethodDeclarationSyntax calleeDecl)
                    {
                        if (calleeDecl.DescendantNodes().Any(n => n is ThrowStatementSyntax or ThrowExpressionSyntax))
                        {
                            calleeThrows++;
                        }
                        if (calleeDecl.DescendantNodes().OfType<ReturnStatementSyntax>()
                            .Any(rs => rs.Expression is LiteralExpressionSyntax lit && lit.IsKind(SyntaxKind.NullLiteralExpression)))
                        {
                            calleeReturnsNullable++;
                        }
                        var args = inv.ArgumentList.Arguments;
                        for (int idx = 0; idx < args.Count; idx++)
                        {
                            if (CalleeDisposesParameter(calleeDecl, idx))
                            {
                                calleeDisposesArg++;
                                var argName = args[idx].Expression.ToString().Trim();
                                if (!string.IsNullOrEmpty(argName))
                                {
                                    argDisposedVars.Add(argName);
                                }
                            }
                        }
                    }
                }
            }
            else
            {
                externalCallees++;
                if (ImplementsDisposable(mSym.ReturnType)) calleeReturnsDisposable++;
                if (mSym.ReturnNullableAnnotation == NullableAnnotation.Annotated) calleeReturnsNullable++;
            }
        }

        // Callers in scope (only unambiguous IMethodSymbol targets)
        int callersInScope = 0, callerPassesNull = 0;
        if (targetNode is BaseMethodDeclarationSyntax targetMethodSyntax)
        {
            var targetMethodSym = targetModel.GetDeclaredSymbol(targetMethodSyntax);
            if (targetMethodSym is not null)
            {
                foreach (var tree in compilation.SyntaxTrees)
                {
                    var sm = modelsByTree.GetValueOrDefault(tree) ?? compilation.GetSemanticModel(tree);
                    foreach (var inv in tree.GetRoot().DescendantNodes().OfType<InvocationExpressionSyntax>())
                    {
                        if (tree == targetTree && targetMethodSyntax.Span.Contains(inv.Span)) continue;
                        var cSym = (sm.GetSymbolInfo(inv).Symbol ?? sm.GetSymbolInfo(inv).CandidateSymbols.FirstOrDefault()) as IMethodSymbol;
                        if (cSym is not null && SymbolEqualityComparer.Default.Equals(cSym.OriginalDefinition, targetMethodSym.OriginalDefinition))
                        {
                            callersInScope++;
                            foreach (var arg in inv.ArgumentList.Arguments)
                            {
                                if (arg.Expression.IsKind(SyntaxKind.NullLiteralExpression) ||
                                    arg.Expression.IsKind(SyntaxKind.DefaultLiteralExpression))
                                {
                                    callerPassesNull++;
                                    break;
                                }
                                var tInfo = sm.GetTypeInfo(arg.Expression);
                                if (tInfo.Nullability.FlowState == NullableFlowState.MaybeNull)
                                {
                                    callerPassesNull++;
                                    break;
                                }
                            }
                        }
                    }
                }
            }
        }

        // Enclosing class fields, IDisposable contract & field reads/writes/null derefs
        var enclosingTypeSyntax = targetNode as TypeDeclarationSyntax
                                  ?? targetNode.FirstAncestorOrSelf<TypeDeclarationSyntax>();
        INamedTypeSymbol? enclosingTypeSym = enclosingTypeSyntax is not null
            ? targetModel.GetDeclaredSymbol(enclosingTypeSyntax)
            : null;

        bool enclosingImplementsDisposable = ImplementsDisposable(enclosingTypeSym);
        var classFields = enclosingTypeSym is not null
            ? enclosingTypeSym.GetMembers().OfType<IFieldSymbol>().Where(f => !f.IsImplicitlyDeclared).ToList()
            : new List<IFieldSymbol>();
        var allMembers = new List<IFieldSymbol>(classFields);
        var baseType = enclosingTypeSym?.BaseType;
        while (baseType is not null && baseType.SpecialType != SpecialType.System_Object)
        {
            allMembers.AddRange(baseType.GetMembers().OfType<IFieldSymbol>().Where(f => !f.IsImplicitlyDeclared && f.DeclaredAccessibility != Accessibility.Private));
            baseType = baseType.BaseType;
        }

        var fieldMap = new Dictionary<string, IFieldSymbol>(StringComparer.Ordinal);
        foreach (var f in allMembers)
        {
            fieldMap.TryAdd(f.Name, f);
        }

        // Fields disposed in enclosing type Dispose()
        var fieldsDisposedInClassDispose = new HashSet<string>(StringComparer.Ordinal);
        if (enclosingTypeSyntax is not null)
        {
            foreach (var mDecl in enclosingTypeSyntax.DescendantNodes().OfType<MethodDeclarationSyntax>())
            {
                if (DisposableMethodNames.Contains(mDecl.Identifier.ValueText))
                {
                    foreach (var inv in mDecl.DescendantNodes().OfType<InvocationExpressionSyntax>())
                    {
                        if (inv.Expression is MemberAccessExpressionSyntax ma &&
                            DisposableMethodNames.Contains(ma.Name.Identifier.ValueText))
                        {
                            var exprName = ma.Expression.ToString().Replace("this.", "", StringComparison.Ordinal).Replace("?", "").Trim();
                            fieldsDisposedInClassDispose.Add(exprName);
                        }
                        else if (inv.Expression is MemberBindingExpressionSyntax mb &&
                                 DisposableMethodNames.Contains(mb.Name.Identifier.ValueText) &&
                                 inv.Parent is ConditionalAccessExpressionSyntax cond)
                        {
                            var exprName = cond.Expression.ToString().Replace("this.", "", StringComparison.Ordinal).Replace("?", "").Trim();
                            fieldsDisposedInClassDispose.Add(exprName);
                        }
                    }
                }
            }
        }

        var readFields = new HashSet<string>(StringComparer.Ordinal);
        var writtenFields = new HashSet<string>(StringComparer.Ordinal);
        int disposableInUndisposedField = 0;
        int nullableFieldUnguardedDeref = 0;
        var targetBaseText = targetNode.ToFullString();
        int targetBaseStart = targetNode.FullSpan.Start;

        foreach (var idNode in targetNode.DescendantNodes().OfType<IdentifierNameSyntax>())
        {
            var sym = targetModel.GetSymbolInfo(idNode).Symbol;
            if (sym is IFieldSymbol fSym || (fieldMap.TryGetValue(idNode.Identifier.ValueText, out fSym!) && sym is null))
            {
                var fname = fSym.Name;
                if (idNode.Parent is AssignmentExpressionSyntax assign &&
                    (assign.Left == idNode || (assign.Left is MemberAccessExpressionSyntax lma && lma.Name == idNode)))
                {
                    writtenFields.Add(fname);
                    var rType = targetModel.GetTypeInfo(assign.Right).Type ?? fSym.Type;
                    if (ImplementsDisposable(rType) &&
                        (!enclosingImplementsDisposable || !fieldsDisposedInClassDispose.Contains(fname)))
                    {
                        disposableInUndisposedField++;
                    }
                }
                else
                {
                    readFields.Add(fname);
                    bool isNullableField = fSym.NullableAnnotation == NullableAnnotation.Annotated;
                    if (!isNullableField)
                    {
                        foreach (var declRef in fSym.DeclaringSyntaxReferences)
                        {
                            if (declRef.GetSyntax()?.Parent?.Parent is FieldDeclarationSyntax fd &&
                                fd.Declaration.Type is NullableTypeSyntax)
                            {
                                isNullableField = true;
                                break;
                            }
                        }
                    }
                    if (isNullableField &&
                        idNode.Parent is MemberAccessExpressionSyntax ma &&
                        ma.Expression.ToString().TrimEnd().EndsWith(fname, StringComparison.Ordinal))
                    {
                        int relOffset = Math.Max(0, idNode.SpanStart - targetBaseStart);
                        var beforeSlice = relOffset <= targetBaseText.Length
                            ? targetBaseText.Substring(0, relOffset)
                            : targetBaseText;
                        if (!HasNullGuardBefore(fname, relOffset, beforeSlice))
                        {
                            nullableFieldUnguardedDeref++;
                        }
                    }
                }
            }
        }

        // Context-aware IDisposable unmanaged check (accounts for callee disposal & class Dispose ownership)
        var allManagedVars = new HashSet<string>(localDisposedVars, StringComparer.Ordinal);
        allManagedVars.UnionWith(argDisposedVars);
        allManagedVars.UnionWith(fieldsDisposedInClassDispose);

        int ctxDispCreations = 0, ctxDispManaged = 0;
        foreach (var node in targetNode.DescendantNodes())
        {
            if (node is BaseObjectCreationExpressionSyntax objCreate)
            {
                var tInfo = targetModel.GetTypeInfo(objCreate);
                if (ImplementsDisposable(tInfo.Type ?? tInfo.ConvertedType))
                {
                    ctxDispCreations++;
                    var assignedVar = TryGetAssignedVarName(objCreate);
                    if (IsManagedByScope(objCreate, allManagedVars) ||
                        (assignedVar is not null && allManagedVars.Contains(assignedVar)))
                    {
                        ctxDispManaged++;
                    }
                }
            }
            else if (node is InvocationExpressionSyntax inv)
            {
                var sym = (targetModel.GetSymbolInfo(inv).Symbol ?? targetModel.GetSymbolInfo(inv).CandidateSymbols.FirstOrDefault()) as IMethodSymbol;
                if (sym is not null && sym.ReturnType is not null && ImplementsDisposable(sym.ReturnType))
                {
                    ctxDispCreations++;
                    var assignedVar = TryGetAssignedVarName(inv);
                    if (IsManagedByScope(inv, allManagedVars) ||
                        (assignedVar is not null && allManagedVars.Contains(assignedVar)))
                    {
                        ctxDispManaged++;
                    }
                }
            }
        }
        int ctxDispUnmanaged = Math.Max(0, ctxDispCreations - ctxDispManaged);

        features["ctx_has_enclosing_file"] = hasEnclosingFile || hasProjectPath ? 1.0 : 0.0;
        features["ctx_has_project_context"] = hasProjectPath ? 1.0 : 0.0;
        features["ctx_target_located"] = 1.0;
        features["ctx_project_files_count"] = projectFilesCount;
        features["ctx_resolved_refs_count"] = resolvedRefsCount;
        features["ctx_unresolved_package_refs_count"] = unresolvedPackages.Count;
        features["ctx_symbol_resolution_rate"] = symResolutionRate;
        features["ctx_unresolved_symbol_errors"] = unresolvedSymbolErrors;

        features["ctx_internal_callees_count"] = internalCallees;
        features["ctx_external_callees_count"] = externalCallees;
        features["ctx_unresolved_callees_count"] = unresolvedCallees;
        features["ctx_callers_in_scope_count"] = callersInScope;
        features["ctx_callee_returns_disposable_count"] = calleeReturnsDisposable;
        features["ctx_callee_returns_nullable_count"] = calleeReturnsNullable;
        features["ctx_callee_throws_count"] = calleeThrows;
        features["ctx_callee_disposes_arg_count"] = calleeDisposesArg;
        features["ctx_caller_passes_null_count"] = callerPassesNull;
        features["ctx_enclosing_class_implements_disposable"] = enclosingImplementsDisposable ? 1.0 : 0.0;
        features["ctx_enclosing_class_field_count"] = classFields.Count;
        features["ctx_target_field_reads"] = readFields.Count;
        features["ctx_target_field_writes"] = writtenFields.Count;
        features["ctx_disposable_in_undisposed_field"] = disposableInUndisposedField;
        features["ctx_nullable_field_unguarded_deref"] = nullableFieldUnguardedDeref;
        features["ctx_context_idisposable_unmanaged"] = ctxDispUnmanaged;
        features["ctx_target_null_diags"] = targetNullDiags;

        var report = new Dictionary<string, object?>
        {
            ["context_scope"] = hasProjectPath ? "project" : "enclosing_file",
            ["target_located"] = true,
            ["target_file"] = targetTree.FilePath,
            ["project_files_loaded"] = projectFilesCount,
            ["resolved_refs_count"] = resolvedRefsCount,
            ["unresolved_packages"] = unresolvedPackages,
            ["symbol_resolution_rate"] = symResolutionRate,
        };
        return (features, report);
    }

    private static int RunProjectCli(string[] args, List<MetadataReference> baseRefs)
    {
        string? projectPath = null, targetFile = null, targetMethod = null;
        for (int i = 0; i < args.Length; i++)
        {
            if (args[i] == "--project" && i + 1 < args.Length) projectPath = args[++i];
            else if (args[i] == "--target-file" && i + 1 < args.Length) targetFile = args[++i];
            else if (args[i] == "--target-method" && i + 1 < args.Length) targetMethod = args[++i];
        }
        if (string.IsNullOrWhiteSpace(projectPath))
        {
            Console.Error.WriteLine("Missing required --project <path> argument.");
            return 1;
        }

        var wsCache = new Dictionary<string, CachedWorkspace>(StringComparer.OrdinalIgnoreCase);
        var ws = LoadProjectWorkspace(projectPath, baseRefs, wsCache);

        string? matchedSnippet = null;
        string? resolvedTargetFile = targetFile;
        if (!string.IsNullOrWhiteSpace(targetMethod))
        {
            foreach (var kv in ws.TreesByPath)
            {
                if (!string.IsNullOrWhiteSpace(targetFile) &&
                    !kv.Key.Replace('\\', '/').EndsWith(targetFile.Replace('\\', '/'), StringComparison.OrdinalIgnoreCase))
                {
                    continue;
                }
                foreach (var m in kv.Value.GetRoot().DescendantNodes().OfType<BaseMethodDeclarationSyntax>())
                {
                    var name = (m as MethodDeclarationSyntax)?.Identifier.ValueText ?? "";
                    if (string.Equals(name, targetMethod, StringComparison.OrdinalIgnoreCase))
                    {
                        matchedSnippet = m.ToFullString();
                        resolvedTargetFile = kv.Key;
                        break;
                    }
                }
                if (matchedSnippet is not null) break;
            }
        }
        else if (!string.IsNullOrWhiteSpace(targetFile))
        {
            var hit = ws.TreesByPath.FirstOrDefault(kv =>
                kv.Key.Replace('\\', '/').EndsWith(targetFile.Replace('\\', '/'), StringComparison.OrdinalIgnoreCase));
            if (hit.Value is not null)
            {
                resolvedTargetFile = hit.Key;
            }
        }

        var item = new InputItem(
            id: "project_cli",
            code: matchedSnippet ?? "",
            mode: "context",
            target_file_path: resolvedTargetFile,
            project_path: projectPath
        );
        var (feats, report) = AnalyzeWithContext(item, baseRefs, wsCache);
        var methodsSummary = ws.Compilation.SyntaxTrees
            .SelectMany(t => t.GetRoot().DescendantNodes().OfType<MethodDeclarationSyntax>()
                .Select(m => new { file = Path.GetFileName(t.FilePath), method = m.Identifier.ValueText }))
            .ToList();

        var output = new Dictionary<string, object?>
        {
            ["project_path"] = ws.ProjectPath,
            ["project_files_loaded"] = ws.ProjectFilesCount,
            ["resolved_refs_count"] = ws.ResolvedRefsCount,
            ["unresolved_packages"] = ws.UnresolvedPackages,
            ["target_file"] = resolvedTargetFile,
            ["target_method"] = targetMethod,
            ["context_report"] = report,
            ["methods_discovered"] = methodsSummary,
            ["features"] = feats,
        };
        Console.WriteLine(JsonSerializer.Serialize(output, new JsonSerializerOptions { WriteIndented = true }));
        return 0;
    }

    private static string GetTypeHierarchyKey(SyntaxNode node)
    {
        var parts = new Stack<string>();
        SyntaxNode? cur = node;
        while (cur is not null)
        {
            if (cur is BaseNamespaceDeclarationSyntax ns)
            {
                parts.Push(ns.Name.ToString().Trim());
            }
            else if (cur is TypeDeclarationSyntax td)
            {
                int arity = td.TypeParameterList?.Parameters.Count ?? 0;
                parts.Push(arity > 0 ? $"{td.Identifier.ValueText}<{arity}>" : td.Identifier.ValueText);
            }
            cur = cur.Parent;
        }
        return string.Join(".", parts);
    }

    private static string? TryBuildEntityKey(SyntaxNode node)
    {
        if (node is ClassDeclarationSyntax or StructDeclarationSyntax or RecordDeclarationSyntax)
        {
            return "C:" + GetTypeHierarchyKey(node);
        }
        if (node is MethodDeclarationSyntax md)
        {
            var owner = md.Parent is not null ? GetTypeHierarchyKey(md.Parent) : "";
            int arity = md.TypeParameterList?.Parameters.Count ?? 0;
            var pTypes = string.Join(",", md.ParameterList.Parameters.Select(p =>
                NormalizeWs(p.Type?.ToString() ?? "")));
            var mName = arity > 0 ? $"{md.Identifier.ValueText}<{arity}>" : md.Identifier.ValueText;
            var prefix = string.IsNullOrEmpty(owner) ? "" : owner + ".";
            return $"M:{prefix}{mName}({pTypes})";
        }
        if (node is ConstructorDeclarationSyntax cd)
        {
            var owner = cd.Parent is not null ? GetTypeHierarchyKey(cd.Parent) : "";
            var pTypes = string.Join(",", cd.ParameterList.Parameters.Select(p =>
                NormalizeWs(p.Type?.ToString() ?? "")));
            var prefix = string.IsNullOrEmpty(owner) ? "" : owner + ".";
            return $"M:{prefix}.ctor({pTypes})";
        }
        return null;
    }

    private static Dictionary<string, (SyntaxNode Node, string SampleType, int DuplicateCount)> CollectUniqueEntities(SyntaxTree tree)
    {
        var root = tree.GetRoot();
        var map = new Dictionary<string, (SyntaxNode Node, string SampleType, int DuplicateCount)>(StringComparer.Ordinal);
        foreach (var node in root.DescendantNodes())
        {
            string? stype = null;
            if (node is MethodDeclarationSyntax or ConstructorDeclarationSyntax)
            {
                stype = "Method";
            }
            else if (node is ClassDeclarationSyntax or StructDeclarationSyntax or RecordDeclarationSyntax)
            {
                stype = "Class";
            }
            if (stype is null) continue;

            var key = TryBuildEntityKey(node);
            if (string.IsNullOrWhiteSpace(key)) continue;

            if (map.TryGetValue(key, out var existing))
            {
                map[key] = (existing.Node, existing.SampleType, existing.DuplicateCount + 1);
            }
            else
            {
                map[key] = (node, stype, 1);
            }
        }
        return map;
    }

    private static bool IsTriviaOrCommentOnlyChange(SyntaxNode beforeNode, SyntaxNode afterNode)
    {
        var bTokens = beforeNode.DescendantTokens().ToList();
        var aTokens = afterNode.DescendantTokens().ToList();
        if (bTokens.Count != aTokens.Count) return false;
        for (int i = 0; i < bTokens.Count; i++)
        {
            if (bTokens[i].RawKind != aTokens[i].RawKind ||
                !string.Equals(bTokens[i].Text, aTokens[i].Text, StringComparison.Ordinal))
            {
                return false;
            }
        }
        return true;
    }

    private static bool IsPureIdentifierRename(SyntaxNode beforeNode, SyntaxNode afterNode)
    {
        var bTokens = beforeNode.DescendantTokens().ToList();
        var aTokens = afterNode.DescendantTokens().ToList();
        if (bTokens.Count != aTokens.Count) return false;

        var forward = new Dictionary<string, string>(StringComparer.Ordinal);
        var reverse = new Dictionary<string, string>(StringComparer.Ordinal);
        for (int i = 0; i < bTokens.Count; i++)
        {
            if (bTokens[i].RawKind != aTokens[i].RawKind) return false;
            if (bTokens[i].IsKind(SyntaxKind.IdentifierToken))
            {
                var bt = bTokens[i].ValueText;
                var at = aTokens[i].ValueText;
                if (forward.TryGetValue(bt, out var mappedA))
                {
                    if (!string.Equals(mappedA, at, StringComparison.Ordinal)) return false;
                }
                else
                {
                    forward[bt] = at;
                }
                if (reverse.TryGetValue(at, out var mappedB))
                {
                    if (!string.Equals(mappedB, bt, StringComparison.Ordinal)) return false;
                }
                else
                {
                    reverse[at] = bt;
                }
            }
            else if (!string.Equals(bTokens[i].Text, aTokens[i].Text, StringComparison.Ordinal))
            {
                return false;
            }
        }
        return true;
    }

    private static int EstimateTokenDiffCount(SyntaxNode beforeNode, SyntaxNode afterNode)
    {
        var bList = beforeNode.DescendantTokens().Select(t => t.Text).ToList();
        var aList = afterNode.DescendantTokens().Select(t => t.Text).ToList();
        int prefix = 0;
        int minLen = Math.Min(bList.Count, aList.Count);
        while (prefix < minLen && string.Equals(bList[prefix], aList[prefix], StringComparison.Ordinal))
        {
            prefix++;
        }
        int suffix = 0;
        while (suffix < (minLen - prefix) &&
               string.Equals(bList[bList.Count - 1 - suffix], aList[aList.Count - 1 - suffix], StringComparison.Ordinal))
        {
            suffix++;
        }
        return (bList.Count - prefix - suffix) + (aList.Count - prefix - suffix);
    }

    private static (List<Dictionary<string, object?>> pairs, List<Dictionary<string, string>> rejected) ExtractAlignedPairs(
        string beforeFileCode,
        string afterFileCode,
        List<MetadataReference> baseRefs
    )
    {
        var pairs = new List<Dictionary<string, object?>>();
        var rejected = new List<Dictionary<string, string>>();
        var parseOpts = CSharpParseOptions.Default.WithLanguageVersion(LanguageVersion.Latest);
        var beforeTree = CSharpSyntaxTree.ParseText(beforeFileCode ?? "", parseOpts);
        var afterTree = CSharpSyntaxTree.ParseText(afterFileCode ?? "", parseOpts);

        var compOpts = new CSharpCompilationOptions(
            OutputKind.DynamicallyLinkedLibrary,
            nullableContextOptions: NullableContextOptions.Enable
        );
        var beforeComp = CSharpCompilation.Create("BeforePairAsm", new[] { beforeTree }, baseRefs, compOpts);
        var afterComp = CSharpCompilation.Create("AfterPairAsm", new[] { afterTree }, baseRefs, compOpts);
        var beforeModel = beforeComp.GetSemanticModel(beforeTree);
        var afterModel = afterComp.GetSemanticModel(afterTree);

        var beforeMap = CollectUniqueEntities(beforeTree);
        var afterMap = CollectUniqueEntities(afterTree);

        foreach (var kv in beforeMap)
        {
            var key = kv.Key;
            var (bNode, stype, bCount) = kv.Value;
            if (!afterMap.TryGetValue(key, out var aTuple))
            {
                continue;
            }
            var (aNode, _, aCount) = aTuple;
            if (bCount != 1 || aCount != 1)
            {
                rejected.Add(new Dictionary<string, string> { ["entity_name"] = key, ["reason"] = "ambiguous_duplicate_symbol" });
                continue;
            }

            if (IsTriviaOrCommentOnlyChange(bNode, aNode))
            {
                continue;
            }
            if (IsPureIdentifierRename(bNode, aNode))
            {
                rejected.Add(new Dictionary<string, string> { ["entity_name"] = key, ["reason"] = "pure_identifier_rename" });
                continue;
            }

            var bFeats = ComputeBaseFeaturesForNode(beforeTree, bNode, beforeModel);
            var aFeats = ComputeBaseFeaturesForNode(afterTree, aNode, afterModel);
            double bNull = bFeats.GetValueOrDefault("roslyn_diag_null_total") ?? 0.0;
            double aNull = aFeats.GetValueOrDefault("roslyn_diag_null_total") ?? 0.0;
            double bDisp = bFeats.GetValueOrDefault("roslyn_idisposable_unmanaged") ?? 0.0;
            double aDisp = aFeats.GetValueOrDefault("roslyn_idisposable_unmanaged") ?? 0.0;
            double bUninit = bFeats.GetValueOrDefault("roslyn_diag_cs0165") ?? 0.0;
            double aUninit = aFeats.GetValueOrDefault("roslyn_diag_cs0165") ?? 0.0;

            pairs.Add(new Dictionary<string, object?>
            {
                ["entity_name"] = key,
                ["sample_type"] = stype,
                ["before_code"] = bNode.ToString(),
                ["after_code"] = aNode.ToString(),
                ["token_diff_count"] = EstimateTokenDiffCount(bNode, aNode),
                ["roslyn_null_diag_delta"] = bNull - aNull,
                ["roslyn_disposable_delta"] = bDisp - aDisp,
                ["roslyn_unassigned_delta"] = bUninit - aUninit,
                ["before_syntax_errors"] = bFeats.GetValueOrDefault("roslyn_syntax_errors") ?? 0.0,
                ["after_syntax_errors"] = aFeats.GetValueOrDefault("roslyn_syntax_errors") ?? 0.0,
            });
        }

        return (pairs, rejected);
    }

    public static int Main(string[] args)
    {
        var baseRefs = BuildFrameworkReferences();
        if (args.Length > 0 && args.Contains("--project"))
        {
            return RunProjectCli(args, baseRefs);
        }

        var wsCache = new Dictionary<string, CachedWorkspace>(StringComparer.OrdinalIgnoreCase);
        string? line;
        while ((line = Console.ReadLine()) is not null)
        {
            if (string.IsNullOrWhiteSpace(line)) continue;
            string id = "";
            try
            {
                var item = JsonSerializer.Deserialize<InputItem>(line);
                id = item?.id ?? "";
                if (string.Equals(item?.mode, "extract_pairs", StringComparison.OrdinalIgnoreCase))
                {
                    var (pairs, rejected) = ExtractAlignedPairs(
                        item?.before_code ?? "",
                        item?.after_code ?? "",
                        baseRefs
                    );
                    var pairPayload = new Dictionary<string, object?>
                    {
                        ["id"] = id,
                        ["pairs"] = pairs,
                        ["rejected"] = rejected,
                    };
                    Console.WriteLine(JsonSerializer.Serialize(pairPayload));
                    continue;
                }

                Dictionary<string, double?> feats;
                Dictionary<string, object?>? report = null;
                if (string.Equals(item?.mode, "context", StringComparison.OrdinalIgnoreCase))
                {
                    (feats, report) = AnalyzeWithContext(item!, baseRefs, wsCache);
                }
                else
                {
                    feats = AnalyzeSnippetOnly(item?.code ?? "", baseRefs);
                }
                var payload = new Dictionary<string, object?> { ["id"] = id, ["features"] = feats };
                if (report is not null)
                {
                    payload["context_report"] = report;
                }
                Console.WriteLine(JsonSerializer.Serialize(payload));
            }
            catch
            {
                var errPayload = new Dictionary<string, object?>
                {
                    ["id"] = id,
                    ["features"] = new Dictionary<string, double?>(),
                };
                Console.WriteLine(JsonSerializer.Serialize(errPayload));
            }
        }
        return 0;
    }
}
