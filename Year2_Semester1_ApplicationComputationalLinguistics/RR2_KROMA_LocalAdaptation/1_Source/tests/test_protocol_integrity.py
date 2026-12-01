"""Regression tests for experimental protocol and leakage-free isolation."""

from __future__ import annotations

import csv
import json
from importlib import import_module
from pathlib import Path

import pytest

config_mod = import_module("1_Source.application.config")
splits_mod = import_module("1_Source.application.data_splits")
mgr_mod = import_module("1_Source.application.experiment_manager")
pipeline_mod = import_module("1_Source.application.local_pipeline")
cal_mod = import_module("1_Source.evaluation.calibration")
eval_mod = import_module("1_Source.evaluation.evaluator")
comp_mod = import_module("1_Source.evaluation.comparison")
matcher_mod = import_module("1_Source.agents.matcher")
ret_mod = import_module("1_Source.agents.retrieval")


class _DeterministicLexicalEmbedder:
    def encode(self, texts):
        vecs = []
        for t in texts:
            tl = t.lower()
            vecs.append(
                [
                    1.0 if ("cardio" in tl or "heart" in tl or "myocard" in tl or "circulat" in tl) else 0.0,
                    1.0 if ("renal" in tl or "kidney" in tl or "nephron" in tl or "urinary" in tl) else 0.0,
                    1.0 if ("lung" in tl or "alveol" in tl or "bronch" in tl or "airway" in tl) else 0.0,
                    1.0 if ("liver" in tl or "hepat" in tl) else 0.0,
                    1.0 if ("blood" in tl or "erythro" in tl or "thrombo" in tl or "platelet" in tl) else 0.0,
                    0.1,
                ]
            )
        return vecs


class _RecordingDeterministicLLM:
    def __init__(self, delay_s: float = 0.0):
        self.prompts = []
        self.delay_s = delay_s

    def generate(self, system_prompt, prompt, include_tokens=True, truncate=False):
        import time

        if self.delay_s > 0:
            time.sleep(self.delay_s)
        self.prompts.append(prompt)
        src_line, tgt_line = "", ""
        for line in prompt.splitlines():
            if line.startswith("Source Concept Names:"):
                src_line = line.lower()
            elif line.startswith("Target Concept Names:"):
                tgt_line = line.lower()
        is_match = (
            ("cardiovascular system" in src_line and "circulatory system" in tgt_line)
            or ("renal system" in src_line and "urinary tract system" in tgt_line)
            or ("myocardium" in src_line and "heart muscle layer" in tgt_line)
            or ("erythrocyte" in src_line and "red blood corpuscle" in tgt_line)
            or ("thrombocyte" in src_line and "blood platelet" in tgt_line)
        )
        ans = "YES" if is_match else "NO"
        return json.dumps({"answer": ans, "confidence": 9, "reason": "Deterministic."}), 100, 15


class _FixedAgentLLM:
    def __init__(self, answer: str, confidence: float, delay_s: float = 0.002):
        self.answer = answer
        self.confidence = confidence
        self.delay_s = delay_s

    def generate(self, system_prompt, prompt, include_tokens=True, truncate=False):
        import time

        time.sleep(self.delay_s)
        return json.dumps({"answer": self.answer, "confidence": self.confidence, "reason": f"Agent says {self.answer}"}), 50, 10


def _isolated_cfg(tmp_path: Path, align_csv: Path, **overrides):
    cfg = config_mod.load_experiment_config(
        "1_Source/experiments/configs/deterministic_bio_mini/01_mode_B_local_kroma_v2_qwen25_3b.yaml"
    )
    cfg.dataset.alignment_csv = str(align_csv)
    cfg.embeddings.node2vec_dimensions = 8
    cfg.embeddings.node2vec_walk_length = 6
    cfg.embeddings.node2vec_num_walks = 6
    for k, v in overrides.items():
        setattr(cfg, k, v)
    return cfg


