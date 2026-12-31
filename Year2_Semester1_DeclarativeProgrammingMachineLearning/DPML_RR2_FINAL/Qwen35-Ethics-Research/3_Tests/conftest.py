"""Shared pytest fixtures."""

from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def project_root() -> Path:
    return PROJECT_ROOT


@pytest.fixture(scope="session")
def default_config(project_root: Path):
    from ethics_common.config import load_config

    return load_config(project_root / "config.yaml", project_root)
