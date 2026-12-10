"""Web search tool with Gemini Search grounding primary and HTTP fallback."""

from __future__ import annotations

import logging
import re
from typing import Any

import httpx
from pydantic import BaseModel, Field

from app.security.sanitize import sanitize_query, strip_control_chars
from app.tools.base import ToolContext, ToolSpec

logger = logging.getLogger(__name__)

SEARCH_FALLBACK_URL = "https://en.wikipedia.org/w/api.php"
_HTML_TAG_RE = re.compile(r"<[^>]+>")


class WebSearchInput(BaseModel):
    """Input schema for web_search tool."""

    query: str = Field(..., min_length=2, max_length=200)
    max_results: int = Field(default=3, ge=1, le=5)


def _normalize_results(
    raw_items: list[dict[str, Any]], max_results: int
) -> list[dict[str, str]]:
    """Sanitize and cap search results."""
    cleaned: list[dict[str, str]] = []
    for item in raw_items[:max_results]:
        title = strip_control_chars(str(item.get("title", "")))[:160]
        url = str(item.get("url", "")).strip()
        snippet = strip_control_chars(str(item.get("snippet", "")))[:350]
        if url.startswith("https://") and title:
            cleaned.append({"title": title, "url": url, "snippet": snippet})
    return cleaned


async def _http_fallback_search(
    query: str, max_results: int
) -> list[dict[str, str]]:
    """Query public JSON search API as fallback when grounding returns empty."""
    params = {
        "action": "query",
        "list": "search",
        "format": "json",
        "utf8": "1",
        "srsearch": query,
        "srlimit": str(max_results),
    }
    headers = {"User-Agent": "ORION-Research-Agent/0.1"}
    async with httpx.AsyncClient(timeout=5.0) as client:
        resp = await client.get(SEARCH_FALLBACK_URL, params=params, headers=headers)
        resp.raise_for_status()
        payload = resp.json()

    items = payload.get("query", {}).get("search", [])
    results: list[dict[str, str]] = []
    for entry in items[:max_results]:
        title = str(entry.get("title", "")).strip()
        raw_snippet = _HTML_TAG_RE.sub("", str(entry.get("snippet", "")))
        slug = title.replace(" ", "_")
        if title:
            results.append(
                {
                    "title": strip_control_chars(title)[:160],
                    "url": f"https://en.wikipedia.org/wiki/{slug}",
                    "snippet": strip_control_chars(raw_snippet)[:350],
                }
            )
    return results


async def _handle_web_search(
    params: BaseModel, ctx: ToolContext
) -> tuple[dict[str, Any], bool, int]:
    """Execute web_search with TTL cache, grounding primary, and HTTP fallback."""
    assert isinstance(params, WebSearchInput)
    clean_query = sanitize_query(params.query, max_len=200)
    cache_key = f"search:{clean_query.lower()}:{params.max_results}"

    hit, cached_val = ctx.cache.get(cache_key)
    if hit:
        return cached_val, True, 0

    tokens = 0
    results: list[dict[str, str]] = []
    if ctx.llm is not None:
        try:
            grounded = await ctx.llm.search_grounding(
                query=clean_query, max_results=params.max_results
            )
            tokens = int(grounded.get("tokens", 0) or 0)
            results = _normalize_results(
                grounded.get("results", []), params.max_results
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Grounding search failed, using HTTP fallback: %s", exc)

    if not results:
        results = await _http_fallback_search(clean_query, params.max_results)

    if not results:
        raise ValueError(f"No search results found for '{clean_query}'.")

    payload = {"results": results}
    ctx.cache.set(cache_key, payload)
    return payload, False, tokens


WEB_SEARCH_SPEC = ToolSpec(
    name="web_search",
    description="Search the web for authoritative URLs and snippets.",
    input_model=WebSearchInput,
    handler=_handle_web_search,
    timeout_seconds=10.0,
)
