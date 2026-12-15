"use client";

import Link from "next/link";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { useSettings } from "@/components/settings-context";
import { ErrorNote } from "@/components/ui";
import type { CheckRecord, CheckStatus, DiagnosticsReport } from "@/lib/diagnostics";
import { shortDate } from "@/lib/format";

type Settings = ReturnType<typeof useSettings>;
type Preferences = Settings["preferences"];
type HistoryEntry = Settings["history"][number];

const THEMES = [
  { value: "light", label: "Light" },
  { value: "dark", label: "Dark" },
  { value: "system", label: "Use device setting" },
] as const;
const LANGUAGES = [{ value: "en", label: "English" }, { value: "no", label: "Norsk" }] as const;
const MARKETS = [{ value: "ES-IT", label: "ES-IT" }, { value: "NO-UK", label: "NO-UK" }] as const;
const MIN_INTERVAL_SECONDS = 15;
const MAX_INTERVAL_SECONDS = 3600;

// Fixed display catalogue of the checks the backend reports (backend/scopepilot/diagnostics.py).
// It only names checks; it never supplies a status, a time or an inventory.
type Group = "runtime" | "ai" | "integration" | "planned";
const CATALOGUE: { id: string; label: string; group: Group }[] = [
  { id: "frontend_vercel", label: "Frontend runtime", group: "runtime" },
  { id: "fastapi_backend", label: "Backend API process", group: "runtime" },
  { id: "azure_container_apps", label: "Backend container hosting", group: "runtime" },
  { id: "azure_container_registry", label: "Container registry", group: "runtime" },
  { id: "docker_runtime_image_metadata", label: "Runtime image metadata", group: "runtime" },
  { id: "microsoft_foundry", label: "Microsoft Foundry project access", group: "ai" },
  { id: "foundry_agents_model_deployment", label: "Agent metadata and chat model deployment", group: "ai" },
  { id: "managed_identity", label: "Managed identity token", group: "integration" },
  { id: "azure_ai_speech", label: "Azure AI Speech endpoint reachability", group: "integration" },
  { id: "application_insights", label: "Application Insights export", group: "integration" },
  { id: "azure_files_persistence", label: "Run file storage", group: "integration" },
  { id: "postgresql", label: "PostgreSQL database", group: "planned" },
];

const BADGE = "inline-block whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-semibold";
const STATUS_STYLE: Record<CheckStatus | "stale", { label: string; className: string }> = {
  healthy: { label: "Healthy", className: "bg-ok-bg text-ok" },
  degraded: { label: "Degraded", className: "bg-warn-bg text-warn" },
  unhealthy: { label: "Unhealthy", className: "bg-bad-bg text-bad" },
  unknown: { label: "Unknown", className: "bg-paper text-ink" },
  planned: { label: "Planned", className: "bg-paper text-muted" },
  // A healthy result that is stale is not current health, so it is shown as unknown.
  stale: { label: "Unknown (stale)", className: "bg-paper text-ink" },
};

const BUTTON = "min-h-11 min-w-11 px-4 py-2";
const CONTROL = "min-h-11 w-full";
const OPTION = "flex min-h-11 cursor-pointer items-center gap-3 rounded-lg border-2 border-line bg-surface px-4 py-2 text-ink has-[:checked]:border-accent has-[:checked]:bg-tint";

export function displayStatus(check?: CheckRecord): keyof typeof STATUS_STYLE {
  if (!check) return "unknown";
  if (check.stale && check.status === "healthy") return "stale";
  return check.status;
}

function clockTime(epochMillis: number): string {
  return new Date(epochMillis).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

/** Ticks once per second only while a rate limit is active, and stops at retryAt. */
function useClock(until: number | null): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (until === null || !Number.isFinite(until)) return;
    setNow(Date.now());
    const id = setInterval(() => {
      const current = Date.now();
      setNow(current);
      if (current >= until) clearInterval(id);
    }, 1000);
    return () => clearInterval(id);
  }, [until]);
  return now;
}

/** The exported JSON contains only the diagnostics report and the in-memory history, field by field. */
export type DiagnosticsExport = {
  exported_at: string;
  report: { generated_at: string; overall_status: CheckStatus; checks: CheckRecord[] } | null;
  history: HistoryEntry[];
};

