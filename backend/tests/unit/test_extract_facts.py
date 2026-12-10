"""Unit tests for extract_facts tool (schema repair and source filtering)."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.services.llm import LLMResponse
from app.tools import ToolContext, build_default_registry
from tests.conftest import FakeLLM


@pytest.mark.asyncio
async def test_extract_facts_drops_unsourced_and_repairs_json(
    tmp_artifacts_dir: Path,
) -> None:
    """extract_facts makes one repair call on bad JSON and drops unsourced claims."""
    fake_llm = FakeLLM(
        json_responses=[
            LLMResponse(text="not-json", parsed_json=None, total_tokens=15),
            LLMResponse(
                text="{}",
                parsed_json={
                    "facts": [
                        {
                            "claim": "Firebase Spark free reads",
                            "value": "50,000/day",
                            "source_url": "https://firebase.google.com/pricing",
                            "confidence": 0.95,
                        },
                        {
                            "claim": "Unsourced hallucination",
                            "value": "free forever",
                            "source_url": "",
                            "confidence": 0.5,
                        },
                    ]
                },
                total_tokens=25,
            ),
        ]
    )
    registry = build_default_registry()
    ctx = ToolContext(run_id="run1", artifacts_dir=tmp_artifacts_dir, llm=fake_llm)

    res = await registry.execute(
        "extract_facts",
        {
            "text": "Firebase Spark tier provides 50,000 document reads per day.",
            "schema_hint": "pricing and free tier limits",
        },
        ctx,
    )
    assert res.ok is True
    assert res.meta.tokens == 40
    assert len(fake_llm.json_calls) == 2
    assert "Repair previous JSON error" in fake_llm.json_calls[1]["user_prompt"]
    assert len(res.data["facts"]) == 1
    assert res.data["facts"][0]["source_url"] == "https://firebase.google.com/pricing"
