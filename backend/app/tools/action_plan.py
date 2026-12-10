"""Action plan generator with deterministic formatting (3-7 steps)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, ValidationError

from app.tools.base import ToolContext, ToolSpec

_ACTION_PLAN_PROMPT = (
    "Role: Action Planner. Given findings and goal, output JSON with 'steps': "
    "3-7 concrete actions, each {order: int, action: str, owner: str, due_hint: str}."
)


class ActionPlanInput(BaseModel):
    """Input schema for create_action_plan tool."""

    findings: dict[str, Any] = Field(default_factory=dict)
    goal: str = Field(..., min_length=10, max_length=500)


class ActionStep(BaseModel):
    """Single actionable next step."""

    order: int = Field(..., ge=1, le=7)
    action: str = Field(..., min_length=5, max_length=240)
    owner: str = Field(default="Team", min_length=2, max_length=60)
    due_hint: str = Field(default="Day 1", min_length=2, max_length=40)


class ActionPlanOutput(BaseModel):
    """Validated action plan containing 3 to 7 steps."""

    steps: list[ActionStep] = Field(..., min_length=3, max_length=7)


def _normalize_steps(raw_steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deterministically re-number and format 3-7 action steps."""
    formatted: list[dict[str, Any]] = []
    for idx, raw in enumerate(raw_steps[:7], start=1):
        try:
            step = ActionStep.model_validate({**raw, "order": idx})
            formatted.append(step.model_dump())
        except ValidationError:
            continue
    if len(formatted) < 3:
        raise ValueError("Action plan must contain at least 3 valid steps.")
    return formatted


def _deterministic_fallback_steps(goal: str) -> list[dict[str, Any]]:
    """Build deterministic 5-step plan when no LLM draft is available."""
    short_goal = goal[:100]
    return [
        {
            "order": 1,
            "action": f"Confirm core requirements and constraints for: {short_goal}",
            "owner": "Lead",
            "due_hint": "Day 1",
        },
        {
            "order": 2,
            "action": "Provision the chosen free-tier environment and verify quotas.",
            "owner": "Engineer",
            "due_hint": "Day 1",
        },
        {
            "order": 3,
            "action": "Implement authentication and primary data model prototype.",
            "owner": "Engineer",
            "due_hint": "Day 2",
        },
        {
            "order": 4,
            "action": "Run integration smoke tests and verify billing alerts.",
            "owner": "QA / Lead",
            "due_hint": "Day 3",
        },
        {
            "order": 5,
            "action": "Deploy staging build and review against decision criteria.",
            "owner": "Team",
            "due_hint": "Day 4",
        },
    ]


async def _handle_action_plan(
    params: BaseModel, ctx: ToolContext
) -> tuple[dict[str, Any], bool, int]:
    """Generate and deterministically format a 3-7 step action plan."""
    assert isinstance(params, ActionPlanInput)
    tokens = 0
    if ctx.llm is not None:
        user_prompt = f"Goal: {params.goal}\nFindings: {str(params.findings)[:2500]}"
        resp = await ctx.llm.generate_json(
            system_prompt=_ACTION_PLAN_PROMPT,
            user_prompt=user_prompt,
            schema=ActionPlanOutput,
            temperature=0.1,
        )
        tokens = resp.total_tokens
        if isinstance(resp.parsed_json, dict) and isinstance(
            resp.parsed_json.get("steps"), list
        ):
            steps = _normalize_steps(resp.parsed_json["steps"])
            return {"steps": steps}, False, tokens

    return {"steps": _deterministic_fallback_steps(params.goal)}, False, tokens


CREATE_ACTION_PLAN_SPEC = ToolSpec(
    name="create_action_plan",
    description="Create a deterministically formatted 3-7 step action plan.",
    input_model=ActionPlanInput,
    handler=_handle_action_plan,
    timeout_seconds=12.0,
)
