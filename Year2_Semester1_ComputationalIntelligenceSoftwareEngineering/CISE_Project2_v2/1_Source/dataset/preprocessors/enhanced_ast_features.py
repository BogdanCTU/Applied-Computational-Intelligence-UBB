"""Enhanced Tree-Sitter C# AST, variable-scoped dataflow, control-flow, and sequence features."""

from __future__ import annotations

from functools import lru_cache
import re
from typing import Dict, List, Sequence, Set, Tuple

import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin

from dataset.preprocessors.ast_features import (
    _DISPOSABLE_TYPE_RE,
    _NULLABLE_METHOD_RE,
    AST_FEATURE_NAMES,
    _extract_type_name,
    _has_ancestor_type,
    _node_text,
    extract_csharp_ast_features,
)
from dataset.preprocessors.csharp_parser import (
    _TOP_LEVEL_DECL_RE,
    _count_ast_nodes,
    _make_parser,
    clean_raw_code,
)


_FACTORY_DISPOSABLE_RE = re.compile(
    r"\b(?:File\.(?:Open|OpenRead|OpenWrite|OpenText|Create|CreateText|AppendText)|"
    r"ExecuteReader(?:Async)?|CreateCommand|GetResponse(?:Async)?|GetResponseStream|"
    r"GetStream(?:Async)?|ReadAsStream(?:Async)?|OpenRead(?:Async)?|OpenWrite|"
    r"CreateEncryptor|CreateDecryptor|BeginTransaction|OpenSession|CreateClient|"
    r"GetConnection|CreateScope|BeginScope)\s*\("
)

_BOUNDS_CHECK_RE = re.compile(
    r"(?:\.(?:Length|Count)\b\s*(?:>|>=|<|<=|==|!=)|"
    r"(?:<|<=|>|>=|==|!=)\s*\w+\.(?:Length|Count)\b|"
    r"\b(?:ArgumentOutOfRangeException|IndexOutOfRangeException|\.Any\s*\())"
)

_ZERO_GUARD_RE = re.compile(
    r"(?:==|!=|>|>=|<|<=)\s*0\b|\b0\s*(?:==|!=|>|>=|<|<=)|\bDivideByZeroException\b"
)

_BLOCKING_ASYNC_RE = re.compile(r"\.\s*(?:Wait\s*\(|Result\b|GetAwaiter\s*\(\s*\)\s*\.GetResult\s*\()")
_CONFIGURE_AWAIT_RE = re.compile(r"\.ConfigureAwait\s*\(")
_MONITOR_ENTER_RE = re.compile(r"\bMonitor\.Enter\s*\(")
_MONITOR_EXIT_RE = re.compile(r"\bMonitor\.Exit\s*\(")
_WEAK_CRYPTO_RE = re.compile(r"\b(?:MD5|SHA1|DES|RC2|TripleDES|RNGCryptoServiceProvider|new\s+Random)\b")
_PROCESS_START_RE = re.compile(r"\bProcess\.Start\b|\bProcessStartInfo\b")
_XML_UNSAFE_RE = re.compile(r"\b(?:XmlDocument|XmlTextReader|XPathDocument|DtdProcessing\.Parse)\b")
_NEW_REGEX_RE = re.compile(r"\bnew\s+Regex\s*\(|Regex\.(?:Match|IsMatch|Replace|Split)\s*\(")
_REGEX_TIMEOUT_RE = re.compile(r"matchTimeout|TimeSpan\.From")

