using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using Microsoft.CodeAnalysis.FlowAnalysis;
using RoslynPreprocessor.Models;

namespace RoslynPreprocessor.Extractors;

public static class SemanticExtractor
{
    private static readonly HashSet<string> HarmlessInMemoryTypes = new(StringComparer.Ordinal)
    {
        "MemoryStream", "StringReader", "StringWriter"
    };

    private static readonly HashSet<string> OwnershipTakingWrappers = new(StringComparer.Ordinal)
    {
        "StreamReader", "StreamWriter", "BinaryReader", "BinaryWriter",
        "BufferedStream", "GZipStream", "DeflateStream", "BrotliStream", "CryptoStream",
        "ZipArchive", "StreamContent", "Stream"
    };

    public static (Dictionary<string, double> Metrics, List<DeterministicFindingRecord> Findings) Extract(
        SyntaxNode memberNode,
        SemanticModel? semanticModel,
        AnalyzerDiagnosticBatch? diagBatch,
        string filePath,
        int lineOffset,
        AnalysisContextInfo contextInfo,
        ClassAnalysisRecord? enclosingClass = null)
    {
        var findings = new List<DeterministicFindingRecord>();
        var bodyOrExpr = memberNode switch
        {
            BaseMethodDeclarationSyntax bmd => (SyntaxNode?)bmd.Body ?? bmd.ExpressionBody,
            AccessorDeclarationSyntax acc => (SyntaxNode?)acc.Body ?? acc.ExpressionBody,
            _ => memberNode
        };

        int LineOf(SyntaxNode n) =>
            Math.Max(1, n.GetLocation().GetLineSpan().StartLinePosition.Line + 1 - lineOffset);

        double levelCode = contextInfo.SemanticLevel switch
        {
            "msbuild_full_semantic" => 3.0,
            "msbuild_partial_semantic" or "project_xml_fallback_partial_semantic" => 2.0,
            "bcl_semantic_file" or "bcl_semantic_synthetic_wrapper" => 1.0,
            _ => 0.0,
        };

        int totalRefs = 0;
        int resolvedRefs = 0;
        int errorTypeCount = 0;
        int maybeNullDerefs = 0;
        int nullableWarnCount = 0;
        int cs8602Count = 0;
        int netAnalyzerCount = 0;
        int ca2000Count = 0;
        int ca2213Count = 0;
        int ca2200Count = 0;
        int compilerWarnCount = 0;
        int cs4014Count = 0;
        int cs0162Count = 0;
        int cfgBlockCount = 0;
        int cfgUnreachableBlocks = 0;
        int cfgExceptionRegions = 0;
        int dispSemanticAllocs = 0;
        int dispSemanticUndisposed = 0;
        int dispTransferredCount = 0;

        // 1. Collect scoped compiler & NetAnalyzer diagnostics inside memberNode.Span
        var tree = memberNode.SyntaxTree;
        var span = memberNode.Span;

        if (diagBatch != null)
        {
            foreach (var d in diagBatch.CompilerDiagnostics)
            {
                if (d.Location.SourceTree != tree || !span.Contains(d.Location.SourceSpan))
                    continue;
                compilerWarnCount++;
                var ls = d.Location.GetLineSpan();
                int line = Math.Max(1, ls.StartLinePosition.Line + 1 - lineOffset);
                int endLine = Math.Max(line, ls.EndLinePosition.Line + 1 - lineOffset);
                int col = ls.StartLinePosition.Character + 1;

                if (d.Id is "CS8602" or "CS8604" or "CS8629")
                {
                    nullableWarnCount++;
                    if (d.Id == "CS8602")
                    {
                        cs8602Count++;
                        findings.Add(new DeterministicFindingRecord
                        {
                            RuleId = "CS_NULLABLE_FLOW_DEREF",
                            Category = "NULL_DEREFERENCE",
                            Severity = "HIGH",
                            FilePath = filePath,
                            Line = line,
                            StartLine = line,
                            EndLine = endLine,
                            Column = col,
                            Message = d.GetMessage(),
                            Evidence = $"Roslyn nullable flow diagnostic {d.Id} at line {line}: {d.GetMessage()}",
                            AnalyzerSource = "roslyn_compiler",
                            RequiresSemantic = true,
                        });
                    }
                }
                else if (d.Id == "CS4014")
                {
                    cs4014Count++;
                    findings.Add(new DeterministicFindingRecord
                    {
                        RuleId = "CS_UNOBSERVED_ASYNC_TASK",
                        Category = "ASYNC_CONCURRENCY_DEFECT",
                        Severity = "MEDIUM",
                        FilePath = filePath,
                        Line = line,
                        StartLine = line,
                        EndLine = endLine,
                        Column = col,
                        Message = d.GetMessage(),
                        Evidence = $"Compiler diagnostic CS4014: unawaited async Task call at line {line}.",
                        AnalyzerSource = "roslyn_compiler",
                        RequiresSemantic = true,
                    });
                }
                else if (d.Id == "CS0162")
                {
                    cs0162Count++;
                }
            }

            foreach (var d in diagBatch.AnalyzerDiagnostics)
            {
                if (d.Location.SourceTree != tree || !span.Contains(d.Location.SourceSpan))
                    continue;
                netAnalyzerCount++;
                var ls = d.Location.GetLineSpan();
                int line = Math.Max(1, ls.StartLinePosition.Line + 1 - lineOffset);
                int endLine = Math.Max(line, ls.EndLinePosition.Line + 1 - lineOffset);
                int col = ls.StartLinePosition.Character + 1;
                string msg = d.GetMessage();

                if (d.Id == "CA2000")
                {
                    ca2000Count++;
                    bool harmless = HarmlessInMemoryTypes.Any(h => msg.Contains(h, StringComparison.Ordinal));
                    if (!harmless)
                    {
                        findings.Add(new DeterministicFindingRecord
                        {
                            RuleId = "CS_CA2000_RESOURCE_LEAK",
                            Category = "RESOURCE_LEAK",
                            Severity = "HIGH",
                            FilePath = filePath,
                            Line = line,
                            StartLine = line,
                            EndLine = endLine,
                            Column = col,
                            Message = msg,
                            Evidence = $"Microsoft.CodeAnalysis.NetAnalyzers CA2000 at line {line}: {msg}",
                            AnalyzerSource = "dotnet_net_analyzers",
                            RequiresSemantic = true,
                        });
                    }
                }
                else if (d.Id == "CA2213")
                {
                    ca2213Count++;
                }
                else if (d.Id == "CA2200")
                {
                    ca2200Count++;
                }
                else if (d.Id == "CA2219")
                {
                    findings.Add(new DeterministicFindingRecord
                    {
                        RuleId = "CS_THROW_IN_FINALLY",
                        Category = "EXCEPTION_HANDLING",
                        Severity = "HIGH",
                        FilePath = filePath,
                        Line = line,
                        StartLine = line,
                        EndLine = endLine,
                        Column = col,
                        Message = msg,
                        Evidence = $"NetAnalyzers CA2219 at line {line}: exception raised inside finally clause.",
                        AnalyzerSource = "dotnet_net_analyzers",
                        RequiresSemantic = true,
                    });
                }
                else if (d.Id == "CA2002")
                {
                    findings.Add(new DeterministicFindingRecord
                    {
                        RuleId = "CS_UNSAFE_LOCK_TARGET",
                        Category = "ASYNC_CONCURRENCY_DEFECT",
                        Severity = "HIGH",
                        FilePath = filePath,
                        Line = line,
                        StartLine = line,
                        EndLine = endLine,
                        Column = col,
                        Message = msg,
                        Evidence = $"NetAnalyzers CA2002 at line {line}: lock on weak-identity object.",
                        AnalyzerSource = "dotnet_net_analyzers",
                        RequiresSemantic = true,
                    });
                }
                else if (d.Id == "CA2245")
                {
                    findings.Add(new DeterministicFindingRecord
                    {
                        RuleId = "CS_SELF_ASSIGNMENT",
                        Category = "LOGIC_OR_CORRECTNESS_DEFECT",
                        Severity = "MEDIUM",
                        FilePath = filePath,
                        Line = line,
                        StartLine = line,
                        EndLine = endLine,
                        Column = col,
                        Message = msg,
                        Evidence = $"NetAnalyzers CA2245 at line {line}: property assigned to itself.",
                        AnalyzerSource = "dotnet_net_analyzers",
                        RequiresSemantic = true,
                    });
                }
            }
        }

        // 2. Semantic symbol resolution + NullableFlowState + semantic IDisposable tracking + Roslyn CFG
        if (semanticModel != null && bodyOrExpr != null)
        {
            foreach (var id in bodyOrExpr.DescendantNodes().OfType<IdentifierNameSyntax>())
            {
                if (id.Parent is MemberAccessExpressionSyntax pma && pma.Name == id)
                    continue;
                totalRefs++;
                var symInfo = semanticModel.GetSymbolInfo(id);
                if (symInfo.Symbol != null && symInfo.Symbol is not IErrorTypeSymbol)
                {
                    resolvedRefs++;
                }
                else
                {
                    var ti = semanticModel.GetTypeInfo(id);
                    if (ti.Type is IErrorTypeSymbol)
                        errorTypeCount++;
                }
            }

            // Semantic dereference nullable flow state checks (skipping ?. conditional access receivers)
            foreach (var ma in bodyOrExpr.DescendantNodes().OfType<MemberAccessExpressionSyntax>())
            {
                if (ma.Parent is ConditionalAccessExpressionSyntax)
                    continue;
                if (ma.Expression is ThisExpressionSyntax or BaseExpressionSyntax or PredefinedTypeSyntax)
                    continue;
                var ti = semanticModel.GetTypeInfo(ma.Expression);
                if (ti.Type is not null && ti.Type.TypeKind != TypeKind.Error)
                {
                    if (ti.Nullability.FlowState == NullableFlowState.MaybeNull &&
                        (ti.Type.IsReferenceType || ti.Type.OriginalDefinition.SpecialType == SpecialType.System_Nullable_T))
                    {
                        maybeNullDerefs++;
                    }
                }
            }

            // Semantic IDisposable allocations and wrapper-constructor ownership transfer
            var localDisposables = new Dictionary<ISymbol, (string TypeName, int Line, bool InUsing)>(SymbolEqualityComparer.Default);
            var handledDisposables = new HashSet<ISymbol>(SymbolEqualityComparer.Default);

            foreach (var vdec in bodyOrExpr.DescendantNodes().OfType<VariableDeclaratorSyntax>())
            {
                if (vdec.Initializer == null)
                    continue;
                var declaredSym = semanticModel.GetDeclaredSymbol(vdec);
                if (declaredSym == null)
                    continue;
                var initExpr = vdec.Initializer.Value;
                var initType = semanticModel.GetTypeInfo(initExpr).Type;
                bool isDispType = IsDisposableSymbol(initType);
                if (!isDispType && declaredSym is ILocalSymbol lsym)
                {
                    isDispType = IsDisposableSymbol(lsym.Type);
                }
                bool isAlloc = initExpr is BaseObjectCreationExpressionSyntax or InvocationExpressionSyntax;
                if (isDispType && isAlloc)
                {
                    string shortName = initType?.Name ?? "IDisposable";
                    if (!HarmlessInMemoryTypes.Contains(shortName))
                    {
                        dispSemanticAllocs++;
                        bool inUsing = DfgExtractor.IsInsideUsing(vdec);
                        localDisposables[declaredSym] = (shortName, LineOf(vdec), inUsing);
                        if (inUsing)
                            handledDisposables.Add(declaredSym);
                    }
                }
            }

            // Track wrapper ownership transfer (`new StreamReader(fs)`), Dispose calls, returns, field stores
            foreach (var obj in bodyOrExpr.DescendantNodes().OfType<BaseObjectCreationExpressionSyntax>())
            {
                if (obj.ArgumentList == null)
                    continue;
                var createdType = semanticModel.GetTypeInfo(obj).Type;
                bool isWrapper = (createdType != null && OwnershipTakingWrappers.Contains(createdType.Name)) ||
                                 IsDisposableSymbol(createdType);
                if (!isWrapper)
                    continue;
                foreach (var arg in obj.ArgumentList.Arguments)
                {
                    var argSym = semanticModel.GetSymbolInfo(arg.Expression).Symbol;
                    if (argSym != null && localDisposables.ContainsKey(argSym))
                    {
                        handledDisposables.Add(argSym);
                        dispTransferredCount++;
                    }
                }
            }

            foreach (var inv in bodyOrExpr.DescendantNodes().OfType<InvocationExpressionSyntax>())
            {
                if (inv.Expression is MemberAccessExpressionSyntax ma &&
                    ma.Name.Identifier.Text is "Dispose" or "DisposeAsync" or "Close")
                {
                    var recSym = semanticModel.GetSymbolInfo(ma.Expression).Symbol;
                    if (recSym != null && localDisposables.ContainsKey(recSym))
                        handledDisposables.Add(recSym);
                }
                if (inv.ArgumentList != null)
                {
                    foreach (var arg in inv.ArgumentList.Arguments)
                    {
                        if (arg.RefKindKeyword.IsKind(SyntaxKind.OutKeyword) ||
                            arg.RefKindKeyword.IsKind(SyntaxKind.RefKeyword))
                        {
                            var sym = semanticModel.GetSymbolInfo(arg.Expression).Symbol;
                            if (sym != null && localDisposables.ContainsKey(sym))
                                handledDisposables.Add(sym);
                        }
                    }
                }
            }

            foreach (var ret in bodyOrExpr.DescendantNodes().OfType<ReturnStatementSyntax>())
            {
                if (ret.Expression == null) continue;
                foreach (var id in ret.Expression.DescendantNodesAndSelf().OfType<IdentifierNameSyntax>())
                {
                    if (id.Parent is MemberAccessExpressionSyntax pma && pma.Expression == id)
                        continue;
                    var sym = semanticModel.GetSymbolInfo(id).Symbol;
                    if (sym != null && localDisposables.ContainsKey(sym))
                        handledDisposables.Add(sym);
                }
            }

            foreach (var assign in bodyOrExpr.DescendantNodes().OfType<AssignmentExpressionSyntax>())
            {
                var leftSym = semanticModel.GetSymbolInfo(assign.Left).Symbol;
                var rightSym = semanticModel.GetSymbolInfo(assign.Right).Symbol;
                if (rightSym != null && localDisposables.ContainsKey(rightSym) &&
                    leftSym is IFieldSymbol or IPropertySymbol)
                {
                    handledDisposables.Add(rightSym);
                    dispTransferredCount++;
                }
            }

            foreach (var (sym, info) in localDisposables)
            {
                if (!handledDisposables.Contains(sym))
                {
                    dispSemanticUndisposed++;
                }
            }

            // Full Roslyn FlowAnalysis.ControlFlowGraph
            if (memberNode is BaseMethodDeclarationSyntax bmd && bmd.Body != null)
            {
                try
                {
                    var cfg = ControlFlowGraph.Create(bmd, semanticModel);
                    if (cfg != null)
                    {
                        cfgBlockCount = cfg.Blocks.Length;
                        cfgUnreachableBlocks = cfg.Blocks.Count(b => !b.IsReachable);
                        cfgExceptionRegions = CountExceptionRegions(cfg.Root);
                    }
                }
                catch
                {
                    // CFG may fail on incomplete semantic bindings
                }
            }
        }

        double resolvedRatio = totalRefs > 0
            ? (double)resolvedRefs / totalRefs
            : (semanticModel != null ? 1.0 : 0.0);

        // Class context metrics attached to member
        double classDispFields = enclosingClass?.DisposableFieldNames.Count ?? 0;
        double classImplDisp = enclosingClass?.ImplementsIDisposable == true ? 1.0 : 0.0;
        double classUndispFields = enclosingClass?.UndisposedDisposableFields.Count ?? 0;
        double classFieldReads = 0;
        double classFieldWrites = 0;
        double internalCallCount = 0;
        double calledByCount = 0;
        if (enclosingClass != null)
        {
            string mKey = memberNode switch
            {
                MethodDeclarationSyntax md => md.Identifier.Text,
                ConstructorDeclarationSyntax cd => cd.Identifier.Text,
                _ => string.Empty,
            };
            enclosingClass.ClassMetrics.TryGetValue($"member_field_reads:{mKey}", out classFieldReads);
            enclosingClass.ClassMetrics.TryGetValue($"member_field_writes:{mKey}", out classFieldWrites);
            enclosingClass.ClassMetrics.TryGetValue($"member_internal_calls:{mKey}", out internalCallCount);
            enclosingClass.ClassMetrics.TryGetValue($"member_called_by:{mKey}", out calledByCount);
        }

        var metrics = new Dictionary<string, double>
        {
            ["sem_semantic_level_code"] = levelCode,
            ["sem_resolved_symbol_ratio"] = Math.Round(resolvedRatio, 6),
            ["sem_error_type_count"] = errorTypeCount,
            ["sem_nullable_maybe_null_derefs"] = maybeNullDerefs,
            ["sem_nullable_warning_count"] = nullableWarnCount,
            ["sem_cs8602_count"] = cs8602Count,
            ["sem_net_analyzer_reliability_count"] = netAnalyzerCount,
            ["sem_ca2000_count"] = ca2000Count,
            ["sem_ca2213_count"] = ca2213Count,
            ["sem_ca2200_count"] = ca2200Count,
            ["sem_compiler_warning_count"] = compilerWarnCount,
            ["sem_cs4014_unawaited_count"] = cs4014Count,
            ["sem_cs0162_unreachable_count"] = cs0162Count,
            ["sem_cfg_block_count"] = cfgBlockCount,
            ["sem_cfg_unreachable_block_count"] = cfgUnreachableBlocks,
            ["sem_cfg_exception_region_count"] = cfgExceptionRegions,
            ["sem_disposable_semantic_allocs"] = dispSemanticAllocs,
            ["sem_disposable_semantic_undisposed"] = dispSemanticUndisposed,
            ["sem_disposable_transferred_count"] = dispTransferredCount,
            ["sem_class_disposable_field_count"] = classDispFields,
            ["sem_class_implements_idisposable"] = classImplDisp,
            ["sem_class_undisposed_field_count"] = classUndispFields,
            ["sem_class_field_reads"] = classFieldReads,
            ["sem_class_field_writes"] = classFieldWrites,
            ["sem_internal_call_count"] = internalCallCount,
            ["sem_called_by_count"] = calledByCount,
        };

        return (metrics, findings);
    }

    public static bool IsDisposableSymbol(ITypeSymbol? type)
    {
        if (type == null || type.TypeKind == TypeKind.Error)
            return false;
        if (type.Name is "IDisposable" or "IAsyncDisposable")
            return true;
        foreach (var iface in type.AllInterfaces)
        {
            if (iface.Name is "IDisposable" or "IAsyncDisposable")
                return true;
        }
        return false;
    }

    private static int CountExceptionRegions(ControlFlowRegion region)
    {
        int count = region.Kind is ControlFlowRegionKind.Try
            or ControlFlowRegionKind.Catch
            or ControlFlowRegionKind.Finally
            or ControlFlowRegionKind.Filter
            ? 1
            : 0;
        foreach (var child in region.NestedRegions)
        {
            count += CountExceptionRegions(child);
        }
        return count;
    }
}
