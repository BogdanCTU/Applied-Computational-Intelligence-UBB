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

    private static readonly HashSet<string> PureStringMethods = new(StringComparer.Ordinal)
    {
        "Replace", "Trim", "TrimStart", "TrimEnd", "Substring",
        "ToUpper", "ToUpperInvariant", "ToLower", "ToLowerInvariant",
        "PadLeft", "PadRight", "Insert", "Remove"
    };

    public static (Dictionary<string, double> Metrics, List<DeterministicFindingRecord> Findings) Extract(
        SyntaxNode methodNode,
        int lineOffset = 0,
        string filePath = "Input.cs",
        SemanticModel? semanticModel = null)
    {
        var bodyOrExpr = methodNode switch
        {
            BaseMethodDeclarationSyntax bmd => (SyntaxNode?)bmd.Body ?? bmd.ExpressionBody,
            AccessorDeclarationSyntax acc => (SyntaxNode?)acc.Body ?? acc.ExpressionBody,
            _ => methodNode
        };
        var exprBodyNode = methodNode switch
        {
            BaseMethodDeclarationSyntax bmd => bmd.ExpressionBody,
            AccessorDeclarationSyntax acc => acc.ExpressionBody,
            _ => null
        };
        var modifiers = methodNode switch
        {
            BaseMethodDeclarationSyntax bmd => bmd.Modifiers,
            AccessorDeclarationSyntax acc => acc.Modifiers,
            _ => default
        };
        int paramCount = methodNode is BaseMethodDeclarationSyntax bmdp ? bmdp.ParameterList.Parameters.Count : 0;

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

        int EndLineOf(SyntaxNode n) =>
            Math.Max(LineOf(n), n.GetLocation().GetLineSpan().EndLinePosition.Line + 1 - lineOffset);

        int ColOf(SyntaxNode n) =>
            n.GetLocation().GetLineSpan().StartLinePosition.Character + 1;

        void AddFinding(
            string ruleId,
            string category,
            string severity,
            SyntaxNode node,
            string message,
            string evidence,
            string source = "roslyn_syntax_analyzer",
            bool reqSemantic = false)
        {
            int sl = LineOf(node);
            int el = EndLineOf(node);
            int col = ColOf(node);
            findings.Add(new DeterministicFindingRecord
            {
                RuleId = ruleId,
                Category = category,
                Severity = severity,
                FilePath = filePath,
                Line = sl,
                StartLine = sl,
                EndLine = el,
                Column = col,
                Message = message,
                Evidence = evidence,
                AnalyzerSource = source,
                RequiresSemantic = reqSemantic,
            });
        }

        if (bodyOrExpr != null)
        {
            // 1. Direct (x as T).Member or (x as T)[i] without ?.
            foreach (var ma in bodyOrExpr.DescendantNodes().OfType<MemberAccessExpressionSyntax>())
            {
                derefSiteCount++;
                if (ma.Parent is not ConditionalAccessExpressionSyntax &&
                    UnwrapParens(ma.Expression) is BinaryExpressionSyntax bin && bin.IsKind(SyntaxKind.AsExpression))
                {
                    directAsCastDeref++;
                    AddFinding(
                        "CS_DIRECT_AS_DEREF",
                        "NULL_DEREFERENCE",
                        "HIGH",
                        ma,
                        "Direct member access on 'as' cast result without null check or '?.'",
                        $"Expression '{ma}' dereferences '({bin})' which evaluates to null if cast fails."
                    );
                }
                if (ma.Parent is not ConditionalAccessExpressionSyntax &&
                    ma.Expression is InvocationExpressionSyntax innerInv &&
                    innerInv.Expression is MemberAccessExpressionSyntax innerMa &&
                    NullableReturnMethods.Contains(innerMa.Name.Identifier.Text))
                {
                    directNullableCallDeref++;
                    AddFinding(
                        "CS_DIRECT_NULLABLE_CALL_DEREF",
                        "NULL_DEREFERENCE",
                        "HIGH",
                        ma,
                        $"Direct dereference of nullable-returning '{innerMa.Name.Identifier.Text}()' without null check.",
                        $"'{ma}' immediately accesses '.{ma.Name}' on '{innerMa.Name.Identifier.Text}()' without a '?.' or null guard."
                    );
                }
            }
            foreach (var elem in bodyOrExpr.DescendantNodes().OfType<ElementAccessExpressionSyntax>())
            {
                derefSiteCount++;
                if (elem.Parent is not ConditionalAccessExpressionSyntax &&
                    UnwrapParens(elem.Expression) is BinaryExpressionSyntax bin && bin.IsKind(SyntaxKind.AsExpression))
                {
                    directAsCastDeref++;
                    AddFinding(
                        "CS_DIRECT_AS_DEREF",
                        "NULL_DEREFERENCE",
                        "HIGH",
                        elem,
                        "Direct element access on 'as' cast result without null check.",
                        $"Element access '{elem}' indexes nullable 'as' cast result '{bin}'."
                    );
                }

                // Exact-length out-of-bounds indexing: arr[arr.Length] or list[list.Count]
                if (elem.ArgumentList.Arguments.Count == 1)
                {
                    var argExpr = UnwrapParens(elem.ArgumentList.Arguments[0].Expression);
                    string targetStr = elem.Expression.ToString().Trim();
                    if (argExpr is MemberAccessExpressionSyntax lenMa &&
                        lenMa.Name.Identifier.Text is "Length" or "Count" &&
                        lenMa.Expression.ToString().Trim() == targetStr)
                    {
                        AddFinding(
                            "CS_EXACT_LENGTH_INDEX",
                            "BOUNDARY_OR_INDEX_ERROR",
                            "HIGH",
                            elem,
                            $"Zero-based collection/array '{targetStr}' indexed at '{argExpr}', which is out of bounds.",
                            $"Index '{argExpr}' equals the length/count of '{targetStr}', causing IndexOutOfRangeException / ArgumentOutOfRangeException."
                        );
                    }
                    else if (argExpr is PrefixUnaryExpressionSyntax pue &&
                             pue.IsKind(SyntaxKind.UnaryMinusExpression) &&
                             pue.Operand is LiteralExpressionSyntax lit &&
                             int.TryParse(lit.Token.ValueText, out int negVal) &&
                             negVal > 0)
                    {
                        AddFinding(
                            "CS_NEGATIVE_LITERAL_INDEX",
                            "BOUNDARY_OR_INDEX_ERROR",
                            "HIGH",
                            elem,
                            $"Negative literal index '-{negVal}' applied to '{targetStr}'.",
                            $"Indexing '{targetStr}' with constant negative offset '-{negVal}' (not System.Index '^')."
                        );
                    }
                }
            }

            // 2. Collect null checks and dereference span positions per identifier
            var nullCheckedNames = new HashSet<string>(StringComparer.Ordinal);
            var firstNullCheckPos = new Dictionary<string, int>(StringComparer.Ordinal);
            var firstDerefPos = new Dictionary<string, (int Pos, int Line, SyntaxNode Node)>(StringComparer.Ordinal);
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

                    if (AreEquivalentSimpleExpressions(bin.Left, bin.Right))
                    {
                        bool isNanIdiom = false;
                        if (bin.IsKind(SyntaxKind.NotEqualsExpression) && semanticModel != null)
                        {
                            var lt = semanticModel.GetTypeInfo(bin.Left).Type;
                            if (lt != null && lt.SpecialType is SpecialType.System_Double or SpecialType.System_Single)
                                isNanIdiom = true;
                        }
                        if (!isNanIdiom && !bin.IsKind(SyntaxKind.NotEqualsExpression))
                        {
                            duplicateConditionOperand++;
                            AddFinding(
                                "CS_DUPLICATE_CONDITION_OPERAND",
                                "LOGIC_OR_CORRECTNESS_DEFECT",
                                "HIGH",
                                bin,
                                $"Duplicate operand in comparison '{bin}'.",
                                $"Both sides of '{bin.OperatorToken.Text}' are identical expression '{bin.Left}'."
                            );
                        }
                    }
                }
                else if ((bin.IsKind(SyntaxKind.LogicalAndExpression) || bin.IsKind(SyntaxKind.LogicalOrExpression)) &&
                         AreEquivalentSimpleExpressions(bin.Left, bin.Right))
                {
                    duplicateConditionOperand++;
                    AddFinding(
                        "CS_DUPLICATE_CONDITION_OPERAND",
                        "LOGIC_OR_CORRECTNESS_DEFECT",
                        "MEDIUM",
                        bin,
                        $"Duplicate operand in logical condition '{bin}'.",
                        $"Both sides of '{bin.OperatorToken.Text}' are identical expression '{bin.Left}'."
                    );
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
            var localDisposableVars = new Dictionary<string, (bool InUsing, string TypeName, int Line, SyntaxNode Node)>(StringComparer.Ordinal);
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

                string? dispType = GetDisposableAllocationType(initExpr, semanticModel);
                if (dispType != null)
                {
                    disposableAllocTotal++;
                    bool inUsing = DfgExtractor.IsInsideUsing(vdec);
                    if (inUsing) disposableSafeTotal++;
                    localDisposableVars[vname] = (inUsing, dispType, LineOf(vdec), vdec);
                }
            }

            // Track inline disposable arguments & wrapper constructor ownership transfer
            foreach (var arg in bodyOrExpr.DescendantNodes().OfType<ArgumentSyntax>())
            {
                string? dispType = GetDisposableAllocationType(UnwrapParens(arg.Expression), semanticModel);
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
                    else if (arg.Parent?.Parent is BaseObjectCreationExpressionSyntax)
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

            // Return / expression body / field assignment escape + self-assignment
            foreach (var ret in bodyOrExpr.DescendantNodes().OfType<ReturnStatementSyntax>())
            {
                if (ret.Expression != null)
                {
                    foreach (var id in ret.Expression.DescendantNodesAndSelf().OfType<IdentifierNameSyntax>())
                    {
                        if (id.Parent is MemberAccessExpressionSyntax pma && pma.Expression == id)
                            continue;
                        escapedVars.Add(id.Identifier.Text);
                    }
                }
            }
            if (exprBodyNode != null)
            {
                foreach (var id in exprBodyNode.Expression.DescendantNodesAndSelf().OfType<IdentifierNameSyntax>())
                {
                    if (id.Parent is MemberAccessExpressionSyntax pma && pma.Expression == id)
                        continue;
                    escapedVars.Add(id.Identifier.Text);
                }
            }
            foreach (var assign in bodyOrExpr.DescendantNodes().OfType<AssignmentExpressionSyntax>())
            {
                if (assign.IsKind(SyntaxKind.SimpleAssignmentExpression) &&
                    AreEquivalentSimpleExpressions(assign.Left, assign.Right))
                {
                    AddFinding(
                        "CS_SELF_ASSIGNMENT",
                        "LOGIC_OR_CORRECTNESS_DEFECT",
                        "MEDIUM",
                        assign,
                        $"Self-assignment '{assign}' has no effect.",
                        $"Left and right sides of assignment '{assign}' refer to the identical expression '{assign.Left}'."
                    );
                }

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

            // Identical if/else branches
            foreach (var ifs in bodyOrExpr.DescendantNodes().OfType<IfStatementSyntax>())
            {
                if (ifs.Else != null && ifs.Else.Statement is not IfStatementSyntax)
                {
                    string thenNorm = NormalizeBranchCode(ifs.Statement);
                    string elseNorm = NormalizeBranchCode(ifs.Else.Statement);
                    if (!string.IsNullOrEmpty(thenNorm) && thenNorm == elseNorm)
                    {
                        AddFinding(
                            "CS_IDENTICAL_IF_ELSE_BRANCH",
                            "LOGIC_OR_CORRECTNESS_DEFECT",
                            "MEDIUM",
                            ifs,
                            "Identical code in both 'if' and 'else' branches.",
                            $"Condition 'if ({ifs.Condition})' executes identical normalized statements in both branches."
                        );
                    }
                }
            }

            // Explicit Dispose / Close + standalone TryParse / pure string call + async Wait/Result
            bool isAsync = modifiers.Any(m => m.IsKind(SyntaxKind.AsyncKeyword));
            foreach (var inv in bodyOrExpr.DescendantNodes().OfType<InvocationExpressionSyntax>())
            {
                if (inv.Expression is MemberAccessExpressionSyntax ma)
                {
                    string mname = ma.Name.Identifier.Text;
                    if (mname is "Dispose" or "DisposeAsync" or "Close" && ma.Expression is IdentifierNameSyntax did)
                        disposedVars.Add(did.Identifier.Text);
                    if (isAsync && mname is "Wait" or "GetResult")
                    {
                        asyncBlockingWait++;
                        AddFinding(
                            "CS_ASYNC_SYNC_OVER_ASYNC",
                            "ASYNC_CONCURRENCY_DEFECT",
                            "HIGH",
                            inv,
                            $"Synchronous blocking '{mname}()' inside async method risks deadlock.",
                            $"Async method blocks synchronously via '{inv}' instead of 'await'."
                        );
                    }
                }
                if (inv.Parent is ExpressionStatementSyntax)
                {
                    string callName = inv.Expression is MemberAccessExpressionSyntax ma2
                        ? ma2.Name.Identifier.Text
                        : inv.Expression.ToString();
                    if (callName.StartsWith("Try", StringComparison.Ordinal) && callName.Length > 3 && char.IsUpper(callName[3]))
                        ignoredTryReturn++;

                    if (PureStringMethods.Contains(callName))
                    {
                        bool confirmedString = true;
                        if (semanticModel != null && inv.Expression is MemberAccessExpressionSyntax pma)
                        {
                            var rType = semanticModel.GetTypeInfo(pma.Expression).Type;
                            if (rType != null && rType.SpecialType != SpecialType.System_String)
                                confirmedString = false;
                        }
                        if (confirmedString && inv.Expression is MemberAccessExpressionSyntax)
                        {
                            AddFinding(
                                "CS_IGNORED_PURE_STRING_RETURN",
                                "LOGIC_OR_CORRECTNESS_DEFECT",
                                "MEDIUM",
                                inv,
                                $"Return value of pure string method '{callName}()' is discarded.",
                                $"Strings in C# are immutable; calling '{inv}' without assigning or returning its result is a no-op."
                            );
                        }
                    }
                }
            }

            // Record first dereference positions for local/param identifiers (excluding ?. receivers)
            foreach (var ma in bodyOrExpr.DescendantNodes().OfType<MemberAccessExpressionSyntax>())
            {
                if (isAsync && ma.Name.Identifier.Text == "Result")
                {
                    asyncBlockingWait++;
                    AddFinding(
                        "CS_ASYNC_SYNC_OVER_ASYNC",
                        "ASYNC_CONCURRENCY_DEFECT",
                        "HIGH",
                        ma,
                        "Synchronous Task '.Result' access inside async method risks deadlock.",
                        $"Async method accesses '.Result' on '{ma}' synchronously instead of awaiting."
                    );
                }
                if (ma.Expression is IdentifierNameSyntax id &&
                    ma.Parent is not ConditionalAccessExpressionSyntax)
                {
                    string vname = id.Identifier.Text;
                    if (!firstDerefPos.ContainsKey(vname))
                        firstDerefPos[vname] = (ma.SpanStart, LineOf(ma), ma);
                }
            }
            foreach (var elem in bodyOrExpr.DescendantNodes().OfType<ElementAccessExpressionSyntax>())
            {
                if (elem.Expression is IdentifierNameSyntax id)
                {
                    string vname = id.Identifier.Text;
                    if (!firstDerefPos.ContainsKey(vname))
                        firstDerefPos[vname] = (elem.SpanStart, LineOf(elem), elem);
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
                        AddFinding(
                            "CS_UNCHECKED_AS_LOCAL_DEREF",
                            "NULL_DEREFERENCE",
                            "HIGH",
                            dinfo.Node,
                            $"Variable '{vname}' assigned via 'as' cast is dereferenced without prior null check.",
                            $"Variable '{vname}' was initialized with 'as' and accessed via '{dinfo.Node}' before any null guard."
                        );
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

            // Check dereference BEFORE null check
            foreach (var (vname, chkPos) in firstNullCheckPos)
            {
                if (reassignedVars.Contains(vname)) continue;
                if (firstDerefPos.TryGetValue(vname, out var dinfo) && dinfo.Pos < chkPos)
                {
                    derefBeforeNullCheck++;
                    AddFinding(
                        "CS_DEREF_BEFORE_NULL_CHECK",
                        "NULL_DEREFERENCE",
                        "MEDIUM",
                        dinfo.Node,
                        $"'{vname}' is dereferenced before a subsequent null check in the same method.",
                        $"'{dinfo.Node}' dereferences '{vname}' at line {dinfo.Line} prior to null check."
                    );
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
                    m.Parent is not ConditionalAccessExpressionSyntax &&
                    m.Expression is IdentifierNameSyntax mid && mid.Identifier.Text == nullTestedVar);
                bool reassignedInside = ifs.Statement.DescendantNodes().OfType<AssignmentExpressionSyntax>().Any(a =>
                    a.Left is IdentifierNameSyntax lid && lid.Identifier.Text == nullTestedVar);
                if (derefInside && !reassignedInside)
                {
                    derefInNullBranch++;
                    AddFinding(
                        "CS_DEREF_IN_NULL_BRANCH",
                        "NULL_DEREFERENCE",
                        "HIGH",
                        ifs,
                        $"'{nullTestedVar}' is dereferenced inside branch where '{nullTestedVar} == null'.",
                        $"Inside 'if ({ifs.Condition})', variable '{nullTestedVar}' is known null yet dereferenced."
                    );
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
                    AddFinding(
                        "CS_LOCAL_RESOURCE_LEAK",
                        "RESOURCE_LEAK",
                        "HIGH",
                        info.Node,
                        $"Local disposable '{vname}' ({info.TypeName}) is neither wrapped in 'using', disposed, nor returned/stored.",
                        $"Local IDisposable '{vname}' of type '{info.TypeName}' declared at line {info.Line} is never disposed or transferred."
                    );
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
                        AddFinding(
                            "CS_OFF_BY_ONE_LOOP_BOUND",
                            "BOUNDARY_OR_INDEX_ERROR",
                            "HIGH",
                            forStmt,
                            $"Loop condition '{idxVar.Identifier.Text} <= {arrVar.Identifier.Text}.{lenMa.Name.Identifier.Text}' indexes '{arrVar.Identifier.Text}[{idxVar.Identifier.Text}]'.",
                            $"Upper bound '<=' permits index equal to '.{lenMa.Name.Identifier.Text}', causing out-of-range indexing."
                        );
                    }
                }
            }

            // Catch block checks: empty catch, throw ex, catch without throw/call
            foreach (var cc in bodyOrExpr.DescendantNodes().OfType<CatchClauseSyntax>())
            {
                if (cc.Block.Statements.Count == 0)
                {
                    emptyCatchBlock++;
                    AddFinding(
                        "CS_EMPTY_CATCH_BLOCK",
                        "EXCEPTION_HANDLING",
                        "MEDIUM",
                        cc,
                        "Empty catch block silently swallows exceptions.",
                        $"Catch clause '{cc.Declaration?.ToString() ?? "catch"}' has zero statements."
                    );
                }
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
                        {
                            throwExClobber++;
                            AddFinding(
                                "CS_THROW_EX_CLOBBER",
                                "EXCEPTION_HANDLING",
                                "MEDIUM",
                                th,
                                $"'throw {exName};' resets the original exception stack trace; use 'throw;'.",
                                $"Explicitly rethrowing caught exception variable '{exName}' at line {LineOf(th)}."
                            );
                        }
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
                {
                    asyncVoidNonHandler++;
                    AddFinding(
                        "CS_ASYNC_VOID_NON_HANDLER",
                        "ASYNC_CONCURRENCY_DEFECT",
                        "MEDIUM",
                        mdecl,
                        $"Async void method '{mdecl.Identifier.Text}' cannot be awaited and crashes process on unhandled exception.",
                        $"Non-event-handler method '{mdecl.Identifier.Text}' returns 'async void' instead of 'async Task'."
                    );
                }
            }

            // Unsafe lock target
            foreach (var lk in bodyOrExpr.DescendantNodes().OfType<LockStatementSyntax>())
            {
                var expr = UnwrapParens(lk.Expression);
                if (expr is ThisExpressionSyntax or TypeOfExpressionSyntax ||
                    expr.IsKind(SyntaxKind.StringLiteralExpression))
                {
                    unsafeLockTarget++;
                    AddFinding(
                        "CS_UNSAFE_LOCK_TARGET",
                        "ASYNC_CONCURRENCY_DEFECT",
                        "HIGH",
                        lk,
                        $"Locking on '{expr}' creates public/interned deadlock risk.",
                        $"Lock statement synchronizes on weak-identity target '{expr}' instead of a private dedicated lock object."
                    );
                }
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

    private static string? GetDisposableAllocationType(ExpressionSyntax expr, SemanticModel? semanticModel)
    {
        if (expr is ObjectCreationExpressionSyntax oc)
        {
            string shortName = ShortType(oc.Type.ToString());
            if (DfgExtractor.IsDisposableTypeName(shortName))
                return shortName;
            if (semanticModel != null)
            {
                var t = semanticModel.GetTypeInfo(oc).Type;
                if (SemanticExtractor.IsDisposableSymbol(t))
                    return t?.Name ?? shortName;
            }
            return null;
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

    private static string NormalizeBranchCode(StatementSyntax stmt)
    {
        if (stmt is BlockSyntax blk)
            return string.Join(" ", blk.Statements.Select(s => s.ToString().Trim()));
        return stmt.ToString().Trim();
    }
}
