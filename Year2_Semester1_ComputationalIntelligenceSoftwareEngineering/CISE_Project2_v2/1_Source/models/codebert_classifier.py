"""Pretrained Transformer classifier (CodeBERT / UniXcoder / GraphCodeBERT) for C# code."""

from __future__ import annotations

import copy
import random
import time
from contextlib import nullcontext
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Sequence, Tuple

import numpy as np
import torch
from sklearn.metrics import accuracy_score, average_precision_score, roc_auc_score
from torch import nn
from torch.utils.data import DataLoader, Dataset, Sampler
from transformers import (
    AutoModelForSequenceClassification,
    AutoTokenizer,
    get_linear_schedule_with_warmup,
)

from application.config import TransformerConfig
from dataset.preprocessors.csharp_parser import extract_methods
from utilities.io_utils import read_json, write_json
from utilities.logging_utils import setup_logger
from utilities.seed_utils import clear_device_cache, resolve_device, set_global_seed


def encode_head_tail(
    tokenizer: Any,
    code: str,
    max_length: int = 384,
    truncation_strategy: str = "head_tail",
    head_ratio: float = 0.70,
) -> Tuple[List[int], List[int], bool]:
    """Tokenize C# source code using head+tail or head-only truncation."""
    cls_id = tokenizer.cls_token_id if tokenizer.cls_token_id is not None else tokenizer.bos_token_id
    sep_id = tokenizer.sep_token_id if tokenizer.sep_token_id is not None else tokenizer.eos_token_id
    if cls_id is None:
        cls_id = 0
    if sep_id is None:
        sep_id = 2

    raw_ids: List[int] = tokenizer.encode(code, add_special_tokens=False)
    budget = max(8, max_length - 2)
    truncated = len(raw_ids) > budget

    if truncated:
        if truncation_strategy == "head_tail":
            head_len = max(4, int(budget * head_ratio))
            tail_len = max(0, budget - head_len)
            content_ids = raw_ids[:head_len] + (raw_ids[-tail_len:] if tail_len > 0 else [])
        else:
            content_ids = raw_ids[:budget]
    else:
        content_ids = raw_ids

    input_ids = [cls_id] + content_ids + [sep_id]
    attention_mask = [1] * len(input_ids)
    return input_ids, attention_mask, truncated


def encode_sliding_windows(
    tokenizer: Any,
    code: str,
    max_length: int = 384,
    stride_ratio: float = 0.50,
    max_windows: int = 4,
) -> List[Tuple[List[int], List[int]]]:
    """Split long C# classes into overlapping token windows for inference aggregation."""
    cls_id = tokenizer.cls_token_id if tokenizer.cls_token_id is not None else tokenizer.bos_token_id
    sep_id = tokenizer.sep_token_id if tokenizer.sep_token_id is not None else tokenizer.eos_token_id
    if cls_id is None:
        cls_id = 0
    if sep_id is None:
        sep_id = 2

    raw_ids: List[int] = tokenizer.encode(code, add_special_tokens=False)
    budget = max(8, max_length - 2)
    if len(raw_ids) <= budget:
        ids = [cls_id] + raw_ids + [sep_id]
        return [(ids, [1] * len(ids))]

    step = max(8, int(budget * stride_ratio))
    windows: List[Tuple[List[int], List[int]]] = []
    start = 0
    while start < len(raw_ids) and len(windows) < max_windows:
        chunk = raw_ids[start : start + budget]
        ids = [cls_id] + chunk + [sep_id]
        windows.append((ids, [1] * len(ids)))
        if start + budget >= len(raw_ids):
            break
        start += step
    return windows


class _TokenizedCodeDataset(Dataset):
    """Pre-tokenized C# dataset for PyTorch DataLoader."""

    def __init__(
        self,
        codes: Sequence[str],
        labels: Optional[Sequence[int]],
        tokenizer: Any,
        max_length: int,
        truncation_strategy: str,
        head_ratio: float,
    ) -> None:
        self.items: List[Tuple[List[int], List[int]]] = []
        for code in codes:
            ids, mask, _ = encode_head_tail(
                tokenizer,
                code,
                max_length=max_length,
                truncation_strategy=truncation_strategy,
                head_ratio=head_ratio,
            )
            self.items.append((ids, mask))
        self.labels = list(labels) if labels is not None else None

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, idx: int) -> Dict[str, Any]:
        ids, mask = self.items[idx]
        item: Dict[str, Any] = {"input_ids": ids, "attention_mask": mask}
        if self.labels is not None:
            item["label"] = int(self.labels[idx])
        return item


