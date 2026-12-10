"""Integration test: exactly one re-plan when a step exhausts retries."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.agent import OrionOrchestrator, RunState
from app.services.llm import LLMResponse, ToolCallRequest
from app.tools import ToolContext, build_default_registry
from tests.conftest import FakeLLM


@pytest.mark.asyncio
async def test_single_replan_then_complete(tmp_artifacts_dir: Path) -> None:
    """Step 1 fails all retries; orchestrator runs 1 re-plan and finishes."""
    fake_llm = FakeLLM(
        json_responses=[
            # Initial plan
            LLMResponse(
                parsed_json={
                    "steps": [
                        {
                            "id": 1,
                            "objective": "Compute invalid division",
                            "tool_hint": "calculator",
                            "success_check": "Result returned",
                            "depends_on": [],
                        }
                    ]
                },
                total_tokens=20,
            ),
            # Re-plan after step 1 fails retries
            LLMResponse(
                parsed_json={
                    "steps": [
                        {
                            "id": 2,
                            "objective": "Compute valid fallback budget",
                            "tool_hint": "calculator",
                            "success_check": "Result returned",
                            "depends_on": [],
                        }
                    ]
                },
                total_tokens=20,
            ),
            # Critic for replacement step
            LLMResponse(
                parsed_json={"passed": True, "reason": "Valid result"}, total_tokens=10
            ),
            # Synthesizer
            LLMResponse(
                parsed_json={
                    "title": "Recovered Plan Brief",
                    "sections": [
                        {"heading": "Result", "body": "Budget is 100.", "citations": []}
                    ],
                },
                total_tokens=20,
            ),
            LLMResponse(
                parsed_json={
                    "steps": [
                        {
                            "order": 1,
                            "action": "Step one",
                            "owner": "Dev",
                            "due_hint": "Day 1",
                        },
                        {
                            "order": 2,
                            "action": "Step two",
                            "owner": "Dev",
                            "due_hint": "Day 2",
                        },
                        {
                            "order": 3,
                            "action": "Step three",
                            "owner": "Dev",
                            "due_hint": "Day 3",
                        },
                    ]
                },
                total_tokens=20,
            ),
        ],
        tool_responses=[
            LLMResponse(
                tool_calls=[
                    ToolCallRequest(name="calculator", args={"expression": "1/0"})
                ]
            ),
            LLMResponse(
                tool_calls=[
                    ToolCallRequest(name="calculator", args={"expression": "2/0"})
                ]
            ),
            LLMResponse(
                tool_calls=[
                    ToolCallRequest(name="calculator", args={"expression": "3/0"})
                ]
            ),
            LLMResponse(
                tool_calls=[
                    ToolCallRequest(name="calculator", args={"expression": "50*2"})
                ]
            ),
        ],
    )

    orch = OrionOrchestrator(llm=fake_llm, registry=build_default_registry())
    state = RunState(run_id="run_replan", goal="Calculate project budget with fallback")
    ctx = ToolContext(
        run_id="run_replan", artifacts_dir=tmp_artifacts_dir, llm=fake_llm
    )

    result = await orch.run(state, ctx)
    assert result.status == "completed"
    assert result.guardrails.replans == 1
    replan_events = [
        e
        for e in result.events
        if e.type == "repair" and e.data.get("action") == "replan"
    ]
    assert len(replan_events) == 1
    assert any(s.status == "done" for s in result.steps)
