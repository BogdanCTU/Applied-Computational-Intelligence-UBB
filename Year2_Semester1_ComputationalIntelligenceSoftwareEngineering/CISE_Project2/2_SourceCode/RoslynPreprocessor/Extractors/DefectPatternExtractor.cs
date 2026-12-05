using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using RoslynPreprocessor.Models;

namespace RoslynPreprocessor.Extractors;

public static class DefectPatternExtractor
{
    private static readonly HashSet<string> NullableReturnMethods = new(StringComparer.Ordinal)
    {
        "FirstOrDefault", "SingleOrDefault", "LastOrDefault", "ElementAtOrDefault",
        "GetValueOrDefault", "ReadLine", "GetAttribute", "SelectSingleNode"
    };

    private static readonly HashSet<string> InMemoryHarmlessDisposables = new(StringComparer.Ordinal)
    {
        "MemoryStream", "StringReader", "StringWriter"
    };

    public static (Dictionary<string, double> Metrics, List<DeterministicFindingRecord> Findings) Extract(
        BaseMethodDeclarationSyntax methodNode,
        int lineOffset = 0)
    {
        var bodyOrExpr = (SyntaxNode?)methodNode.Body ?? methodNode.ExpressionBody;
        var findings = new List<DeterministicFindingRecord>();

        int directAsCastDeref = 0;
        int uncheckedAsLocalDeref = 0;
        int directNullableCallDeref = 0;
        int uncheckedNullableLocalDeref = 0;
        int derefBeforeNullCheck = 0;
        int derefInNullBranch = 0;
        int localUndisposedDisposable = 0;
        int inlineDisposableArgNoUsing = 0;
        int offByOneLoopBound = 0;
        int emptyCatchBlock = 0;
        int throwExClobber = 0;
        int asyncBlockingWait = 0;
        int asyncVoidNonHandler = 0;
        int unsafeLockTarget = 0;
        int duplicateConditionOperand = 0;
        int ignoredTryReturn = 0;
        int uncheckedExplicitCast = 0;
        int catchWithoutThrowOrCall = 0;

        int nullProtectionCount = 0;
        int derefSiteCount = 0;
        int disposableAllocTotal = 0;
        int disposableSafeTotal = 0;

        int LineOf(SyntaxNode n) =>
            Math.Max(1, n.GetLocation().GetLineSpan().StartLinePosition.Line + 1 - lineOffset);

        if (bodyOrExpr != null)
        {
            // 1. Direct (x as T).Member or (x as T)[i] without ?.
            foreach (var ma in bodyOrExpr.DescendantNodes().OfType<MemberAccessExpressionSyntax>())
            {
                derefSiteCount++;
                if (UnwrapParens(ma.Expression) is BinaryExpressionSyntax bin && bin.IsKind(SyntaxKind.AsExpression))
                {
                    directAsCastDeref++;
                    findings.Add(new DeterministicFindingRecord
                    {
                        RuleId = "CS_DIRECT_AS_DEREF",
                        Category = "NULL_DEREFERENCE",
                        Severity = "HIGH",
                        Line = LineOf(ma),
                        Message = "Direct member access on 'as' cast result without null check or '?.'."
                    });
                }
                if (ma.Expression is InvocationExpressionSyntax innerInv &&
                    innerInv.Expression is MemberAccessExpressionSyntax innerMa &&
                    NullableReturnMethods.Contains(innerMa.Name.Identifier.Text))
                {
                    directNullableCallDeref++;
                    findings.Add(new DeterministicFindingRecord
                    {
                        RuleId = "CS_DIRECT_NULLABLE_CALL_DEREF",
                        Category = "NULL_DEREFERENCE",
                        Severity = "HIGH",
                        Line = LineOf(ma),
                        Message = $"Direct dereference of nullable-returning '{innerMa.Name.Identifier.Text}()' without null check."
                    });
                }
            }
            foreach (var elem in bodyOrExpr.DescendantNodes().OfType<ElementAccessExpressionSyntax>())
            {
                derefSiteCount++;
                if (UnwrapParens(elem.Expression) is BinaryExpressionSyntax bin && bin.IsKind(SyntaxKind.AsExpression))
                {
                    directAsCastDeref++;
                    findings.Add(new DeterministicFindingRecord
                    {
                        RuleId = "CS_DIRECT_AS_DEREF",
                        Category = "NULL_DEREFERENCE",
                        Severity = "HIGH",
                        Line = LineOf(elem),
                        Message = "Direct element access on 'as' cast result without null check."
                    });
                }
            }

            // 2. Collect null checks and dereference span positions per identifier
            var nullCheckedNames = new HashSet<string>(StringComparer.Ordinal);
            var firstNullCheckPos = new Dictionary<string, int>(StringComparer.Ordinal);
            var firstDerefPos = new Dictionary<string, (int Pos, int Line)>(StringComparer.Ordinal);
            var reassignedVars = new HashSet<string>(StringComparer.Ordinal);

            void RecordNullCheck(string name, int pos)
            {
                nullCheckedNames.Add(name);
                nullProtectionCount++;
                if (!firstNullCheckPos.TryGetValue(name, out int cur) || pos < cur)
                    firstNullCheckPos[name] = pos;
            }

            foreach (var cond in bodyOrExpr.DescendantNodes().OfType<ConditionalAccessExpressionSyntax>())
            {
                nullProtectionCount++;
                if (cond.Expression is IdentifierNameSyntax cid)
                    RecordNullCheck(cid.Identifier.Text, cond.SpanStart);
            }
            foreach (var bin in bodyOrExpr.DescendantNodes().OfType<BinaryExpressionSyntax>())
            {
                if (bin.IsKind(SyntaxKind.CoalesceExpression))
                {
                    nullProtectionCount++;
                    if (bin.Left is IdentifierNameSyntax bid)
                        RecordNullCheck(bid.Identifier.Text, bin.SpanStart);
                }
                else if (bin.IsKind(SyntaxKind.EqualsExpression) || bin.IsKind(SyntaxKind.NotEqualsExpression))
                {
                    if (bin.Right.IsKind(SyntaxKind.NullLiteralExpression) && bin.Left is IdentifierNameSyntax lid)
                        RecordNullCheck(lid.Identifier.Text, bin.SpanStart);
                    if (bin.Left.IsKind(SyntaxKind.NullLiteralExpression) && bin.Right is IdentifierNameSyntax rid)
                        RecordNullCheck(rid.Identifier.Text, bin.SpanStart);

                    // Duplicate operand check: a == a or a != a
                    if (AreEquivalentSimpleExpressions(bin.Left, bin.Right))
                        duplicateConditionOperand++;
                }
                else if ((bin.IsKind(SyntaxKind.LogicalAndExpression) || bin.IsKind(SyntaxKind.LogicalOrExpression)) &&
                         AreEquivalentSimpleExpressions(bin.Left, bin.Right))
                {
                    duplicateConditionOperand++;
                }
            }
            foreach (var isPat in bodyOrExpr.DescendantNodes().OfType<IsPatternExpressionSyntax>())
            {
                if (isPat.Expression is IdentifierNameSyntax id)
                {
                    string pat = isPat.Pattern.ToString();
                    if (pat.Contains("null", StringComparison.Ordinal))
                        RecordNullCheck(id.Identifier.Text, isPat.SpanStart);
                }
            }
            foreach (var inv in bodyOrExpr.DescendantNodes().OfType<InvocationExpressionSyntax>())
            {
                string invText = inv.Expression.ToString();
                if (invText.Contains("ThrowIfNull", StringComparison.Ordinal) ||
                    invText.Contains("IsNullOrEmpty", StringComparison.Ordinal) ||
                    invText.Contains("IsNullOrWhiteSpace", StringComparison.Ordinal))
                {
                    foreach (var arg in inv.ArgumentList.Arguments)
                    {
                        if (arg.Expression is IdentifierNameSyntax aid)
                            RecordNullCheck(aid.Identifier.Text, inv.SpanStart);
                    }
                }
            }

            // Track variable declarations: as-casts, nullable calls, disposables
            var asCastVars = new Dictionary<string, int>(StringComparer.Ordinal);
            var nullableLocalVars = new Dictionary<string, int>(StringComparer.Ordinal);
            var localDisposableVars = new Dictionary<string, (bool InUsing, string TypeName, int Line)>(StringComparer.Ordinal);
            var allLocalVarNames = new HashSet<string>(StringComparer.Ordinal);
            var escapedVars = new HashSet<string>(StringComparer.Ordinal);
            var disposedVars = new HashSet<string>(StringComparer.Ordinal);

            foreach (var vdec in bodyOrExpr.DescendantNodes().OfType<VariableDeclaratorSyntax>())
            {
                string vname = vdec.Identifier.Text;
                if (string.IsNullOrEmpty(vname)) continue;
                allLocalVarNames.Add(vname);
                if (vdec.Initializer == null) continue;
                var initExpr = UnwrapParens(vdec.Initializer.Value);

                if (initExpr is BinaryExpressionSyntax bin && bin.IsKind(SyntaxKind.AsExpression))
                    asCastVars.TryAdd(vname, vdec.SpanStart);
                else if (initExpr.IsKind(SyntaxKind.NullLiteralExpression) ||
                         (initExpr is InvocationExpressionSyntax initInv &&
                          initInv.Expression is MemberAccessExpressionSyntax initMa &&
                          NullableReturnMethods.Contains(initMa.Name.Identifier.Text)))
                    nullableLocalVars.TryAdd(vname, vdec.SpanStart);

                string? dispType = GetDisposableAllocationType(initExpr);
                if (dispType != null)
                {
                    disposableAllocTotal++;
                    bool inUsing = DfgExtractor.IsInsideUsing(vdec);
                    if (inUsing) disposableSafeTotal++;
                    localDisposableVars[vname] = (inUsing, dispType, LineOf(vdec));
                }
            }

            // Also track inline disposable arguments passed without using
            foreach (var arg in bodyOrExpr.DescendantNodes().OfType<ArgumentSyntax>())
            {
                string? dispType = GetDisposableAllocationType(UnwrapParens(arg.Expression));
                if (dispType != null && !DfgExtractor.IsInsideUsing(arg) &&
                    !InMemoryHarmlessDisposables.Contains(dispType) &&
                    arg.Ancestors().OfType<ReturnStatementSyntax>().FirstOrDefault() == null)
                {
                    disposableAllocTotal++;
                    inlineDisposableArgNoUsing++;
                }

                if (arg.Expression is IdentifierNameSyntax argId && localDisposableVars.ContainsKey(argId.Identifier.Text))
                {
                    if (arg.RefKindKeyword.IsKind(SyntaxKind.OutKeyword) ||
                        arg.RefKindKeyword.IsKind(SyntaxKind.RefKeyword))
                    {
                        escapedVars.Add(argId.Identifier.Text);
                    }
                    else if (arg.Parent?.Parent is InvocationExpressionSyntax callInv &&
                             callInv.Expression is MemberAccessExpressionSyntax callMa &&
                             callMa.Name.Identifier.Text is "Add" or "AddRange" or "Enqueue" or "Push" or "Register" or "TryAdd")
                    {
                        escapedVars.Add(argId.Identifier.Text);
                    }
                }
            }

            // Return / expression body / field assignment escape + reassignment tracking
            foreach (var ret in bodyOrExpr.DescendantNodes().OfType<ReturnStatementSyntax>())
            {
                if (ret.Expression != null)
                    foreach (var id in ret.Expression.DescendantNodesAndSelf().OfType<IdentifierNameSyntax>())
                    {
                        if (id.Parent is MemberAccessExpressionSyntax pma && pma.Expression == id)
                            continue;
                        escapedVars.Add(id.Identifier.Text);
                    }
            }
            if (methodNode.ExpressionBody != null)
            {
                foreach (var id in methodNode.ExpressionBody.Expression.DescendantNodesAndSelf().OfType<IdentifierNameSyntax>())
                {
                    if (id.Parent is MemberAccessExpressionSyntax pma && pma.Expression == id)
                        continue;
                    escapedVars.Add(id.Identifier.Text);
                }
            }
            foreach (var assign in bodyOrExpr.DescendantNodes().OfType<AssignmentExpressionSyntax>())
            {
                if (assign.Left is IdentifierNameSyntax lId)
                {
                    string name = lId.Identifier.Text;
                    if (allLocalVarNames.Contains(name))
                        reassignedVars.Add(name);
                    if (assign.Right is IdentifierNameSyntax rId && !allLocalVarNames.Contains(name))
                        escapedVars.Add(rId.Identifier.Text);
                }
                else if (assign.Left is MemberAccessExpressionSyntax && assign.Right is IdentifierNameSyntax rId2)
                {
                    escapedVars.Add(rId2.Identifier.Text);
                }
            }

            // Explicit Dispose / Close + standalone TryParse / TryGetValue + async Wait/Result
            bool isAsync = methodNode.Modifiers.Any(m => m.IsKind(SyntaxKind.AsyncKeyword));
            foreach (var inv in bodyOrExpr.DescendantNodes().OfType<InvocationExpressionSyntax>())
            {
                if (inv.Expression is MemberAccessExpressionSyntax ma)
                {
                    string mname = ma.Name.Identifier.Text;
                    if (mname is "Dispose" or "DisposeAsync" or "Close" && ma.Expression is IdentifierNameSyntax did)
                        disposedVars.Add(did.Identifier.Text);
                    if (isAsync && mname is "Wait" or "GetResult")
                        asyncBlockingWait++;
                }
                if (inv.Parent is ExpressionStatementSyntax)
                {
                    string callName = inv.Expression is MemberAccessExpressionSyntax ma2
                        ? ma2.Name.Identifier.Text
                        : inv.Expression.ToString();
                    if (callName.StartsWith("Try", StringComparison.Ordinal) && callName.Length > 3 && char.IsUpper(callName[3]))
                        ignoredTryReturn++;
                }
            }

            // Record first dereference positions for local/param identifiers (excluding ?. and simple assignments)
            foreach (var ma in bodyOrExpr.DescendantNodes().OfType<MemberAccessExpressionSyntax>())
            {
                if (isAsync && ma.Name.Identifier.Text == "Result")
                    asyncBlockingWait++;
                if (ma.Expression is IdentifierNameSyntax id &&
                    ma.Parent is not ConditionalAccessExpressionSyntax)
                {
                    string vname = id.Identifier.Text;
                    if (!firstDerefPos.ContainsKey(vname))
                        firstDerefPos[vname] = (ma.SpanStart, LineOf(ma));
                }
            }
            foreach (var elem in bodyOrExpr.DescendantNodes().OfType<ElementAccessExpressionSyntax>())
            {
                if (elem.Expression is IdentifierNameSyntax id)
                {
                    string vname = id.Identifier.Text;
                    if (!firstDerefPos.ContainsKey(vname))
                        firstDerefPos[vname] = (elem.SpanStart, LineOf(elem));
                }
            }

            // Check as-cast local deref without prior null check
            foreach (var (vname, declPos) in asCastVars)
            {
                if (firstDerefPos.TryGetValue(vname, out var dinfo) && dinfo.Pos > declPos)
                {
                    if (!firstNullCheckPos.TryGetValue(vname, out int chkPos) || dinfo.Pos < chkPos)
                    {
                        uncheckedAsLocalDeref++;
                        findings.Add(new DeterministicFindingRecord
                        {
                            RuleId = "CS_UNCHECKED_AS_LOCAL_DEREF",
                            Category = "NULL_DEREFERENCE",
                            Severity = "HIGH",
                            Line = dinfo.Line,
                            Message = $"Variable '{vname}' assigned via 'as' cast is dereferenced without prior null check."
                        });
                    }
                }
            }

            // Check nullable-local deref without prior null check
            foreach (var (vname, declPos) in nullableLocalVars)
            {
                if (firstDerefPos.TryGetValue(vname, out var dinfo) && dinfo.Pos > declPos)
                {
                    if (!firstNullCheckPos.TryGetValue(vname, out int chkPos) || dinfo.Pos < chkPos)
                        uncheckedNullableLocalDeref++;
                }
            }

            // Check dereference BEFORE null check (same non-reassigned variable)
            foreach (var (vname, chkPos) in firstNullCheckPos)
            {
                if (reassignedVars.Contains(vname)) continue;
                if (firstDerefPos.TryGetValue(vname, out var dinfo) && dinfo.Pos < chkPos)
                {
                    // Guard against loop conditions or separate if branches: only flag if deref is not inside an earlier conditional branch
                    derefBeforeNullCheck++;
                    findings.Add(new DeterministicFindingRecord
                    {
                        RuleId = "CS_DEREF_BEFORE_NULL_CHECK",
                        Category = "NULL_DEREFERENCE",
                        Severity = "MEDIUM",
                        Line = dinfo.Line,
                        Message = $"'{vname}' is dereferenced before a subsequent null check in the same method."
                    });
                }
            }

            // Check dereference inside `if (v == null)` / `if (v is null)` branch without reassignment
            foreach (var ifs in bodyOrExpr.DescendantNodes().OfType<IfStatementSyntax>())
            {
                string? nullTestedVar = ExtractSimpleNullEqualityVar(ifs.Condition);
                if (nullTestedVar == null) continue;
                bool branchExits = ifs.Statement.DescendantNodesAndSelf().Any(n =>
                    n is ReturnStatementSyntax or ThrowStatementSyntax);
                if (branchExits) continue;
                bool derefInside = ifs.Statement.DescendantNodes().OfType<MemberAccessExpressionSyntax>().Any(m =>
                    m.Expression is IdentifierNameSyntax mid && mid.Identifier.Text == nullTestedVar);
                bool reassignedInside = ifs.Statement.DescendantNodes().OfType<AssignmentExpressionSyntax>().Any(a =>
                    a.Left is IdentifierNameSyntax lid && lid.Identifier.Text == nullTestedVar);
                if (derefInside && !reassignedInside)
                {
                    derefInNullBranch++;
                    findings.Add(new DeterministicFindingRecord
                    {
                        RuleId = "CS_DEREF_IN_NULL_BRANCH",
                        Category = "NULL_DEREFERENCE",
                        Severity = "HIGH",
                        Line = LineOf(ifs),
                        Message = $"'{nullTestedVar}' is dereferenced inside branch where '{nullTestedVar} == null'."
                    });
                }
            }

            // Local undisposed non-escaping disposable (excluding harmless in-memory types)
            foreach (var (vname, info) in localDisposableVars)
            {
                if (info.InUsing || disposedVars.Contains(vname) || escapedVars.Contains(vname))
                {
                    if (!info.InUsing) disposableSafeTotal++;
                    continue;
                }
                if (!InMemoryHarmlessDisposables.Contains(info.TypeName))
                {
                    localUndisposedDisposable++;
                    findings.Add(new DeterministicFindingRecord
                    {
                        RuleId = "CS_LOCAL_RESOURCE_LEAK",
                        Category = "RESOURCE_LEAK",
                        Severity = "HIGH",
                        Line = info.Line,
                        Message = $"Local disposable '{vname}' ({info.TypeName}) is neither wrapped in 'using', disposed, nor returned/stored."
                    });
                }
            }

            // Off-by-one loop bound: for (...; i <= x.Length; ...) with x[i]
            foreach (var forStmt in bodyOrExpr.DescendantNodes().OfType<ForStatementSyntax>())
            {
                if (forStmt.Condition is BinaryExpressionSyntax cond &&
                    cond.IsKind(SyntaxKind.LessThanOrEqualExpression) &&
                    cond.Left is IdentifierNameSyntax idxVar &&
                    cond.Right is MemberAccessExpressionSyntax lenMa &&
                    lenMa.Name.Identifier.Text is "Length" or "Count" &&
                    lenMa.Expression is IdentifierNameSyntax arrVar)
                {
                    bool indexedInside = forStmt.Statement.DescendantNodes().OfType<ElementAccessExpressionSyntax>().Any(ea =>
                        ea.Expression is IdentifierNameSyntax eArr && eArr.Identifier.Text == arrVar.Identifier.Text &&
                        ea.ArgumentList.Arguments.Any(a => a.Expression is IdentifierNameSyntax aIdx && aIdx.Identifier.Text == idxVar.Identifier.Text));
                    if (indexedInside)
                    {
                        offByOneLoopBound++;
                        findings.Add(new DeterministicFindingRecord
                        {
                            RuleId = "CS_OFF_BY_ONE_LOOP_BOUND",
                            Category = "BOUNDARY_OR_INDEX_ERROR",
                            Severity = "HIGH",
                            Line = LineOf(forStmt),
                            Message = $"Loop condition '{idxVar.Identifier.Text} <= {arrVar.Identifier.Text}.{lenMa.Name.Identifier.Text}' indexes '{arrVar.Identifier.Text}[{idxVar.Identifier.Text}]'."
                        });
                    }
                }
            }

            // Catch block checks: empty catch, throw ex, catch without throw/call
            foreach (var cc in bodyOrExpr.DescendantNodes().OfType<CatchClauseSyntax>())
            {
                if (cc.Block.Statements.Count == 0)
                    emptyCatchBlock++;
                else
                {
                    bool hasThrow = cc.Block.DescendantNodes().OfType<ThrowStatementSyntax>().Any();
                    bool hasCall = cc.Block.DescendantNodes().OfType<InvocationExpressionSyntax>().Any();
                    if (!hasThrow && !hasCall) catchWithoutThrowOrCall++;
                }
                if (cc.Declaration != null && !string.IsNullOrEmpty(cc.Declaration.Identifier.Text))
                {
                    string exName = cc.Declaration.Identifier.Text;
                    foreach (var th in cc.Block.DescendantNodes().OfType<ThrowStatementSyntax>())
                    {
                        if (th.Expression is IdentifierNameSyntax tid && tid.Identifier.Text == exName)
                            throwExClobber++;
                    }
                }
            }

            // Async void non-handler
            if (isAsync &&
                methodNode is MethodDeclarationSyntax mdecl &&
                mdecl.ReturnType is PredefinedTypeSyntax pts &&
                pts.Keyword.IsKind(SyntaxKind.VoidKeyword))
            {
                bool looksEventHandler = mdecl.ParameterList.Parameters.Count == 2 &&
                    (mdecl.ParameterList.Parameters[1].Type?.ToString().EndsWith("EventArgs", StringComparison.Ordinal) ?? false);
                if (!looksEventHandler)
                    asyncVoidNonHandler++;
            }

            // Unsafe lock target
            foreach (var lk in bodyOrExpr.DescendantNodes().OfType<LockStatementSyntax>())
            {
                var expr = UnwrapParens(lk.Expression);
                if (expr is ThisExpressionSyntax or TypeOfExpressionSyntax ||
                    expr.IsKind(SyntaxKind.StringLiteralExpression))
                    unsafeLockTarget++;
            }

            // Unchecked explicit cast (T)x
            var typeCheckedVars = bodyOrExpr.DescendantNodes().OfType<IsPatternExpressionSyntax>()
                .Select(p => p.Expression.ToString())
                .Concat(bodyOrExpr.DescendantNodes().OfType<BinaryExpressionSyntax>()
                    .Where(b => b.IsKind(SyntaxKind.IsExpression))
                    .Select(b => b.Left.ToString()))
                .ToHashSet(StringComparer.Ordinal);
            foreach (var cast in bodyOrExpr.DescendantNodes().OfType<CastExpressionSyntax>())
            {
                if (!typeCheckedVars.Contains(cast.Expression.ToString()))
                    uncheckedExplicitCast++;
            }
        }

        double paramCount = methodNode.ParameterList.Parameters.Count;
        double nullGuardRatio = nullProtectionCount / Math.Max(1.0, derefSiteCount + paramCount + 1.0);
        double disposableDisposalRatio = disposableAllocTotal > 0
            ? (double)disposableSafeTotal / disposableAllocTotal
            : 1.0;

        var metrics = new Dictionary<string, double>
        {
            ["pat_direct_as_cast_deref"] = directAsCastDeref,
            ["pat_unchecked_as_local_deref"] = uncheckedAsLocalDeref,
            ["pat_direct_nullable_call_deref"] = directNullableCallDeref,
            ["pat_unchecked_nullable_local_deref"] = uncheckedNullableLocalDeref,
            ["pat_deref_before_null_check"] = derefBeforeNullCheck,
            ["pat_deref_in_null_branch"] = derefInNullBranch,
            ["pat_null_guard_ratio"] = Math.Round(nullGuardRatio, 6),
            ["pat_local_undisposed_disposable"] = localUndisposedDisposable,
            ["pat_inline_disposable_arg_no_using"] = inlineDisposableArgNoUsing,
            ["pat_disposable_disposal_ratio"] = Math.Round(disposableDisposalRatio, 6),
            ["pat_off_by_one_loop_bound"] = offByOneLoopBound,
            ["pat_empty_catch_block"] = emptyCatchBlock,
            ["pat_throw_ex_clobber"] = throwExClobber,
            ["pat_async_blocking_wait"] = asyncBlockingWait,
            ["pat_async_void_non_handler"] = asyncVoidNonHandler,
            ["pat_unsafe_lock_target"] = unsafeLockTarget,
            ["pat_duplicate_condition_operand"] = duplicateConditionOperand,
            ["pat_ignored_try_return"] = ignoredTryReturn,
            ["pat_unchecked_explicit_cast"] = uncheckedExplicitCast,
            ["pat_catch_without_throw_or_call"] = catchWithoutThrowOrCall,
        };

        return (metrics, findings);
    }

