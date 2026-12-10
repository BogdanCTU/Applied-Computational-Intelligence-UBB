"""Unit tests for Stage 2 dataset expansion: Roslyn pair extraction, verification, provenance, dedup, and GitHub mining."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

import pandas as pd
import pytest

from dataset.collectors.github_commit_miner import GitHubCommitMiner
from dataset.collectors.github_repo_discovery import GitHubRepositoryDiscovery
from dataset.preprocessors.roslyn_features import is_roslyn_available
from dataset.preprocessors.roslyn_pair_extractor import extract_aligned_pairs_batch
from dataset.schema import DatasetRecord, records_to_dataframe
from dataset.validators.deduplicator import deduplicate_and_detect_conflicts
from dataset.validators.label_verifier import export_manual_review_records, verify_bugfix_pair
from dataset.validators.provenance import canonicalize_repo_family
from dataset.validators.splitter import LeakageError, verify_no_leakage


def test_roslyn_extract_pairs_alignment_rename_formatting_and_deltas():
    if not is_roslyn_available():
        pytest.skip("dotnet/RoslynAnalyzer.dll unavailable")

    before_code = """
namespace Demo {
    public class Helper {
        public int GetLen(string? s) {
            return s.Length;
        }
        public int FormatOnly(int x) {
            return x + 1;
        }
        public int RenameOnly(int a) {
            int temp = a * 2;
            return temp + 1;
        }
    }
}
"""
    after_code = """
