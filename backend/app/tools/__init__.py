"""Tool layer exports and default registry builder."""

from __future__ import annotations

from app.tools.action_plan import CREATE_ACTION_PLAN_SPEC
from app.tools.artifacts import SAVE_ARTIFACT_SPEC
from app.tools.base import ToolContext, ToolEnvelope, ToolRegistry
from app.tools.calculator import CALCULATOR_SPEC
from app.tools.compare_table import COMPARE_TABLE_SPEC
from app.tools.extract_facts import EXTRACT_FACTS_SPEC
from app.tools.fetch_url import FETCH_URL_SPEC
from app.tools.report import WRITE_REPORT_SPEC
from app.tools.web_search import WEB_SEARCH_SPEC


def build_default_registry() -> ToolRegistry:
    """Create a ToolRegistry populated with all 8 ORION tools."""
    registry = ToolRegistry()
    for spec in (
        WEB_SEARCH_SPEC,
        FETCH_URL_SPEC,
        EXTRACT_FACTS_SPEC,
        CALCULATOR_SPEC,
        COMPARE_TABLE_SPEC,
        CREATE_ACTION_PLAN_SPEC,
        WRITE_REPORT_SPEC,
        SAVE_ARTIFACT_SPEC,
    ):
        registry.register(spec)
    return registry


__all__ = ["ToolContext", "ToolEnvelope", "ToolRegistry", "build_default_registry"]
