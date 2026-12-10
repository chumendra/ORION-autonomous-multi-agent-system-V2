"""Integration tests for FastAPI SSE stream, error JSON, validation, and rate limit."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import httpx
import respx
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.services.llm import LLMResponse, ToolCallRequest
from app.tools.web_search import SEARCH_FALLBACK_URL
from tests.conftest import FakeLLM


def _make_test_app(
    artifacts_dir: Path, fake_llm: FakeLLM, dns: Callable[[str], list[str]]
) -> object:
    """Create an isolated FastAPI app configured for offline SSE testing."""
    settings = Settings(
        gemini_api_key="orion-offline-test-token",
        allowed_origins=("http://localhost:3000",),
        rate_limit="5/minute",
        google_cloud_project="orion-test",
        orion_model="gemini-2.5-flash",
        orion_critic_model="gemini-2.5-flash-lite",
        artifacts_dir=artifacts_dir,
    )
    app = create_app(settings=settings)
    app.state.llm_override = fake_llm
    app.state.url_resolver_override = dns
    return app


@respx.mock
def test_api_sse_stream_and_artifact_download(
    tmp_artifacts_dir: Path, public_dns_resolver: Callable[[str], list[str]]
) -> None:
    """POST /api/runs streams ordered SSE events ending in final and serves artifact."""
    respx.get(SEARCH_FALLBACK_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "query": {
                    "search": [{"title": "Firebase", "snippet": "Free Spark tier"}]
                }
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
                            "objective": "Search Firebase pricing",
                            "tool_hint": "web_search",
                            "success_check": "Results returned",
                            "depends_on": [],
                        }
                    ]
                }
            ),
            LLMResponse(parsed_json={"passed": True, "reason": "Found results"}),
            LLMResponse(
                parsed_json={
                    "title": "SSE Test Brief",
                    "sections": [
                        {
                            "heading": "Summary",
                            "body": "Firebase Spark is free.",
                            "citations": ["https://en.wikipedia.org/wiki/Firebase"],
                        }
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
                    ToolCallRequest(
                        name="web_search", args={"query": "Firebase pricing"}
                    )
                ]
            )
        ],
    )

    app = _make_test_app(tmp_artifacts_dir, fake_llm, public_dns_resolver)
    with TestClient(app) as client:  # type: ignore[arg-type]
        res = client.post(
            "/api/runs",
            json={"goal": "Evaluate Firebase vs Supabase for a student hackathon app"},
        )
        assert res.status_code == 202
        payload = res.json()
        events_url = payload["events_url"]

        sse_resp = client.get(events_url)
        assert sse_resp.status_code == 200
        event_names = [
            line.split(": ", 1)[1]
            for line in sse_resp.text.splitlines()
            if line.startswith("event: ")
        ]
        assert event_names[0] == "thought"
        assert "plan" in event_names
        assert event_names[-1] == "final"

        data_lines = [
            json.loads(line.split(": ", 1)[1])
            for line in sse_resp.text.splitlines()
            if line.startswith("data: ")
        ]
        final_evt = data_lines[-1]
        dl_url = final_evt["data"]["artifacts"][0]["download_url"]
        dl_resp = client.get(dl_url)
        assert dl_resp.status_code == 200
        assert "SSE Test Brief" in dl_resp.text


def test_api_validation_and_404_error_shape(
    tmp_artifacts_dir: Path, public_dns_resolver: Callable[[str], list[str]]
) -> None:
    """Invalid goal returns 422 and missing run returns 404 with uniform error JSON."""
    app = _make_test_app(tmp_artifacts_dir, FakeLLM(), public_dns_resolver)
    with TestClient(app) as client:  # type: ignore[arg-type]
        bad = client.post("/api/runs", json={"goal": "short\x00"})
        assert bad.status_code == 422
        assert set(bad.json()["error"].keys()) == {"code", "message", "hint"}

        missing = client.get("/api/runs/run_doesnotexist/events")
        assert missing.status_code == 404
        assert missing.json()["error"]["code"] == "NOT_FOUND"
        assert set(missing.json()["error"].keys()) == {"code", "message", "hint"}


def test_api_rate_limit_enforced(
    tmp_artifacts_dir: Path, public_dns_resolver: Callable[[str], list[str]]
) -> None:
    """Exceeding 5 runs/minute per IP returns 429 with uniform error JSON."""
    app = _make_test_app(tmp_artifacts_dir, FakeLLM(), public_dns_resolver)
    with TestClient(app) as client:  # type: ignore[arg-type]
        for idx in range(6):
            resp = client.post(
                "/api/runs",
                json={"goal": f"Evaluate Firebase vs Supabase iteration {idx}"},
            )
            if idx < 5:
                assert resp.status_code in (202, 429)
            else:
                assert resp.status_code == 429
                assert resp.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
