"""Execution budgets, tool allowlist, and duplicate-call detection."""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import Any

ALLOWED_TOOLS: frozenset[str] = frozenset(
    {
        "web_search",
        "fetch_url",
        "extract_facts",
        "calculator",
        "compare_table",
        "create_action_plan",
        "write_report",
        "save_artifact",
    }
)


@dataclass(frozen=True)
class BudgetLimits:
    """Hard execution limits per agent run (PRD Section 2.4)."""

    max_plan_steps: int = 6
    max_tool_calls: int = 14
    max_retries_per_step: int = 2
    max_replans: int = 1
    max_wall_clock_seconds: float = 90.0
    max_gemini_calls: int = 20


class GuardrailViolationError(RuntimeError):
    """Raised when a tool call violates allowlist, budget, or loop rules."""

    def __init__(self, code: str, message: str) -> None:
        """Initialize error with structured code and message."""
        super().__init__(message)
        self.code = code
        self.message = message


def hash_tool_call(tool_name: str, args: dict[str, Any]) -> str:
    """Produce a deterministic hash for a (tool_name, args) invocation."""
    canonical = json.dumps(
        {"tool": tool_name, "args": args},
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


@dataclass
class RunGuardrails:
    """Tracks budgets, call history, and wall-clock limits for a single run."""

    limits: BudgetLimits = field(default_factory=BudgetLimits)
    started_at: float = field(default_factory=time.monotonic)
    tool_calls: int = 0
    gemini_calls: int = 0
    replans: int = 0
    seen_call_counts: dict[str, int] = field(default_factory=dict)

    def elapsed_seconds(self) -> float:
        """Return wall-clock seconds elapsed since run start."""
        return time.monotonic() - self.started_at

    def check_wall_clock(self) -> None:
        """Raise GuardrailViolationError if run exceeded max wall-clock time."""
        if self.elapsed_seconds() > self.limits.max_wall_clock_seconds:
            raise GuardrailViolationError(
                "WALL_CLOCK_EXCEEDED",
                f"Run exceeded {self.limits.max_wall_clock_seconds:.0f}s budget.",
            )

    def record_gemini_call(self) -> None:
        """Increment and enforce the Gemini LLM call budget."""
        self.check_wall_clock()
        if self.gemini_calls >= self.limits.max_gemini_calls:
            raise GuardrailViolationError(
                "GEMINI_BUDGET_EXCEEDED",
                f"Max Gemini calls ({self.limits.max_gemini_calls}) reached.",
            )
        self.gemini_calls += 1

    def check_and_record_tool_call(self, tool_name: str, args: dict[str, Any]) -> None:
        """Enforce allowlist, wall-clock, tool budget, and duplicate detector."""
        self.check_wall_clock()
        if tool_name not in ALLOWED_TOOLS:
            raise GuardrailViolationError(
                "TOOL_NOT_ALLOWED",
                f"Tool '{tool_name}' is not in the allowlist.",
            )
        if self.tool_calls >= self.limits.max_tool_calls:
            raise GuardrailViolationError(
                "TOOL_BUDGET_EXCEEDED",
                f"Max tool calls ({self.limits.max_tool_calls}) reached.",
            )
        call_hash = hash_tool_call(tool_name, args)
        prior = self.seen_call_counts.get(call_hash, 0)
        if prior >= 1:
            raise GuardrailViolationError(
                "DUPLICATE_TOOL_CALL",
                f"Duplicate call to '{tool_name}' blocked; switch strategy.",
            )
        self.seen_call_counts[call_hash] = prior + 1
        self.tool_calls += 1

    def record_replan(self) -> None:
        """Increment and enforce max re-plans per run."""
        if self.replans >= self.limits.max_replans:
            raise GuardrailViolationError(
                "REPLAN_BUDGET_EXCEEDED",
                f"Max re-plans ({self.limits.max_replans}) already used.",
            )
        self.replans += 1
