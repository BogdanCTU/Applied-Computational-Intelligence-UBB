"""Exact, normalized, and AST-shingle SimHash near-duplicate detection and conflict removal."""

from __future__ import annotations

import hashlib
import re
from typing import Any, Dict, List, Set, Tuple

import pandas as pd

from dataset.preprocessors.csharp_parser import normalize_csharp_code, tokenize_for_shingles
from dataset.schema import CONFIDENCE_RANK
from utilities.io_utils import sha256_text


def compute_shingles(tokens: List[str], k: int = 5) -> Set[str]:
    """Compute k-gram token shingles from AST tokens."""
    if not tokens:
        return set()
    if len(tokens) <= k:
        return {" ".join(tokens)}
    return {" ".join(tokens[i : i + k]) for i in range(len(tokens) - k + 1)}


def compute_simhash64(shingles: Set[str]) -> int:
    """Compute deterministic 64-bit SimHash from token shingles."""
    if not shingles:
        return 0
    weights = [0] * 64
    for sh in shingles:
        digest = hashlib.blake2b(sh.encode("utf-8"), digest_size=8).digest()
        val = int.from_bytes(digest, byteorder="big", signed=False)
        for bit in range(64):
            if (val >> bit) & 1:
                weights[bit] += 1
            else:
                weights[bit] -= 1
    fp = 0
    for bit, w in enumerate(weights):
        if w > 0:
            fp |= 1 << bit
    return fp


def jaccard_similarity(a: Set[str], b: Set[str]) -> float:
    """Return Jaccard similarity between two shingle sets."""
    if not a or not b:
        return 0.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0


def _pick_representative_index(group_df: pd.DataFrame) -> int:
    """Pick highest-confidence deterministic row index from a duplicate group."""
    ranked = group_df.assign(
        _conf_rank=group_df["label_confidence"].map(CONFIDENCE_RANK).fillna(0),
        _has_commit=group_df["commit_id"].astype(str).str.len().gt(0).astype(int),
    ).sort_values(
        by=["_conf_rank", "_has_commit", "sample_id"],
        ascending=[False, False, True],
    )
    return int(ranked.index[0])


