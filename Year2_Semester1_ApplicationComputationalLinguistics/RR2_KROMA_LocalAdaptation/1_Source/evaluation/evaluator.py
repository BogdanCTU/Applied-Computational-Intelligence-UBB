"""Stage-separated evaluation metrics (candidate generation + final matching)."""

from __future__ import annotations

import hashlib
import json
import sys
import tracemalloc
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

try:
    import resource
except ImportError:
    resource = None  # Windows does not provide POSIX `resource`.

from ..core.scoring import calculate_metrics


@dataclass
class CandidateStageMetrics:
    total_ground_truth_positives: int
    evaluated_split_positives: int
    full_ontology_candidate_pool_size: int
    total_candidate_pairs: int
    pruned_eval_pairs: int
    candidate_positives_covered: int
    candidate_positives_covered_in_split: int
    candidate_generation_recall: float
    candidate_generation_recall_in_split: float
    top_k: int
    benchmark_sample_positives: Optional[int] = None
    filter_candidates_by_topk: bool = False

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
    calibration_protocol: str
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
    average_precision: float
    precision_recall_curve: List[Dict[str, float]]
    llm_calls: int
    llm_request_count: int
    evaluated_pair_count: int
    pruned_pair_count: int
    accepted_matches: int
    rejected_matches: int
    uncertain_matches: int
    invalid_responses: int
    average_inference_latency_ms: float
    average_llm_time_per_request_ms: float
    average_llm_time_per_evaluated_pair_ms: float
    total_llm_inference_time_s: float
    total_execution_time_s: float
    debate_n_agents: int
    debate_n_rounds: int
    debate_calls_per_pair: int
    input_tokens: int
    output_tokens: int
    total_tokens: int
    peak_memory_mb: float
    timings: Dict[str, float]
    evaluated_pair_ids: List[List[str]] = field(default_factory=list)
    evaluation_manifest_sha256: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def compute_candidate_generation_metrics(
    all_ground_truth_positives: Set[Tuple[str, str]],
    candidate_pairs: Sequence[Tuple[Tuple[str, str], Tuple[str, str], str]],
    top_k: int,
    *,
    evaluated_split_positives: Optional[Set[Tuple[str, str]]] = None,
    benchmark_sample_positives: Optional[int] = None,
    filter_candidates_by_topk: bool = False,
    full_ontology_candidate_pool_size: int = 0,
    total_evaluated_pairs: Optional[int] = None,
) -> CandidateStageMetrics:
    """Compute candidate recall against the COMPLETE reference alignment set and evaluated split."""
    cand_pair_keys = {(s[0], t[0]) for s, t, _ in candidate_pairs}
    covered_full = len(all_ground_truth_positives & cand_pair_keys)
    total_full_pos = len(all_ground_truth_positives)
    recall_full = (covered_full / total_full_pos) if total_full_pos else 0.0

    split_pos_set = evaluated_split_positives if evaluated_split_positives is not None else all_ground_truth_positives
    covered_split = len(split_pos_set & cand_pair_keys)
    total_split_pos = len(split_pos_set)
    recall_split = (covered_split / total_split_pos) if total_split_pos else 0.0

    surviving_count = len(candidate_pairs)
    eval_total = total_evaluated_pairs if total_evaluated_pairs is not None else surviving_count
    pruned_count = max(0, eval_total - surviving_count)

    return CandidateStageMetrics(
        total_ground_truth_positives=total_full_pos,
        evaluated_split_positives=total_split_pos,
        full_ontology_candidate_pool_size=full_ontology_candidate_pool_size,
        total_candidate_pairs=surviving_count,
        pruned_eval_pairs=pruned_count,
        candidate_positives_covered=covered_full,
        candidate_positives_covered_in_split=covered_split,
        candidate_generation_recall=round(recall_full, 6),
        candidate_generation_recall_in_split=round(recall_split, 6),
        top_k=top_k,
        benchmark_sample_positives=benchmark_sample_positives,
        filter_candidates_by_topk=filter_candidates_by_topk,
    )


