"""Google ADK agent role definitions and RunState telemetry helpers."""

from __future__ import annotations

from typing import Any

from google.adk.agents import LlmAgent

from app.agent.state import RunState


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


def collect_facts(data: dict[str, Any] | None, state: RunState) -> None:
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


def build_final_payload(state: RunState) -> dict[str, Any]:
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
