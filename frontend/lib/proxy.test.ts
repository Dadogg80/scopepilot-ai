// @vitest-environment node
import { resolve } from "node:path";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { GET, POST } from "../app/api/[...path]/route";
import { api, json } from "./api";

const id = "236e326f-8257-4b92-a3fb-d207711051f0";
const idempotencyKey = "27e9ef3a-1994-4a81-a2c7-bdb5b07664d7";
const host = "localhost:3000";
const browser = { host, "x-scopepilot-client": "web" };
const upstream = vi.fn<typeof fetch>();

beforeEach(() => {
  vi.stubEnv("SCOPEPILOT_API_KEY", "test-only");
  vi.stubEnv("SCOPEPILOT_API_URL", "http://127.0.0.1:8000");
  vi.stubEnv("SCOPEPILOT_FRONTEND_ORIGINS", undefined);
  vi.stubGlobal("fetch", upstream);
  upstream.mockResolvedValue(Response.json({ ok: true }, { status: 202 }));
});
afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  upstream.mockReset();
});

test("the browser sends JSON to Next.js without a key", async () => {
  await api(`/runs/${id}/approval`, json({ decision: "approve" }));
  const [url, init] = upstream.mock.calls[0];
  expect(url).toBe(`/api/runs/${id}/approval`);
  const headers = new Headers(init?.headers);
  expect(headers.get("content-type")).toBe("application/json");
  expect(headers.get("x-scopepilot-client")).toBe("web");
  expect(headers.has("x-api-key")).toBe(false);
});

test("POST /runs forwards an optional UUID idempotency key to the backend", async () => {
  const response = await POST(new Request("http://localhost:3000/api/runs", {
    method: "POST",
    headers: {
      ...browser,
      origin: "http://localhost:3000",
      "content-type": "application/json",
      "idempotency-key": idempotencyKey,
    },
    body: JSON.stringify({ transcript: "A meeting transcript" }),
  }));
  const [url, init] = upstream.mock.calls[0];
  const headers = new Headers(init?.headers);

  expect(response.status).toBe(202);
  expect(String(url)).toBe("http://127.0.0.1:8000/runs");
  expect(headers.get("idempotency-key")).toBe(idempotencyKey);
  expect(headers.get("x-api-key")).toBe("test-only");
  expect(await response.json()).toEqual({ ok: true });
});

test("POST /runs remains compatible without a key and rejects a malformed one", async () => {
  const noKeyResponse = await POST(new Request("http://localhost:3000/api/runs", {
    method: "POST",
    headers: { ...browser, origin: "http://localhost:3000", "content-type": "application/json" },
    body: JSON.stringify({ transcript: "A meeting transcript" }),
  }));
  expect(noKeyResponse.status).toBe(202);
  expect(new Headers(upstream.mock.calls[0][1]?.headers).has("idempotency-key")).toBe(false);

  upstream.mockClear();
  const invalidResponse = await POST(new Request("http://localhost:3000/api/runs", {
    method: "POST",
    headers: {
      ...browser,
      origin: "http://localhost:3000",
      "content-type": "application/json",
      "idempotency-key": "not-a-uuid",
    },
    body: JSON.stringify({ transcript: "A meeting transcript" }),
  }));
  expect(invalidResponse.status).toBe(400);
  expect(await invalidResponse.json()).toEqual({ detail: "Idempotency-Key must be a UUID." });
  expect(upstream).not.toHaveBeenCalled();

  const uppercaseResponse = await POST(new Request("http://localhost:3000/api/runs", {
    method: "POST",
    headers: {
      ...browser,
      origin: "http://localhost:3000",
      "idempotency-key": idempotencyKey.toUpperCase(),
    },
  }));
  expect(uppercaseResponse.status).toBe(400);
  expect(upstream).not.toHaveBeenCalled();
});

test("POST /runs/{uuid}/retry forwards a lowercase UUID idempotency key", async () => {
  const withoutKey = await POST(new Request(`http://localhost:3000/api/runs/${id}/retry`, {
    method: "POST",
    headers: { ...browser, origin: "http://localhost:3000" },
  }));
  expect(withoutKey.status).toBe(202);
  expect(new Headers(upstream.mock.calls[0][1]?.headers).has("idempotency-key")).toBe(false);

  upstream.mockClear();
  const response = await POST(new Request(`http://localhost:3000/api/runs/${id}/retry`, {
    method: "POST",
    headers: { ...browser, origin: "http://localhost:3000", "idempotency-key": idempotencyKey },
  }));
  expect(response.status).toBe(202);
  expect(new Headers(upstream.mock.calls[0][1]?.headers).get("idempotency-key")).toBe(idempotencyKey);
});

