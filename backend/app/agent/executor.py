"""Executor agent: selects allowlisted tool calls via Gemini function calling."""

from __future__ import annotations

import json
from typing import Any

from app.agent.state import PlanStep, load_prompt
from app.security.guardrails import RunGuardrails
from app.services.llm import LLMProtocol, ToolCallRequest
from app.tools.base import ToolRegistry


def _build_user_prompt(
    step: PlanStep, goal: str, recent_observations: list[dict[str, Any]]
) -> str:
    """Build bounded user context for tool selection."""
    context_snip = json.dumps(recent_observations[-2:], default=str)[:1800]
    return (
        f"Goal: {goal}\n"
        f"Step {step.id}: {step.objective}\n"
        f"Success rule: {step.success_check}\n"
        f"Recent context: {context_snip}"
    )


async def select_tool_call(
    *,
    step: PlanStep,
    goal: str,
    recent_observations: list[dict[str, Any]],
    prior_error: str,
    llm: LLMProtocol,
    registry: ToolRegistry,
    guardrails: RunGuardrails,
    model: str,
) -> tuple[ToolCallRequest, int]:
    """Pick one tool call via Gemini function calling with 1 repair retry."""
    sys_prompt = load_prompt(
        "executor",
        objective=step.objective,
        tool_hint=step.tool_hint,
        prior_error=prior_error or "none",
    )
    base_user = _build_user_prompt(step, goal, recent_observations)
    tokens = 0
    declarations = registry.declarations()

    for attempt in range(2):
        guardrails.record_gemini_call()
        user_prompt = (
            base_user
            if attempt == 0
            else f"{base_user}\nRepair: Return a single function call."
        )
        resp = await llm.generate_with_tools(
            system_prompt=sys_prompt,
            user_prompt=user_prompt,
            tool_declarations=declarations,
            model=model,
            temperature=0.1,
        )
        tokens += resp.total_tokens
        if resp.tool_calls:
            return resp.tool_calls[0], tokens

    raise ValueError(f"Executor produced no function call for step {step.id}.")
