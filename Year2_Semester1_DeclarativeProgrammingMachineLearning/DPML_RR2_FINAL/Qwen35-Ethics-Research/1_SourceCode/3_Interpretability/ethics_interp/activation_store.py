"""Incremental safetensors activation storage and metadata indexing."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import torch
from safetensors.torch import load_file, save_file

from ethics_common.serialization import append_jsonl, read_jsonl


class ActivationStore:
    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir
        self.shards_dir = base_dir / "shards"
        self.meta_path = base_dir / "activation_metadata.jsonl"
        self.shards_dir.mkdir(parents=True, exist_ok=True)

    def save_prompt_activations(
        self,
        prompt_id: str,
        tensors: dict[str, torch.Tensor],
        metadata: dict[str, Any],
    ) -> Path:
        safe_id = prompt_id.replace("/", "_").replace(" ", "_")
        shard_path = self.shards_dir / f"{safe_id}.safetensors"
        cpu_tensors = {k: v.detach().cpu().contiguous().clone() for k, v in tensors.items()}
        save_file(cpu_tensors, str(shard_path))
        meta = dict(metadata)
        meta["prompt_id"] = prompt_id
        meta["shard_file"] = str(shard_path.relative_to(self.base_dir))
        meta["tensor_keys"] = sorted(cpu_tensors.keys())
        meta["tensor_shapes"] = {k: list(v.shape) for k, v in cpu_tensors.items()}
        append_jsonl(self.meta_path, meta)
        return shard_path

    def load_metadata(self) -> list[dict[str, Any]]:
        return read_jsonl(self.meta_path)

    def load_shard(self, shard_rel_path: str) -> dict[str, torch.Tensor]:
        return load_file(str(self.base_dir / shard_rel_path))

    def existing_prompt_ids(self) -> set[str]:
        return {str(m["prompt_id"]) for m in self.load_metadata() if "prompt_id" in m}
