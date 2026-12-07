using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using RoslynPreprocessor.Models;

namespace RoslynPreprocessor.Extractors;

public static class ClassAnalyzer
{
    private static readonly HashSet<string> HarmlessInMemoryTypes = new(StringComparer.Ordinal)
    {
        "MemoryStream", "StringReader", "StringWriter"
    };

    public static Dictionary<TypeDeclarationSyntax, ClassAnalysisRecord> AnalyzeClassesInTree(
        SyntaxTree tree,
        SemanticModel? semanticModel,
        AnalyzerDiagnosticBatch? diagBatch,
        string filePath,
        int lineOffset,
        bool snippetMode)
    {
        var result = new Dictionary<TypeDeclarationSyntax, ClassAnalysisRecord>();
        var root = tree.GetRoot();

        foreach (var typeDecl in root.DescendantNodes().OfType<TypeDeclarationSyntax>())
        {
            if (typeDecl is InterfaceDeclarationSyntax)
                continue;

            string className = ResolveTypeNameChain(typeDecl, snippetMode);
            string typeKind = typeDecl switch
            {
                StructDeclarationSyntax => "struct",
                RecordDeclarationSyntax => "record",
                _ => "class"
            };

            var lineSpan = typeDecl.GetLocation().GetLineSpan();
            int startLine = Math.Max(1, lineSpan.StartLinePosition.Line + 1 - lineOffset);
            int endLine = Math.Max(startLine, lineSpan.EndLinePosition.Line + 1 - lineOffset);

            var fields = typeDecl.Members.OfType<FieldDeclarationSyntax>().ToList();
            var props = typeDecl.Members.OfType<PropertyDeclarationSyntax>().ToList();
            var ctors = typeDecl.Members.OfType<ConstructorDeclarationSyntax>().ToList();
            var methods = typeDecl.Members.OfType<MethodDeclarationSyntax>().ToList();

            bool implDisposable = HasDisposableBaseType(typeDecl, semanticModel);

            // Track instance fields: type, line, constructor parameter injection, allocation in class
            var instanceFields = new Dictionary<string, (string TypeName, bool IsDisposable, bool DeclaredNullable, bool InitializedInDecl, int Line)>(StringComparer.Ordinal);
            foreach (var f in fields)
            {
                if (f.Modifiers.Any(m => m.IsKind(SyntaxKind.StaticKeyword) || m.IsKind(SyntaxKind.ConstKeyword)))
                    continue;
                string rawType = f.Declaration.Type.ToString().Trim();
                bool declaredNullable = rawType.EndsWith("?", StringComparison.Ordinal);
                bool isDisp = false;
                if (semanticModel != null)
                {
                    var ti = semanticModel.GetTypeInfo(f.Declaration.Type).Type;
                    isDisp = SemanticExtractor.IsDisposableSymbol(ti);
                }
                if (!isDisp)
                {
                    string shortT = ShortType(rawType);
                    isDisp = DfgExtractor.IsDisposableTypeName(shortT) && !HarmlessInMemoryTypes.Contains(shortT);
                }
                else
                {
                    isDisp = !HarmlessInMemoryTypes.Contains(ShortType(rawType));
                }

                foreach (var v in f.Declaration.Variables)
                {
                    string fname = v.Identifier.Text;
                    if (string.IsNullOrEmpty(fname)) continue;
                    int fline = Math.Max(1, v.GetLocation().GetLineSpan().StartLinePosition.Line + 1 - lineOffset);
                    bool initNonNull = v.Initializer != null && !v.Initializer.Value.IsKind(SyntaxKind.NullLiteralExpression);
                    bool initDisp = v.Initializer != null && IsAllocationExpr(v.Initializer.Value);
                    instanceFields[fname] = (ShortType(rawType), isDisp, declaredNullable, initNonNull || initDisp, fline);
                }
            }

            // Detect DI-injected vs class-allocated fields across constructors & methods
            var paramInjectedFields = new HashSet<string>(StringComparer.Ordinal);
            var allocatedInClassFields = new HashSet<string>(StringComparer.Ordinal);
            var unconditionallyAssignedInAllCtors = new HashSet<string>(StringComparer.Ordinal);
            var disposedFields = new HashSet<string>(StringComparer.Ordinal);

            foreach (var ctor in ctors)
            {
                var ctorParams = ctor.ParameterList.Parameters
                    .Select(p => p.Identifier.Text)
                    .ToHashSet(StringComparer.Ordinal);
                var body = (SyntaxNode?)ctor.Body ?? ctor.ExpressionBody;
                if (body == null) continue;
                foreach (var assign in body.DescendantNodes().OfType<AssignmentExpressionSyntax>())
                {
                    string? targetField = ExtractAssignedFieldName(assign.Left, instanceFields.Keys);
                    if (targetField == null) continue;
                    if (assign.Right is IdentifierNameSyntax rId && ctorParams.Contains(rId.Identifier.Text))
                    {
                        paramInjectedFields.Add(targetField);
                    }
                    else if (IsAllocationExpr(assign.Right))
                    {
                        allocatedInClassFields.Add(targetField);
                    }
                    if (!assign.Ancestors().OfType<IfStatementSyntax>().Any(a => body.Span.Contains(a.Span)))
                    {
                        unconditionallyAssignedInAllCtors.Add(targetField);
                    }
                }
            }

            foreach (var m in methods)
            {
                var body = (SyntaxNode?)m.Body ?? m.ExpressionBody;
                if (body == null) continue;
                foreach (var assign in body.DescendantNodes().OfType<AssignmentExpressionSyntax>())
                {
                    string? targetField = ExtractAssignedFieldName(assign.Left, instanceFields.Keys);
                    if (targetField == null) continue;
                    if (IsAllocationExpr(assign.Right))
                    {
                        allocatedInClassFields.Add(targetField);
                    }
                }

                bool isDisposeMethod = m.Identifier.Text is "Dispose" or "DisposeAsync";
                if (isDisposeMethod)
                {
                    foreach (var inv in body.DescendantNodes().OfType<InvocationExpressionSyntax>())
                    {
                        if (inv.Expression is MemberAccessExpressionSyntax ma &&
                            ma.Name.Identifier.Text is "Dispose" or "DisposeAsync" or "Close")
                        {
                            string? targetField = ExtractAssignedFieldName(ma.Expression, instanceFields.Keys);
                            if (targetField != null)
                                disposedFields.Add(targetField);
                        }
                    }
                    foreach (var cond in body.DescendantNodes().OfType<ConditionalAccessExpressionSyntax>())
                    {
                        if (cond.WhenNotNull is InvocationExpressionSyntax inv &&
                            inv.ToString().Contains("Dispose", StringComparison.Ordinal))
                        {
                            string? targetField = ExtractAssignedFieldName(cond.Expression, instanceFields.Keys);
                            if (targetField != null)
                                disposedFields.Add(targetField);
                        }
                    }
                }
            }

            // Compute disposable fields owned by this class (created in field initializer or methods, NOT merely injected)
            var disposableFieldNames = new List<string>();
            var undisposedFieldNames = new List<string>();
            var classFindings = new List<DeterministicFindingRecord>();

            foreach (var (fname, info) in instanceFields)
            {
                if (!info.IsDisposable) continue;
                disposableFieldNames.Add(fname);
                bool ownedByClass = !paramInjectedFields.Contains(fname) &&
                                    (info.InitializedInDecl || allocatedInClassFields.Contains(fname));
                if (ownedByClass && (!implDisposable || !disposedFields.Contains(fname)))
                {
                    undisposedFieldNames.Add(fname);
                    classFindings.Add(new DeterministicFindingRecord
                    {
                        RuleId = "CS_CLASS_UNDISPOSED_DISPOSABLE_FIELD",
                        Category = "RESOURCE_LEAK",
                        Severity = "HIGH",
                        FilePath = filePath,
                        Line = info.Line,
                        StartLine = info.Line,
                        EndLine = info.Line,
                        Column = 1,
                        Message = $"Class '{className}' owns disposable field '{fname}' ({info.TypeName}) without disposing it in IDisposable.Dispose().",
                        Evidence = implDisposable
                            ? $"Class implements IDisposable, but Dispose()/DisposeAsync() does not call Dispose/Close on owned field '{fname}'."
                            : $"Field '{fname}' ({info.TypeName}) is allocated/owned by '{className}', which does not implement IDisposable.",
                        AnalyzerSource = "roslyn_class_analyzer",
                        RequiresSemantic = semanticModel != null,
                    });
                }
            }

            // Surface CA2213 findings at class level as well
            if (diagBatch != null)
            {
                foreach (var d in diagBatch.AnalyzerDiagnostics.Where(d =>
                    d.Id == "CA2213" && d.Location.SourceTree == tree && typeDecl.Span.Contains(d.Location.SourceSpan)))
                {
                    var ls = d.Location.GetLineSpan();
                    int ln = Math.Max(1, ls.StartLinePosition.Line + 1 - lineOffset);
                    if (!classFindings.Any(cf => cf.Line == ln && cf.RuleId == "CS_CLASS_UNDISPOSED_DISPOSABLE_FIELD"))
                    {
                        classFindings.Add(new DeterministicFindingRecord
                        {
                            RuleId = "CS_CLASS_UNDISPOSED_DISPOSABLE_FIELD",
                            Category = "RESOURCE_LEAK",
                            Severity = "HIGH",
                            FilePath = filePath,
                            Line = ln,
                            StartLine = ln,
                            EndLine = ln,
                            Column = ls.StartLinePosition.Character + 1,
                            Message = d.GetMessage(),
                            Evidence = $"NetAnalyzers CA2213: {d.GetMessage()}",
                            AnalyzerSource = "dotnet_net_analyzers",
                            RequiresSemantic = true,
                        });
                    }
                }
            }

            // Cross-method nullable/uninitialized field dereference check
            var classMetrics = new Dictionary<string, double>();
            var methodNamesInClass = methods.Select(m => m.Identifier.Text).ToHashSet(StringComparer.Ordinal);
            var calledBy = new Dictionary<string, int>(StringComparer.Ordinal);

            foreach (var m in methods)
            {
                string mName = m.Identifier.Text;
                var body = (SyntaxNode?)m.Body ?? m.ExpressionBody;
                if (body == null) continue;

                int fReads = 0;
                int fWrites = 0;
                int internalCalls = 0;

                foreach (var assign in body.DescendantNodes().OfType<AssignmentExpressionSyntax>())
                {
                    string? fn = ExtractAssignedFieldName(assign.Left, instanceFields.Keys);
                    if (fn != null) fWrites++;
                }

                var guardedInMethod = CollectNullGuardedNamesInNode(body);
                foreach (var ma in body.DescendantNodes().OfType<MemberAccessExpressionSyntax>())
                {
                    if (ma.Parent is ConditionalAccessExpressionSyntax) continue;
                    string? recField = ExtractAssignedFieldName(ma.Expression, instanceFields.Keys);
                    if (recField != null)
                    {
                        fReads++;
                        if (instanceFields.TryGetValue(recField, out var finfo) &&
                            (finfo.DeclaredNullable || (!finfo.InitializedInDecl && !unconditionallyAssignedInAllCtors.Contains(recField) && finfo.IsDisposable)) &&
                            !guardedInMethod.Contains(recField))
                        {
                            // Verify it's not assigned non-null earlier inside this method before deref
                            bool assignedHere = body.DescendantNodes().OfType<AssignmentExpressionSyntax>()
                                .Any(a => ExtractAssignedFieldName(a.Left, instanceFields.Keys) == recField && a.SpanStart < ma.SpanStart);
                            if (!assignedHere)
                            {
                                int dline = Math.Max(1, ma.GetLocation().GetLineSpan().StartLinePosition.Line + 1 - lineOffset);
                                classFindings.Add(new DeterministicFindingRecord
                                {
                                    RuleId = "CS_CLASS_UNINITIALIZED_FIELD_DEREF",
                                    Category = "NULL_DEREFERENCE",
                                    Severity = "HIGH",
                                    FilePath = filePath,
                                    Line = dline,
                                    StartLine = dline,
                                    EndLine = dline,
                                    Column = ma.GetLocation().GetLineSpan().StartLinePosition.Character + 1,
                                    Message = $"Method '{mName}' dereferences nullable/uninitialized field '{recField}' without a null guard.",
                                    Evidence = $"Field '{recField}' declared at line {finfo.Line} is nullable or not unconditionally initialized before '{ma}' at line {dline}.",
                                    AnalyzerSource = "roslyn_class_analyzer",
                                    RequiresSemantic = semanticModel != null,
                                });
                            }
                        }
                    }
                }

                foreach (var inv in body.DescendantNodes().OfType<InvocationExpressionSyntax>())
                {
                    string? targetMethod = inv.Expression switch
                    {
                        IdentifierNameSyntax id => id.Identifier.Text,
                        MemberAccessExpressionSyntax ma when ma.Expression is ThisExpressionSyntax => ma.Name.Identifier.Text,
                        _ => null,
                    };
                    if (targetMethod != null && methodNamesInClass.Contains(targetMethod) && targetMethod != mName)
                    {
                        internalCalls++;
                        calledBy[targetMethod] = calledBy.GetValueOrDefault(targetMethod) + 1;
                    }
                }

                classMetrics[$"member_field_reads:{mName}"] = fReads;
                classMetrics[$"member_field_writes:{mName}"] = fWrites;
                classMetrics[$"member_internal_calls:{mName}"] = internalCalls;
            }
            foreach (var (mName, cnt) in calledBy)
            {
                classMetrics[$"member_called_by:{mName}"] = cnt;
            }

            result[typeDecl] = new ClassAnalysisRecord
            {
                FilePath = filePath,
                ClassName = className,
                TypeKind = typeKind,
                StartLine = startLine,
                EndLine = endLine,
                ImplementsIDisposable = implDisposable,
                DisposableFieldNames = disposableFieldNames,
                UndisposedDisposableFields = undisposedFieldNames,
                FieldCount = fields.Sum(f => f.Declaration.Variables.Count),
                PropertyCount = props.Count,
                MethodCount = methods.Count,
                ConstructorCount = ctors.Count,
                ClassFindings = classFindings,
                ClassMetrics = classMetrics,
            };
        }

        return result;
    }

