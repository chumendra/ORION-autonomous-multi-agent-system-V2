"""Unit tests for fail-fast config validation and /health endpoint."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import ConfigError, Settings, load_settings
from app.main import create_app


def test_load_settings_fails_fast_on_missing_key(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Missing GEMINI_API_KEY must raise ConfigError immediately."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("ALLOWED_ORIGINS", "http://localhost:3000")
    monkeypatch.setenv("RATE_LIMIT", "5/minute")

    with pytest.raises(ConfigError, match="GEMINI_API_KEY"):
        load_settings(env_file=tmp_path / "missing.env")


def test_load_settings_rejects_wildcard_cors(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Wildcard '*' in ALLOWED_ORIGINS must be rejected."""
    monkeypatch.setenv("GEMINI_API_KEY", "orion-test-token")
    monkeypatch.setenv("ALLOWED_ORIGINS", "*")
    monkeypatch.setenv("RATE_LIMIT", "5/minute")

    with pytest.raises(ConfigError, match="wildcard"):
        load_settings(env_file=tmp_path / "missing.env")


def test_health_endpoint_and_security_headers() -> None:
    """GET /health returns 200 with expected payload and security headers."""
    settings = Settings(
        gemini_api_key="orion-test-token",
        allowed_origins=("http://localhost:3000",),
        rate_limit="5/minute",
        google_cloud_project="orion-test",
        orion_model="gemini-2.5-flash",
        orion_critic_model="gemini-2.5-flash-lite",
        artifacts_dir=__import__("pathlib").Path("./artifacts"),
    )
    app = create_app(settings=settings)
    client = TestClient(app)

    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "Content-Security-Policy" in response.headers
