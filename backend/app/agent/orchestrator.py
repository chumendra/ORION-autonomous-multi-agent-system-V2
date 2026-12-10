"""Google ADK multi-agent orchestrator: Plan -> Act -> Observe -> Reflect."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from google.adk.agents import LlmAgent
from google.adk.sessions import InMemorySessionService

from app.agent.critic import evaluate_step
from app.agent.executor import select_tool_call
from app.agent.planner import create_plan, replan_remaining
from app.agent.state import PlanStep, RunState
from app.agent.synthesizer import synthesize_and_act
from app.security.guardrails import GuardrailViolation
from app.services.llm import LLMProtocol
from app.tools.base import ToolContext, ToolRegistry

logger = logging.getLogger(__name__)


def build_adk_agents(
    model: str = "gemini-2.5-flash", critic_model: str = "gemini-2.5-flash-lite"
) -> dict[str, LlmAgent]:
    """Instantiate Google ADK LlmAgent definitions for ORION's four roles."""
    return {
        "planner": LlmAgent(name="orion_planner", model=model, instruction="Plan."),
        "executor": LlmAgent(name="orion_executor", model=model, instruction="Act."),
        "critic": LlmAgent(
            name="orion_critic", model=critic_model, instruction="Check."
        ),
        "synthesizer": LlmAgent(
            name="orion_synthesizer", model=model, instruction="Report."
        ),
    }


def _collect_facts(data: dict[str, Any] | None, state: RunState) -> None:
    """Store source-backed facts or search snippets into RunState."""
    if not data:
        return
    if isinstance(data.get("facts"), list):
        state.facts.extend(data["facts"])
    elif isinstance(data.get("results"), list):
        for item in data["results"][:3]:
            if item.get("url"):
                state.facts.append(
                    {
                        "claim": item.get("title", "Source"),
                        "value": item.get("snippet", "")[:200],
                        "source_url": item["url"],
                    }
                )


def _build_final_payload(state: RunState) -> dict[str, Any]:
    """Assemble final SSE summary payload from completed RunState."""
    return {
        "status": "completed",
        "steps": [s.model_dump() for s in state.steps],
        "report_markdown": state.report_markdown,
        "action_plan": state.action_plan,
        "artifacts": state.artifacts,
        "gaps": state.gaps,
        "metrics": {
            "steps_total": len(state.steps),
            "steps_done": sum(1 for s in state.steps if s.status == "done"),
            "tool_calls": state.guardrails.tool_calls,
            "gemini_calls": state.guardrails.gemini_calls,
            "replans": state.guardrails.replans,
            "tokens_total": state.tokens_total,
            "cache_hits": state.cache_hits,
            "latency_ms": round(state.guardrails.elapsed_seconds() * 1000, 1),
        },
    }