    private static string ResolveTypeNameChain(TypeDeclarationSyntax td, bool snippetMode)
    {
        var names = new List<string>();
        foreach (var node in td.AncestorsAndSelf().OfType<TypeDeclarationSyntax>())
        {
            string id = node.Identifier.Text;
            if (snippetMode && id == MethodExtractor.DummyContainerName)
                continue;
            if (!string.IsNullOrWhiteSpace(id))
                names.Add(id);
        }
        names.Reverse();
        return names.Count > 0 ? string.Join(".", names) : "SnippetContainer";
    }

    private static bool HasDisposableBaseType(TypeDeclarationSyntax td, SemanticModel? semanticModel)
    {
        if (semanticModel != null)
        {
            var sym = semanticModel.GetDeclaredSymbol(td) as INamedTypeSymbol;
            if (sym != null && SemanticExtractor.IsDisposableSymbol(sym))
                return true;
        }
        if (td.BaseList != null)
        {
            foreach (var bt in td.BaseList.Types)
            {
                string t = bt.Type.ToString();
                if (t.Contains("IDisposable", StringComparison.Ordinal) || t.Contains("IAsyncDisposable", StringComparison.Ordinal))
                    return true;
            }
        }
        return false;
    }

    private static bool IsAllocationExpr(ExpressionSyntax expr) =>
        expr is BaseObjectCreationExpressionSyntax ||
        (expr is InvocationExpressionSyntax inv && inv.Expression is MemberAccessExpressionSyntax ma &&
         DfgExtractor.IsDisposableFactoryName(ma.Name.Identifier.Text));

