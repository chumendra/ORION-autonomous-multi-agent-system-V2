import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { ToolCallCard } from "@/components/ToolCallCard";

describe("Keyboard navigation for ToolCallCard disclosure", () => {
  it("expands with Enter/click and collapses with Escape", async () => {
    const user = userEvent.setup();
    render(
      <ToolCallCard
        tool="web_search"
        stepId={1}
        args={{ query: "Firebase vs Supabase" }}
        observation={{ ok: true, data: { results: [] }, meta: { cached: true } }}
      />
    );

    const button = screen.getByRole("button", { name: /tool: web_search/i });
    expect(button).toHaveAttribute("aria-expanded", "false");

    button.focus();
    expect(button).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(button).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText(/Arguments:/i)).toBeInTheDocument();

    await user.keyboard("{Escape}");
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText(/Arguments:/i)).not.toBeInTheDocument();
  });
});