def _patch_tmp_manager(monkeypatch, tmp_path: Path):
    orig_init = pipeline_mod.ExperimentManager.__init__

    def _tmp_mgr_init(self, *args, **kwargs):
        kwargs["temporal_root"] = tmp_path / "3_Temporal"
        kwargs["build_root"] = tmp_path / "4_Build"
        orig_init(self, *args, **kwargs)

    monkeypatch.setattr(pipeline_mod.ExperimentManager, "__init__", _tmp_mgr_init)


def _copy_small_csv(dst: Path, flip_labels: bool = False, reverse_rows: bool = False) -> Path:
    with Path("2_Dataset/OAEI/deterministic_bio_mini/small.csv").open(encoding="utf-8") as handle:
        src_rows = list(csv.DictReader(handle))
    if reverse_rows:
        src_rows = list(reversed(src_rows))
    with dst.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["source", "source_uri", "target", "target_uri", "Relation"])
        writer.writeheader()
        for r in src_rows:
            row = dict(r)
            if flip_labels:
                row["Relation"] = "0" if str(r["Relation"]).strip() == "1" else "1"
            writer.writerow(row)
    return dst


# 1, 3, 6: Evaluation-label leakage prevention, determinism under label flip & order change, refinement label isolation
def test_zero_eval_label_leakage_and_order_independence(tmp_path, monkeypatch):
    _patch_tmp_manager(monkeypatch, tmp_path)

    csv_orig = _copy_small_csv(tmp_path / "orig.csv", flip_labels=False, reverse_rows=False)
    csv_flip = _copy_small_csv(tmp_path / "flip.csv", flip_labels=True, reverse_rows=False)
    csv_rev = _copy_small_csv(tmp_path / "rev.csv", flip_labels=False, reverse_rows=True)

    llm_orig = _RecordingDeterministicLLM()
    llm_flip = _RecordingDeterministicLLM()
    llm_rev = _RecordingDeterministicLLM()

    rep_orig = pipeline_mod.LocalKromaPipeline(
        _isolated_cfg(tmp_path, csv_orig),
        llm_model_override=llm_orig,
        embed_model_override=_DeterministicLexicalEmbedder(),
    ).execute()
    rep_flip = pipeline_mod.LocalKromaPipeline(
        _isolated_cfg(tmp_path, csv_flip),
        llm_model_override=llm_flip,
        embed_model_override=_DeterministicLexicalEmbedder(),
    ).execute()
    rep_rev = pipeline_mod.LocalKromaPipeline(
        _isolated_cfg(tmp_path, csv_rev),
        llm_model_override=llm_rev,
        embed_model_override=_DeterministicLexicalEmbedder(),
    ).execute()

    # Prompts and predictions must be 100% identical when evaluation ground-truth labels are flipped
    assert llm_orig.prompts == llm_flip.prompts
    preds_orig = [json.loads(l) for l in Path(rep_orig["artifacts"]["predictions"]).read_text(encoding="utf-8").splitlines()]
    preds_flip = [json.loads(l) for l in Path(rep_flip["artifacts"]["predictions"]).read_text(encoding="utf-8").splitlines()]
    assert all("true_relation" not in row for row in preds_orig)
    assert [(r["source"], r["target"], r["pred_relation"]) for r in preds_orig] == [
        (r["source"], r["target"], r["pred_relation"]) for r in preds_flip
    ]

    # Refinement graph states must be completely invariant to ground-truth label flipping
    assert rep_orig["refinement_summary"]["post_refinement_state"] == rep_flip["refinement_summary"]["post_refinement_state"]

    # Reordering rows in evaluation CSV must yield identical prompts & predictions per pair
    assert set(llm_orig.prompts) == set(llm_rev.prompts)
    preds_rev = [json.loads(l) for l in Path(rep_rev["artifacts"]["predictions"]).read_text(encoding="utf-8").splitlines()]
    assert {(r["source"], r["target"]): r["pred_relation"] for r in preds_orig} == {
        (r["source"], r["target"]): r["pred_relation"] for r in preds_rev
    }