def deduplicate_and_detect_conflicts(
    df: pd.DataFrame,
    near_dup_threshold: float = 0.90,
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Remove label conflicts, exact/normalized duplicates, and cross-pair near-duplicates."""
    if df.empty:
        out = df.copy()
        out["exact_hash"] = pd.Series(dtype=str)
        out["whitespace_hash"] = pd.Series(dtype=str)
        out["normalized_hash"] = pd.Series(dtype=str)
        out["near_dup_cluster_id"] = pd.Series(dtype=str)
        return out, {
            "input_count": 0,
            "exact_label_conflicts_removed": 0,
            "exact_duplicates_removed": 0,
            "whitespace_label_conflicts_removed": 0,
            "whitespace_duplicates_removed": 0,
            "normalized_label_conflicts_removed": 0,
            "normalized_duplicates_removed": 0,
            "near_dup_conflicts_removed": 0,
            "near_dup_duplicates_removed": 0,
            "near_dup_clusters_detected": 0,
            "output_count": 0,
        }

    work = df.copy().reset_index(drop=True)
    work["exact_hash"] = work["code"].map(sha256_text)
    work["whitespace_hash"] = work["code"].map(lambda c: sha256_text(re.sub(r"\s+", " ", str(c)).strip()))
    work["normalized_code"] = work["code"].map(lambda c: normalize_csharp_code(c, strip_attributes=False))
    work["normalized_hash"] = work["normalized_code"].map(sha256_text)

    stats: Dict[str, Any] = {
        "input_count": int(len(work)),
        "exact_label_conflicts_removed": 0,
        "exact_duplicates_removed": 0,
        "whitespace_label_conflicts_removed": 0,
        "whitespace_duplicates_removed": 0,
        "normalized_label_conflicts_removed": 0,
        "normalized_duplicates_removed": 0,
        "near_dup_conflicts_removed": 0,
        "near_dup_duplicates_removed": 0,
        "near_dup_clusters_detected": 0,
        "output_count": 0,
    }

    # 1. Exact deduplication + conflict removal
    keep_indices: List[int] = []
    for _, grp in work.groupby("exact_hash", sort=False):
        if grp["label"].nunique() > 1:
            stats["exact_label_conflicts_removed"] += int(len(grp))
            continue
        rep_idx = _pick_representative_index(grp)
        keep_indices.append(rep_idx)
        stats["exact_duplicates_removed"] += int(len(grp) - 1)

    work = work.loc[sorted(keep_indices)].reset_index(drop=True)

    # 2. Whitespace-normalized deduplication + conflict removal
    keep_indices_ws: List[int] = []
    for _, grp in work.groupby("whitespace_hash", sort=False):
        if grp["label"].nunique() > 1:
            stats["whitespace_label_conflicts_removed"] += int(len(grp))
            continue
        rep_idx = _pick_representative_index(grp)
        keep_indices_ws.append(rep_idx)
        stats["whitespace_duplicates_removed"] += int(len(grp) - 1)

    work = work.loc[sorted(keep_indices_ws)].reset_index(drop=True)

    # 3. Identifier/AST-normalized deduplication + conflict removal
    keep_indices_norm: List[int] = []
    for _, grp in work.groupby("normalized_hash", sort=False):
        if grp["label"].nunique() > 1:
            stats["normalized_label_conflicts_removed"] += int(len(grp))
            continue
        rep_idx = _pick_representative_index(grp)
        keep_indices_norm.append(rep_idx)
        stats["normalized_duplicates_removed"] += int(len(grp) - 1)

    work = work.loc[sorted(keep_indices_norm)].reset_index(drop=True)

    # 3. Near-duplicate LSH (4 x 16-bit bands of 64-bit SimHash over 5-gram AST shingles)
    # Distinguishes intra-pair (before/after of same pair_id) from cross-pair similarity.
    shingles_list: List[Set[str]] = []
    buckets: Dict[Tuple[int, int], List[int]] = {}
    for idx, norm_code in enumerate(work["normalized_code"]):
        tokens = norm_code.split(" ") if norm_code else tokenize_for_shingles(work.loc[idx, "code"])
        shingles = compute_shingles(tokens, k=5)
        shingles_list.append(shingles)
        simhash = compute_simhash64(shingles)
        for band in range(4):
            band_key = (band, (simhash >> (band * 16)) & 0xFFFF)
            buckets.setdefault(band_key, []).append(idx)

    # Union-Find over cross-pair near-duplicates
    n = len(work)
    parent = list(range(n))

    def _find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def _union(a: int, b: int) -> None:
        ra, rb = _find(a), _find(b)
        if ra != rb:
            if ra < rb:
                parent[rb] = ra
            else:
                parent[ra] = rb

    pair_ids = work["pair_id"].astype(str).tolist()
    sample_types = work["sample_type"].astype(str).tolist()
    checked_pairs: Set[Tuple[int, int]] = set()

    for candidates in buckets.values():
        if len(candidates) < 2 or len(candidates) > 250:
            # Bucket > 250 can occur for empty/tiny shingles; skip excessive quadratic scans
            if len(candidates) > 250:
                candidates = candidates[:250]
        m = len(candidates)
        for i in range(m):
            u = candidates[i]
            for j in range(i + 1, m):
                v = candidates[j]
                key = (u, v) if u < v else (v, u)
                if key in checked_pairs:
                    continue
                checked_pairs.add(key)

                # Keep before/after counterparts of the SAME bug-fix pair separate!
                if pair_ids[u] and pair_ids[u] == pair_ids[v]:
                    continue
                if sample_types[u] != sample_types[v]:
                    continue

                if jaccard_similarity(shingles_list[u], shingles_list[v]) >= near_dup_threshold:
                    _union(u, v)

    clusters: Dict[int, List[int]] = {}
    for i in range(n):
        clusters.setdefault(_find(i), []).append(i)

    final_indices: List[int] = []
    cluster_labels: Dict[int, str] = {}
    multi_clusters = 0

    for root, members in clusters.items():
        if len(members) == 1:
            idx = members[0]
            final_indices.append(idx)
            cluster_labels[idx] = f"nd_{idx}"
            continue

        multi_clusters += 1
        grp = work.loc[members]
        if grp["label"].nunique() > 1:
            stats["near_dup_conflicts_removed"] += int(len(grp))
            continue

        rep_idx = _pick_representative_index(grp)
        final_indices.append(rep_idx)
        cluster_labels[rep_idx] = f"nd_cluster_{root}"
        stats["near_dup_duplicates_removed"] += int(len(grp) - 1)

    final_indices.sort()
    work["near_dup_cluster_id"] = [cluster_labels.get(i, f"nd_{i}") for i in range(n)]
    work = work.loc[final_indices].drop(columns=["normalized_code"]).reset_index(drop=True)

    stats["near_dup_clusters_detected"] = multi_clusters
    stats["output_count"] = int(len(work))
    return work, stats
