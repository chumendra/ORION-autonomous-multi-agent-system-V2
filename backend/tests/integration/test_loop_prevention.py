"""Integration test: duplicate-call detector blocks loops and forces switch."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.agent import OrionOrchestrator, RunState
from app.services.llm import LLMResponse, ToolCallRequest
from app.tools import ToolContext, build_default_registry
from tests.conftest import FakeLLM


@pytest.mark.asyncio
async def test_loop_prevention_blocks_duplicate_call(tmp_artifacts_dir: Path) -> None:
    """Repeating identical (tool, args) is blocked and forces strategy change."""
    fake_llm = FakeLLM(
        json_responses=[
            LLMResponse(
                parsed_json={
                    "steps": [
                        {
                            "id": 1,
                            "objective": "Compute cost twice with feedback",
                            "tool_hint": "calculator",
                            "success_check": "Result >= 10",
                            "depends_on": [],
                        }
                    ]
                },
                total_tokens=20,
            ),
            # Critic rejects first result (wants >= 10)
            LLMResponse(
                parsed_json={
                    "passed": False,
                    "reason": "Too small",
                    "retry_hint": "Multiply by 10",
                }
            ),
            # Critic accepts switched strategy result
            LLMResponse(parsed_json={"passed": True, "reason": "Meets >= 10"}),
            LLMResponse(
                parsed_json={
                    "title": "Loop Prevention Brief",
                    "sections": [
                        {"heading": "Cost", "body": "Computed 20.", "citations": []}
                    ],
                }
            ),
            LLMResponse(
                parsed_json={
                    "steps": [
                        {
                            "order": 1,
                            "action": "One",
                            "owner": "Dev",
                            "due_hint": "Day 1",
                        },
                        {
                            "order": 2,
                            "action": "Two",
                            "owner": "Dev",
                            "due_hint": "Day 2",
                        },
                        {
                            "order": 3,
                            "action": "Three",
                            "owner": "Dev",
                            "due_hint": "Day 3",
                        },
                    ]
                }
            ),
        ],
        tool_responses=[
            LLMResponse(
                tool_calls=[
                    ToolCallRequest(name="calculator", args={"expression": "1+1"})
                ]
            ),
            # Model tries exact same call again -> blocked by guardrails!
            LLMResponse(
                tool_calls=[
                    ToolCallRequest(name="calculator", args={"expression": "1+1"})
                ]
            ),
            # Model switches args after receiving DUPLICATE_TOOL_CALL feedback
            LLMResponse(
                tool_calls=[
                    ToolCallRequest(name="calculator", args={"expression": "10*2"})
                ]
            ),
        ],
    )

    orch = OrionOrchestrator(llm=fake_llm, registry=build_default_registry())
    state = RunState(run_id="run_loop", goal="Calculate project cost safely")
    ctx = ToolContext(run_id="run_loop", artifacts_dir=tmp_artifacts_dir, llm=fake_llm)

    result = await orch.run(state, ctx)
    assert result.status == "completed"
    switch_repairs = [
        e
        for e in result.events
        if e.type == "repair" and e.data.get("action") == "switch_strategy"
    ]
    assert len(switch_repairs) == 1
    assert "Duplicate call" in switch_repairs[0].data["reason"]
