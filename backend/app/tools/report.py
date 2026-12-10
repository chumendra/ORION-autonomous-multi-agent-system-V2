"""Cited Markdown report formatter with HTML escaping and citation enforcement."""

from __future__ import annotations

import html
from typing import Any

from pydantic import BaseModel, Field

from app.tools.base import ToolContext, ToolSpec


class ReportSection(BaseModel):
    """Single section inside the synthesized research report."""

    heading: str = Field(..., min_length=1, max_length=120)
    body: str = Field(..., min_length=1, max_length=4000)
    citations: list[str] = Field(default_factory=list)


class WriteReportInput(BaseModel):
    """Input schema for write_report tool."""

    title: str = Field(..., min_length=3, max_length=160)
    sections: list[ReportSection] = Field(..., min_length=1, max_length=10)


def render_cited_markdown(
    title: str, sections: list[ReportSection]
) -> dict[str, Any]:
    """Render HTML-escaped Markdown and enforce citations or [unverified] tags."""
    safe_title = html.escape(title.strip())
    lines: list[str] = [f"# {safe_title}", ""]
    cited_sections = 0
    unverified_count = 0

    for section in sections:
        safe_heading = html.escape(section.heading.strip())
        safe_body = html.escape(section.body.strip())
        clean_cites = [
            html.escape(c.strip()) for c in section.citations if c.strip()
        ]
        lines.append(f"## {safe_heading}")
        lines.append("")
        if clean_cites:
            cited_sections += 1
            lines.append(safe_body)
            lines.append("")
            cite_refs = ", ".join(
                f"[{idx + 1}] {c}" for idx, c in enumerate(clean_cites)
            )
            lines.append(f"Sources: {cite_refs}")
        else:
            unverified_count += 1
            lines.append(f"{safe_body} [unverified]")
        lines.append("")

    coverage = round(cited_sections / len(sections), 2) if sections else 0.0
    return {
        "markdown": "\n".join(lines).strip() + "\n",
        "citation_coverage": coverage,
        "unverified_count": unverified_count,
    }


async def _handle_write_report(
    params: BaseModel, _ctx: ToolContext
) -> tuple[dict[str, Any], bool, int]:
    """Execute the write_report tool."""
    assert isinstance(params, WriteReportInput)
    result = render_cited_markdown(params.title, params.sections)
    return result, False, 0


WRITE_REPORT_SPEC = ToolSpec(
    name="write_report",
    description="Render an HTML-escaped Markdown report with verified citations.",
    input_model=WriteReportInput,
    handler=_handle_write_report,
    timeout_seconds=3.0,
)