# 2 & 14: Demonstration provenance enforcement & deterministic stratified splitting
def test_demonstration_provenance_and_stratified_splitting(tmp_path):
    pairs = [
        splits_mod.LabeledPair(
            pair=splits_mod.PairRecord(f"S{i}", f"uri:s{i}", f"T{i}", f"uri:t{i}"),
            relation=1 if i < 10 else 0,
        )
        for i in range(30)
    ]
    tr1, ca1, te1, man1 = splits_mod.create_stratified_partitions(
        pairs, dataset_name="toy", train_ratio=0.2, calibration_ratio=0.2, test_ratio=0.6, seed=42
    )
    tr2, ca2, te2, man2 = splits_mod.create_stratified_partitions(
        pairs, dataset_name="toy", train_ratio=0.2, calibration_ratio=0.2, test_ratio=0.6, seed=42
    )
    assert [x.pair_id for x in tr1] == [x.pair_id for x in tr2]
    assert [x.pair_id for x in ca1] == [x.pair_id for x in ca2]
    assert [x.pair_id for x in te1] == [x.pair_id for x in te2]
    assert len(tr1) + len(ca1) + len(te1) == 30
    assert man1.manifest_sha256 == man2.manifest_sha256
    assert "limited statistical power" in man1.statistical_note

    # Overlap check raises DataLeakageError
    with pytest.raises(splits_mod.DataLeakageError):
        splits_mod.validate_partition_isolation({("S0", "T0")}, {("S0", "T0")}, {("S1", "T1")})

    demo_csv = tmp_path / "demos.csv"
    demo_csv.write_text("source,target,Relation\nS0,T0,1\n", encoding="utf-8")
    with pytest.raises(splits_mod.DataLeakageError):
        splits_mod.load_external_demonstrations(demo_csv, forbidden_pair_ids={("S0", "T0")})


# 4 & 5: Refinement integration (enabled vs disabled)
def test_refinement_enabled_vs_disabled_integration(tmp_path, monkeypatch):
    _patch_tmp_manager(monkeypatch, tmp_path)
    csv_path = _copy_small_csv(tmp_path / "small.csv")

    rep_on = pipeline_mod.LocalKromaPipeline(
        _isolated_cfg(tmp_path, csv_path, enable_refinement=True),
        llm_model_override=_RecordingDeterministicLLM(),
        embed_model_override=_DeterministicLexicalEmbedder(),
    ).execute()
    assert rep_on["refinement_summary"]["enabled"] is True
    assert rep_on["refinement_summary"]["invocations"]["offline"] >= 2
    assert rep_on["refinement_summary"]["invocations"]["online"] >= 1
    assert rep_on["refinement_summary"]["post_refinement_state"]["equivalence_blocks"] <= rep_on["refinement_summary"]["pre_refinement_state"]["equivalence_blocks"]

    rep_off = pipeline_mod.LocalKromaPipeline(
        _isolated_cfg(tmp_path, csv_path, enable_refinement=False),
        llm_model_override=_RecordingDeterministicLLM(),
        embed_model_override=_DeterministicLexicalEmbedder(),
    ).execute()
    assert rep_off["refinement_summary"]["enabled"] is False
    assert rep_off["refinement_summary"]["invocations"] == {"offline": 0, "online": 0}
    assert rep_off["timings"]["refinement_time_s"] == 0.0


