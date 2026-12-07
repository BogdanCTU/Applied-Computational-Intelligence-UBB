using System.Collections.Immutable;
using System.Reflection;
using System.Runtime.Loader;
using Microsoft.Build.Locator;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.Diagnostics;

namespace RoslynPreprocessor.Extractors;

public sealed class AnalyzerDiagnosticBatch
{
    public bool NetAnalyzersAvailable { get; init; }
    public List<Diagnostic> CompilerDiagnostics { get; init; } = new();
    public List<Diagnostic> AnalyzerDiagnostics { get; init; } = new();
    public string? LoadError { get; init; }
}

public static class NetAnalyzerRunner
{
    private static readonly HashSet<string> CuratedNetAnalyzerIds = new(StringComparer.Ordinal)
    {
        "CA2000", // Dispose objects before losing scope
        "CA2213", // Disposable fields should be disposed
        "CA2215", // Dispose methods should call base
        "CA2200", // Rethrow to preserve stack details
        "CA2219", // Do not raise exceptions in finally clauses
        "CA2002", // Do not lock on objects with weak identity
        "CA2012", // Use ValueTasks correctly
        "CA2008", // Do not create tasks without passing a TaskScheduler
        "CA2245", // Do not assign a property to itself
        "CA2022", // Avoid inexact read with Stream.Read
    };

    public static readonly HashSet<string> RelevantCompilerWarningIds = new(StringComparer.Ordinal)
    {
        "CS8602", // Dereference of a possibly null reference
        "CS8604", // Possible null reference argument
        "CS8629", // Nullable value type may be null
        "CS4014", // Because this call is not awaited, execution continues before completion
        "CS1998", // Async method lacks await operators
        "CS0162", // Unreachable code detected
        "CS0165", // Use of unassigned local variable
        "CS1717", // Assignment made to same variable
        "CS1718", // Comparison made to same variable
    };

    private static readonly Lazy<(ImmutableArray<DiagnosticAnalyzer> Analyzers, string? Error)> CachedAnalyzers =
        new(LoadCuratedAnalyzers);

    public static bool IsAvailable => CachedAnalyzers.Value.Analyzers.Length > 0;

    private static (ImmutableArray<DiagnosticAnalyzer> Analyzers, string? Error) LoadCuratedAnalyzers()
    {
        try
        {
            string? analyzerDir = DiscoverNetAnalyzersDirectory();
            if (string.IsNullOrWhiteSpace(analyzerDir) || !Directory.Exists(analyzerDir))
            {
                return (ImmutableArray<DiagnosticAnalyzer>.Empty, "Microsoft.NET.Sdk/analyzers directory not found.");
            }

            string netDll = Path.Combine(analyzerDir, "Microsoft.CodeAnalysis.NetAnalyzers.dll");
            string csNetDll = Path.Combine(analyzerDir, "Microsoft.CodeAnalysis.CSharp.NetAnalyzers.dll");
            if (!File.Exists(netDll))
            {
                return (ImmutableArray<DiagnosticAnalyzer>.Empty, $"Missing analyzer DLL: {netDll}");
            }

            var loadedAssemblies = new List<Assembly>();
            var alc = AssemblyLoadContext.Default;
            loadedAssemblies.Add(alc.LoadFromAssemblyPath(netDll));
            if (File.Exists(csNetDll))
            {
                loadedAssemblies.Add(alc.LoadFromAssemblyPath(csNetDll));
            }

            var builder = ImmutableArray.CreateBuilder<DiagnosticAnalyzer>();
            foreach (var asm in loadedAssemblies)
            {
                Type[] types;
                try
                {
                    types = asm.GetTypes();
                }
                catch (ReflectionTypeLoadException rtle)
                {
                    types = rtle.Types.Where(t => t != null).Cast<Type>().ToArray();
                }

                foreach (var t in types)
                {
                    if (t.IsAbstract || !typeof(DiagnosticAnalyzer).IsAssignableFrom(t))
                        continue;
                    if (t.GetConstructor(Type.EmptyTypes) == null)
                        continue;
                    var attr = t.GetCustomAttribute<DiagnosticAnalyzerAttribute>();
                    if (attr == null || !attr.Languages.Contains(LanguageNames.CSharp, StringComparer.Ordinal))
                        continue;

                    try
                    {
                        if (Activator.CreateInstance(t) is DiagnosticAnalyzer instance)
                        {
                            bool matchesCurated = instance.SupportedDiagnostics.Any(d => CuratedNetAnalyzerIds.Contains(d.Id));
                            if (matchesCurated)
                            {
                                builder.Add(instance);
                            }
                        }
                    }
                    catch
                    {
                        // Skip individual analyzers that cannot be instantiated in isolation
                    }
                }
            }

            var result = builder.ToImmutable();
            return result.Length > 0
                ? (result, null)
                : (result, "No curated NetAnalyzers instantiated.");
        }
        catch (Exception ex)
        {
            return (ImmutableArray<DiagnosticAnalyzer>.Empty, ex.Message);
        }
    }

