"""Unit tests for GeminiClient wrapper (mocked genai.Client, zero network)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.llm import GeminiClient


def _make_raw(
    *,
    text: str = "",
    function_calls: list[object] | None = None,
    grounding_chunks: list[object] | None = None,
    tokens: tuple[int, int, int] = (10, 5, 15),
) -> SimpleNamespace:
    """Create a minimal mock Gemini SDK response object."""
    usage = SimpleNamespace(
        prompt_token_count=tokens[0],
        candidates_token_count=tokens[1],
        total_token_count=tokens[2],
    )
    cands = (
        [
            SimpleNamespace(
                grounding_metadata=SimpleNamespace(grounding_chunks=grounding_chunks)
            )
        ]
        if grounding_chunks is not None
        else []
    )
    return SimpleNamespace(
        text=text,
        function_calls=function_calls or [],
        candidates=cands,
        usage_metadata=usage,
    )


def _client_with_mock(side_effect: object) -> tuple[GeminiClient, AsyncMock]:
    """Construct GeminiClient with mocked async generate_content."""
    with patch("app.services.llm.genai.Client") as mock_cls:
        gen_mock = AsyncMock(side_effect=side_effect)
        instance = MagicMock()
        instance.aio.models.generate_content = gen_mock
        mock_cls.return_value = instance
        client = GeminiClient(gemini_api_key="orion-mock-token", max_retries=1)
        return client, gen_mock


@pytest.mark.asyncio
async def test_gemini_client_generate_json_and_bad_json() -> None:
    """generate_json parses valid JSON tokens and handles malformed JSON gracefully."""
    client, _ = _client_with_mock(
        [
            _make_raw(text='{"passed": true}', tokens=(12, 8, 20)),
            _make_raw(text="{bad-json", tokens=(4, 2, 6)),
        ]
    )
    ok_res = await client.generate_json(system_prompt="sys", user_prompt="usr")
    assert ok_res.parsed_json == {"passed": True}
    assert ok_res.total_tokens == 20

    bad_res = await client.generate_json(system_prompt="sys", user_prompt="usr")
    assert bad_res.parsed_json is None
    assert bad_res.total_tokens == 6


@pytest.mark.asyncio
async def test_gemini_client_tools_and_grounding() -> None:
    """Extract tool calls and grounding URIs from Gemini responses."""
    fc = SimpleNamespace(name="web_search", args={"query": "Supabase pricing"})
    chunk = SimpleNamespace(
        web=SimpleNamespace(
            uri="https://supabase.com/pricing", title="Supabase Pricing"
        )
    )
    client, _ = _client_with_mock(
        [
            _make_raw(function_calls=[fc], tokens=(15, 10, 25)),
            _make_raw(
                text="Supabase offers 500MB free.",
                grounding_chunks=[chunk],
                tokens=(10, 10, 20),
            ),
        ]
    )
    tool_res = await client.generate_with_tools(
        system_prompt="sys",
        user_prompt="usr",
        tool_declarations=[
            {"name": "web_search", "description": "s", "parameters": {}}
        ],
    )
    assert len(tool_res.tool_calls) == 1
    assert tool_res.tool_calls[0].name == "web_search"

    grounded = await client.search_grounding(query="Supabase pricing", max_results=3)
    assert grounded["results"][0]["url"] == "https://supabase.com/pricing"
    assert grounded["tokens"] == 20


@pytest.mark.asyncio
async def test_gemini_client_retry_backoff_and_error_raise() -> None:
    """Transient errors retry with sleep backoff; persistent errors re-raise."""
    client, gen_mock = _client_with_mock(
        [RuntimeError("503"), _make_raw(text='{"ok": 1}', tokens=(5, 5, 10))]
    )
    with patch("app.services.llm.asyncio.sleep", new_callable=AsyncMock) as sleep_mock:
        res = await client.generate_json(system_prompt="sys", user_prompt="usr")
    assert res.parsed_json == {"ok": 1}
    sleep_mock.assert_awaited_once_with(0.5)
    assert gen_mock.await_count == 2

    fail_client, _ = _client_with_mock(
        [RuntimeError("down"), RuntimeError("still down")]
    )
    with (
        patch("app.services.llm.asyncio.sleep", new_callable=AsyncMock),
        pytest.raises(RuntimeError, match="still down"),
    ):
        await fail_client.generate_json(system_prompt="sys", user_prompt="usr")
