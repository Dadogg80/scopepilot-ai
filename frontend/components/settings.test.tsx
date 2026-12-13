import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { buildDiagnosticsExport, SettingsPage } from "@/components/settings";
import { useSettings } from "@/components/settings-context";
import type { CheckRecord, DiagnosticsReport } from "@/lib/diagnostics";

vi.mock("@/components/settings-context", () => ({ useSettings: vi.fn() }));

const NOW = new Date("2026-12-13T21:00:00.000Z").getTime();
const check = (id: string, patch: Partial<CheckRecord> = {}): CheckRecord => ({
  id, status: "unknown", checked_at: null, latency_ms: null, description: "fixed description",
  verification_method: "fixed_method", stale: false, ...patch,
});
const report: DiagnosticsReport = {
  generated_at: "2026-12-13T20:59:00.000Z",
  overall_status: "unknown",
  checks: [
    check("frontend_vercel", { status: "healthy", checked_at: "2026-12-13T20:59:00.000Z", latency_ms: 4, verification_method: "proxy_request_observed" }),
    check("azure_ai_speech", { status: "healthy", checked_at: "2026-12-13T20:00:00.000Z", latency_ms: 120, verification_method: "https_reachability_only", stale: true }),
    check("foundry_agents_model_deployment", { status: "unknown", verification_method: "agent_list_truncated" }),
    check("postgresql", { status: "planned", verification_method: "not_implemented" }),
  ],
};

function withDefaults(patch: Partial<ReturnType<typeof useSettings>> = {}): ReturnType<typeof useSettings> {
  return {
    preferences: { theme: "system", language: "en", market: "ES-IT", autoRefresh: true, refreshInterval: 60 },
    updatePreferences: vi.fn(),
    report,
    history: [],
    error: null,
    deepError: null,
    preferencesError: null,
    loading: false,
    deepLoading: false,
    retryAt: null,
    refresh: vi.fn(async () => {}),
    runDeep: vi.fn(async () => {}),
    ...patch,
  } as ReturnType<typeof useSettings>;
}

// The mock mirrors the provider: pages read effectiveReport, never the raw report.
function settings(patch: Partial<ReturnType<typeof useSettings>> = {}): ReturnType<typeof useSettings> {
  const value = withDefaults(patch);
  const effective = "effectiveReport" in patch
    ? patch.effectiveReport
    : value.report ? { report: value.report, current: true, reason: "current" as const, missing: [] } : null;
  return { ...value, effectiveReport: effective ?? null } as ReturnType<typeof useSettings>;
}

function renderWith(value: ReturnType<typeof useSettings>) {
  vi.mocked(useSettings).mockReturnValue(value);
  return render(<SettingsPage />);
}

beforeEach(() => {
  vi.useFakeTimers({ now: NOW, toFake: ["Date", "setInterval", "clearInterval", "setTimeout", "clearTimeout"] });
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.clearAllMocks();
});

test("every settings section is present and reachable from the navigation", () => {
  renderWith(settings());
  for (const name of ["General", "System Status", "AI & Agents", "Integrations", "Diagnostics & Observability", "Security", "About"]) {
    expect(screen.getByRole("heading", { name })).toBeTruthy();
  }
  const nav = screen.getByRole("navigation", { name: "Settings sections" });
  expect(within(nav).getAllByRole("link")).toHaveLength(7);
});

test("a stale healthy result is shown as Unknown (stale) with verification unknown", () => {
  renderWith(settings());
  const card = screen.getByRole("heading", { name: "Azure AI Speech endpoint reachability" }).closest("li")!;
  expect(within(card).getByText("Unknown (stale)")).toBeTruthy();
  expect(within(card).getByText("unknown")).toBeTruthy();
  expect(within(card).queryByText("https_reachability_only")).toBeNull();
});

test("a current healthy result shows its method and the status as text", () => {
  renderWith(settings());
  const card = screen.getAllByRole("heading", { name: "Frontend runtime" })[0].closest("li")!;
  expect(within(card).getByText("Healthy")).toBeTruthy();
  expect(within(card).getByText("proxy_request_observed")).toBeTruthy();
});

test("without a report, checks show unknown verification and the failure is stated", () => {
  renderWith(settings({ report: null, error: "Cannot reach the local ScopePilot server.", refresh: vi.fn(async () => {}) }));
  expect(screen.getByRole("alert").textContent).toContain("Cannot reach the local ScopePilot server.");
  const card = screen.getAllByRole("heading", { name: "Frontend runtime" })[0].closest("li")!;
  expect(within(card).getByText("No report is available for this check.")).toBeTruthy();
  expect(within(card).getByText("unknown")).toBeTruthy();
  expect(screen.queryByText(/Last known state/)).toBeNull();
});

