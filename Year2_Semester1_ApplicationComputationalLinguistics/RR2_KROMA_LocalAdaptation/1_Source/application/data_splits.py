"""Strict dataset partitioning and leakage-free data boundary abstractions."""

from __future__ import annotations

import csv
import hashlib
import json
import random
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple


class DataLeakageError(ValueError):
    """Raised whenever train/demonstration, calibration, and test pairs overlap."""


@dataclass(frozen=True)
class PairRecord:
    """Strictly unlabeled candidate pair passed to matching/prompt stages."""

    source: str
    source_uri: str
    target: str
    target_uri: str

    @property
    def pair_id(self) -> Tuple[str, str]:
        return (self.source, self.target)


@dataclass(frozen=True)
class LabeledPair:
    """Labeled alignment record restricted to split creation, calibration, and evaluation."""

    pair: PairRecord
    relation: int
    provenance: str = "dataset"

    @property
    def pair_id(self) -> Tuple[str, str]:
        return self.pair.pair_id


@dataclass
class DataPartitionManifest:
    """Immutable record of mutually exclusive train/calibration/test pair partitions."""

    split_id: str
    dataset_name: str
    strategy: str
    seed: int
    train_pair_ids: List[List[str]]
    calibration_pair_ids: List[List[str]]
    test_pair_ids: List[List[str]]
    train_positives: int
    calibration_positives: int
    test_positives: int
    statistical_note: str
    manifest_sha256: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def validate_partition_isolation(
    train_ids: Set[Tuple[str, str]],
    calibration_ids: Set[Tuple[str, str]],
    test_ids: Set[Tuple[str, str]],
) -> None:
    """Enforce strict mutual exclusion between train/demo, calibration, and test splits."""
    tc = train_ids & calibration_ids
    tt = train_ids & test_ids
    ct = calibration_ids & test_ids
    if tc or tt or ct:
        raise DataLeakageError(
            f"Partition overlap detected: train∩cal={len(tc)}, train∩test={len(tt)}, cal∩test={len(ct)}"
        )


