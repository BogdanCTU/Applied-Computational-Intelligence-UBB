"""Tests for v6.0.0 forensic filters, Roslyn defect pattern rules, binary contract, and hybrid policy."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from bug_detector.collection.deduplicator import deduplicate_and_validate_records
from bug_detector.collection.filters import (
    is_inferredbugs_diff_verified,
    is_non_production_path,
    is_test_or_generated_method,
)
from bug_detector.collection.models import DatasetSampleRecord
from bug_detector.ml.calibration import apply_binary_decision
from bug_detector.ml.hybrid import (
    apply_hybrid_policy,
    select_validated_rules,
    validate_deterministic_rules_on_oof,
)
from bug_detector.preprocessing import RoslynPreprocessorClient


def test_forensic_path_and_diff_filters() -> None:
    assert is_non_production_path("src/Fleck.Tests/WebSocketServerTests.cs") is True
    assert is_non_production_path("src/RPGCore.Demo.BoardGame.UnitTests/GameBoardShould.cs") is True
    assert is_non_production_path("src/Core/Parser.cs") is False

    assert is_test_or_generated_method("src/Core/Helper.cs", "[Fact]\npublic void Works() {}") is True
    assert is_test_or_generated_method("src/Core/Helper.cs", "public int Add(int a, int b) => a + b;") is False

    # Ownership-transfer FP must be rejected
    ok_ret, reason_ret = is_inferredbugs_diff_verified(
        "DOTNET_RESOURCE_LEAK",
        "public Stream Open() { return new FileStream(p, FileMode.Open); }",
        "public Stream Open() { return OpenCore(); }",
        qualifier="Leaked resource return of type System.IO.FileStream",
    )
    assert ok_ret is False and reason_ret == "ib_ownership_transfer_fp"

    # Leak without disposal fix must be rejected
    ok_nodisp, reason_nodisp = is_inferredbugs_diff_verified(
        "DOTNET_RESOURCE_LEAK",
        "void Parse(Stream s) { var r = new StreamReader(s); Clear(); }",
        "void Parse(Stream s) { var r = new StreamReader(s); }",
        qualifier="Leaked resource r of type System.IO.StreamReader",
    )
    assert ok_nodisp is False and reason_nodisp == "leak_no_disposal_fix"

    # Genuine using fix must be accepted
    ok_fix, reason_fix = is_inferredbugs_diff_verified(
        "DOTNET_RESOURCE_LEAK",
        "void Parse(Stream s) { var r = new StreamReader(s); r.ReadToEnd(); }",
        "void Parse(Stream s) { using var r = new StreamReader(s); r.ReadToEnd(); }",
        qualifier="Leaked resource r of type System.IO.StreamReader",
    )
    assert ok_fix is True and reason_fix == "verified_disposal_fix"


def test_roslyn_defect_patterns_and_ownership_escape_guards() -> None:
    src = """
    using System.IO;
    public class Sample {
        private StreamReader _fieldReader;
        public string LeakAndAs(object o, string p) {
            var sr = new StreamReader(p);
            return (o as string).Trim() + sr.ReadLine();
        }
        public StreamReader FactoryReturn(string p) {
            return new StreamReader(p);
        }
        public void StoreInField(string p) {
            var sr = new StreamReader(p);
            _fieldReader = sr;
        }
        public string Safe(object o, string p) {
            using var sr = new StreamReader(p);
            var s = o as string;
            return s?.Trim() ?? "";
        }
    }
    """
    with RoslynPreprocessorClient() as client:
        res = client.analyze_source(src, "Sample.cs")
    by_name = {m.method_name: m for m in res.methods}

    leak_rules = {f.rule_id for f in by_name["LeakAndAs"].deterministic_findings}
    assert "CS_LOCAL_RESOURCE_LEAK" in leak_rules
    assert "CS_DIRECT_AS_DEREF" in leak_rules

    assert by_name["FactoryReturn"].deterministic_findings == []
    assert by_name["StoreInField"].deterministic_findings == []
    assert by_name["Safe"].deterministic_findings == []


def test_drop_orphaned_pairs_in_deduplicator() -> None:
    base = dict(
        repository_id="r/1",
        repository_url="https://github.com/r/1",
        commit_sha="c1",
        file_path="A.cs",
        class_name="C",
        method_name="M",
        method_signature="void M()",
        source_code="void M() { int x = 1; }",
        verification_status="commit_verified_bugfix",
        bug_type="LOGIC_OR_CORRECTNESS_DEFECT",
        collection_timestamp="2026-12-05T00:00:00Z",
        dataset_version="v6.0.0",
        normalized_source="void M() { int x = 1; }",
    )
    recs = [
        DatasetSampleRecord(sample_id="p1_bug", pair_id="p1", label=1, label_source="github_bugfix_commit", source_hash="h_conflict", structural_hash="sh1", **base),
        DatasetSampleRecord(sample_id="p1_fix", pair_id="p1", label=0, label_source="github_post_fix", source_hash="h_unique", structural_hash="sh_unique", **base),
        DatasetSampleRecord(sample_id="other_fix", pair_id="p2", label=0, label_source="github_post_fix", source_hash="h_conflict", structural_hash="sh1", **base),
    ]
    kept, _, stats = deduplicate_and_validate_records(recs, drop_orphaned_pairs=True)
    assert kept == []
    assert stats["orphaned_pair_partners_removed"] >= 1


def test_hybrid_rule_validation_and_binary_decision() -> None:
    dev_recs = [
        {"label": 1, "deterministic_findings": [{"rule_id": "CS_LOCAL_RESOURCE_LEAK"}]},
        {"label": 1, "deterministic_findings": [{"rule_id": "CS_LOCAL_RESOURCE_LEAK"}]},
        {"label": 1, "deterministic_findings": [{"rule_id": "CS_LOCAL_RESOURCE_LEAK"}]},
        {"label": 1, "deterministic_findings": [{"rule_id": "CS_LOCAL_RESOURCE_LEAK"}]},
        {"label": 1, "deterministic_findings": [{"rule_id": "CS_LOCAL_RESOURCE_LEAK"}]},
        {"label": 0, "deterministic_findings": [{"rule_id": "CS_DIRECT_AS_DEREF"}]},
    ]
    stats = validate_deterministic_rules_on_oof(dev_recs)
    selected = select_validated_rules(stats, min_precision=0.80, min_fires=5)
    assert selected == {"CS_LOCAL_RESOURCE_LEAK": 1.0}

    pred, eff_p, conf, trig = apply_hybrid_policy(
        ml_prob=0.30,
        findings=[{"rule_id": "CS_LOCAL_RESOURCE_LEAK", "line": 10}],
        validated_rules=selected,
        ml_threshold=0.60,
    )
    assert pred == "BUG" and eff_p == 1.0 and conf == 1.0 and len(trig) == 1

    pred2, conf2 = apply_binary_decision(0.40, 0.60)
    assert pred2 == "CLEAN" and 0.0 <= conf2 <= 1.0


def test_real_world_eval_isolation_if_present() -> None:
    root = Path(__file__).resolve().parents[2]
    v6_path = root / "1_Database" / "Datasets" / "v6" / "csharp_bug_detection_v6.0.0.parquet"
    rw_path = root / "1_Database" / "Datasets" / "v6" / "real_world_eval_v6.0.0.parquet"
    v5_path = root / "1_Database" / "Datasets" / "v5" / "csharp_bug_detection_v5.0.0.parquet"
    if not (v6_path.exists() and rw_path.exists() and v5_path.exists()):
        return
    v5 = pd.read_parquet(v5_path)
    v6 = pd.read_parquet(v6_path)
    rw = pd.read_parquet(rw_path)
    assert not (set(rw["repository_id"]) & set(v6["repository_id"]))
    assert not (set(rw["repository_id"]) & set(v5["repository_id"]))
    assert not (set(rw["source_hash"]) & set(v6["source_hash"]))
    assert not (set(rw["source_hash"]) & set(v5["source_hash"]))