_EXT_DISPOSABLE_RE = re.compile(
    r"\bnew\s+(?:[A-Za-z_]\w*\.)*(?:"
    r"RNGCryptoServiceProvider|RandomNumberGenerator|SHA1|SHA256|SHA384|SHA512|MD5|HMAC\w*|"
    r"Aes\w*|Rijndael\w*|DESCryptoServiceProvider|TripleDES\w*|RSACryptoServiceProvider|Rfc2898DeriveBytes|"
    r"X509Certificate2|Graphics|Bitmap|Image|Pen|SolidBrush|Font|Brush|Icon|Region|RegistryKey|"
    r"ManualResetEvent\w*|AutoResetEvent|EventWaitHandle|CountdownEvent|Barrier|Mutex|ReaderWriterLock\w*|"
    r"Timer|CancellationTokenSource|Process|TcpClient|UdpClient|Socket|NetworkStream|SslStream|"
    r"ZipArchive|GZipStream|DeflateStream|BrotliStream|CryptoStream|BufferedStream|"
    r"StringReader|StringWriter|TextReader|TextWriter|StreamWriter|StreamReader|FileStream|MemoryStream|"
    r"BinaryReader|BinaryWriter|XmlReader|XmlWriter|XmlTextReader|XmlTextWriter|"
    r"SqlConnection|SqlCommand|SqlDataReader|SqlTransaction|DbConnection|DbCommand|DbDataReader|DbTransaction|"
    r"OdbcConnection|OleDbConnection|NpgsqlConnection|MySqlConnection|SqliteConnection|SQLiteConnection|"
    r"TransactionScope|ServiceController|PerformanceCounter|FileSystemWatcher|SerialPort|"
    r"HttpClient|WebClient|HttpRequestMessage|HttpResponseMessage|WebResponse|HttpWebResponse|SemaphoreSlim|JsonDocument"
    r")\b"
)
_EXT_USING_LINE_RE = re.compile(r"\b(?:await\s+)?using\s*(?:\(|var\b|[A-Za-z_])")
_DISPOSE_METHOD_SIG_RE = re.compile(r"\bvoid\s+Dispose\s*\(")
_NULL_SRC_VAR_RE = re.compile(
    r"\b(?:var|[A-Za-z_]\w*(?:<[^>]+>)?\??)\s+([A-Za-z_]\w*)\s*=\s*[^;]*(?:"
    r"\bas\s+[A-Za-z_]|FirstOrDefault|SingleOrDefault|LastOrDefault|Find\w*\(|"
    r"TryGetValue|GetAttribute|GetProperty|GetValue|GetElement|Parent|Root|Owner)[^;]*;"
)
_AWAIT_STMT_RE = re.compile(r"\bawait\s+[^;]+;")
_SIG_PARAM_RE = re.compile(r"\(([^)]{1,300})\)")
_SKIP_VAL_TYPES = frozenset(
    {
        "int", "long", "bool", "double", "float", "decimal", "byte", "char", "short",
        "uint", "ulong", "sbyte", "ushort", "Guid", "DateTime", "TimeSpan", "CancellationToken",
    }
)

_CONTROL_NESTING_NODES = {
    "if_statement",
    "for_statement",
    "foreach_statement",
    "while_statement",
    "do_statement",
    "switch_statement",
    "try_statement",
    "using_statement",
    "lock_statement",
}

_LOOP_NODES = {"for_statement", "foreach_statement", "while_statement", "do_statement"}

_CLASS_TYPES = {
    "class_declaration",
    "struct_declaration",
    "record_declaration",
    "interface_declaration",
}

_PRIMITIVE_OR_VALUE_TYPES = {
    "int",
    "long",
    "short",
    "byte",
    "sbyte",
    "uint",
    "ulong",
    "ushort",
    "float",
    "double",
    "decimal",
    "bool",
    "char",
    "void",
    "datetime",
    "timespan",
    "guid",
    "cancellationtoken",
}


def _parse_csharp_tree(cleaned: str):
    parser = _make_parser()
    raw_bytes = cleaned.encode("utf-8", errors="replace")
    tree = parser.parse(raw_bytes)
    err_count, _ = _count_ast_nodes(tree.root_node)
    wrapped = False
    if (tree.root_node.has_error or err_count > 0) and not _TOP_LEVEL_DECL_RE.search(cleaned):
        wrapped_code = f"class __Wrapper__\n{{\n{cleaned}\n}}\n"
        w_bytes = wrapped_code.encode("utf-8", errors="replace")
        w_tree = parser.parse(w_bytes)
        w_err, _ = _count_ast_nodes(w_tree.root_node)
        if w_err < err_count or (w_err == 0 and err_count > 0):
            tree = w_tree
            raw_bytes = w_bytes
            wrapped = True
    return tree, raw_bytes, wrapped


def _var_has_null_guard_before(var_name: str, stmt_byte_start: int, text_before: str) -> bool:
    """Check whether variable `var_name` appears in a null guard prior to a byte offset."""
    if not var_name or not text_before:
        return False
    esc = re.escape(var_name)
    guard_pat = re.compile(
        rf"(?:"
        rf"\b{esc}\s*(?:==|!=|\bis\b)\s*(?:not\s+)?null\b|"
        rf"\bnull\s*(?:==|!=)\s*{esc}\b|"
        rf"\b{esc}\s*(?:\?\.|\?\?)|"
        rf"(?:IsNullOrEmpty|IsNullOrWhiteSpace|ThrowIfNull)\s*\([^)]*\b{esc}\b"
        rf")"
    )
    return bool(guard_pat.search(text_before))


def extract_enhanced_csharp_features(code: str) -> Dict[str, float]:
    """Extract 45 base AST features + 40 enhanced variable/dataflow/control-flow features."""
    return dict(_extract_enhanced_csharp_features_cached("" if code is None else str(code)))


