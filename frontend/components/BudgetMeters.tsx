import type { RunMetrics } from "@/lib/types";

interface BudgetMetersProps {
  metrics: RunMetrics | null;
  liveToolCount: number;
}

export function BudgetMeters({ metrics, liveToolCount }: BudgetMetersProps) {
  const toolCalls = metrics?.tool_calls ?? liveToolCount;
  const tokens = metrics?.tokens_total ?? 0;
  const cacheHits = metrics?.cache_hits ?? 0;
  const latency = metrics?.latency_ms ?? 0;
  const geminiCalls = metrics?.gemini_calls ?? 0;

  return (
    <div className="meters-grid" aria-label="Efficiency and budget meters">
      <div className="meter-box">
        <div className="meter-label">Tool Calls</div>
        <div className="meter-value">{toolCalls} / 14</div>
      </div>
      <div className="meter-box">
        <div className="meter-label">Gemini Calls</div>
        <div className="meter-value">{geminiCalls} / 20</div>
      </div>
      <div className="meter-box">
        <div className="meter-label">Total Tokens</div>
        <div className="meter-value">{tokens}</div>
      </div>
      <div className="meter-box">
        <div className="meter-label">Cache Hits</div>
        <div className="meter-value">{cacheHits}</div>
      </div>
      <div className="meter-box">
        <div className="meter-label">Latency</div>
        <div className="meter-value">{latency} ms</div>
      </div>
    </div>
  );
}
