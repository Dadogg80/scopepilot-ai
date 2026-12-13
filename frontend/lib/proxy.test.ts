// @vitest-environment node
import { resolve } from "node:path";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { GET, POST } from "../app/api/[...path]/route";
import { api, json } from "./api";

const id = "236e326f-8257-4b92-a3fb-d207711051f0";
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

test("distinguishes a missing key from a rejected key", async () => {
  const request = new Request("http://localhost:3000/api/runs", { headers: browser });
  upstream.mockResolvedValueOnce(Response.json({}, { status: 401 }));
  expect((await GET(request)).status).toBe(401);
  vi.stubEnv("SCOPEPILOT_API_KEY", "");
  expect((await GET(request)).status).toBe(503);
  expect(upstream).toHaveBeenCalledTimes(1);
});
