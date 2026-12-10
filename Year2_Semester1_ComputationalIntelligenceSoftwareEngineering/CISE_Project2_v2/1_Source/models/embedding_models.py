"""Frozen pretrained code embedding + hybrid AST/Roslyn classifiers and stacking ensembles."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import joblib
import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler

from dataset.preprocessors.enhanced_ast_features import EnhancedCSharpASTTransformer
from dataset.preprocessors.roslyn_context_features import (
    ContextAwareImputerScaler,
    RoslynContextFeatureTransformer,
)
from models.embedding_extractor import CodeEmbeddingExtractor
from models.improved_models import ImprovedBugClassifier, _pack_context_inputs
from utilities.io_utils import read_json, write_json


EMBEDDING_MODEL_VARIANTS: Tuple[str, ...] = (
    "emb_unixcoder_lr",
    "emb_unixcoder_mlp",
    "emb_codebert_lr",
    "emb_codebert_mlp",
    "emb_ast_hybrid_lr",
    "emb_ast_hybrid_hgb",
    "emb_ast_hybrid_mlp",
    "emb_hybrid_ensemble",
)


class EmbeddingBugClassifier:
    """Offline-capable C# classifier combining frozen UniXcoder/CodeBERT embeddings with AST & Roslyn."""

    def __init__(
        self,
        model_variant: str = "emb_ast_hybrid_lr",
        seed: int = 42,
        max_length: int = 256,
        batch_size: int = 64,
        device: str = "auto",
        local_files_only: bool = False,
    ) -> None:
        self.model_variant = model_variant.strip().lower()
        if self.model_variant not in EMBEDDING_MODEL_VARIANTS:
            raise ValueError(
                f"Unsupported embedding model variant '{model_variant}'. "
                f"Expected one of {EMBEDDING_MODEL_VARIANTS}."
            )
        self.seed = int(seed)
        self.max_length = int(max_length)
        self.batch_size = int(batch_size)
        self.device_arg = device
        self.local_files_only = bool(local_files_only)
        self.model_name = self.model_variant
        self.feature_profile = "combined_context" if "ast" in self.model_variant or "ensemble" in self.model_variant else "embedding"
        self.threshold: float = 0.50

        self.scaler_emb: Optional[StandardScaler] = None
        self.scaler_tab: Optional[ContextAwareImputerScaler] = None
        self.svd: Optional[TruncatedSVD] = None
        self.head_model: Any = None
        self.selected_c: float = 0.5
        self.sub_models: Dict[str, Any] = {}
        self.ensemble_weights: Dict[str, float] = {}
        self._extractors: Dict[str, CodeEmbeddingExtractor] = {}

    def _needed_encoders(self) -> Tuple[str, ...]:
        if "codebert" in self.model_variant:
            return ("microsoft/codebert-base",)
        if self.model_variant in {"emb_unixcoder_lr", "emb_unixcoder_mlp"}:
            return ("microsoft/unixcoder-base-nine",)
        # Hybrid embedding+AST models use UniXcoder + CodeBERT (or UniXcoder)
        if self.model_variant in {"emb_ast_hybrid_lr", "emb_ast_hybrid_hgb", "emb_ast_hybrid_mlp", "emb_hybrid_ensemble"}:
            return ("microsoft/unixcoder-base-nine", "microsoft/codebert-base")
        return ("microsoft/unixcoder-base-nine",)

    def _get_extractor(self, name: str) -> CodeEmbeddingExtractor:
        if name not in self._extractors:
            self._extractors[name] = CodeEmbeddingExtractor(
                pretrained_model_name=name,
                max_length=self.max_length,
                batch_size=self.batch_size,
                device=self.device_arg,
                local_files_only=self.local_files_only,
            )
        return self._extractors[name]

    def _compute_embedding_matrix(self, codes: Sequence[str]) -> np.ndarray:
        mats = [self._get_extractor(enc).transform(codes) for enc in self._needed_encoders()]
        return np.hstack(mats).astype(np.float32) if len(mats) > 1 else mats[0]

    @staticmethod
    def _compute_tabular_matrix(
        codes: Sequence[str],
        contexts: Optional[Sequence[Optional[Mapping[str, Any]]]] = None,
    ) -> np.ndarray:
        a = EnhancedCSharpASTTransformer().transform(list(codes))
        packed = _pack_context_inputs(codes, contexts)
        r = RoslynContextFeatureTransformer().transform(packed)
        return np.hstack([a, r]).astype(np.float64)

    @staticmethod
    def _build_lr(c_val: float, seed: int) -> LogisticRegression:
        return LogisticRegression(
            C=float(c_val),
            max_iter=1500,
            class_weight="balanced",
            solver="lbfgs",
            random_state=seed,
        )

    def _tune_lr_c(
        self,
        X: np.ndarray,
        y: np.ndarray,
        train_repos: Optional[Sequence[str]] = None,
    ) -> float:
        c_grid = (0.02, 0.05, 0.15, 0.5, 1.0, 2.5)
        if train_repos is not None and len(set(train_repos)) >= 4 and len(y) >= 40:
            sgkf = StratifiedGroupKFold(n_splits=min(3, len(set(train_repos))))
            splits = [
                (tr, va)
                for tr, va in sgkf.split(X, y, groups=list(train_repos))
                if len(np.unique(y[tr])) >= 2 and len(np.unique(y[va])) >= 2
            ]
            if len(splits) >= 2:
                best_score = (-1.0, float("-inf"))
                best_c = 0.25
                for c_val in c_grid:
                    oof = np.zeros(len(y), dtype=np.float64)
                    seen = np.zeros(len(y), dtype=bool)
                    for tr_i, va_i in splits:
                        sc = StandardScaler()
                        X_tr = sc.fit_transform(X[tr_i])
                        X_va = sc.transform(X[va_i])
                        m = self._build_lr(c_val, self.seed)
                        m.fit(X_tr, y[tr_i])
                        oof[va_i] = m.predict_proba(X_va)[:, 1]
                        seen[va_i] = True
                    p = np.clip(oof[seen], 1e-6, 1.0 - 1e-6)
                    roc = float(roc_auc_score(y[seen], p))
                    nll = -float(log_loss(y[seen], p, labels=[0, 1]))
                    if (roc, nll) > best_score:
                        best_score = (roc, nll)
                        best_c = float(c_val)
                return best_c
        return 0.25

    def _fit_single_head(
        self,
        X_emb: np.ndarray,
        X_tab: Optional[np.ndarray],
        y: np.ndarray,
        train_repos: Optional[Sequence[str]] = None,
    ) -> None:
        self.scaler_emb = StandardScaler()
        X_emb_s = self.scaler_emb.fit_transform(X_emb)

        if X_tab is not None:
            self.scaler_tab = ContextAwareImputerScaler()
            X_tab_s = self.scaler_tab.fit_transform(X_tab)
            if self.model_variant == "emb_ast_hybrid_hgb":
                n_comp = min(96, X_emb_s.shape[1], max(8, X_emb_s.shape[0] - 1))
                self.svd = TruncatedSVD(n_components=n_comp, random_state=self.seed)
                X_emb_red = self.svd.fit_transform(X_emb_s)
                X_all = np.hstack([X_tab, X_emb_red])
                self.head_model = HistGradientBoostingClassifier(
                    max_depth=5,
                    learning_rate=0.04,
                    max_iter=300,
                    min_samples_leaf=16,
                    l2_regularization=3.0,
                    class_weight="balanced",
                    random_state=self.seed,
                )
                self.head_model.fit(X_all, y)
                return
            X_feat = np.hstack([X_emb_s * 0.65, X_tab_s])
        else:
            X_feat = X_emb_s

        if self.model_variant.endswith("_mlp"):
            self.head_model = MLPClassifier(
                hidden_layer_sizes=(256, 64),
                activation="relu",
                alpha=0.05,
                batch_size=min(64, max(8, len(y) // 4)),
                learning_rate_init=5e-4,
                max_iter=60,
                early_stopping=True,
                n_iter_no_change=6,
                random_state=self.seed,
            )
            self.head_model.fit(X_feat, y)
        else:
            self.selected_c = self._tune_lr_c(X_feat, y, train_repos=train_repos)
            sc_final = StandardScaler()
            X_final = sc_final.fit_transform(X_feat) if X_tab is not None else X_feat
            # Wrap scaling in scaler_tab/scaler_emb directly for X_tab is None; for hybrid LR store post-concat scaler in svd? No, keep clean:
            if X_tab is None:
                self.head_model = self._build_lr(self.selected_c, self.seed)
                self.head_model.fit(X_feat, y)
            else:
                self.head_model = self._build_lr(self.selected_c, self.seed)
                self.head_model.fit(X_feat, y)

    def _predict_single_head(
        self,
        X_emb: np.ndarray,
        X_tab: Optional[np.ndarray],
    ) -> np.ndarray:
        assert self.scaler_emb is not None and self.head_model is not None
        X_emb_s = self.scaler_emb.transform(X_emb)
        if X_tab is not None:
            if self.model_variant == "emb_ast_hybrid_hgb":
                assert self.svd is not None
                X_emb_red = self.svd.transform(X_emb_s)
                X_all = np.hstack([X_tab, X_emb_red])
                return self.head_model.predict_proba(X_all)[:, 1].astype(np.float64)
            assert self.scaler_tab is not None
            X_tab_s = self.scaler_tab.transform(X_tab)
            X_feat = np.hstack([X_emb_s * 0.65, X_tab_s])
        else:
            X_feat = X_emb_s
        return self.head_model.predict_proba(X_feat)[:, 1].astype(np.float64)

    def fit(
        self,
        train_codes: Sequence[str],
        train_labels: Sequence[int],
        train_contexts: Optional[Sequence[Optional[Mapping[str, Any]]]] = None,
        train_repos: Optional[Sequence[str]] = None,
        train_pair_ids: Optional[Sequence[str]] = None,
        **kwargs: Any,
    ) -> "EmbeddingBugClassifier":
        y = np.asarray(list(train_labels), dtype=int)
        codes = list(train_codes)
        X_emb = self._compute_embedding_matrix(codes)
        needs_tab = ("ast" in self.model_variant) or (self.model_variant == "emb_hybrid_ensemble")
        X_tab = self._compute_tabular_matrix(codes, contexts=train_contexts) if needs_tab else None

        if self.model_variant != "emb_hybrid_ensemble":
            self._fit_single_head(X_emb, X_tab, y, train_repos=train_repos)
            return self

        # emb_hybrid_ensemble: blend AST trees + lexical/AST linear + embedding/hybrid learners via repo-grouped OOF
        comp_specs: Dict[str, Any] = {
            "ast_et": ImprovedBugClassifier("ast_et", seed=self.seed, feature_profile="combined_context"),
            "ast_hgb": ImprovedBugClassifier("ast_hgb", seed=self.seed, feature_profile="combined_context"),
            "hybrid_lr": ImprovedBugClassifier("hybrid_lr", seed=self.seed, feature_profile="combined_context"),
            "emb_ast_hybrid_lr": EmbeddingBugClassifier("emb_ast_hybrid_lr", seed=self.seed, max_length=self.max_length, device=self.device_arg),
            "emb_ast_hybrid_hgb": EmbeddingBugClassifier("emb_ast_hybrid_hgb", seed=self.seed, max_length=self.max_length, device=self.device_arg),
        }

        if train_repos is not None and len(set(train_repos)) >= 4 and len(y) >= 40:
            sgkf = StratifiedGroupKFold(n_splits=min(3, len(set(train_repos))))
            splits = [
                (tr, va)
                for tr, va in sgkf.split(np.zeros(len(y)), y, groups=list(train_repos))
                if len(np.unique(y[tr])) >= 2 and len(np.unique(y[va])) >= 2
            ]
        else:
            splits = []

        if len(splits) >= 2:
            oof_preds: Dict[str, np.ndarray] = {k: np.zeros(len(y), dtype=np.float64) for k in comp_specs}
            seen = np.zeros(len(y), dtype=bool)
            for tr_i, va_i in splits:
                seen[va_i] = True
                tr_c = [codes[i] for i in tr_i]
                va_c = [codes[i] for i in va_i]
                tr_ctx = [train_contexts[i] for i in tr_i] if train_contexts is not None else None
                va_ctx = [train_contexts[i] for i in va_i] if train_contexts is not None else None
                tr_rep = [train_repos[i] for i in tr_i] if train_repos is not None else None
                for name in ("ast_et", "ast_hgb", "hybrid_lr"):
                    m = ImprovedBugClassifier(name, seed=self.seed, feature_profile="combined_context")
                    m.fit(tr_c, y[tr_i], train_contexts=tr_ctx, train_repos=tr_rep)
                    oof_preds[name][va_i] = m.predict_proba(va_c, contexts=va_ctx)
                for name in ("emb_ast_hybrid_lr", "emb_ast_hybrid_hgb"):
                    em = EmbeddingBugClassifier(name, seed=self.seed, max_length=self.max_length, device=self.device_arg)
                    assert X_tab is not None
                    em._fit_single_head(X_emb[tr_i], X_tab[tr_i], y[tr_i], train_repos=tr_rep)
                    oof_preds[name][va_i] = em._predict_single_head(X_emb[va_i], X_tab[va_i])

            # Non-negative simplex weights via random Dirichlet search optimizing OOF log-loss + accuracy
            rng = np.random.default_rng(self.seed)
            names = list(comp_specs.keys())
            oof_mat = np.column_stack([oof_preds[n][seen] for n in names])
            y_seen = y[seen]
            cand_weights = [np.ones(len(names)) / len(names)]
            for _ in range(400):
                w = rng.dirichlet(np.ones(len(names)) * 1.5)
                cand_weights.append(w)
            best_w = cand_weights[0]
            best_obj = (-1.0, float("-inf"))
            for w in cand_weights:
                p = np.clip(oof_mat @ w, 1e-6, 1.0 - 1e-6)
                roc = float(roc_auc_score(y_seen, p))
                nll = -float(log_loss(y_seen, p, labels=[0, 1]))
                if (round(roc, 4), nll) > best_obj:
                    best_obj = (round(roc, 4), nll)
                    best_w = w
            self.ensemble_weights = {n: round(float(best_w[i]), 4) for i, n in enumerate(names)}
        else:
            self.ensemble_weights = {n: round(1.0 / len(comp_specs), 4) for n in comp_specs}

        # Refit all sub-models on full train
        self.sub_models = {}
        for name in ("ast_et", "ast_hgb", "hybrid_lr"):
            m = ImprovedBugClassifier(name, seed=self.seed, feature_profile="combined_context")
            m.fit(codes, y, train_contexts=train_contexts, train_repos=train_repos, train_pair_ids=train_pair_ids)
            self.sub_models[name] = m
        for name in ("emb_ast_hybrid_lr", "emb_ast_hybrid_hgb"):
            em = EmbeddingBugClassifier(name, seed=self.seed, max_length=self.max_length, device=self.device_arg)
            assert X_tab is not None
            em._fit_single_head(X_emb, X_tab, y, train_repos=train_repos)
            self.sub_models[name] = em
        return self

    def predict_proba(
        self,
        codes: Sequence[str],
        contexts: Optional[Sequence[Optional[Mapping[str, Any]]]] = None,
    ) -> np.ndarray:
        if not codes:
            return np.zeros((0,), dtype=np.float64)
        codes_l = list(codes)
        X_emb = self._compute_embedding_matrix(codes_l)
        needs_tab = ("ast" in self.model_variant) or (self.model_variant == "emb_hybrid_ensemble")
        X_tab = self._compute_tabular_matrix(codes_l, contexts=contexts) if needs_tab else None

        if self.model_variant != "emb_hybrid_ensemble":
            return self._predict_single_head(X_emb, X_tab)

        blend = np.zeros(len(codes_l), dtype=np.float64)
        w_sum = 0.0
        for name, sub in self.sub_models.items():
            w = float(self.ensemble_weights.get(name, 0.0))
            if w <= 0.0:
                continue
            if isinstance(sub, EmbeddingBugClassifier):
                p = sub._predict_single_head(X_emb, X_tab)
            else:
                p = sub.predict_proba(codes_l, contexts=contexts)
            blend += w * p
            w_sum += w
        if w_sum > 0:
            blend /= w_sum
        return np.clip(blend, 0.0, 1.0)

    def save(
        self,
        output_dir: Path,
        threshold: float = 0.50,
        extra_metadata: Dict[str, Any] | None = None,
    ) -> Path:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        self.threshold = float(threshold)
        # Drop live PyTorch extractors before pickling so model.joblib stays lightweight and portable
        saved_extractors = self._extractors
        self._extractors = {}
        sub_saved_exts: Dict[str, Any] = {}
        for k, sub in self.sub_models.items():
            if isinstance(sub, EmbeddingBugClassifier):
                sub_saved_exts[k] = sub._extractors
                sub._extractors = {}
        try:
            joblib.dump(self, output_dir / "model.joblib")
        finally:
            self._extractors = saved_extractors
            for k, exts in sub_saved_exts.items():
                self.sub_models[k]._extractors = exts

        cfg_payload: Dict[str, Any] = {
            "model_type": "embedding_ml",
            "model_name": self.model_name,
            "model_variant": self.model_variant,
            "feature_profile": self.feature_profile,
            "encoders": list(self._needed_encoders()),
            "max_length": self.max_length,
            "threshold": self.threshold,
            "seed": self.seed,
            "selected_c": self.selected_c,
            "ensemble_weights": self.ensemble_weights,
        }
        if extra_metadata:
            cfg_payload["metadata"] = extra_metadata
        write_json(output_dir / "inference_config.json", cfg_payload)
        return output_dir

    @classmethod
    def load(
        cls,
        model_dir: Path,
        device: str = "auto",
    ) -> "EmbeddingBugClassifier":
        model_dir = Path(model_dir)
        cfg = read_json(model_dir / "inference_config.json")
        obj: EmbeddingBugClassifier = joblib.load(model_dir / "model.joblib")
        obj.threshold = float(cfg.get("threshold", obj.threshold))
        obj.device_arg = device
        obj.local_files_only = True
        obj._extractors = {}
        for sub in obj.sub_models.values():
            if isinstance(sub, EmbeddingBugClassifier):
                sub.device_arg = device
                sub.local_files_only = True
                sub._extractors = {}
        return obj
