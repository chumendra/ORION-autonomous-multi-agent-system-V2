import type { RunEvent } from "@/lib/types";
import { ToolCallCard } from "./ToolCallCard";

interface ThoughtLogProps {
  events: RunEvent[];
}

export function ThoughtLog({ events }: ThoughtLogProps) {
  const obsByKey = new Map<string, RunEvent["data"]>();
  for (const evt of events) {
    if (evt.type === "observation") {
      const key = `${String(evt.data.step_id)}:${String(evt.data.tool)}`;
      obsByKey.set(key, evt.data);
    }
  }

  return (
    <section id="activity-panel" className="card" aria-labelledby="activity-heading">
      <h2 id="activity-heading" className="panel-heading">
        Live Activity & Self-Correction Log
      </h2>
      <div
        role="log"
        aria-live="polite"
        aria-relevant="additions text"
        className="thought-log"
      >
        {events.length === 0 ? (
          <p>Agent thoughts, tool calls, and critic repairs will stream here.</p>
        ) : (
          events.map((evt, idx) => {
            if (evt.type === "thought") {
              return (
                <div key={`${evt.timestamp}-${idx}`} className="log-entry">
                  <span className="badge">Thought</span>{" "}
                  <span>{String(evt.data.message ?? "")}</span>
                </div>
              );
            }
            if (evt.type === "repair") {
              return (
                <div key={`${evt.timestamp}-${idx}`} className="log-entry">
                  <span className="badge badge-retrying">
                    Repair ({String(evt.data.action ?? "retry")})
                  </span>{" "}
                  <span>{String(evt.data.reason ?? "")}</span>
                </div>
              );
            }
            if (evt.type === "tool_call") {
              const stepId = Number(evt.data.step_id ?? 0);
              const tool = String(evt.data.tool ?? "tool");
              const key = `${stepId}:${tool}`;
              const obs = obsByKey.get(key) as
                | {
                    ok: boolean;
                    data?: unknown;
                    error?: { code?: string; message?: string } | null;
                    meta?: { latency_ms?: number; cached?: boolean };
                  }
                | undefined;
              return (
                <ToolCallCard
                  key={`${evt.timestamp}-${idx}`}
                  tool={tool}
                  stepId={stepId}
                  args={(evt.data.args as Record<string, unknown>) ?? {}}
                  observation={obs}
                />
              );
            }
            if (evt.type === "error") {
              return (
                <div
                  key={`${evt.timestamp}-${idx}`}
                  role="alert"
                  className="log-entry status-error"
                >
                  <strong>Error:</strong> {String(evt.data.message ?? "Run failed.")}
                </div>
              );
            }
            return null;
          })
        )}
      </div>
    </section>
  );
}
