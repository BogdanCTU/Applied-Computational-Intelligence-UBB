"""Stage-separated evaluation metrics (candidate generation + final matching)."""

from __future__ import annotations

import resource
import sys
import tracemalloc
from dataclasses import dataclass, asdict
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from kroma.metrics.scoring import calculate_metrics


@dataclass
class CandidateStageMetrics:
    total_ground_truth_positives: int
    total_candidate_pairs: int
    candidate_positives_covered: int
    candidate_generation_recall: float
    top_k: int

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class MatchingEvaluationReport:
    experiment_id: str
    mode: str
    dataset: str
    model: str
    embedding_model: str
    reproduction_classification: str
    confidence_threshold: float
    candidate_stage: Dict[str, Any]
    true_positives: int
    false_positives: int
    false_negatives: int
    true_negatives: int
    precision: float
    recall: float
    f1: float
    raw_precision: float
    raw_recall: float
    raw_f1: float
    llm_calls: int
    accepted_matches: int
    rejected_matches: int
    uncertain_matches: int
    invalid_responses: int
    average_inference_latency_ms: float
    total_execution_time_s: float
    input_tokens: int
    output_tokens: int
    total_tokens: int
    peak_memory_mb: float
    timings: Dict[str, float]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def compute_candidate_generation_metrics(
    all_ground_truth_positives: Set[Tuple[str, str]],
    candidate_pairs: Sequence[Tuple[Tuple[str, str], Tuple[str, str], str]],
    top_k: int,
) -> CandidateStageMetrics:
    """Measure how many ground-truth positive pairs survive candidate filtering."""
    cand_pair_keys = {(s[0], t[0]) for s, t, _ in candidate_pairs}
    covered = len(all_ground_truth_positives & cand_pair_keys)
    total_pos = len(all_ground_truth_positives)
    recall = (covered / total_pos) if total_pos else 0.0
    return CandidateStageMetrics(
        total_ground_truth_positives=total_pos,
        total_candidate_pairs=len(candidate_pairs),
        candidate_positives_covered=covered,
        candidate_generation_recall=round(recall, 6),
        top_k=top_k,
    )


def get_peak_memory_mb() -> float:
    """Return peak process RSS in MB (macOS reports ru_maxrss in bytes, Linux in KB)."""
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform == "darwin":
        rss_mb = rss / (1024.0 * 1024.0)
    else:
        rss_mb = rss / 1024.0
    if tracemalloc.is_tracing():
        _, peak_py = tracemalloc.get_traced_memory()
        rss_mb = max(rss_mb, peak_py / (1024.0 * 1024.0))
    return round(rss_mb, 2)


def compute_full_evaluation(
    *,
    experiment_id: str,
    mode: str,
    dataset: str,
    model: str,
    embedding_model: str,
    reproduction_classification: str,
    candidate_stage: CandidateStageMetrics,
    rows: List[Dict[str, Any]],
    total_execution_time_s: float,
    timings: Dict[str, float],
    confidence_threshold: float = 8.5,
    peak_memory_mb: Optional[float] = None,
) -> MatchingEvaluationReport:
    """Compute final P/R/F1, ungated raw P/R/F1, confusion counts, latency, tokens, and memory."""
    y_true = [int(r["true_relation"]) for r in rows]
    y_pred = [int(r["pred_relation"]) for r in rows]
    y_raw = [int(r.get("raw_prediction", r["pred_relation"])) for r in rows]
    precision, recall, f1 = calculate_metrics(y_true, y_pred, positive_label=1)
    raw_precision, raw_recall, raw_f1 = calculate_metrics(y_true, y_raw, positive_label=1)

    tp = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 1 and yp == 1)
    fp = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 0 and yp == 1)
    fn = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 1 and yp == 0)
    tn = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 0 and yp == 0)

    # Also account for true positives dropped BEFORE LLM inference by candidate filtering
    # when evaluating end-to-end recall relative to the dataset's full positive set.
    accepted = sum(1 for r in rows if r.get("status") == "accepted")
    rejected = sum(1 for r in rows if r.get("status") == "rejected")
    uncertain = sum(1 for r in rows if r.get("status") == "uncertain")
    invalid = sum(1 for r in rows if not r.get("valid", True))

    latencies = [float(r.get("latency_ms", 0.0)) for r in rows if r.get("latency_ms") is not None]
    avg_lat = round(sum(latencies) / len(latencies), 2) if latencies else 0.0

    in_tok = sum(int(r.get("api_metrics", {}).get("input_token", 0)) for r in rows)
    out_tok = sum(int(r.get("api_metrics", {}).get("output_token", 0)) for r in rows)
    calls = sum(int(r.get("api_metrics", {}).get("api_calls", r.get("api_metrics", {}).get("api_call_cnt", 0))) for r in rows)

    return MatchingEvaluationReport(
        experiment_id=experiment_id,
        mode=mode,
        dataset=dataset,
        model=model,
        embedding_model=embedding_model,
        reproduction_classification=reproduction_classification,
        confidence_threshold=confidence_threshold,
        candidate_stage=candidate_stage.to_dict(),
        true_positives=tp,
        false_positives=fp,
        false_negatives=fn,
        true_negatives=tn,
        precision=round(precision, 6),
        recall=round(recall, 6),
        f1=round(f1, 6),
        raw_precision=round(raw_precision, 6),
        raw_recall=round(raw_recall, 6),
        raw_f1=round(raw_f1, 6),
        llm_calls=calls,
        accepted_matches=accepted,
        rejected_matches=rejected,
        uncertain_matches=uncertain,
        invalid_responses=invalid,
        average_inference_latency_ms=avg_lat,
        total_execution_time_s=round(total_execution_time_s, 3),
        input_tokens=in_tok,
        output_tokens=out_tok,
        total_tokens=in_tok + out_tok,
        peak_memory_mb=peak_memory_mb if peak_memory_mb is not None else get_peak_memory_mb(),
        timings={k: round(float(v), 4) for k, v in timings.items()},
    )