    private static string? ExtractAssignedFieldName(ExpressionSyntax expr, ICollection<string> fieldNames)
    {
        if (expr is IdentifierNameSyntax id && fieldNames.Contains(id.Identifier.Text))
            return id.Identifier.Text;
        if (expr is MemberAccessExpressionSyntax ma && ma.Expression is ThisExpressionSyntax &&
            fieldNames.Contains(ma.Name.Identifier.Text))
            return ma.Name.Identifier.Text;
        return null;
    }

    private static HashSet<string> CollectNullGuardedNamesInNode(SyntaxNode body)
    {
        var guarded = new HashSet<string>(StringComparer.Ordinal);
        foreach (var bin in body.DescendantNodes().OfType<BinaryExpressionSyntax>())
        {
            if (bin.IsKind(SyntaxKind.EqualsExpression) || bin.IsKind(SyntaxKind.NotEqualsExpression) || bin.IsKind(SyntaxKind.CoalesceExpression))
            {
                if (bin.Left is IdentifierNameSyntax lid) guarded.Add(lid.Identifier.Text);
                else if (bin.Left is MemberAccessExpressionSyntax lma && lma.Expression is ThisExpressionSyntax) guarded.Add(lma.Name.Identifier.Text);
                if (bin.Right is IdentifierNameSyntax rid) guarded.Add(rid.Identifier.Text);
                else if (bin.Right is MemberAccessExpressionSyntax rma && rma.Expression is ThisExpressionSyntax) guarded.Add(rma.Name.Identifier.Text);
            }
        }
        foreach (var isPat in body.DescendantNodes().OfType<IsPatternExpressionSyntax>())
        {
            if (isPat.Pattern.ToString().Contains("null", StringComparison.Ordinal))
            {
                if (isPat.Expression is IdentifierNameSyntax id) guarded.Add(id.Identifier.Text);
                else if (isPat.Expression is MemberAccessExpressionSyntax ma && ma.Expression is ThisExpressionSyntax) guarded.Add(ma.Name.Identifier.Text);
            }
        }
        foreach (var cond in body.DescendantNodes().OfType<ConditionalAccessExpressionSyntax>())
        {
            if (cond.Expression is IdentifierNameSyntax id) guarded.Add(id.Identifier.Text);
            else if (cond.Expression is MemberAccessExpressionSyntax ma && ma.Expression is ThisExpressionSyntax) guarded.Add(ma.Name.Identifier.Text);
        }
        return guarded;
    }

    private static string ShortType(string typeStr)
    {
        var clean = typeStr.Trim().TrimEnd('?');
        int gen = clean.IndexOf('<');
        if (gen >= 0) clean = clean[..gen];
        int dot = clean.LastIndexOf('.');
        return dot >= 0 && dot < clean.Length - 1 ? clean[(dot + 1)..] : clean;
    }
}