# 7 & 8: Comparability guard & full-reference Candidate Recall@K denominator
def test_comparability_guard_and_full_reference_candidate_recall(tmp_path, monkeypatch):
    _patch_tmp_manager(monkeypatch, tmp_path)
    csv_path = _copy_small_csv(tmp_path / "small.csv")

    cfg_full = _isolated_cfg(tmp_path, csv_path)
    cfg_sub = _isolated_cfg(tmp_path, csv_path)
    cfg_sub.dataset.sample_sz = 5

    rep_full = pipeline_mod.LocalKromaPipeline(
        cfg_full, llm_model_override=_RecordingDeterministicLLM(), embed_model_override=_DeterministicLexicalEmbedder()
    ).execute()
    rep_sub = pipeline_mod.LocalKromaPipeline(
        cfg_sub, llm_model_override=_RecordingDeterministicLLM(), embed_model_override=_DeterministicLexicalEmbedder()
    ).execute()

    # Subsampled run (5 of 10 positives) must report Candidate Recall@K against ALL 10 reference positives (0.50), not 1.00
    assert rep_sub["candidate_stage"]["total_ground_truth_positives"] == 10
    assert rep_sub["candidate_stage"]["evaluated_split_positives"] == 5
    assert rep_sub["candidate_stage"]["candidate_generation_recall"] == 0.5
    assert rep_sub["candidate_stage"]["candidate_generation_recall_in_split"] == 1.0
    assert rep_sub["candidate_stage"]["full_ontology_candidate_pool_size"] == 21 * cfg_sub.dataset.top_k

    # Strict comparability guard rejects comparing full vs subsampled pair manifests
    assert comp_mod.check_experiment_comparability([rep_full, rep_full], strict=True)["comparable"] is True
    with pytest.raises(comp_mod.IncomparableExperimentsError):
        comp_mod.check_experiment_comparability([rep_full, rep_sub], strict=True)


# 9 & 10: Debate tie resolution & agent-order independence
def test_debate_tie_resolution_and_agent_order_independence():
    src = ret_mod.ConceptContext(code="S18", labels=["Erythrocyte"])
    tgt = ret_mod.ConceptContext(code="T18", labels=["Red Blood Corpuscle"])

    # Unanimous YES, unanimous NO, majority YES, majority NO
    d_unan_yes = matcher_mod.evaluate_pair_debate(
        [("A", _FixedAgentLLM("YES", 9)), ("B", _FixedAgentLLM("YES", 9)), ("C", _FixedAgentLLM("YES", 9))],
        n_rounds=1, source=src, target=tgt, confidence_threshold=8.5, schema_mode="json"
    )
    assert (d_unan_yes.prediction, d_unan_yes.status) == (1, "accepted")

    d_unan_no = matcher_mod.evaluate_pair_debate(
        [("A", _FixedAgentLLM("NO", 9)), ("B", _FixedAgentLLM("NO", 9))],
        n_rounds=1, source=src, target=tgt, confidence_threshold=8.5, schema_mode="json"
    )
    assert (d_unan_no.prediction, d_unan_no.status) == (0, "rejected")

    d_maj_yes = matcher_mod.evaluate_pair_debate(
        [("A", _FixedAgentLLM("YES", 9)), ("B", _FixedAgentLLM("YES", 9)), ("C", _FixedAgentLLM("NO", 9))],
        n_rounds=1, source=src, target=tgt, confidence_threshold=8.5, schema_mode="json"
    )
    assert (d_maj_yes.prediction, d_maj_yes.status) == (1, "accepted")

    d_maj_no = matcher_mod.evaluate_pair_debate(
        [("A", _FixedAgentLLM("NO", 9)), ("B", _FixedAgentLLM("NO", 9)), ("C", _FixedAgentLLM("YES", 9))],
        n_rounds=1, source=src, target=tgt, confidence_threshold=8.5, schema_mode="json"
    )
    assert (d_maj_no.prediction, d_maj_no.status) == (0, "rejected")

    # 2-agent tie & 4-agent tie with conservative abstain policy
    agents_2 = [("AgentA", _FixedAgentLLM("YES", 9)), ("AgentB", _FixedAgentLLM("NO", 9))]
    tie_ab = matcher_mod.evaluate_pair_debate(agents_2, n_rounds=2, source=src, target=tgt, tie_policy="abstain", schema_mode="json")
    tie_ba = matcher_mod.evaluate_pair_debate(list(reversed(agents_2)), n_rounds=2, source=src, target=tgt, tie_policy="abstain", schema_mode="json")
    assert tie_ab.prediction == 0 and tie_ab.status == "uncertain"
    assert tie_ab.debate_details["tie_occurred"] is True
    assert tie_ab.debate_details["tie_resolution"] == "abstain"
    # Order-independent result!
    assert tie_ab.prediction == tie_ba.prediction
    assert tie_ab.debate_details["yes_votes"] == tie_ba.debate_details["yes_votes"] == 2
    assert tie_ab.debate_details["no_votes"] == tie_ba.debate_details["no_votes"] == 2

    agents_4 = [
        ("A1", _FixedAgentLLM("YES", 9)), ("A2", _FixedAgentLLM("YES", 9)),
        ("B1", _FixedAgentLLM("NO", 9)), ("B2", _FixedAgentLLM("NO", 9)),
    ]
    tie_4 = matcher_mod.evaluate_pair_debate(agents_4, n_rounds=1, source=src, target=tgt, tie_policy="abstain", schema_mode="json")
    assert tie_4.debate_details["tie_occurred"] is True and tie_4.status == "uncertain"

    # Reject and confidence_weighted tie policies
    tie_rej = matcher_mod.evaluate_pair_debate(agents_2, n_rounds=1, source=src, target=tgt, tie_policy="reject", confidence_threshold=8.5, schema_mode="json")
    assert tie_rej.status == "rejected" and tie_rej.debate_details["tie_resolution"] == "reject"

    agents_cw = [("A", _FixedAgentLLM("YES", 9.5)), ("B", _FixedAgentLLM("NO", 6.0))]
    tie_cw = matcher_mod.evaluate_pair_debate(agents_cw, n_rounds=1, source=src, target=tgt, tie_policy="confidence_weighted", confidence_threshold=8.5, schema_mode="json")
    assert tie_cw.prediction == 1 and tie_cw.debate_details["tie_resolution"] == "confidence_weighted_yes"


