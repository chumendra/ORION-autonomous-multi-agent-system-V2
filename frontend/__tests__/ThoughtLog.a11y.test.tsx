import { render, screen } from "@testing-library/react";
import { axe } from "jest-axe";
import { describe, expect, it } from "vitest";
import HomePage from "@/app/page";
import { PlanChecklist } from "@/components/PlanChecklist";
import { ThoughtLog } from "@/components/ThoughtLog";
import type { PlanStep, RunEvent } from "@/lib/types";

const SAMPLE_STEPS: PlanStep[] = [
  {
    id: 1,
    objective: "Search Firebase pricing",
    tool_hint: "web_search",
    success_check: "At least 2 URLs",
    depends_on: [],
    status: "done",
  },
  {
    id: 2,
    objective: "Retry Supabase fetch",
    tool_hint: "fetch_url",
    success_check: "Readable text",
    depends_on: [1],
    status: "retrying",
  },
];

const SAMPLE_EVENTS: RunEvent[] = [
  {
    type: "thought",
    run_id: "r1",
    timestamp: "2026-12-10T00:00:00Z",
    data: { message: "Planning steps." },
  },
  {
    type: "repair",
    run_id: "r1",
    timestamp: "2026-12-10T00:00:01Z",
    data: { action: "retry_with_reformulation", reason: "Chaos injected failure" },
  },
  {
    type: "tool_call",
    run_id: "r1",
    timestamp: "2026-12-10T00:00:02Z",
    data: { step_id: 1, tool: "web_search", args: { query: "Firebase pricing" } },
  },
];

describe("Accessibility & live regions", () => {
  it("renders ThoughtLog as polite aria-live log with zero axe violations", async () => {
    const { container } = render(
      <main>
        <PlanChecklist steps={SAMPLE_STEPS} />
        <ThoughtLog events={SAMPLE_EVENTS} />
      </main>
    );

    const logRegion = screen.getByRole("log");
    expect(logRegion).toHaveAttribute("aria-live", "polite");
    expect(screen.getByText("Done")).toBeInTheDocument();
    expect(screen.getByText("Retrying")).toBeInTheDocument();

    const results = await axe(container);
    expect(results).toHaveNoViolations();
  });

  it("renders full Mission Control page with zero axe violations", async () => {
    const { container } = render(<HomePage />);
    expect(screen.getByRole("heading", { level: 1, name: "ORION" })).toBeInTheDocument();
    expect(screen.getByRole("banner")).toBeInTheDocument();
    expect(screen.getByRole("main")).toBeInTheDocument();
    expect(screen.getByRole("contentinfo")).toBeInTheDocument();

    const results = await axe(container);
    expect(results).toHaveNoViolations();
  });
});
