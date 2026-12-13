// Health rules for the dashboard. Pure functions only: no fetch, no storage, no rendering.
// The backend is the authority for rate limits and checks. This module never upgrades a status.
import { type CheckRecord, type CheckStatus, type DiagnosticsReport, overallStatus } from "@/lib/diagnostics";

/** Backend deep results are stale after 300 s (backend/scopepilot/diagnostics.py DEEP_TTL_SECONDS). */
export const DEEP_TTL_MS = 300_000;
/**
 * A report older than this is never shown as current, even when auto-refresh is off or the tab was idle.
 * It is deliberately at least the deep TTL, and far above the 30 s routine cache.
 */
export const FRESH_LIMIT_MS = 300_000;
/** Minimum wait after a successful deep start. The server also enforces 60 s per process, not globally. */
export const DEEP_COOLDOWN_MS = 60_000;
export const RETRY_FALLBACK_SECONDS = 60;
/**
 * Largest delay in seconds that ms arithmetic and setTimeout can represent exactly. A valid Retry-After
 * beyond it is not shortened: the cooldown is disabled (Infinity) until the page is reloaded.
 */
export const MAX_SAFE_DELAY_SECONDS = Math.floor(Number.MAX_SAFE_INTEGER / 1000);

export type HealthFailure = "network" | "timeout" | "busy" | "rate_limited" | "configuration" | "server" | "unexpected";

/** Fixed copy only. Backend bodies and error text are never shown. */
export const FAILURE_MESSAGES: Record<HealthFailure, string> = {
  network: "Cannot reach the ScopePilot server. Check that it is running.",
  timeout: "The check did not finish in time. Its result is not known.",
  busy: "A deep check is already running or still finishing. Its result is not known yet.",
  rate_limited: "A deep check ran recently. Wait before starting another.",
  configuration: "ScopePilot is not configured for this dashboard. Check the server settings.",
  server: "ScopePilot could not complete the health check. Try again later.",
  unexpected: "The health check returned an unexpected reply.",
};

/**
 * The fixed check ids of the backend contract (backend/scopepilot/diagnostics.py). A missing id is shown
 * as unknown. A report that omits one can never be aggregated as healthy. Unlisted ids pass through as sent.
 */
export const EXPECTED_CHECK_IDS: readonly string[] = [
  "frontend_vercel",
  "fastapi_backend",
  "azure_container_apps",
  "azure_container_registry",
  "docker_runtime_image_metadata",
  "managed_identity",
  "microsoft_foundry",
  "foundry_agents_model_deployment",
  "azure_ai_speech",
  "application_insights",
  "azure_files_persistence",
  "postgresql",
];

const STATUSES: readonly CheckStatus[] = ["healthy", "degraded", "unhealthy", "unknown", "planned"];
const MAX_CHECKS = 50;
const MAX_TEXT = 300;
const ID_PATTERN = /^[a-z0-9_]{1,80}$/;
// eslint-disable-next-line no-control-regex
const CONTROL = /[\u0000-\u001f\u007f]/g;

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);
const isStatus = (value: unknown): value is CheckStatus => typeof value === "string" && (STATUSES as readonly string[]).includes(value);

function parseTime(value: unknown): number | null {
  if (typeof value !== "string") return null;
  const time = Date.parse(value);
  return Number.isFinite(time) ? time : null;
}

function text(value: string): string {
  return value.replace(CONTROL, "").slice(0, MAX_TEXT);
}

function parseCheck(value: unknown): CheckRecord | null {
  if (!isRecord(value)) return null;
  const { id, status, checked_at, latency_ms, description, verification_method, stale } = value;
  if (typeof id !== "string" || !ID_PATTERN.test(id) || !isStatus(status) || typeof stale !== "boolean") return null;
  if (checked_at !== null && parseTime(checked_at) === null) return null;
  if (latency_ms !== null && (typeof latency_ms !== "number" || !Number.isFinite(latency_ms))) return null;
  if (typeof description !== "string" || typeof verification_method !== "string") return null;
  return {
    id,
    status,
    checked_at: checked_at as string | null,
    latency_ms: latency_ms as number | null,
    description: text(description),
    verification_method: text(verification_method),
    stale,
  };
}