# 11 & 12: Latency aggregation (excluding pruned 0ms rows + multi-round debate per-call vs per-pair)
def test_latency_aggregation_excludes_pruned_and_tracks_debate_calls():
    cand = eval_mod.CandidateStageMetrics(1, 1, 10, 1, 1, 1, 1, 1.0, 1.0, 5)
    rows = [
        {"source": "S1", "target": "T1", "pred_relation": 0, "status": "pruned_by_candidate_filter", "valid": True, "latency_ms": 0.0, "per_call_latencies_ms": [], "api_metrics": {"input_token": 0, "output_token": 0, "api_calls": 0}},
        {"source": "S2", "target": "T2", "pred_relation": 1, "raw_prediction": 1, "confidence": 9.0, "status": "accepted", "valid": True, "latency_ms": 400.0, "per_call_latencies_ms": [100.0, 100.0, 100.0, 100.0], "api_metrics": {"input_token": 200, "output_token": 40, "api_calls": 4}},
    ]
    rep = eval_mod.compute_full_evaluation(
        experiment_id="lat_test", mode="H", dataset="toy", model="a+b", embedding_model="mock",
        reproduction_classification="adapted_local_model_experiment", candidate_stage=cand,
        rows=rows, total_execution_time_s=1.0, timings={}, ground_truth_map={("S1", "T1"): 0, ("S2", "T2"): 1},
        debate_n_agents=2, debate_n_rounds=2,
    )
    assert rep.evaluated_pair_count == 1
    assert rep.pruned_pair_count == 1
    assert rep.llm_request_count == 4
    assert rep.average_llm_time_per_request_ms == 100.0
    assert rep.average_llm_time_per_evaluated_pair_ms == 400.0
    assert rep.total_llm_inference_time_s == 0.4
    assert rep.debate_calls_per_pair == 4