@lru_cache(maxsize=8192)
def _extract_enhanced_csharp_features_cached(code: str) -> Dict[str, float]:
    base = extract_csharp_ast_features(code)
    cleaned = clean_raw_code(code)
    if not cleaned:
        out = {name: 0.0 for name in ENHANCED_AST_FEATURE_NAMES}
        out.update(base)
        return out

    tree, raw_bytes, _ = _parse_csharp_tree(cleaned)
    source_text = raw_bytes.decode("utf-8", errors="replace")

    max_nesting_depth = 0
    early_return_count = 0
    loop_count = 0
    nested_loop_count = 0
    index_access_count = 0
    division_count = 0
    explicit_cast_count = 0
    uninitialized_local_decl_count = 0

    catch_generic_exception_count = 0
    catch_with_rethrow_or_log_count = 0
    swallowed_exception_count = 0
    throw_ex_stacktrace_loss_count = 0
    async_void_count = 0
    unsafe_or_fixed_block_count = 0

    # Resource ownership tracking
    factory_disposable_creations = 0
    managed_factory_disposables = 0
    disposable_returned_count = 0
    disposable_assigned_to_field_count = 0
    disposable_disposed_in_finally_count = 0
    disposable_disposed_outside_finally_count = 0
    disposable_vars_first_byte: Dict[str, int] = {}
    disposed_vars_last_byte: Dict[str, int] = {}
    return_stmt_bytes: List[int] = []
    field_names: Set[str] = set()

    # Nullable variable dataflow tracking
    nullable_vars_decl_byte: Dict[str, int] = {}
    param_ref_vars_decl_byte: Dict[str, int] = {}
    deref_positions_by_var: Dict[str, List[int]] = {}

    # Iterative traversal carrying nesting depths
    stack: List[Tuple[object, int, int]] = [(tree.root_node, 0, 0)]
    while stack:
        node, ctrl_depth, loop_depth = stack.pop()
        ntype = node.type

        next_ctrl = ctrl_depth + (1 if ntype in _CONTROL_NESTING_NODES else 0)
        next_loop = loop_depth + (1 if ntype in _LOOP_NODES else 0)
        if next_ctrl > max_nesting_depth:
            max_nesting_depth = next_ctrl
        if ntype in _LOOP_NODES:
            loop_count += 1
            if loop_depth >= 1:
                nested_loop_count += 1

        if ntype == "field_declaration":
            for c in node.children:
                if c.type == "variable_declaration":
                    for vc in c.children:
                        if vc.type == "variable_declarator":
                            nm = vc.child_by_field_name("name")
                            if nm is not None:
                                field_names.add(_node_text(nm, raw_bytes).strip())

        elif ntype in {"method_declaration", "local_function_statement"}:
            head_txt = _node_text(node, raw_bytes).split("{", 1)[0]
            if re.search(r"\basync\s+void\b", head_txt):
                async_void_count += 1

        elif ntype == "parameter":
            ptype = _extract_type_name(node.child_by_field_name("type"), raw_bytes).lower()
            pname_n = node.child_by_field_name("name")
            pname = _node_text(pname_n, raw_bytes).strip() if pname_n is not None else ""
            if pname and ptype and ptype not in _PRIMITIVE_OR_VALUE_TYPES and not _node_text(node, raw_bytes).strip().endswith("?"):
                param_ref_vars_decl_byte.setdefault(pname, node.start_byte)
            if ptype.endswith("?") or _node_text(node, raw_bytes).strip().startswith("?") or "?" in _node_text(node.child_by_field_name("type") or node, raw_bytes):
                if pname:
                    nullable_vars_decl_byte.setdefault(pname, node.start_byte)

        elif ntype == "return_statement":
            return_stmt_bytes.append(node.start_byte)
            if ctrl_depth >= 1:
                early_return_count += 1

        elif ntype == "element_access_expression":
            index_access_count += 1

        elif ntype == "binary_expression":
            op_node = node.child_by_field_name("operator")
            op_s = _node_text(op_node, raw_bytes) if op_node is not None else ""
            if op_s in {"/", "%"}:
                division_count += 1

        elif ntype == "cast_expression":
            explicit_cast_count += 1

        elif ntype in {"unsafe_statement", "fixed_statement"}:
            unsafe_or_fixed_block_count += 1

        elif ntype == "local_declaration_statement":
            txt_l = _node_text(node, raw_bytes).lstrip()
            is_using_decl = txt_l.startswith(("using ", "await using "))
            for c in node.children:
                if c.type == "variable_declaration":
                    decl_type = _extract_type_name(c.child_by_field_name("type"), raw_bytes)
                    for vc in c.children:
                        if vc.type != "variable_declarator":
                            continue
                        nm_n = vc.child_by_field_name("name")
                        vname = _node_text(nm_n, raw_bytes).strip() if nm_n is not None else ""
                        rhs = ""
                        has_init = False
                        eq_clause = next((sub for sub in vc.children if sub.type == "equals_value_clause"), None)
                        if eq_clause is not None:
                            has_init = True
                            rhs = _node_text(eq_clause, raw_bytes)[1:].strip()
                        else:
                            # tree-sitter-c-sharp >=0.23 flattens '=' and initializer directly under variable_declarator
                            eq_idx = next((idx for idx, sub in enumerate(vc.children) if sub.type == "="), None)
                            if eq_idx is not None and eq_idx + 1 < len(vc.children):
                                has_init = True
                                rhs = _node_text(vc.children[eq_idx + 1], raw_bytes).strip()
                        if not has_init:
                            if "out " not in txt_l:
                                uninitialized_local_decl_count += 1
                            continue
                        if rhs == "null" or rhs == "default" or rhs.startswith("default(") or " as " in rhs or _NULLABLE_METHOD_RE.search("." + rhs if not rhs.startswith(".") else rhs) or _NULLABLE_METHOD_RE.search(rhs):
                            if vname:
                                nullable_vars_decl_byte.setdefault(vname, node.start_byte)

                        is_disp = bool(
                            (_DISPOSABLE_TYPE_RE.search(decl_type) if decl_type else False)
                            or _FACTORY_DISPOSABLE_RE.search(rhs)
                            or ("new " in rhs and _DISPOSABLE_TYPE_RE.search(rhs.split("(", 1)[0]))
                        )
                        if _FACTORY_DISPOSABLE_RE.search(rhs):
                            factory_disposable_creations += 1
                            if is_using_decl or _has_ancestor_type(node, {"using_statement"}):
                                managed_factory_disposables += 1
                        if is_disp and vname and not is_using_decl and not _has_ancestor_type(node, {"using_statement"}):
                            disposable_vars_first_byte.setdefault(vname, node.start_byte)

        elif ntype == "assignment_expression":
            left_n = node.child_by_field_name("left")
            right_n = node.child_by_field_name("right")
            lhs_txt = _node_text(left_n, raw_bytes).strip() if left_n is not None else ""
            rhs_txt = _node_text(right_n, raw_bytes).strip() if right_n is not None else ""
            if _FACTORY_DISPOSABLE_RE.search(rhs_txt) or ("new " in rhs_txt and _DISPOSABLE_TYPE_RE.search(rhs_txt.split("(", 1)[0])):
                if lhs_txt in field_names or lhs_txt.startswith("this.") or lhs_txt.startswith("_"):
                    disposable_assigned_to_field_count += 1
                elif lhs_txt and not _has_ancestor_type(node, {"using_statement"}):
                    disposable_vars_first_byte.setdefault(lhs_txt, node.start_byte)
            if rhs_txt in {"null", "default"} or " as " in rhs_txt or _NULLABLE_METHOD_RE.search(rhs_txt):
                if lhs_txt:
                    nullable_vars_decl_byte.setdefault(lhs_txt, node.start_byte)

        elif ntype == "object_creation_expression":
            tname = _extract_type_name(node.child_by_field_name("type"), raw_bytes)
            if tname and _DISPOSABLE_TYPE_RE.search(tname):
                if _has_ancestor_type(node, {"return_statement", "arrow_expression_clause"}):
                    disposable_returned_count += 1

        elif ntype == "invocation_expression":
            func_n = node.child_by_field_name("function")
            if func_n is not None and func_n.type == "member_access_expression":
                mname_n = func_n.child_by_field_name("name")
                expr_n = func_n.child_by_field_name("expression")
                mname = _node_text(mname_n, raw_bytes) if mname_n is not None else ""
                expr_txt = _node_text(expr_n, raw_bytes).strip() if expr_n is not None else ""
                if mname in {"Dispose", "Close", "DisposeAsync"} and expr_txt:
                    disposed_vars_last_byte[expr_txt] = max(
                        disposed_vars_last_byte.get(expr_txt, 0), node.start_byte
                    )
                    if _has_ancestor_type(node, {"finally_clause", "using_statement"}):
                        disposable_disposed_in_finally_count += 1
                    else:
                        disposable_disposed_outside_finally_count += 1

        elif ntype == "member_access_expression":
            expr_n = node.child_by_field_name("expression")
            if expr_n is not None and expr_n.type == "identifier":
                vname = _node_text(expr_n, raw_bytes).strip()
                if vname:
                    deref_positions_by_var.setdefault(vname, []).append(node.start_byte)

        elif ntype == "catch_clause":
            catch_txt = _node_text(node, raw_bytes)
            if re.match(r"catch\s*(?:\(\s*Exception\b|\{)", catch_txt.strip()):
                catch_generic_exception_count += 1
            block_n = next((c for c in node.children if c.type == "block"), None)
            if block_n is not None:
                if block_n.named_child_count == 0:
                    swallowed_exception_count += 1
                else:
                    btxt = _node_text(block_n, raw_bytes)
                    has_throw_or_log = bool(
                        re.search(r"\bthrow\b|\bLog(?:Error|Warning|Critical|Exception|Debug|Info)\b|_logger\.", btxt, re.IGNORECASE)
                    )
                    if has_throw_or_log:
                        catch_with_rethrow_or_log_count += 1
                    else:
                        swallowed_exception_count += 1
                    if re.search(r"\bthrow\s+[A-Za-z_][A-Za-z0-9_]*\s*;", btxt):
                        throw_ex_stacktrace_loss_count += 1

        for child in reversed(node.children):
            stack.append((child, next_ctrl, next_loop))

    # Resolve return ownership & early return before dispose
    early_return_before_dispose_count = 0
    strict_unmanaged_disposable_count = 0
    for vname, alloc_pos in disposable_vars_first_byte.items():
        if re.search(rf"\breturn\s+{re.escape(vname)}\b", source_text):
            disposable_returned_count += 1
            continue
        disp_pos = disposed_vars_last_byte.get(vname)
        if disp_pos is None:
            strict_unmanaged_disposable_count += 1
        else:
            if any(alloc_pos < rpos < disp_pos for rpos in return_stmt_bytes):
                early_return_before_dispose_count += 1

    # Add un-assigned new disposable creations counted by base extractor when not managed
    total_disp = max(base["disposable_creations"] + factory_disposable_creations, float(len(disposable_vars_first_byte)))
    total_managed = base["managed_disposable_creations"] + float(managed_factory_disposables)
    strict_unmanaged = max(
        float(strict_unmanaged_disposable_count),
        max(0.0, total_disp - total_managed - float(disposable_returned_count) - float(disposable_assigned_to_field_count)),
    )
    strict_unmanaged_ratio = strict_unmanaged / (1.0 + total_disp)
    managed_disposable_ratio = total_managed / (1.0 + total_disp)
    using_coverage_ratio = (
        base["using_statements"] + base["using_local_decls"] + base["dispose_or_close_calls"]
    ) / (1.0 + total_disp)

    # Scoped nullability dataflow metrics
    nullable_vars_guarded = 0
    nullable_vars_unguarded_deref = 0
    for vname, decl_pos in nullable_vars_decl_byte.items():
        derefs = [p for p in deref_positions_by_var.get(vname, []) if p > decl_pos]
        if not derefs:
            continue
        first_deref = min(derefs)
        window = raw_bytes[decl_pos:first_deref].decode("utf-8", errors="replace")
        if _var_has_null_guard_before(vname, first_deref, window):
            nullable_vars_guarded += 1
        else:
            nullable_vars_unguarded_deref += 1

    param_guarded = 0
    param_unguarded_deref = 0
    for vname, decl_pos in param_ref_vars_decl_byte.items():
        derefs = [p for p in deref_positions_by_var.get(vname, []) if p > decl_pos]
        if not derefs:
            continue
        first_deref = min(derefs)
        window = raw_bytes[decl_pos:first_deref].decode("utf-8", errors="replace")
        if _var_has_null_guard_before(vname, first_deref, window):
            param_guarded += 1
        else:
            param_unguarded_deref += 1

    nullable_unguarded_ratio = nullable_vars_unguarded_deref / (1.0 + nullable_vars_guarded + nullable_vars_unguarded_deref)
    param_guard_ratio = param_guarded / (1.0 + param_guarded + param_unguarded_deref)

    bounds_check_count = len(_BOUNDS_CHECK_RE.findall(cleaned))
    unguarded_index_ratio = index_access_count / (1.0 + bounds_check_count)
    zero_guard_count = len(_ZERO_GUARD_RE.findall(cleaned))
    unguarded_div_ratio = division_count / (1.0 + zero_guard_count)
    blocking_async_call_count = len(_BLOCKING_ASYNC_RE.findall(cleaned))
    configure_await_count = len(_CONFIGURE_AWAIT_RE.findall(cleaned))
    monitor_enter_count = len(_MONITOR_ENTER_RE.findall(cleaned))
    monitor_exit_count = len(_MONITOR_EXIT_RE.findall(cleaned))
    unbalanced_monitor_count = abs(monitor_enter_count - monitor_exit_count)
    regex_calls = len(_NEW_REGEX_RE.findall(cleaned))
    regex_without_timeout_count = max(0, regex_calls - len(_REGEX_TIMEOUT_RE.findall(cleaned)))
    unguarded_deref_per_nullable = nullable_vars_unguarded_deref / (1.0 + float(len(nullable_vars_decl_byte)))
    catch_without_handling_ratio = swallowed_exception_count / (1.0 + base["catch_clauses"])
    weak_crypto_signals = float(len(_WEAK_CRYPTO_RE.findall(cleaned)))
    process_start_signals = float(len(_PROCESS_START_RE.findall(cleaned)))
    xml_unsafe_signals = float(len(_XML_UNSAFE_RE.findall(cleaned)))
    risky_api_without_guard_ratio = (
        base["sql_dynamic_concat_signals"] + base["file_io_signals"] + process_start_signals + xml_unsafe_signals
    ) / (1.0 + base["try_statements"] + base["null_checks"] + float(bounds_check_count))
    null_guards_per_branch = (
        base["null_checks"] + base["conditional_access_count"] + base["coalesce_count"]
    ) / (1.0 + base["branch_count"])

    # Additional C# variable-scoped nullability, resource disposal, and async checks
    ext_lines = cleaned.splitlines()
    ext_disp_creations = float(len(_EXT_DISPOSABLE_RE.findall(cleaned)))
    ext_using_disp = float(
        sum(1 for ln in ext_lines if _EXT_DISPOSABLE_RE.search(ln) and _EXT_USING_LINE_RE.search(ln))
    )
    ext_unmanaged_disp = max(0.0, ext_disp_creations - ext_using_disp)
    ext_unmanaged_ratio = ext_unmanaged_disp / max(1.0, ext_disp_creations)
    ext_has_dispose_call = ".Dispose(" in cleaned or ".Close(" in cleaned
    ext_unmanaged_no_dispose = 1.0 if (ext_unmanaged_disp > 0.0 and not ext_has_dispose_call) else 0.0
    is_dispose_method_flag = 1.0 if _DISPOSE_METHOD_SIG_RE.search(cleaned) else 0.0

    unguarded_null_src_vars = 0.0
    guarded_null_src_vars = 0.0
    for m_ns in _NULL_SRC_VAR_RE.finditer(cleaned):
        vname = m_ns.group(1)
        rest = cleaned[m_ns.end():]
        deref = bool(re.search(rf"\b{re.escape(vname)}\s*\.", rest))
        guarded = bool(
            re.search(
                rf"\b{re.escape(vname)}\s*(?:==|!=)\s*null|\b{re.escape(vname)}\s+is\s+(?:not\s+)?null|"
                rf"\b{re.escape(vname)}\s*\?\.|\b{re.escape(vname)}\s*\?\?|"
                rf"IsNullOr(?:Empty|WhiteSpace)\s*\(\s*{re.escape(vname)}\b",
                rest,
            )
        )
        if deref and not guarded:
            unguarded_null_src_vars += 1.0
        elif guarded:
            guarded_null_src_vars += 1.0
    unguarded_null_src_ratio = unguarded_null_src_vars / max(1.0, unguarded_null_src_vars + guarded_null_src_vars)

    await_stmts = _AWAIT_STMT_RE.findall(cleaned)
    await_without_configure_await = float(sum(1 for a in await_stmts if "ConfigureAwait" not in a))

    unguarded_ref_param_deref = 0.0
    guarded_ref_param_deref = 0.0
    m_sig = _SIG_PARAM_RE.search(cleaned)
    if m_sig:
        body_after_sig = cleaned[m_sig.end():]
        for part in m_sig.group(1).split(","):
            toks = part.strip().split()
            if len(toks) >= 2:
                ptype = toks[-2]
                pname = re.sub(r"[^A-Za-z0-9_]", "", toks[-1])
                if pname and ptype not in _SKIP_VAL_TYPES:
                    deref = bool(re.search(rf"\b{re.escape(pname)}\s*\.", body_after_sig))
                    guarded = bool(
                        re.search(
                            rf"\b{re.escape(pname)}\s*(?:==|!=)\s*null|\b{re.escape(pname)}\s+is\s+(?:not\s+)?null|"
                            rf"\b{re.escape(pname)}\s*\?\.|\b{re.escape(pname)}\s*\?\?|ArgumentNullException|"
                            rf"ThrowIfNull\s*\(\s*{re.escape(pname)}|IsNullOr(?:Empty|WhiteSpace)\s*\(\s*{re.escape(pname)}",
                            body_after_sig,
                        )
                    )
                    if deref and not guarded:
                        unguarded_ref_param_deref += 1.0
                    elif guarded:
                        guarded_ref_param_deref += 1.0
    unguarded_ref_param_ratio = unguarded_ref_param_deref / max(
        1.0, unguarded_ref_param_deref + guarded_ref_param_deref
    )

    enhanced: Dict[str, float] = {
        **base,
        "factory_disposable_creations": float(factory_disposable_creations),
        "disposable_returned_count": float(disposable_returned_count),
        "disposable_assigned_to_field_count": float(disposable_assigned_to_field_count),
        "disposable_disposed_in_finally_count": float(disposable_disposed_in_finally_count),
        "disposable_disposed_outside_finally_count": float(disposable_disposed_outside_finally_count),
        "early_return_before_dispose_count": float(early_return_before_dispose_count),
        "strict_unmanaged_disposable_count": float(strict_unmanaged),
        "strict_unmanaged_disposable_ratio": float(round(strict_unmanaged_ratio, 6)),
        "managed_disposable_ratio": float(round(managed_disposable_ratio, 6)),
        "using_coverage_ratio": float(round(using_coverage_ratio, 6)),
        "nullable_vars_declared": float(len(nullable_vars_decl_byte)),
        "nullable_vars_guarded": float(nullable_vars_guarded),
        "nullable_vars_unguarded_deref": float(nullable_vars_unguarded_deref),
        "nullable_unguarded_deref_ratio": float(round(nullable_unguarded_ratio, 6)),
        "unguarded_deref_per_nullable": float(round(unguarded_deref_per_nullable, 6)),
        "param_vars_unguarded_deref": float(param_unguarded_deref),
        "param_null_guard_ratio": float(round(param_guard_ratio, 6)),
        "null_guards_per_branch": float(round(null_guards_per_branch, 6)),
        "max_nesting_depth": float(max_nesting_depth),
        "early_return_count": float(early_return_count),
        "loop_count": float(loop_count),
        "nested_loop_count": float(nested_loop_count),
        "index_access_count": float(index_access_count),
        "bounds_check_count": float(bounds_check_count),
        "unguarded_index_access_ratio": float(round(unguarded_index_ratio, 6)),
        "division_count": float(division_count),
        "zero_guard_count": float(zero_guard_count),
        "unguarded_division_ratio": float(round(unguarded_div_ratio, 6)),
        "explicit_cast_count": float(explicit_cast_count),
        "uninitialized_local_decl_count": float(uninitialized_local_decl_count),
        "catch_generic_exception_count": float(catch_generic_exception_count),
        "catch_with_rethrow_or_log_count": float(catch_with_rethrow_or_log_count),
        "swallowed_exception_count": float(swallowed_exception_count),
        "catch_without_handling_ratio": float(round(catch_without_handling_ratio, 6)),
        "throw_ex_stacktrace_loss_count": float(throw_ex_stacktrace_loss_count),
        "async_void_count": float(async_void_count),
        "blocking_async_call_count": float(blocking_async_call_count),
        "configure_await_count": float(configure_await_count),
        "monitor_enter_count": float(monitor_enter_count),
        "monitor_exit_count": float(monitor_exit_count),
        "unbalanced_monitor_count": float(unbalanced_monitor_count),
        "unsafe_or_fixed_block_count": float(unsafe_or_fixed_block_count),
        "regex_without_timeout_count": float(regex_without_timeout_count),
        "weak_crypto_signals": weak_crypto_signals,
        "process_start_signals": process_start_signals,
        "xml_unsafe_signals": xml_unsafe_signals,
        "risky_api_without_guard_ratio": float(round(risky_api_without_guard_ratio, 6)),
        "ext_disposable_creations": ext_disp_creations,
        "ext_using_disposables": ext_using_disp,
        "ext_unmanaged_disposables": ext_unmanaged_disp,
        "ext_unmanaged_disposable_ratio": float(round(ext_unmanaged_ratio, 6)),
        "ext_unmanaged_without_dispose_flag": ext_unmanaged_no_dispose,
        "is_dispose_method_flag": is_dispose_method_flag,
        "unguarded_null_src_vars": unguarded_null_src_vars,
        "guarded_null_src_vars": guarded_null_src_vars,
        "unguarded_null_src_ratio": float(round(unguarded_null_src_ratio, 6)),
        "await_without_configure_await_count": await_without_configure_await,
        "unguarded_ref_param_deref": unguarded_ref_param_deref,
        "guarded_ref_param_deref": guarded_ref_param_deref,
        "unguarded_ref_param_ratio": float(round(unguarded_ref_param_ratio, 6)),
    }
    return enhanced


