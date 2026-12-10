"""API routes: POST /api/runs, GET /api/runs/{id}/events, GET /api/artifacts/{id}."""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from slowapi.util import get_remote_address

from app.agent import OrionOrchestrator, RunState
from app.api.schemas import CreateRunRequest, CreateRunResponse, ErrorResponse
from app.security.ratelimit import create_rate_limiter
from app.security.sanitize import InputValidationError, sanitize_goal
from app.services.llm import GeminiClient, LLMProtocol
from app.tools import ToolContext, build_default_registry
from app.tools.artifacts import resolve_artifact_path

limiter = create_rate_limiter("5/minute")
_rate_limit_cfg = {"value": "5/minute"}
router = APIRouter(prefix="/api", tags=["ORION Runs"])


def set_dynamic_rate_limit(value: str) -> None:
    """Update the active rate limit string from Settings."""
    _rate_limit_cfg["value"] = value


def _current_rate_limit(*_args: object) -> str:
    """Return configured rate limit string for slowapi."""
    return _rate_limit_cfg["value"]


def _get_llm(request: Request) -> LLMProtocol:
    """Resolve active LLM implementation (supports test FakeLLM injection)."""
    override = getattr(request.app.state, "llm_override", None)
    if override is not None:
        return override
    cfg = request.app.state.settings
    return GeminiClient(
        gemini_api_key=cfg.gemini_api_key, default_model=cfg.orion_model
    )


def _format_sse(event_type: str, payload: dict[str, object]) -> str:
    """Serialize a RunEvent dictionary into SSE wire format."""
    return f"event: {event_type}\ndata: {json.dumps(payload, default=str)}\n\n"


async def _run_background(
    state: RunState,
    orch: OrionOrchestrator,
    ctx: ToolContext,
    concurrency_limiter: object,
    client_ip: str,
) -> None:
    """Execute orchestrator run in background and release concurrency slot."""
    try:
        await orch.run(state, ctx)
    finally:
        await concurrency_limiter.release(client_ip)  # type: ignore[attr-defined]


def _spawn_run(
    request: Request, clean_goal: str, chaos_mode: bool, client_ip: str
) -> RunState:
    """Create RunState, ToolContext, and launch background orchestrator task."""
    run_id = f"run_{uuid.uuid4().hex[:12]}"
    cfg = request.app.state.settings
    state = RunState(
        run_id=run_id, goal=clean_goal, chaos_mode=chaos_mode, with_queue=True
    )
    request.app.state.runs[run_id] = state
    llm = _get_llm(request)
    ctx = ToolContext(
        run_id=run_id,
        artifacts_dir=cfg.artifacts_dir,
        cache=request.app.state.cache,
        llm=llm,
        chaos_tool="web_search" if chaos_mode else None,
        url_resolver=getattr(request.app.state, "url_resolver_override", None),
    )
    orch = OrionOrchestrator(
        llm=llm,
        registry=build_default_registry(),
        model=cfg.orion_model,
        critic_model=cfg.orion_critic_model,
    )
    task = asyncio.create_task(
        _run_background(state, orch, ctx, request.app.state.concurrency, client_ip)
    )
    request.app.state.tasks.add(task)
    task.add_done_callback(request.app.state.tasks.discard)
    return state


@router.post(
    "/runs",
    response_model=CreateRunResponse,
    status_code=202,
    responses={422: {"model": ErrorResponse}, 429: {"model": ErrorResponse}},
    summary="Start an autonomous ORION run",
    description="Validates goal input, checks limits, and starts the ADK loop.",
)
@limiter.limit(_current_rate_limit)
async def create_run(request: Request, body: CreateRunRequest) -> CreateRunResponse:
    """Validate goal, reserve concurrency slot, and start background ADK run."""
    try:
        clean_goal = sanitize_goal(body.goal)
    except InputValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    client_ip = get_remote_address(request)
    if not await request.app.state.concurrency.acquire(client_ip):
        raise HTTPException(
            status_code=429,
            detail="One run is already active for your IP. Wait for it to finish.",
        )
    state = _spawn_run(request, clean_goal, body.chaos_mode, client_ip)
    return CreateRunResponse(
        run_id=state.run_id,
        status=state.status,
        events_url=f"/api/runs/{state.run_id}/events",
    )


@router.get(
    "/runs/{run_id}/events",
    responses={404: {"model": ErrorResponse}},
    summary="Stream live SSE events for a run",
    description="Streams plan, thought, tool_call, observation, repair, and final.",
)
async def stream_run_events(request: Request, run_id: str) -> StreamingResponse:
    """Replay prior events and stream live SSE updates until run completion."""
    state: RunState | None = request.app.state.runs.get(run_id)
    if state is None:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found.")

    async def event_generator() -> AsyncIterator[str]:
        """Yield historical and live SSE events until terminal state."""
        sent = 0
        while sent < len(state.events):
            yield _format_sse(state.events[sent].type, state.events[sent].model_dump())
            sent += 1
        if state.status in ("completed", "failed"):
            return
        assert state.event_queue is not None
        while not await request.is_disconnected():
            nxt = await state.event_queue.get()
            if nxt is None:
                break
            yield _format_sse(nxt.type, nxt.model_dump())

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get(
    "/artifacts/{artifact_id}",
    responses={404: {"model": ErrorResponse}},
    summary="Download a generated artifact",
    description="Serves Markdown or JSON artifacts from ./artifacts/<run_id>/.",
)
async def download_artifact(request: Request, artifact_id: str) -> FileResponse:
    """Safely serve a generated Markdown or JSON artifact file."""
    cfg = request.app.state.settings
    try:
        path = resolve_artifact_path(cfg.artifacts_dir, artifact_id)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    media = "text/markdown" if path.suffix == ".md" else "application/json"
    return FileResponse(path=path, media_type=media, filename=path.name)