test("after a failed refresh the last known report is labelled as such", () => {
  renderWith(settings({
    error: "Request failed (HTTP 502)",
    effectiveReport: { report, current: false, reason: "refresh_failed", missing: [] },
  }));
  expect(screen.getByText(/Last known state/).closest("p")!.getAttribute("role")).toBe("status");
});

test("an expired report is labelled too old, and its healthy checks are shown as unknown", () => {
  const expired = {
    report: {
      ...report,
      overall_status: "unknown" as const,
      checks: [check("frontend_vercel", { status: "unknown", checked_at: report.checks[0].checked_at, latency_ms: 4, verification_method: "proxy_request_observed", stale: true })],
    },
    current: false,
    reason: "too_old" as const,
    missing: [],
  };
  renderWith(settings({ effectiveReport: expired }));
  expect(screen.getByText(/Too old to show as current/).closest("p")!.getAttribute("role")).toBe("status");
  const card = screen.getAllByRole("heading", { name: "Frontend runtime" })[0].closest("li")!;
  expect(within(card).getByText("Unknown")).toBeTruthy();
  expect(within(card).getByText("Stale")).toBeTruthy();
  expect(within(card).queryByText("Healthy")).toBeNull();
});

test("the export uses the effective report, so an expired healthy check is exported as unknown", async () => {
  const createObjectURL = vi.fn((_blob: Blob) => "blob:test");
  URL.createObjectURL = createObjectURL;
  URL.revokeObjectURL = vi.fn();
  const expired = {
    report: { ...report, overall_status: "unknown" as const, checks: [check("frontend_vercel", { status: "unknown", stale: true })] },
    current: false,
    reason: "too_old" as const,
    missing: [],
  };
  renderWith(settings({ effectiveReport: expired, history: [] }));
  fireEvent.click(screen.getByRole("button", { name: "Export diagnostics (JSON)" }));
  const blob = createObjectURL.mock.calls[0][0];
  const text = await new Promise<string>((resolve) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.readAsText(blob);
  });
  const exported = JSON.parse(text);
  expect(exported.report.overall_status).toBe("unknown");
  expect(exported.report.checks[0].status).toBe("unknown");
  expect(exported.report.checks[0].stale).toBe(true);
});

test("a failed preference save says changes apply only until reload, without claiming storage", () => {
  renderWith(settings({ preferencesError: "storage denied" }));
  const note = screen.getByText(/Could not save preferences in this browser/);
  expect(note.getAttribute("role")).toBe("status");
  expect(note.textContent).toContain("apply only until the page reloads");
  const general = screen.getByRole("region", { name: "General" });
  expect(general.textContent).toContain("when browser storage allows it");
  expect(document.body.textContent).not.toContain("storage denied");
});

test("no preference note is shown when the save succeeded", () => {
  renderWith(settings());
  expect(screen.queryByText(/Could not save preferences/)).toBeNull();
});

test("planned integrations are listed apart from checked integrations", () => {
  renderWith(settings());
  const planned = screen.getByRole("heading", { name: "Planned, not connected" }).closest("div")!;
  expect(within(planned).getByText("PostgreSQL database")).toBeTruthy();
  expect(within(planned).queryByText("Managed identity token")).toBeNull();
  expect(screen.getByRole("heading", { name: "Integration checks" })).toBeTruthy();
  const integrations = screen.getByRole("region", { name: "Integrations" });
  expect(integrations.textContent).toContain("A check result does not prove that an integration is connected or usable.");
  expect(within(integrations).getByRole("heading", { name: "Frontend runtime" })).toBeTruthy();
  expect(within(integrations).queryByRole("heading", { name: "Planned, not connected" })).toBeTruthy();
});

test("language and market help state what they set, not the interface language", () => {
  renderWith(settings());
  expect(document.getElementById("language-help")!.textContent).toContain("interview guide for new meetings");
  expect(document.getElementById("language-help")!.textContent).toContain("interface itself stays in English");
  expect(document.getElementById("market-help")!.textContent).toContain("default pricing market for new meetings");
});

test("agent inventory is not invented and the truncated check is explained", () => {
  renderWith(settings());
  const section = screen.getByRole("region", { name: "AI & Agents" });
  expect(section.textContent).toContain("Agent inventory: unknown");
  expect(section.textContent).not.toMatch(/orchestrator-agent|meeting-intelligence-agent/);
});

