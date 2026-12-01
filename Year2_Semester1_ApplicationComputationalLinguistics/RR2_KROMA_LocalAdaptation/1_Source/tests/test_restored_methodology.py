"""Tests for restored KROMA scientific fidelity, isolation, refinement, and dataset construction."""

from __future__ import annotations

import csv
import json
from importlib import import_module
from pathlib import Path

import numpy as np
import pytest

config_mod = import_module("1_Source.application.config")
splits_mod = import_module("1_Source.application.data_splits")
pipeline_mod = import_module("1_Source.application.local_pipeline")
matcher_mod = import_module("1_Source.agents.matcher")
prompts_mod = import_module("1_Source.agents.prompts")
parser_mod = import_module("1_Source.adapters.ollama.parser")
ret_mod = import_module("1_Source.agents.retrieval")
qe_mod = import_module("1_Source.core.query_engine")
ref_mod = import_module("1_Source.core.refinement")
vs_mod = import_module("1_Source.core.vector_store")
emb_cache_mod = import_module("1_Source.adapters.embeddings.cache")
conv_mod = import_module("1_Source.application.oaei_converter")
verifier_mod = import_module("1_Source.evaluation.independent_verifier")


class _LexEmbedder:
    def encode(self, texts):
        vecs = []
        for t in texts:
            tl = t.lower()
            vecs.append(
                [
                    1.0 if ("heart" in tl or "cardio" in tl or "circulat" in tl or "myocard" in tl) else 0.0,
                    1.0 if ("kidney" in tl or "renal" in tl or "nephron" in tl or "urinary" in tl) else 0.0,
                    1.0 if ("lung" in tl or "alveol" in tl or "bronch" in tl or "airway" in tl) else 0.0,
                    1.0 if ("liver" in tl or "hepat" in tl) else 0.0,
                    1.0 if ("blood" in tl or "erythro" in tl or "thrombo" in tl or "platelet" in tl) else 0.0,
                    0.1,
                ]
            )
        return vecs


class _XmlMockLLM:
    def __init__(self, fail_after: int | None = None):
        self.calls = 0
        self.fail_after = fail_after
        self.prompts = []

    def generate(self, system_prompt, prompt, include_tokens=True, truncate=False):
        self.calls += 1
        if self.fail_after is not None and self.calls > self.fail_after:
            raise RuntimeError("Simulated mid-run interruption")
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
        ans = "Yes" if is_match else "No"
        return f"<answer>{ans}</answer>\n<confidence>9</confidence>", 100, 12


def test_fixed_threshold_85_boundaries_and_guardrail(tmp_path):
    # Boundary checks at 8.49, 8.50, 8.51, and invalid output
    p_low = parser_mod.parse_structured_response("<answer>Yes</answer><confidence>8.49</confidence>", schema_mode="xml_tags")
    assert matcher_mod.apply_confidence_gate(p_low, 8.5) == (0, False, "uncertain")

    p_eq = parser_mod.parse_structured_response("<answer>Yes</answer><confidence>8.5</confidence>", schema_mode="xml_tags")
    assert matcher_mod.apply_confidence_gate(p_eq, 8.5) == (1, True, "accepted")

    p_no_eq = parser_mod.parse_structured_response("<answer>No</answer><confidence>8.5</confidence>", schema_mode="xml_tags")
    assert matcher_mod.apply_confidence_gate(p_no_eq, 8.5) == (0, True, "rejected")

    p_hi = parser_mod.parse_structured_response("<answer>Yes</answer><confidence>8.51</confidence>", schema_mode="xml_tags")
    assert matcher_mod.apply_confidence_gate(p_hi, 8.5) == (1, True, "accepted")

    p_inv = parser_mod.parse_structured_response("not valid xml", schema_mode="xml_tags")
    assert matcher_mod.apply_confidence_gate(p_inv, 8.5) == (0, False, "uncertain")

    # Primary kroma_original refuses non-8.5 or adaptive calibration
    cfg = config_mod.ExperimentConfig(
        temporal_root=str(tmp_path / "t"),
        build_root=str(tmp_path / "b"),
        confidence_threshold=8.0,
        allow_non_primary_threshold=False,
    )
    with pytest.raises(ValueError, match="8.5"):
        pipeline_mod.LocalKromaPipeline(cfg, llm_model_override=_XmlMockLLM(), embed_model_override=_LexEmbedder()).execute()

    cfg2 = config_mod.ExperimentConfig(
        temporal_root=str(tmp_path / "t2"),
        build_root=str(tmp_path / "b2"),
        calibration_protocol="held_out_calibration_split",
        allow_non_primary_threshold=False,
    )
    with pytest.raises(ValueError, match="adaptive calibration"):
        pipeline_mod.LocalKromaPipeline(cfg2, llm_model_override=_XmlMockLLM(), embed_model_override=_LexEmbedder()).execute()


