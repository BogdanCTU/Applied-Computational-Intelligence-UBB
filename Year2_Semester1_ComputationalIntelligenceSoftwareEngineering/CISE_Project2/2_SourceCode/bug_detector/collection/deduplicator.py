"""Dataset deduplication, cross-label contamination protection, and pair consistency validation."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from bug_detector.collection.models import DatasetSampleRecord, ExclusionRecord
from bug_detector.preprocessing.normalizer import python_fallback_tokenize


def deduplicate_and_validate_records(
    records: list[DatasetSampleRecord],
    drop_orphaned_pairs: bool = False,
) -> tuple[list[DatasetSampleRecord], list[ExclusionRecord], dict[str, int]]:
    """
    Validate and deduplicate dataset records:
    1. Detect normalized source_hash collisions across opposite labels -> exclude BOTH sides.
    2. Detect duplicate source_hash within the same label -> keep canonical first record.
    3. Optionally drop orphaned half-pairs when one side of a pair_id was removed.
    """
    exclusions: list[ExclusionRecord] = []
    labels_by_source_hash: dict[str, set[int]] = defaultdict(set)
    labels_by_struct_hash: dict[str, set[int]] = defaultdict(set)

    for rec in records:
        labels_by_source_hash[rec.source_hash].add(rec.label)
        if rec.structural_hash:
            labels_by_struct_hash[rec.structural_hash].add(rec.label)

    conflicted_source_hashes = {h for h, lbls in labels_by_source_hash.items() if len(lbls) > 1}
    conflicted_struct_hashes = {h for h, lbls in labels_by_struct_hash.items() if len(lbls) > 1}

    seen_source_hashes: set[str] = set()
    seen_sample_ids: set[str] = set()
    kept: list[DatasetSampleRecord] = []
    cross_label_excluded = 0
    same_label_dups_removed = 0

    for rec in records:
        if rec.sample_id in seen_sample_ids:
            same_label_dups_removed += 1
            exclusions.append(
                ExclusionRecord(
                    source_origin=rec.source_origin,
                    repository_id=rec.repository_id,
                    external_ref=rec.sample_id,
                    file_path=rec.file_path,
                    method_name=rec.method_name,
                    exclusion_reason="duplicate_sample_id",
                    details=f"sample_id={rec.sample_id}",
                )
            )
            continue
        if rec.source_hash in conflicted_source_hashes or (
            rec.structural_hash and rec.structural_hash in conflicted_struct_hashes
        ):
            cross_label_excluded += 1
            exclusions.append(
                ExclusionRecord(
                    source_origin=rec.source_origin,
                    repository_id=rec.repository_id,
                    external_ref=rec.sample_id,
                    file_path=rec.file_path,
                    method_name=rec.method_name,
                    exclusion_reason="cross_label_hash_conflict",
                    details=f"source_hash={rec.source_hash[:12]} label={rec.label}",
                )
            )
            continue

        if rec.source_hash in seen_source_hashes:
            same_label_dups_removed += 1
            exclusions.append(
                ExclusionRecord(
                    source_origin=rec.source_origin,
                    repository_id=rec.repository_id,
                    external_ref=rec.sample_id,
                    file_path=rec.file_path,
                    method_name=rec.method_name,
                    exclusion_reason="duplicate_source_hash",
                    details=f"source_hash={rec.source_hash[:12]}",
                )
            )
            continue

        seen_source_hashes.add(rec.source_hash)
        seen_sample_ids.add(rec.sample_id)
        kept.append(rec)

    orphaned_removed = 0
    if drop_orphaned_pairs:
        pair_labels: dict[str, set[int]] = defaultdict(set)
        for rec in kept:
            if rec.pair_id:
                pair_labels[rec.pair_id].add(rec.label)
        incomplete_pairs = {pid for pid, lbls in pair_labels.items() if len(lbls) < 2}
        if incomplete_pairs:
            final_kept: list[DatasetSampleRecord] = []
            for rec in kept:
                if rec.pair_id and rec.pair_id in incomplete_pairs:
                    orphaned_removed += 1
                    exclusions.append(
                        ExclusionRecord(
                            source_origin=rec.source_origin,
                            repository_id=rec.repository_id,
                            external_ref=rec.sample_id,
                            file_path=rec.file_path,
                            method_name=rec.method_name,
                            exclusion_reason="orphaned_pair_partner",
                            details=f"pair_id={rec.pair_id}",
                        )
                    )
                else:
                    final_kept.append(rec)
            kept = final_kept

    dup_stats = {
        "input_records": len(records),
        "retained_records": len(kept),
        "cross_label_hash_conflicts_excluded": cross_label_excluded,
        "same_label_duplicates_removed": same_label_dups_removed,
        "orphaned_pair_partners_removed": orphaned_removed,
    }
    return kept, exclusions, dup_stats


def _token_ngrams(tokens: list[str], n: int = 5) -> set[tuple[str, ...]]:
    if len(tokens) < n:
        return {tuple(tokens)} if tokens else set()
    return {tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}


def detect_and_filter_near_duplicates(
    records: list[DatasetSampleRecord],
    similarity_threshold: float = 0.90,
    ngram_size: int = 5,
) -> tuple[list[DatasetSampleRecord], list[ExclusionRecord], dict[str, Any]]:
    """
    Detect near-duplicate methods using normalized token n-gram Jaccard similarity:
      - Preserves intentional pre-fix/post-fix pairs sharing `pair_id` (while measuring twin similarity).
      - Removes cross-repository near-duplicates (Jaccard >= similarity_threshold across different repos)
        to prevent copy-paste / vendored file leakage across splits.
    """
    ngram_sets: list[set[tuple[str, ...]]] = []
    inverted: dict[tuple[str, ...], list[int]] = defaultdict(list)

    for idx, rec in enumerate(records):
        toks = list((rec.features_payload or {}).get("tokens_normalized") or [])
        if not toks:
            toks = python_fallback_tokenize(rec.normalized_source or rec.source_code)
        ngs = _token_ngrams(toks, n=ngram_size)
        ngram_sets.append(ngs)
        for ng in ngs:
            inverted[ng].append(idx)

    # Ignore hyper-frequent boilerplate n-grams (> 80 occurrences) for candidate generation
    max_df = max(80, int(0.05 * len(records)))
    removed_indices: set[int] = set()
    exclusions: list[ExclusionRecord] = []
    within_repo_nonpair_near_dups = 0

    for i, rec_i in enumerate(records):
        if i in removed_indices:
            continue
        ngs_i = ngram_sets[i]
        if not ngs_i:
            continue
        cand_counts: dict[int, int] = defaultdict(int)
        for ng in ngs_i:
            postings = inverted.get(ng, ())
            if len(postings) > max_df:
                continue
            for j in postings:
                if j > i and j not in removed_indices:
                    cand_counts[j] += 1

        min_overlap = max(1, int(similarity_threshold * len(ngs_i) * 0.5))
        for j, inter_approx in cand_counts.items():
            if inter_approx < min_overlap:
                continue
            rec_j = records[j]
            if rec_i.pair_id and rec_j.pair_id and rec_i.pair_id == rec_j.pair_id:
                continue
            ngs_j = ngram_sets[j]
            union_sz = len(ngs_i | ngs_j)
            if union_sz == 0:
                continue
            jac = len(ngs_i & ngs_j) / union_sz
            if jac >= similarity_threshold:
                if rec_i.repository_id != rec_j.repository_id:
                    removed_indices.add(j)
                    exclusions.append(
                        ExclusionRecord(
                            source_origin=rec_j.source_origin,
                            repository_id=rec_j.repository_id,
                            external_ref=rec_j.sample_id,
                            file_path=rec_j.file_path,
                            method_name=rec_j.method_name,
                            exclusion_reason="cross_repo_near_duplicate",
                            details=f"jaccard={jac:.3f} matched_repo={rec_i.repository_id}",
                        )
                    )
                else:
                    within_repo_nonpair_near_dups += 1

    kept = [rec for idx, rec in enumerate(records) if idx not in removed_indices]

    # Measure intentional pre/post-fix twin similarity separately
    by_pair: dict[str, list[int]] = defaultdict(list)
    for idx, rec in enumerate(kept):
        if rec.pair_id:
            by_pair[rec.pair_id].append(idx)
    pair_jaccards: list[float] = []
    for idxs in by_pair.values():
        if len(idxs) == 2:
            a, b = ngram_sets[idxs[0]], ngram_sets[idxs[1]]
            u = len(a | b)
            if u > 0:
                pair_jaccards.append(len(a & b) / u)
    pair_jaccards.sort()
    median_twin = pair_jaccards[len(pair_jaccards) // 2] if pair_jaccards else None
    mean_twin = sum(pair_jaccards) / len(pair_jaccards) if pair_jaccards else None

    stats: dict[str, Any] = {
        "similarity_threshold": similarity_threshold,
        "ngram_size": ngram_size,
        "input_records": len(records),
        "retained_records": len(kept),
        "cross_repo_near_duplicates_removed": len(removed_indices),
        "within_repo_nonpair_near_duplicates": within_repo_nonpair_near_dups,
        "complete_verified_pairs": len(pair_jaccards),
        "paired_twin_mean_5gram_jaccard": round(mean_twin, 4) if mean_twin is not None else None,
        "paired_twin_median_5gram_jaccard": round(median_twin, 4) if median_twin is not None else None,
    }
    return kept, exclusions, stats
