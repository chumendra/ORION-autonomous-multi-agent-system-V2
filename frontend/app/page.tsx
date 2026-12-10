"use client";

import { useEffect, useRef, useState } from "react";
import { BudgetMeters } from "@/components/BudgetMeters";
import { GoalForm } from "@/components/GoalForm";
import { PlanChecklist } from "@/components/PlanChecklist";
import { ReportViewer } from "@/components/ReportViewer";
import { StatusBanner } from "@/components/StatusBanner";
import { ThoughtLog } from "@/components/ThoughtLog";
import { getApiBaseUrl, subscribeRunEvents } from "@/lib/sse";
import type {
  ActionStep,
  ArtifactMeta,
  PlanStep,
  RunEvent,
  RunMetrics,
} from "@/lib/types";

export default function HomePage() {
  const [status, setStatus] = useState<
    "idle" | "running" | "repairing" | "done" | "failed"
  >("idle");
  const [statusMessage, setStatusMessage] = useState(
    "Enter a goal above and launch ORION."
  );
  const [steps, setSteps] = useState<PlanStep[]>([]);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [markdown, setMarkdown] = useState("");
  const [actionPlan, setActionPlan] = useState<ActionStep[]>([]);
  const [artifacts, setArtifacts] = useState<ArtifactMeta[]>([]);
  const [gaps, setGaps] = useState<string[]>([]);
  const [metrics, setMetrics] = useState<RunMetrics | null>(null);
  const unsubRef = useRef<(() => void) | null>(null);

  useEffect(() => {
    return () => {
      unsubRef.current?.();
    };
  }, []);

  function handleStreamEvent(evt: RunEvent) {
    setEvents((prev) => [...prev, evt]);
    if (evt.type === "plan" && Array.isArray(evt.data.steps)) {
      setSteps(evt.data.steps as PlanStep[]);
    } else if (evt.type === "repair") {
      setStatus("repairing");
      setStatusMessage(
        `Self-correcting: ${String(evt.data.reason ?? "Retrying step")}`
      );
    } else if (evt.type === "final") {
      setStatus("done");
      setStatusMessage("Mission completed. Cited brief and action plan ready.");
      if (Array.isArray(evt.data.steps)) setSteps(evt.data.steps as PlanStep[]);
      setMarkdown(String(evt.data.report_markdown ?? ""));
      if (Array.isArray(evt.data.action_plan)) {
        setActionPlan(evt.data.action_plan as ActionStep[]);
      }
      if (Array.isArray(evt.data.artifacts)) {
        setArtifacts(evt.data.artifacts as ArtifactMeta[]);
      }
      if (Array.isArray(evt.data.gaps)) setGaps(evt.data.gaps as string[]);
      if (evt.data.metrics) setMetrics(evt.data.metrics as RunMetrics);
    } else if (evt.type === "error") {
      setStatus("failed");
      setStatusMessage(String(evt.data.message ?? "Run failed."));
    }
  }

  async function handleStartRun(goal: string, chaosMode: boolean) {
    unsubRef.current?.();
    setStatus("running");
    setStatusMessage("Starting ORION autonomous loop...");
    setSteps([]);
    setEvents([]);
    setMarkdown("");
    setActionPlan([]);
    setArtifacts([]);
    setGaps([]);
    setMetrics(null);

    try {
      const resp = await fetch(`${getApiBaseUrl()}/api/runs`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ goal, chaos_mode: chaosMode }),
      });
      const body = await resp.json();
      if (!resp.ok) {
        setStatus("failed");
        setStatusMessage(
          body?.error?.message || `Request failed with status ${resp.status}.`
        );
        return;
      }
      unsubRef.current = subscribeRunEvents(
        body.events_url,
        handleStreamEvent,
        (msg) => {
          setStatus("failed");
          setStatusMessage(msg);
        }
      );
    } catch {
      setStatus("failed");
      setStatusMessage("Could not connect to ORION API backend.");
    }
  }

  const liveToolCount = events.filter((e) => e.type === "tool_call").length;

  return (
    <>
      <header className="app-header">
        <div>
          <h1 className="brand-title">ORION</h1>
          <p className="brand-sub">Autonomous Research &amp; Action Operator</p>
        </div>
        <nav className="header-nav" aria-label="Primary">
          <a className="nav-link" href="#plan-panel">
            Plan
          </a>
          <a className="nav-link" href="#activity-panel">
            Live Activity
          </a>
          <a className="nav-link" href="#deliverables-panel">
            Deliverables
          </a>
          <a
            className="nav-link"
            href={`${getApiBaseUrl()}/docs`}
            target="_blank"
            rel="noreferrer"
          >
            API Docs
          </a>
        </nav>
      </header>

      <main id="main-content" className="container">
        <StatusBanner status={status} message={statusMessage} />
        <GoalForm
          running={status === "running" || status === "repairing"}
          onSubmit={handleStartRun}
        />
        <div className="panels-grid">
          <PlanChecklist steps={steps} />
          <ThoughtLog events={events} />
          <ReportViewer
            markdown={markdown}
            actionPlan={actionPlan}
            artifacts={artifacts}
            gaps={gaps}
          />
        </div>
      </main>

      <footer className="app-footer">
        <div className="container">
          <strong>Run Telemetry &amp; Budgets</strong>
          <BudgetMeters metrics={metrics} liveToolCount={liveToolCount} />
        </div>
      </footer>
    </>
  );
}
