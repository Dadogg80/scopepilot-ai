import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { PREFERENCES_SAVE_FAILED, SettingsProvider, useSettings } from "@/components/settings-context";
import { EXPECTED_CHECK_IDS, FAILURE_MESSAGES } from "@/lib/health";
import { PREFERENCES_KEY } from "@/lib/settings";

const T0 = Date.parse("2026-12-13T12:00:00.000Z");
const FIVE_MIN = 300_000;

type Call = { method: string; path: string };
let calls: Call[];

function report(generatedMs: number, status = "healthy") {
  const generated = new Date(generatedMs).toISOString();
  return {
    generated_at: generated,
    overall_status: status,
    checks: EXPECTED_CHECK_IDS.map((id) => ({
      id, status, checked_at: generated, latency_ms: 1,
      description: "fixed", verification_method: "in_process_response", stale: false,
    })),
  };
}

const ok = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } });
const fail = (status: number, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify({ detail: "raw backend text with secret-looking-token" }), { status, headers });

/** Routes each request by method and records it. The default route is a fresh, healthy report. */
function stubFetch(route: (method: string) => Response | Promise<Response> = () => ok(report(Date.now()))) {
  calls = [];
  const fn = vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    calls.push({ method, path: url });
    return route(method);
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

const count = (method: string) => calls.filter((call) => call.method === method).length;

function Probe() {
  const s = useSettings();
  return (
    <div>
      <p data-testid="label">{s.health.label}</p>
      <p data-testid="error">{s.error ?? ""}</p>
      <p data-testid="deep-error">{s.deepError ?? ""}</p>
      <p data-testid="prefs-error">{s.preferencesError ?? ""}</p>
      <p data-testid="overall">{s.effectiveReport?.report.overall_status ?? ""}</p>
      <p data-testid="generated">{s.report?.generated_at ?? ""}</p>
      <p data-testid="retry">{s.retryAt === null ? "" : String(s.retryAt)}</p>
      <p data-testid="market">{s.preferences.market}</p>
      <button type="button" onClick={() => void s.runDeep()}>Deep</button>
      <button type="button" onClick={() => void s.refresh()}>Refresh</button>
      <button type="button" onClick={() => s.updatePreferences({ market: "NO-UK", language: "no" })}>Save defaults</button>
    </div>
  );
}

const text = (id: string) => screen.getByTestId(id).textContent;
/** Lets pending promises settle and fake timers run, inside React's act scope. */
const advance = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });
const mount = () => render(<SettingsProvider><Probe /></SettingsProvider>);

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(T0);
  localStorage.setItem(PREFERENCES_KEY, JSON.stringify({ autoRefresh: false }));
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  localStorage.clear();
  delete (document as unknown as { visibilityState?: string }).visibilityState;
});

test("a 429 with Retry-After blocks the next deep check locally until it expires, then allows exactly one", async () => {
  stubFetch((method) => (method === "POST" ? fail(429, { "Retry-After": "90" }) : ok(report(Date.now()))));
  mount();
  await advance(0);
  expect(text("label")).toBe("Healthy");
  expect(count("GET")).toBe(1);

  fireEvent.click(screen.getByRole("button", { name: "Deep" }));
  await advance(0);
  expect(count("POST")).toBe(1);
  expect(text("deep-error")).toBe(FAILURE_MESSAGES.rate_limited);
  expect(text("error")).toBe("");
  expect(text("retry")).toBe(String(T0 + 90_000));

  await advance(89_000);
  fireEvent.click(screen.getByRole("button", { name: "Deep" }));
  await advance(0);
  expect(count("POST")).toBe(1); // no request while the cooldown runs

  await advance(1_000);
  fireEvent.click(screen.getByRole("button", { name: "Deep" }));
  await advance(0);
  expect(count("POST")).toBe(2);
  expect(count("GET")).toBe(1); // deep checks never trigger a routine GET
});

test("a 409 busy reply is a deep error only: the routine record stays healthy and no cooldown is assumed", async () => {
  stubFetch((method) => (method === "POST" ? fail(409) : ok(report(Date.now()))));
  mount();
  await advance(0);

  fireEvent.click(screen.getByRole("button", { name: "Deep" }));
  await advance(0);

  expect(text("deep-error")).toBe(FAILURE_MESSAGES.busy);
  expect(text("error")).toBe("");
  expect(text("label")).toBe("Healthy");
  expect(text("retry")).toBe("");
  expect(document.body.textContent).not.toContain("raw backend text");
});

