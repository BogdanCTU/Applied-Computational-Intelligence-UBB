"""Tree-sitter C# parser, AST entity extractor, and code normalization utilities."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import tree_sitter_c_sharp as tscsharp
from tree_sitter import Language, Node, Parser


_CSHARP_LANGUAGE = Language(tscsharp.language())

_CLASS_NODE_TYPES = {
    "class_declaration",
    "struct_declaration",
    "record_declaration",
    "interface_declaration",
}

_METHOD_NODE_TYPES = {
    "method_declaration",
    "constructor_declaration",
}

_TOP_LEVEL_DECL_RE = re.compile(
    r"\b(namespace|class|struct|interface|record|enum)\s+[A-Za-z_@][A-Za-z0-9_]*",
    re.MULTILINE,
)

_NON_CSHARP_INDICATORS = (
    re.compile(r"^\s*<!DOCTYPE\s+html", re.IGNORECASE),
    re.compile(r"^\s*<html[\s>]", re.IGNORECASE),
    re.compile(r"^\s*def\s+[A-Za-z_][A-Za-z0-9_]*\s*\([^)]*\)\s*:", re.MULTILINE),
    re.compile(r"^\s*function\s+[A-Za-z_][A-Za-z0-9_]*\s*\(", re.MULTILINE),
    re.compile(r"^\s*#include\s*[<\"].+[>\"]", re.MULTILINE),
    re.compile(r"^\s*package\s+[a-z][a-z0-9_.]*;", re.MULTILINE),
)

_CSHARP_KEYWORDS_RE = re.compile(
    r"\b(public|private|protected|internal|static|void|async|await|var|using|namespace|"
    r"class|struct|interface|record|override|virtual|readonly|string|int|bool|Task|return|"
    r"if|foreach|try|catch|new|null|throw)\b"
)


@dataclass
class ParseResult:
    """Result of tree-sitter C# syntax analysis."""

    syntax_valid: bool
    error_nodes: int
    total_nodes: int
    error_ratio: float
    wrapped: bool
    detected_sample_type: str


@dataclass
class CodeEntity:
    """Extracted C# method or class entity from an AST."""

    entity_type: str  # "Method" or "Class"
    name: str
    enclosing_class: str
    param_count: int
    start_line: int  # 1-based
    end_line: int    # 1-based
    code: str


def _make_parser() -> Parser:
    return Parser(_CSHARP_LANGUAGE)


def clean_raw_code(code: str) -> str:
    """Normalize line endings, strip UTF-8 BOM, and trim trailing line spaces."""
    if not isinstance(code, str):
        return ""
    cleaned = code.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in cleaned.split("\n")]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines)


def _count_ast_nodes(root: Node) -> Tuple[int, int]:
    """Return (error_nodes, total_nodes) across an AST subtree."""
    errors = 0
    total = 0
    stack = [root]
    while stack:
        node = stack.pop()
        total += 1
        if node.type == "ERROR" or node.is_missing:
            errors += 1
        stack.extend(node.children)
    return errors, total


def _contains_real_type_declaration(root: Node) -> bool:
    """Return True if AST has a class/struct/record/interface declaration other than __Wrapper__."""
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type in _CLASS_NODE_TYPES:
            name_node = node.child_by_field_name("name")
            name_text = name_node.text.decode("utf-8", errors="replace") if name_node else ""
            if name_text != "__Wrapper__":
                return True
        stack.extend(node.children)
    return False


def parse_csharp(code: str) -> ParseResult:
    """Parse C# code with tree-sitter, wrapping standalone methods when appropriate."""
    cleaned = clean_raw_code(code)
    if not cleaned:
        return ParseResult(
            syntax_valid=False,
            error_nodes=1,
            total_nodes=1,
            error_ratio=1.0,
            wrapped=False,
            detected_sample_type="Method",
        )

    parser = _make_parser()
    raw_bytes = cleaned.encode("utf-8", errors="replace")
    tree = parser.parse(raw_bytes)
    err_count, total_count = _count_ast_nodes(tree.root_node)
    has_type_decl = _contains_real_type_declaration(tree.root_node)

    wrapped = False
    if (tree.root_node.has_error or err_count > 0) and not _TOP_LEVEL_DECL_RE.search(cleaned):
        wrapped_code = f"class __Wrapper__\n{{\n{cleaned}\n}}\n"
        w_tree = parser.parse(wrapped_code.encode("utf-8", errors="replace"))
        w_err, w_total = _count_ast_nodes(w_tree.root_node)
        if w_err < err_count or (w_err == 0 and err_count > 0):
            tree = w_tree
            err_count = w_err
            total_count = max(1, w_total - 4)  # discount wrapper shell nodes
            wrapped = True
            has_type_decl = _contains_real_type_declaration(tree.root_node)

    detected_type = "Class" if has_type_decl else "Method"
    error_ratio = err_count / max(1, total_count)
    return ParseResult(
        syntax_valid=(err_count == 0 and not tree.root_node.has_error),
        error_nodes=err_count,
        total_nodes=total_count,
        error_ratio=round(error_ratio, 4),
        wrapped=wrapped,
        detected_sample_type=detected_type,
    )


