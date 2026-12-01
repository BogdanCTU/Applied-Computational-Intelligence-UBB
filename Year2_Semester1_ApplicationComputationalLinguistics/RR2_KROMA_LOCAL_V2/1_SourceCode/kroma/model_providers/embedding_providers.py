import os
from typing import List, Optional

import torch
from sentence_transformers import SentenceTransformer, models
from transformers import AutoModel, AutoTokenizer

from kroma.paths import models_cache_dir
from .providers import EmbeddingProvider


def _select_device() -> str:
    if torch.cuda.is_available():
        return "cuda"
    if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def _resolve_local_model_path(model_name: str, cache_dir: Optional[str] = None) -> tuple[str, Optional[str], bool]:
    """Resolve local provisioned SciBERT snapshot if present under 4_TemporalCache/models."""
    base_cache = cache_dir or str(models_cache_dir() / "huggingface")
    local_dir = models_cache_dir() / "scibert"
    if model_name == "allenai/scibert_scivocab_uncased" and (local_dir / "config.json").exists():
        return str(local_dir), base_cache, True
    offline_flag = os.environ.get("KROMA_OFFLINE", "").lower() in ("1", "true", "yes")
    return model_name, base_cache, offline_flag


class HFEmbeddingProvider(EmbeddingProvider):
    def __init__(
        self,
        model_name: str,
        local_files_only: Optional[bool] = None,
        cache_dir: Optional[str] = None,
    ):
        self.device = _select_device()
        resolved_name, resolved_cache, auto_offline = _resolve_local_model_path(model_name, cache_dir)
        use_local_only = auto_offline if local_files_only is None else local_files_only
        try:
            self.tokenizer = AutoTokenizer.from_pretrained(
                resolved_name,
                cache_dir=resolved_cache,
                local_files_only=use_local_only,
            )
            self.model = AutoModel.from_pretrained(
                resolved_name,
                cache_dir=resolved_cache,
                local_files_only=use_local_only,
            ).to(self.device)
        except Exception:
            if local_files_only is True:
                raise
            # Fallback to cache-only if offline or download if online during provisioning
            self.tokenizer = AutoTokenizer.from_pretrained(resolved_name, cache_dir=resolved_cache)
            self.model = AutoModel.from_pretrained(resolved_name, cache_dir=resolved_cache).to(self.device)
        self.model.eval()

    def embed(self, texts: List[str], batch_size: int = 64) -> List[List[float]]:
        if not texts:
            return []
        all_embeddings: List[List[float]] = []
        for start in range(0, len(texts), batch_size):
            chunk = texts[start : start + batch_size]
            enc = self.tokenizer(
                chunk,
                padding=True,
                truncation=True,
                max_length=512,
                return_tensors="pt",
            ).to(self.device)
            with torch.no_grad():
                last_hidden = self.model(**enc).last_hidden_state
            # CLS token pooling (preserved verbatim from upstream KROMA)
            embeddings = last_hidden[:, 0, :].cpu().numpy()
            all_embeddings.extend(embeddings.tolist())
        return all_embeddings


class STEmbeddingProvider(EmbeddingProvider):
    """sentence-transformers"""

    def __init__(self, model_name: str, local_files_only: Optional[bool] = None, cache_dir: Optional[str] = None):
        self.device = _select_device()
        resolved_name, _, _ = _resolve_local_model_path(model_name, cache_dir)
        word_embedding_model = models.Transformer(
            resolved_name,
            max_seq_length=512,
            model_args={"do_lower_case": "uncased" in model_name},
        )
        pooling_model = models.Pooling(
            word_embedding_model.get_word_embedding_dimension(),
            pooling_mode_mean_tokens=True,
            pooling_mode_cls_token=False,
            pooling_mode_max_tokens=False,
        )
        self.model = SentenceTransformer(
            modules=[word_embedding_model, pooling_model],
            device=self.device,
        )

    def embed(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        embeddings = self.model.encode(
            texts,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return embeddings.tolist()