test("retry key forwarding only applies to the exact lowercase retry route", async () => {
  const wrongCase = await POST(new Request(`http://localhost:3000/api/RUNS/${id}/RETRY`, {
    method: "POST",
    headers: { ...browser, origin: "http://localhost:3000", "idempotency-key": idempotencyKey },
  }));
  expect(wrongCase.status).toBe(202);
  expect(new Headers(upstream.mock.calls[0][1]?.headers).has("idempotency-key")).toBe(false);

  upstream.mockClear();
  const trailingSlash = await POST(new Request(`http://localhost:3000/api/runs/${id}/retry/`, {
    method: "POST",
    headers: { ...browser, origin: "http://localhost:3000", "idempotency-key": idempotencyKey },
  }));
  expect(trailingSlash.status).toBe(404);
  expect(upstream).not.toHaveBeenCalled();
});

test("retry idempotency headers are rejected if malformed and not forwarded to other routes", async () => {
  const invalid = await POST(new Request(`http://localhost:3000/api/runs/${id}/retry`, {
    method: "POST",
    headers: { ...browser, origin: "http://localhost:3000", "idempotency-key": "not-a-uuid" },
  }));
  expect(invalid.status).toBe(400);
  expect(upstream).not.toHaveBeenCalled();

  const approval = await POST(new Request(`http://localhost:3000/api/runs/${id}/approval`, {
    method: "POST",
    headers: { ...browser, origin: "http://localhost:3000", "idempotency-key": idempotencyKey },
  }));
  expect(approval.status).toBe(202);
  expect(new Headers(upstream.mock.calls[0][1]?.headers).has("idempotency-key")).toBe(false);
});

test("the server selects only the shared key from the root file", async () => {
  vi.stubEnv("SCOPEPILOT_API_KEY", undefined);
  const fs = await import("node:fs/promises");
  const read = vi.spyOn(fs.default, "readFile").mockResolvedValue('SCOPEPILOT_API_KEY="root-test"\n');
  const response = await GET(new Request("http://localhost:3000/api/runs", {
    headers: { ...browser, "x-api-key": "ignore", cookie: "ignore" },
  }));
  expect(read).toHaveBeenCalledWith(resolve(process.cwd(), "..", ".env"), "utf8");
  const [url, init] = upstream.mock.calls[0];
  expect(String(url)).toBe("http://127.0.0.1:8000/runs");
  expect(Object.fromEntries(new Headers(init?.headers))).toEqual({ "x-api-key": "root-test" });
  expect(init?.redirect).toBe("error");
  expect(await response.json()).toEqual({ ok: true });
});

test("streamed multipart retains the audio and boundary", async () => {
  const body = new FormData();
  body.set("audio", new Blob(["audio sample"]), "meeting.wav");
  const response = await POST(new Request("http://localhost:3000/api/transcriptions", {
    method: "POST", headers: { ...browser, origin: "http://localhost:3000" }, body,
  }));
  expect(response.status).toBe(202);
  const data = await new Request(...upstream.mock.calls[0]).formData();
  expect(await (data.get("audio") as File).text()).toBe("audio sample");
});

test("foreign origins, hosts and unknown routes never reach FastAPI", async () => {
  for (const headers of [{ ...browser, origin: "https://example.org" }, { ...browser, host: "example.org" }, { host }]) {
    expect((await POST(new Request("http://localhost:3000/api/runs", { method: "POST", headers }))).status).toBe(403);
  }
  expect((await GET(new Request("http://localhost:3000/api/docs", { headers: browser }))).status).toBe(404);
  expect(upstream).not.toHaveBeenCalled();
});

test("allows an explicitly configured Vercel origin without exposing the API key", async () => {
  const origin = "https://scopepilot-ai-liart.vercel.app";
  vi.stubEnv("SCOPEPILOT_FRONTEND_ORIGINS", origin);
  const response = await POST(new Request(`${origin}/api/runs`, {
    method: "POST",
    headers: { host: "scopepilot-ai-liart.vercel.app", origin, "x-scopepilot-client": "web" },
  }));
  expect(response.status).toBe(202);
  expect(new Headers(upstream.mock.calls[0][1]?.headers).get("x-api-key")).toBe("test-only");
  expect(await response.text()).not.toContain("test-only");
});

