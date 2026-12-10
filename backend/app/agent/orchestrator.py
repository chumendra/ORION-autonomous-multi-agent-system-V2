"""Google ADK multi-agent orchestrator: Plan -> Act -> Observe -> Reflect."""

from __future__ import annotations

import logging

from google.adk.sessions import InMemorySessionService

from app.agent.adk_roles import build_adk_agents, build_final_payload, collect_facts
from app.agent.critic import evaluate_step
from app.agent.executor import select_tool_call
from app.agent.plan_runner import execute_plan_waves
from app.agent.planner import create_plan
from app.agent.state import PlanStep, RunState
from app.agent.synthesizer import synthesize_and_act
from app.security.guardrails import GuardrailViolation
from app.services.llm import LLMProtocol
from app.tools.base import ToolContext, ToolEnvelope, ToolRegistry

logger = logging.getLogger(__name__)


def _emit_observation(
    step: PlanStep, tool: str, env: ToolEnvelope, state: RunState
) -> None:
    """Record tool observation on RunState and emit SSE telemetry."""
    state.tokens_total += env.meta.tokens
    state.cache_hits += int(env.meta.cached)
    state.observations.append(
        {"step_id": step.id, "tool": tool, "ok": env.ok, "data": env.data}
    )
    state.emit(
        "observation",
        {
            "step_id": step.id, "tool": tool, "ok": env.ok, "data": env.data,
            "error": env.error.model_dump() if env.error else None,
            "meta": env.meta.model_dump(),
        },
    )


class OrionOrchestrator:
    """Autonomous multi-agent orchestrator backed by Google ADK session state."""

    def __init__(
        self, *, llm: LLMProtocol, registry: ToolRegistry,
        model: str = "gemini-2.5-flash", critic_model: str = "gemini-2.5-flash-lite",
    ) -> None:
        self._llm, self._registry = llm, registry
        self._model, self._critic_model = model, critic_model
        self._adk_agents = build_adk_agents(model, critic_model)
        self._sessions = InMemorySessionService()

    async def _execute_attempt(
        self, step: PlanStep, prior_error: str, state: RunState, tool_ctx: ToolContext
    ) -> tuple[bool, str]:
        """Run one select -> guardrail -> execute -> critic cycle."""
        call_req, exec_tokens = await select_tool_call(
            step=step, goal=state.goal, recent_observations=state.observations,
            prior_error=prior_error, llm=self._llm, registry=self._registry,
            guardrails=state.guardrails, model=self._model,
        )
        state.tokens_total += exec_tokens
        state.guardrails.check_and_record_tool_call(call_req.name, call_req.args)
        payload = {"step_id": step.id, "tool": call_req.name, "args": call_req.args}
        state.emit("tool_call", payload)
        env = await self._registry.execute(call_req.name, call_req.args, tool_ctx)
        _emit_observation(step, call_req.name, env, state)
        verdict, crit_tok = await evaluate_step(
            step=step, envelope=env, llm=self._llm,
            guardrails=state.guardrails, critic_model=self._critic_model,
        )
        state.tokens_total += crit_tok
        if verdict.passed:
            collect_facts(env.data, state)
            return True, ""
        return False, f"{verdict.reason} Hint: {verdict.retry_hint}".strip()

    async def _run_single_step(
        self, step: PlanStep, state: RunState, tool_ctx: ToolContext
    ) -> bool:
        """Execute a step with up to max_retries_per_step self-corrections."""
        max_retries = state.guardrails.limits.max_retries_per_step
        prior_error = ""
        for attempt in range(max_retries + 1):
            step.status = "running" if attempt == 0 else "retrying"
            try:
                ok, reason = await self._execute_attempt(
                    step, prior_error, state, tool_ctx
                )
                if ok:
                    step.status = "done"
                    return True
                prior_error, action = reason, "retry_with_reformulation"
            except GuardrailViolation as exc:
                if exc.code != "DUPLICATE_TOOL_CALL" or attempt >= max_retries:
                    state.gaps.append(
                        f"Step {step.id} stopped ({exc.code}): {exc.message}"
                    )
                    step.status = "failed"
                    return False
                prior_error = exc.message
                reason, action = exc.message, "switch_strategy"
            if attempt < max_retries:
                rep = {
                    "step_id": step.id, "attempt": attempt + 1,
                    "reason": reason[:240], "action": action,
                }
                state.emit("repair", rep)
        step.status = "failed"
        state.gaps.append(f"Step {step.id} failed after retries: {prior_error}")
        return False

    async def _run_pipeline(self, state: RunState, tool_ctx: ToolContext) -> None:
        """Run plan -> wave execution -> synthesize -> emit final event."""
        state.emit("thought", {"message": "Planning research and action steps."})
        steps, plan_tok = await create_plan(
            goal=state.goal, available_tools=self._registry.names(),
            llm=self._llm, guardrails=state.guardrails, model=self._model,
        )
        state.tokens_total += plan_tok
        state.steps = steps
        state.emit("plan", {"steps": [s.model_dump() for s in state.steps]})
        await execute_plan_waves(
            state=state, tool_ctx=tool_ctx, run_step_fn=self._run_single_step,
            registry=self._registry, llm=self._llm, model=self._model,
        )
        await synthesize_and_act(
            state=state, llm=self._llm, registry=self._registry,
            tool_ctx=tool_ctx, model=self._model,
        )
        state.status = "completed"
        state.emit("final", build_final_payload(state))

    async def run(self, state: RunState, tool_ctx: ToolContext) -> RunState:
        """Execute the full ORION autonomous workflow and populate RunState."""
        state.status = "running"
        await self._sessions.create_session(
            app_name="orion", user_id="anonymous", session_id=state.run_id,
            state={"goal": state.goal, "adk_agents": list(self._adk_agents.keys())},
        )
        try:
            await self._run_pipeline(state, tool_ctx)
        except Exception as exc:  # noqa: BLE001
            logger.exception("ORION run %s failed", state.run_id)
            state.status = "failed"
            state.emit("error", {"code": "RUN_FAILED", "message": str(exc)[:300]})
        finally:
            state.close_stream()
        return state
