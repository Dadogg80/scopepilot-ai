import fs from "node:fs/promises";
import { resolve } from "node:path";
import { parseEnv } from "node:util";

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

const readRoutes = /^\/runs(?:\/[\da-f-]{36}(?:\/proposal)?)?$/i;
const writeRoutes = /^\/(?:transcriptions|runs(?:\/[\da-f-]{36}\/(?:retry|approval|contract))?)$/i;

function error(status: number, detail: string) {
  return Response.json({ detail }, { status, headers: { "Cache-Control": "no-store" } });
}

async function proxy(request: Request) {
  // This single-user UI has no login. Reject foreign hosts and cross-origin submissions.
  const host = request.headers.get("host");
  const origin = request.headers.get("origin");
  if (!host || !/^(localhost|127\.0\.0\.1):3000$/.test(host) ||
      (origin !== null && origin !== `http://${host}`) ||
      request.headers.get("x-scopepilot-client") !== "web") {
    return error(403, "Use the local ScopePilot dashboard on port 3000.");
  }

  const path = new URL(request.url).pathname.slice("/api".length);
  const post = request.method === "POST";
  if (!(post ? writeRoutes : readRoutes).test(path)) return error(404, "Unknown API route.");

  const key = await apiKey();
  if (!key) return error(503, "Set SCOPEPILOT_API_KEY in the repository root .env.");
  const headers = new Headers({ "X-API-Key": key });
  const type = request.headers.get("content-type");
  if (post && type) headers.set("Content-Type", type);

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
    return new Response(result.body, {
      status: result.status,
      headers: { "Cache-Control": "no-store", "Content-Type": "application/json" },
    });
  } catch {
    return error(502, "Cannot reach the ScopePilot API. Check the backend and SCOPEPILOT_API_URL.");
  }
}

export { proxy as GET, proxy as POST };