class _LengthBucketBatchSampler(Sampler[List[int]]):
    """Yields length-grouped batches to minimize padding waste while shuffling batch order."""

    def __init__(self, lengths: Sequence[int], batch_size: int, seed: int = 42) -> None:
        self.lengths = list(lengths)
        self.batch_size = max(1, int(batch_size))
        self.seed = seed
        self.epoch = 0

    def set_epoch(self, epoch: int) -> None:
        self.epoch = int(epoch)

    def __iter__(self) -> Iterator[List[int]]:
        rng = random.Random(self.seed + self.epoch)
        # Sort by length with deterministic small jitter so batches stay varied across epochs
        noisy_indices = sorted(
            range(len(self.lengths)),
            key=lambda i: self.lengths[i] + rng.uniform(-16.0, 16.0),
        )
        batches = [
            noisy_indices[i : i + self.batch_size]
            for i in range(0, len(noisy_indices), self.batch_size)
        ]
        rng.shuffle(batches)
        return iter(batches)

    def __len__(self) -> int:
        return (len(self.lengths) + self.batch_size - 1) // self.batch_size


def _make_collate_fn(pad_token_id: int) -> Callable[[List[Dict[str, Any]]], Dict[str, torch.Tensor]]:
    def collate(batch: List[Dict[str, Any]]) -> Dict[str, torch.Tensor]:
        max_len = max(len(x["input_ids"]) for x in batch)
        input_ids = []
        attention_mask = []
        for x in batch:
            pad_len = max_len - len(x["input_ids"])
            input_ids.append(x["input_ids"] + [pad_token_id] * pad_len)
            attention_mask.append(x["attention_mask"] + [0] * pad_len)
        out: Dict[str, torch.Tensor] = {
            "input_ids": torch.tensor(input_ids, dtype=torch.long),
            "attention_mask": torch.tensor(attention_mask, dtype=torch.long),
        }
        if "label" in batch[0]:
            out["labels"] = torch.tensor([x["label"] for x in batch], dtype=torch.long)
        return out

    return collate


