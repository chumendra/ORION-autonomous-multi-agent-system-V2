"""Unit tests for write_report, compare_table, and create_action_plan."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.services.llm import LLMResponse
from app.tools import ToolContext, build_default_registry
from app.tools.compare_table import build_compare_table
from app.tools.report import ReportSection, render_cited_markdown
from tests.conftest import FakeLLM


def test_report_escapes_html_and_flags_unverified() -> None:
    """write_report escapes HTML tags and marks uncited sections [unverified]."""
    out = render_cited_markdown(
        "<script>alert(1)</script> Brief",
        [
            ReportSection(
                heading="Pricing",
                body="<b>Free tier</b> includes 500 MB storage.",
                citations=["https://supabase.com/pricing"],
            ),
            ReportSection(
                heading="Rumored Feature",
                body="Unlimited compute with zero limits.",
                citations=[],
            ),
        ],
    )
    md = out["markdown"]
    assert "<script>" not in md
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in md
    assert "&lt;b&gt;Free tier&lt;/b&gt;" in md
    assert "Sources: [1] https://supabase.com/pricing" in md
    assert "[unverified]" in md
    assert out["unverified_count"] == 1
    assert out["citation_coverage"] == 0.5


def test_compare_table_marks_missing_unknown() -> None:
    """compare_table is pure and fills missing cells with 'unknown'."""
    table = build_compare_table(
        items=["Firebase", "Supabase"],
        criteria=["Free tier storage", "SQL support"],
        facts=[
            {
                "claim": "Firebase free tier storage",
                "value": "1 GiB Firestore",
                "source_url": "https://firebase.google.com",
            }
        ],
    )
    assert table["columns"] == ["Criterion", "Firebase", "Supabase"]
    assert table["rows"][0]["Firebase"] == "1 GiB Firestore"
    assert table["rows"][0]["Supabase"] == "unknown"


@pytest.mark.asyncio
async def test_action_plan_deterministic_fallback(tmp_artifacts_dir: Path) -> None:
    """create_action_plan produces 3-7 numbered steps deterministically."""
    registry = build_default_registry()
    ctx = ToolContext(run_id="run1", artifacts_dir=tmp_artifacts_dir)
    res = await registry.execute(
        "create_action_plan",
        {"findings": {"winner": "Supabase"}, "goal": "Evaluate Firebase vs Supabase"},
        ctx,
    )
    assert res.ok is True
    steps = res.data["steps"]
    assert 3 <= len(steps) <= 7
    assert [s["order"] for s in steps] == list(range(1, len(steps) + 1))


@pytest.mark.asyncio
async def test_action_plan_with_llm_draft(tmp_artifacts_dir: Path) -> None:
    """create_action_plan normalizes LLM-drafted steps deterministically."""
    fake_llm = FakeLLM(
        json_responses=[
            LLMResponse(
                parsed_json={
                    "steps": [
                        {
                            "order": 9,
                            "action": "Set up Supabase",
                            "owner": "Dev",
                            "due_hint": "Day 1",
                        },
                        {
                            "order": 9,
                            "action": "Configure Auth",
                            "owner": "Dev",
                            "due_hint": "Day 1",
                        },
                        {
                            "order": 9,
                            "action": "Deploy App",
                            "owner": "Team",
                            "due_hint": "Day 2",
                        },
                    ]
                },
                total_tokens=30,
            )
        ]
    )
    registry = build_default_registry()
    ctx = ToolContext(run_id="run1", artifacts_dir=tmp_artifacts_dir, llm=fake_llm)
    res = await registry.execute(
        "create_action_plan",
        {"findings": {"winner": "Supabase"}, "goal": "Evaluate Firebase vs Supabase"},
        ctx,
    )
    assert res.ok is True
    assert [s["order"] for s in res.data["steps"]] == [1, 2, 3]
