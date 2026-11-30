"""End-to-end mocked pipeline, config loading, checkpoint/resume, and comparison tests."""

import json
from importlib import import_module
from pathlib import Path

config_mod = import_module("1_Source.application.config")
pipeline_mod = import_module("1_Source.application.local_pipeline")
comp_mod = import_module("1_Source.evaluation.comparison")


class _MockEmbedder:
    """Deterministic lexical embedder so unit tests never require network/HuggingFace."""

    def encode(self, texts):
        vecs = []
        for t in texts:
            tl = t.lower()
            v = [
                1.0 if ("heart" in tl or "myocard" in tl or "cardio" in tl or "circulat" in tl) else 0.0,
                1.0 if ("kidney" in tl or "renal" in tl or "nephron" in tl or "urinary" in tl) else 0.0,
                1.0 if ("lung" in tl or "alveol" in tl or "bronch" in tl or "airway" in tl) else 0.0,
                1.0 if ("liver" in tl or "hepat" in tl) else 0.0,
                1.0 if ("blood" in tl or "erythro" in tl or "thrombo" in tl or "platelet" in tl) else 0.0,
                0.1,
            ]
            vecs.append(v)
        return vecs


class _MockLLM:
    def __init__(self, fail_after: int | None = None):
        self.calls = 0
        self.fail_after = fail_after

    def generate(self, system_prompt, prompt, include_tokens=True, truncate=False):
        self.calls += 1
        if self.fail_after is not None and self.calls > self.fail_after:
            raise RuntimeError("Simulated mid-run interruption")
        src_line = ""
        tgt_line = ""
        for line in prompt.splitlines():
            if line.startswith("Source Concept Names:"):
                src_line = line.lower()
            elif line.startswith("Target Concept Names:"):
                tgt_line = line.lower()
        is_match = (
            ("cardiovascular system" in src_line and "circulatory system" in tgt_line)
            or ("renal system" in src_line and "urinary tract system" in tgt_line)
            or ("myocardium" in src_line and "heart muscle layer" in tgt_line)
            or ("renal cortex" in src_line and "kidney outer zone" in tgt_line)
            or ("nephron" in src_line and "kidney filtration unit" in tgt_line)
            or ("pulmonary alveolus" in src_line and "lung air sac" in tgt_line)
            or ("bronchiole" in src_line and "terminal airway tube" in tgt_line)
            or ("hepatocyte" in src_line and "liver parenchymal cell" in tgt_line)
            or ("erythrocyte" in src_line and "red blood corpuscle" in tgt_line)
            or ("thrombocyte" in src_line and "blood platelet" in tgt_line)
        )
        ans = "YES" if is_match else "NO"
        payload = json.dumps({"answer": ans, "confidence": 9, "reason": "Mocked ontology match decision."})
        return payload, 120, 20


def test_load_yaml_experiment_config():
    cfg = config_mod.load_experiment_config(
        "1_Source/experiments/configs/deterministic_bio_mini/01_mode_B_local_kroma_v2_qwen25_3b.yaml"
    )
    assert cfg.mode == "B_local_kroma_v2"
    assert cfg.llm.provider == "ollama"
    assert cfg.llm.model == "qwen2.5:3b"
    assert cfg.llm.max_parameters == 4_000_000_000


def test_end_to_end_pipeline_and_checkpoint_resume(tmp_path, monkeypatch):
    cfg = config_mod.load_experiment_config(
        "1_Source/experiments/configs/deterministic_bio_mini/01_mode_B_local_kroma_v2_qwen25_3b.yaml"
    )
    cfg.embeddings.node2vec_dimensions = 8
    cfg.embeddings.node2vec_walk_length = 6
    cfg.embeddings.node2vec_num_walks = 6

    # Redirect temporal & build outputs into tmp_path via ExperimentManager
    orig_init = pipeline_mod.ExperimentManager.__init__

    def _tmp_mgr_init(self, *args, **kwargs):
        kwargs["temporal_root"] = tmp_path / "3_Temporal"
        kwargs["build_root"] = tmp_path / "4_Build"
        orig_init(self, *args, **kwargs)

    monkeypatch.setattr(pipeline_mod.ExperimentManager, "__init__", _tmp_mgr_init)

    # First run interrupts after 5 LLM calls
    failing_llm = _MockLLM(fail_after=5)
    p1 = pipeline_mod.LocalKromaPipeline(
        cfg,
        llm_model_override=failing_llm,
        embed_model_override=_MockEmbedder(),
    )
    exp_id = p1.manager.experiment_id
    try:
        p1.execute()
        raise AssertionError("Expected simulated interruption")
    except RuntimeError:
        pass

    ckpt_lines = (tmp_path / "3_Temporal" / "checkpoints" / f"{exp_id}.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(ckpt_lines) >= 5

    # Resume same experiment_id: previously scored pairs are skipped
    resumed_llm = _MockLLM(fail_after=None)
    p2 = pipeline_mod.LocalKromaPipeline(
        cfg,
        resume_id=exp_id,
        llm_model_override=resumed_llm,
        embed_model_override=_MockEmbedder(),
    )
    report = p2.execute()
    assert report["experiment_id"] == exp_id
    assert report["f1"] > 0.8
    assert report["candidate_stage"]["candidate_generation_recall"] > 0.0
    assert Path(tmp_path / "4_Build" / "metrics" / f"{exp_id}.json").exists()
    assert Path(tmp_path / "4_Build" / "metrics" / f"{exp_id}.config_snapshot.json").exists()

    # Comparison generation works cleanly
    out = comp_mod.generate_comparison_outputs(
        metrics_dir=tmp_path / "4_Build" / "metrics",
        comparisons_dir=tmp_path / "4_Build" / "comparisons",
        reports_dir=tmp_path / "4_Build" / "reports",
    )
    assert Path(out["csv"]).exists()
    assert Path(out["markdown"]).exists()


def test_core_scoring_and_metrics_listener():
    scoring_mod = import_module("1_Source.core.scoring")
    runtime_mod = import_module("1_Source.core.runtime")

    precision, recall, f1 = scoring_mod.calculate_metrics([1, 1, 0, 0], [1, 0, 1, 0])
    assert precision == 0.5
    assert recall == 0.5
    assert f1 == 0.5

    listener = runtime_mod.MetricsListener()
    listener.add_api({"input_token": 10, "output_token": 5, "token_count": 15, "api_calls": 1})
    listener.add_api({"input_token": 20, "output_token": 10, "token_count": 30, "api_call_cnt": 2})
    assert listener.api["input_token"] == 30
    assert listener.api["output_token"] == 15
    assert listener.api["token_count"] == 45
    assert listener.api["api_call_cnt"] == 3


def test_experiment_manager_recreates_deleted_parent_dirs(tmp_path):
    import shutil

    exp_mod = import_module("1_Source.application.experiment_manager")
    mgr = exp_mod.ExperimentManager(
        config_dict={"mode": "B_local"},
        mode="B_local",
        dataset_name="mini",
        model_name="qwen2.5:3b",
        explicit_experiment_id="resilient_test_run",
        temporal_root=tmp_path / "3_Temporal",
        build_root=tmp_path / "4_Build",
    )
    shutil.rmtree(tmp_path / "3_Temporal")
    shutil.rmtree(tmp_path / "4_Build")

    mgr.record_prediction({"source": "S1", "target": "T1", "pred_relation": 1})
    mgr.save_metrics({"experiment_id": "resilient_test_run", "f1": 1.0})
    assert mgr.checkpoint_path.exists()
    assert mgr.predictions_path.exists()
    assert mgr.metrics_path.exists()
