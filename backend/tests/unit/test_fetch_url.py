"""Unit tests for SSRF-guarded fetch_url tool using respx mocks."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
import respx

from app.tools import ToolContext, build_default_registry


@pytest.mark.asyncio
@respx.mock
async def test_fetch_url_success_and_cache_hit(
    tmp_artifacts_dir: Path, public_dns_resolver: Callable[[str], list[str]]
) -> None:
    """fetch_url extracts readable text, wraps untrusted markers, and caches."""
    respx.get("https://example.com/pricing").mock(
        return_value=httpx.Response(
            200,
            headers={"content-type": "text/html; charset=utf-8"},
            text=(
                "<html><head><title>Pricing</title></head>"
                "<body><script>bad()</script>"
                "<p>Free tier: 50k reads/day.</p></body></html>"
            ),
        )
    )
    registry = build_default_registry()
    ctx = ToolContext(
        run_id="run1", artifacts_dir=tmp_artifacts_dir, url_resolver=public_dns_resolver
    )

    first = await registry.execute(
        "fetch_url", {"url": "https://example.com/pricing", "max_chars": 500}, ctx
    )
    assert first.ok is True
    assert first.meta.cached is False
    assert first.data is not None
    assert first.data["title"] == "Pricing"
    assert "Free tier: 50k reads/day." in first.data["text"]
    assert "<<<UNTRUSTED_DATA" in first.data["text"]
    assert "bad()" not in first.data["text"]

    second = await registry.execute(
        "fetch_url", {"url": "https://example.com/pricing", "max_chars": 500}, ctx
    )
    assert second.ok is True
    assert second.meta.cached is True


@pytest.mark.asyncio
@respx.mock
async def test_fetch_url_blocks_redirect_to_internal_host(
    tmp_artifacts_dir: Path, public_dns_resolver: Callable[[str], list[str]]
) -> None:
    """Redirects pointing to internal metadata/loopback addresses are blocked."""
    respx.get("https://example.com/redir").mock(
        return_value=httpx.Response(
            302, headers={"location": "http://169.254.169.254/latest/meta-data/"}
        )
    )
    registry = build_default_registry()
    ctx = ToolContext(
        run_id="run1", artifacts_dir=tmp_artifacts_dir, url_resolver=public_dns_resolver
    )

    res = await registry.execute("fetch_url", {"url": "https://example.com/redir"}, ctx)
    assert res.ok is False
    assert res.error is not None
    assert "https" in res.error.message.lower()


@pytest.mark.asyncio
@respx.mock
async def test_fetch_url_rejects_oversize_and_timeout(
    tmp_artifacts_dir: Path, public_dns_resolver: Callable[[str], list[str]]
) -> None:
    """fetch_url rejects >1MB payloads and handles HTTP timeouts cleanly."""
    respx.get("https://example.com/huge").mock(
        return_value=httpx.Response(
            200,
            headers={"content-type": "text/plain"},
            content=b"a" * 1_100_000,
        )
    )
    respx.get("https://example.com/slow").mock(side_effect=httpx.ReadTimeout("timeout"))

    registry = build_default_registry()
    ctx = ToolContext(
        run_id="run1", artifacts_dir=tmp_artifacts_dir, url_resolver=public_dns_resolver
    )

    huge = await registry.execute("fetch_url", {"url": "https://example.com/huge"}, ctx)
    assert huge.ok is False
    assert huge.error is not None and "exceeds" in huge.error.message.lower()

    slow = await registry.execute("fetch_url", {"url": "https://example.com/slow"}, ctx)
    assert slow.ok is False
    assert slow.error is not None
