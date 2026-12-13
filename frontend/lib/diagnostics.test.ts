import { expect, test } from "vitest";
import { observeFrontend, overallStatus, type CheckRecord } from "./diagnostics";

const check = (id: string, status: CheckRecord["status"], stale = false): CheckRecord => ({
  id, status, checked_at: null, latency_ms: null, description: "fixed", verification_method: "fake", stale,
});

test("planned is ignored and the worst status wins", () => {
  expect(overallStatus([check("a", "planned"), check("b", "healthy")])).toBe("healthy");
  expect(overallStatus([check("a", "healthy"), check("b", "unknown"), check("c", "degraded")])).toBe("degraded");
  expect(overallStatus([check("a", "unknown"), check("b", "unhealthy")])).toBe("unhealthy");
  expect(overallStatus([check("a", "planned")])).toBe("unknown");
});

test("a stale healthy result is not reported as current health", () => {
  expect(overallStatus([check("a", "healthy", true)])).toBe("unknown");
  expect(overallStatus([check("a", "unhealthy", true)])).toBe("unhealthy");
});

test("the proxy may mark only the frontend record healthy, and only from unknown", () => {
  const now = new Date("2026-12-13T12:00:00.000Z");
  const body = {
    generated_at: "2026-12-13T11:59:00.000Z",
    overall_status: "unknown",
    checks: [check("frontend_vercel", "unknown"), check("fastapi_backend", "healthy"), check("azure_ai_speech", "unknown")],
  };

  const observed = observeFrontend(body, now) as typeof body;

  expect(observed.checks[0]).toMatchObject({
    id: "frontend_vercel", status: "healthy", checked_at: now.toISOString(), verification_method: "proxy_request_observed",
  });
  expect(observed.checks[2].status).toBe("unknown");
  expect(observed.overall_status).toBe("unknown");
});

test("an unhealthy frontend record is never overwritten, and unknown bodies pass through", () => {
  const body = { generated_at: "x", overall_status: "unhealthy", checks: [check("frontend_vercel", "unhealthy")] };
  expect(observeFrontend(body, new Date())).toEqual(body);
  expect(observeFrontend({ detail: "nope" }, new Date())).toEqual({ detail: "nope" });
});