def _compute_manifest_hash(
    train_ids: Sequence[Tuple[str, str]],
    cal_ids: Sequence[Tuple[str, str]],
    test_ids: Sequence[Tuple[str, str]],
    seed: int,
) -> str:
    payload = {
        "train": [list(x) for x in sorted(train_ids)],
        "calibration": [list(x) for x in sorted(cal_ids)],
        "test": [list(x) for x in sorted(test_ids)],
        "seed": seed,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def create_stratified_partitions(
    labeled_pairs: Sequence[LabeledPair],
    *,
    dataset_name: str,
    train_ratio: float = 0.0,
    calibration_ratio: float = 0.0,
    test_ratio: float = 1.0,
    seed: int = 50,
    split_id: Optional[str] = None,
) -> Tuple[List[LabeledPair], List[LabeledPair], List[LabeledPair], DataPartitionManifest]:
    """Deterministically stratify labeled pairs into disjoint train, calibration, and test splits."""
    total_ratio = train_ratio + calibration_ratio + test_ratio
    if total_ratio <= 0 or abs(total_ratio - 1.0) > 1e-6:
        raise ValueError(
            f"Partition ratios must sum to 1.0, got train={train_ratio}, cal={calibration_ratio}, test={test_ratio}"
        )
    if min(train_ratio, calibration_ratio, test_ratio) < 0:
        raise ValueError("Partition ratios cannot be negative.")

    # Deduplicate deterministically by pair_id preserving sorted order
    by_id: Dict[Tuple[str, str], LabeledPair] = {}
    for lp in labeled_pairs:
        by_id[lp.pair_id] = lp
    ordered = [by_id[k] for k in sorted(by_id.keys())]

    rng = random.Random(seed)
    positives = [lp for lp in ordered if lp.relation == 1]
    negatives = [lp for lp in ordered if lp.relation != 1]
    rng.shuffle(positives)
    rng.shuffle(negatives)

    def _slice_bucket(bucket: List[LabeledPair]) -> Tuple[List[LabeledPair], List[LabeledPair], List[LabeledPair]]:
        n = len(bucket)
        n_train = int(round(n * train_ratio)) if train_ratio > 0 else 0
        n_cal = int(round(n * calibration_ratio)) if calibration_ratio > 0 else 0
        if train_ratio > 0 and n >= 3 and n_train == 0:
            n_train = 1
        if calibration_ratio > 0 and n >= 3 and n_cal == 0:
            n_cal = 1
        if n_train + n_cal > n:
            n_cal = max(0, n - n_train)
        tr = bucket[:n_train]
        ca = bucket[n_train : n_train + n_cal]
        te = bucket[n_train + n_cal :]
        return tr, ca, te

    tr_p, ca_p, te_p = _slice_bucket(positives)
    tr_n, ca_n, te_n = _slice_bucket(negatives)

    train_split = sorted(tr_p + tr_n, key=lambda x: x.pair_id)
    cal_split = sorted(ca_p + ca_n, key=lambda x: x.pair_id)
    test_split = sorted(te_p + te_n, key=lambda x: x.pair_id)

    train_ids = {x.pair_id for x in train_split}
    cal_ids = {x.pair_id for x in cal_split}
    test_ids = {x.pair_id for x in test_split}
    validate_partition_isolation(train_ids, cal_ids, test_ids)

    note = ""
    if len(ordered) < 100:
        note = (
            f"Dataset '{dataset_name}' has only {len(ordered)} pairs; any calibration or "
            "train/test split has limited statistical power and must not be reported as "
            "independently validated optimal calibration."
        )

    manifest_hash = _compute_manifest_hash(list(train_ids), list(cal_ids), list(test_ids), seed)
    sid = split_id or f"{dataset_name}_s{seed}_{manifest_hash[:8]}"
    manifest = DataPartitionManifest(
        split_id=sid,
        dataset_name=dataset_name,
        strategy="stratified_deterministic" if (train_ratio > 0 or calibration_ratio > 0) else "full_test_zero_shot",
        seed=seed,
        train_pair_ids=[list(x) for x in sorted(train_ids)],
        calibration_pair_ids=[list(x) for x in sorted(cal_ids)],
        test_pair_ids=[list(x) for x in sorted(test_ids)],
        train_positives=sum(1 for x in train_split if x.relation == 1),
        calibration_positives=sum(1 for x in cal_split if x.relation == 1),
        test_positives=sum(1 for x in test_split if x.relation == 1),
        statistical_note=note,
        manifest_sha256=manifest_hash,
    )
    return train_split, cal_split, test_split, manifest


def load_external_demonstrations(
    csv_path: str | Path,
    forbidden_pair_ids: Optional[Set[Tuple[str, str]]] = None,
) -> Tuple[List[Tuple[str, str, int, Optional[float]]], Set[Tuple[str, str]]]:
    """Load explicit demonstration pairs from an external CSV, enforcing zero overlap with cal/test."""
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"External demonstrations CSV not found: {csv_path}")

    forbidden = forbidden_pair_ids or set()
    demos: List[Tuple[str, str, int, Optional[float]]] = []
    demo_ids: Set[Tuple[str, str]] = set()
    with path.open("r", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            s_code = row.get("source", "").strip()
            t_code = row.get("target", "").strip()
            s_lbl = row.get("source_label", s_code).strip()
            t_lbl = row.get("target_label", t_code).strip()
            rel = int(str(row.get("Relation", row.get("relation", "0"))).strip())
            conf_raw = row.get("confidence")
            conf = float(conf_raw) if conf_raw not in (None, "") else None
            pid = (s_code, t_code)
            if pid in forbidden:
                raise DataLeakageError(
                    f"External demonstration pair {pid} overlaps calibration/test evaluation data."
                )
            demo_ids.add(pid)
            demos.append((s_lbl, t_lbl, rel, conf))
    return demos, demo_ids


def select_independent_demonstrations(
    candidate_pool: Sequence[LabeledPair],
    *,
    forbidden_pair_ids: Set[Tuple[str, str]],
    forbidden_source_ids: Optional[Set[str]] = None,
    forbidden_target_ids: Optional[Set[str]] = None,
    n_shot: int = 5,
    seed: int = 42,
    code_to_label_src: Optional[Dict[str, str]] = None,
    code_to_label_tgt: Optional[Dict[str, str]] = None,
) -> Tuple[List[Tuple[str, str, int, Optional[float]]], Set[Tuple[str, str]], Dict[str, Any]]:
    """Select balanced, leakage-free demonstrations from an independent pool.

    Enforces strict pair-level exclusion against `forbidden_pair_ids` (raising
    `DataLeakageError` if no disjoint separation is respected) and prefers
    entity-disjoint pairs where available, auditing any remaining entity overlap.
    """
    if n_shot <= 0:
        return [], set(), {
            "requested_count": 0,
            "actual_count": 0,
            "positive_count": 0,
            "negative_count": 0,
            "entity_overlap_sources": 0,
            "entity_overlap_targets": 0,
            "pair_overlap_count": 0,
            "demo_pair_ids": [],
        }

    f_src = forbidden_source_ids or set()
    f_tgt = forbidden_target_ids or set()
    src_lbl_map = code_to_label_src or {}
    tgt_lbl_map = code_to_label_tgt or {}

    pair_disjoint = [lp for lp in candidate_pool if lp.pair_id not in forbidden_pair_ids]
    entity_disjoint = [
        lp for lp in pair_disjoint if lp.pair.source not in f_src and lp.pair.target not in f_tgt
    ]

    def _pick_balanced(pool: Sequence[LabeledPair], k: int) -> List[LabeledPair]:
        rng = random.Random(seed)
        pos = sorted([lp for lp in pool if lp.relation == 1], key=lambda x: x.pair_id)
        neg = sorted([lp for lp in pool if lp.relation != 1], key=lambda x: x.pair_id)
        rng.shuffle(pos)
        rng.shuffle(neg)
        picked: List[LabeledPair] = []
        p_idx = n_idx = 0
        for i in range(k):
            if i % 2 == 0 and p_idx < len(pos):
                picked.append(pos[p_idx])
                p_idx += 1
            elif n_idx < len(neg):
                picked.append(neg[n_idx])
                n_idx += 1
            elif p_idx < len(pos):
                picked.append(pos[p_idx])
                p_idx += 1
        return picked

    chosen = _pick_balanced(entity_disjoint, n_shot)
    if len(chosen) < n_shot:
        already = {lp.pair_id for lp in chosen}
        fallback_pool = [lp for lp in pair_disjoint if lp.pair_id not in already]
        chosen.extend(_pick_balanced(fallback_pool, n_shot - len(chosen)))

    demo_ids: Set[Tuple[str, str]] = set()
    demos: List[Tuple[str, str, int, Optional[float]]] = []
    for lp in chosen:
        if lp.pair_id in forbidden_pair_ids:
            raise DataLeakageError(f"Demonstration pair {lp.pair_id} overlaps evaluation split.")
        demo_ids.add(lp.pair_id)
        s_lbl = src_lbl_map.get(lp.pair.source, lp.pair.source)
        t_lbl = tgt_lbl_map.get(lp.pair.target, lp.pair.target)
        demos.append((s_lbl, t_lbl, int(lp.relation), None))

    overlap_src = len({lp.pair.source for lp in chosen} & f_src)
    overlap_tgt = len({lp.pair.target for lp in chosen} & f_tgt)
    audit = {
        "requested_count": n_shot,
        "actual_count": len(chosen),
        "positive_count": sum(1 for lp in chosen if lp.relation == 1),
        "negative_count": sum(1 for lp in chosen if lp.relation != 1),
        "entity_overlap_sources": overlap_src,
        "entity_overlap_targets": overlap_tgt,
        "pair_overlap_count": len(demo_ids & forbidden_pair_ids),
        "demo_pair_ids": [list(pid) for pid in sorted(demo_ids)],
    }
    return demos, demo_ids, audit
