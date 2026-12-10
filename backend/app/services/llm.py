"""Thin Gemini client wrapper with low-temperature JSON, tools, and backoff."""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from typing import Any, Protocol

from google import genai
from google.genai import types
from pydantic import BaseModel

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ToolCallRequest:
    """Normalized function call requested by the model."""
    name: str
    args: dict[str, Any]


@dataclass
class LLMResponse:
    """Normalized response returned by GeminiClient or FakeLLM."""
    text: str = ""
    parsed_json: Any = None
    tool_calls: list[ToolCallRequest] = field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0
    total_tokens: int = 0
    model: str = "gemini-2.5-flash"


class LLMProtocol(Protocol):
    """Interface implemented by GeminiClient and test FakeLLM."""
    async def generate_json(
        self, *, system_prompt: str, user_prompt: str,
        schema: type[BaseModel] | None = None,
        model: str | None = None, temperature: float = 0.1,
    ) -> LLMResponse:
        """Generate structured JSON adhering to an optional schema."""
        ...

    async def generate_with_tools(
        self, *, system_prompt: str, user_prompt: str,
        tool_declarations: list[dict[str, Any]],
        model: str | None = None, temperature: float = 0.1,
    ) -> LLMResponse:
        """Select a tool call via function calling."""
        ...

    async def search_grounding(
        self, *, query: str, max_results: int = 5
    ) -> dict[str, Any]:
        """Run Google Search grounding and return results."""
        ...


def _extract_tokens(raw_response: Any) -> tuple[int, int, int]:
    """Extract input, output, and total token counts safely."""
    meta = getattr(raw_response, "usage_metadata", None)
    if meta is None:
        return 0, 0, 0
    t_in = int(getattr(meta, "prompt_token_count", 0) or 0)
    t_out = int(getattr(meta, "candidates_token_count", 0) or 0)
    total = int(getattr(meta, "total_token_count", 0) or (t_in + t_out))
    return t_in, t_out, total


def _extract_function_calls(raw_response: Any) -> list[ToolCallRequest]:
    """Extract function calls from a Gemini response."""
    calls: list[ToolCallRequest] = []
    for fc in getattr(raw_response, "function_calls", None) or []:
        name = str(getattr(fc, "name", "") or "")
        args = dict(getattr(fc, "args", {}) or {})
        if name:
            calls.append(ToolCallRequest(name=name, args=args))
    return calls


def _extract_grounding(raw_response: Any, max_results: int) -> list[dict[str, str]]:
    """Extract title, url, and snippet items from grounding metadata."""
    cands = getattr(raw_response, "candidates", None) or []
    if not cands:
        return []
    grounding = getattr(cands[0], "grounding_metadata", None)
    chunks = getattr(grounding, "grounding_chunks", None) or []
    summary = (getattr(raw_response, "text", "") or "").strip()
    out: list[dict[str, str]] = []
    for chunk in chunks[:max_results]:
        web = getattr(chunk, "web", None)
        url = str(getattr(web, "uri", "") or "") if web else ""
        title = str(getattr(web, "title", "") or url) if web else ""
        if url:
            snip = summary[:400] or title[:200]
            out.append({"title": title[:160], "url": url, "snippet": snip})
    return out


class GeminiClient:
    """Async Gemini API client with retry/backoff and token telemetry."""

    def __init__(
        self, gemini_api_key: str,
        default_model: str = "gemini-2.5-flash", max_retries: int = 2,
    ) -> None:
        self._client = genai.Client(api_key=gemini_api_key)
        self._default_model, self._max_retries = default_model, max_retries

    async def _call(
        self, model: str, contents: str, cfg: types.GenerateContentConfig
    ) -> Any:
        """Call Gemini with bounded exponential backoff on transient failures."""
        last_exc: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                return await self._client.aio.models.generate_content(
                    model=model, contents=contents, config=cfg
                )
            except Exception as exc:
                last_exc = exc
                logger.warning("Gemini attempt %d failed: %s", attempt + 1, type(exc))
                if attempt < self._max_retries:
                    await asyncio.sleep(0.5 * (2**attempt))
        assert last_exc is not None
        raise last_exc

    async def generate_json(
        self, *, system_prompt: str, user_prompt: str,
        schema: type[BaseModel] | None = None,
        model: str | None = None, temperature: float = 0.1,
    ) -> LLMResponse:
        """Call Gemini in JSON mode with low temperature."""
        target = model or self._default_model
        cfg = types.GenerateContentConfig(
            system_instruction=system_prompt, temperature=temperature,
            response_mime_type="application/json", response_schema=schema,
        )
        raw = await self._call(target, user_prompt, cfg)
        text = getattr(raw, "text", "") or ""
        try:
            parsed = json.loads(text) if text else None
        except json.JSONDecodeError:
            parsed = None
        t_in, t_out, total = _extract_tokens(raw)
        return LLMResponse(
            text=text, parsed_json=parsed, tokens_in=t_in,
            tokens_out=t_out, total_tokens=total, model=target,
        )

    async def generate_with_tools(
        self, *, system_prompt: str, user_prompt: str,
        tool_declarations: list[dict[str, Any]],
        model: str | None = None, temperature: float = 0.1,
    ) -> LLMResponse:
        """Call Gemini with function declarations for deterministic tool selection."""
        target = model or self._default_model
        decls = [types.FunctionDeclaration(**d) for d in tool_declarations]
        cfg = types.GenerateContentConfig(
            system_instruction=system_prompt, temperature=temperature,
            tools=[types.Tool(function_declarations=decls)],
            tool_config=types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(mode="AUTO")
            ),
        )
        raw = await self._call(target, user_prompt, cfg)
        t_in, t_out, total = _extract_tokens(raw)
        return LLMResponse(
            text=getattr(raw, "text", "") or "",
            tool_calls=_extract_function_calls(raw),
            tokens_in=t_in, tokens_out=t_out, total_tokens=total, model=target,
        )

    async def search_grounding(
        self, *, query: str, max_results: int = 5
    ) -> dict[str, Any]:
        """Run Gemini Google Search grounding for live web results."""
        cfg = types.GenerateContentConfig(
            temperature=0.0, tools=[types.Tool(google_search=types.GoogleSearch())]
        )
        raw = await self._call(self._default_model, f"Search: {query}", cfg)
        t_in, t_out, total = _extract_tokens(raw)
        return {
            "results": _extract_grounding(raw, max_results),
            "tokens": total or (t_in + t_out),
        }
