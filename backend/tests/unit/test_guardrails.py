"""Unit tests for guardrails, budgets, duplicate-call detector, and rate limit."""

from __future__ import annotations

import pytest

from app.security.guardrails import (
    BudgetLimits,
    GuardrailViolationError,
    RunGuardrails,
)
from app.security.ratelimit import ConcurrencyLimiter


def test_guardrails_allowlist_and_duplicate_detection() -> None:
    """Disallowed tools and duplicate (tool, args) calls are blocked."""
    guards = RunGuardrails(limits=BudgetLimits(max_tool_calls=5))
    with pytest.raises(GuardrailViolationError) as exc_info:
        guards.check_and_record_tool_call("exec_shell", {"cmd": "ls"})
    assert exc_info.value.code == "TOOL_NOT_ALLOWED"

    guards.check_and_record_tool_call("web_search", {"query": "firebase pricing"})
    with pytest.raises(GuardrailViolationError) as dup_exc:
        guards.check_and_record_tool_call("web_search", {"query": "firebase pricing"})
    assert dup_exc.value.code == "DUPLICATE_TOOL_CALL"


def test_guardrails_budgets_enforced() -> None:
    """Tool, Gemini, and re-plan limits raise GuardrailViolationError when exhausted."""
    guards = RunGuardrails(
        limits=BudgetLimits(max_tool_calls=2, max_gemini_calls=1, max_replans=1)
    )
    guards.check_and_record_tool_call("calculator", {"expression": "1+1"})
    guards.check_and_record_tool_call("calculator", {"expression": "2+2"})
    with pytest.raises(GuardrailViolationError) as tool_exc:
        guards.check_and_record_tool_call("calculator", {"expression": "3+3"})
    assert tool_exc.value.code == "TOOL_BUDGET_EXCEEDED"

    guards.record_gemini_call()
    with pytest.raises(GuardrailViolationError) as llm_exc:
        guards.record_gemini_call()
    assert llm_exc.value.code == "GEMINI_BUDGET_EXCEEDED"

    guards.record_replan()
    with pytest.raises(GuardrailViolationError) as replan_exc:
        guards.record_replan()
    assert replan_exc.value.code == "REPLAN_BUDGET_EXCEEDED"


@pytest.mark.asyncio
async def test_concurrency_limiter_per_ip() -> None:
    """At most 1 concurrent run per IP is allowed until released."""
    limiter = ConcurrencyLimiter(max_concurrent_per_ip=1)
    assert await limiter.acquire("1.2.3.4") is True
    assert await limiter.acquire("1.2.3.4") is False
    assert await limiter.acquire("5.6.7.8") is True
    await limiter.release("1.2.3.4")
    assert await limiter.acquire("1.2.3.4") is True
