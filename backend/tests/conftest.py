"""Shared pytest fixtures for offline ORION tests."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

# Ensure config can be tested safely without real credentials.
os.environ.setdefault("GEMINI_API_KEY", "orion-offline-test-token")
os.environ.setdefault("ALLOWED_ORIGINS", "http://localhost:3000")
os.environ.setdefault("RATE_LIMIT", "5/minute")


@pytest.fixture
def tmp_artifacts_dir(tmp_path: Path) -> Path:
    """Provide an isolated temporary directory for artifacts."""
    target = tmp_path / "artifacts"
    target.mkdir(parents=True, exist_ok=True)
    return target
