import fs from "node:fs/promises";
import { resolve } from "node:path";
import { parseEnv } from "node:util";
import { observeFrontend } from "../../../lib/diagnostics";

export const runtime = "nodejs";

// Only the local Next.js server reads the shared file. Never expose it to client code.
async function apiKey() {
  if (process.env.SCOPEPILOT_API_KEY !== undefined) return process.env.SCOPEPILOT_API_KEY;
  try {
    const file = resolve(process.cwd(), "..", ".env");
    return parseEnv(await fs.readFile(/* turbopackIgnore: true */ file, "utf8")).SCOPEPILOT_API_KEY;
  } catch {
    return undefined;
  }
}

// Exact paths only: a diagnostics check is never chosen by the caller, so there are no IDs here.
const readRoutes = /^\/(?:runs(?:\/[\da-f-]{36}(?:\/(?:proposal|contract|implementation-checklist))?)?|diagnostics|setup\/resources)$/i;
const writeRoutes = /^\/(?:transcriptions|runs(?:\/[\da-f-]{36}\/(?:retry|revalidate-proposal|approval|contract|visibility|proposal-discussion|proposal-revision-preview|proposal-revision|scope-revision-preview|scope-revision))?|diagnostics\/deep|setup\/(?:company-pricing\/test|resource-cost\/(?:preview|question)|resources\/(?:review|approve)))$/i;
const UUID = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/;
const RETRY_ROUTE = /^\/runs\/[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\/retry$/;
const diagnosticsRoutes = new Set(["/diagnostics", "/diagnostics/deep"]);
const localOrigins = ["http://localhost:3000", "http://127.0.0.1:3000"];

function error(status: number, detail: string) {
  return Response.json({ detail }, { status, headers: { "Cache-Control": "no-store" } });
}

function frontendOrigins(): Set<string> | undefined {
  const configured = process.env.SCOPEPILOT_FRONTEND_ORIGINS;
  const origins = new Set(localOrigins);
  if (configured === undefined) return origins;

  const values = configured.split(",").map((value) => value.trim());
  if (!values.length || values.some((value) => !value)) return;
  for (const value of values) {
    let parsed: URL;
    try {
      parsed = new URL(value);
    } catch {
      return;
    }
    const isLoopback = parsed.hostname === "localhost" || parsed.hostname === "127.0.0.1";
    if (
      parsed.origin !== value ||
      value.includes("*") ||
      (parsed.protocol !== "https:" && !(isLoopback && parsed.protocol === "http:"))
    ) {
      return;
    }
    origins.add(value);
  }
  return origins;
}

async function proxy(request: Request) {
  // Only configured frontend origins may use this key-injecting proxy.
  const host = request.headers.get("host");
  const origin = request.headers.get("origin");
  const allowedOrigins = frontendOrigins();
  if (!allowedOrigins) return error(503, "Configure exact origins in SCOPEPILOT_FRONTEND_ORIGINS.");
  const normalizedHost = host?.toLowerCase();
  const allowedHost = normalizedHost && [...allowedOrigins].some(
    (value) => new URL(value).host.toLowerCase() === normalizedHost,
  );
  if (!allowedHost ||
      (origin !== null && (
        !allowedOrigins.has(origin) ||
        new URL(origin).host.toLowerCase() !== normalizedHost
      )) ||
      request.headers.get("x-scopepilot-client") !== "web") {
    return error(403, "Use the configured ScopePilot dashboard origin.");
  }

  const path = new URL(request.url).pathname.slice("/api".length);
  const post = request.method === "POST";
  if (!(post ? writeRoutes : readRoutes).test(path)) return error(404, "Unknown API route.");

  if (path === "/setup/company-pricing/test" && (!origin || request.body)) {
    return error(403, "Run the fixed Setup test from the dashboard without providing data.");
  }
  if (["/setup/resource-cost/preview", "/setup/resource-cost/question"].includes(path.toLowerCase())) {
    // This opt-in is not authentication. Enable only in a verified owner-only workspace.
    if (process.env.SETUP_RESOURCE_COST_PREVIEW !== "1") return error(404, "Unknown API route.");
    if (path.toLowerCase().endsWith("/question") && process.env.SETUP_COST_CHAT !== "1") {
      return error(404, "Unknown API route.");
    }
    const contentType = request.headers.get("content-type")?.split(";")[0].trim().toLowerCase();
    if (!origin || !request.body || contentType !== "application/json") {
      return error(403, "Send a JSON cost preview from the configured dashboard origin.");
    }
  }
  if (["/setup/resources", "/setup/resources/review", "/setup/resources/approve"].includes(path.toLowerCase())) {
    if (process.env.SETUP_COST_SAVE !== "1" || process.env.SETUP_COST_CHAT !== "1" || process.env.SETUP_RESOURCE_COST_PREVIEW !== "1") {
      return error(404, "Unknown API route.");
    }
    const contentType = request.headers.get("content-type")?.split(";")[0].trim().toLowerCase();
    if (post && (!origin || !request.body || contentType !== "application/json")) {
      return error(403, "Send a JSON resource request from the configured dashboard origin.");
    }
  }
  const supportsIdempotencyKey = post && (path === "/runs" || RETRY_ROUTE.test(path));
  const idempotencyKey = supportsIdempotencyKey ? request.headers.get("idempotency-key") : null;
  if (idempotencyKey !== null && !UUID.test(idempotencyKey)) {
    return error(400, "Idempotency-Key must be a UUID.");
  }

  const key = await apiKey();
  if (!key) return error(503, "Set SCOPEPILOT_API_KEY in the repository root .env.");
  const headers = new Headers({ "X-API-Key": key });
  const type = request.headers.get("content-type");
  if (post && type) headers.set("Content-Type", type);
  if (idempotencyKey !== null) headers.set("Idempotency-Key", idempotencyKey);

  try {
    const target = new URL(process.env.SCOPEPILOT_API_URL || "http://127.0.0.1:8000");
    if (target.protocol !== "https:" && target.origin !== "http://127.0.0.1:8000" &&
        target.origin !== "http://localhost:8000") {
      return error(503, "Use HTTPS for a remote ScopePilot API.");
    }
    // Stream multipart audio unchanged, including the browser's boundary.
    const options: RequestInit & { duplex?: "half" } = {
      method: request.method, headers, cache: "no-store", redirect: "error",
      signal: request.signal,
      ...(post && request.body ? { body: request.body, duplex: "half" } : {}),
    };
    const result = await fetch(new URL(path, target), options);
    if (result.status === 401) return error(401, "ScopePilot rejected the server API key. Check SCOPEPILOT_API_KEY.");
    const replyHeaders: Record<string, string> = { "Cache-Control": "no-store", "Content-Type": "application/json" };
    const retryAfter = result.headers.get("retry-after");
    if (retryAfter) replyHeaders["Retry-After"] = retryAfter;
    if (diagnosticsRoutes.has(path) && result.ok) {
      // This request passed through the frontend runtime, so the frontend record may say so.
      const text = await result.text();
      try {
        return Response.json(observeFrontend(JSON.parse(text), new Date()), { status: result.status, headers: replyHeaders });
      } catch {
        return error(502, "ScopePilot returned an unreadable diagnostics reply.");
      }
    }
    return new Response(result.body, { status: result.status, headers: replyHeaders });
  } catch {
    return error(502, "Cannot reach the ScopePilot API. Check the backend and SCOPEPILOT_API_URL.");
  }
}

export { proxy as GET, proxy as POST };
