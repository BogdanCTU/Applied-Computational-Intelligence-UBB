"""Independent metric recomputation and zero-leakage verification."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple


def _read_gt_map(csv_path: Path) -> Dict[Tuple[str, str], int]:
    gt: Dict[Tuple[str, str], int] = {}
    with csv_path.open("r", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            s = row.get("source", row.get("src_code", "")).strip()
            t = row.get("target", row.get("tgt_code", "")).strip()
            rel = int(str(row.get("Relation", row.get("relation", row.get("score", "1")))).strip() == "1")
            if s and t:
                gt[(s, t)] = rel
    return gt


def _compute_prf(tp: int, fp: int, fn: int) -> Tuple[float, float, float]:
    p = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    r = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * p * r / (p + r)) if (p + r) > 0 else 0.0
    return round(p, 6), round(r, 6), round(f1, 6)


def verify_experiment_run(metrics_json_path: str | Path, tol: float = 1e-5) -> Dict[str, Any]:
    """Recompute all core metrics from saved JSONL predictions + CSV + split manifest."""
    m_path = Path(metrics_json_path)
    metrics = json.loads(m_path.read_text(encoding="utf-8"))
    exp_id = metrics["experiment_id"]
    metrics_dir = m_path.parent
    build_root = metrics_dir.parent
    snap = json.loads((metrics_dir / f"{exp_id}.config_snapshot.json").read_text(encoding="utf-8"))
    split_man = json.loads((metrics_dir / f"{exp_id}.split_manifest.json").read_text(encoding="utf-8"))
    pred_path = build_root / "predictions" / f"{exp_id}.jsonl"
    preds = [json.loads(line) for line in pred_path.read_text(encoding="utf-8").splitlines() if line.strip()]

    # Verify zero partition overlap
    tr_ids = {tuple(x) for x in split_man.get("train_pair_ids", [])}
    cal_ids = {tuple(x) for x in split_man.get("calibration_pair_ids", [])}
    test_ids = {tuple(x) for x in split_man.get("test_pair_ids", [])}
    assert not (tr_ids & cal_ids), f"{exp_id}: train/cal overlap"
    assert not (tr_ids & test_ids), f"{exp_id}: train/test overlap"
    assert not (cal_ids & test_ids), f"{exp_id}: cal/test overlap"

    # Verify demonstration/test isolation when demo_audit is recorded
    demo_audit = metrics.get("demo_audit") or (snap.get("provenance") or {}).get("demo_audit") or {}
    demo_ids = {tuple(x) for x in demo_audit.get("demo_pair_ids", [])}
    assert not (demo_ids & test_ids), f"{exp_id}: demonstration/test overlap detected"
    assert not (demo_ids & cal_ids), f"{exp_id}: demonstration/calibration overlap detected"

    # Verify fixed threshold 8.5 compliance for primary restored runs
    cfg = snap.get("config") or {}
    ds_cfg = cfg.get("dataset") or {}
    if ds_cfg.get("benchmark_protocol") == "kroma_original" and not cfg.get("allow_non_primary_threshold", False):
        assert abs(float(metrics.get("confidence_threshold", 0.0)) - 8.5) <= 1e-6, (
            f"{exp_id}: primary restored run threshold must be 8.5, got {metrics.get('confidence_threshold')}"
        )
        assert metrics.get("calibration_protocol") == "fixed_reference", (
            f"{exp_id}: primary restored run must use fixed_reference calibration_protocol"
        )

    # Verify zero ground-truth leakage keys stored inside prediction rows
    for row in preds:
        assert "true_relation" not in row and "relation" not in row, f"{exp_id}: ground-truth leaked in pred row"

    align_csv = Path(ds_cfg["alignment_csv"])
    full_gt = _read_gt_map(align_csv)
    test_gt = {pid: full_gt[pid] for pid in test_ids}

    pred_by_id = {(r["source"], r["target"]): r for r in preds}
    assert set(pred_by_id.keys()) == test_ids, f"{exp_id}: prediction IDs mismatch test split"

    tp = fp = fn = tn = 0
    raw_tp = raw_fp = raw_fn = 0
    acc = rej = unc = inv = pruned = eval_cnt = 0
    in_tok = out_tok = calls = 0
    per_call_lats: List[float] = []
    pair_lats: List[float] = []

    for pid, gt_val in test_gt.items():
        r = pred_by_id[pid]
        pred_val = int(r["pred_relation"])
        raw_val = int(r.get("raw_prediction", pred_val))
        if pred_val == 1 and gt_val == 1:
            tp += 1
        elif pred_val == 1 and gt_val == 0:
            fp += 1
        elif pred_val == 0 and gt_val == 1:
            fn += 1
        else:
            tn += 1

        if raw_val == 1 and gt_val == 1:
            raw_tp += 1
        elif raw_val == 1 and gt_val == 0:
            raw_fp += 1
        elif raw_val == 0 and gt_val == 1:
            raw_fn += 1

        api = r.get("api_metrics") or {}
        in_tok += int(api.get("input_token", 0))
        out_tok += int(api.get("output_token", 0))
        calls += int(api.get("api_calls", api.get("api_call_cnt", 0)))

        st = r.get("status", "")
        if st == "pruned_by_candidate_filter":
            pruned += 1
        else:
            eval_cnt += 1
            pair_lats.append(float(r.get("latency_ms", 0.0)))
            row_calls = [float(x) for x in (r.get("per_call_latencies_ms") or [])]
            if row_calls:
                per_call_lats.extend(row_calls)
            elif int(api.get("api_calls", 0)) > 0:
                per_call_lats.append(float(r.get("latency_ms", 0.0)))

        if st == "accepted":
            acc += 1
        elif st == "rejected":
            rej += 1
        elif st == "uncertain":
            unc += 1
        if not bool(r.get("valid", True)):
            inv += 1

    p, r_val, f1 = _compute_prf(tp, fp, fn)
    rp, rr, rf1 = _compute_prf(raw_tp, raw_fp, raw_fn)
    avg_req_ms = round(sum(per_call_lats) / len(per_call_lats), 2) if per_call_lats else 0.0

    checks = {
        "true_positives": (tp, metrics["true_positives"]),
        "false_positives": (fp, metrics["false_positives"]),
        "false_negatives": (fn, metrics["false_negatives"]),
        "true_negatives": (tn, metrics["true_negatives"]),
        "precision": (p, metrics["precision"]),
        "recall": (r_val, metrics["recall"]),
        "f1": (f1, metrics["f1"]),
        "raw_precision": (rp, metrics["raw_precision"]),
        "raw_recall": (rr, metrics["raw_recall"]),
        "raw_f1": (rf1, metrics["raw_f1"]),
        "accepted_matches": (acc, metrics["accepted_matches"]),
        "rejected_matches": (rej, metrics["rejected_matches"]),
        "uncertain_matches": (unc, metrics["uncertain_matches"]),
        "invalid_responses": (inv, metrics["invalid_responses"]),
        "evaluated_pair_count": (eval_cnt, metrics["evaluated_pair_count"]),
        "pruned_pair_count": (pruned, metrics["pruned_pair_count"]),
        "input_tokens": (in_tok, metrics["input_tokens"]),
        "output_tokens": (out_tok, metrics["output_tokens"]),
        "llm_request_count": (calls, metrics.get("llm_request_count", metrics["llm_calls"])),
    }
    if "average_llm_time_per_request_ms" in metrics and per_call_lats:
        checks["average_llm_time_per_request_ms"] = (avg_req_ms, metrics["average_llm_time_per_request_ms"])

    for k, (got, expected) in checks.items():
        if abs(float(got) - float(expected)) > max(tol, 0.02 if "ms" in k else tol):
            raise AssertionError(f"{exp_id} mismatch for {k}: recomputed={got} vs saved={expected}")

    # Verify final_alignment artifact consistency if present
    fa_path = build_root / "predictions" / f"{exp_id}_final_alignment.json"
    if fa_path.exists():
        fa = json.loads(fa_path.read_text(encoding="utf-8"))
        assert int(fa.get("accepted_count", -1)) == acc, (
            f"{exp_id}: final_alignment accepted_count={fa.get('accepted_count')} != {acc}"
        )

    # Verify parameter count <= 4B from saved model_metadata.json
    meta_path = metrics_dir / f"{exp_id}.model_metadata.json"
    if meta_path.exists():
        meta_list = json.loads(meta_path.read_text(encoding="utf-8"))
        if isinstance(meta_list, dict):
            meta_list = [meta_list]
        for mm in meta_list:
            pc = mm.get("parameter_count")
            if pc is not None:
                assert int(pc) <= 4_000_000_000, f"{exp_id}: model exceeds 4B ({pc})"

    return {
        "experiment_id": exp_id,
        "mode": metrics["mode"],
        "dataset": metrics["dataset"],
        "model": metrics["model"],
        "confidence_threshold": metrics.get("confidence_threshold"),
        "test_pairs": len(test_ids),
        "cal_pairs": len(cal_ids),
        "demo_count": demo_audit.get("actual_count", 0),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": p,
        "recall": r_val,
        "f1": f1,
        "raw_f1": rf1,
        "average_precision": metrics.get("average_precision"),
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "llm_calls": calls,
        "verified": True,
    }


def verify_directory(metrics_dir: str | Path) -> List[Dict[str, Any]]:
    mdir = Path(metrics_dir)
    results = []
    for f in sorted(mdir.glob("*.json")):
        if (
            f.name.endswith(".config_snapshot.json")
            or f.name.endswith(".model_metadata.json")
            or f.name.endswith(".split_manifest.json")
        ):
            continue
        data = json.loads(f.read_text(encoding="utf-8"))
        if isinstance(data, dict) and "f1" in data and "experiment_id" in data:
            results.append(verify_experiment_run(f))
    return results