test("the deep check is disabled while running and says so in text", () => {
  renderWith(settings({ deepLoading: true }));
  const button = screen.getByRole("button", { name: "Running deep check…" });
  expect((button as HTMLButtonElement).disabled).toBe(true);
  expect(document.getElementById("deep-status")!.textContent).toContain("A deep check is running");
});

test("the rate limit disables the deep check, shows the time, and re-enables it at retryAt", () => {
  const retryAt = NOW + 5000;
  renderWith(settings({ retryAt }));
  const button = screen.getByRole("button", { name: "Run deep check" }) as HTMLButtonElement;
  expect(button.disabled).toBe(true);
  expect(document.getElementById("deep-status")!.textContent).toContain("on cooldown until");
  expect(screen.getByText("Available in 5 s", { selector: "[aria-hidden='true']" })).toBeTruthy();

  act(() => { vi.advanceTimersByTime(2000); });
  expect(screen.getByText("Available in 3 s", { selector: "[aria-hidden='true']" })).toBeTruthy();
  expect((screen.getByRole("button", { name: "Run deep check" }) as HTMLButtonElement).disabled).toBe(true);

  act(() => { vi.advanceTimersByTime(3000); });
  expect((screen.getByRole("button", { name: "Run deep check" }) as HTMLButtonElement).disabled).toBe(false);
  expect(document.getElementById("deep-status")!.textContent).toBe("Deep check available.");
});

test("the countdown is not announced: the live region text stays the same each second", () => {
  renderWith(settings({ retryAt: NOW + 5000 }));
  const live = document.getElementById("deep-status")!;
  const before = live.textContent;
  act(() => { vi.advanceTimersByTime(1000); });
  expect(document.getElementById("deep-status")!.textContent).toBe(before);
  expect(live.getAttribute("aria-live")).toBeNull();
});

test("an unrepresentable retry time keeps deep checks disabled without an invalid date", () => {
  renderWith(settings({ retryAt: Infinity }));
  expect((screen.getByRole("button", { name: "Run deep check" }) as HTMLButtonElement).disabled).toBe(true);
  expect(document.getElementById("deep-status")!.textContent).toContain("retry time cannot be displayed");
  expect(screen.queryByText(/Available in Infinity/)).toBeNull();
});

test("refresh interval rejects out-of-range values and keeps the last valid one", () => {
  const value = settings();
  renderWith(value);
  const input = screen.getByLabelText("Refresh interval (seconds)") as HTMLInputElement;

  fireEvent.change(input, { target: { value: "5" } });
  expect(input.getAttribute("aria-invalid")).toBe("true");
  expect(screen.getByText(/The last valid value is kept/)).toBeTruthy();
  expect(value.updatePreferences).not.toHaveBeenCalled();

  fireEvent.change(input, { target: { value: "120" } });
  expect(input.getAttribute("aria-invalid")).toBe("false");
  expect(value.updatePreferences).toHaveBeenCalledWith({ refreshInterval: 120 });
});

test("theme, language, market and auto-refresh call the shared provider", () => {
  const value = settings();
  renderWith(value);
  fireEvent.click(screen.getByLabelText("Dark"));
  expect(value.updatePreferences).toHaveBeenLastCalledWith({ theme: "dark" });
  fireEvent.change(screen.getByLabelText("Language"), { target: { value: "no" } });
  expect(value.updatePreferences).toHaveBeenLastCalledWith({ language: "no" });
  fireEvent.change(screen.getByLabelText("Market profile"), { target: { value: "NO-UK" } });
  expect(value.updatePreferences).toHaveBeenLastCalledWith({ market: "NO-UK" });
  fireEvent.click(screen.getByLabelText("Refresh status automatically"));
  expect(value.updatePreferences).toHaveBeenLastCalledWith({ autoRefresh: false });
});

test("portal links are generic official portals and open in a new tab safely", () => {
  renderWith(settings());
  const links = screen.getAllByRole("link", { name: /opens in a new tab/ });
  expect(links.map((link) => link.getAttribute("href"))).toEqual([
    "https://portal.azure.com", "https://ai.azure.com", "https://vercel.com/dashboard",
  ]);
  for (const link of links) expect(link.getAttribute("rel")).toBe("noopener noreferrer");
});

