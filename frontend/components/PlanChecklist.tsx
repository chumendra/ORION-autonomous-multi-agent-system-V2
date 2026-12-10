import type { PlanStep, StepStatus } from "@/lib/types";

const STATUS_LABELS: Record<StepStatus, string> = {
  pending: "Pending",
  running: "Running",
  retrying: "Retrying",
  done: "Done",
  failed: "Failed",
};

const STATUS_ICONS: Record<StepStatus, string> = {
  pending: "[ ]",
  running: "[~]",
  retrying: "[!]",
  done: "[+]",
  failed: "[x]",
};

interface PlanChecklistProps {
  steps: PlanStep[];
}

export function PlanChecklist({ steps }: PlanChecklistProps) {
  return (
    <section id="plan-panel" className="card" aria-labelledby="plan-heading">
      <h2 id="plan-heading" className="panel-heading">
        Execution Plan
      </h2>
      {steps.length === 0 ? (
        <p>Launch a goal to generate a structured multi-step plan.</p>
      ) : (
        <ol className="plan-list">
          {steps.map((step) => {
            const label = STATUS_LABELS[step.status] ?? "Pending";
            const badgeClass =
              step.status === "done"
                ? "badge badge-done"
                : step.status === "retrying"
                  ? "badge badge-retrying"
                  : step.status === "failed"
                    ? "badge badge-failed"
                    : "badge";
            return (
              <li key={step.id}>
                <div>
                  <span className={badgeClass}>
                    <span aria-hidden="true">{STATUS_ICONS[step.status]} </span>
                    {label}
                  </span>{" "}
                  <strong>Step {step.id}:</strong> {step.objective}
                </div>
                <div className="form-meta">
                  <span>Tool hint: {step.tool_hint}</span>
                  <span>Check: {step.success_check}</span>
                </div>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