test("rejects unlisted Vercel hosts, mismatched origins and wildcard configuration", async () => {
  vi.stubEnv("SCOPEPILOT_FRONTEND_ORIGINS", "https://scopepilot-ai-liart.vercel.app");
  const rejected = [
    new Request("https://scopepilot-ai-liart.vercel.app/api/runs", {
      headers: { host: "scopepilot-ai-liart.vercel.app", origin: "http://scopepilot-ai-liart.vercel.app", "x-scopepilot-client": "web" },
    }),
    new Request("https://scopepilot-ai-liart.vercel.app/api/runs", {
      headers: { host: "scopepilot-ai-git-preview.vercel.app", "x-scopepilot-client": "web" },
    }),
  ];
  for (const request of rejected) expect((await GET(request)).status).toBe(403);
  expect(upstream).not.toHaveBeenCalled();

  vi.stubEnv("SCOPEPILOT_FRONTEND_ORIGINS", "https://*.vercel.app");
  expect((await GET(new Request("https://scopepilot-ai-liart.vercel.app/api/runs", {
    headers: { host: "scopepilot-ai-liart.vercel.app", "x-scopepilot-client": "web" },
  }))).status).toBe(503);
  expect(upstream).not.toHaveBeenCalled();
});

test("keeps HTTPS mandatory for remote backends", async () => {
  vi.stubEnv("SCOPEPILOT_API_URL", "http://api.example.com");
  const response = await GET(new Request("http://localhost:3000/api/runs", { headers: browser }));
  expect(response.status).toBe(503);
  expect(upstream).not.toHaveBeenCalled();
});

const report = {
  generated_at: "2026-12-13T11:59:00.000Z",
  overall_status: "unknown",
  checks: [
    { id: "frontend_vercel", status: "unknown", checked_at: null, latency_ms: null, description: "x", verification_method: "not_observable_from_api", stale: false },
    { id: "fastapi_backend", status: "healthy", checked_at: "2026-12-13T11:59:00.000Z", latency_ms: 0, description: "x", verification_method: "in_process_response", stale: false },
  ],
};

test("exact diagnostics paths are forwarded with the key on the server only", async () => {
  upstream.mockResolvedValueOnce(Response.json(report, { status: 200 }));
  const response = await GET(new Request("http://localhost:3000/api/diagnostics", { headers: browser }));

  expect(String(upstream.mock.calls[0][0])).toBe("http://127.0.0.1:8000/diagnostics");
  expect(new Headers(upstream.mock.calls[0][1]?.headers).get("x-api-key")).toBe("test-only");
  expect(response.headers.get("cache-control")).toBe("no-store");
  const text = await response.text();
  expect(text).not.toContain("test-only");
  // The proxy handled this request, so only the frontend record may change.
  const body = JSON.parse(text);
  expect(body.checks[0]).toMatchObject({ id: "frontend_vercel", status: "healthy", verification_method: "proxy_request_observed" });
  expect(body.checks[1].status).toBe("healthy");
  expect(body.overall_status).toBe("healthy");
});

test("the deep check is a POST without input and forwards only that path", async () => {
  upstream.mockResolvedValueOnce(Response.json(report, { status: 200 }));
  const response = await POST(new Request("http://localhost:3000/api/diagnostics/deep", {
    method: "POST", headers: browser,
  }));

  expect(String(upstream.mock.calls[0][0])).toBe("http://127.0.0.1:8000/diagnostics/deep");
  expect(upstream.mock.calls[0][1]?.method).toBe("POST");
  expect(upstream.mock.calls[0][1]?.body).toBeUndefined();
  expect(new Headers(upstream.mock.calls[0][1]?.headers).get("x-api-key")).toBe("test-only");
  expect(response.status).toBe(200);
  expect(response.headers.get("cache-control")).toBe("no-store");
  expect(await response.text()).not.toContain("test-only");
});

test("other diagnostics paths and methods never reach FastAPI", async () => {
  const rejected = [
    () => GET(new Request("http://localhost:3000/api/diagnostics/deep", { headers: browser })),
    () => GET(new Request("http://localhost:3000/api/diagnostics/", { headers: browser })),
    () => GET(new Request("http://localhost:3000/api/diagnostics/other", { headers: browser })),
    () => POST(new Request("http://localhost:3000/api/diagnostics", { method: "POST", headers: browser })),
    () => POST(new Request("http://localhost:3000/api/diagnostics/deep/x", { method: "POST", headers: browser })),
  ];
  for (const attempt of rejected) expect((await attempt()).status).toBe(404);
  expect((await POST(new Request("http://localhost:3000/api/diagnostics/deep", {
    method: "POST", headers: { host, origin: "https://example.org", "x-scopepilot-client": "web" },
  }))).status).toBe(403);
  expect(upstream).not.toHaveBeenCalled();
});