class TransformerBugClassifier:
    """Supervised binary C# classifier built on Hugging Face pretrained transformers."""

    def __init__(
        self,
        pretrained_model_name: str = "microsoft/codebert-base",
        model_name: str | None = None,
        config: TransformerConfig | None = None,
        local_files_only: bool = False,
    ) -> None:
        self.config = config or TransformerConfig()
        self.pretrained_model_name = pretrained_model_name
        self.model_name = model_name or pretrained_model_name.split("/")[-1]
        self.local_files_only = local_files_only
        self.threshold: float = 0.50
        self.logger = setup_logger(f"model.{self.model_name}")

        self.device = resolve_device(self.config.device)
        self.tokenizer = AutoTokenizer.from_pretrained(
            self.pretrained_model_name,
            local_files_only=self.local_files_only,
        )
        self.model = AutoModelForSequenceClassification.from_pretrained(
            self.pretrained_model_name,
            num_labels=2,
            attn_implementation="eager",
            local_files_only=self.local_files_only,
        )
        self._apply_layer_freezing()
        self.model.to(self.device)
        self.training_history: List[Dict[str, Any]] = []

    def _apply_layer_freezing(self) -> None:
        """Freeze embeddings and bottom k encoder layers when model has > k layers."""
        freeze_k = int(getattr(self.config, "freeze_bottom_layers", 0))
        num_layers = int(getattr(self.model.config, "num_hidden_layers", 0))
        if freeze_k <= 0 or num_layers <= freeze_k:
            return
        frozen_prefixes = (".embeddings.",) + tuple(
            f".encoder.layer.{i}." for i in range(freeze_k)
        )
        for name, param in self.model.named_parameters():
            if any(prefix in name or name.startswith(prefix.lstrip(".")) for prefix in frozen_prefixes):
                param.requires_grad = False
        trainable = sum(p.numel() for p in self.model.parameters() if p.requires_grad)
        total = sum(p.numel() for p in self.model.parameters())
        self.logger.info(
            f"[{self.model_name}] Froze embeddings + bottom {freeze_k}/{num_layers} layers "
            f"(trainable={trainable:,}/{total:,} params)."
        )

    def _pad_id(self) -> int:
        return int(self.tokenizer.pad_token_id if self.tokenizer.pad_token_id is not None else 1)

    def _autocast_ctx(self) -> nullcontext:
        return nullcontext()

    def fit(
        self,
        train_codes: Sequence[str],
        train_labels: Sequence[int],
        val_codes: Optional[Sequence[str]] = None,
        val_labels: Optional[Sequence[int]] = None,
    ) -> Dict[str, Any]:
        """Fine-tune transformer weights on train split and select best checkpoint on val split."""
        set_global_seed(self.config.seed)
        if len(train_codes) == 0 or len(train_codes) != len(train_labels):
            raise ValueError("train_codes and train_labels must be non-empty and equal length.")

        train_ds = _TokenizedCodeDataset(
            codes=train_codes,
            labels=train_labels,
            tokenizer=self.tokenizer,
            max_length=self.config.max_length,
            truncation_strategy=self.config.truncation_strategy,
            head_ratio=self.config.head_ratio,
        )
        lengths = [len(ids) for ids, _ in train_ds.items]
        batch_sampler = _LengthBucketBatchSampler(
            lengths=lengths,
            batch_size=self.config.batch_size,
            seed=self.config.seed,
        )
        collate_fn = _make_collate_fn(self._pad_id())
        train_loader = DataLoader(
            train_ds,
            batch_sampler=batch_sampler,
            collate_fn=collate_fn,
            num_workers=0,
            pin_memory=(self.device.type == "cuda"),
        )

        total_steps = max(1, len(train_loader) * self.config.epochs)
        warmup_steps = int(total_steps * self.config.warmup_ratio)

        head_params = [
            p for n, p in self.model.named_parameters() if p.requires_grad and "classifier" in n
        ]
        encoder_params = [
            p for n, p in self.model.named_parameters() if p.requires_grad and "classifier" not in n
        ]
        param_groups = []
        if encoder_params:
            param_groups.append({"params": encoder_params, "lr": self.config.learning_rate})
        if head_params:
            head_lr = max(self.config.learning_rate * 4.0, 1e-4)
            param_groups.append({"params": head_params, "lr": head_lr})

        optimizer = torch.optim.AdamW(
            param_groups,
            lr=self.config.learning_rate,
            weight_decay=self.config.weight_decay,
        )
        scheduler = get_linear_schedule_with_warmup(
            optimizer,
            num_warmup_steps=warmup_steps,
            num_training_steps=total_steps,
        )

        class_weights_tensor = None
        if getattr(self.config, "use_class_weights", True):
            y_arr = np.asarray(list(train_labels), dtype=int)
            counts = np.bincount(y_arr, minlength=2)
            if counts[0] > 0 and counts[1] > 0:
                weights = len(y_arr) / (2.0 * counts.astype(np.float32))
                class_weights_tensor = torch.tensor(weights, dtype=torch.float32, device=self.device)
        criterion = nn.CrossEntropyLoss(
            weight=class_weights_tensor,
            label_smoothing=self.config.label_smoothing,
        )

        best_val_score = (-1.0, -1.0)
        best_state_dict: Optional[Dict[str, torch.Tensor]] = None
        best_epoch = 0
        self.training_history = []
        steps_per_epoch = len(train_loader)

        for epoch in range(1, self.config.epochs + 1):
            batch_sampler.set_epoch(epoch)
            self.model.train()
            running_loss = 0.0
            step_count = 0
            epoch_t0 = time.monotonic()

            for batch in train_loader:
                optimizer.zero_grad(set_to_none=True)
                input_ids = batch["input_ids"].to(self.device)
                attention_mask = batch["attention_mask"].to(self.device)
                labels = batch["labels"].to(self.device)

                with self._autocast_ctx():
                    outputs = self.model(input_ids=input_ids, attention_mask=attention_mask)
                    loss = criterion(outputs.logits.float(), labels)

                loss.backward()
                torch.nn.utils.clip_grad_norm_(
                    self.model.parameters(), self.config.max_grad_norm
                )
                optimizer.step()
                scheduler.step()

                running_loss += float(loss.detach().cpu().item())
                step_count += 1
                if step_count % 50 == 0 or step_count == steps_per_epoch:
                    clear_device_cache(self.device)
                    self.logger.info(
                        f"[{self.model_name}] Epoch {epoch}/{self.config.epochs} | "
                        f"step {step_count}/{steps_per_epoch} | "
                        f"avg_loss={running_loss / step_count:.4f} | "
                        f"elapsed={time.monotonic() - epoch_t0:.1f}s"
                    )

            avg_train_loss = running_loss / max(1, step_count)
            epoch_record: Dict[str, Any] = {
                "epoch": epoch,
                "train_loss": round(avg_train_loss, 5),
            }

            if val_codes is not None and val_labels is not None and len(val_codes) > 0:
                val_probs = self.predict_proba(
                    val_codes,
                    batch_size=self.config.eval_batch_size,
                    use_sliding_window=False,
                )
                y_val = np.asarray(list(val_labels), dtype=int)
                val_acc = float(accuracy_score(y_val, (val_probs >= 0.5).astype(int)))
                if len(np.unique(y_val)) >= 2:
                    val_pr_auc = float(average_precision_score(y_val, val_probs))
                    val_roc_auc = float(roc_auc_score(y_val, val_probs))
                else:
                    val_pr_auc = 0.0
                    val_roc_auc = 0.0

                epoch_record["val_accuracy"] = round(val_acc, 5)
                epoch_record["val_pr_auc"] = round(val_pr_auc, 5)
                epoch_record["val_roc_auc"] = round(val_roc_auc, 5)

                if (val_acc, val_roc_auc) > best_val_score:
                    best_val_score = (val_acc, val_roc_auc)
                    best_epoch = epoch
                    best_state_dict = {
                        k: copy.deepcopy(v.detach().cpu())
                        for k, v in self.model.state_dict().items()
                    }
            else:
                best_epoch = epoch

            self.training_history.append(epoch_record)
            self.logger.info(
                f"[{self.model_name}] Epoch {epoch}/{self.config.epochs} | "
                + " | ".join(f"{k}={v}" for k, v in epoch_record.items() if k != "epoch")
            )
            clear_device_cache(self.device)

        if best_state_dict is not None:
            self.model.load_state_dict(
                {k: v.to(self.device) for k, v in best_state_dict.items()}
            )
            self.logger.info(
                f"[{self.model_name}] Restored best validation weights from epoch {best_epoch} "
                f"(val_accuracy={best_val_score[0]:.4f}, val_roc_auc={best_val_score[1]:.4f})."
            )

        return {
            "best_epoch": best_epoch,
            "best_val_accuracy": None if best_val_score[0] < 0 else round(best_val_score[0], 5),
            "best_val_roc_auc": None if best_val_score[1] < 0 else round(best_val_score[1], 5),
            "history": self.training_history,
            "device": str(self.device),
        }

    @torch.no_grad()
    def predict_proba(
        self,
        codes: Sequence[str],
        batch_size: int | None = None,
        use_sliding_window: bool = False,
    ) -> np.ndarray:
        """Predict Bugged-class probabilities (0.0 to 1.0) for C# code snippets.

        When ``use_sliding_window=True`` and an input exceeds ``max_length - 2`` tokens:
        - If >= 2 C# methods are extracted via Tree-Sitter, scores up to 8 methods
          and aggregates via max probability (a class-to-method aggregation heuristic,
          not cross-method inter-procedural class reasoning).
        - Otherwise scores overlapping token windows and averages their probabilities.
        """
        if not codes:
            return np.zeros((0,), dtype=np.float64)

        self.model.eval()
        bs = batch_size or self.config.eval_batch_size
        collate_fn = _make_collate_fn(self._pad_id())

        if not use_sliding_window:
            ds = _TokenizedCodeDataset(
                codes=codes,
                labels=None,
                tokenizer=self.tokenizer,
                max_length=self.config.max_length,
                truncation_strategy=self.config.truncation_strategy,
                head_ratio=self.config.head_ratio,
            )
            loader = DataLoader(ds, batch_size=bs, shuffle=False, collate_fn=collate_fn, num_workers=0)
            all_probs: List[np.ndarray] = []
            for batch in loader:
                input_ids = batch["input_ids"].to(self.device)
                attention_mask = batch["attention_mask"].to(self.device)
                with self._autocast_ctx():
                    logits = self.model(input_ids=input_ids, attention_mask=attention_mask).logits
                probs = torch.softmax(logits.float(), dim=-1)[:, 1].detach().cpu().numpy()
                all_probs.append(probs)
            return np.concatenate(all_probs, axis=0).astype(np.float64)

        # AST method-decomposition / sliding-window aggregation for long C# classes
        out_probs: List[float] = []
        budget = max(8, self.config.max_length - 2)
        for code in codes:
            raw_ids = self.tokenizer.encode(code, add_special_tokens=False)
            if len(raw_ids) <= budget:
                ids, mask, _ = encode_head_tail(
                    self.tokenizer,
                    code,
                    max_length=self.config.max_length,
                    truncation_strategy=self.config.truncation_strategy,
                    head_ratio=self.config.head_ratio,
                )
                batch = collate_fn([{"input_ids": ids, "attention_mask": mask}])
                with self._autocast_ctx():
                    logits = self.model(
                        input_ids=batch["input_ids"].to(self.device),
                        attention_mask=batch["attention_mask"].to(self.device),
                    ).logits
                prob = float(torch.softmax(logits.float(), dim=-1)[0, 1].detach().cpu().item())
                out_probs.append(prob)
                continue

            methods = extract_methods(code)
            if len(methods) >= 2:
                method_items = []
                for m_ent in methods[:8]:
                    ids, mask, _ = encode_head_tail(
                        self.tokenizer,
                        m_ent.code,
                        max_length=self.config.max_length,
                        truncation_strategy=self.config.truncation_strategy,
                        head_ratio=self.config.head_ratio,
                    )
                    method_items.append({"input_ids": ids, "attention_mask": mask})
                batch = collate_fn(method_items)
                with self._autocast_ctx():
                    logits = self.model(
                        input_ids=batch["input_ids"].to(self.device),
                        attention_mask=batch["attention_mask"].to(self.device),
                    ).logits
                m_probs = torch.softmax(logits.float(), dim=-1)[:, 1].detach().cpu().numpy()
                out_probs.append(float(np.max(m_probs)))
            else:
                windows = encode_sliding_windows(
                    self.tokenizer, code, max_length=self.config.max_length
                )
                batch = collate_fn(
                    [{"input_ids": ids, "attention_mask": mask} for ids, mask in windows]
                )
                with self._autocast_ctx():
                    logits = self.model(
                        input_ids=batch["input_ids"].to(self.device),
                        attention_mask=batch["attention_mask"].to(self.device),
                    ).logits
                win_probs = torch.softmax(logits.float(), dim=-1)[:, 1].detach().cpu().numpy()
                out_probs.append(float(np.mean(win_probs)))
        return np.asarray(out_probs, dtype=np.float64)

    def save(
        self,
        output_dir: Path,
        threshold: float = 0.50,
        extra_metadata: Dict[str, Any] | None = None,
    ) -> Path:
        """Persist fine-tuned transformer weights, tokenizer, and inference_config.json."""
        output_dir.mkdir(parents=True, exist_ok=True)
        self.threshold = float(threshold)
        self.model.save_pretrained(output_dir)
        self.tokenizer.save_pretrained(output_dir)

        cfg_payload: Dict[str, Any] = {
            "model_type": "transformer",
            "model_name": self.model_name,
            "pretrained_model_name": self.pretrained_model_name,
            "threshold": self.threshold,
            "max_length": self.config.max_length,
            "truncation_strategy": self.config.truncation_strategy,
            "head_ratio": self.config.head_ratio,
            "epochs": self.config.epochs,
            "batch_size": self.config.batch_size,
            "learning_rate": self.config.learning_rate,
            "freeze_bottom_layers": self.config.freeze_bottom_layers,
            "seed": self.config.seed,
            "training_history": self.training_history,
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
    ) -> "TransformerBugClassifier":
        """Load saved fine-tuned transformer classifier locally without internet access."""
        cfg_path = model_dir / "inference_config.json"
        if not cfg_path.exists():
            raise FileNotFoundError(
                f"Transformer inference_config.json not found in {model_dir}."
            )
        cfg_json = read_json(cfg_path)
        t_cfg = TransformerConfig(
            default_pretrained_model=str(cfg_json.get("pretrained_model_name", "microsoft/codebert-base")),
            max_length=int(cfg_json.get("max_length", 384)),
            truncation_strategy=str(cfg_json.get("truncation_strategy", "head_tail")),
            head_ratio=float(cfg_json.get("head_ratio", 0.70)),
            device=device,
        )
        instance = cls(
            pretrained_model_name=str(model_dir),
            model_name=str(cfg_json.get("model_name", "transformer")),
            config=t_cfg,
            local_files_only=True,
        )
        instance.pretrained_model_name = str(
            cfg_json.get("pretrained_model_name", instance.model_name)
        )
        instance.threshold = float(cfg_json.get("threshold", 0.50))
        instance.training_history = cfg_json.get("training_history", [])
        return instance
