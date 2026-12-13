"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import type { DiagnosticsReport } from "@/lib/diagnostics";
import {
  DEEP_COOLDOWN_MS,
  FAILURE_MESSAGES,
  classifyStatus,
  parseDiagnosticsReport,
  retryAfterSeconds,
  RETRY_FALLBACK_SECONDS,
  summarizeHealth,
  effectiveReport,
  nextExpiry,
  type EffectiveReport,
  type HealthFailure,
  type HealthView,
} from "@/lib/health";
import {
  DEFAULT_PREFERENCES,
  getBrowserStorage,
  parsePreferences,
  readStoredPreferences,
  resolveDark,
  writeStoredPreferences,
  type Preferences,
} from "@/lib/settings";

export type HistoryEntry = {
  at: string;
  kind: "refresh" | "deep";
  /** "ok" or a failure kind. Never a backend message. */
  status: "ok" | HealthFailure;
  message: string;
};

export type SettingsValue = {
  preferences: Preferences;
  updatePreferences: (partial: Partial<Preferences>) => void;
  history: HistoryEntry[];
  /** Fixed message when a user's preference change could not be saved in this browser. The page keeps the choice. */
  preferencesError: string | null;
  /** Fixed message from the latest routine GET only. Null after a successful refresh. */
  error: string | null;
  /** Fixed message from the latest deep check only. A deep failure never changes the health indicator. */
  deepError: string | null;
  /** The raw report, as received. Use effectiveReport for display. */
  report: DiagnosticsReport | null;
  /** Report with stale or failed results shown as unknown. Shared by Settings and the sidebar. */
  effectiveReport: EffectiveReport | null;
  loading: boolean;
  deepLoading: boolean;
  /** Epoch millis before which a deep check is not started from this page. Null when none is pending. */
  retryAt: number | null;
  refresh: () => Promise<void>;
  runDeep: () => Promise<void>;
  /** Derived health, including freshness. Use this for every health indicator. */
  health: HealthView;
  /** Whether the dark theme is applied now, after resolving "system". */
  resolvedDark: boolean;
};

const HISTORY_LIMIT = 20;
const GET_TIMEOUT_MS = 10_000;
// The backend answers deep checks within 8 s and the proxy caps requests at 10 s.
const DEEP_TIMEOUT_MS = 12_000;
const CLOCK_TICK_MS = 15_000;
/** Shown when a preference change cannot be saved. Fixed text: no storage error details are exposed. */
export const PREFERENCES_SAVE_FAILED = "Your settings could not be saved in this browser. They apply to this page only.";
/** Largest delay setTimeout accepts. Longer cooldowns are re-armed in steps, never fired early. */
const MAX_TIMEOUT_MS = 2_147_483_647;

type CallResult =
  | { ok: true; report: DiagnosticsReport; at: number }
  | { ok: false; failure: HealthFailure; retryAfter?: number };

/**
 * One same-origin request. Only the status, Retry-After and a validated body are used. Error bodies are
 * never read, so backend text cannot reach the screen.
 */
async function call(path: "/diagnostics" | "/diagnostics/deep", method: "GET" | "POST", timeoutMs: number): Promise<CallResult> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(`/api${path}`, {
      method,
      headers: { "X-ScopePilot-Client": "web" },
      cache: "no-store",
      signal: controller.signal,
    });
    if (!response.ok) {
      const failure = classifyStatus(response.status);
      if (failure === "rate_limited") {
        return { ok: false, failure, retryAfter: retryAfterSeconds(response.headers.get("retry-after"), Date.now()) };
      }
      return { ok: false, failure };
    }
    let body: unknown;
    try {
      body = await response.json();
    } catch {
      return { ok: false, failure: controller.signal.aborted ? "timeout" : "unexpected" };
    }
    const report = parseDiagnosticsReport(body);
    return report ? { ok: true, report, at: Date.now() } : { ok: false, failure: "unexpected" };
  } catch {
    return { ok: false, failure: controller.signal.aborted ? "timeout" : "network" };
  } finally {
    clearTimeout(timer);
  }
}

const SettingsContext = createContext<SettingsValue | null>(null);