/**
 * Builds a fresh object from the known fields only. Any malformed check rejects the whole report,
 * so a partial or tampered reply cannot be shown as current health.
 */
export function parseDiagnosticsReport(value: unknown): DiagnosticsReport | null {
  if (!isRecord(value) || parseTime(value.generated_at) === null || !isStatus(value.overall_status)) return null;
  if (!Array.isArray(value.checks) || value.checks.length > MAX_CHECKS) return null;
  const checks: CheckRecord[] = [];
  for (const raw of value.checks) {
    const check = parseCheck(raw);
    if (!check) return null;
    checks.push(check);
  }
  return { generated_at: value.generated_at as string, overall_status: value.overall_status, checks };
}

/**
 * Seconds to wait after a 429. Missing, invalid, or zero values fall back to 60 s (the server's own
 * per-process interval), so an unclear header never leads to a retry storm.
 */
export function retryAfterSeconds(header: string | null, now: number): number {
  if (header === null) return RETRY_FALLBACK_SECONDS;
  const value = header.trim();
  let seconds: number;
  if (/^\d+$/.test(value)) {
    seconds = Number(value);
  } else if (/^[A-Za-z]{3}, \d{2} [A-Za-z]{3} \d{4} \d{2}:\d{2}:\d{2} GMT$/.test(value)) {
    const at = Date.parse(value);
    if (!Number.isFinite(at)) return RETRY_FALLBACK_SECONDS;
    seconds = Math.ceil((at - now) / 1000);
  } else {
    return RETRY_FALLBACK_SECONDS;
  }
  if (Number.isNaN(seconds) || seconds < 1) return RETRY_FALLBACK_SECONDS;
  return seconds > MAX_SAFE_DELAY_SECONDS ? Infinity : seconds;
}

/** Maps an HTTP status from the same-origin proxy to a fixed failure kind. The body is never read. */
export function classifyStatus(status: number): HealthFailure {
  if (status === 409) return "busy";
  if (status === 429) return "rate_limited";
  if (status === 401 || status === 403 || status === 503) return "configuration";
  if (status === 502 || status === 504) return "network";
  if (status >= 500) return "server";
  return "unexpected";
}

/**
 * Age in ms of a server timestamp, measured on this browser. Elapsed local time since receipt is
 * added to the age the server had already accumulated when the report arrived. A skewed browser
 * clock therefore cannot make a report look newer than the time that has really passed here.
 */
export function ageMs(serverTimestampMs: number, receivedAt: number, now: number): number {
  return Math.max(0, now - receivedAt) + Math.max(0, receivedAt - serverTimestampMs);
}

export type HealthTone = "ok" | "warn" | "bad" | "neutral";
export type HealthView = {
  status: CheckStatus | "checking";
  label: string;
  symbol: string;
  tone: HealthTone;
  detail: string;
};

const VIEW: Record<CheckStatus | "checking", Omit<HealthView, "detail">> = {
  checking: { status: "checking", label: "Checking", symbol: "…", tone: "neutral" },
  healthy: { status: "healthy", label: "Healthy", symbol: "✓", tone: "ok" },
  degraded: { status: "degraded", label: "Degraded", symbol: "!", tone: "warn" },
  unhealthy: { status: "unhealthy", label: "Unhealthy", symbol: "✕", tone: "bad" },
  unknown: { status: "unknown", label: "Status unknown", symbol: "?", tone: "neutral" },
  planned: { status: "unknown", label: "Status unknown", symbol: "?", tone: "neutral" },
};

export type EffectiveReport = {
  report: DiagnosticsReport;
  /** Only true when the routine refresh succeeded and the report is within FRESH_LIMIT_MS. */
  current: boolean;
  reason: "current" | "refresh_failed" | "too_old";
  /** Expected check ids that the server did not report. Each one is shown as unknown. */
  missing: string[];
};