test("auto-refresh sends only GET, pauses while the document is hidden and resumes with one check", async () => {
  localStorage.setItem(PREFERENCES_KEY, JSON.stringify({ autoRefresh: true, refreshInterval: 15 }));
  stubFetch();
  mount();
  await advance(0);
  expect(count("GET")).toBe(1);

  await advance(15_000);
  expect(count("GET")).toBe(2);
  expect(count("POST")).toBe(0);

  Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "hidden" });
  act(() => { document.dispatchEvent(new Event("visibilitychange")); });
  await advance(120_000);
  expect(count("GET")).toBe(2);

  Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "visible" });
  act(() => { document.dispatchEvent(new Event("visibilitychange")); });
  await advance(0);
  expect(count("GET")).toBe(3);
  expect(count("POST")).toBe(0);
});

test("a failed refresh shows unknown and keeps the last record visible without leaking the backend text", async () => {
  let fails = false;
  stubFetch(() => (fails ? fail(503) : ok(report(Date.now()))));
  mount();
  await advance(0);
  expect(text("label")).toBe("Healthy");

  fails = true;
  fireEvent.click(screen.getByRole("button", { name: "Refresh" }));
  await advance(0);

  expect(text("label")).toBe("Status unknown");
  expect(text("error")).toBe(FAILURE_MESSAGES.configuration);
  expect(text("overall")).toBe("unknown");
  expect(text("generated")).not.toBe("");
  expect(document.body.textContent).not.toContain("raw backend text");
});

test("a healthy result turns unknown at the exact expiry, not up to one clock tick later", async () => {
  // Generated 10 s before it arrived, so it expires 290 s after receipt. That is not on the 15 s tick.
  stubFetch(() => ok(report(T0 - 10_000)));
  mount();
  await advance(0);
  expect(text("label")).toBe("Healthy");

  await advance(290_000 - 1);
  expect(text("label")).toBe("Healthy");

  await advance(1);
  expect(text("label")).toBe("Status unknown");
  expect(text("overall")).toBe("unknown");
  expect(FIVE_MIN).toBe(300_000);
});

test("an older GET that overlaps a deep check cannot overwrite the newer deep result", async () => {
  let resolveGet: (response: Response) => void = () => {};
  stubFetch((method) => (method === "POST"
    ? ok(report(T0 + 5_000))
    : new Promise<Response>((resolve) => { resolveGet = resolve; })));
  mount();
  await advance(0);
  expect(count("GET")).toBe(1);

  fireEvent.click(screen.getByRole("button", { name: "Deep" }));
  await advance(0);
  expect(text("generated")).toBe(new Date(T0 + 5_000).toISOString());

  resolveGet(ok(report(T0)));
  await advance(0);
  expect(text("generated")).toBe(new Date(T0 + 5_000).toISOString());
});

test("saved meeting defaults survive a remount and a later failed check does not change them", async () => {
  let fails = false;
  stubFetch(() => (fails ? fail(503) : ok(report(Date.now()))));
  const first = mount();
  await advance(0);
  fireEvent.click(screen.getByRole("button", { name: "Save defaults" }));
  expect(text("market")).toBe("NO-UK");
  first.unmount();

  fails = true;
  mount();
  await advance(0);
  fireEvent.click(screen.getByRole("button", { name: "Refresh" }));
  await advance(0);

  expect(text("market")).toBe("NO-UK");
  expect(JSON.parse(localStorage.getItem(PREFERENCES_KEY) ?? "{}")).toMatchObject({ market: "NO-UK", language: "no" });
});

test("a refused preference save keeps the choice on this page, shows a fixed message, and clears it after a later save", async () => {
  stubFetch();
  const setItem = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
    throw new Error("QuotaExceededError: secret storage detail");
  });
  mount();
  await advance(0);

  fireEvent.click(screen.getByRole("button", { name: "Save defaults" }));
  expect(text("market")).toBe("NO-UK");
  expect(text("prefs-error")).toBe(PREFERENCES_SAVE_FAILED);
  expect(document.body.textContent).not.toContain("secret storage detail");

  setItem.mockRestore();
  fireEvent.click(screen.getByRole("button", { name: "Save defaults" }));
  expect(text("prefs-error")).toBe("");
});

