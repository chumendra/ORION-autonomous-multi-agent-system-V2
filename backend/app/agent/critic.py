"""Critic agent: verifies each observation against the step's success_check."""

from __future__ import annotations

import json

from pydantic import ValidationError

from app.agent.state import CriticVerdict, PlanStep, load_prompt
from app.security.guardrails import RunGuardrails
from app.services.llm import LLMProtocol
from app.tools.base import ToolEnvelope


async def _ask_critic_llm(
    sys_prompt: str, llm: LLMProtocol, guardrails: RunGuardrails, critic_model: str
) -> tuple[CriticVerdict, int]:
    """Query critic LLM with 1 JSON-repair retry."""
    tokens = 0
    last_err = ""
    base_user = "Evaluate whether the observation satisfies the success_check."
    for attempt in range(2):
        guardrails.record_gemini_call()
        prompt = (
            base_user if attempt == 0 else f"{base_user}\nFix JSON error: {last_err}"
        )
        resp = await llm.generate_json(
            system_prompt=sys_prompt,
            user_prompt=prompt,
            schema=CriticVerdict,
            model=critic_model,
            temperature=0.0,
        )
        tokens += resp.total_tokens
        try:
            return CriticVerdict.model_validate(resp.parsed_json or {}), tokens
        except ValidationError as exc:
            last_err = str(exc.errors()[0]["msg"])

    return (
        CriticVerdict(
            passed=False,
            reason=f"Critic schema validation failed: {last_err}",
            retry_hint="Retry step with clearer output.",
        ),
        tokens,
    )


async def evaluate_step(
    *,
    step: PlanStep,
    envelope: ToolEnvelope,
    llm: LLMProtocol,
    guardrails: RunGuardrails,
    critic_model: str,
) -> tuple[CriticVerdict, int]:
    """Return a binary pass/fail verdict against the step's success_check."""
    if not envelope.ok:
        err_msg = envelope.error.message if envelope.error else "Tool execution failed."
        return (
            CriticVerdict(
                passed=False,
                reason=err_msg[:280],
                retry_hint="Reformulate arguments or switch tool.",
            ),
            0,
        )
    obs_snip = json.dumps(envelope.data or {}, default=str)[:1800]
    sys_prompt = load_prompt(
        "critic",
        objective=step.objective,
        success_check=step.success_check,
        observation=obs_snip,
    )
    return await _ask_critic_llm(sys_prompt, llm, guardrails, critic_model)
