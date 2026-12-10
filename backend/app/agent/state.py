"""Agent state, schemas, prompt loader, and SSE event tracking."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.security.guardrails import RunGuardrails

PROMPTS_DIR = Path(__file__).parent / "prompts"


class PlanStep(BaseModel):
    """Single dependency-ordered step produced by the Planner."""

    id: int = Field(..., ge=1, le=12)
    objective: str = Field(..., min_length=4, max_length=240)
    tool_hint: str = Field(..., min_length=2, max_length=40)
    success_check: str = Field(..., min_length=4, max_length=240)
    depends_on: list[int] = Field(default_factory=list)
    status: Literal["pending", "running", "retrying", "done", "failed"] = "pending"


class PlanOutput(BaseModel):
    """Planner JSON output schema."""

    steps: list[PlanStep] = Field(..., min_length=1, max_length=6)


class CriticVerdict(BaseModel):
    """Critic binary evaluation schema."""

    passed: bool
    reason: str = Field(..., min_length=2, max_length=300)
    retry_hint: str = Field(default="", max_length=300)


class ReportDraftSection(BaseModel):
    """Section drafted by Synthesizer before report tool formatting."""

    heading: str = Field(..., min_length=1, max_length=120)
    body: str = Field(..., min_length=1, max_length=4000)
    citations: list[str] = Field(default_factory=list)


class SynthesizerOutput(BaseModel):
    """Synthesizer JSON output schema."""

    title: str = Field(..., min_length=3, max_length=160)
    sections: list[ReportDraftSection] = Field(..., min_length=1, max_length=10)


class RunEvent(BaseModel):
    """Structured SSE event emitted during an ORION run."""

    type: Literal[
        "plan", "thought", "tool_call", "observation", "repair", "final", "error"
    ]
    run_id: str
    timestamp: str
    data: dict[str, Any]


class RunState:
    """Mutable state container for a single autonomous ORION run."""

    def __init__(
        self,
        run_id: str,
        goal: str,
        chaos_mode: bool = False,
        guardrails: RunGuardrails | None = None,
        with_queue: bool = False,
    ) -> None:
        self.run_id = run_id
        self.goal = goal
        self.chaos_mode = chaos_mode
        self.status: Literal["queued", "running", "completed", "failed"] = "queued"
        self.steps: list[PlanStep] = []
        self.facts: list[dict[str, Any]] = []
        self.observations: list[dict[str, Any]] = []
        self.events: list[RunEvent] = []
        self.artifacts: list[dict[str, Any]] = []
        self.action_plan: list[dict[str, Any]] = []
        self.report_markdown: str = ""
        self.gaps: list[str] = []
        self.guardrails = guardrails or RunGuardrails()
        self.tokens_total: int = 0
        self.cache_hits: int = 0
        self.event_queue: asyncio.Queue[RunEvent | None] | None = (
            asyncio.Queue() if with_queue else None
        )

    def emit(self, event_type: str, data: dict[str, Any]) -> RunEvent:
        """Append a RunEvent and push it to the live SSE queue if attached."""
        evt = RunEvent(
            type=event_type,  # type: ignore[arg-type]
            run_id=self.run_id,
            timestamp=datetime.now(UTC).isoformat(),
            data=data,
        )
        self.events.append(evt)
        if self.event_queue is not None:
            self.event_queue.put_nowait(evt)
        return evt

    def close_stream(self) -> None:
        """Signal end-of-stream to SSE subscribers."""
        if self.event_queue is not None:
            self.event_queue.put_nowait(None)


def load_prompt(name: str, **kwargs: Any) -> str:
    """Load a versioned Markdown prompt template and format placeholders."""
    path = PROMPTS_DIR / f"{name}.md"
    template = path.read_text(encoding="utf-8")
    return template.format(**kwargs)