class OrionOrchestrator:
    """Autonomous multi-agent orchestrator backed by Google ADK session state."""

    def __init__(
        self,
        *,
        llm: LLMProtocol,
        registry: ToolRegistry,
        model: str = "gemini-2.5-flash",
        critic_model: str = "gemini-2.5-flash-lite",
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
            step=step,
            goal=state.goal,
            recent_observations=state.observations,
            prior_error=prior_error,
            llm=self._llm,
            registry=self._registry,
            guardrails=state.guardrails,
            model=self._model,
        )
        state.tokens_total += exec_tokens
        state.guardrails.check_and_record_tool_call(call_req.name, call_req.args)
        state.emit(
            "tool_call",
            {"step_id": step.id, "tool": call_req.name, "args": call_req.args},
        )
        env = await self._registry.execute(call_req.name, call_req.args, tool_ctx)
        state.tokens_total += env.meta.tokens
        state.cache_hits += int(env.meta.cached)
        state.observations.append(
            {"step_id": step.id, "tool": call_req.name, "ok": env.ok, "data": env.data}
        )
        state.emit(
            "observation",
            {
                "step_id": step.id,
                "tool": call_req.name,
                "ok": env.ok,
                "data": env.data,
                "error": env.error.model_dump() if env.error else None,
                "meta": env.meta.model_dump(),
            },
        )
        verdict, crit_tok = await evaluate_step(
            step=step,
            envelope=env,
            llm=self._llm,
            guardrails=state.guardrails,
            critic_model=self._critic_model,
        )
        state.tokens_total += crit_tok
        if verdict.passed:
            _collect_facts(env.data, state)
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
                passed, reason = await self._execute_attempt(
                    step, prior_error, state, tool_ctx
                )
                if passed:
                    step.status = "done"
                    return True
                prior_error, action = reason, "retry_with_reformulation"
            except GuardrailViolation as exc:
                if exc.code == "DUPLICATE_TOOL_CALL" and attempt < max_retries:
                    prior_error, reason, action = (
                        exc.message,
                        exc.message,
                        "switch_strategy",
                    )
                else:
                    state.gaps.append(
                        f"Step {step.id} stopped ({exc.code}): {exc.message}"
                    )
                    step.status = "failed"
                    return False
            if attempt < max_retries:
                state.emit(
                    "repair",
                    {
                        "step_id": step.id,
                        "attempt": attempt + 1,
                        "reason": reason[:240],
                        "action": action,
                    },
                )
        step.status = "failed"
        state.gaps.append(f"Step {step.id} failed after retries: {prior_error}")
        return False

    async def _apply_replan(
        self,
        failed_step: PlanStep,
        done_ids: set[int],
        failed_ids: set[int],
        state: RunState,
    ) -> None:
        """Trigger at most one re-plan when a step fails after retries."""
        done_steps = [s for s in state.steps if s.id in done_ids]
        new_steps, tok = await replan_remaining(
            goal=state.goal,
            completed_steps=done_steps,
            failed_step=failed_step,
            failure_reason=state.gaps[-1] if state.gaps else "Step failed",
            available_tools=self._registry.names(),
            llm=self._llm,
            guardrails=state.guardrails,
            model=self._model,
        )
        state.tokens_total += tok
        offset = max(done_ids | failed_ids, default=0)
        remapped = [
            ns.model_copy(update={"id": idx, "depends_on": []})
            for idx, ns in enumerate(new_steps, start=offset + 1)
            if idx <= 12
        ]
        state.steps = done_steps + remapped
        state.emit(
            "repair",
            {
                "step_id": failed_step.id,
                "attempt": 1,
                "reason": f"Re-planned after step {failed_step.id} failure.",
                "action": "replan",
            },
        )
        state.emit("plan", {"steps": [s.model_dump() for s in state.steps]})

    async def _execute_plan(self, state: RunState, tool_ctx: ToolContext) -> None:
        """Run plan steps in dependency waves, allowing at most 1 re-plan."""
        done_ids: set[int] = set()
        failed_ids: set[int] = set()
        while True:
            pending = [
                s
                for s in state.steps
                if s.id not in done_ids and s.id not in failed_ids
            ]
            if not pending:
                break
            ready = [
                s for s in pending if all(d in done_ids for d in s.depends_on)
            ] or [pending[0]]
            results = await asyncio.gather(
                *(self._run_single_step(s, state, tool_ctx) for s in ready)
            )
            failed_step = next(
                (s for s, ok in zip(ready, results, strict=True) if not ok), None
            )
            for s, ok in zip(ready, results, strict=True):
                (done_ids if ok else failed_ids).add(s.id)
            if (
                failed_step
                and state.guardrails.replans < state.guardrails.limits.max_replans
            ):
                try:
                    await self._apply_replan(failed_step, done_ids, failed_ids, state)
                except (GuardrailViolation, ValueError) as exc:
                    state.gaps.append(f"Re-plan skipped: {exc}")

    async def run(self, state: RunState, tool_ctx: ToolContext) -> RunState:
        """Execute the full ORION autonomous workflow and populate RunState."""
        state.status = "running"
        await self._sessions.create_session(
            app_name="orion",
            user_id="anonymous",
            session_id=state.run_id,
            state={"goal": state.goal, "adk_agents": list(self._adk_agents.keys())},
        )
        try:
            state.emit("thought", {"message": "Planning research and action steps."})
            steps, plan_tok = await create_plan(
                goal=state.goal,
                available_tools=self._registry.names(),
                llm=self._llm,
                guardrails=state.guardrails,
                model=self._model,
            )
            state.tokens_total += plan_tok
            state.steps = steps
            state.emit("plan", {"steps": [s.model_dump() for s in state.steps]})
            await self._execute_plan(state, tool_ctx)
            await synthesize_and_act(
                state=state,
                llm=self._llm,
                registry=self._registry,
                tool_ctx=tool_ctx,
                model=self._model,
            )
            state.status = "completed"
            state.emit("final", _build_final_payload(state))
        except Exception as exc:  # noqa: BLE001
            logger.exception("ORION run %s failed", state.run_id)
            state.status = "failed"
            state.emit("error", {"code": "RUN_FAILED", "message": str(exc)[:300]})
        finally:
            state.close_stream()
        return state
