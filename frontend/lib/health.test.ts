import { afterEach, expect, test } from "vitest";
import {
  classifyStatus,
  DEEP_TTL_MS,
  EXPECTED_CHECK_IDS,
  effectiveReport,
  FRESH_LIMIT_MS,
  nextExpiry,
  parseDiagnosticsReport,
  retryAfterSeconds,
  summarizeHealth,
} from "./health";
import {
  DEFAULT_PREFERENCES,
  LEGACY_THEME_KEY,
  PREFERENCES_KEY,
  THEME_SCRIPT,
  parsePreferences,
  readStoredPreferences,
  writeStoredPreferences,
} from "./settings";

afterEach(() => {
  localStorage.clear();
  document.documentElement.classList.remove("dark");
});

test("refresh interval accepts whole seconds from 15 to 3600 only", () => {
  for (const ok of [15, 60, 3600]) expect(parsePreferences({ refreshInterval: ok }).refreshInterval).toBe(ok);
  for (const bad of [14, 3601, 60.5, "60", Number.NaN, -1]) {
    expect(parsePreferences({ refreshInterval: bad }, { ...DEFAULT_PREFERENCES, refreshInterval: 30 }).refreshInterval).toBe(30);
  }
});

test("invalid stored values fall back field by field", () => {
  const parsed = parsePreferences({ theme: "blue", language: "fr", market: "US", autoRefresh: "yes", refreshInterval: 20 });
  expect(parsed).toEqual({ ...DEFAULT_PREFERENCES, refreshInterval: 20 });
});

test("the legacy theme key is migrated and removed after a successful save", () => {
  localStorage.setItem(LEGACY_THEME_KEY, "dark");
  const loaded = readStoredPreferences(localStorage);
  expect(loaded.theme).toBe("dark");

  expect(writeStoredPreferences(localStorage, loaded)).toBe(true);
  expect(localStorage.getItem(LEGACY_THEME_KEY)).toBeNull();
  expect(JSON.parse(localStorage.getItem(PREFERENCES_KEY) ?? "null").theme).toBe("dark");
});

test("corrupt JSON and blocked storage fall back to defaults without throwing", () => {
  localStorage.setItem(PREFERENCES_KEY, "{not json");
  expect(readStoredPreferences(localStorage)).toEqual(DEFAULT_PREFERENCES);

  const blocked = {
    getItem: () => { throw new Error("denied"); },
    setItem: () => { throw new Error("quota"); },
    removeItem: () => undefined,
  } as unknown as Storage;
  expect(readStoredPreferences(blocked)).toEqual(DEFAULT_PREFERENCES);
  expect(writeStoredPreferences(blocked, DEFAULT_PREFERENCES)).toBe(false);
});

test("the no-flash script applies the stored theme before React runs", () => {
  localStorage.setItem(PREFERENCES_KEY, JSON.stringify({ theme: "dark" }));
  new Function(THEME_SCRIPT)();
  expect(document.documentElement.classList.contains("dark")).toBe(true);

  localStorage.setItem(PREFERENCES_KEY, JSON.stringify({ theme: "light" }));
  new Function(THEME_SCRIPT)();
  expect(document.documentElement.classList.contains("dark")).toBe(false);
});

test("the no-flash script ignores an invalid theme and reads the legacy key", () => {
  localStorage.setItem(PREFERENCES_KEY, JSON.stringify({ theme: "blue" }));
  localStorage.setItem(LEGACY_THEME_KEY, "dark");
  new Function(THEME_SCRIPT)();
  expect(document.documentElement.classList.contains("dark")).toBe(true);
});

test("a 429 without a usable Retry-After waits at least 60 seconds", () => {
  const now = Date.parse("2026-12-13T12:00:00.000Z");
  expect(retryAfterSeconds(null, now)).toBe(60);
  expect(retryAfterSeconds("soon", now)).toBe(60);
  expect(retryAfterSeconds("0", now)).toBe(60);
  expect(retryAfterSeconds("42", now)).toBe(42);
  expect(retryAfterSeconds("99999", now)).toBe(99999);
  expect(retryAfterSeconds("4000", now)).toBe(4000);
  expect(retryAfterSeconds("9999999999", now)).toBe(9_999_999_999);
  expect(retryAfterSeconds("00000000000000000000000042", now)).toBe(42);
  expect(retryAfterSeconds("99999999999999999999999999999", now)).toBe(Infinity);
  expect(retryAfterSeconds("Sun, 13 Dec 2026 12:00:00 GMT", now)).toBe(60);
  const far = Date.parse("Sat, 01 Jan 2200 00:00:00 GMT");
  expect(retryAfterSeconds("Sat, 01 Jan 2200 00:00:00 GMT", now)).toBe(Math.ceil((far - now) / 1000));
  expect(retryAfterSeconds("Sat, 01 Jan 9999 00:00:00 GMT", now)).toBe(Math.ceil((Date.parse("Sat, 01 Jan 9999 00:00:00 GMT") - now) / 1000));
  expect(retryAfterSeconds("Sun, 13 Dec 2026 12:01:30 GMT", now)).toBe(90);
  expect(retryAfterSeconds("Sun, 13 Dec 2026 11:00:00 GMT", now)).toBe(60);
});

test("a 409 is busy, never a rate limit, and a 503 is configuration", () => {
  expect(classifyStatus(409)).toBe("busy");
  expect(classifyStatus(429)).toBe("rate_limited");
  expect(classifyStatus(503)).toBe("configuration");
  expect(classifyStatus(500)).toBe("server");
});

