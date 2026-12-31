"""Localized block-level Multi-Instance Learning (MIL) C# bug classifier.

Splits methods and classes into structured AST control blocks and overlapping
statement windows, scores each block locally without whole-snippet dilution,
and aggregates block risk scores into a snippet-level probability alongside
optional global AST/Roslyn context features.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, log_loss
from sklearn.model_selection import StratifiedGroupKFold, StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from scipy import sparse

from dataset.preprocessors.ast_features import AST_FEATURE_NAMES, extract_csharp_ast_features
from dataset.preprocessors.csharp_parser import (
    _TOP_LEVEL_DECL_RE,
    _count_ast_nodes,
    _make_parser,
    clean_raw_code,
)
from dataset.preprocessors.enhanced_ast_features import EnhancedCSharpASTTransformer
from dataset.preprocessors.roslyn_context_features import (
    ContextAwareImputerScaler,
    RoslynContextFeatureTransformer,
)
from models.improved_models import AllNanColumnGuard, _pack_context_inputs
from utilities.io_utils import read_json, write_json


_CODE_TOKEN_PATTERN = (
    r"[A-Za-z_][A-Za-z0-9_]*|[0-9]+|==|!=|<=|>=|\?\.|\?\?|&&|\|\||->|"
    r"[{}()\[\];,.<>!?:=+\-*/%&|^~]"
)

_METHOD_NODE_TYPES = frozenset({
    "method_declaration",
    "constructor_declaration",
    "accessor_declaration",
})

_STRUCTURED_BLOCK_TYPES = frozenset({
    "if_statement",
    "try_statement",
    "catch_clause",
    "using_statement",
    "lock_statement",
    "for_statement",
    "foreach_statement",
    "while_statement",
    "do_statement",
    "switch_statement",
})

LOCAL_EXTRA_FEATURE_NAMES: Tuple[str, ...] = (
    "block_relative_lines",
    "local_unmanaged_disposable_flag",
    "local_unguarded_deref_density",
    "local_has_null_source_no_guard",
    "local_empty_catch_flag",
    "local_security_flag",
)

BLOCK_FEATURE_NAMES: List[str] = list(AST_FEATURE_NAMES) + list(LOCAL_EXTRA_FEATURE_NAMES)

MIL_FEATURE_NAMES: Tuple[str, ...] = (
    "max_block_prob",
    "top2_mean_block_prob",
    "p90_block_prob",
    "mean_block_prob",
    "min_block_prob",
    "std_block_prob",
    "max_minus_mean_prob",
    "damped_noisy_or_prob",
    "frac_gt_50",
    "frac_gt_60",
    "frac_gt_70",
    "max_hgb_block_prob",
    "max_lex_block_prob",
    "log_num_blocks",
)


@dataclass(frozen=True)
class CodeBlock:
    """Localized C# code block extracted from an AST for block-level scoring."""

    block_type: str
    start_line: int  # 1-based line number in original snippet
    end_line: int    # 1-based line number in original snippet
    code: str


def _parse_with_wrapper(cleaned: str) -> Tuple[Any, bytes, int]:
    """Parse C# code with Tree-sitter, wrapping standalone methods when needed."""
    parser = _make_parser()
    raw_bytes = cleaned.encode("utf-8", errors="replace")
    tree = parser.parse(raw_bytes)
    err_count, _ = _count_ast_nodes(tree.root_node)
    line_offset = 0
    if (tree.root_node.has_error or err_count > 0) and not _TOP_LEVEL_DECL_RE.search(cleaned):
        wrapped_code = f"class __Wrapper__\n{{\n{cleaned}\n}}\n"
        w_bytes = wrapped_code.encode("utf-8", errors="replace")
        w_tree = parser.parse(w_bytes)
        w_err, _ = _count_ast_nodes(w_tree.root_node)
        if w_err < err_count or (w_err == 0 and err_count > 0):
            tree = w_tree
            raw_bytes = w_bytes
            line_offset = 2  # Account for "class __Wrapper__\n{\n"
    return tree, raw_bytes, line_offset


