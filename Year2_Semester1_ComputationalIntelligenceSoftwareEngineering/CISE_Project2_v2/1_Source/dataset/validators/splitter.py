"""Leakage-free grouped stratified splitting and split integrity verification."""

from __future__ import annotations

import hashlib
import random
import re
from typing import Any, Dict, List, Set, Tuple

import pandas as pd

from application.config import SplitConfig
from dataset.preprocessors.csharp_parser import normalize_csharp_code, tokenize_for_shingles
from dataset.validators.deduplicator import compute_shingles, compute_simhash64, jaccard_similarity
from dataset.validators.provenance import canonicalize_repo_family, load_baseline_benchmark_exclusions
from utilities.io_utils import sha256_text


class LeakageError(RuntimeError):
    """Raised when cross-split data leakage is detected."""


def _build_component_groups(
    df: pd.DataFrame,
    group_by_repository: bool,
) -> List[List[int]]:
    """Use Union-Find to group samples that must stay in the same dataset split."""
    n = len(df)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            if ra < rb:
                parent[rb] = ra
            else:
                parent[ra] = rb

    def union_by_key(values: List[str]) -> None:
        first_seen: Dict[str, int] = {}
        for idx, val in enumerate(values):
            key = (val or "").strip()
            if not key:
                continue
            if key in first_seen:
                union(first_seen[key], idx)
            else:
                first_seen[key] = idx

    # Always group by exact, whitespace, normalized hashes, near_dup_cluster_id, pair_id, commit SHAs, parent_sample_id links
    exact_hashes = df["exact_hash"].tolist() if "exact_hash" in df.columns else df["code"].map(sha256_text).tolist()
    ws_hashes = (
        df["whitespace_hash"].tolist()
        if "whitespace_hash" in df.columns
        else df["code"].map(lambda c: sha256_text(re.sub(r"\s+", " ", str(c)).strip())).tolist()
    )
    norm_hashes = (
        df["normalized_hash"].tolist()
        if "normalized_hash" in df.columns
        else df["code"].map(lambda c: sha256_text(normalize_csharp_code(c))).tolist()
    )
    union_by_key(exact_hashes)
    union_by_key(ws_hashes)
    union_by_key(norm_hashes)

    for col in ("near_dup_cluster_id", "pair_id", "commit_id", "fixed_commit_sha", "parent_commit_sha"):
        if col in df.columns:
            union_by_key(df[col].astype(str).tolist())

    # Connect parent_sample_id <-> sample_id links explicitly
    sample_id_to_idx = {str(sid): idx for idx, sid in enumerate(df["sample_id"].tolist())}
    for idx, psid in enumerate(df["parent_sample_id"].astype(str).tolist()):
        if psid and psid in sample_id_to_idx:
            union(idx, sample_id_to_idx[psid])

    if group_by_repository:
        raw_repos = df["repository"].astype(str).tolist()
        norm_repos = [r.strip().lower() for r in raw_repos]
        union_by_key(norm_repos)
        repo_tails = [
            (r.split("/")[-1] if len(r.split("/")[-1]) >= 4 else r)
            for r in norm_repos
        ]
        union_by_key(repo_tails)
        if "repo_family" in df.columns:
            families = [
                (str(f).strip().lower() if str(f).strip() else canonicalize_repo_family(r))
                for f, r in zip(df["repo_family"].tolist(), norm_repos)
            ]
        else:
            families = [canonicalize_repo_family(r) for r in norm_repos]
        union_by_key(families)

    groups: Dict[int, List[int]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    return list(groups.values())


def _assign_groups_greedy(
    df: pd.DataFrame,
    groups: List[List[int]],
    config: SplitConfig,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Assign connected components deterministically to train/val/test optimizing ratios & balance."""
    total_n = len(df)
    total_bugged = int((df["label"] == 1).sum())
    total_clean = int((df["label"] == 0).sum())
    total_classes = int((df["sample_type"] == "Class").sum())

    ratios = {
        "train": config.train_ratio,
        "val": config.val_ratio,
        "test": config.test_ratio,
    }
    target_n = {k: max(1.0, total_n * r) for k, r in ratios.items()}
    target_bug = {k: total_bugged * r for k, r in ratios.items()}
    target_clean = {k: total_clean * r for k, r in ratios.items()}
    target_cls = {k: total_classes * r for k, r in ratios.items()}

    rng = random.Random(config.seed)
    # Sort deterministically by size descending with seeded tie-break
    shuffled = list(groups)
    shuffled.sort(
        key=lambda g: (
            -len(g),
            hashlib.sha256(f"{config.seed}:{df.loc[g[0], 'sample_id']}".encode()).hexdigest(),
        )
    )
    # Mix medium/small groups slightly via deterministic jitter
    large = [g for g in shuffled if len(g) > max(2, total_n * 0.03)]
    rest = [g for g in shuffled if len(g) <= max(2, total_n * 0.03)]
    rng.shuffle(rest)
    ordered_groups = large + rest

    assigned: Dict[str, List[int]] = {"train": [], "val": [], "test": []}
    cur_n = {"train": 0, "val": 0, "test": 0}
    cur_bug = {"train": 0, "val": 0, "test": 0}
    cur_clean = {"train": 0, "val": 0, "test": 0}
    cur_cls = {"train": 0, "val": 0, "test": 0}

    labels = df["label"].tolist()
    stypes = df["sample_type"].tolist()

    for grp in ordered_groups:
        g_n = len(grp)
        g_bug = sum(1 for i in grp if labels[i] == 1)
        g_clean = g_n - g_bug
        g_cls = sum(1 for i in grp if stypes[i] == "Class")

        best_split = "train"
        best_score = float("-inf")
        for split_name in ("train", "val", "test"):
            rem_n = (target_n[split_name] - cur_n[split_name]) / target_n[split_name]
            rem_bug = (
                (target_bug[split_name] - cur_bug[split_name]) / max(1.0, target_bug[split_name])
                if g_bug > 0
                else 0.0
            )
            rem_clean = (
                (target_clean[split_name] - cur_clean[split_name]) / max(1.0, target_clean[split_name])
                if g_clean > 0
                else 0.0
            )
            rem_cls = (
                (target_cls[split_name] - cur_cls[split_name]) / max(1.0, target_cls[split_name])
                if g_cls > 0 and total_classes > 0
                else 0.0
            )
            # Penalize overshooting target size strongly so train doesn't swallow everything
            overshoot_penalty = max(0.0, (cur_n[split_name] + g_n - target_n[split_name]) / target_n[split_name]) * 1.5
            score = rem_n * 2.0 + rem_bug * 1.0 + rem_clean * 1.0 + rem_cls * 0.5 - overshoot_penalty
            if score > best_score:
                best_score = score
                best_split = split_name

        assigned[best_split].extend(grp)
        cur_n[best_split] += g_n
        cur_bug[best_split] += g_bug
        cur_clean[best_split] += g_clean
        cur_cls[best_split] += g_cls

    train_df = df.loc[sorted(assigned["train"])].reset_index(drop=True)
    val_df = df.loc[sorted(assigned["val"])].reset_index(drop=True)
    test_df = df.loc[sorted(assigned["test"])].reset_index(drop=True)
    return train_df, val_df, test_df


def _splits_have_valid_classes(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
    min_per_class: int,
) -> bool:
    for split_df in (train_df, val_df, test_df):
        if split_df.empty:
            return False
        counts = split_df["label"].value_counts().to_dict()
        if counts.get(0, 0) < min_per_class or counts.get(1, 0) < min_per_class:
            return False
    return True


def verify_no_leakage(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
    require_repo_disjoint: bool = True,
    near_dup_threshold: float = 0.90,
    check_baseline_benchmark: bool = False,
) -> Dict[str, Any]:
    """Verify zero cross-split leakage across exact, whitespace, normalized, pair, commit, repo_family, and near-dup checks."""
    splits = {"train": train_df, "val": val_df, "test": test_df}
    violations: List[str] = []

    def _check_disjoint(col_or_fn: Any, label: str, ignore_empty: bool = True) -> None:
        sets: Dict[str, Set[str]] = {}
        for name, sdf in splits.items():
            if callable(col_or_fn):
                vals = col_or_fn(sdf)
            elif col_or_fn in sdf.columns:
                vals = sdf[col_or_fn].astype(str).tolist()
            else:
                vals = []
            s = {v.strip() for v in vals if (not ignore_empty or (v and v.strip()))}
            sets[name] = s

        pairs = [("train", "val"), ("train", "test"), ("val", "test")]
        for a, b in pairs:
            overlap = sets[a] & sets[b]
            if overlap:
                violations.append(
                    f"{label} overlap between {a} and {b}: {len(overlap)} shared keys (e.g. {sorted(overlap)[:3]})"
                )

    _check_disjoint(lambda d: d["code"].map(sha256_text).tolist(), "Exact code hash")
    _check_disjoint(
        lambda d: d["code"].map(lambda c: sha256_text(re.sub(r"\s+", " ", str(c)).strip())).tolist(),
        "Whitespace-normalized code hash",
    )
    _check_disjoint(
        lambda d: d["code"].map(lambda c: sha256_text(normalize_csharp_code(c))).tolist(),
        "Normalized code hash",
    )
    _check_disjoint("pair_id", "Bug-fix pair_id")
    _check_disjoint("commit_id", "Commit ID")
    for sha_col in ("fixed_commit_sha", "parent_commit_sha"):
        if sha_col in train_df.columns:
            _check_disjoint(sha_col, sha_col)
    if "near_dup_cluster_id" in train_df.columns:
        _check_disjoint("near_dup_cluster_id", "Near-duplicate cluster ID")

    # Parent sample ID links
    split_sids = {
        name: set(sdf["sample_id"].astype(str).tolist()) for name, sdf in splits.items()
    }
    for name, sdf in splits.items():
        parents = {p for p in sdf["parent_sample_id"].astype(str).tolist() if p}
        for other_name, other_sids in split_sids.items():
            if other_name == name:
                continue
            cross_parent = parents & other_sids
            if cross_parent:
                violations.append(
                    f"parent_sample_id in {name} links to sample_id in {other_name}: {len(cross_parent)}"
                )

    if require_repo_disjoint:
        _check_disjoint(
            lambda d: [r.strip().lower() for r in d["repository"].astype(str).tolist()],
            "Repository (case-normalized)",
        )
        _check_disjoint(
            lambda d: [
                (r.strip().lower().split("/")[-1] if len(r.strip().lower().split("/")[-1]) >= 4 else r.strip().lower())
                for r in d["repository"].astype(str).tolist()
            ],
            "Repository tail",
        )
        _check_disjoint(
            lambda d: [
                (
                    str(f).strip().lower()
                    if ("repo_family" in d.columns and str(f).strip())
                    else canonicalize_repo_family(str(r))
                )
                for f, r in zip(
                    d["repo_family"].tolist() if "repo_family" in d.columns else [""] * len(d),
                    d["repository"].astype(str).tolist(),
                )
            ],
            "Repository family",
        )

    if check_baseline_benchmark:
        ex = load_baseline_benchmark_exclusions()
        if ex["repositories"] or ex["exact_hashes"]:
            for sp_name, sdf in (("train", train_df), ("val", val_df)):
                sp_repos = {str(r).strip().lower() for r in sdf["repository"].astype(str).tolist() if str(r).strip()}
                sp_fams = {
                    canonicalize_repo_family(str(r)) for r in sp_repos
                }
                if "repo_family" in sdf.columns:
                    sp_fams.update(str(f).strip().lower() for f in sdf["repo_family"].astype(str).tolist() if str(f).strip())
                sp_eh = set(sdf["code"].astype(str).map(sha256_text).tolist())
                sp_nh = set(sdf["code"].astype(str).map(lambda c: sha256_text(normalize_csharp_code(c))).tolist())
                if sp_repos & ex["repositories"]:
                    violations.append(f"Baseline benchmark repository leaked into {sp_name}: {sorted(sp_repos & ex['repositories'])[:3]}")
                if sp_fams & ex["repo_families"]:
                    violations.append(f"Baseline benchmark repo_family leaked into {sp_name}: {sorted(sp_fams & ex['repo_families'])[:3]}")
                if sp_eh & ex["exact_hashes"]:
                    violations.append(f"Baseline benchmark exact code leaked into {sp_name}: {len(sp_eh & ex['exact_hashes'])}")
                if sp_nh & ex["normalized_hashes"]:
                    violations.append(f"Baseline benchmark normalized code leaked into {sp_name}: {len(sp_nh & ex['normalized_hashes'])}")

    # Cross-split near-duplicate LSH scan
    all_rows: List[Tuple[str, Set[str], int]] = []
    buckets: Dict[Tuple[int, int], List[int]] = {}
    for split_name, sdf in splits.items():
        for code in sdf["code"].astype(str).tolist():
            tokens = tokenize_for_shingles(code)
            shingles = compute_shingles(tokens, k=5)
            simhash = compute_simhash64(shingles)
            idx = len(all_rows)
            all_rows.append((split_name, shingles, simhash))
            for band in range(4):
                buckets.setdefault((band, (simhash >> (band * 16)) & 0xFFFF), []).append(idx)

    cross_split_near_dups = 0
    seen_pairs: Set[Tuple[int, int]] = set()
    for cands in buckets.values():
        if len(cands) > 250:
            cands = cands[:250]
        for i in range(len(cands)):
            u = cands[i]
            for j in range(i + 1, len(cands)):
                v = cands[j]
                if all_rows[u][0] == all_rows[v][0]:
                    continue
                k = (u, v) if u < v else (v, u)
                if k in seen_pairs:
                    continue
                seen_pairs.add(k)
                if jaccard_similarity(all_rows[u][1], all_rows[v][1]) >= near_dup_threshold:
                    cross_split_near_dups += 1

    if cross_split_near_dups > 0:
        violations.append(
            f"Cross-split near-duplicate pairs detected (Jaccard >= {near_dup_threshold}): {cross_split_near_dups}"
        )

    if violations:
        raise LeakageError("Data leakage verification failed:\n - " + "\n - ".join(violations))

    return {
        "leakage_checks_passed": True,
        "repository_disjoint": require_repo_disjoint,
        "repository_family_disjoint": require_repo_disjoint,
        "baseline_benchmark_isolated": bool(check_baseline_benchmark),
        "cross_split_near_dups": 0,
        "split_sizes": {k: int(len(v)) for k, v in splits.items()},
    }


def split_dataset(
    df: pd.DataFrame,
    config: SplitConfig | None = None,
    near_dup_threshold: float = 0.90,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, Dict[str, Any]]:
    """Split dataset into train/val/test without data leakage."""
    cfg = config or SplitConfig()
    if len(df) < 6:
        raise ValueError(f"Dataset too small to split into train/val/test (rows={len(df)}).")

    work = df.copy().reset_index(drop=True)
    if "exact_hash" not in work.columns:
        work["exact_hash"] = work["code"].map(sha256_text)
    if "normalized_hash" not in work.columns:
        work["normalized_hash"] = work["code"].map(
            lambda c: sha256_text(normalize_csharp_code(c))
        )

    min_cls = min(
        cfg.min_class_count_per_split,
        max(1, int((work["label"] == 0).sum()) // 6),
        max(1, int((work["label"] == 1).sum()) // 6),
    )

    strategy = "repository_grouped"
    repo_disjoint = cfg.group_by == "repository"
    groups = _build_component_groups(work, group_by_repository=repo_disjoint)
    train_df, val_df, test_df = _assign_groups_greedy(work, groups, cfg)

    fallback_reason = ""
    if repo_disjoint and not _splits_have_valid_classes(train_df, val_df, test_df, min_cls):
        fallback_reason = (
            "Repository-grouped splitting produced insufficient class representation in at least one split; "
            "fell back to commit/pair/duplicate-grouped splitting."
        )
        strategy = "commit_pair_grouped_fallback"
        repo_disjoint = False
        groups = _build_component_groups(work, group_by_repository=False)
        train_df, val_df, test_df = _assign_groups_greedy(work, groups, cfg)

    if not _splits_have_valid_classes(train_df, val_df, test_df, 1):
        raise ValueError(
            "Unable to produce train/val/test splits containing both Clean and Bugged classes."
        )

    leakage_report = verify_no_leakage(
        train_df,
        val_df,
        test_df,
        require_repo_disjoint=repo_disjoint,
        near_dup_threshold=near_dup_threshold,
    )

    split_meta = {
        "split_strategy": strategy,
        "fallback_reason": fallback_reason,
        "seed": cfg.seed,
        "target_ratios": {
            "train": cfg.train_ratio,
            "val": cfg.val_ratio,
            "test": cfg.test_ratio,
        },
        "actual_counts": {
            "train": {
                "total": int(len(train_df)),
                "clean": int((train_df["label"] == 0).sum()),
                "bugged": int((train_df["label"] == 1).sum()),
                "repositories": int(train_df["repository"].nunique()),
            },
            "val": {
                "total": int(len(val_df)),
                "clean": int((val_df["label"] == 0).sum()),
                "bugged": int((val_df["label"] == 1).sum()),
                "repositories": int(val_df["repository"].nunique()),
            },
            "test": {
                "total": int(len(test_df)),
                "clean": int((test_df["label"] == 0).sum()),
                "bugged": int((test_df["label"] == 1).sum()),
                "repositories": int(test_df["repository"].nunique()),
            },
        },
        **leakage_report,
    }
    return train_df, val_df, test_df, split_meta
