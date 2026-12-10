"""Shared pytest fixtures for offline ORION tests."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from app.services.llm import LLMResponse, ToolCallRequest

# Ensure config can be tested safely without real credentials.
os.environ.setdefault("GEMINI_API_KEY", "orion-offline-test-token")
os.environ.setdefault("ALLOWED_ORIGINS", "http://localhost:3000")
os.environ.setdefault("RATE_LIMIT", "5/minute")


class FakeLLM:
    """Deterministic scripted LLM mock implementing LLMProtocol (zero network)."""

    def __init__(
        self,
        json_responses: list[LLMResponse] | None = None,
        tool_responses: list[LLMResponse] | None = None,
        grounding_responses: list[dict[str, Any]] | None = None,
    ) -> None:
        self._json = list(json_responses or [])
        self._tools = list(tool_responses or [])
        self._grounding = list(grounding_responses or [])
        self.json_calls: list[dict[str, Any]] = []
        self.tool_calls: list[dict[str, Any]] = []
        self.grounding_calls: list[str] = []

    async def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: type[BaseModel] | None = None,
        model: str | None = None,
        temperature: float = 0.1,
    ) -> LLMResponse:
        del schema, temperature
        self.json_calls.append(
            {
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "model": model or "fake-gemini",
            }
        )
        if self._json:
            return self._json.pop(0)
        return LLMResponse(
            text="{}",
            parsed_json={},
            tokens_in=10,
            tokens_out=10,
            total_tokens=20,
        )

    async def generate_with_tools(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        tool_declarations: list[dict[str, Any]],
        model: str | None = None,
        temperature: float = 0.1,
    ) -> LLMResponse:
        del temperature
        self.tool_calls.append(
            {
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "tool_names": [d["name"] for d in tool_declarations],
                "model": model or "fake-gemini",
            }
        )
        if self._tools:
            return self._tools.pop(0)
        return LLMResponse(
            tool_calls=[ToolCallRequest(name="web_search", args={"query": "fallback"})],
            total_tokens=20,
        )

    async def search_grounding(
        self,
        *,
        query: str,
        max_results: int = 5,
    ) -> dict[str, Any]:
        del max_results
        self.grounding_calls.append(query)
        if self._grounding:
            return self._grounding.pop(0)
        return {"results": [], "tokens": 0}


@pytest.fixture
def tmp_artifacts_dir(tmp_path: Path) -> Path:
    """Provide an isolated temporary directory for artifacts."""
    target = tmp_path / "artifacts"
    target.mkdir(parents=True, exist_ok=True)
    return target


@pytest.fixture
def public_dns_resolver() -> Callable[[str], list[str]]:
    """Deterministic public IP resolver for offline SSRF tests."""
    return lambda _host: ["93.184.216.34"]