    private static string? DiscoverNetAnalyzersDirectory()
    {
        try
        {
            foreach (var inst in MSBuildLocator.QueryVisualStudioInstances().OrderByDescending(i => i.Version))
            {
                var cand = Path.Combine(inst.MSBuildPath, "Sdks", "Microsoft.NET.Sdk", "analyzers");
                if (Directory.Exists(cand))
                    return cand;
            }
        }
        catch
        {
            // Ignore locator query failure
        }

        try
        {
            var tpa = AppContext.GetData("TRUSTED_PLATFORM_ASSEMBLIES") as string;
            if (!string.IsNullOrWhiteSpace(tpa))
            {
                var systemRuntime = tpa.Split(Path.PathSeparator)
                    .FirstOrDefault(p => p.EndsWith("System.Runtime.dll", StringComparison.OrdinalIgnoreCase));
                if (!string.IsNullOrWhiteSpace(systemRuntime))
                {
                    // Walk up from .../shared/Microsoft.NETCore.App/<ver>/System.Runtime.dll to .../sdk/
                    var dir = Directory.GetParent(systemRuntime)?.Parent?.Parent?.Parent;
                    if (dir != null)
                    {
                        var sdkRoot = Path.Combine(dir.FullName, "sdk");
                        if (Directory.Exists(sdkRoot))
                        {
                            foreach (var sdkVer in Directory.GetDirectories(sdkRoot).OrderByDescending(d => d, StringComparer.Ordinal))
                            {
                                var cand = Path.Combine(sdkVer, "Sdks", "Microsoft.NET.Sdk", "analyzers");
                                if (Directory.Exists(cand))
                                    return cand;
                            }
                        }
                    }
                }
            }
        }
        catch
        {
            // Ignore
        }
        return null;
    }

    public static AnalyzerDiagnosticBatch CollectDiagnostics(
        Compilation compilation,
        bool enableNetAnalyzers = true,
        CancellationToken cancellationToken = default)
    {
        List<Diagnostic> compilerDiags;
        try
        {
            compilerDiags = compilation.GetDiagnostics(cancellationToken)
                .Where(d => RelevantCompilerWarningIds.Contains(d.Id))
                .ToList();
        }
        catch
        {
            compilerDiags = new List<Diagnostic>();
        }

        if (!enableNetAnalyzers)
        {
            return new AnalyzerDiagnosticBatch
            {
                NetAnalyzersAvailable = IsAvailable,
                CompilerDiagnostics = compilerDiags,
                AnalyzerDiagnostics = new List<Diagnostic>(),
            };
        }

        var (analyzers, err) = CachedAnalyzers.Value;
        if (analyzers.IsEmpty)
        {
            return new AnalyzerDiagnosticBatch
            {
                NetAnalyzersAvailable = false,
                CompilerDiagnostics = compilerDiags,
                AnalyzerDiagnostics = new List<Diagnostic>(),
                LoadError = err,
            };
        }

        try
        {
            var compWithAnalyzers = compilation.WithAnalyzers(analyzers, new CompilationWithAnalyzersOptions(
                options: new AnalyzerOptions(ImmutableArray<AdditionalText>.Empty),
                onAnalyzerException: null,
                concurrentAnalysis: true,
                logAnalyzerExecutionTime: false));

            var analyzerDiags = compWithAnalyzers.GetAnalyzerDiagnosticsAsync(cancellationToken)
                .GetAwaiter()
                .GetResult()
                .Where(d => CuratedNetAnalyzerIds.Contains(d.Id))
                .ToList();

            return new AnalyzerDiagnosticBatch
            {
                NetAnalyzersAvailable = true,
                CompilerDiagnostics = compilerDiags,
                AnalyzerDiagnostics = analyzerDiags,
                LoadError = null,
            };
        }
        catch (Exception ex)
        {
            return new AnalyzerDiagnosticBatch
            {
                NetAnalyzersAvailable = false,
                CompilerDiagnostics = compilerDiags,
                AnalyzerDiagnostics = new List<Diagnostic>(),
                LoadError = ex.Message,
            };
        }
    }
}
