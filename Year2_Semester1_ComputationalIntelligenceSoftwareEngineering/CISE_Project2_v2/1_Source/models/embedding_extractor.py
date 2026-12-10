"""Cached pretrained code embedding extractor (UniXcoder / CodeBERT) with MPS-safe eager attention."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer

from application.config import EMBEDDING_CACHE_DIR
from dataset.preprocessors.csharp_parser import clean_raw_code
from models.codebert_classifier import encode_head_tail
from utilities.io_utils import sha256_text
from utilities.logging_utils import setup_logger
from utilities.seed_utils import clear_device_cache, resolve_device


_IN_MEM_EMBEDDING_CACHE: Dict[str, Dict[str, np.ndarray]] = {}


def _model_slug(model_name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", model_name.strip())


class CodeEmbeddingExtractor:
    """Extracts and caches [CLS] + mean-pooled float32 embeddings for C# code snippets."""

    def __init__(
        self,
        pretrained_model_name: str = "microsoft/unixcoder-base-nine",
        cache_dir: Path = EMBEDDING_CACHE_DIR,
        max_length: int = 256,
        batch_size: int = 64,
        device: str = "auto",
        local_files_only: bool = False,
        use_cache: bool = True,
    ) -> None:
        self.pretrained_model_name = pretrained_model_name
        self.slug = _model_slug(pretrained_model_name)
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.max_length = int(max_length)
        self.batch_size = int(batch_size)
        self.device_arg = device
        self.local_files_only = bool(local_files_only)
        self.use_cache = bool(use_cache)
        self.logger = setup_logger(f"emb.{self.slug}")

        self.cache_npz_path = self.cache_dir / f"{self.slug}_len{self.max_length}.npz"
        self.cache_idx_path = self.cache_dir / f"{self.slug}_len{self.max_length}_index.json"

        self._tokenizer: Any = None
        self._model: Any = None
        self._device: Optional[torch.device] = None

    def _ensure_loaded(self) -> None:
        if self._model is not None and self._tokenizer is not None:
            return
        self._device = resolve_device(self.device_arg)
        use_fp16 = self._device.type in {"mps", "cuda"}
        load_kw: Dict[str, Any] = {"attn_implementation": "eager"}
        if use_fp16:
            load_kw["dtype"] = torch.float16
        try:
            self._tokenizer = AutoTokenizer.from_pretrained(
                self.pretrained_model_name,
                local_files_only=True,
            )
            self._model = AutoModel.from_pretrained(
                self.pretrained_model_name,
                local_files_only=True,
                **load_kw,
            )
        except Exception:
            if self.local_files_only:
                raise
            self._tokenizer = AutoTokenizer.from_pretrained(
                self.pretrained_model_name,
                local_files_only=False,
            )
            self._model = AutoModel.from_pretrained(
                self.pretrained_model_name,
                local_files_only=False,
                **load_kw,
            )
        self._model.to(self._device)
        self._model.eval()

    def _load_disk_cache(self) -> Dict[str, np.ndarray]:
        if not self.use_cache:
            return {}
        ckey = str(self.cache_npz_path.resolve())
        if ckey in _IN_MEM_EMBEDDING_CACHE:
            return _IN_MEM_EMBEDDING_CACHE[ckey]
        cache_map: Dict[str, np.ndarray] = {}
        if self.cache_npz_path.exists() and self.cache_idx_path.exists():
            try:
                hashes = json.loads(self.cache_idx_path.read_text(encoding="utf-8"))
                with np.load(self.cache_npz_path) as data:
                    arr = data["embeddings"]
                for i, h in enumerate(hashes):
                    if i < len(arr):
                        cache_map[str(h)] = arr[i].astype(np.float32)
            except Exception as exc:
                self.logger.warning(f"Failed loading embedding cache ({exc}); starting fresh.")
                cache_map = {}
        _IN_MEM_EMBEDDING_CACHE[ckey] = cache_map
        return cache_map

    def _save_disk_cache(self, cache_map: Dict[str, np.ndarray]) -> None:
        if not self.use_cache or not cache_map:
            return
        ckey = str(self.cache_npz_path.resolve())
        _IN_MEM_EMBEDDING_CACHE[ckey] = cache_map
        keys = sorted(cache_map.keys())
        mat = np.vstack([cache_map[k] for k in keys]).astype(np.float32)
        tmp_npz = self.cache_npz_path.with_name(self.cache_npz_path.stem + ".tmp.npz")
        tmp_idx = self.cache_idx_path.with_name(self.cache_idx_path.stem + ".tmp.json")
        np.savez(tmp_npz, embeddings=mat)
        tmp_idx.write_text(json.dumps(keys), encoding="utf-8")
        tmp_npz.replace(self.cache_npz_path)
        tmp_idx.replace(self.cache_idx_path)

    @torch.no_grad()
    def transform(self, codes: Sequence[str]) -> np.ndarray:
        """Return (N, 2*hidden_size) [CLS]+mean_pool float32 embeddings with disk/RAM caching."""
        if not codes:
            return np.zeros((0, 1536), dtype=np.float32)

        cleaned = [clean_raw_code(str(c) if c is not None else "") for c in codes]
        hashes = [sha256_text(c) for c in cleaned]
        cache_map = self._load_disk_cache()

        missing_pos: List[int] = []
        seen_miss: set[str] = set()
        for idx, h in enumerate(hashes):
            if h not in cache_map and h not in seen_miss:
                seen_miss.add(h)
                missing_pos.append(idx)

        if missing_pos:
            self._ensure_loaded()
            assert self._tokenizer is not None and self._model is not None and self._device is not None
            pad_id = int(
                self._tokenizer.pad_token_id if self._tokenizer.pad_token_id is not None else 1
            )
            self.logger.info(
                f"Computing embeddings for {len(missing_pos)} uncached snippets on {self._device}..."
            )
            encoded_items: List[Tuple[int, List[int], List[int]]] = []
            for pos in missing_pos:
                ids, mask, _ = encode_head_tail(
                    self._tokenizer,
                    cleaned[pos],
                    max_length=self.max_length,
                    truncation_strategy="head_tail",
                    head_ratio=0.70,
                )
                encoded_items.append((pos, ids, mask))
            # Sort by length for faster padded batches
            encoded_items.sort(key=lambda x: len(x[1]))

            total_batches = (len(encoded_items) + self.batch_size - 1) // self.batch_size
            for b_idx, start in enumerate(range(0, len(encoded_items), self.batch_size), start=1):
                batch = encoded_items[start : start + self.batch_size]
                max_len = max(len(x[1]) for x in batch)
                in_ids = [x[1] + [pad_id] * (max_len - len(x[1])) for x in batch]
                att = [x[2] + [0] * (max_len - len(x[2])) for x in batch]
                t_ids = torch.tensor(in_ids, dtype=torch.long, device=self._device)
                t_att = torch.tensor(att, dtype=torch.long, device=self._device)

                out = self._model(input_ids=t_ids, attention_mask=t_att)
                hidden = out.last_hidden_state.float()  # (B, L, H)
                cls_vec = hidden[:, 0, :]
                mask_f = t_att.unsqueeze(-1).float()
                mean_vec = (hidden * mask_f).sum(dim=1) / mask_f.sum(dim=1).clamp(min=1.0)
                emb = torch.cat([cls_vec, mean_vec], dim=-1).detach().cpu().numpy().astype(np.float32)
                for row_i, (pos, _, _) in enumerate(batch):
                    cache_map[hashes[pos]] = emb[row_i]

                if b_idx % 20 == 0 or b_idx == total_batches:
                    self.logger.info(
                        f"[{self.slug}] Embedded batch {b_idx}/{total_batches} "
                        f"({min(len(encoded_items), start + self.batch_size)}/{len(encoded_items)})"
                    )
                    clear_device_cache(self._device)
                if b_idx % 40 == 0:
                    self._save_disk_cache(cache_map)

            self._save_disk_cache(cache_map)
            clear_device_cache(self._device)

        dim = len(next(iter(cache_map.values()))) if cache_map else 1536
        out_mat = np.zeros((len(cleaned), dim), dtype=np.float32)
        for idx, h in enumerate(hashes):
            if h in cache_map:
                out_mat[idx] = cache_map[h]
        return out_mat
