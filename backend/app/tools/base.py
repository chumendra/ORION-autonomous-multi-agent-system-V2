"""Common tool envelope, registry, timeout wrapper, and Chaos mode support."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from app.security.url_guard import ResolverFn
from app.services.cache import TTLCache
from app.services.llm import LLMProtocol

logger = logging.getLogger(__name__)


class ToolError(BaseModel):
    """Normalized error payload inside a tool envelope."""

    code: str
    message: str


class ToolMeta(BaseModel):
    """Execution telemetry metadata for a tool invocation."""

    latency_ms: float
    cached: bool = False
    tokens: int = 0


class ToolEnvelope(BaseModel):
    """Standardized response envelope returned by every ORION tool."""

    ok: bool
    data: dict[str, Any] | None = None
    error: ToolError | None = None
    meta: ToolMeta


@dataclass
class ToolContext:
    """Per-run execution context injected into tools."""

    run_id: str
    artifacts_dir: Path
    cache: TTLCache = field(default_factory=TTLCache)
    llm: LLMProtocol | None = None
    chaos_tool: str | None = None
    chaos_triggered: bool = False
    url_resolver: ResolverFn | None = None


ToolHandler = Callable[
    [BaseModel, ToolContext], Awaitable[tuple[dict[str, Any], bool, int]]
]


@dataclass(frozen=True)
class ToolSpec:
    """Registration metadata and handler for one ORION tool."""

    name: str
    description: str
    input_model: type[BaseModel]
    handler: ToolHandler
    timeout_seconds: float = 10.0


def _clean_json_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Produce a Gemini-compatible JSON schema without unsupported keys."""
    raw = model.model_json_schema()
    props = raw.get("properties", {})
    cleaned_props: dict[str, Any] = {}
    for key, val in props.items():
        allowed = {"type", "description", "enum", "items"}
        cleaned_props[key] = {k: v for k, v in val.items() if k in allowed}
        if "type" not in cleaned_props[key]:
            cleaned_props[key]["type"] = "string"
    return {
        "type": "object",
        "properties": cleaned_props,
        "required": raw.get("required", []),
    }


class ToolRegistry:
    """Registry that validates inputs, enforces timeouts, and wraps envelopes."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        """Register a tool specification by name."""
        self._tools[spec.name] = spec

    def get(self, name: str) -> ToolSpec | None:
        """Return a registered ToolSpec or None."""
        return self._tools.get(name)

    def names(self) -> list[str]:
        """Return sorted list of registered tool names."""
        return sorted(self._tools.keys())

    def declarations(self) -> list[dict[str, Any]]:
        """Export tool declarations for Gemini function calling."""
        return [
            {
                "name": spec.name,
                "description": spec.description,
                "parameters": _clean_json_schema(spec.input_model),
            }
            for spec in self._tools.values()
        ]

    async def _invoke_spec(
        self, spec: ToolSpec, validated: BaseModel, ctx: ToolContext, start: float
    ) -> ToolEnvelope:
        """Execute validated tool spec under timeout guard."""
        try:
            data, cached, tokens = await asyncio.wait_for(
                spec.handler(validated, ctx), timeout=spec.timeout_seconds
            )
            elapsed = round((time.monotonic() - start) * 1000, 2)
            return ToolEnvelope(
                ok=True,
                data=data,
                error=None,
                meta=ToolMeta(latency_ms=elapsed, cached=cached, tokens=tokens),
            )
        except TimeoutError:
            msg = f"Tool '{spec.name}' timed out after {spec.timeout_seconds}s."
            return _error_env("TOOL_TIMEOUT", msg, start)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Tool '%s' failed: %s", spec.name, exc)
            return _error_env("TOOL_ERROR", str(exc), start)

    async def execute(
        self, name: str, raw_args: dict[str, Any], ctx: ToolContext
    ) -> ToolEnvelope:
        """Validate args, optionally inject chaos failure, and invoke tool."""
        start = time.monotonic()
        spec = self._tools.get(name)
        if spec is None:
            return _error_env("UNKNOWN_TOOL", f"Unknown tool: {name}", start)
        if ctx.chaos_tool == name and not ctx.chaos_triggered:
            ctx.chaos_triggered = True
            return _error_env(
                "CHAOS_INJECTED",
                f"Chaos mode injected transient failure on '{name}'.",
                start,
            )
        try:
            validated = spec.input_model.model_validate(raw_args)
        except ValidationError as exc:
            return _error_env("INVALID_ARGS", str(exc.errors()[0]["msg"]), start)
        return await self._invoke_spec(spec, validated, ctx, start)


def _error_env(code: str, message: str, start: float) -> ToolEnvelope:
    """Build a failed ToolEnvelope with elapsed latency."""
    elapsed = round((time.monotonic() - start) * 1000, 2)
    return ToolEnvelope(
        ok=False,
        data=None,
        error=ToolError(code=code, message=message[:300]),
        meta=ToolMeta(latency_ms=elapsed, cached=False, tokens=0),
    )
