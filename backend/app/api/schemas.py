"""Request, response, and error schemas with OpenAPI examples."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    """Consistent error body returned across all API error responses."""

    code: str = Field(..., examples=["VALIDATION_ERROR"])
    message: str = Field(..., examples=["Goal must be at least 10 characters."])
    hint: str = Field(..., examples=["Provide a clear 10-500 character goal."])


class ErrorResponse(BaseModel):
    """Top-level error envelope."""

    error: ErrorDetail


class CreateRunRequest(BaseModel):
    """Request payload to start an autonomous ORION run."""

    goal: str = Field(
        ...,
        description="Natural-language research and action goal (10-500 chars).",
        examples=[
            "Evaluate Firebase vs Supabase for a student hackathon app: "
            "compare pricing, free-tier limits and DX, then give a 5-step plan."
        ],
    )
    chaos_mode: bool = Field(
        default=False,
        description="Inject one transient tool failure to show self-correction.",
        examples=[False],
    )


class CreateRunResponse(BaseModel):
    """Response payload containing run identifier and SSE stream endpoint."""

    run_id: str = Field(..., examples=["run_a1b2c3d4e5f6"])
    status: str = Field(..., examples=["queued"])
    events_url: str = Field(..., examples=["/api/runs/run_a1b2c3d4e5f6/events"])
