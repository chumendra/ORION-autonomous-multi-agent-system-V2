"""Unit tests for web_search tool (grounding, fallback, cache, failures)."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx

from app.tools import ToolContext, build_default_registry
from app.tools.web_search import SEARCH_FALLBACK_URL
from tests.conftest import FakeLLM


@pytest.mark.asyncio
@respx.mock
async def test_web_search_http_fallback_and_cache(tmp_artifacts_dir: Path) -> None:
    """Fallback search parses HTTP JSON, caches normalized query, and hits cache."""
    route = respx.get(SEARCH_FALLBACK_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "query": {
                    "search": [
                        {
                            "title": "Firebase",
                            "snippet": "<b>Google</b> BaaS platform",
                        },
                        {
                            "title": "Supabase",
                            "snippet": "Open source Postgres BaaS",
                        },
                    ]
                }
            },
        )
    )
    registry = build_default_registry()
    ctx = ToolContext(run_id="run1", artifacts_dir=tmp_artifacts_dir, llm=FakeLLM())

    res1 = await registry.execute(
        "web_search", {"query": "  Firebase   pricing ", "max_results": 2}, ctx
    )
    assert res1.ok is True
    assert res1.meta.cached is False
    assert len(res1.data["results"]) == 2
    assert route.call_count == 1

    res2 = await registry.execute(
        "web_search", {"query": "firebase pricing", "max_results": 2}, ctx
    )
    assert res2.ok is True
    assert res2.meta.cached is True
    assert route.call_count == 1


@pytest.mark.asyncio
@respx.mock
async def test_web_search_empty_and_timeout_error(tmp_artifacts_dir: Path) -> None:
    """Empty results and HTTP timeouts return normalized error envelopes."""
    respx.get(SEARCH_FALLBACK_URL).mock(
        return_value=httpx.Response(200, json={"query": {"search": []}})
    )
    registry = build_default_registry()
    ctx = ToolContext(run_id="run1", artifacts_dir=tmp_artifacts_dir)

    empty = await registry.execute("web_search", {"query": "nonexistent xyz"}, ctx)
    assert empty.ok is False
    assert empty.error is not None

    respx.get(SEARCH_FALLBACK_URL).mock(side_effect=httpx.ConnectTimeout("timed out"))
    timed_out = await registry.execute("web_search", {"query": "another query"}, ctx)
    assert timed_out.ok is False
    assert timed_out.error is not None
