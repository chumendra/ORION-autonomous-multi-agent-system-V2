interface StatusBannerProps {
  status: "idle" | "running" | "repairing" | "done" | "failed";
  message: string;
}

export function StatusBanner({ status, message }: StatusBannerProps) {
  const isError = status === "failed";
  const labelMap: Record<StatusBannerProps["status"], string> = {
    idle: "Ready",
    running: "Running",
    repairing: "Repairing",
    done: "Completed",
    failed: "Failed",
  };

  return (
    <div
      role={isError ? "alert" : "status"}
      aria-live={isError ? "assertive" : "polite"}
      className={isError ? "status-banner status-error" : "status-banner"}
    >
      <span className="badge">{labelMap[status]}</span> {message}
    </div>
  );
}