def is_likely_csharp(code: str) -> bool:
    """Heuristic + tree-sitter check that code is C# and not HTML/Python/JS/C-header."""
    cleaned = clean_raw_code(code)
    if not cleaned or len(cleaned) < 10:
        return False

    for pattern in _NON_CSHARP_INDICATORS:
        if pattern.search(cleaned):
            return False

    # Reject pure JSON/XML blobs
    stripped = cleaned.lstrip()
    if (stripped.startswith("{") and stripped.endswith("}") and ";" not in cleaned and "(" not in cleaned):
        return False
    if stripped.startswith("<") and not _CSHARP_KEYWORDS_RE.search(cleaned):
        return False

    if not _CSHARP_KEYWORDS_RE.search(cleaned):
        return False

    parsed = parse_csharp(cleaned)
    return parsed.error_ratio <= 0.35


def _collect_leaf_tokens(
    root: Node,
    source_bytes: bytes,
    strip_comments: bool = True,
    strip_attributes: bool = False,
) -> List[str]:
    """Walk AST in source order and collect leaf tokens while skipping ignored subtrees."""
    tokens: List[str] = []
    stack: List[Node] = [root]
    while stack:
        node = stack.pop()
        if strip_comments and node.type == "comment":
            continue
        if strip_attributes and node.type == "attribute_list":
            continue
        if node.child_count == 0:
            text = source_bytes[node.start_byte : node.end_byte].decode(
                "utf-8", errors="replace"
            ).strip()
            if text:
                tokens.append(text)
        else:
            for child in reversed(node.children):
                stack.append(child)
    return tokens


def normalize_csharp_code(code: str, strip_attributes: bool = False) -> str:
    """Normalize C# code via AST tokenization, removing comments and formatting noise."""
    cleaned = clean_raw_code(code)
    if not cleaned:
        return ""

    parser = _make_parser()
    parse_target = cleaned
    was_wrapped = False
    raw_bytes = cleaned.encode("utf-8", errors="replace")
    tree = parser.parse(raw_bytes)
    if tree.root_node.has_error and not _TOP_LEVEL_DECL_RE.search(cleaned):
        wrapped_code = f"class __Wrapper__\n{{\n{cleaned}\n}}\n"
        w_bytes = wrapped_code.encode("utf-8", errors="replace")
        w_tree = parser.parse(w_bytes)
        w_err, _ = _count_ast_nodes(w_tree.root_node)
        r_err, _ = _count_ast_nodes(tree.root_node)
        if w_err < r_err:
            tree = w_tree
            raw_bytes = w_bytes
            parse_target = wrapped_code
            was_wrapped = True

    tokens = _collect_leaf_tokens(
        tree.root_node,
        raw_bytes,
        strip_comments=True,
        strip_attributes=strip_attributes,
    )
    if was_wrapped and len(tokens) >= 4 and tokens[:3] == ["class", "__Wrapper__", "{"] and tokens[-1] == "}":
        tokens = tokens[3:-1]
    elif not tokens and parse_target:
        return re.sub(r"\s+", " ", cleaned).strip()

    return " ".join(tokens)


def has_meaningful_code_change(code_before: str, code_after: str) -> bool:
    """Return True if before and after code differ beyond whitespace, comments, or attributes."""
    norm_before = normalize_csharp_code(code_before, strip_attributes=True)
    norm_after = normalize_csharp_code(code_after, strip_attributes=True)
    if not norm_before or not norm_after:
        return False
    return norm_before != norm_after


def tokenize_for_shingles(code: str) -> List[str]:
    """Return normalized AST tokens suitable for SimHash and Jaccard shingling."""
    normalized = normalize_csharp_code(code, strip_attributes=False)
    if not normalized:
        return []
    return normalized.split(" ")


def _get_node_name(node: Node, source_bytes: bytes) -> str:
    name_node = node.child_by_field_name("name")
    if name_node is None:
        return "<anonymous>"
    return source_bytes[name_node.start_byte : name_node.end_byte].decode(
        "utf-8", errors="replace"
    ).strip()


def _count_parameters(node: Node) -> int:
    params_node = node.child_by_field_name("parameters")
    if params_node is None:
        return 0
    return sum(1 for child in params_node.children if child.type == "parameter")