def _node_span_text(node: Any, raw_bytes: bytes) -> str:
    return raw_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _extract_blocks_from_body(
    body_node: Any,
    raw_bytes: bytes,
    line_offset: int,
    min_chars: int = 25,
    max_chars: int = 1200,
    window_size: int = 4,
    stride: int = 2,
) -> List[CodeBlock]:
    """Extract structured control blocks and overlapping statement windows from a method body."""
    extracted: List[CodeBlock] = []

    # 1. Overlapping statement windows capture straight-line bug patterns
    stmts = [ch for ch in body_node.named_children if ch.type not in {"comment"}]
    if len(stmts) >= 2:
        start_idx = 0
        while start_idx < len(stmts):
            window = stmts[start_idx : start_idx + window_size]
            if not window:
                break
            b_start = window[0].start_byte
            b_end = window[-1].end_byte
            text = raw_bytes[b_start:b_end].decode("utf-8", errors="replace").strip()
            if min_chars <= len(text) <= max_chars:
                sl = max(1, int(window[0].start_point[0]) + 1 - line_offset)
                el = max(sl, int(window[-1].end_point[0]) + 1 - line_offset)
                extracted.append(CodeBlock("stmt_window", sl, el, text))
            if start_idx + window_size >= len(stmts):
                break
            start_idx += stride

    # 2. Structured control/resource blocks inside the body
    stack = list(body_node.children)
    while stack:
        node = stack.pop(0)
        if node.type in _STRUCTURED_BLOCK_TYPES:
            text = _node_span_text(node, raw_bytes).strip()
            if min_chars <= len(text) <= max_chars:
                sl = max(1, int(node.start_point[0]) + 1 - line_offset)
                el = max(sl, int(node.end_point[0]) + 1 - line_offset)
                extracted.append(CodeBlock(node.type, sl, el, text))
        stack[0:0] = list(node.children)

    return extracted


def split_csharp_into_blocks(
    code: str,
    max_blocks: int = 16,
    min_chars: int = 25,
    max_chars: int = 1200,
) -> List[CodeBlock]:
    """Split a C# method or class into deduplicated, source-ordered local code blocks."""
    cleaned = clean_raw_code(code)
    if not cleaned:
        return [CodeBlock("full_snippet", 1, 1, "")]

    total_lines = max(1, len(cleaned.splitlines()))
    if total_lines <= 6:
        return [CodeBlock("full_snippet", 1, total_lines, cleaned)]

    tree, raw_bytes, line_offset = _parse_with_wrapper(cleaned)

    # Locate method/constructor/accessor body blocks
    body_nodes: List[Any] = []
    stack = [tree.root_node]
    while stack:
        node = stack.pop(0)
        if node.type in _METHOD_NODE_TYPES:
            body = node.child_by_field_name("body")
            if body is not None and body.type == "block":
                body_nodes.append(body)
                continue
        stack[0:0] = list(node.children)

    candidates: List[CodeBlock] = []
    for body in body_nodes:
        candidates.extend(
            _extract_blocks_from_body(
                body,
                raw_bytes,
                line_offset,
                min_chars=min_chars,
                max_chars=max_chars,
            )
        )

    # Deduplicate identical normalized block text while preserving source order
    candidates.sort(key=lambda b: (b.start_line, b.end_line, 0 if b.block_type != "stmt_window" else 1))
    seen_texts: set[str] = set()
    unique_blocks: List[CodeBlock] = []
    for blk in candidates:
        key = " ".join(blk.code.split())
        if not key or key in seen_texts:
            continue
        seen_texts.add(key)
        unique_blocks.append(blk)

    if len(unique_blocks) <= 1:
        return [CodeBlock("full_snippet", 1, total_lines, cleaned)]

    if len(unique_blocks) > max_blocks:
        # Evenly sample across source order so late methods/blocks are still represented
        idxs = np.linspace(0, len(unique_blocks) - 1, num=max_blocks, dtype=int)
        unique_blocks = [unique_blocks[int(i)] for i in idxs]

    return unique_blocks