NEW_ENHANCED_FEATURE_NAMES: List[str] = [
    "factory_disposable_creations",
    "disposable_returned_count",
    "disposable_assigned_to_field_count",
    "disposable_disposed_in_finally_count",
    "disposable_disposed_outside_finally_count",
    "early_return_before_dispose_count",
    "strict_unmanaged_disposable_count",
    "strict_unmanaged_disposable_ratio",
    "managed_disposable_ratio",
    "using_coverage_ratio",
    "nullable_vars_declared",
    "nullable_vars_guarded",
    "nullable_vars_unguarded_deref",
    "nullable_unguarded_deref_ratio",
    "unguarded_deref_per_nullable",
    "param_vars_unguarded_deref",
    "param_null_guard_ratio",
    "null_guards_per_branch",
    "max_nesting_depth",
    "early_return_count",
    "loop_count",
    "nested_loop_count",
    "index_access_count",
    "bounds_check_count",
    "unguarded_index_access_ratio",
    "division_count",
    "zero_guard_count",
    "unguarded_division_ratio",
    "explicit_cast_count",
    "uninitialized_local_decl_count",
    "catch_generic_exception_count",
    "catch_with_rethrow_or_log_count",
    "swallowed_exception_count",
    "catch_without_handling_ratio",
    "throw_ex_stacktrace_loss_count",
    "async_void_count",
    "blocking_async_call_count",
    "configure_await_count",
    "monitor_enter_count",
    "monitor_exit_count",
    "unbalanced_monitor_count",
    "unsafe_or_fixed_block_count",
    "regex_without_timeout_count",
    "weak_crypto_signals",
    "process_start_signals",
    "xml_unsafe_signals",
    "risky_api_without_guard_ratio",
    "ext_disposable_creations",
    "ext_using_disposables",
    "ext_unmanaged_disposables",
    "ext_unmanaged_disposable_ratio",
    "ext_unmanaged_without_dispose_flag",
    "is_dispose_method_flag",
    "unguarded_null_src_vars",
    "guarded_null_src_vars",
    "unguarded_null_src_ratio",
    "await_without_configure_await_count",
    "unguarded_ref_param_deref",
    "guarded_ref_param_deref",
    "unguarded_ref_param_ratio",
]

