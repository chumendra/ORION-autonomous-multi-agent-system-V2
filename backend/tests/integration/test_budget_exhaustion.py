"""Integration test: budget exhaustion degrades gracefully and flags gaps."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.agent import OrionOrchestrator, RunState
from app.security.guardrails import BudgetLimits, RunGuardrails
from app.services.llm import LLMResponse, ToolCallRequest
from app.tools import ToolContext, build_default_registry
from tests.conftest import FakeLLM


@pytest.mark.asyncio
async def test_budget_exhaustion_flags_gaps(tmp_artifacts_dir: Path) -> None:
    """When tool_calls budget is reached, run degrades gracefully with gaps noted."""
    fake_llm = FakeLLM(
        json_responses=[
            LLMResponse(
                parsed_json={
                    "steps": [
                        {
                            "id": 1,
                            "objective": "Step one math",
                            "tool_hint": "calculator",
                            "success_check": "Result returned",
                            "depends_on": [],
                        },
                        {
                            "id": 2,
                            "objective": "Step two math",
                            "tool_hint": "calculator",
                            "success_check": "Result returned",
                            "depends_on": [1],
                        },
                    ]
                },
                total_tokens=20,
            ),
            LLMResponse(parsed_json={"passed": True, "reason": "ok"}, total_tokens=10),
            LLMResponse(
                parsed_json={
                    "title": "Partial Brief",
                    "sections": [
                        {"heading": "Summary", "body": "Partial work.", "citations": []}
                    ],
                },
                total_tokens=20,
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
                },
                total_tokens=20,
            ),
        ],
        tool_responses=[
            LLMResponse(
                tool_calls=[
                    ToolCallRequest(name="calculator", args={"expression": "1+1"})
                ]
            ),
            LLMResponse(
                tool_calls=[
                    ToolCallRequest(name="calculator", args={"expression": "2+2"})
                ]
            ),
        ],
    )

    guards = RunGuardrails(limits=BudgetLimits(max_tool_calls=1, max_replans=0))
    orch = OrionOrchestrator(llm=fake_llm, registry=build_default_registry())
    state = RunState(
        run_id="run_budget", goal="Evaluate two calculations", guardrails=guards
    )
    ctx = ToolContext(
        run_id="run_budget", artifacts_dir=tmp_artifacts_dir, llm=fake_llm
    )

    result = await orch.run(state, ctx)
    assert result.status == "completed"
    assert any("TOOL_BUDGET_EXCEEDED" in g for g in result.gaps)
    assert "TOOL_BUDGET_EXCEEDED" in result.report_markdown