def extract_block_ast_features(block_code: str, parent_lines: int) -> np.ndarray:
    """Extract 45 base AST features + 6 localized risk density indicators (51 total)."""
    base = extract_csharp_ast_features(block_code)
    block_lines = max(1, len(block_code.splitlines())) if block_code else 1
    rel_lines = float(block_lines) / float(max(1, parent_lines))
    unmanaged_flag = 1.0 if base["unmanaged_disposable_creations"] > 0.0 else 0.0
    null_guards = base["null_checks"] + base["conditional_access_count"] + base["coalesce_count"]
    deref_density = base["member_access_count"] / (1.0 + null_guards)
    null_src_no_guard = (
        1.0
        if (base["as_casts"] + base["nullable_returning_calls"]) > 0.0 and null_guards == 0.0
        else 0.0
    )
    empty_catch_flag = 1.0 if base["empty_catch_blocks"] > 0.0 else 0.0
    security_flag = (
        1.0
        if (
            base["sql_dynamic_concat_signals"]
            + base["unsafe_deserializer_signals"]
            + base["tls_bypass_signals"]
            + base["xss_raw_signals"]
        )
        > 0.0
        else 0.0
    )
    vals = [base[name] for name in AST_FEATURE_NAMES] + [
        rel_lines,
        unmanaged_flag,
        deref_density,
        null_src_no_guard,
        empty_catch_flag,
        security_flag,
    ]
    return np.asarray(vals, dtype=np.float64)


