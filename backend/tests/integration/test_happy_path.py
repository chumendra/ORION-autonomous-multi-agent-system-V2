"""Integration test: happy path end-to-end goal -> plan -> >=4 tools -> report."""

from __future__ import annotations

from collections.abc import Callable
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
async def test_happy_path_end_to_end(
    tmp_artifacts_dir: Path, public_dns_resolver: Callable[[str], list[str]]
) -> None:
    """Goal executes plan -> >=4 distinct tools -> cited report and artifacts."""
    respx.get(SEARCH_FALLBACK_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "query": {
                    "search": [
                        {"title": "Firebase", "snippet": "Spark plan 50k reads/day"},
                        {"title": "Supabase", "snippet": "Free tier 500MB Postgres"},
                    ]
                }
            },
        )
    )
    respx.get("https://firebase.google.com/pricing").mock(
        return_value=httpx.Response(
            200,
            headers={"content-type": "text/html"},
            text=(
                "<html><title>Firebase Pricing</title>"
                "<body>Spark: $0/mo, 1GiB.</body></html>"
            ),
        )
    )

    fake_llm = FakeLLM(
        json_responses=[
            # 1. Planner
            LLMResponse(
                parsed_json={
                    "steps": [
                        {
                            "id": 1,
                            "objective": "Search Firebase and Supabase pricing",
                            "tool_hint": "web_search",
                            "success_check": "At least 2 results returned",
                            "depends_on": [],
                        },
                        {
                            "id": 2,
                            "objective": "Fetch Firebase pricing page",
                            "tool_hint": "fetch_url",
                            "success_check": "Readable text extracted",
                            "depends_on": [1],
                        },
                        {
                            "id": 3,
                            "objective": "Compute estimated monthly savings",
                            "tool_hint": "calculator",
                            "success_check": "Numeric result returned",
                            "depends_on": [2],
                        },
                    ]
                },
                total_tokens=40,
            ),
            # 2. Critic step 1
            LLMResponse(
                parsed_json={"passed": True, "reason": "2 results found"},
                total_tokens=15,
            ),
            # 3. Critic step 2
            LLMResponse(
                parsed_json={"passed": True, "reason": "Pricing fetched"},
                total_tokens=15,
            ),
            # 4. Critic step 3
            LLMResponse(
                parsed_json={"passed": True, "reason": "Calculated 50"}, total_tokens=15
            ),
            # 5. Synthesizer
            LLMResponse(
                parsed_json={
                    "title": "Firebase vs Supabase Decision Brief",
                    "sections": [
                        {
                            "heading": "Pricing Comparison",
                            "body": (
                                "Firebase Spark has 50k reads; "
                                "Supabase has 500MB."
                            ),
                            "citations": ["https://firebase.google.com/pricing"],
                        }
                    ],
                },
                total_tokens=50,
            ),
            # 6. Action plan tool
            LLMResponse(
                parsed_json={
                    "steps": [
                        {
                            "order": 1,
                            "action": "Pick Supabase",
                            "owner": "Team",
                            "due_hint": "Day 1",
                        },
                        {
                            "order": 2,
                            "action": "Init DB",
                            "owner": "Dev",
                            "due_hint": "Day 1",
                        },
                        {
                            "order": 3,
                            "action": "Deploy MVP",
                            "owner": "Dev",
                            "due_hint": "Day 2",
                        },
                    ]
                },
                total_tokens=30,
            ),
        ],
        tool_responses=[
            LLMResponse(
                tool_calls=[
                    ToolCallRequest(
                        name="web_search",
                        args={
                            "query": "Firebase vs Supabase pricing",
                            "max_results": 2,
                        },
                    )
                ],
                total_tokens=20,
            ),
            LLMResponse(
                tool_calls=[
                    ToolCallRequest(
                        name="fetch_url",
                        args={
                            "url": "https://firebase.google.com/pricing",
                            "max_chars": 1000,
                        },
                    )
                ],
                total_tokens=20,
            ),
            LLMResponse(
                tool_calls=[
                    ToolCallRequest(name="calculator", args={"expression": "25 * 2"})
                ],
                total_tokens=20,
            ),
        ],
    )

    registry = build_default_registry()
    orch = OrionOrchestrator(llm=fake_llm, registry=registry)
    state = RunState(
        run_id="run_happy", goal="Evaluate Firebase vs Supabase for a hackathon"
    )
    ctx = ToolContext(
        run_id="run_happy",
        artifacts_dir=tmp_artifacts_dir,
        llm=fake_llm,
        url_resolver=public_dns_resolver,
    )

    result = await orch.run(state, ctx)
    assert result.status == "completed"
    event_types = [e.type for e in result.events]
    assert event_types[0] == "thought"
    assert "plan" in event_types
    assert event_types[-1] == "final"

    used_tools = {e.data["tool"] for e in result.events if e.type == "tool_call"}
    assert len(used_tools) >= 4
    assert "Firebase vs Supabase Decision Brief" in result.report_markdown
    assert len(result.artifacts) == 2
    assert len(result.action_plan) == 3
