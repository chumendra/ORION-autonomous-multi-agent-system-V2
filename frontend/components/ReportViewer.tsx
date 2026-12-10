import { getApiBaseUrl } from "@/lib/sse";
import type { ActionStep, ArtifactMeta } from "@/lib/types";

interface ReportViewerProps {
  markdown: string;
  actionPlan: ActionStep[];
  artifacts: ArtifactMeta[];
  gaps: string[];
}

export function ReportViewer({
  markdown,
  actionPlan,
  artifacts,
  gaps,
}: ReportViewerProps) {
  const baseUrl = getApiBaseUrl();

  return (
    <section
      id="deliverables-panel"
      className="card"
      aria-labelledby="deliverables-heading"
    >
      <h2 id="deliverables-heading" className="panel-heading">
        Deliverables & Action Plan
      </h2>

      {!markdown && actionPlan.length === 0 ? (
        <p>Completed report, citations, action plan, and downloads appear here.</p>
      ) : (
        <>
          {artifacts.length > 0 && (
            <div className="examples-row" aria-label="Download artifacts">
              {artifacts.map((art) => (
                <a
                  key={art.artifact_id}
                  href={`${baseUrl}${art.download_url}`}
                  download={art.filename}
                  className="btn"
                >
                  Download {art.filename}
                </a>
              ))}
            </div>
          )}

          {gaps.length > 0 && (
            <div role="status" className="status-banner">
              Gaps flagged: {gaps.join(" | ")}
            </div>
          )}

          {markdown && (
            <div>
              <h3>Cited Brief</h3>
              <pre className="pre-box">{markdown}</pre>
            </div>
          )}

          {actionPlan.length > 0 && (
            <div>
              <h3>Action Plan</h3>
              <ol className="plan-list">
                {actionPlan.map((step) => (
                  <li key={step.order}>
                    <strong>{step.action}</strong> ({step.owner}, {step.due_hint})
                  </li>
                ))}
              </ol>
            </div>
          )}
        </>
      )}
    </section>
  );
}
