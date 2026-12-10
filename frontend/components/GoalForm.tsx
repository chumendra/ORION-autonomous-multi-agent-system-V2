"use client";

import { useState, type FormEvent } from "react";

export const DEMO_EXAMPLES = [
  "Evaluate Firebase vs Supabase for a student hackathon app: compare pricing, free-tier limits and developer experience, then produce a recommendation and a 5-step action plan.",
  "Compare Cloud Run vs AWS Lambda for a Python FastAPI SSE backend: pricing, cold starts, timeout limits, and 4-step deployment checklist.",
];

interface GoalFormProps {
  running: boolean;
  onSubmit: (goal: string, chaosMode: boolean) => Promise<void>;
}

export function GoalForm({ running, onSubmit }: GoalFormProps) {
  const [goal, setGoal] = useState("");
  const [chaosMode, setChaosMode] = useState(false);
  const [validationError, setValidationError] = useState("");

  const trimmedLen = goal.trim().length;

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const cleaned = goal.trim();
    if (cleaned.length < 10) {
      setValidationError("Goal must be at least 10 characters long.");
      return;
    }
    if (cleaned.length > 500) {
      setValidationError("Goal must be 500 characters or fewer.");
      return;
    }
    setValidationError("");
    await onSubmit(cleaned, chaosMode);
  }

  return (
    <section className="card goal-section" aria-labelledby="goal-heading">
      <h2 id="goal-heading" className="panel-heading">
        Mission Goal
      </h2>
      <form onSubmit={handleSubmit} noValidate>
        <label htmlFor="goal-input" className="field-label">
          Describe what ORION should research and produce
        </label>
        <textarea
          id="goal-input"
          className="goal-textarea"
          value={goal}
          onChange={(e) => {
            setGoal(e.target.value);
            if (validationError) setValidationError("");
          }}
          aria-describedby="goal-hint goal-error"
          aria-invalid={Boolean(validationError)}
          placeholder="Example: Evaluate Firebase vs Supabase for a student hackathon app..."
          maxLength={500}
          disabled={running}
        />
        <div className="form-meta">
          <span id="goal-hint">Enter 10 to 500 characters.</span>
          <span aria-live="polite">{trimmedLen} / 500 characters</span>
        </div>

        {validationError && (
          <p id="goal-error" role="alert" className="status-banner status-error">
            {validationError}
          </p>
        )}

        <div className="examples-row" aria-label="Sample goals">
          {DEMO_EXAMPLES.map((sample, idx) => (
            <button
              key={sample}
              type="button"
              className="btn"
              disabled={running}
              onClick={() => {
                setGoal(sample);
                setValidationError("");
              }}
            >
              {idx === 0 ? "Load Demo Goal: Firebase vs Supabase" : "Load Cloud Run vs Lambda"}
            </button>
          ))}
        </div>

        <div className="form-controls">
          <label className="checkbox-label">
            <input
              type="checkbox"
              checked={chaosMode}
              onChange={(e) => setChaosMode(e.target.checked)}
              disabled={running}
            />
            <span>Chaos mode (inject one tool failure to show self-correction)</span>
          </label>
          <button type="submit" className="btn btn-primary" disabled={running}>
            {running ? "Running Mission..." : "Launch ORION"}
          </button>
        </div>
      </form>
    </section>
  );
}
