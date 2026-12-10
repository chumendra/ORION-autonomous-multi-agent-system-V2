"""Unit tests for path-traversal-safe save_artifact tool."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.tools import ToolContext, build_default_registry
from app.tools.artifacts import (
    MAX_ARTIFACT_BYTES,
    resolve_artifact_path,
    save_safe_artifact,
)


def test_save_artifact_and_resolve(tmp_artifacts_dir: Path) -> None:
    """Valid slug saves inside artifacts/<run_id>/ and resolves safely."""
    meta = save_safe_artifact(
        tmp_artifacts_dir,
        run_id="run_abc123",
        name="final-report",
        content="# Report\nAll clear.",
        kind="md",
    )
    assert meta["filename"] == "final-report.md"
    resolved = resolve_artifact_path(tmp_artifacts_dir, meta["artifact_id"])
    assert resolved.read_text(encoding="utf-8") == "# Report\nAll clear."


@pytest.mark.parametrize(
    ("bad_run_id", "bad_name"),
    [
        ("../escape", "report"),
        ("run1", "../secret"),
        ("run1", "../../etc/passwd"),
        ("run1", "bad/slash"),
        ("run1", ".hidden"),
        ("run1", "name with spaces"),
    ],
)
def test_save_artifact_blocks_traversal_and_bad_names(
    tmp_artifacts_dir: Path, bad_run_id: str, bad_name: str
) -> None:
    """Traversal payloads and invalid slugs are rejected."""
    with pytest.raises(ValueError):
        save_safe_artifact(tmp_artifacts_dir, bad_run_id, bad_name, "data", "md")


def test_save_artifact_enforces_size_cap(tmp_artifacts_dir: Path) -> None:
    """Artifacts exceeding 200 KB are rejected."""
    oversized = "x" * (MAX_ARTIFACT_BYTES + 1)
    with pytest.raises(ValueError, match="exceeds"):
        save_safe_artifact(tmp_artifacts_dir, "run1", "big", oversized, "md")


@pytest.mark.asyncio
async def test_registry_chaos_unknown_and_save_artifact(
    tmp_artifacts_dir: Path,
) -> None:
    """Registry exports declarations, injects one chaos failure, and runs tools."""
    registry = build_default_registry()
    assert len(registry.declarations()) == 8
    ctx = ToolContext(
        run_id="run1", artifacts_dir=tmp_artifacts_dir, chaos_tool="save_artifact"
    )
    unknown = await registry.execute("nonexistent", {}, ctx)
    assert unknown.ok is False and unknown.error.code == "UNKNOWN_TOOL"

    chaos = await registry.execute(
        "save_artifact", {"name": "brief", "content": "# Hi", "kind": "md"}, ctx
    )
    assert chaos.ok is False and chaos.error.code == "CHAOS_INJECTED"

    recovered = await registry.execute(
        "save_artifact", {"name": "brief", "content": "# Hi", "kind": "md"}, ctx
    )
    assert recovered.ok is True
    assert recovered.data["filename"] == "brief.md"
