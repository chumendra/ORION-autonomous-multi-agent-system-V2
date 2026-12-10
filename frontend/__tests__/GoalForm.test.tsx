import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { GoalForm } from "@/components/GoalForm";

describe("GoalForm", () => {
  it("shows accessible validation alert when goal is under 10 chars", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<GoalForm running={false} onSubmit={onSubmit} />);

    const textarea = screen.getByLabelText(/describe what orion should research/i);
    await user.type(textarea, "too short");
    await user.click(screen.getByRole("button", { name: /launch orion/i }));

    expect(screen.getByRole("alert")).toHaveTextContent(/at least 10 characters/i);
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("loads demo goal button and submits with chaos mode enabled", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(<GoalForm running={false} onSubmit={onSubmit} />);

    await user.click(
      screen.getByRole("button", { name: /load demo goal: firebase vs supabase/i })
    );
    await user.click(screen.getByLabelText(/chaos mode/i));
    await user.click(screen.getByRole("button", { name: /launch orion/i }));

    expect(onSubmit).toHaveBeenCalledTimes(1);
    expect(onSubmit.mock.calls[0][1]).toBe(true);
    expect(onSubmit.mock.calls[0][0]).toContain("Firebase vs Supabase");
  });
});