namespace Demo {
    public class Helper {
        public int GetLen(string? s) {
            if (s == null) return 0;
            return s.Length;
        }
        // Added comment and whitespace only
        public int FormatOnly(int x) {
            return x + 1;
        }
        public int RenameOnly(int b) {
            int val = b * 2;
            return val + 1;
        }
    }
}
"""
    res = extract_aligned_pairs_batch([("p1", before_code, after_code)])
    entry = res["p1"]
    pairs = entry["pairs"]
    rejected = entry["rejected"]

    method_names = [p.entity_name for p in pairs if p.sample_type == "Method"]
    assert any("GetLen" in n for n in method_names)
    assert not any("FormatOnly" in n for n in method_names)
    assert not any("RenameOnly" in n for n in method_names)
    assert any(r.get("reason") == "pure_identifier_rename" for r in rejected)

    get_len = next(p for p in pairs if p.sample_type == "Method" and "GetLen" in p.entity_name)
    assert get_len.roslyn_null_diag_delta >= 1.0


def test_label_verifier_multilevel_and_manual_review(tmp_path: Path):
    # 1. Comment/whitespace only -> rejected
    r_comment = verify_bugfix_pair(
        "public int F(int x) { return x; }",
        "public int F(int x) {\n    // harmless comment\n    return x;\n}",
        "NULL_DEREFERENCE",
        "github",
    )
    assert r_comment.status == "rejected"

    # 2. Regression test co-change + localized defensive fix -> verified high
    r_reg = verify_bugfix_pair(
        "public int F(string s) {\n    return s.Length;\n}",
        "public int F(string s) {\n    if (s == null) return 0;\n    return s.Length;\n}",
        "GENERAL_BUG_FIX",
        "github",
        commit_message="Fix crash on empty input (#42)",
        has_regression_test=True,
    )
    assert r_reg.is_verified
    assert r_reg.label_confidence == "high"
    assert "regression_test_cochange" in r_reg.evidence_signals

    # 3. Uncertain localized semantic fix without defensive construct or test -> manual_review
    r_unc = verify_bugfix_pair(
        "public int Calc(int a, int b) {\n    return a - b;\n}",
        "public int Calc(int a, int b) {\n    return a + b;\n}",
        "GENERAL_BUG_FIX",
        "github",
        commit_message="Fix off by one calculation in Calc (#99)",
        has_regression_test=False,
    )
    assert r_unc.status == "manual_review"
    out_csv = export_manual_review_records(
        [
            {
                "pair_id": "github::demo::c1",
                "source": "github",
                "repository": "org/demo",
                "commit_id": "abc123",
                "file_path": "Demo.cs",
                "entity_name": "Calc",
                "sample_type": "Method",
                "bug_category": "GENERAL_BUG_FIX",
                "reason": r_unc.reason,
                "evidence_signals": ",".join(r_unc.evidence_signals),
                "evidence_url": "https://github.com/org/demo/commit/abc123",
                "diff_preview": r_unc.diff_preview,
            }
        ],
        output_path=tmp_path / "uncertain.csv",
    )
    assert out_csv.exists()
    df_mr = pd.read_csv(out_csv)
    assert len(df_mr) == 1


def test_provenance_repo_family_dedup_and_fork_leakage(sample_csharp_df):
    assert canonicalize_repo_family("orgA/MyService-fork") == canonicalize_repo_family("orgB/MyService")
    assert canonicalize_repo_family("mirror/Newtonsoft.Json") == canonicalize_repo_family("JamesNK/Newtonsoft.Json")

    # 4-level dedup catches whitespace duplicates & label conflicts
    rec1 = DatasetRecord(
        sample_id="s1",
        source="github",
        repository="org1/projA",
        commit_id="c1",
        file_path="A.cs",
        code="public int Foo(int x) { return x + 1; }",
        label=1,
        bug_category="GENERAL_BUG_FIX",
        sample_type="Method",
        parent_sample_id="p1",
        license="MIT",
        label_confidence="high",
        pair_id="p1",
    ).to_dict()
    rec2 = {**rec1, "sample_id": "s2", "code": "public int Foo(int x) {\n    return x + 1;\n}"}
    df_ws = records_to_dataframe([rec1, rec2])
    deduped, stats = deduplicate_and_detect_conflicts(df_ws)
    assert len(deduped) == 1
    assert stats["whitespace_duplicates_removed"] == 1

    # Repo-family leakage check catches forks across train and test
    train_df = sample_csharp_df.iloc[:6].copy()
    val_df = sample_csharp_df.iloc[6:10].copy()
    test_df = sample_csharp_df.iloc[10:].copy()
    train_df["repo_family"] = [canonicalize_repo_family(r) for r in train_df["repository"]]
    val_df["repo_family"] = [canonicalize_repo_family(r) for r in val_df["repository"]]
    test_df["repo_family"] = [canonicalize_repo_family(r) for r in test_df["repository"]]

    train_df.loc[train_df.index[0], "repository"] = "user1/AwesomeLib"
    train_df.loc[train_df.index[0], "repo_family"] = "awesomelib"
    test_df.loc[test_df.index[0], "repository"] = "user2/AwesomeLib-fork"
    test_df.loc[test_df.index[0], "repo_family"] = canonicalize_repo_family("user2/AwesomeLib-fork")

    with pytest.raises(LeakageError, match="Repository family overlap"):
        verify_no_leakage(train_df, val_df, test_df, require_repo_disjoint=True)


class _FakeResponse:
    def __init__(self, payload: Any, headers: Dict[str, str] | None = None, text: str = "") -> None:
        self._payload = payload
        self.headers = headers or {"X-RateLimit-Remaining": "50"}
        self.text = text
        self.status_code = 200

    def json(self) -> Any:
        return self._payload


def test_github_discovery_and_miner_resumable_mocked(tmp_path: Path, monkeypatch):
    raw_dir = tmp_path / "github_raw"
    disc = GitHubRepositoryDiscovery(
        raw_dir=raw_dir,
        discovery_state_path=tmp_path / "disc_state.json",
    )

    def _fake_disc_req(url: str, params=None, headers=None, stream=False, timeout=None):
        return _FakeResponse(
            {
                "items": [
                    {
                        "full_name": "MockOrg/MockCSharp",
                        "html_url": "https://github.com/MockOrg/MockCSharp",
                        "default_branch": "main",
                        "language": "C#",
                        "license": {"spdx_id": "MIT"},
                        "stargazers_count": 500,
                        "size": 1200,
                        "fork": False,
                        "archived": False,
                        "disabled": False,
                        "pushed_at": "2026-10-01T00:00:00Z",
                    }
                ]
            },
            headers={"X-RateLimit-Remaining": "9"},
        )

    monkeypatch.setattr(disc, "request_with_retry", _fake_disc_req)
    d_res = disc.discover(max_repos=1, partitions=("language:C# stars:>=100",), max_pages_per_partition=1)
    assert d_res["total_repos"] == 1
    assert (raw_dir / "repos_discovered.jsonl").exists()

    miner = GitHubCommitMiner(
        raw_dir=raw_dir,
        file_cache_dir=tmp_path / "fcache",
        failed_log_path=tmp_path / "failed.jsonl",
        manual_review_path=tmp_path / "manual.csv",
    )

    before_cs = (
        "namespace MockNs {\n"
        "  public class Service {\n"
        "    public int GetSize(string? text) {\n"
        "      return text.Length;\n"
        "    }\n"
        "  }\n"
        "}\n"
    )
    after_cs = (
        "namespace MockNs {\n"
        "  public class Service {\n"
        "    public int GetSize(string? text) {\n"
        "      if (text == null) return 0;\n"
        "      return text.Length;\n"
        "    }\n"
        "  }\n"
        "}\n"
    )

    def _fake_miner_req(url: str, params=None, headers=None, stream=False, timeout=None):
        if url.endswith("/commits"):
            return _FakeResponse(
                [
                    {
                        "sha": "1111111111111111111111111111111111111111",
                        "parents": [{"sha": "0000000000000000000000000000000000000000"}],
                        "commit": {"message": "Fix NullReferenceException in GetSize (#12)"},
                    }
                ]
            )
        if "/commits/" in url:
            return _FakeResponse(
                {
                    "files": [
                        {"filename": "src/Service.cs", "status": "modified", "changes": 3},
                        {"filename": "tests/ServiceTests.cs", "status": "modified", "changes": 8},
                    ]
                }
            )
        if "0000000000000000000000000000000000000000" in url:
            return _FakeResponse({}, text=before_cs)
        if "1111111111111111111111111111111111111111" in url:
            return _FakeResponse({}, text=after_cs)
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(miner, "request_with_retry", _fake_miner_req)
    m_res = miner.collect(max_repos=1, max_commits_per_repo=5)
    assert m_res["total_records"] >= 2
    assert (raw_dir / "records.jsonl").exists()

    # Second run resumes from checkpoint cleanly without duplicating records
    m_res2 = miner.collect(max_repos=1, max_commits_per_repo=5)
    assert m_res2["status"] == "cached"
    assert m_res2["total_records"] == m_res["total_records"]


def test_embedding_extractor_cache_classifier_and_learning_curve(
    sample_csharp_df, tmp_path: Path, monkeypatch
):
    import numpy as np
    import torch
    from types import SimpleNamespace
    from application.inference import BugDetectionInferenceEngine, clear_inference_cache
    from models.embedding_extractor import CodeEmbeddingExtractor
    from models.embedding_models import EmbeddingBugClassifier
    from models.learning_curve import run_learning_curve_experiment
    from utilities.io_utils import save_dataframe

    class _DummyTokenizer:
        pad_token_id = 1
        cls_token_id = 0
        sep_token_id = 2
        bos_token_id = 0
        eos_token_id = 2

        def encode(self, code: str, add_special_tokens: bool = False):
            return [((ord(ch) % 97) + 3) for ch in code[:48]] or [3, 4]

    class _DummyModel:
        def to(self, device):
            return self

        def eval(self):
            return self

        def __call__(self, input_ids, attention_mask):
            b, l = input_ids.shape
            vals = (input_ids.float().unsqueeze(-1) / 100.0).repeat(1, 1, 16)
            return SimpleNamespace(last_hidden_state=vals)

    import models.embedding_extractor as emb_mod

    monkeypatch.setattr(emb_mod.AutoTokenizer, "from_pretrained", lambda *a, **k: _DummyTokenizer())
    monkeypatch.setattr(emb_mod.AutoModel, "from_pretrained", lambda *a, **k: _DummyModel())

    cache_dir = tmp_path / "emb_cache"
    ext = CodeEmbeddingExtractor(
        pretrained_model_name="microsoft/unixcoder-base-nine",
        cache_dir=cache_dir,
        max_length=64,
        batch_size=4,
        device="cpu",
    )
    codes = sample_csharp_df["code"].astype(str).tolist()
    labels = sample_csharp_df["label"].astype(int).tolist()
    repos = sample_csharp_df["repository"].astype(str).tolist()

    m1 = ext.transform(codes[:6])
    assert m1.shape == (6, 32)
    assert ext.cache_npz_path.exists()
    # Cached second call hits disk/RAM without needing encoder
    m2 = ext.transform(codes[:6])
    assert np.allclose(m1, m2)

    # Patch CodeEmbeddingExtractor default cache_dir for EmbeddingBugClassifier
    monkeypatch.setattr(
        "models.embedding_models.CodeEmbeddingExtractor",
        lambda **kw: CodeEmbeddingExtractor(cache_dir=cache_dir, **{k: v for k, v in kw.items() if k != "cache_dir"}),
    )

    clf = EmbeddingBugClassifier(model_variant="emb_ast_hybrid_lr", seed=42, max_length=64, device="cpu")
    clf.fit(codes, labels, train_repos=repos)
    mdir = tmp_path / "emb_model"
    clf.save(mdir, threshold=0.50)

    clear_inference_cache()
    eng = BugDetectionInferenceEngine(model_dir=mdir, device="cpu")
    pred = eng.predict("public int Check(string? s) { return s.Length; }")
    assert pred["classification"] in {"Clean", "Bugged"}

    # Learning curve smoke test
    splits_dir = tmp_path / "splits"
    save_dataframe(sample_csharp_df.iloc[:12].reset_index(drop=True), splits_dir / "train")
    save_dataframe(sample_csharp_df.iloc[12:].reset_index(drop=True), splits_dir / "val")
    lc_res = run_learning_curve_experiment(
        model_keys=("ast_et", "emb_ast_hybrid_lr"),
        fractions=(0.50, 1.00),
        splits_dir=splits_dir,
        reports_dir=tmp_path / "reports",
        seed=42,
        device="cpu",
    )
    assert (tmp_path / "reports" / "learning_curve.json").exists()
    assert (tmp_path / "reports" / "learning_curve.png").exists()
    assert len(lc_res["curves"]["emb_ast_hybrid_lr"]) == 2

