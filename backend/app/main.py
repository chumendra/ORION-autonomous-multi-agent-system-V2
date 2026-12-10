"""FastAPI application entrypoint, CORS, security headers, and health route."""

from __future__ import annotations

import os
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.config import Settings, load_settings


class HealthResponse(BaseModel):
    """Health check response schema."""

    status: str = Field(..., examples=["ok"])
    service: str = Field(..., examples=["orion-api"])
    model: str = Field(..., examples=["gemini-2.5-flash"])


def _add_security_headers(request: Request, response: Response) -> Response:
    """Attach baseline security headers to every HTTP response."""
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path in ("/docs", "/redoc"):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'; "
            "img-src 'self' https://fastapi.tiangolo.com data:; "
            "frame-ancestors 'none'"
        )
    else:
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; base-uri 'self'"
        )
    return response


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construct and configure the FastAPI application."""
    cfg = settings or load_settings()

    app = FastAPI(
        title="ORION Autonomous Research & Action Operator API",
        description=(
            "Multi-agent research and action operator powered by Google ADK "
            "and Gemini 2.5 Flash."
        ),
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )
    app.state.settings = cfg

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(cfg.allowed_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
    )

    @app.middleware("http")
    async def security_headers_middleware(
        request: Request, call_next: Any
    ) -> Response:
        response = await call_next(request)
        return _add_security_headers(request, response)

    @app.get(
        "/health",
        response_model=HealthResponse,
        summary="Health check",
        description="Verify that the ORION API service is running and configured.",
    )
    async def health() -> HealthResponse:
        return HealthResponse(
            status="ok",
            service="orion-api",
            model=cfg.orion_model,
        )

    return app


if os.getenv("ORION_SKIP_MODULE_APP") != "1":
    app = create_app()