export function buildDiagnosticsExport(
  report: DiagnosticsReport | null,
  history: HistoryEntry[],
  exportedAt: Date,
): DiagnosticsExport {
  return {
    exported_at: exportedAt.toISOString(),
    report: report && {
      generated_at: report.generated_at,
      overall_status: report.overall_status,
      checks: report.checks.map((check) => ({
        id: check.id,
        status: check.status,
        checked_at: check.checked_at,
        latency_ms: check.latency_ms,
        description: check.description,
        verification_method: check.verification_method,
        stale: check.stale,
      })),
    },
    history: history.map((entry) => ({ at: entry.at, kind: entry.kind, status: entry.status, message: entry.message })),
  };
}

function downloadJson(data: DiagnosticsExport) {
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `scopepilot-diagnostics-${data.exported_at.replace(/[:.]/g, "-")}.json`;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function Section({ id, title, intro, children }: { id: string; title: string; intro?: string; children: ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-heading`} className="card scroll-mt-6 grid min-w-0 gap-4">
      <h2 id={`${id}-heading`}>{title}</h2>
      {intro && <p className="help">{intro}</p>}
      {children}
    </section>
  );
}

function Field({ term, children }: { term: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-muted">{term}</dt>
      <dd className="break-words font-medium">{children}</dd>
    </div>
  );
}

function CheckCard({ label, check, reported, note }: { label: string; check?: CheckRecord; reported: boolean; note?: ReactNode }) {
  const shown = displayStatus(check);
  const style = STATUS_STYLE[shown];
  // Verification is shown as unknown when the report is inaccessible or the healthy result is stale.
  const method = !check || shown === "stale" ? "unknown" : check.verification_method;
  const freshness = !check ? "Not available" : check.status === "planned" ? "Not applicable" : check.stale ? "Stale" : "Current";

  return (
    <li className="min-w-0 rounded-xl border border-line p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h3 className="min-w-0 break-words text-base">{label}</h3>
        <span className={`${BADGE} ${style.className}`}>{style.label}</span>
      </div>
      {check ? (
        <p className="help mt-1 break-words">{check.description}</p>
      ) : (
        <p className="help mt-1">{reported ? "This check is not in the latest report." : "No report is available for this check."}</p>
      )}
      <dl className="mt-3 grid grid-cols-1 gap-x-4 gap-y-3 text-sm sm:grid-cols-2">
        <Field term="Last checked">
          {check?.checked_at ? <time dateTime={check.checked_at}>{shortDate(check.checked_at)}</time> : "Not available"}
        </Field>
        <Field term="Latency">{check?.latency_ms != null ? `${check.latency_ms} ms` : "Not available"}</Field>
        <Field term="Freshness">{freshness}</Field>
        <Field term="Verification method"><code className="break-all">{method}</code></Field>
      </dl>
      {note}
    </li>
  );
}

function checkItems(report: DiagnosticsReport | null, group: Group) {
  return CATALOGUE.filter((entry) => entry.group === group).map((entry) => ({
    ...entry,
    check: report?.checks.find((check) => check.id === entry.id),
  }));
}

// True only while the first report is loading: grids then show a loading placeholder, not unknown checks.
const PendingContext = createContext(false);

function ChecksGrid({ items, report }: { items: { id: string; label: string; check?: CheckRecord; note?: ReactNode }[]; report: DiagnosticsReport | null }) {
  const pending = useContext(PendingContext);
  if (pending) {
    return (
      <div aria-busy="true" className="grid gap-3">
        <p className="help">Loading checks…</p>
        <div className="skeleton h-24" aria-hidden="true" />
        <div className="skeleton h-24" aria-hidden="true" />
      </div>
    );
  }
  return (
    <ul className="grid min-w-0 grid-cols-1 gap-3 md:grid-cols-2">
      {items.map((item) => (
        <CheckCard key={item.id} label={item.label} check={item.check} reported={report !== null} note={item.note} />
      ))}
    </ul>
  );
}

function GeneralSection({ preferences, updatePreferences, preferencesError }: { preferences: Preferences; updatePreferences: Settings["updatePreferences"]; preferencesError: string | null }) {
  const [draft, setDraft] = useState(String(preferences.refreshInterval));
  useEffect(() => setDraft(String(preferences.refreshInterval)), [preferences.refreshInterval]);

  const parsed = Number(draft);
  const intervalValid = draft.trim() !== "" && Number.isInteger(parsed) && parsed >= MIN_INTERVAL_SECONDS && parsed <= MAX_INTERVAL_SECONDS;

  function changeInterval(value: string) {
    setDraft(value);
    const next = Number(value);
    if (value.trim() !== "" && Number.isInteger(next) && next >= MIN_INTERVAL_SECONDS && next <= MAX_INTERVAL_SECONDS) {
      updatePreferences({ refreshInterval: next });
    }
  }

  return (
    <Section id="general" title="General" intro="These preferences apply to this dashboard. They are saved in this browser when browser storage allows it.">
      {preferencesError && (
        <p role="status" className="rounded-md bg-warn-bg px-4 py-3 text-sm font-medium text-warn">
          Could not save preferences in this browser. Your changes apply only until the page reloads.
        </p>
      )}
      <fieldset className="grid gap-2">
        <legend className="mb-2 font-medium">Theme</legend>
        <div className="grid gap-2 sm:grid-cols-3">
          {THEMES.map((theme) => (
            <label key={theme.value} className={OPTION}>
              <input
                type="radio"
                name="theme"
                value={theme.value}
                checked={preferences.theme === theme.value}
                onChange={() => updatePreferences({ theme: theme.value })}
                className="size-5 accent-accent"
              />
              {theme.label}
            </label>
          ))}
        </div>
      </fieldset>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="grid content-start gap-1">
          <label htmlFor="language" className="font-medium">Language</label>
          <select
            id="language"
            className={CONTROL}
            value={preferences.language}
            onChange={(event) => updatePreferences({ language: event.target.value as Preferences["language"] })}
            aria-describedby="language-help"
          >
            {LANGUAGES.map((language) => <option key={language.value} value={language.value}>{language.label}</option>)}
          </select>
          <p id="language-help" className="help">Sets the language of the interview guide for new meetings. The interface itself stays in English. You can still override it for an individual meeting.</p>
        </div>

        <div className="grid content-start gap-1">
          <label htmlFor="market" className="font-medium">Market profile</label>
          <select
            id="market"
            className={CONTROL}
            value={preferences.market}
            onChange={(event) => updatePreferences({ market: event.target.value as Preferences["market"] })}
            aria-describedby="market-help"
          >
            {MARKETS.map((market) => <option key={market.value} value={market.value}>{market.label}</option>)}
          </select>
          <p id="market-help" className="help">Sets the default pricing market for new meetings. You can still change it for an individual meeting.</p>
        </div>
      </div>

      <div className="grid gap-3">
        <label className={`${OPTION} w-fit`}>
          <input
            type="checkbox"
            checked={preferences.autoRefresh}
            onChange={(event) => updatePreferences({ autoRefresh: event.target.checked })}
            className="size-5 accent-accent"
          />
          Refresh status automatically
        </label>
        <div className="grid max-w-xs gap-1">
          <label htmlFor="refresh-interval" className="font-medium">Refresh interval (seconds)</label>
          <input
            id="refresh-interval"
            type="number"
            inputMode="numeric"
            min={MIN_INTERVAL_SECONDS}
            max={MAX_INTERVAL_SECONDS}
            step={1}
            value={draft}
            disabled={!preferences.autoRefresh}
            aria-invalid={!intervalValid}
            aria-describedby={intervalValid ? "interval-help" : "interval-help interval-error"}
            onChange={(event) => changeInterval(event.target.value)}
            className={`${CONTROL} tabular-nums`}
          />
          <p id="interval-help" className="help">Between {MIN_INTERVAL_SECONDS} and {MAX_INTERVAL_SECONDS} seconds.</p>
          {!intervalValid && (
            <p id="interval-error" className="text-sm font-medium text-bad">
              Enter a whole number from {MIN_INTERVAL_SECONDS} to {MAX_INTERVAL_SECONDS}. The last valid value is kept.
            </p>
          )}
        </div>
      </div>
    </Section>
  );
}

function SystemStatusSection({ report, loading, error, refresh }: { report: DiagnosticsReport | null; loading: boolean; error: string | null; refresh: Settings["refresh"] }) {
  const pending = loading && report === null;
  const runtime = checkItems(report, "runtime");
  const known = new Set(CATALOGUE.map((entry) => entry.id));
  const other = report?.checks.filter((check) => !known.has(check.id)) ?? [];
  const overall = report ? STATUS_STYLE[report.overall_status] : STATUS_STYLE.unknown;

  return (
    <Section id="status" title="System Status" intro="Results come from the routine checks and any deep check that has run. A check is only shown as healthy when it is current. AI and integration checks are listed in their own sections below.">
      <div className="flex flex-wrap items-center gap-3">
        <span className="font-medium">Overall</span>
        {pending ? (
          <span className={`${BADGE} bg-paper text-ink`}>Loading</span>
        ) : (
          <span className={`${BADGE} ${overall.className}`}>{overall.label}</span>
        )}
        <p role="status" aria-busy={pending || undefined} className="help">
          {pending
            ? "Loading diagnostics…"
            : report
              ? <>Report generated <time dateTime={report.generated_at}>{shortDate(report.generated_at)}</time>.</>
              : "No report is loaded."}
        </p>
      </div>
      <div className="grid gap-2">
        <div>
          <button type="button" className={`secondary ${BUTTON}`} onClick={() => void refresh()} disabled={loading} aria-busy={loading} aria-describedby={error ? "refresh-error" : undefined}>
            {loading ? "Refreshing status…" : "Refresh status"}
          </button>
        </div>
        {error && <p id="refresh-error" className="text-sm font-medium text-bad">Error: {error}</p>}
      </div>
      <ChecksGrid items={[...runtime, ...other.map((check) => ({ id: check.id, label: check.description, check }))]} report={report} />
      {!report && !error && !loading && <p className="help">Refresh status to load the first report.</p>}
    </Section>
  );
}

function AiSection({ report }: { report: DiagnosticsReport | null }) {
  const items = checkItems(report, "ai").map((item) => ({
    ...item,
    note: item.id === "foundry_agents_model_deployment" ? (
      <p className="help mt-3">
        The backend reads only the first page of agents (up to 100). If more pages exist, this check is unknown, so no agent list is shown here.
        Agent inventory: unknown. Chat model name and version: unknown, because this page does not read them.
      </p>
    ) : undefined,
  }));

  return (
    <Section id="ai-agents" title="AI & Agents" intro="The design requires nine agent roles. Whether each one is deployed is not verified by this page.">
      <ChecksGrid items={items} report={report} />
      <p className="help">
        To inspect agents and model deployments, use the Microsoft Foundry portal, linked under Diagnostics & Observability.
      </p>
    </Section>
  );
}

function IntegrationsSection({ report }: { report: DiagnosticsReport | null }) {
  const planned = checkItems(report, "planned");
  return (
    <Section id="integrations" title="Integrations" intro="A check shows what the backend last observed. A check result does not prove that an integration is connected or usable. Planned integrations are listed separately and are not connected.">
      <h3 className="text-base">Hosting and runtime</h3>
      <p className="help">The same results as in System Status.</p>
      <ChecksGrid items={checkItems(report, "runtime")} report={report} />
      <h3 className="text-base">Integration checks</h3>
      <ChecksGrid items={checkItems(report, "integration")} report={report} />
      <div className="grid gap-3 border-t border-line pt-4">
        <h3 className="text-base" id="planned-heading">Planned, not connected</h3>
        <p className="help">These are not implemented yet. Nothing is connected or checked for them.</p>
        <ul className="grid gap-3" aria-labelledby="planned-heading">
          {planned.map((item) => (
            <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-dashed border-line p-4">
              <span className="min-w-0 break-words font-medium">{item.label}</span>
              <span className={`${BADGE} ${STATUS_STYLE.planned.className}`}>Planned</span>
            </li>
          ))}
        </ul>
      </div>
    </Section>
  );
}

const PORTALS = [
  { label: "Azure portal", href: "https://portal.azure.com", use: "Container hosting, registry, storage and Application Insights." },
  { label: "Microsoft Foundry portal", href: "https://ai.azure.com", use: "Agents and model deployments." },
  { label: "Vercel dashboard", href: "https://vercel.com/dashboard", use: "Frontend deployments, if the frontend is hosted on Vercel." },
];

function DiagnosticsSection({ settings }: { settings: Settings }) {
  const report = settings.effectiveReport?.report ?? null;
  const { history, deepError, deepLoading, retryAt, runDeep } = settings;
  const now = useClock(retryAt);
  const cooling = retryAt !== null && now < retryAt;
  const retryTimeKnown = retryAt !== null && Number.isFinite(retryAt) && !Number.isNaN(new Date(retryAt).getTime());
  const secondsLeft = cooling && retryTimeKnown ? Math.ceil((retryAt - now) / 1000) : 0;
  const deepMessage = deepLoading
    ? "A deep check is running. It can take up to about 10 seconds."
    : cooling && retryAt !== null
      ? retryTimeKnown
        ? `Deep check is on cooldown until ${clockTime(retryAt)}.`
        : "Deep check is on cooldown; the retry time cannot be displayed."
      : deepError
        ? "The last deep check did not complete. See the error below."
        : "Deep check available.";
  const exportDisabled = report === null && history.length === 0;

  return (
    <Section id="diagnostics" title="Diagnostics & Observability" intro="Routine checks run locally on the server. Deep checks make bounded Azure calls and may create and delete a temporary storage probe. Deep results older than 5 minutes are shown as stale.">
      <div className="grid gap-3">
        <div>
          <button type="button" className={`secondary ${BUTTON} w-full sm:w-auto`} onClick={() => void runDeep()} disabled={deepLoading || cooling} aria-busy={deepLoading} aria-describedby={deepError ? "deep-status deep-error" : "deep-status"}>
            {deepLoading ? "Running deep check…" : "Run deep check"}
          </button>
        </div>
        {/* Text changes only at state transitions, so screen readers are not told every second. */}
        <p id="deep-status" role="status" className="help">{deepMessage}</p>
        {deepError && <p id="deep-error" className="text-sm font-medium text-bad">Error: {deepError}</p>}
        {cooling && retryTimeKnown && <p className="help" aria-hidden="true">Available in {secondsLeft} s</p>}
      </div>

      <div className="grid gap-2">
        <h3 className="text-base">Recent checks in this session</h3>
        {history.length === 0 ? (
          <p className="help">No checks have run in this session.</p>
        ) : (
          <ol className="grid gap-2">
            {history.map((entry, index) => (
              <li key={`${entry.at}-${index}`} className="min-w-0 rounded-lg border border-line px-3 py-2 text-sm">
                <p className="flex flex-wrap items-center gap-x-2">
                  <time dateTime={entry.at} className="text-muted">{shortDate(entry.at)}</time>
                  <span className="font-medium">{entry.kind === "deep" ? "Deep check" : "Routine refresh"}</span>
                  <span className="font-medium">{entry.status}</span>
                </p>
                {entry.message && <p className="break-words">{entry.message}</p>}
              </li>
            ))}
          </ol>
        )}
      </div>

      <div className="grid gap-2">
        <button
          type="button"
          className={`secondary ${BUTTON} w-full sm:w-auto`}
          disabled={exportDisabled}
          onClick={() => downloadJson(buildDiagnosticsExport(report, history, new Date()))}
        >
          Export diagnostics (JSON)
        </button>
        <p className="help">The file contains the latest sanitized report and this session&apos;s check history. It contains no keys, endpoints or configuration.</p>
      </div>

      <div className="grid gap-3 border-t border-line pt-4">
        <h3 className="text-base">Management portals</h3>
        <p className="help">Use these official portals to inspect resources yourself. This page does not read them.</p>
        <ul className="grid gap-3 md:grid-cols-3">
          {PORTALS.map((portal) => (
            <li key={portal.href} className="min-w-0 rounded-xl border border-line p-4">
              <a href={portal.href} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-11 items-center font-semibold text-accent underline underline-offset-4">
                {portal.label} (opens in a new tab)
              </a>
              <p className="help mt-1">{portal.use}</p>
            </li>
          ))}
        </ul>
      </div>
    </Section>
  );
}

function SecuritySection({ report }: { report: DiagnosticsReport | null }) {
  const identity = report?.checks.find((check) => check.id === "managed_identity");
  return (
    <Section id="security" title="Security" intro="What protects this dashboard, and what this page does not verify.">
      <ul className="grid list-disc gap-3 pl-5">
        <li>The browser calls only the dashboard&apos;s own <code>/api</code> path. A server-side proxy adds the backend key, so the key is never sent to the browser.</li>
        <li>The proxy accepts requests only from configured dashboard origins.</li>
        <li>Use HTTPS for any remote access to the dashboard.</li>
        <li>The app has no user login. Keep the deployment behind an access guard, such as deployment SSO, and do not treat it as a public service.</li>
        <li>Human approval is required before a proposal is released. This page does not verify that approval gate live.</li>
        <li>Secrets belong in environment variables or Azure Key Vault. They are never shown on this page.</li>
      </ul>
      <div className="grid gap-2 rounded-xl border border-line p-4">
        <h3 className="text-base">Managed identity (read-only)</h3>
        <p className="help">
          The backend can request a token with its managed identity in a deep check. This page shows only the last recorded result and does not verify the identity live.
        </p>
        <p className="text-sm">
          Last recorded result: <span className={`${BADGE} ${STATUS_STYLE[displayStatus(identity)].className}`}>{STATUS_STYLE[displayStatus(identity)].label}</span>
          {!identity && <span className="help"> (no report is available)</span>}
        </p>
        <a href="#integrations" className="inline-flex min-h-11 items-center font-medium text-accent underline underline-offset-4">
          See the Managed identity token check under Integrations
        </a>
      </div>
      <div className="grid gap-2 rounded-xl border border-line p-4">
        <h3 className="text-base">Audit trail</h3>
        <p className="help">
          This dashboard does not keep a complete audit trail. The check history shown on this page is held in memory for this browser session and is lost on reload.
          This page cannot verify whether any audit record is complete. Use the backend and Azure logging tools for that.
        </p>
      </div>
    </Section>
  );
}

function AboutSection({ report }: { report: DiagnosticsReport | null }) {
  return (
    <Section id="about" title="About">
      <dl className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
        <Field term="Product">ScopePilot AI</Field>
        <Field term="Purpose">Internal dashboard for the meeting-to-proposal workflow.</Field>
        <Field term="Architecture">Browser, then the Next.js frontend, then a same-origin proxy, then the FastAPI backend.</Field>
        <Field term="Version">Not shown by this interface.</Field>
        <Field term="Build commit">Not shown by this interface.</Field>
        <Field term="Deployment">Not shown by this interface.</Field>
        <Field term="Last diagnostics report">{report ? shortDate(report.generated_at) : "None loaded"}</Field>
      </dl>
    </Section>
  );
}

const NAV = [
  { id: "general", label: "General" },
  { id: "status", label: "System Status" },
  { id: "ai-agents", label: "AI & Agents" },
  { id: "integrations", label: "Integrations" },
  { id: "diagnostics", label: "Diagnostics & Observability" },
  { id: "security", label: "Security" },
  { id: "about", label: "About" },
];

export function SettingsPage() {
  const settings = useSettings();
  const { preferences, updatePreferences, preferencesError, error, loading, refresh, effectiveReport } = settings;
  // Display only the effective report. The raw report is never shown, so expired or failed data cannot look current.
  const report = effectiveReport?.report ?? null;
  const reason = effectiveReport?.reason ?? null;

  return (
    <PendingContext.Provider value={loading && report === null}>
    <div className="grid min-w-0 gap-6">
      <header className="grid gap-2">
        <h1>Settings</h1>
        <p className="help">Preferences, system status and diagnostics for this dashboard.</p>
        <Link href="/settings/company-pricing" className="text-sm font-medium text-accent">Company &amp; Pricing Setup preview</Link>
      </header>

      <nav aria-label="Settings sections">
        <ul className="flex flex-wrap gap-2">
          {NAV.map((item) => (
            <li key={item.id}>
              <a href={`#${item.id}`} className="inline-flex min-h-11 items-center rounded-full border border-line bg-surface px-4 text-sm font-medium text-ink">
                {item.label}
              </a>
            </li>
          ))}
        </ul>
      </nav>

      {error && <ErrorNote>{error}</ErrorNote>}
      {report && reason === "refresh_failed" && (
        <p role="status" className="panel text-sm">
          <span className="font-semibold">Last known state.</span> The latest refresh did not complete. The statuses below are from the report generated{" "}
          <time dateTime={report.generated_at}>{shortDate(report.generated_at)}</time> and may be out of date.
        </p>
      )}
      {report && reason === "too_old" && (
        <p role="status" className="panel text-sm">
          <span className="font-semibold">Too old to show as current.</span> The report from{" "}
          <time dateTime={report.generated_at}>{shortDate(report.generated_at)}</time> is past the freshness limit, so healthy results are shown as unknown. Refresh status to check again.
        </p>
      )}

      <GeneralSection preferences={preferences} updatePreferences={updatePreferences} preferencesError={preferencesError} />
      <SystemStatusSection report={report} loading={loading} error={error} refresh={refresh} />
      <AiSection report={report} />
      <IntegrationsSection report={report} />
      <DiagnosticsSection settings={settings} />
      <SecuritySection report={report} />
      <AboutSection report={report} />
    </div>
    </PendingContext.Provider>
  );
}