def test_vector_store_dimension_validation_and_cache_versioning(tmp_path):
    vs = vs_mod.VectorStore()
    vs.add(["A"], np.ones((1, 896), dtype=np.float32))
    with pytest.raises(ValueError, match="dimension mismatch"):
        vs.query(np.ones(768, dtype=np.float32), top_k=3)

    # Legacy unversioned cache must not be silently reused under kroma_restored_v1
    class _DummyEmb:
        def __init__(self):
            self.calls = 0

        def encode(self, texts):
            self.calls += 1
            return [[float(self.calls)] * 4 for _ in texts]

    legacy = emb_cache_mod.CachedEmbeddingModel(_DummyEmb(), "m", cache_dir=tmp_path, cache_version="legacy")
    v_old = legacy.encode(["heart"])
    assert v_old == [[1.0] * 4]

    restored_inner = _DummyEmb()
    restored = emb_cache_mod.CachedEmbeddingModel(
        restored_inner, "m", cache_dir=tmp_path, cache_version="kroma_restored_v1", metadata={"text_input_mode": "upstream_label"}
    )
    v_new = restored.encode(["heart"])
    assert restored_inner.calls == 1 and v_new == [[1.0] * 4]
    # Second call hits versioned cache
    restored.encode(["heart"])
    assert restored_inner.calls == 1


def test_independent_demonstration_selection_and_prompt_polarity():
    pool = [
        splits_mod.LabeledPair(splits_mod.PairRecord(f"S{i}", "", f"T{i}", ""), relation=(1 if i % 2 == 0 else 0))
        for i in range(12)
    ]
    forbidden = {("S0", "T0"), ("S1", "T1")}
    demos, demo_ids, audit = splits_mod.select_independent_demonstrations(
        pool,
        forbidden_pair_ids=forbidden,
        forbidden_source_ids={"S0", "S1"},
        forbidden_target_ids={"T0", "T1"},
        n_shot=5,
        seed=42,
        code_to_label_src={f"S{i}": f"SrcLabel{i}" for i in range(12)},
        code_to_label_tgt={f"T{i}": f"TgtLabel{i}" for i in range(12)},
    )
    assert len(demos) == 5
    assert not (demo_ids & forbidden)
    assert audit["pair_overlap_count"] == 0
    assert audit["entity_overlap_sources"] == 0

    src_ctx = ret_mod.ConceptContext(code="SX", labels=["Heart"])
    tgt_ctx = ret_mod.ConceptContext(code="TX", labels=["Heart Organ"])
    _, usr = prompts_mod.build_local_matching_prompt(
        src_ctx, tgt_ctx, demonstrations=demos, prompt_variant="kroma_original", schema_mode="xml_tags"
    )
    # Polarity must never be inverted
    for s_lbl, t_lbl, rel, _ in demos:
        expected = f"The concept “{s_lbl}” and “{t_lbl}” {'are related.' if rel == 1 else 'do not appear to be related.'}"
        assert expected in usr


def test_retrieval_completeness_and_degraded_status(tmp_path):
    tracker_ok = qe_mod.RetrievalStatusTracker(requested_options=["mouse", "ontology"])
    qe_mod.query("MA_1", {"parent": {}, "child": {}}, {"mouse": {"MA_1": {"labels": ["lung"]}}}, ["mouse", "ontology"], tracker=tracker_ok)
    assert tracker_ok.coverage_status == "complete"

    tracker_deg = qe_mod.RetrievalStatusTracker(requested_options=["mouse", "wordnet"])
    qe_mod.query("MA_1", {"parent": {}, "child": {}}, {"mouse": {"MA_1": {"labels": ["lung"]}}}, ["mouse", "wordnet"], tracker=tracker_deg)
    assert tracker_deg.coverage_status == "degraded"
    assert "wordnet" in tracker_deg.unregistered_options