ENHANCED_AST_FEATURE_NAMES: List[str] = AST_FEATURE_NAMES + NEW_ENHANCED_FEATURE_NAMES


@lru_cache(maxsize=8192)
def extract_ast_node_sequence(code: str, max_tokens: int = 400) -> str:
    """Return pre-order sequence of Tree-Sitter AST node types (no repo identifiers)."""
    cleaned = clean_raw_code(code)
    if not cleaned:
        return ""
    tree, raw_bytes, wrapped = _parse_csharp_tree(cleaned)
    tokens: List[str] = []
    stack = [tree.root_node]
    while stack and len(tokens) < max_tokens:
        node = stack.pop()
        if node.type == "comment":
            continue
        if wrapped and node.type in _CLASS_TYPES:
            nm = node.child_by_field_name("name")
            if nm is not None and _node_text(nm, raw_bytes) == "__Wrapper__":
                for ch in reversed(node.children):
                    stack.append(ch)
                continue
        if node.is_named:
            tokens.append(node.type)
        for ch in reversed(node.children):
            stack.append(ch)
    return " ".join(tokens)


class EnhancedCSharpASTTransformer(BaseEstimator, TransformerMixin):
    """Scikit-learn transformer returning 86 AST + scoped dataflow/control-flow features."""

    def fit(self, X: Sequence[str], y: object = None) -> "EnhancedCSharpASTTransformer":
        return self

    def transform(self, X: Sequence[str]) -> np.ndarray:
        rows = []
        for code in X:
            feats = extract_enhanced_csharp_features(str(code) if code is not None else "")
            rows.append([feats[name] for name in ENHANCED_AST_FEATURE_NAMES])
        return np.asarray(rows, dtype=np.float64)

    def get_feature_names_out(self, input_features: object = None) -> np.ndarray:
        return np.asarray(ENHANCED_AST_FEATURE_NAMES, dtype=object)


class ASTNodeSequenceTransformer(BaseEstimator, TransformerMixin):
    """Scikit-learn transformer converting C# snippets into identifier-free AST node sequences."""

    def fit(self, X: Sequence[str], y: object = None) -> "ASTNodeSequenceTransformer":
        return self

    def transform(self, X: Sequence[str]) -> List[str]:
        return [extract_ast_node_sequence(str(c) if c is not None else "") for c in X]