test("the export keeps only the sanitized report fields and the history fields", () => {
  const leaky = { ...report, endpoint: "https://example.invalid", checks: [{ ...report.checks[0], hostname: "x" }] } as unknown as DiagnosticsReport;
  const history = [{ at: "2026-12-13T20:59:00.000Z", kind: "deep" as const, status: "ok", message: "done", extra: "secret" }] as never[];
  const exported = buildDiagnosticsExport(leaky, history, new Date(NOW));
  const json = JSON.stringify(exported);

  expect(Object.keys(exported).sort()).toEqual(["exported_at", "history", "report"]);
  expect(Object.keys(exported.report!).sort()).toEqual(["checks", "generated_at", "overall_status"]);
  expect(Object.keys(exported.report!.checks[0]).sort()).toEqual(
    ["checked_at", "description", "id", "latency_ms", "stale", "status", "verification_method"],
  );
  expect(Object.keys(exported.history[0]).sort()).toEqual(["at", "kind", "message", "status"]);
  expect(json).not.toMatch(/example\.invalid|hostname|secret|endpoint/);
});

test("the security text does not show keys or configuration values", () => {
  renderWith(settings());
  const section = screen.getByRole("region", { name: "Security" });
  expect(section.textContent).toContain("Human approval is required");
  expect(section.textContent).toContain("does not verify that approval gate live");
  expect(section.textContent).not.toMatch(/SCOPEPILOT_API_KEY|[A-Za-z0-9]{32,}/);
});

test("managed identity is read-only, never claimed verified, and tied to its check", () => {
  renderWith(settings());
  const section = screen.getByRole("region", { name: "Security" });
  expect(section.textContent).toContain("does not verify the identity live");
  expect(section.textContent).toContain("Last recorded result: Unknown");
  expect(within(section).getByRole("link", { name: /Managed identity token check/ }).getAttribute("href")).toBe("#integrations");
});

test("the first load shows a loading status, not a grid of unknown checks", () => {
  renderWith(settings({ report: null, loading: true }));
  expect(screen.getByText("Loading diagnostics…").getAttribute("aria-busy")).toBe("true");
  expect(screen.queryByRole("heading", { name: "Frontend runtime" })).toBeNull();
  expect(screen.queryByText("No report is available for this check.")).toBeNull();
});

test("a routine refresh error is shown near refresh and at the top, with one alert", () => {
  renderWith(settings({ error: "Request failed (HTTP 502)" }));
  expect(screen.getAllByRole("alert")).toHaveLength(1);
  expect(screen.getByText("Error: Request failed (HTTP 502)", { selector: "#refresh-error" })).toBeTruthy();
  expect(document.getElementById("deep-error")).toBeNull();
});

test("a deep check error is shown only by the deep check, not as a global refresh failure", () => {
  renderWith(settings({ deepError: "Deep check failed: Foundry metadata read was forbidden." }));
  expect(screen.queryByRole("alert")).toBeNull();
  expect(screen.getByText("Error: Deep check failed: Foundry metadata read was forbidden.", { selector: "#deep-error" })).toBeTruthy();
  expect(document.getElementById("refresh-error")).toBeNull();
  expect(screen.queryByText(/Last known state/)).toBeNull();
  expect(document.getElementById("deep-status")!.textContent).toBe("The last deep check did not complete. See the error below.");
});

test("a 429 deep rate limit does not claim that a GET or refresh failed", () => {
  const retryAt = NOW + 60000;
  renderWith(settings({ deepError: "Wait before starting another deep check.", retryAt }));
  const button = screen.getByRole("button", { name: "Run deep check" }) as HTMLButtonElement;
  expect(button.disabled).toBe(true);
  expect(screen.queryByRole("alert")).toBeNull();
  expect(screen.queryByText(/Last known state/)).toBeNull();
  expect(document.getElementById("refresh-error")).toBeNull();
  const page = document.body.textContent ?? "";
  expect(page).not.toMatch(/\bGET\b/);
  expect(page).not.toMatch(/refresh (failed|did not complete)|Status request failed/i);
  expect(document.getElementById("deep-error")!.textContent).toBe("Error: Wait before starting another deep check.");
});

test("System Status says AI and integration checks are in their own sections", () => {
  renderWith(settings());
  const status = screen.getByRole("region", { name: "System Status" });
  expect(status.textContent).toContain("AI and integration checks are listed in their own sections below.");
});

test("the audit trail is described as incomplete and unverifiable from this page", () => {
  renderWith(settings());
  const section = screen.getByRole("region", { name: "Security" });
  expect(section.textContent).toContain("does not keep a complete audit trail");
  expect(section.textContent).toContain("cannot verify whether any audit record is complete");
});

test("about shows the architecture and keeps version, commit and deployment unavailable", () => {
  renderWith(settings());
  const about = screen.getByRole("region", { name: "About" });
  expect(about.textContent).toContain("Browser, then the Next.js frontend, then a same-origin proxy, then the FastAPI backend.");
  expect(within(about).getAllByText("Not shown by this interface.")).toHaveLength(3);
});