const check = (id: string, status: string, extra: Record<string, unknown> = {}) => ({
  id, status, checked_at: "2026-12-13T11:59:00.000Z", latency_ms: 1, description: "fixed", verification_method: "fake", stale: false, ...extra,
});
const body = (checks: unknown[], generated = "2026-12-13T11:59:00.000Z") => ({ generated_at: generated, overall_status: "healthy", checks });

test("a malformed report is rejected as a whole, and text is cleaned", () => {
  expect(parseDiagnosticsReport({ detail: "raw backend text" })).toBeNull();
  expect(parseDiagnosticsReport(body([check("Bad ID!", "healthy")]))).toBeNull();
  expect(parseDiagnosticsReport(body([check("ok_id", "exploded")]))).toBeNull();
  expect(parseDiagnosticsReport(body([check("ok_id", "healthy", { latency_ms: "1" })]))).toBeNull();
  expect(parseDiagnosticsReport(body([check("a", "healthy"), { id: "b" }]))).toBeNull();

  const clean = parseDiagnosticsReport(body([check("ok_id", "healthy", { description: "a\u0000b\u0007c" })]));
  expect(clean?.checks[0].description).toBe("abc");
  expect(Object.keys(clean?.checks[0] ?? {}).sort()).toEqual(
    ["checked_at", "description", "id", "latency_ms", "stale", "status", "verification_method"],
  );
});

const RECEIVED = Date.parse("2026-12-13T12:00:00.000Z");
const iso = (ms: number) => new Date(ms).toISOString();
const freshReport = (generatedMs: number, checkedMs = generatedMs) =>
  parseDiagnosticsReport(body(EXPECTED_CHECK_IDS.map((id) => check(id, "healthy", { checked_at: iso(checkedMs) })), iso(generatedMs)));
const labelAt = (report: ReturnType<typeof freshReport>, now: number, refreshError: string | null = null) => {
  if (!report) throw new Error("fixture invalid");
  const effective = effectiveReport({ report, receivedAt: RECEIVED, refreshError, now });
  return summarizeHealth({ effective, loading: false, refreshError }).label;
};

test("a report is current one millisecond before the limit and unknown exactly at it", () => {
  const report = freshReport(RECEIVED);
  expect(labelAt(report, RECEIVED + FRESH_LIMIT_MS - 1)).toBe("Healthy");
  expect(labelAt(report, RECEIVED + FRESH_LIMIT_MS)).toBe("Status unknown");
});

test("a healthy check is unknown exactly at its deep TTL, even when the report itself is fresh", () => {
  const report = freshReport(RECEIVED, RECEIVED - DEEP_TTL_MS);
  expect(labelAt(report, RECEIVED)).toBe("Status unknown");
  const younger = freshReport(RECEIVED, RECEIVED - DEEP_TTL_MS + 1);
  expect(labelAt(younger, RECEIVED)).toBe("Healthy");
});

test("the next expiry is exact, not rounded to the clock tick", () => {
  // Generated 10 s before it arrived, so the report expires 290 s after receipt: not on a 15 s tick.
  const report = freshReport(RECEIVED - 10_000);
  if (!report) throw new Error("fixture invalid");
  const expiry = RECEIVED + FRESH_LIMIT_MS - 10_000;
  expect(nextExpiry(report, RECEIVED, expiry - 1)).toBe(expiry);
  expect(labelAt(report, expiry - 1)).toBe("Healthy");
  expect(labelAt(report, expiry)).toBe("Status unknown");
  expect(nextExpiry(report, RECEIVED, expiry)).toBeNull();
});

test("a failed refresh turns healthy checks unknown in the shared report, not only the label", () => {
  const report = freshReport(RECEIVED);
  if (!report) throw new Error("fixture invalid");
  const failed = effectiveReport({ report, receivedAt: RECEIVED, refreshError: "Cannot reach the ScopePilot server.", now: RECEIVED });
  expect(failed?.report.overall_status).toBe("unknown");
  expect(failed?.report.checks[0].status).toBe("unknown");
  expect(labelAt(report, RECEIVED, "Cannot reach the ScopePilot server.")).toBe("Status unknown");
});

test("a partial report is never aggregated as healthy: each absent expected check is unknown", () => {
  const partial = body([check("fastapi_backend", "healthy", { checked_at: iso(RECEIVED) })], iso(RECEIVED));
  const effective = effectiveReport({ report: parseDiagnosticsReport(partial), receivedAt: RECEIVED, refreshError: null, now: RECEIVED });
  if (!effective) throw new Error("fixture invalid");

  expect(effective.missing).toEqual(EXPECTED_CHECK_IDS.filter((id) => id !== "fastapi_backend"));
  expect(effective.report.overall_status).toBe("unknown");
  const placeholder = effective.report.checks.find((item) => item.id === "frontend_vercel");
  expect(placeholder).toMatchObject({ status: "unknown", checked_at: null, verification_method: "missing_from_report" });
  expect(summarizeHealth({ effective, loading: false, refreshError: null }).label).toBe("Status unknown");
});

test("a complete report of healthy checks is still healthy, so the partial case is not a blanket downgrade", () => {
  const full = body(EXPECTED_CHECK_IDS.map((id) => check(id, "healthy", { checked_at: iso(RECEIVED) })), iso(RECEIVED));
  const effective = effectiveReport({ report: parseDiagnosticsReport(full), receivedAt: RECEIVED, refreshError: null, now: RECEIVED });
  if (!effective) throw new Error("fixture invalid");

  expect(effective.missing).toEqual([]);
  expect(summarizeHealth({ effective, loading: false, refreshError: null }).label).toBe("Healthy");
});


