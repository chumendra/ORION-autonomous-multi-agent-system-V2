"""Plan wave execution and re-plan helpers for OrionOrchestrator."""

from __future__ import annotations

import asyncio

from app.agent.planner import replan_remaining
from app.agent.state import PlanStep, RunState
from app.security.guardrails import GuardrailViolationError
from app.services.llm import LLMProtocol
from app.tools.base import ToolContext, ToolRegistry


async def apply_replan(
    *,
    failed_step: PlanStep,
    done_ids: set[int],
    failed_ids: set[int],
    state: RunState,
    registry: ToolRegistry,
    llm: LLMProtocol,
    model: str,
) -> None:
    """Trigger at most one re-plan when a step fails after retries."""
    done_steps = [s for s in state.steps if s.id in done_ids]
    new_steps, tok = await replan_remaining(
        goal=state.goal, completed_steps=done_steps, failed_step=failed_step,
        failure_reason=state.gaps[-1] if state.gaps else "Step failed",
        available_tools=registry.names(), llm=llm,
        guardrails=state.guardrails, model=model,
    )
    state.tokens_total += tok
    offset = max(done_ids | failed_ids, default=0)
    remapped = [
        ns.model_copy(update={"id": idx, "depends_on": []})
        for idx, ns in enumerate(new_steps, start=offset + 1) if idx <= 12
    ]
    state.steps = done_steps + remapped
    reason = f"Re-planned after step {failed_step.id} failure."
    state.emit(
        "repair",
        {"step_id": failed_step.id, "attempt": 1, "reason": reason, "action": "replan"},
    )
    state.emit("plan", {"steps": [s.model_dump() for s in state.steps]})


async def execute_plan_waves(
    *, state: RunState, tool_ctx: ToolContext, run_step_fn: object,
    registry: ToolRegistry, llm: LLMProtocol, model: str,
) -> None:
    """Execute dependency-ready plan steps in parallel waves with at most 1 re-plan."""
    done_ids: set[int] = set()
    failed_ids: set[int] = set()
    while True:
        pending = [
            s for s in state.steps if s.id not in done_ids and s.id not in failed_ids
        ]
        if not pending:
            break
        ready = [
            s for s in pending if all(d in done_ids for d in s.depends_on)
        ] or [pending[0]]
        coros = [run_step_fn(s, state, tool_ctx) for s in ready]  # type: ignore[operator]
        results = await asyncio.gather(*coros)
        failed_step = next(
            (s for s, ok in zip(ready, results, strict=True) if not ok), None
        )
        for s, ok in zip(ready, results, strict=True):
            (done_ids if ok else failed_ids).add(s.id)
        can_replan = state.guardrails.replans < state.guardrails.limits.max_replans
        if failed_step and can_replan:
            try:
                await apply_replan(
                    failed_step=failed_step, done_ids=done_ids, failed_ids=failed_ids,
                    state=state, registry=registry, llm=llm, model=model,
                )
            except (GuardrailViolationError, ValueError) as exc:
                state.gaps.append(f"Re-plan skipped: {exc}")
