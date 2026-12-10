export type StepStatus = "pending" | "running" | "retrying" | "done" | "failed";

export interface PlanStep {
  id: number;
  objective: string;
  tool_hint: string;
  success_check: string;
  depends_on: number[];
  status: StepStatus;
}

export interface ActionStep {
  order: number;
  action: string;
  owner: string;
  due_hint: string;
}

export interface ArtifactMeta {
  artifact_id: string;
  filename: string;
  size_bytes: number;
  download_url: string;
}

export interface RunMetrics {
  steps_total: number;
  steps_done: number;
  tool_calls: number;
  gemini_calls: number;
  replans: number;
  tokens_total: number;
  cache_hits: number;
  latency_ms: number;
}

export type SSEEventType =
  | "plan"
  | "thought"
  | "tool_call"
  | "observation"
  | "repair"
  | "final"
  | "error";

export interface RunEvent {
  type: SSEEventType;
  run_id: string;
  timestamp: string;
  data: Record<string, unknown>;
}
