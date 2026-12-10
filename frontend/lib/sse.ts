import type { RunEvent, SSEEventType } from "./types";

const EVENT_TYPES: SSEEventType[] = [
  "plan",
  "thought",
  "tool_call",
  "observation",
  "repair",
  "final",
  "error",
];

export function getApiBaseUrl(): string {
  return (
    process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ||
    "http://localhost:8000"
  );
}

export function subscribeRunEvents(
  eventsUrl: string,
  onEvent: (evt: RunEvent) => void,
  onConnectionError: (message: string) => void
): () => void {
  const fullUrl = eventsUrl.startsWith("http")
    ? eventsUrl
    : `${getApiBaseUrl()}${eventsUrl}`;
  const source = new EventSource(fullUrl);
  let closedCleanly = false;

  for (const type of EVENT_TYPES) {
    source.addEventListener(type, (raw: MessageEvent) => {
      try {
        const parsed = JSON.parse(raw.data) as RunEvent;
        onEvent(parsed);
        if (type === "final" || type === "error") {
          closedCleanly = true;
          source.close();
        }
      } catch {
        onConnectionError("Received malformed event payload from server.");
      }
    });
  }

  source.onerror = () => {
    if (!closedCleanly) {
      onConnectionError("Live stream interrupted. Attempting reconnect or check API.");
    }
  };

  return () => {
    closedCleanly = true;
    source.close();
  };
}
