"""Path-traversal-safe artifact writer tool."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.tools.base import ToolContext, ToolSpec

_SAFE_SLUG_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$")
MAX_ARTIFACT_BYTES = 200 * 1024


class SaveArtifactInput(BaseModel):
    """Input schema for saving a downloadable Markdown or JSON artifact."""

    name: str = Field(..., min_length=1, max_length=64)
    content: str = Field(..., min_length=1)
    kind: Literal["md", "json"]


def save_safe_artifact(
    base_dir: Path, run_id: str, name: str, content: str, kind: Literal["md", "json"]
) -> dict[str, Any]:
    """Write content strictly inside <base_dir>/<run_id>/<name>.<kind>."""
    if not _SAFE_SLUG_RE.match(run_id):
        raise ValueError("Invalid run_id format.")
    if not _SAFE_SLUG_RE.match(name):
        raise ValueError("Artifact name must match ^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$.")
    if kind not in ("md", "json"):
        raise ValueError("Artifact kind must be 'md' or 'json'.")

    encoded = content.encode("utf-8")
    if len(encoded) > MAX_ARTIFACT_BYTES:
        raise ValueError(
            f"Artifact exceeds {MAX_ARTIFACT_BYTES} bytes limit ({len(encoded)} bytes)."
        )

    root = base_dir.resolve()
    run_dir = (root / run_id).resolve()
    if not run_dir.is_relative_to(root):
        raise ValueError("Path traversal blocked in run directory.")
    run_dir.mkdir(parents=True, exist_ok=True)

    filename = f"{name}.{kind}"
    target = (run_dir / filename).resolve()
    if not target.is_relative_to(run_dir):
        raise ValueError("Path traversal blocked in artifact path.")

    target.write_bytes(encoded)
    artifact_id = f"{run_id}__{filename}"
    return {
        "artifact_id": artifact_id,
        "filename": filename,
        "size_bytes": len(encoded),
        "download_url": f"/api/artifacts/{artifact_id}",
    }


def resolve_artifact_path(base_dir: Path, artifact_id: str) -> Path:
    """Safely resolve an artifact_id back to a file inside base_dir."""
    if "__" not in artifact_id:
        raise ValueError("Malformed artifact_id.")
    run_id, filename = artifact_id.split("__", 1)
    if not _SAFE_SLUG_RE.match(run_id):
        raise ValueError("Invalid run_id in artifact_id.")
    if "." not in filename:
        raise ValueError("Invalid filename in artifact_id.")
    stem, ext = filename.rsplit(".", 1)
    if not _SAFE_SLUG_RE.match(stem) or ext not in ("md", "json"):
        raise ValueError("Invalid artifact filename.")

    root = base_dir.resolve()
    target = (root / run_id / filename).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        raise FileNotFoundError(f"Artifact not found: {artifact_id}")
    return target


async def _handle_save_artifact(
    params: BaseModel, ctx: ToolContext
) -> tuple[dict[str, Any], bool, int]:
    """Execute the save_artifact tool."""
    assert isinstance(params, SaveArtifactInput)
    result = save_safe_artifact(
        ctx.artifacts_dir, ctx.run_id, params.name, params.content, params.kind
    )
    return result, False, 0


SAVE_ARTIFACT_SPEC = ToolSpec(
    name="save_artifact",
    description="Save a Markdown or JSON artifact file safely for download.",
    input_model=SaveArtifactInput,
    handler=_handle_save_artifact,
    timeout_seconds=3.0,
)
