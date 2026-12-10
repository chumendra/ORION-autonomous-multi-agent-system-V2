"""FastAPI application entrypoint, CORS, security headers, and error handlers."""

from __future__ import annotations

import logging
import os
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from slowapi.errors import RateLimitExceeded

from app.api.routes import limiter, router
from app.api.schemas import ErrorDetail, ErrorResponse
from app.config import Settings, load_settings
from app.security.ratelimit import ConcurrencyLimiter
from app.services.cache import TTLCache

logger = logging.getLogger(__name__)


class HealthResponse(BaseModel):
    """Health check response schema."""

    status: str = Field(..., examples=["ok"])
    service: str = Field(..., examples=["orion-api"])
    model: str = Field(..., examples=["gemini-2.5-flash"])


def _error_json(status: int, code: str, message: str, hint: str) -> JSONResponse:
    """Build a standardized JSON error response without internal stack traces."""
    payload = ErrorResponse(error=ErrorDetail(code=code, message=message, hint=hint))
    return JSONResponse(status_code=status, content=payload.model_dump())


def _add_security_headers(request: Request, response: Response) -> Response:
    """Attach baseline security headers to every HTTP response."""
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path in ("/docs", "/redoc"):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'; "
            "img-src 'self' https://fastapi.tiangolo.com data:; frame-ancestors 'none'"
        )
    else:
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; base-uri 'self'"
        )
    return response


def _register_exception_handlers(app: FastAPI) -> None:
    """Register uniform JSON error handlers for 422, 429, 404, 504, and 500."""

    @app.exception_handler(RequestValidationError)
    async def validation_handler(
        _req: Request, exc: RequestValidationError
    ) -> JSONResponse:
        msg = (
            exc.errors()[0].get("msg", "Invalid request payload.")
            if exc.errors()
            else "Invalid input."
        )
        return _error_json(
            422, "VALIDATION_ERROR", str(msg), "Check input length and types."
        )

    @app.exception_handler(RateLimitExceeded)
    async def rate_limit_handler(_req: Request, exc: RateLimitExceeded) -> JSONResponse:
        return _error_json(
            429,
            "RATE_LIMIT_EXCEEDED",
            f"Rate limit exceeded: {exc.detail}",
            "Wait 60 seconds and retry.",
        )

    @app.exception_handler(HTTPException)
    async def http_handler(_req: Request, exc: HTTPException) -> JSONResponse:
        codes = {
            404: "NOT_FOUND",
            422: "VALIDATION_ERROR",
            429: "RATE_LIMIT_EXCEEDED",
            504: "TIMEOUT",
        }
        hints = {
            404: "Verify the run or artifact ID.",
            422: "Provide a 10-500 char goal.",
            429: "Wait before starting another run.",
            504: "Retry with a simpler goal.",
        }
        code = codes.get(exc.status_code, "HTTP_ERROR")
        hint = hints.get(exc.status_code, "Review your request parameters.")
        return _error_json(exc.status_code, code, str(exc.detail), hint)

    @app.exception_handler(Exception)
    async def internal_handler(_req: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error: %s", type(exc).__name__)
        return _error_json(
            500,
            "INTERNAL_ERROR",
            "An internal server error occurred.",
            "Retry shortly.",
        )


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construct and configure the FastAPI application."""
    cfg = settings or load_settings()
    app = FastAPI(
        title="ORION Autonomous Research & Action Operator API",
        description="Multi-agent research operator on Google ADK and Gemini 2.5 Flash.",
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )
    app.state.settings = cfg
    app.state.limiter = limiter
    app.state.concurrency = ConcurrencyLimiter(cfg.max_concurrent_per_ip)
    app.state.cache = TTLCache(ttl_seconds=900.0, max_size=256)
    app.state.runs = {}
    app.state.tasks = set()

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(cfg.allowed_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
    )

    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next: Any) -> Response:
        return _add_security_headers(request, await call_next(request))

    _register_exception_handlers(app)
    app.include_router(router)

    @app.get("/health", response_model=HealthResponse, summary="Health check")
    async def health() -> HealthResponse:
        return HealthResponse(status="ok", service="orion-api", model=cfg.orion_model)

    return app


if os.getenv("ORION_SKIP_MODULE_APP") != "1":
    app = create_app()