/** Shared preferences and health state. Mount once, above the sidebar and the page content. */
export function SettingsProvider({ children }: { children: ReactNode }) {
  const [preferences, setPreferences] = useState<Preferences>(DEFAULT_PREFERENCES);
  const [ready, setReady] = useState(false);
  const [systemDark, setSystemDark] = useState(false);
  const [report, setReport] = useState<DiagnosticsReport | null>(null);
  const [receivedAt, setReceivedAt] = useState<number | null>(null);
  const [history, setHistory] = useState<HistoryEntry[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [deepError, setDeepError] = useState<string | null>(null);
  const [preferencesError, setPreferencesError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [deepLoading, setDeepLoading] = useState(false);
  const [retryAt, setRetryAt] = useState<number | null>(null);
  const [clock, setClock] = useState(0);

  const prefsRef = useRef(preferences);
  const refreshing = useRef<Promise<void> | null>(null);
  const deepRunning = useRef(false);
  const cooldownRef = useRef<number | null>(null);
  // Server generated_at of the report on screen. An older reply, such as a GET that overlapped a deep check, is ignored.
  const reportGenerated = useRef<number | null>(null);

  const acceptReport = useCallback((next: DiagnosticsReport, at: number): boolean => {
    const generated = Date.parse(next.generated_at);
    if (reportGenerated.current !== null && generated < reportGenerated.current) return false;
    reportGenerated.current = generated;
    setReport(next);
    setReceivedAt(at);
    setClock(at);
    return true;
  }, []);

  const record = useCallback((kind: HistoryEntry["kind"], status: HistoryEntry["status"], message: string) => {
    setHistory((old) => [{ at: new Date().toISOString(), kind, status, message }, ...old].slice(0, HISTORY_LIMIT));
  }, []);

  const setCooldown = useCallback((at: number | null) => {
    cooldownRef.current = at;
    setRetryAt(at);
  }, []);

  // Local preferences. A blocked or corrupt store falls back to defaults, and the page still works.
  useEffect(() => {
    const stored = readStoredPreferences(getBrowserStorage());
    prefsRef.current = stored;
    setPreferences(stored);
    setReady(true);
  }, []);

  // Follows the operating system's dark setting live. A blocked matchMedia leaves it light.
  useEffect(() => {
    const query = typeof window === "undefined" ? undefined : window.matchMedia?.("(prefers-color-scheme: dark)");
    if (!query) return;
    const sync = () => setSystemDark(query.matches);
    sync();
    query.addEventListener("change", sync);
    return () => query.removeEventListener("change", sync);
  }, []);

  // Applies the theme only after the stored value is known. The inline script in layout already set the
  // same class before paint, so this does not change what the user saw.
  useEffect(() => {
    if (!ready) return;
    document.documentElement.classList.toggle("dark", resolveDark(preferences.theme, systemDark));
  }, [ready, preferences.theme, systemDark]);

  // Single-flight: a second call while one is running gets the same promise, so requests never overlap.
  const refresh = useCallback((): Promise<void> => {
    if (refreshing.current) return refreshing.current;
    const attempt = (async () => {
      setLoading(true);
      const result = await call("/diagnostics", "GET", GET_TIMEOUT_MS);
      if (result.ok) {
        const accepted = acceptReport(result.report, result.at);
        if (accepted) setError(null);
        record("refresh", "ok", accepted ? "Health check completed." : "Older result ignored; a newer result is shown.");
      } else {
        setError(FAILURE_MESSAGES[result.failure]);
        record("refresh", result.failure, FAILURE_MESSAGES[result.failure]);
      }
      setLoading(false);
    })();
    refreshing.current = attempt;
    void attempt.finally(() => {
      if (refreshing.current === attempt) refreshing.current = null;
    });
    return attempt;
  }, [record]);

  // One GET when the provider mounts. Deep checks never start automatically.
  useEffect(() => {
    void refresh();
  }, [refresh]);

  const { autoRefresh, refreshInterval } = preferences;
  // Polling is a chain of timeouts, not an interval, so a slow request is never overlapped. Polling stops
  // while the document is hidden and resumes with an immediate check when it is visible again.
  useEffect(() => {
    if (!autoRefresh) return;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let active = true;
    const schedule = () => {
      clearTimeout(timer);
      if (!active || document.visibilityState === "hidden") return;
      timer = setTimeout(tick, refreshInterval * 1000);
    };
    const tick = () => {
      void refresh().finally(schedule);
    };
    const onVisibility = () => {
      if (document.visibilityState === "hidden") {
        clearTimeout(timer);
        return;
      }
      void refresh().finally(schedule);
    };
    document.addEventListener("visibilitychange", onVisibility);
    schedule();
    return () => {
      active = false;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [autoRefresh, refreshInterval, refresh]);

  // Keeps freshness honest when polling is off or the tab is idle: the health view re-reads the clock.
  useEffect(() => {
    if (receivedAt === null) return;
    const timer = setInterval(() => setClock(Date.now()), CLOCK_TICK_MS);
    return () => clearInterval(timer);
  }, [receivedAt]);

  // Wakes the view at the exact next expiry, so a healthy result never shows as current after its limit.
  // Long delays are re-armed in steps: a step may fire early, but only re-checks the clock, never extends.
  useEffect(() => {
    if (!report || receivedAt === null || error) return;
    const expiry = nextExpiry(report, receivedAt, clock);
    if (expiry === null) return;
    const timer = setTimeout(() => setClock(Date.now()), Math.min(Math.max(0, expiry - Date.now()), MAX_TIMEOUT_MS));
    return () => clearTimeout(timer);
  }, [report, receivedAt, error, clock]);

  useEffect(() => {
    if (retryAt === null) return;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const arm = () => {
      const remaining = retryAt - Date.now();
      if (remaining <= 0) {
        if (cooldownRef.current === retryAt) setCooldown(null);
        return;
      }
      timer = setTimeout(arm, Math.min(remaining, MAX_TIMEOUT_MS));
    };
    arm();
    return () => clearTimeout(timer);
  }, [retryAt, setCooldown]);

  const runDeep = useCallback(async (): Promise<void> => {
    if (deepRunning.current) return;
    const started = Date.now();
    if (cooldownRef.current !== null && started < cooldownRef.current) {
      // Answered locally: no request is sent while the cooldown lasts.
      setDeepError(FAILURE_MESSAGES.rate_limited);
      record("deep", "rate_limited", FAILURE_MESSAGES.rate_limited);
      return;
    }
    deepRunning.current = true;
    setDeepLoading(true);
    try {
      const result = await call("/diagnostics/deep", "POST", DEEP_TIMEOUT_MS);
      if (result.ok) {
        // A deep reply is a fresh report too, so it may clear a routine error. An older reply is ignored.
        if (acceptReport(result.report, result.at)) setError(null);
        setDeepError(null);
        // Counted from the start of the request, so the cooldown is never shorter than 60 s.
        setCooldown(started + DEEP_COOLDOWN_MS);
        record("deep", "ok", "Deep check completed.");
      } else {
        setDeepError(FAILURE_MESSAGES[result.failure]);
        // A 409 has no Retry-After and may mean the check is still running. No cooldown is assumed.
        if (result.failure === "rate_limited") {
          setCooldown(Date.now() + (result.retryAfter ?? RETRY_FALLBACK_SECONDS) * 1000);
        }
        record("deep", result.failure, FAILURE_MESSAGES[result.failure]);
      }
    } finally {
      deepRunning.current = false;
      setDeepLoading(false);
    }
  }, [record, setCooldown]);

  const updatePreferences = useCallback((partial: Partial<Preferences>) => {
    const next = parsePreferences({ ...prefsRef.current, ...partial }, prefsRef.current);
    prefsRef.current = next;
    setPreferences(next);
    // The choice stays for this page view even when the browser refuses the save. The message is fixed text.
    const saved = writeStoredPreferences(getBrowserStorage(), next);
    setPreferencesError(saved ? null : PREFERENCES_SAVE_FAILED);
  }, []);

  const effective = useMemo(
    () => effectiveReport({ report, receivedAt, refreshError: error, now: clock }),
    [report, receivedAt, error, clock],
  );
  const health = useMemo(
    () => summarizeHealth({ effective, loading, refreshError: error }),
    [effective, loading, error],
  );

  const value = useMemo<SettingsValue>(
    () => ({
      preferences,
      updatePreferences,
      report,
      effectiveReport: effective,
      history,
      error,
      deepError,
      preferencesError,
      loading,
      deepLoading,
      retryAt,
      refresh,
      runDeep,
      health,
      resolvedDark: resolveDark(preferences.theme, systemDark),
    }),
    [preferences, updatePreferences, report, effective, history, error, deepError, preferencesError, loading, deepLoading, retryAt, refresh, runDeep, health, systemDark],
  );

  return <SettingsContext.Provider value={value}>{children}</SettingsContext.Provider>;
}

export function useSettings(): SettingsValue {
  const value = useContext(SettingsContext);
  if (!value) throw new Error("useSettings must be used inside SettingsProvider.");
  return value;
}
