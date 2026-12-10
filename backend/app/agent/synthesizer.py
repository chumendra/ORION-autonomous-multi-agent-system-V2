"""Synthesizer agent: writes cited report, builds action plan, saves artifacts."""

from __future__ import annotations

import json
from typing import Any

from pydantic import ValidationError

from app.agent.state import ReportDraftSection, RunState, SynthesizerOutput, load_prompt
from app.services.llm import LLMProtocol
from app.tools.base import ToolContext, ToolRegistry


def _fallback_draft(state: RunState) -> SynthesizerOutput:
    """Deterministic fallback report draft if JSON synthesis fails."""
    cites = [str(f.get("source_url")) for f in state.facts if f.get("source_url")][:5]
    lines = [f"- {f.get('claim', '')}: {f.get('value', '')}" for f in state.facts[:8]]
    body = "\n".join(lines) or "Limited verified evidence was collected."
    sections = [
        ReportDraftSection(heading="Findings Summary", body=body, citations=cites)
    ]
    if state.gaps:
        sections.append(
            ReportDraftSection(
                heading="Identified Gaps", body="; ".join(state.gaps), citations=[]
            )
        )
    return SynthesizerOutput(title=f"ORION Brief: {state.goal[:80]}", sections=sections)


async def _draft_report(
    state: RunState, llm: LLMProtocol, model: str
) -> tuple[SynthesizerOutput, int]:
    """Generate structured cited sections from verified facts in RunState."""
    facts_payload = json.dumps({"facts": state.facts, "gaps": state.gaps}, default=str)[
        :3500
    ]
    sys_prompt = load_prompt("synthesizer", goal=state.goal, facts=facts_payload)
    tokens, last_err = 0, ""
    for attempt in range(2):
        state.guardrails.record_gemini_call()
        usr = (
            "Write the cited report JSON now."
            if attempt == 0
            else f"Repair JSON: {last_err}"
        )
        resp = await llm.generate_json(
            system_prompt=sys_prompt,
            user_prompt=usr,
            schema=SynthesizerOutput,
            model=model,
            temperature=0.1,
        )
        tokens += resp.total_tokens
        try:
            return SynthesizerOutput.model_validate(resp.parsed_json or {}), tokens
        except ValidationError as exc:
            last_err = str(exc.errors()[0]["msg"])
    return _fallback_draft(state), tokens


async def _run_act_tool(
    name: str,
    args: dict[str, Any],
    registry: ToolRegistry,
    tool_ctx: ToolContext,
    state: RunState,
) -> dict[str, Any]:
    """Execute a final Act-phase tool and record telemetry events."""
    state.emit("tool_call", {"step_id": 0, "tool": name, "args": args})
    env = await registry.execute(name, args, tool_ctx)
    state.tokens_total += env.meta.tokens
    state.emit(
        "observation",
        {
            "step_id": 0,
            "tool": name,
            "ok": env.ok,
            "data": env.data,
            "error": env.error.model_dump() if env.error else None,
            "meta": env.meta.model_dump(),
        },
    )
    return env.data or {}


async def _save_deliverables(
    state: RunState, registry: ToolRegistry, tool_ctx: ToolContext
) -> None:
    """Persist downloadable Markdown report and JSON bundle artifacts."""
    md_art = await _run_act_tool(
        "save_artifact",
        {"name": "orion-report", "content": state.report_markdown, "kind": "md"},
        registry,
        tool_ctx,
        state,
    )
    bundle = json.dumps(
        {
            "run_id": state.run_id,
            "goal": state.goal,
            "report_markdown": state.report_markdown,
            "action_plan": state.action_plan,
            "facts": state.facts,
            "gaps": state.gaps,
        },
        indent=2,
    )
    json_art = await _run_act_tool(
        "save_artifact",
        {"name": "orion-bundle", "content": bundle, "kind": "json"},
        registry,
        tool_ctx,
        state,
    )
    for art in (md_art, json_art):
        if art:
            state.artifacts.append(art)


async def _prepare_draft(
    state: RunState, llm: LLMProtocol, model: str
) -> SynthesizerOutput:
    """Draft report sections via LLM or degrade gracefully to fallback."""
    try:
        draft, tokens = await _draft_report(state, llm, model)
        state.tokens_total += tokens
    except Exception as exc:  # noqa: BLE001
        state.gaps.append(f"Synthesis degraded: {exc}")
        draft = _fallback_draft(state)

    if state.gaps and not any("gap" in s.heading.lower() for s in draft.sections):
        draft.sections.append(
            ReportDraftSection(
                heading="Research Gaps & Budget Limits",
                body=" | ".join(state.gaps),
                citations=[],
            )
        )
    return draft


async def synthesize_and_act(
    *,
    state: RunState,
    llm: LLMProtocol,
    registry: ToolRegistry,
    tool_ctx: ToolContext,
    model: str,
) -> None:
    """Synthesize report from RunState facts and save downloadable artifacts."""
    state.emit("thought", {"message": "Synthesizing verified facts into cited report."})
    draft = await _prepare_draft(state, llm, model)
    rep_data = await _run_act_tool(
        "write_report",
        {"title": draft.title, "sections": [s.model_dump() for s in draft.sections]},
        registry,
        tool_ctx,
        state,
    )
    state.report_markdown = str(rep_data.get("markdown", ""))
    plan_data = await _run_act_tool(
        "create_action_plan",
        {
            "findings": {"facts": state.facts[:8], "gaps": state.gaps},
            "goal": state.goal,
        },
        registry,
        tool_ctx,
        state,
    )
    state.action_plan = list(plan_data.get("steps", []))
    await _save_deliverables(state, registry, tool_ctx)
