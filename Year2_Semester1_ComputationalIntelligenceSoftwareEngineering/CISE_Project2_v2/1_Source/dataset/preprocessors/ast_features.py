"""Tree-sitter C# AST and static-analysis structural feature extractor."""

from __future__ import annotations

from functools import lru_cache
import re
from typing import Dict, List, Sequence, Set

import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin

from dataset.preprocessors.csharp_parser import (
    _TOP_LEVEL_DECL_RE,
    _count_ast_nodes,
    _make_parser,
    clean_raw_code,
)


_DISPOSABLE_TYPE_RE = re.compile(
    r"(Stream|Reader|Writer|Connection|Command|Client|Table|DataSet|Adapter|"
    r"Bitmap|Graphics|Pen|Brush|Font|Icon|Region|Socket|Timer|Mutex|"
    r"Semaphore|SemaphoreSlim|ManualResetEvent|ManualResetEventSlim|AutoResetEvent|"
    r"EventWaitHandle|WaitHandle|CountdownEvent|Barrier|ReaderWriterLock|ReaderWriterLockSlim|"
    r"Process|HashAlgorithm|SymmetricAlgorithm|Crypto|CryptoServiceProvider|ServiceProvider|"
    r"RNGCryptoServiceProvider|RandomNumberGenerator|SHA1|SHA256|SHA384|SHA512|MD5|HMAC\w*|"
    r"Aes|AesManaged|RijndaelManaged|TripleDES\w*|Rfc2898DeriveBytes|"
    r"ZipArchive|Archive|Package|DbContext|Transaction|TransactionScope|"
    r"Session|Channel|Enumerator|Response|Request|Handler|MemoryStream|"
    r"FileStream|StringReader|StringWriter|TextReader|TextWriter|SqlCommand|SqlConnection|SqlDataReader|"
    r"DbConnection|DbCommand|DbDataReader|DbTransaction|OdbcConnection|OleDbConnection|"
    r"NpgsqlConnection|MySqlConnection|SqliteConnection|SQLiteConnection|"
    r"GZipStream|DeflateStream|BrotliStream|BufferedStream|CryptoStream|"
    r"BinaryReader|BinaryWriter|NetworkStream|SslStream|TcpClient|UdpClient|WebClient|"
    r"HttpClient|HttpResponseMessage|HttpRequestMessage|HttpMessageHandler|CancellationTokenSource|"
    r"JsonDocument|RegistryKey|X509Certificate2|MemoryCache|Image|Disposable|"
    r"FileSystemWatcher|ServiceController|PerformanceCounter|SerialPort|"
    r"NamedPipeClientStream|NamedPipeServerStream|MemoryMappedFile|MemoryMappedViewAccessor|SafeHandle)$"
)

_NULLABLE_METHOD_RE = re.compile(
    r"\.(FirstOrDefault|SingleOrDefault|LastOrDefault|ElementAtOrDefault|Find|"
    r"ReadLine|SelectSingleNode|GetAttribute|GetProperty|GetMethod|GetField|"
    r"GetConstructor|RemoveNamedItem|TryGetValue|TryPop|TryDequeue|Peek|"
    r"GetService|GetEnvironmentVariable)\s*\("
)

_NULL_CHECK_RE = re.compile(
    r"==\s*null\b|!=\s*null\b|\bnull\s*==|\bnull\s*!=|\bis\s+null\b|\bis\s+not\s+null\b|"
    r"string\.IsNullOr(?:Empty|WhiteSpace)|ArgumentNullException|ThrowIfNull"
)

_SQL_CONCAT_RE = re.compile(
    r"\b(?:SELECT|INSERT|UPDATE|DELETE)\b[^;\n]*(?:\+|\{\d+\}|\$\")",
    re.IGNORECASE,
)

_SQL_PARAM_RE = re.compile(
    r"\bParameters\.Add(?:WithValue)?\b|\bDynamicParameters\b|\bSqlParameter\b"
)

_TLS_BYPASS_RE = re.compile(
    r"ServerCertificateCustomValidationCallback|ServerCertificateValidationCallback|"
    r"SecurityProtocolType\.Ssl3|SecurityProtocolType\.Tls\b|CheckCertificateRevocationList\s*=\s*false"
)

_UNSAFE_DESER_RE = re.compile(
    r"\bBinaryFormatter\b|\bNetDataContractSerializer\b|\bSoapFormatter\b|\bLosFormatter\b|"
    r"TypeNameHandling\.(?:All|Objects|Auto)"
)

