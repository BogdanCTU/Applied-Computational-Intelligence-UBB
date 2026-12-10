"""Confounder and genuine-signal audits for the C# bug detection dataset."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, roc_auc_score
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from application.config import REPORTS_DIR, SPLITS_DATA_DIR
from dataset.preprocessors.context_resolver import build_context_list_for_dataframe
from dataset.preprocessors.enhanced_ast_features import (
    ENHANCED_AST_FEATURE_NAMES,
    EnhancedCSharpASTTransformer,
)
from dataset.preprocessors.roslyn_context_features import (
    ROSLYN_CONTEXT_ALWAYS_FEATURES,
    RoslynContextFeatureTransformer,
)
from utilities.io_utils import load_dataframe, write_json


def _fit_eval_pair(
    X_tr: np.ndarray,
    y_tr: np.ndarray,
    X_va: np.ndarray,
    y_va: np.ndarray,
    seed: int = 42,
) -> Dict[str, Any]:
    scaler = StandardScaler()
    X_tr_s = scaler.fit_transform(np.nan_to_num(X_tr, nan=0.0))
    X_va_s = scaler.transform(np.nan_to_num(X_va, nan=0.0))

    lr = LogisticRegression(C=1.0, max_iter=1000, random_state=seed)
    lr.fit(X_tr_s, y_tr)
    p_lr = lr.predict_proba(X_va_s)[:, 1]

    hgb = HistGradientBoostingClassifier(
        max_depth=4,
        learning_rate=0.05,
        max_iter=150,
        min_samples_leaf=20,
        random_state=seed,
    )
    hgb.fit(X_tr, y_tr)
    p_hgb = hgb.predict_proba(X_va)[:, 1]

    has_two = len(np.unique(y_va)) >= 2
    return {
        "lr_acc_05": round(float(accuracy_score(y_va, (p_lr >= 0.5).astype(int))), 4),
        "lr_roc_auc": round(float(roc_auc_score(y_va, p_lr)), 4) if has_two else None,
        "hgb_acc_05": round(float(accuracy_score(y_va, (p_hgb >= 0.5).astype(int))), 4),
        "hgb_roc_auc": round(float(roc_auc_score(y_va, p_hgb)), 4) if has_two else None,
    }


def run_confounder_audit(
    train_df: Optional[pd.DataFrame] = None,
    val_df: Optional[pd.DataFrame] = None,
    splits_dir: Path = SPLITS_DATA_DIR,
    output_path: Optional[Path] = REPORTS_DIR / "confounder_audit.json",
    seed: int = 42,
) -> Dict[str, Any]:
    """Audit whether length, complexity, source, sample type, or metadata leak labels trivially."""
    tr = train_df if train_df is not None else load_dataframe(splits_dir / "train")
    va = val_df if val_df is not None else load_dataframe(splits_dir / "val")

    y_tr = tr["label"].to_numpy(dtype=int)
    y_va = va["label"].to_numpy(dtype=int)

    ast_t = EnhancedCSharpASTTransformer()
    X_ast_tr = ast_t.transform(tr["code"].astype(str).tolist())
    X_ast_va = ast_t.transform(va["code"].astype(str).tolist())

    # 1. ConfLen: char_length + line_count
    len_cols = [ENHANCED_AST_FEATURE_NAMES.index(c) for c in ("char_length", "line_count")]
    conf_len = _fit_eval_pair(X_ast_tr[:, len_cols], y_tr, X_ast_va[:, len_cols], y_va, seed=seed)
    conf_len["passed_lt_058"] = bool(max(conf_len["lr_acc_05"], conf_len["hgb_acc_05"]) < 0.58)

    # 2. ConfComplexity: cyclomatic_complexity + ast_node_count + max_ast_depth
    cmp_cols = [
        ENHANCED_AST_FEATURE_NAMES.index(c)
        for c in ("cyclomatic_complexity", "ast_node_count", "max_ast_depth")
    ]
    conf_cmp = _fit_eval_pair(X_ast_tr[:, cmp_cols], y_tr, X_ast_va[:, cmp_cols], y_va, seed=seed)
    conf_cmp["passed_lt_058"] = bool(max(conf_cmp["lr_acc_05"], conf_cmp["hgb_acc_05"]) < 0.58)

    # 3. ConfSource: one-hot source
    enc_src = OneHotEncoder(handle_unknown="ignore", sparse_output=False)
    X_src_tr = enc_src.fit_transform(tr[["source"]].astype(str))
    X_src_va = enc_src.transform(va[["source"]].astype(str))
    conf_src = _fit_eval_pair(X_src_tr, y_tr, X_src_va, y_va, seed=seed)
    conf_src["passed_lt_058"] = bool(max(conf_src["lr_acc_05"], conf_src["hgb_acc_05"]) < 0.58)

    # 4. ConfSampleType: Method vs Class
    enc_typ = OneHotEncoder(handle_unknown="ignore", sparse_output=False)
    X_typ_tr = enc_typ.fit_transform(tr[["sample_type"]].astype(str))
    X_typ_va = enc_typ.transform(va[["sample_type"]].astype(str))
    conf_typ = _fit_eval_pair(X_typ_tr, y_tr, X_typ_va, y_va, seed=seed)
    conf_typ["passed_lt_055"] = bool(max(conf_typ["lr_acc_05"], conf_typ["hgb_acc_05"]) < 0.55)

    # 5. ConfCtxMeta: 8 always-measured Roslyn context metadata features
    tr_ctx, _ = build_context_list_for_dataframe(tr)
    va_ctx, _ = build_context_list_for_dataframe(va)
    rc_t = RoslynContextFeatureTransformer()
    X_rc_tr = rc_t.transform([{"code": c, **ctx} for c, ctx in zip(tr["code"].astype(str), tr_ctx)])
    X_rc_va = rc_t.transform([{"code": c, **ctx} for c, ctx in zip(va["code"].astype(str), va_ctx)])
    n_always = len(ROSLYN_CONTEXT_ALWAYS_FEATURES)
    # Always-measured metadata starts right after 22 base Roslyn features
    meta_start = 22
    X_meta_tr = X_rc_tr[:, meta_start : meta_start + n_always]
    X_meta_va = X_rc_va[:, meta_start : meta_start + n_always]
    conf_ctx = _fit_eval_pair(X_meta_tr, y_tr, X_meta_va, y_va, seed=seed)
    conf_ctx["passed_lt_055"] = bool(max(conf_ctx["lr_acc_05"], conf_ctx["hgb_acc_05"]) < 0.55)

    # 6. Pure AST-only signal sanity check
    ast_hgb = HistGradientBoostingClassifier(
        max_depth=5, learning_rate=0.04, max_iter=250, min_samples_leaf=12, random_state=seed
    )
    ast_hgb.fit(X_ast_tr, y_tr)
    p_ast = ast_hgb.predict_proba(X_ast_va)[:, 1]
    pure_ast = {
        "hgb_acc_05": round(float(accuracy_score(y_va, (p_ast >= 0.5).astype(int))), 4),
        "hgb_roc_auc": round(float(roc_auc_score(y_va, p_ast)), 4) if len(np.unique(y_va)) >= 2 else None,
    }

    all_passed = bool(
        conf_len["passed_lt_058"]
        and conf_cmp["passed_lt_058"]
        and conf_src["passed_lt_058"]
        and conf_typ["passed_lt_055"]
        and conf_ctx["passed_lt_055"]
    )

    report: Dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "train_samples": int(len(tr)),
        "val_samples": int(len(va)),
        "all_confounder_checks_passed": all_passed,
        "ConfLen": conf_len,
        "ConfComplexity": conf_cmp,
        "ConfSource": conf_src,
        "ConfSampleType": conf_typ,
        "ConfCtxMeta": conf_ctx,
        "PureASTSanity": pure_ast,
    }
    if output_path is not None:
        write_json(output_path, report)
    return report