export type EffectiveInput = {
  report: DiagnosticsReport | null;
  /** Local time when the report arrived. Null when no report has arrived. */
  receivedAt: number | null;
  /** Fixed message from the latest routine GET only. Deep failures never reach this input. */
  refreshError: string | null;
  now: number;
};

/**
 * The one report that Settings and the sidebar both show. A healthy check that is stale, or any check
 * when the report is not current, becomes unknown. Degraded and unhealthy results stay visible, marked stale.
 * It is recomputed from timestamps on each clock tick, so it changes as time passes.
 */
export function effectiveReport(input: EffectiveInput): EffectiveReport | null {
  const { report, receivedAt, refreshError, now } = input;
  if (!report || receivedAt === null) return null;
  const generated = Date.parse(report.generated_at);
  const reason: EffectiveReport["reason"] = refreshError
    ? "refresh_failed"
    : ageMs(generated, receivedAt, now) >= FRESH_LIMIT_MS
      ? "too_old"
      : "current";
  const current = reason === "current";
  const checks: CheckRecord[] = report.checks.map((check) => {
    const checked = check.checked_at === null ? null : Date.parse(check.checked_at);
    // A check without a timestamp, or with an old one, cannot prove current health.
    const old = checked === null || ageMs(checked, receivedAt, now) >= DEEP_TTL_MS;
    return {
      ...check,
      status: !current && check.status === "healthy" ? "unknown" : check.status,
      stale: check.stale || old || !current,
    };
  });
  const present = new Set(report.checks.map((check) => check.id));
  const missing = EXPECTED_CHECK_IDS.filter((id) => !present.has(id));
  const placeholders: CheckRecord[] = missing.map((id) => ({
    id,
    status: "unknown",
    checked_at: null,
    latency_ms: null,
    description: "Not reported by the server.",
    verification_method: "missing_from_report",
    stale: true,
  }));
  const all = [...checks, ...placeholders];
  return {
    report: { generated_at: report.generated_at, overall_status: current ? overallStatus(all) : "unknown", checks: all },
    current,
    reason,
    missing,
  };
}

/**
 * The exact moment (epoch ms, strictly after now) when a healthy result or the report itself becomes
 * unknown by age, or null when nothing will expire. Age grows one ms per ms, so the boundary is exact:
 * at age == limit the result is already unknown.
 */
export function nextExpiry(report: DiagnosticsReport, receivedAt: number, now: number): number | null {
  const generated = Date.parse(report.generated_at);
  const candidates: number[] = [receivedAt + FRESH_LIMIT_MS - Math.max(0, receivedAt - generated)];
  for (const check of report.checks) {
    if (check.checked_at === null) continue;
    const checked = Date.parse(check.checked_at);
    candidates.push(receivedAt + DEEP_TTL_MS - Math.max(0, receivedAt - checked));
  }
  const future = candidates.filter((at) => at > now);
  return future.length ? Math.min(...future) : null;
}

export type HealthInput = {
  effective: EffectiveReport | null;
  loading: boolean;
  /** Routine refresh error only. A deep failure never changes the indicator. */
  refreshError: string | null;
};

/** What the user is told about health. Derived only from the effective report, so both places agree. */
export function summarizeHealth({ effective, loading, refreshError }: HealthInput): HealthView {
  if (!effective) {
    if (refreshError) return { ...VIEW.unknown, detail: refreshError };
    return loading
      ? { ...VIEW.checking, detail: "Checking the ScopePilot server." }
      : { ...VIEW.unknown, detail: "No health check has completed yet." };
  }
  if (effective.reason === "refresh_failed") {
    return { ...VIEW.unknown, detail: `${refreshError ?? ""} Showing the last known record.`.trim() };
  }
  if (effective.reason === "too_old") {
    return { ...VIEW.unknown, detail: "The last check is too old to show as current. Check again." };
  }
  return { ...VIEW[effective.report.overall_status], detail: "Based on the latest check." };
}

