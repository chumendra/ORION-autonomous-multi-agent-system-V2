"""Pure comparison-table builder tool (no I/O)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.tools.base import ToolContext, ToolSpec


class CompareTableInput(BaseModel):
    """Input schema for building a structured comparison table."""

    items: list[str] = Field(
        ..., min_length=1, max_length=6, description="Items or vendors to compare."
    )
    criteria: list[str] = Field(
        ..., min_length=1, max_length=10, description="Evaluation criteria rows."
    )
    facts: list[dict[str, Any]] = Field(
        default_factory=list,
        description="Extracted facts with claim, value, and source_url.",
    )


def build_compare_table(
    items: list[str], criteria: list[str], facts: list[dict[str, Any]]
) -> dict[str, Any]:
    """Build a pure comparison matrix from extracted facts; missing -> 'unknown'."""
    columns = ["Criterion", *items]
    rows: list[dict[str, str]] = []
    for criterion in criteria:
        row: dict[str, str] = {"Criterion": criterion}
        crit_low = criterion.lower()
        for item in items:
            item_low = item.lower()
            matched_val = _match_fact(item_low, crit_low, facts)
            row[item] = matched_val or "unknown"
        rows.append(row)
    return {"columns": columns, "rows": rows}


def _match_fact(
    item_low: str, crit_low: str, facts: list[dict[str, Any]]
) -> str | None:
    """Find the best matching fact value for an (item, criterion) pair."""
    crit_tokens = [tok for tok in crit_low.replace("-", " ").split() if len(tok) > 2]
    for fact in facts:
        blob = f"{fact.get('claim', '')} {fact.get('value', '')}".lower()
        if item_low in blob and any(tok in blob for tok in crit_tokens):
            val = str(fact.get("value") or fact.get("claim") or "").strip()
            if val:
                return val[:160]
    return None


async def _handle_compare_table(
    params: BaseModel, _ctx: ToolContext
) -> tuple[dict[str, Any], bool, int]:
    """Execute the pure compare_table tool."""
    assert isinstance(params, CompareTableInput)
    table = build_compare_table(params.items, params.criteria, params.facts)
    return table, False, 0


COMPARE_TABLE_SPEC = ToolSpec(
    name="compare_table",
    description="Build a structured comparison matrix from items, criteria, and facts.",
    input_model=CompareTableInput,
    handler=_handle_compare_table,
    timeout_seconds=2.0,
)
