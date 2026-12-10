"use client";

import { useId, useState, type KeyboardEvent } from "react";

interface ToolCallCardProps {
  tool: string;
  stepId: number;
  args: Record<string, unknown>;
  observation?: {
    ok: boolean;
    data?: unknown;
    error?: { code?: string; message?: string } | null;
    meta?: { latency_ms?: number; cached?: boolean };
  };
}

export function ToolCallCard({
  tool,
  stepId,
  args,
  observation,
}: ToolCallCardProps) {
  const [expanded, setExpanded] = useState(false);
  const panelId = useId();

  function handleKeyDown(e: KeyboardEvent<HTMLDivElement>) {
    if (e.key === "Escape" && expanded) {
      e.stopPropagation();
      setExpanded(false);
    }
  }

  const statusText = observation
    ? observation.ok
      ? "Succeeded"
      : "Failed"
    : "In progress";

  return (
    <div className="log-entry" onKeyDown={handleKeyDown}>
      <button
        type="button"
        className="disclosure-btn"
        aria-expanded={expanded}
        aria-controls={panelId}
        onClick={() => setExpanded((prev) => !prev)}
      >
        <span>
          Tool: <code>{tool}</code> {stepId > 0 ? `(Step ${stepId})` : "(Act)"} —{" "}
          {statusText}
          {observation?.meta?.cached ? " [Cached]" : ""}
        </span>
        <span aria-hidden="true">{expanded ? "Hide" : "Details"}</span>
      </button>

      {expanded && (
        <div id={panelId} className="disclosure-panel">
          <div>
            <strong>Arguments:</strong>
            <pre className="pre-box">{JSON.stringify(args, null, 2)}</pre>
          </div>
          {observation && (
            <div>
              <strong>Observation:</strong>
              <pre className="pre-box">
                {JSON.stringify(
                  observation.ok ? observation.data : observation.error,
                  null,
                  2
                )}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