# 13: Calibration/test isolation
def test_calibration_test_isolation_and_pipeline_calibration(tmp_path, monkeypatch):
    with pytest.raises(splits_mod.DataLeakageError):
        cal_mod.calibrate_confidence_threshold(
            [{"source": "S1", "target": "T1", "raw_prediction": 1, "confidence": 9.0, "valid": True}],
            {("S1", "T1"): 1},
            test_pair_ids={("S1", "T1")},
        )

    _patch_tmp_manager(monkeypatch, tmp_path)
    csv_path = _copy_small_csv(tmp_path / "small.csv")
    cfg = _isolated_cfg(
        tmp_path, csv_path,
        train_ratio=0.2, calibration_ratio=0.2, test_ratio=0.6,
        calibration_protocol="held_out_calibration_split",
    )
    rep = pipeline_mod.LocalKromaPipeline(
        cfg, llm_model_override=_RecordingDeterministicLLM(), embed_model_override=_DeterministicLexicalEmbedder()
    ).execute()
    assert "calibration_result" in rep
    cal_ids = {tuple(x) for x in rep["split_manifest"]["calibration_pair_ids"]}
    test_ids = {tuple(x) for x in rep["split_manifest"]["test_pair_ids"]}
    train_ids = {tuple(x) for x in rep["split_manifest"]["train_pair_ids"]}
    assert not (cal_ids & test_ids) and not (train_ids & test_ids) and not (train_ids & cal_ids)
    assert rep["average_precision"] >= 0.0


# 15 & 16: Experiment artifact immutability and identifier uniqueness
def test_experiment_id_uniqueness_and_immutability(tmp_path):
    cfg = {"mode": "test"}
    m1 = mgr_mod.ExperimentManager(
        cfg, "B", "toy", "qwen2.5:3b", explicit_experiment_id="fixed_exp_001",
        temporal_root=tmp_path / "3_Temporal", build_root=tmp_path / "4_Build",
    )
    m1.save_metrics({"experiment_id": "fixed_exp_001", "f1": 0.5})

    # Reusing the same explicit ID without resume_id must fail
    with pytest.raises(mgr_mod.ExperimentAlreadyExistsError):
        mgr_mod.ExperimentManager(
            cfg, "B", "toy", "qwen2.5:3b", explicit_experiment_id="fixed_exp_001",
            temporal_root=tmp_path / "3_Temporal", build_root=tmp_path / "4_Build",
        )

    # Attempting to resume an already-completed experiment must fail
    with pytest.raises(mgr_mod.ExperimentImmutableError):
        mgr_mod.ExperimentManager(
            cfg, "B", "toy", "qwen2.5:3b", resume_id="fixed_exp_001",
            temporal_root=tmp_path / "3_Temporal", build_root=tmp_path / "4_Build",
        )


def test_custom_temporal_and_build_root_isolation(tmp_path):
    csv_path = _copy_small_csv(tmp_path / "small.csv")
    custom_temp = tmp_path / "isolated_temporal"
    custom_build = tmp_path / "isolated_build"
    cfg = _isolated_cfg(tmp_path, csv_path)
    cfg.temporal_root = str(custom_temp)
    cfg.build_root = str(custom_build)
    rep = pipeline_mod.LocalKromaPipeline(
        cfg,
        llm_model_override=_RecordingDeterministicLLM(),
        embed_model_override=_DeterministicLexicalEmbedder(),
    ).execute()
    exp_id = rep["experiment_id"]
    assert (custom_build / "metrics" / f"{exp_id}.json").exists()
    assert (custom_build / "predictions" / f"{exp_id}.jsonl").exists()
    assert (custom_temp / "checkpoints" / f"{exp_id}.jsonl").exists()
    assert not (tmp_path / "4_Build_should_not_exist").exists()