def _get_windows_peak_rss_mb() -> float:
    """Query PeakWorkingSetSize via Win32 GetProcessMemoryInfo in MB."""
    import ctypes
    from ctypes import wintypes

    class _ProcessMemoryCounters(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    counters = _ProcessMemoryCounters()
    counters.cb = ctypes.sizeof(counters)
    handle = ctypes.windll.kernel32.GetCurrentProcess()
    if ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
        return counters.PeakWorkingSetSize / (1024.0 * 1024.0)
    return 0.0


def get_peak_memory_mb() -> float:
    """Return peak process RSS in MB across macOS, Linux, and Windows."""
    if resource is not None:
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        if sys.platform == "darwin":
            rss_mb = rss / (1024.0 * 1024.0)
        else:
            rss_mb = rss / 1024.0
    elif sys.platform == "win32":
        try:
            rss_mb = _get_windows_peak_rss_mb()
        except Exception:
            rss_mb = 0.0
    else:
        rss_mb = 0.0
    if tracemalloc.is_tracing():
        _, peak_py = tracemalloc.get_traced_memory()
        rss_mb = max(rss_mb, peak_py / (1024.0 * 1024.0))
    return round(rss_mb, 2)


def _continuous_match_score(row: Dict[str, Any]) -> float:
    """Derive a monotonic ranking score in [0, 1] for PR-curve and Average Precision."""
    if row.get("status") == "pruned_by_candidate_filter" or not row.get("valid", True):
        return 0.0
    conf = row.get("confidence")
    if conf is None:
        return 0.0
    c_norm = max(0.0, min(10.0, float(conf))) / 10.0
    raw_ans = int(row.get("raw_prediction", row.get("pred_relation", 0)))
    return c_norm if raw_ans == 1 else (1.0 - c_norm) * 0.49


def compute_precision_recall_curve_and_ap(
    y_true: Sequence[int],
    scores: Sequence[float],
) -> Tuple[float, List[Dict[str, float]]]:
    """Compute step-interpolated Average Precision (AP) and PR curve points."""
    total_pos = sum(1 for y in y_true if y == 1)
    if total_pos == 0 or not y_true:
        return 0.0, []

    paired = sorted(zip(scores, y_true), key=lambda x: -x[0])
    tp = 0
    fp = 0
    curve: List[Dict[str, float]] = []
    ap = 0.0
    prev_recall = 0.0

    for score, yt in paired:
        if yt == 1:
            tp += 1
        else:
            fp += 1
        prec = tp / (tp + fp)
        rec = tp / total_pos
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
        if rec > prev_recall:
            ap += (rec - prev_recall) * prec
            prev_recall = rec
        curve.append(
            {
                "score_threshold": round(float(score), 4),
                "precision": round(prec, 6),
                "recall": round(rec, 6),
                "f1": round(f1, 6),
            }
        )
    return round(ap, 6), curve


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
    calibration_protocol: str = "fixed_reference",
    ground_truth_map: Optional[Dict[Tuple[str, str], int]] = None,
    debate_n_agents: int = 1,
    debate_n_rounds: int = 1,
    peak_memory_mb: Optional[float] = None,
) -> MatchingEvaluationReport:
    """Compute final P/R/F1, AP/PR-curve, confusion counts, and clean LLM-only latency."""
    pair_ids: List[List[str]] = []
    y_true: List[int] = []
    y_pred: List[int] = []
    y_raw: List[int] = []
    scores: List[float] = []

    for r in rows:
        pid = (str(r["source"]), str(r["target"]))
        pair_ids.append([pid[0], pid[1]])
        if ground_truth_map is not None:
            yt = int(ground_truth_map[pid])
        else:
            yt = int(r["true_relation"])
        y_true.append(yt)
        y_pred.append(int(r["pred_relation"]))
        y_raw.append(int(r.get("raw_prediction", r["pred_relation"])))
        scores.append(_continuous_match_score(r))

    precision, recall, f1 = calculate_metrics(y_true, y_pred, positive_label=1)
    raw_precision, raw_recall, raw_f1 = calculate_metrics(y_true, y_raw, positive_label=1)
    ap, pr_curve = compute_precision_recall_curve_and_ap(y_true, scores)

    tp = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 1 and yp == 1)
    fp = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 0 and yp == 1)
    fn = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 1 and yp == 0)
    tn = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 0 and yp == 0)

    accepted = sum(1 for r in rows if r.get("status") == "accepted")
    rejected = sum(1 for r in rows if r.get("status") == "rejected")
    uncertain = sum(1 for r in rows if r.get("status") == "uncertain")
    invalid = sum(1 for r in rows if not r.get("valid", True))

    llm_rows = [r for r in rows if r.get("status") != "pruned_by_candidate_filter"]
    pruned_count = len(rows) - len(llm_rows)
    evaluated_pair_count = len(llm_rows)

    in_tok = sum(int(r.get("api_metrics", {}).get("input_token", 0)) for r in rows)
    out_tok = sum(int(r.get("api_metrics", {}).get("output_token", 0)) for r in rows)
    calls = sum(
        int(r.get("api_metrics", {}).get("api_calls", r.get("api_metrics", {}).get("api_call_cnt", 0)))
        for r in rows
    )

    # Separate per-pair LLM time from per-request LLM time; never include 0.0 ms pruned pairs
    pair_latencies_ms = [float(r.get("latency_ms", 0.0)) for r in llm_rows]
    per_call_latencies_ms: List[float] = []
    for r in llm_rows:
        call_list = r.get("per_call_latencies_ms")
        if isinstance(call_list, list) and call_list:
            per_call_latencies_ms.extend(float(x) for x in call_list)
        else:
            row_calls = int(r.get("api_metrics", {}).get("api_calls", r.get("api_metrics", {}).get("api_call_cnt", 1)))
            row_lat = float(r.get("latency_ms", 0.0))
            if row_calls > 0:
                per_call_latencies_ms.extend([row_lat / row_calls] * row_calls)

    total_llm_ms = sum(pair_latencies_ms)
    total_llm_s = round(total_llm_ms / 1000.0, 4)
    avg_pair_ms = round(total_llm_ms / evaluated_pair_count, 2) if evaluated_pair_count else 0.0
    if per_call_latencies_ms:
        avg_req_ms = round(sum(per_call_latencies_ms) / len(per_call_latencies_ms), 2)
    elif calls > 0:
        avg_req_ms = round(total_llm_ms / calls, 2)
    else:
        avg_req_ms = 0.0

    manifest_sha = hashlib.sha256(
        json.dumps(sorted(pair_ids), sort_keys=True).encode("utf-8")
    ).hexdigest()

    clean_timings = {k: round(float(v), 4) for k, v in timings.items()}
    clean_timings["total_pipeline_wall_clock_s"] = round(float(total_execution_time_s), 4)
    clean_timings["total_llm_inference_time_s"] = total_llm_s
    clean_timings["refinement_time_s"] = round(
        float(timings.get("online_refinement", 0.0)) + float(timings.get("offline_refinement", 0.0)),
        4,
    )

    return MatchingEvaluationReport(
        experiment_id=experiment_id,
        mode=mode,
        dataset=dataset,
        model=model,
        embedding_model=embedding_model,
        reproduction_classification=reproduction_classification,
        confidence_threshold=confidence_threshold,
        calibration_protocol=calibration_protocol,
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
        average_precision=ap,
        precision_recall_curve=pr_curve,
        llm_calls=calls,
        llm_request_count=calls,
        evaluated_pair_count=evaluated_pair_count,
        pruned_pair_count=pruned_count,
        accepted_matches=accepted,
        rejected_matches=rejected,
        uncertain_matches=uncertain,
        invalid_responses=invalid,
        average_inference_latency_ms=avg_req_ms,
        average_llm_time_per_request_ms=avg_req_ms,
        average_llm_time_per_evaluated_pair_ms=avg_pair_ms,
        total_llm_inference_time_s=total_llm_s,
        total_execution_time_s=round(total_execution_time_s, 3),
        debate_n_agents=debate_n_agents,
        debate_n_rounds=debate_n_rounds,
        debate_calls_per_pair=(debate_n_agents * debate_n_rounds) if debate_n_agents > 1 else 1,
        input_tokens=in_tok,
        output_tokens=out_tok,
        total_tokens=in_tok + out_tok,
        peak_memory_mb=peak_memory_mb if peak_memory_mb is not None else get_peak_memory_mb(),
        timings=clean_timings,
        evaluated_pair_ids=sorted(pair_ids),
        evaluation_manifest_sha256=manifest_sha,
    )
