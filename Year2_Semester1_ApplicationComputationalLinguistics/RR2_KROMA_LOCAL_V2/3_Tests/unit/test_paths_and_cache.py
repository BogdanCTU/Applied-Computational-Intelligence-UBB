"""Tests for portable paths, run signatures, and cache isolation."""

from pathlib import Path

from kroma.paths import (
    build_dir,
    cache_dir,
    configs_dir,
    database_dir,
    get_project_root,
    resolve_project_path,
)
from kroma.provenance import build_run_signature


def test_portable_five_directory_paths(monkeypatch, tmp_path):
    root = get_project_root()
    assert (root / "1_SourceCode").is_dir()
    assert (root / "2_Database").is_dir()
    assert (root / "3_Tests").is_dir()
    assert (root / "4_TemporalCache").is_dir()
    assert (root / "5_Build").is_dir()

    # Changing CWD must not break project-relative resolution
    monkeypatch.chdir(tmp_path)
    assert configs_dir().is_dir()
    assert database_dir().is_dir()
    assert cache_dir().is_dir()
    assert build_dir().is_dir()
    assert resolve_project_path("1_SourceCode/configs/dictionary.json").exists()


def test_run_signature_is_sensitive_to_config_changes():
    base = {"task": "demo_small", "model": "qwen2.5:3b", "threshold": 8.5, "kr": True, "ref": True}
    sig1 = build_run_signature(base)
    sig2 = build_run_signature({**base, "threshold": 7.5})
    sig3 = build_run_signature({**base, "model": "deepseek-r1:1.5b"})
    sig4 = build_run_signature({**base, "kr": False})
    assert len({sig1, sig2, sig3, sig4}) == 4