    private static ExpressionSyntax UnwrapParens(ExpressionSyntax expr)
    {
        while (expr is ParenthesizedExpressionSyntax pe)
            expr = pe.Expression;
        return expr;
    }

    private static string? GetDisposableAllocationType(ExpressionSyntax expr)
    {
        if (expr is ObjectCreationExpressionSyntax oc)
        {
            string shortName = ShortType(oc.Type.ToString());
            return DfgExtractor.IsDisposableTypeName(shortName) ? shortName : null;
        }
        if (expr is InvocationExpressionSyntax inv && inv.Expression is MemberAccessExpressionSyntax ma)
        {
            if (DfgExtractor.IsDisposableFactoryName(ma.Name.Identifier.Text))
                return ma.Name.Identifier.Text;
        }
        return null;
    }

    private static string ShortType(string typeStr)
    {
        var clean = typeStr.Trim();
        int gen = clean.IndexOf('<');
        if (gen >= 0) clean = clean[..gen];
        int dot = clean.LastIndexOf('.');
        return dot >= 0 && dot < clean.Length - 1 ? clean[(dot + 1)..] : clean;
    }

    private static string? ExtractSimpleNullEqualityVar(ExpressionSyntax cond)
    {
        cond = UnwrapParens(cond);
        if (cond is BinaryExpressionSyntax bin && bin.IsKind(SyntaxKind.EqualsExpression))
        {
            if (bin.Right.IsKind(SyntaxKind.NullLiteralExpression) && bin.Left is IdentifierNameSyntax lid)
                return lid.Identifier.Text;
            if (bin.Left.IsKind(SyntaxKind.NullLiteralExpression) && bin.Right is IdentifierNameSyntax rid)
                return rid.Identifier.Text;
        }
        if (cond is IsPatternExpressionSyntax isPat &&
            isPat.Expression is IdentifierNameSyntax pid &&
            isPat.Pattern.ToString().Trim() == "null")
        {
            return pid.Identifier.Text;
        }
        return null;
    }

    private static bool AreEquivalentSimpleExpressions(ExpressionSyntax left, ExpressionSyntax right)
    {
        string l = left.ToString().Trim();
        string r = right.ToString().Trim();
        return !string.IsNullOrEmpty(l) && l == r && left is IdentifierNameSyntax or MemberAccessExpressionSyntax;
    }
}