def _expand_bags(
    codes: Sequence[str],
    labels: Optional[Sequence[int]] = None,
    max_blocks: int = 16,
) -> Tuple[List[List[CodeBlock]], List[str], np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Expand snippets into flat block arrays and bag membership slices."""
    bags: List[List[CodeBlock]] = []
    flat_texts: List[str] = []
    flat_feats: List[np.ndarray] = []
    flat_labels: List[int] = []
    flat_weights: List[float] = []
    bag_offsets: List[int] = [0]

    for i, raw_code in enumerate(codes):
        code_str = "" if raw_code is None else str(raw_code)
        parent_lines = max(1, len(clean_raw_code(code_str).splitlines()))
        blocks = split_csharp_into_blocks(code_str, max_blocks=max_blocks)
        bags.append(blocks)
        k = len(blocks)
        w = 1.0 / float(max(1, k))
        lbl = int(labels[i]) if labels is not None else 0
        for blk in blocks:
            flat_texts.append(blk.code)
            flat_feats.append(extract_block_ast_features(blk.code, parent_lines))
            flat_labels.append(lbl)
            flat_weights.append(w)
        bag_offsets.append(len(flat_texts))

    X_blk = np.vstack(flat_feats) if flat_feats else np.zeros((0, len(BLOCK_FEATURE_NAMES)), dtype=np.float64)
    return (
        bags,
        flat_texts,
        X_blk,
        np.asarray(flat_labels, dtype=int),
        np.asarray(flat_weights, dtype=np.float64),
        np.asarray(bag_offsets, dtype=int),
    )


def _aggregate_mil_features(
    p_hgb: np.ndarray,
    p_lex: np.ndarray,
    bag_offsets: np.ndarray,
) -> np.ndarray:
    """Aggregate per-block probabilities into 14 snippet-level MIL features."""
    n_bags = len(bag_offsets) - 1
    out = np.zeros((n_bags, len(MIL_FEATURE_NAMES)), dtype=np.float64)
    p_avg = 0.5 * (p_hgb + p_lex)

    for i in range(n_bags):
        s, e = int(bag_offsets[i]), int(bag_offsets[i + 1])
        if e <= s:
            continue
        b_avg = p_avg[s:e]
        b_hgb = p_hgb[s:e]
        b_lex = p_lex[s:e]
        k = len(b_avg)
        sorted_desc = np.sort(b_avg)[::-1]
        top2 = float(np.mean(sorted_desc[: min(2, k)]))
        max_p = float(sorted_desc[0])
        mean_p = float(np.mean(b_avg))
        clipped = np.clip(b_avg, 0.0, 0.98)
        noisy_or = float(1.0 - (np.prod(1.0 - clipped) ** (1.0 / np.sqrt(float(k)))))

        out[i] = np.asarray(
            [
                max_p,
                top2,
                float(np.percentile(b_avg, 90)),
                mean_p,
                float(np.min(b_avg)),
                float(np.std(b_avg)),
                max_p - mean_p,
                noisy_or,
                float(np.mean(b_avg >= 0.50)),
                float(np.mean(b_avg >= 0.60)),
                float(np.mean(b_avg >= 0.70)),
                float(np.max(b_hgb)),
                float(np.max(b_lex)),
                float(np.log1p(k)),
            ],
            dtype=np.float64,
        )
    return out


class LocalizedBlockBugClassifier:
    """Two-stage leak-free MIL classifier scoring local C# AST blocks and combining global context."""

    def __init__(
        self,
        model_variant: str = "localized_block_mil",
        seed: int = 42,
        max_blocks: int = 16,
        n_oof_splits: int = 5,
    ) -> None:
        self.model_variant = model_variant.strip().lower()
        self.model_name = self.model_variant
        self.feature_profile = "combined_context"
        self.seed = int(seed)
        self.max_blocks = int(max_blocks)
        self.n_oof_splits = int(n_oof_splits)
        self.threshold: float = 0.50

        # Stage A block scorers
        self.block_hgb: Optional[HistGradientBoostingClassifier] = None
        self.block_tfidf: Optional[TfidfVectorizer] = None
        self.block_scaler: Optional[StandardScaler] = None
        self.block_lex_lr: Optional[LogisticRegression] = None

        # Stage B snippet heads
        self.pure_mil_head: Optional[Pipeline] = None
        self.combined_hgb: Optional[Pipeline] = None
        self.combined_lr: Optional[Pipeline] = None
        self.combined_hgb_weight: float = 0.5

        # Global feature extractors (saved stateless objects)
        self._ast_transformer = EnhancedCSharpASTTransformer()
        self._roslyn_ctx_transformer = RoslynContextFeatureTransformer()

    def _compute_global_tabular(
        self,
        codes: Sequence[str],
        contexts: Optional[Sequence[Optional[Mapping[str, Any]]]] = None,
    ) -> np.ndarray:
        codes_list = ["" if c is None else str(c) for c in codes]
        packed = _pack_context_inputs(codes_list, contexts)
        a = self._ast_transformer.transform(codes_list)
        r = self._roslyn_ctx_transformer.transform(packed)
        return np.hstack([a, r]).astype(np.float64)

    def _build_block_hgb(self) -> HistGradientBoostingClassifier:
        return HistGradientBoostingClassifier(
            max_depth=4,
            learning_rate=0.04,
            max_iter=250,
            min_samples_leaf=20,
            l2_regularization=3.0,
            random_state=self.seed,
        )

    def _fit_stage_a(
        self,
        texts: Sequence[str],
        X_blk: np.ndarray,
        y_blk: np.ndarray,
        w_blk: np.ndarray,
    ) -> Tuple[HistGradientBoostingClassifier, TfidfVectorizer, StandardScaler, LogisticRegression]:
        hgb = self._build_block_hgb()
        hgb.fit(X_blk, y_blk, sample_weight=w_blk)

        min_df = 1 if len(texts) < 40 else 2
        tfidf = TfidfVectorizer(
            token_pattern=_CODE_TOKEN_PATTERN,
            lowercase=False,
            ngram_range=(1, 2),
            sublinear_tf=True,
            max_features=12000,
            min_df=min_df,
        )
        X_txt = tfidf.fit_transform(texts)
        scaler = StandardScaler()
        X_num = scaler.fit_transform(np.nan_to_num(X_blk, nan=0.0)) * 0.25
        X_lex = sparse.hstack([X_txt, sparse.csr_matrix(X_num)], format="csr")

        lex_lr = LogisticRegression(
            C=0.5,
            max_iter=1000,
            class_weight="balanced",
            random_state=self.seed,
        )
        lex_lr.fit(X_lex, y_blk, sample_weight=w_blk)
        return hgb, tfidf, scaler, lex_lr

    @staticmethod
    def _predict_stage_a(
        hgb: HistGradientBoostingClassifier,
        tfidf: TfidfVectorizer,
        scaler: StandardScaler,
        lex_lr: LogisticRegression,
        texts: Sequence[str],
        X_blk: np.ndarray,
    ) -> Tuple[np.ndarray, np.ndarray]:
        if len(texts) == 0:
            return np.zeros((0,), dtype=np.float64), np.zeros((0,), dtype=np.float64)
        p_hgb = np.asarray(hgb.predict_proba(X_blk)[:, 1], dtype=np.float64)
        X_txt = tfidf.transform(texts)
        X_num = scaler.transform(np.nan_to_num(X_blk, nan=0.0)) * 0.25
        X_lex = sparse.hstack([X_txt, sparse.csr_matrix(X_num)], format="csr")
        p_lex = np.asarray(lex_lr.predict_proba(X_lex)[:, 1], dtype=np.float64)
        return p_hgb, p_lex

    def _build_oof_splits(
        self,
        y: np.ndarray,
        train_repos: Optional[Sequence[str]],
    ) -> List[Tuple[np.ndarray, np.ndarray]]:
        """Build repo-family-grouped CV splits, falling back to StratifiedKFold on tiny datasets."""
        if train_repos is not None and len(set(train_repos)) >= 2:
            n_groups = len(set(train_repos))
            n_splits = min(self.n_oof_splits, n_groups)
            if n_splits >= 2:
                sgkf = StratifiedGroupKFold(n_splits=n_splits)
                splits = [
                    (tr, va)
                    for tr, va in sgkf.split(np.zeros(len(y)), y, groups=list(train_repos))
                    if len(np.unique(y[tr])) >= 2 and len(np.unique(y[va])) >= 2
                ]
                if len(splits) >= 2:
                    return splits

        min_cls = int(np.min(np.bincount(y)))
        n_splits = min(self.n_oof_splits, max(2, min_cls))
        skf = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=self.seed)
        return [
            (tr, va)
            for tr, va in skf.split(np.zeros(len(y)), y)
            if len(np.unique(y[tr])) >= 2 and len(np.unique(y[va])) >= 2
        ]

    def _build_combined_hgb(self) -> Pipeline:
        return Pipeline(
            [
                ("all_nan_guard", AllNanColumnGuard()),
                (
                    "hgb",
                    HistGradientBoostingClassifier(
                        max_depth=5,
                        learning_rate=0.03,
                        max_iter=350,
                        min_samples_leaf=14,
                        l2_regularization=2.5,
                        class_weight="balanced",
                        random_state=self.seed,
                    ),
                ),
            ]
        )

    def _build_combined_lr(self) -> Pipeline:
        return Pipeline(
            [
                ("imputer", ContextAwareImputerScaler()),
                (
                    "lr",
                    LogisticRegression(
                        C=0.25,
                        max_iter=1500,
                        class_weight="balanced",
                        random_state=self.seed,
                    ),
                ),
            ]
        )

    def fit(
        self,
        train_codes: Sequence[str],
        train_labels: Sequence[int],
        train_contexts: Optional[Sequence[Optional[Mapping[str, Any]]]] = None,
        train_repos: Optional[Sequence[str]] = None,
    ) -> "LocalizedBlockBugClassifier":
        """Fit Stage A block scorers out-of-fold by repo family, then fit Stage B MIL heads."""
        y = np.asarray(list(train_labels), dtype=int)
        if len(train_codes) == 0 or len(train_codes) != len(y):
            raise ValueError("train_codes and train_labels must be non-empty and equal length.")
        if len(np.unique(y)) < 2:
            raise ValueError("Training data must contain both Clean (0) and Bugged (1) classes.")

        _bags, flat_texts, X_blk, y_blk, w_blk, bag_offsets = _expand_bags(
            train_codes, y, max_blocks=self.max_blocks
        )
        n_blocks = len(flat_texts)
        splits = self._build_oof_splits(y, train_repos)

        # Stage A out-of-fold block predictions to prevent Stage A -> Stage B leakage
        oof_hgb = np.zeros(n_blocks, dtype=np.float64)
        oof_lex = np.zeros(n_blocks, dtype=np.float64)
        covered = np.zeros(n_blocks, dtype=bool)
        for tr_bags, va_bags in splits:
            tr_idx = [j for bi in tr_bags for j in range(int(bag_offsets[bi]), int(bag_offsets[bi + 1]))]
            va_idx = [j for bi in va_bags for j in range(int(bag_offsets[bi]), int(bag_offsets[bi + 1]))]
            if not tr_idx or not va_idx:
                continue
            tr_texts = [flat_texts[j] for j in tr_idx]
            va_texts = [flat_texts[j] for j in va_idx]
            f_hgb, f_tfidf, f_sc, f_lr = self._fit_stage_a(
                tr_texts, X_blk[tr_idx], y_blk[tr_idx], w_blk[tr_idx]
            )
            ph, pl = self._predict_stage_a(f_hgb, f_tfidf, f_sc, f_lr, va_texts, X_blk[va_idx])
            oof_hgb[va_idx] = ph
            oof_lex[va_idx] = pl
            covered[va_idx] = True

        # Fit final Stage A scorers on full training blocks
        self.block_hgb, self.block_tfidf, self.block_scaler, self.block_lex_lr = self._fit_stage_a(
            flat_texts, X_blk, y_blk, w_blk
        )
        if not np.all(covered):
            miss_idx = np.where(~covered)[0]
            ph, pl = self._predict_stage_a(
                self.block_hgb,
                self.block_tfidf,
                self.block_scaler,
                self.block_lex_lr,
                [flat_texts[int(j)] for j in miss_idx],
                X_blk[miss_idx],
            )
            oof_hgb[miss_idx] = ph
            oof_lex[miss_idx] = pl

        # Stage B MIL aggregation features (strictly OOF from Stage A)
        X_mil = _aggregate_mil_features(oof_hgb, oof_lex, bag_offsets)
        self.pure_mil_head = Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "lr",
                    LogisticRegression(
                        C=0.5,
                        max_iter=1000,
                        class_weight="balanced",
                        random_state=self.seed,
                    ),
                ),
            ]
        )
        self.pure_mil_head.fit(X_mil, y)

        X_global = self._compute_global_tabular(train_codes, contexts=train_contexts)
        X_comb = np.hstack([X_mil, X_global]).astype(np.float64)

        # Tune soft-blend weight between HGB and LR strictly via repo-family OOF CV
        self.combined_hgb_weight = 0.5
        if len(splits) >= 2:
            oof_chgb = np.zeros(len(y), dtype=np.float64)
            oof_clr = np.zeros(len(y), dtype=np.float64)
            seen = np.zeros(len(y), dtype=bool)
            for tr_i, va_i in splits:
                m_hgb = self._build_combined_hgb().fit(X_comb[tr_i], y[tr_i])
                m_lr = self._build_combined_lr().fit(X_comb[tr_i], y[tr_i])
                oof_chgb[va_i] = m_hgb.predict_proba(X_comb[va_i])[:, 1]
                oof_clr[va_i] = m_lr.predict_proba(X_comb[va_i])[:, 1]
                seen[va_i] = True
            best_score = (-1.0, float("-inf"))
            best_w = 0.5
            for w in (0.0, 0.25, 0.5, 0.75, 1.0):
                p_b = np.clip(w * oof_chgb[seen] + (1.0 - w) * oof_clr[seen], 1e-6, 1.0 - 1e-6)
                acc = float(accuracy_score(y[seen], (p_b >= 0.5).astype(int)))
                nll = -float(log_loss(y[seen], p_b, labels=[0, 1]))
                if (acc, nll) > best_score:
                    best_score = (acc, nll)
                    best_w = float(w)
            self.combined_hgb_weight = best_w

        self.combined_hgb = self._build_combined_hgb().fit(X_comb, y)
        self.combined_lr = self._build_combined_lr().fit(X_comb, y)
        return self

    def _score_blocks_and_aggregate(
        self,
        codes: Sequence[str],
    ) -> Tuple[List[List[CodeBlock]], np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        if (
            self.block_hgb is None
            or self.block_tfidf is None
            or self.block_scaler is None
            or self.block_lex_lr is None
        ):
            raise RuntimeError("LocalizedBlockBugClassifier has not been fitted or loaded.")
        bags, flat_texts, X_blk, _y_dummy, _w_dummy, bag_offsets = _expand_bags(
            codes, labels=None, max_blocks=self.max_blocks
        )
        p_hgb, p_lex = self._predict_stage_a(
            self.block_hgb, self.block_tfidf, self.block_scaler, self.block_lex_lr, flat_texts, X_blk
        )
        X_mil = _aggregate_mil_features(p_hgb, p_lex, bag_offsets)
        return bags, p_hgb, p_lex, bag_offsets, X_mil

    def predict_pure_mil_proba(self, codes: Sequence[str]) -> np.ndarray:
        """Predict Bugged probabilities using only localized block MIL features (ablation)."""
        if self.pure_mil_head is None:
            raise RuntimeError("LocalizedBlockBugClassifier has not been fitted or loaded.")
        if not codes:
            return np.zeros((0,), dtype=np.float64)
        _, _, _, _, X_mil = self._score_blocks_and_aggregate(codes)
        return np.clip(np.asarray(self.pure_mil_head.predict_proba(X_mil)[:, 1], dtype=np.float64), 0.0, 1.0)

    def predict_proba(
        self,
        codes: Sequence[str],
        contexts: Optional[Sequence[Optional[Mapping[str, Any]]]] = None,
    ) -> np.ndarray:
        """Predict Bugged probabilities combining localized block MIL and global AST/Roslyn context."""
        if self.combined_hgb is None or self.combined_lr is None:
            raise RuntimeError("LocalizedBlockBugClassifier has not been fitted or loaded.")
        if not codes:
            return np.zeros((0,), dtype=np.float64)
        _, _, _, _, X_mil = self._score_blocks_and_aggregate(codes)
        X_global = self._compute_global_tabular(codes, contexts=contexts)
        X_comb = np.hstack([X_mil, X_global]).astype(np.float64)
        p_hgb = np.asarray(self.combined_hgb.predict_proba(X_comb)[:, 1], dtype=np.float64)
        p_lr = np.asarray(self.combined_lr.predict_proba(X_comb)[:, 1], dtype=np.float64)
        w = self.combined_hgb_weight
        return np.clip(w * p_hgb + (1.0 - w) * p_lr, 0.0, 1.0)

    def explain_blocks(self, code: str, top_k: int = 3) -> List[Dict[str, Any]]:
        """Return the highest-risk localized code blocks inside a C# snippet."""
        bags, p_hgb, p_lex, bag_offsets, _ = self._score_blocks_and_aggregate([code])
        if not bags:
            return []
        blocks = bags[0]
        s, e = int(bag_offsets[0]), int(bag_offsets[1])
        p_avg = 0.5 * (p_hgb[s:e] + p_lex[s:e])
        order = np.argsort(p_avg)[::-1][: max(1, int(top_k))]
        results: List[Dict[str, Any]] = []
        for idx in order:
            blk = blocks[int(idx)]
            preview_lines = blk.code.splitlines()[:6]
            results.append(
                {
                    "block_type": blk.block_type,
                    "start_line": blk.start_line,
                    "end_line": blk.end_line,
                    "risk_score": round(float(p_avg[int(idx)]), 4),
                    "hgb_score": round(float(p_hgb[s + int(idx)]), 4),
                    "lex_score": round(float(p_lex[s + int(idx)]), 4),
                    "code_preview": "\n".join(preview_lines),
                }
            )
        return results

    def save(
        self,
        output_dir: Path,
        threshold: float = 0.50,
        extra_metadata: Dict[str, Any] | None = None,
    ) -> Path:
        """Persist trained localized block MIL model and standardized inference_config.json."""
        if self.combined_hgb is None or self.pure_mil_head is None:
            raise RuntimeError("Cannot save an unfitted LocalizedBlockBugClassifier.")
        output_dir.mkdir(parents=True, exist_ok=True)
        self.threshold = float(threshold)
        joblib.dump(
            {
                "model_variant": self.model_variant,
                "feature_profile": self.feature_profile,
                "seed": self.seed,
                "max_blocks": self.max_blocks,
                "n_oof_splits": self.n_oof_splits,
                "combined_hgb_weight": self.combined_hgb_weight,
                "block_hgb": self.block_hgb,
                "block_tfidf": self.block_tfidf,
                "block_scaler": self.block_scaler,
                "block_lex_lr": self.block_lex_lr,
                "pure_mil_head": self.pure_mil_head,
                "combined_hgb": self.combined_hgb,
                "combined_lr": self.combined_lr,
            },
            output_dir / "model.joblib",
        )
        cfg_payload: Dict[str, Any] = {
            "model_type": "localized_ml",
            "model_name": self.model_name,
            "model_variant": self.model_variant,
            "feature_profile": self.feature_profile,
            "threshold": self.threshold,
            "seed": self.seed,
            "max_blocks": self.max_blocks,
            "combined_hgb_weight": self.combined_hgb_weight,
        }
        if extra_metadata:
            cfg_payload["metadata"] = extra_metadata
        write_json(output_dir / "inference_config.json", cfg_payload)
        return output_dir

    @classmethod
    def load(cls, model_dir: Path) -> "LocalizedBlockBugClassifier":
        """Load a saved LocalizedBlockBugClassifier from disk."""
        cfg_path = model_dir / "inference_config.json"
        model_path = model_dir / "model.joblib"
        if not cfg_path.exists() or not model_path.exists():
            raise FileNotFoundError(
                f"Localized model artifacts missing in {model_dir} "
                "(expected model.joblib and inference_config.json)."
            )
        cfg = read_json(cfg_path)
        payload = joblib.load(model_path)
        inst = cls(
            model_variant=str(cfg.get("model_variant", payload.get("model_variant", "localized_block_mil"))),
            seed=int(cfg.get("seed", payload.get("seed", 42))),
            max_blocks=int(cfg.get("max_blocks", payload.get("max_blocks", 16))),
            n_oof_splits=int(payload.get("n_oof_splits", 5)),
        )
        inst.combined_hgb_weight = float(payload.get("combined_hgb_weight", 0.5))
        inst.block_hgb = payload["block_hgb"]
        inst.block_tfidf = payload["block_tfidf"]
        inst.block_scaler = payload["block_scaler"]
        inst.block_lex_lr = payload["block_lex_lr"]
        inst.pure_mil_head = payload["pure_mil_head"]
        inst.combined_hgb = payload["combined_hgb"]
        inst.combined_lr = payload["combined_lr"]
        inst.threshold = float(cfg.get("threshold", 0.50))
        inst.model_name = str(cfg.get("model_name", inst.model_name))
        return inst