def _extract_leading_attributes_start_byte(node: Node) -> int:
    """Include directly attached attribute_list children if present inside node span."""
    return node.start_byte


def extract_classes(file_code: str) -> List[CodeEntity]:
    """Extract all class/struct/record declarations from a C# source file."""
    cleaned = clean_raw_code(file_code)
    if not cleaned:
        return []
    raw_bytes = cleaned.encode("utf-8", errors="replace")
    tree = _make_parser().parse(raw_bytes)

    entities: List[CodeEntity] = []
    stack: List[Tuple[Node, str]] = [(tree.root_node, "")]
    while stack:
        node, parent_cls = stack.pop()
        current_cls = parent_cls
        if node.type in _CLASS_NODE_TYPES:
            cls_name = _get_node_name(node, raw_bytes)
            snippet = raw_bytes[_extract_leading_attributes_start_byte(node) : node.end_byte].decode(
                "utf-8", errors="replace"
            )
            entities.append(
                CodeEntity(
                    entity_type="Class",
                    name=cls_name,
                    enclosing_class=parent_cls,
                    param_count=0,
                    start_line=node.start_point[0] + 1,
                    end_line=node.end_point[0] + 1,
                    code=clean_raw_code(snippet),
                )
            )
            current_cls = f"{parent_cls}.{cls_name}" if parent_cls else cls_name
        for child in reversed(node.children):
            stack.append((child, current_cls))
    return entities


def extract_methods(file_code: str) -> List[CodeEntity]:
    """Extract all method and constructor declarations from a C# source file."""
    cleaned = clean_raw_code(file_code)
    if not cleaned:
        return []
    raw_bytes = cleaned.encode("utf-8", errors="replace")
    tree = _make_parser().parse(raw_bytes)

    entities: List[CodeEntity] = []
    stack: List[Tuple[Node, str]] = [(tree.root_node, "")]
    while stack:
        node, current_cls = stack.pop()
        if node.type in _CLASS_NODE_TYPES:
            cls_name = _get_node_name(node, raw_bytes)
            next_cls = f"{current_cls}.{cls_name}" if current_cls else cls_name
            for child in reversed(node.children):
                stack.append((child, next_cls))
            continue

        if node.type in _METHOD_NODE_TYPES:
            method_name = _get_node_name(node, raw_bytes)
            snippet = raw_bytes[node.start_byte : node.end_byte].decode(
                "utf-8", errors="replace"
            )
            entities.append(
                CodeEntity(
                    entity_type="Method",
                    name=method_name,
                    enclosing_class=current_cls,
                    param_count=_count_parameters(node),
                    start_line=node.start_point[0] + 1,
                    end_line=node.end_point[0] + 1,
                    code=clean_raw_code(snippet),
                )
            )
            continue

        for child in reversed(node.children):
            stack.append((child, current_cls))
    return entities


def find_enclosing_class(file_code: str, target_line: int) -> Optional[CodeEntity]:
    """Return the innermost class declaration enclosing 1-based target_line, if any."""
    classes = extract_classes(file_code)
    containing = [
        cls for cls in classes if cls.start_line <= target_line <= cls.end_line
    ]
    if not containing:
        return None
    return min(containing, key=lambda c: (c.end_line - c.start_line, c.start_line))


def extract_changed_entities(
    file_before: str,
    file_after: str,
    entity_type: str = "Method",
) -> List[Tuple[CodeEntity, CodeEntity]]:
    """Align before/after methods or classes and return meaningfully changed pairs."""
    if entity_type == "Class":
        before_list = extract_classes(file_before)
        after_list = extract_classes(file_after)
    elif entity_type == "Method":
        before_list = extract_methods(file_before)
        after_list = extract_methods(file_after)
    else:
        raise ValueError(f"Unsupported entity_type: {entity_type}")

    def _build_index(items: List[CodeEntity]) -> Dict[Tuple[str, str, int], List[CodeEntity]]:
        idx: Dict[Tuple[str, str, int], List[CodeEntity]] = {}
        for item in items:
            key = (item.enclosing_class, item.name, item.param_count)
            idx.setdefault(key, []).append(item)
        return idx

    before_map = _build_index(before_list)
    after_map = _build_index(after_list)

    pairs: List[Tuple[CodeEntity, CodeEntity]] = []
    for key, b_items in before_map.items():
        a_items = after_map.get(key)
        if not a_items:
            continue
        # Only pair unambiguously when unique signature match (or exact 1-to-1)
        if len(b_items) == 1 and len(a_items) == 1:
            b_ent, a_ent = b_items[0], a_items[0]
            if has_meaningful_code_change(b_ent.code, a_ent.code):
                pairs.append((b_ent, a_ent))
    return pairs
