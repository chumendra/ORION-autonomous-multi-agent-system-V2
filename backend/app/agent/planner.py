"""Planner agent: converts goal into <=6 dependency-ordered steps."""

from __future__ import annotations

from pydantic import ValidationError

from app.agent.state import PlanOutput, PlanStep, load_prompt
from app.security.guardrails import RunGuardrails
from app.services.llm import LLMProtocol


def _split_prompt(rendered: str) -> tuple[str, str]:
    """Split versioned prompt into system instructions and user task."""
    return rendered, "Produce the JSON execution plan now."


async def _validated_plan(
    *,
    system_prompt: str,
    user_prompt: str,
    llm: LLMProtocol,
    guardrails: RunGuardrails,
    model: str,
) -> tuple[list[PlanStep], int]:
    """Call LLM for JSON plan with exactly one schema-repair retry."""
    tokens = 0
    last_err = ""
    for attempt in range(2):
        guardrails.record_gemini_call()
        prompt = (
            user_prompt
            if attempt == 0
            else f"{user_prompt}\nFix schema validation error: {last_err}"
        )
        resp = await llm.generate_json(
            system_prompt=system_prompt,
            user_prompt=prompt,
            schema=PlanOutput,
            model=model,
            temperature=0.1,
        )
        tokens += resp.total_tokens
        try:
            parsed = PlanOutput.model_validate(resp.parsed_json or {})
            capped = parsed.steps[: guardrails.limits.max_plan_steps]
            return capped, tokens
        except ValidationError as exc:
            last_err = str(exc.errors()[0]["msg"])
    raise ValueError(f"Planner failed schema validation after repair: {last_err}")


async def create_plan(
    *,
    goal: str,
    available_tools: list[str],
    llm: LLMProtocol,
    guardrails: RunGuardrails,
    model: str,
) -> tuple[list[PlanStep], int]:
    """Generate the initial <=6 step plan for a user goal."""
    rendered = load_prompt(
        "planner",
        goal=goal,
        max_steps=guardrails.limits.max_plan_steps,
        tools=", ".join(available_tools),
    )
    sys_p, usr_p = _split_prompt(rendered)
    return await _validated_plan(
        system_prompt=sys_p,
        user_prompt=usr_p,
        llm=llm,
        guardrails=guardrails,
        model=model,
    )


async def replan_remaining(
    *,
    goal: str,
    completed_steps: list[PlanStep],
    failed_step: PlanStep,
    failure_reason: str,
    available_tools: list[str],
    llm: LLMProtocol,
    guardrails: RunGuardrails,
    model: str,
) -> tuple[list[PlanStep], int]:
    """Generate a single replacement plan after an unrecoverable step failure."""
    guardrails.record_replan()
    rendered = load_prompt(
        "planner",
        goal=goal,
        max_steps=max(1, guardrails.limits.max_plan_steps - len(completed_steps)),
        tools=", ".join(available_tools),
    )
    done_ids = [s.id for s in completed_steps]
    usr_p = (
        f"Re-plan remaining work. Completed step IDs: {done_ids}. "
        f"Step {failed_step.id} ('{failed_step.objective}') failed: {failure_reason}. "
        "Emit replacement steps using alternative tools or queries."
    )
    return await _validated_plan(
        system_prompt=rendered,
        user_prompt=usr_p,
        llm=llm,
        guardrails=guardrails,
        model=model,
    )
