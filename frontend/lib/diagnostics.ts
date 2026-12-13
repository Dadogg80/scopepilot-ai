// Diagnostics report types and the one frontend-side observation the proxy may add.
// The backend never reports frontend_vercel as healthy: only the proxy can, and only for a
// response it has just handled, because that request passed through the frontend runtime.

export type CheckStatus = "healthy" | "degraded" | "unhealthy" | "unknown" | "planned";

export type CheckRecord = {
  id: string;
  status: CheckStatus;
  checked_at: string | null;
  latency_ms: number | null;
  description: string;
  verification_method: string;
  stale: boolean;
};

export type DiagnosticsReport = {
  generated_at: string;
  overall_status: CheckStatus;
  checks: CheckRecord[];
};

const FRONTEND_CHECK = "frontend_vercel";
const WORST_FIRST: Exclude<CheckStatus, "planned">[] = ["unhealthy", "degraded", "unknown", "healthy"];

// Mirrors backend/scopepilot/diagnostics.py: planned is ignored, and a stale healthy
// result is not current health, so it counts as unknown.
export function overallStatus(checks: CheckRecord[]): CheckStatus {
  const seen = new Set<CheckStatus>(
    checks.filter((check) => check.status !== "planned")
      .map((check) => (check.stale && check.status === "healthy" ? "unknown" : check.status)),
  );
  return WORST_FIRST.find((status) => seen.has(status)) ?? "unknown";
}

export function isDiagnosticsReport(value: unknown): value is DiagnosticsReport {
  if (typeof value !== "object" || value === null) return false;
  const body = value as Partial<DiagnosticsReport>;
  return typeof body.generated_at === "string" && typeof body.overall_status === "string" && Array.isArray(body.checks);
}

// Only the frontend-runtime record changes, and only from unknown to healthy.
export function observeFrontend(body: unknown, now: Date): unknown {
  if (!isDiagnosticsReport(body)) return body;
  const checks = body.checks.map((check) =>
    check.id === FRONTEND_CHECK && check.status === "unknown"
      ? { ...check, status: "healthy" as const, checked_at: now.toISOString(), latency_ms: null, verification_method: "proxy_request_observed" }
      : check,
  );
  return { ...body, overall_status: overallStatus(checks), checks };
}