_XSS_RAW_RE = re.compile(r"\bHtml\.Raw\b|\bResponse\.Write\b|\bInnerHtml\b")

_FILE_IO_RE = re.compile(
    r"\bFile\.(?:Open|Read|Write|Create|Delete|Copy|Move)|Path\.Combine\b"
)


def _node_text(node: object, raw_bytes: bytes) -> str:
    return raw_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _extract_type_name(type_node: object, raw_bytes: bytes) -> str:
    if type_node is None:
        return ""
    txt = _node_text(type_node, raw_bytes)
    txt = txt.split("<", 1)[0].strip()
    return txt.split(".")[-1].strip()


def _has_ancestor_type(node: object, target_types: Set[str]) -> bool:
    cur = getattr(node, "parent", None)
    while cur is not None:
        if cur.type in target_types:
            return True
        cur = cur.parent
    return False


def extract_csharp_ast_features(code: str) -> Dict[str, float]:
    """Extract deterministic AST, resource-safety, null-safety, and structural C# features."""
    return dict(_extract_csharp_ast_features_cached("" if code is None else str(code)))


@lru_cache(maxsize=8192)
def _extract_csharp_ast_features_cached(code: str) -> Dict[str, float]:
    cleaned = clean_raw_code(code)
    if not cleaned:
        return {name: 0.0 for name in AST_FEATURE_NAMES}

    parser = _make_parser()
    raw_bytes = cleaned.encode("utf-8", errors="replace")
    tree = parser.parse(raw_bytes)
    err_count, total_count = _count_ast_nodes(tree.root_node)

    wrapped = False
    if (tree.root_node.has_error or err_count > 0) and not _TOP_LEVEL_DECL_RE.search(cleaned):
        wrapped_code = f"class __Wrapper__\n{{\n{cleaned}\n}}\n"
        w_bytes = wrapped_code.encode("utf-8", errors="replace")
        w_tree = parser.parse(w_bytes)
        w_err, w_total = _count_ast_nodes(w_tree.root_node)
        if w_err < err_count or (w_err == 0 and err_count > 0):
            tree = w_tree
            raw_bytes = w_bytes
            err_count = w_err
            total_count = max(1, w_total - 4)
            wrapped = True

    # Walk AST collecting counts and scope-aware resource/null statistics
    max_depth = 0
    using_statements = 0
    using_local_decls = 0
    dispose_or_close_calls = 0
    try_statements = 0
    try_finally_blocks = 0
    catch_clauses = 0
    empty_catch_blocks = 0
    throw_statements = 0
    lock_statements = 0
    branch_count = 0
    method_count = 0
    class_count = 0
    param_count = 0
    local_decl_count = 0
    return_count = 0
    comment_lines = 0

    as_casts = 0
    member_access_count = 0
    chained_member_access_count = 0
    conditional_access_count = 0
    coalesce_count = 0
    out_param_count = 0
    async_await_count = 0

    disposable_creations = 0
    managed_disposable_creations = 0
    disposed_var_names: Set[str] = set()
    assigned_disposable_vars: List[str] = []

    # First collect all variable identifiers that get .Dispose() / .Close() / .DisposeAsync()
    stack: List[tuple[object, int]] = [(tree.root_node, 0)]
    all_nodes: List[tuple[object, int]] = []
    while stack:
        node, depth = stack.pop()
        all_nodes.append((node, depth))
        if depth > max_depth:
            max_depth = depth
        if node.type == "invocation_expression":
            func_node = node.child_by_field_name("function")
            if func_node is not None and func_node.type == "member_access_expression":
                mname_node = func_node.child_by_field_name("name")
                mname = _node_text(mname_node, raw_bytes) if mname_node is not None else ""
                if mname in {"Dispose", "Close", "DisposeAsync"}:
                    dispose_or_close_calls += 1
                    expr_node = func_node.child_by_field_name("expression")
                    if expr_node is not None:
                        disposed_var_names.add(_node_text(expr_node, raw_bytes).strip())
        for child in reversed(node.children):
            stack.append((child, depth + 1))

    for node, _ in all_nodes:
        ntype = node.type
        if ntype == "using_statement":
            using_statements += 1
        elif ntype == "local_declaration_statement":
            local_decl_count += 1
            text_head = _node_text(node, raw_bytes).lstrip()
            if text_head.startswith(("using ", "await using ")):
                using_local_decls += 1
        elif ntype == "try_statement":
            try_statements += 1
            if any(c.type == "finally_clause" for c in node.children):
                try_finally_blocks += 1
        elif ntype == "catch_clause":
            catch_clauses += 1
            for c in node.children:
                if c.type == "block" and c.named_child_count == 0:
                    empty_catch_blocks += 1
        elif ntype == "throw_statement":
            throw_statements += 1
        elif ntype == "lock_statement":
            lock_statements += 1
        elif ntype in {
            "if_statement",
            "switch_statement",
            "for_statement",
            "foreach_statement",
            "while_statement",
            "do_statement",
            "conditional_expression",
        }:
            branch_count += 1
        elif ntype == "binary_expression":
            op_txt = _node_text(node, raw_bytes)
            if "&&" in op_txt or "||" in op_txt:
                branch_count += 1
            if "??" in op_txt:
                coalesce_count += 1
        elif ntype in {"method_declaration", "constructor_declaration"}:
            method_count += 1
        elif ntype in {
            "class_declaration",
            "struct_declaration",
            "record_declaration",
            "interface_declaration",
        }:
            name_node = node.child_by_field_name("name")
            cname = _node_text(name_node, raw_bytes) if name_node is not None else ""
            if not (wrapped and cname == "__Wrapper__"):
                class_count += 1
        elif ntype == "parameter":
            param_count += 1
            ptxt = _node_text(node, raw_bytes)
            if ptxt.lstrip().startswith("out "):
                out_param_count += 1
        elif ntype == "argument":
            if _node_text(node, raw_bytes).lstrip().startswith("out "):
                out_param_count += 1
        elif ntype == "return_statement":
            return_count += 1
        elif ntype == "comment":
            comment_lines += max(1, len(_node_text(node, raw_bytes).splitlines()))
        elif ntype == "as_expression":
            as_casts += 1
        elif ntype == "member_access_expression":
            member_access_count += 1
            expr_node = node.child_by_field_name("expression")
            if expr_node is not None and expr_node.type == "member_access_expression":
                chained_member_access_count += 1
        elif ntype == "conditional_access_expression":
            conditional_access_count += 1
        elif ntype == "await_expression":
            async_await_count += 1
        elif ntype == "object_creation_expression":
            tname = _extract_type_name(node.child_by_field_name("type"), raw_bytes)
            if tname and _DISPOSABLE_TYPE_RE.search(tname):
                disposable_creations += 1
                is_managed = False
                if _has_ancestor_type(node, {"using_statement", "return_statement", "arrow_expression_clause"}):
                    is_managed = True
                elif _has_ancestor_type(node, {"local_declaration_statement"}):
                    cur = node.parent
                    while cur is not None and cur.type != "local_declaration_statement":
                        cur = cur.parent
                    if cur is not None and _node_text(cur, raw_bytes).lstrip().startswith(("using ", "await using ")):
                        is_managed = True
                # Check if assigned variable is disposed in method body
                parent = node.parent
                if parent is not None and parent.type == "equals_value_clause":
                    decl = parent.parent
                    if decl is not None and decl.type == "variable_declarator":
                        vname_node = decl.child_by_field_name("name")
                        if vname_node is not None:
                            vname = _node_text(vname_node, raw_bytes).strip()
                            assigned_disposable_vars.append(vname)
                            if vname in disposed_var_names:
                                is_managed = True
                elif parent is not None and parent.type == "assignment_expression":
                    left = parent.child_by_field_name("left")
                    if left is not None and _node_text(left, raw_bytes).strip() in disposed_var_names:
                        is_managed = True
                if is_managed:
                    managed_disposable_creations += 1

    unmanaged_disposable = max(0, disposable_creations - managed_disposable_creations)
    lines = cleaned.splitlines()
    line_count = max(1, len(lines))
    char_length = len(cleaned)
    avg_line_length = char_length / line_count

    nullable_calls = len(_NULLABLE_METHOD_RE.findall(cleaned))
    null_checks = len(_NULL_CHECK_RE.findall(cleaned))
    null_guards_total = null_checks + conditional_access_count + coalesce_count
    unguarded_nullable_score = (as_casts + nullable_calls) / (1.0 + null_guards_total)
    null_guards_per_deref = null_guards_total / (1.0 + member_access_count)
    unmanaged_disposable_ratio = unmanaged_disposable / (1.0 + disposable_creations)

    feats: Dict[str, float] = {
        "disposable_creations": float(disposable_creations),
        "managed_disposable_creations": float(managed_disposable_creations),
        "unmanaged_disposable_creations": float(unmanaged_disposable),
        "unmanaged_disposable_ratio": float(round(unmanaged_disposable_ratio, 6)),
        "using_statements": float(using_statements),
        "using_local_decls": float(using_local_decls),
        "dispose_or_close_calls": float(dispose_or_close_calls),
        "try_finally_blocks": float(try_finally_blocks),
        "as_casts": float(as_casts),
        "nullable_returning_calls": float(nullable_calls),
        "member_access_count": float(member_access_count),
        "chained_member_access_count": float(chained_member_access_count),
        "null_checks": float(null_checks),
        "conditional_access_count": float(conditional_access_count),
        "coalesce_count": float(coalesce_count),
        "unguarded_nullable_score": float(round(unguarded_nullable_score, 6)),
        "null_guards_per_deref": float(round(null_guards_per_deref, 6)),
        "lock_statements": float(lock_statements),
        "try_statements": float(try_statements),
        "catch_clauses": float(catch_clauses),
        "empty_catch_blocks": float(empty_catch_blocks),
        "throw_statements": float(throw_statements),
        "async_await_count": float(async_await_count),
        "out_param_count": float(out_param_count),
        "sql_dynamic_concat_signals": float(len(_SQL_CONCAT_RE.findall(cleaned))),
        "sql_parameterized_signals": float(len(_SQL_PARAM_RE.findall(cleaned))),
        "unsafe_deserializer_signals": float(len(_UNSAFE_DESER_RE.findall(cleaned))),
        "tls_bypass_signals": float(len(_TLS_BYPASS_RE.findall(cleaned))),
        "xss_raw_signals": float(len(_XSS_RAW_RE.findall(cleaned))),
        "file_io_signals": float(len(_FILE_IO_RE.findall(cleaned))),
        "ast_node_count": float(total_count),
        "max_ast_depth": float(max_depth),
        "branch_count": float(branch_count),
        "cyclomatic_complexity": float(1 + branch_count),
        "method_count": float(method_count),
        "class_count": float(class_count),
        "param_count": float(param_count),
        "local_decl_count": float(local_decl_count),
        "return_count": float(return_count),
        "char_length": float(char_length),
        "line_count": float(line_count),
        "avg_line_length": float(round(avg_line_length, 4)),
        "comment_lines": float(comment_lines),
        "syntax_error_nodes": float(err_count),
        "is_class_flag": 1.0 if class_count > 0 else 0.0,
    }
    return feats


