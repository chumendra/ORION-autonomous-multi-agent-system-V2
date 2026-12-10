"""Fail-fast environment configuration for ORION."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


class ConfigError(RuntimeError):
    """Raised when required configuration is missing or invalid."""


@dataclass(frozen=True)
class Settings:
    """Validated runtime settings loaded from environment variables."""

    gemini_api_key: str
    allowed_origins: tuple[str, ...]
    rate_limit: str
    google_cloud_project: str
    orion_model: str
    orion_critic_model: str
    artifacts_dir: Path
    max_concurrent_per_ip: int = 1


def _require_env(name: str) -> str:
    """Return a non-empty environment variable or raise ConfigError."""
    value = os.getenv(name, "").strip()
    if not value:
        raise ConfigError(
            f"Missing required environment variable: {name}. "
            f"Copy .env.example to .env and set {name}."
        )
    return value


def _parse_origins(raw: str) -> tuple[str, ...]:
    """Parse and validate comma-separated CORS origins."""
    origins = tuple(item.strip().rstrip("/") for item in raw.split(",") if item.strip())
    if not origins:
        raise ConfigError("ALLOWED_ORIGINS must contain at least one origin URL.")
    if "*" in origins:
        raise ConfigError("ALLOWED_ORIGINS cannot contain wildcard '*'.")
    return origins


def load_settings(env_file: str | Path | None = None) -> Settings:
    """Load and validate ORION settings from environment variables."""
    if env_file is not None:
        load_dotenv(dotenv_path=env_file, override=False)
    else:
        load_dotenv(override=False)

    gemini_key = _require_env("GEMINI_API_KEY")
    origins = _parse_origins(_require_env("ALLOWED_ORIGINS"))
    rate_limit = _require_env("RATE_LIMIT")

    return Settings(
        gemini_api_key=gemini_key,
        allowed_origins=origins,
        rate_limit=rate_limit,
        google_cloud_project=os.getenv("GOOGLE_CLOUD_PROJECT", "").strip(),
        orion_model=os.getenv("ORION_MODEL", "gemini-2.5-flash").strip(),
        orion_critic_model=os.getenv(
            "ORION_CRITIC_MODEL", "gemini-2.5-flash-lite"
        ).strip(),
        artifacts_dir=Path(os.getenv("ARTIFACTS_DIR", "./artifacts").strip()),
    )