test("a rate limit or overlap from the backend keeps Retry-After and never shows the key", async () => {
  upstream.mockResolvedValueOnce(Response.json({ detail: "wait" }, { status: 429, headers: { "Retry-After": "42" } }));
  const response = await POST(new Request("http://localhost:3000/api/diagnostics/deep", {
    method: "POST", headers: browser,
  }));
  expect(response.status).toBe(429);
  expect(response.headers.get("retry-after")).toBe("42");
  expect(response.headers.get("cache-control")).toBe("no-store");
  expect(await response.text()).not.toContain("test-only");
});

test("distinguishes a missing key from a rejected key", async () => {
  const request = new Request("http://localhost:3000/api/runs", { headers: browser });
  upstream.mockResolvedValueOnce(Response.json({}, { status: 401 }));
  expect((await GET(request)).status).toBe(401);
  vi.stubEnv("SCOPEPILOT_API_KEY", "");
  expect((await GET(request)).status).toBe(503);
  expect(upstream).toHaveBeenCalledTimes(1);
});

test("forwards proposal rechecks only as a same-origin POST on an exact run route", async () => {
  const url = `http://localhost:3000/api/runs/${id}/revalidate-proposal`;
  expect((await GET(new Request(url, { headers: browser }))).status).toBe(404);
  expect((await POST(new Request(url, {
    method: "POST", headers: { ...browser, origin: "https://example.org" },
  }))).status).toBe(403);
  expect(upstream).not.toHaveBeenCalled();
  expect((await POST(new Request(url, { method: "POST", headers: browser }))).status).toBe(202);
  expect(String(upstream.mock.calls[0][0])).toBe(`http://127.0.0.1:8000/runs/${id}/revalidate-proposal`);
});

test("GET forwards the saved contract only through the configured dashboard origin", async () => {
  const url = `http://localhost:3000/api/runs/${id}/contract`;
  expect((await GET(new Request(url, { headers: { host } }))).status).toBe(403);
  expect(upstream).not.toHaveBeenCalled();
  expect((await GET(new Request(url, { headers: browser }))).status).toBe(202);
  expect(String(upstream.mock.calls[0][0])).toBe(`http://127.0.0.1:8000/runs/${id}/contract`);
  expect(upstream.mock.calls[0][1]?.method).toBe("GET");
});

test("the Setup smoke test forwards no caller data and requires same origin", async () => {
  const url = "http://localhost:3000/api/setup/company-pricing/test";
  const headers = { ...browser, origin: "http://localhost:3000" };
  expect((await POST(new Request(url, { method: "POST", headers: browser }))).status).toBe(403);
  expect((await POST(new Request(url, { method: "POST", headers, body: "{}" }))).status).toBe(403);
  expect(upstream).not.toHaveBeenCalled();
  expect((await POST(new Request(url, { method: "POST", headers }))).status).toBe(202);
  expect(String(upstream.mock.calls[0][0])).toBe("http://127.0.0.1:8000/setup/company-pricing/test");
  expect(upstream.mock.calls[0][1]?.body).toBeUndefined();
});

test("resource cost preview is denied by default and requires same-origin JSON when enabled", async () => {
  const url = "http://localhost:3000/api/setup/resource-cost/preview";
  const payload = { kind: "contractor", currency: "NOK", monthly_cost: "321.09" };
  const make = (headers: Record<string, string>) => new Request(url, {
    method: "POST", headers: { ...browser, ...headers }, body: JSON.stringify(payload),
  });
  const headers = { origin: "http://localhost:3000", "content-type": "application/json" };

  vi.stubEnv("SETUP_RESOURCE_COST_PREVIEW", undefined);
  expect((await POST(make(headers))).status).toBe(404);
  vi.stubEnv("SETUP_RESOURCE_COST_PREVIEW", "1");
  expect((await POST(make({ "content-type": "application/json" }))).status).toBe(403);
  expect((await POST(make({ ...headers, origin: "https://other.example" }))).status).toBe(403);
  expect((await POST(make({ ...headers, "content-type": "text/plain" }))).status).toBe(403);
  expect(upstream).not.toHaveBeenCalled();

  upstream.mockImplementationOnce(async (_url, init) => {
    const forwarded = new Request("http://127.0.0.1:8000/setup/resource-cost/preview", init);
    expect(await forwarded.json()).toEqual(payload);
    return Response.json({ saved: false });
  });
  const response = await POST(make(headers));
  expect(response.status).toBe(200);
  expect(response.headers.get("cache-control")).toBe("no-store");
  expect(upstream).toHaveBeenCalledTimes(1);
  expect(String(upstream.mock.calls[0][0])).toBe("http://127.0.0.1:8000/setup/resource-cost/preview");
  expect(new Headers(upstream.mock.calls[0][1]?.headers).get("x-api-key")).toBe("test-only");
});