AST_FEATURE_NAMES: List[str] = [
    "disposable_creations",
    "managed_disposable_creations",
    "unmanaged_disposable_creations",
    "unmanaged_disposable_ratio",
    "using_statements",
    "using_local_decls",
    "dispose_or_close_calls",
    "try_finally_blocks",
    "as_casts",
    "nullable_returning_calls",
    "member_access_count",
    "chained_member_access_count",
    "null_checks",
    "conditional_access_count",
    "coalesce_count",
    "unguarded_nullable_score",
    "null_guards_per_deref",
    "lock_statements",
    "try_statements",
    "catch_clauses",
    "empty_catch_blocks",
    "throw_statements",
    "async_await_count",
    "out_param_count",
    "sql_dynamic_concat_signals",
    "sql_parameterized_signals",
    "unsafe_deserializer_signals",
    "tls_bypass_signals",
    "xss_raw_signals",
    "file_io_signals",
    "ast_node_count",
    "max_ast_depth",
    "branch_count",
    "cyclomatic_complexity",
    "method_count",
    "class_count",
    "param_count",
    "local_decl_count",
    "return_count",
    "char_length",
    "line_count",
    "avg_line_length",
    "comment_lines",
    "syntax_error_nodes",
    "is_class_flag",
]


class CSharpASTFeatureTransformer(BaseEstimator, TransformerMixin):
    """Scikit-learn transformer extracting AST and structural features from C# snippets."""

    def fit(self, X: Sequence[str], y: object = None) -> "CSharpASTFeatureTransformer":
        return self

    def transform(self, X: Sequence[str]) -> np.ndarray:
        rows = []
        for code in X:
            feats = extract_csharp_ast_features(str(code) if code is not None else "")
            rows.append([feats[name] for name in AST_FEATURE_NAMES])
        return np.asarray(rows, dtype=np.float64)

    def get_feature_names_out(self, input_features: object = None) -> np.ndarray:
        return np.asarray(AST_FEATURE_NAMES, dtype=object)
