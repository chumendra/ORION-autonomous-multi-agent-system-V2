"""Integration test: self-correction on Chaos failure / failed search."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx

from app.agent import OrionOrchestrator, RunState
from app.services.llm import LLMResponse, ToolCallRequest
from app.tools import ToolContext, build_default_registry
from app.tools.web_search import SEARCH_FALLBACK_URL
from tests.conftest import FakeLLM


@pytest.mark.asyncio
@respx.mock
async def test_self_correction_after_chaos_failure(tmp_artifacts_dir: Path) -> None:
    """First search fails via Chaos mode; agent logs repair and recovers."""
    respx.get(SEARCH_FALLBACK_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "query": {"search": [{"title": "Supabase", "snippet": "500MB free"}]}
            },
        )
    )
    fake_llm = FakeLLM(
        json_responses=[
            LLMResponse(
                parsed_json={
                    "steps": [
                        {
                            "id": 1,
                            "objective": "Search Supabase free tier",
                            "tool_hint": "web_search",
                            "success_check": "At least 1 search result",
                            "depends_on": [],
                        }
                    ]
                },
                total_tokens=20,
            ),
            LLMResponse(
                parsed_json={"passed": True, "reason": "Search succeeded"},
                total_tokens=10,
            ),
            LLMResponse(
                parsed_json={
                    "title": "Supabase Brief",
                    "sections": [
                        {
                            "heading": "Summary",
                            "body": "Supabase free tier includes 500MB.",
                            "citations": ["https://en.wikipedia.org/wiki/Supabase"],
                        }
                    ],
                },
                total_tokens=20,
            ),
            LLMResponse(
                parsed_json={
                    "steps": [
                        {
                            "order": 1,
                            "action": "Create project",
                            "owner": "Dev",
                            "due_hint": "Day 1",
                        },
                        {
                            "order": 2,
                            "action": "Enable Auth",
                            "owner": "Dev",
                            "due_hint": "Day 1",
                        },
                        {
                            "order": 3,
                            "action": "Launch",
                            "owner": "Team",
                            "due_hint": "Day 2",
                        },
                    ]
                },
                total_tokens=20,
            ),
        ],
        tool_responses=[
            LLMResponse(
                tool_calls=[
                    ToolCallRequest(name="web_search", args={"query": "Supabase free"})
                ],
                total_tokens=10,
            ),
            LLMResponse(
                tool_calls=[
                    ToolCallRequest(
                        name="web_search", args={"query": "Supabase pricing limits"}
                    )
                ],
                total_tokens=10,
            ),
        ],
    )

    orch = OrionOrchestrator(llm=fake_llm, registry=build_default_registry())
    state = RunState(
        run_id="run_chaos", goal="Check Supabase free tier limits", chaos_mode=True
    )
    ctx = ToolContext(
        run_id="run_chaos",
        artifacts_dir=tmp_artifacts_dir,
        llm=fake_llm,
        chaos_tool="web_search",
    )

    result = await orch.run(state, ctx)
    assert result.status == "completed"
    assert result.steps[0].status == "done"
    repairs = [e for e in result.events if e.type == "repair"]
    assert len(repairs) == 1
    assert "Chaos mode" in repairs[0].data["reason"]