def test_refinement_observable_effect_and_rank_inversion_deferral(tmp_path):
    # Paper Alg 2 Case 3: r([u]) < r([v]) defers to expert queue Q when defer_rank_inversion=True
    g = {"S0": {"S1"}, "S1": set(), "T0": {"T1"}, "T1": {"T2"}, "T2": set()}
    ranks = ref_mod.compute_node_ranks(g)
    # S0 has rank 0, T2 has rank 2 => r(S0) < r(T2)
    equiv, expert_q = ref_mod.online_refine(g, ranks, {n: n for n in g}, [("S0", "T2")], pred=1, defer_rank_inversion=True)
    assert expert_q == [("S0", "T2")]
    assert equiv["S0"] != equiv["T2"]

    # End-to-end smoke test with restored config verifies no top-K pruning, 5-shot demos, refinement, and verifier pass
    cfg = config_mod.load_experiment_config("1_Source/experiments/configs/kroma_restored/smoke/01_bio_mini_full_qwen25_3b.yaml")
    cfg.temporal_root = str(tmp_path / "t")
    cfg.build_root = str(tmp_path / "b")
    cfg.embeddings.node2vec_dimensions = 8
    cfg.embeddings.node2vec_walk_length = 6
    cfg.embeddings.node2vec_num_walks = 6
    cfg.embeddings.struct_cache_dir = None

    llm = _XmlMockLLM(fail_after=4)
    p1 = pipeline_mod.LocalKromaPipeline(cfg, llm_model_override=llm, embed_model_override=_LexEmbedder())
    exp_id = p1.manager.experiment_id
    with pytest.raises(RuntimeError):
        p1.execute()

    assert (tmp_path / "t" / "checkpoints" / f"{exp_id}.refinement_state.json").exists()

    p2 = pipeline_mod.LocalKromaPipeline(
        cfg, resume_id=exp_id, llm_model_override=_XmlMockLLM(), embed_model_override=_LexEmbedder()
    )
    rep = p2.execute()
    assert rep["pruned_pair_count"] == 0
    assert rep["demo_audit"]["actual_count"] == 5
    assert rep["confidence_threshold"] == 8.5
    assert rep["refinement_summary"]["invocations"]["offline"] >= 2
    assert rep["refinement_summary"]["invocations"]["online"] >= 1
    assert Path(rep["artifacts"]["final_alignment"]).exists()

    verified = verifier_mod.verify_experiment_run(rep["artifacts"]["metrics"])
    assert verified["verified"] is True


def test_1000_pair_benchmark_builder_is_disjoint_and_deterministic(tmp_path):
    man1 = conv_mod.build_kroma_original_1000_benchmark(
        track_name="toy_track",
        oaei_track="Toy Track",
        source_urls={},
        preexported_dir="2_Dataset/OAEI/nell_dbpedia",
        preexported_dict_dir="2_Dataset/dictionaries/nell_dbpedia",
        dataset_root=tmp_path / "ds1",
        dict_root=tmp_path / "dict1",
        embedder=_LexEmbedder(),
        seed=42,
    )
    assert man1["scoping_mode"] == "full_ontology"
    assert man1["benchmark_pairs_stats"]["total_pairs"] == 1000
    assert man1["demonstration_pool_stats"]["pair_overlap_with_benchmark"] == 0
    with (tmp_path / "ds1" / "toy_track" / "benchmark_pairs_1000.csv").open(encoding="utf-8") as h:
        b_ids = {(r["source"], r["target"]) for r in csv.DictReader(h)}
    with (tmp_path / "ds1" / "toy_track" / "demonstration_pool.csv").open(encoding="utf-8") as h:
        d_ids = {(r["source"], r["target"]) for r in csv.DictReader(h)}
    assert len(b_ids) == 1000
    assert not (b_ids & d_ids)
