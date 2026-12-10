"""SSRF-guarded HTTPS URL fetcher with readable text extraction and caching."""

from __future__ import annotations

from datetime import UTC, datetime
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin

import httpx
from pydantic import BaseModel, Field

from app.security.sanitize import wrap_untrusted_content
from app.security.url_guard import validate_https_url
from app.tools.base import ToolContext, ToolSpec

MAX_RESPONSE_BYTES = 1_048_576
MAX_REDIRECTS = 3
ALLOWED_CONTENT_TYPES = (
    "text/html",
    "text/plain",
    "application/json",
    "application/xhtml+xml",
)


class FetchUrlInput(BaseModel):
    """Input schema for fetch_url tool."""

    url: str = Field(..., min_length=10, max_length=500)
    max_chars: int = Field(default=4000, ge=100, le=6000)


class _ReadableHTMLParser(HTMLParser):
    """Minimal stdlib HTML-to-text extractor skipping script/style blocks."""

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._in_title = False
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        del attrs
        low = tag.lower()
        if low in ("script", "style", "noscript"):
            self._skip_depth += 1
        elif low == "title":
            self._in_title = True

    def handle_endtag(self, tag: str) -> None:
        low = tag.lower()
        if low in ("script", "style", "noscript") and self._skip_depth > 0:
            self._skip_depth -= 1
        elif low == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        stripped = data.strip()
        if not stripped:
            return
        if self._in_title:
            self.title_parts.append(stripped)
        else:
            self.text_parts.append(stripped)


def _extract_readable(raw_bytes: bytes, content_type: str) -> tuple[str, str]:
    """Decode response bytes and extract (title, readable_text)."""
    text = raw_bytes.decode("utf-8", errors="replace")
    if "html" not in content_type.lower():
        return "Document", text
    parser = _ReadableHTMLParser()
    parser.feed(text)
    title = " ".join(parser.title_parts).strip() or "Untitled Page"
    body = " ".join(parser.text_parts).strip()
    return title[:160], body


def _check_content_type(content_type: str) -> None:
    """Validate response Content-Type against allowlist."""
    mime = content_type.split(";", 1)[0].strip().lower()
    if mime not in ALLOWED_CONTENT_TYPES:
        raise ValueError(f"Unsupported Content-Type: {mime or 'unknown'}")


async def _fetch_following_safe_redirects(
    url: str, ctx: ToolContext
) -> tuple[str, httpx.Response]:
    """Fetch HTTPS URL, re-checking SSRF rules on every redirect hop."""
    current = validate_https_url(url, resolver=ctx.url_resolver)
    async with httpx.AsyncClient(timeout=5.0, follow_redirects=False) as client:
        for _ in range(MAX_REDIRECTS + 1):
            resp = await client.get(
                current, headers={"User-Agent": "ORION-Research-Agent/0.1"}
            )
            if resp.is_redirect:
                location = resp.headers.get("location", "")
                if not location:
                    raise ValueError("Redirect response missing Location header.")
                next_url = urljoin(current, location)
                current = validate_https_url(next_url, resolver=ctx.url_resolver)
                continue
            resp.raise_for_status()
            return current, resp
    raise ValueError("Too many redirects.")


async def _handle_fetch_url(
    params: BaseModel, ctx: ToolContext
) -> tuple[dict[str, Any], bool, int]:
    """Execute SSRF-guarded fetch_url with 1 MB cap and TTL cache."""
    assert isinstance(params, FetchUrlInput)
    safe_url = validate_https_url(params.url, resolver=ctx.url_resolver)
    cache_key = f"fetch:{safe_url}:{params.max_chars}"

    hit, cached_val = ctx.cache.get(cache_key)
    if hit:
        return cached_val, True, 0

    final_url, resp = await _fetch_following_safe_redirects(safe_url, ctx)
    _check_content_type(resp.headers.get("content-type", ""))
    raw_bytes = resp.content
    if len(raw_bytes) > MAX_RESPONSE_BYTES:
        raise ValueError(
            f"Response exceeds {MAX_RESPONSE_BYTES} bytes cap ({len(raw_bytes)})."
        )

    title, body = _extract_readable(raw_bytes, resp.headers.get("content-type", ""))
    if not body:
        raise ValueError("Fetched page contained no readable text.")

    headroom = max(50, params.max_chars - 160)
    wrapped = wrap_untrusted_content(body[:headroom], source=final_url)
    payload = {
        "url": final_url,
        "title": title,
        "text": wrapped[: params.max_chars],
        "fetched_at": datetime.now(UTC).isoformat(),
    }
    ctx.cache.set(cache_key, payload)
    return payload, False, 0


FETCH_URL_SPEC = ToolSpec(
    name="fetch_url",
    description="Fetch readable text from an HTTPS URL with SSRF protection.",
    input_model=FetchUrlInput,
    handler=_handle_fetch_url,
    timeout_seconds=8.0,
)
