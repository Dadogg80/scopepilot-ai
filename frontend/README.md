# Frontend

Next.js (App Router, TypeScript, Tailwind) on top of the local API. Pages: new run (Prepare, Meeting, Check and start), run status, and proposal review with approval and contract draft. The interview guide for customer meetings, in English and Norwegian, is the single file `lib/discovery.ts`.

Use Node.js 22.9+ or 24. Set a nonempty SCOPEPILOT_API_KEY in the repository root `.env`. Both servers use this one value. Restart FastAPI after a change. Never put the key in a NEXT_PUBLIC_ variable.

Start the API first, from the repository root:

```bash
.venv/bin/uvicorn scopepilot.api:app --app-dir backend --host 127.0.0.1 --port 8000
```

Then, in `frontend/`:

```bash
npm install
```

```bash
npm run dev
```

Open http://localhost:3000 or http://127.0.0.1:3000 for the product overview, then select **Open workspace** for the dashboard at `/workspace`. The overview does not load workspace data. Existing run, review, contract and settings URLs remain unchanged; old dashboard folder links redirect to `/workspace`. The browser calls same-origin `/api` routes. Next.js adds the key on the server and forwards requests to http://127.0.0.1:8000 by default. A server environment variable takes precedence over the root file. To target a trusted remote backend, set `SCOPEPILOT_API_URL` in `frontend/.env.local` to its HTTPS origin and restart Next.js. The key must match that backend. The old NEXT_PUBLIC_API_URL setting is unused.

Run `npm run typecheck` and `npm test` to check the frontend.

The Company & Pricing Setup link in Settings opens a synthetic, in-memory preview of the versioned app proposal described in [`Setup.md`](../ScopePilot_documentation_v04/agents/Setup.md). Only the company name is required to start; the proposed active card requires explicit, positive NOK hourly sales rates. The editable 35% target margin is a suggestion, not approval. Review does not save settings, call the setup agent or affect estimates. Non-NOK rates retain their original amount and currency until explicitly replaced with a new NOK amount. The shipped example now uses the pinned Setup v5 wire schema and a synthetic mixed-currency response. The adapter validates the response and retains original evidence, then gives the editable preview normalized values; foreign rates cannot become NOK amounts. The existing v2 adapter stays available. No live call or persistence is introduced.

There is no application login. Locally, both servers listen on 127.0.0.1 only. If deployed, keep Vercel SSO protection enabled; it is an access guard, not application authentication (ADR-061, ADR-074).

## Origins and hosting (ADR-081)

The API proxy (`app/api/[...path]/route.ts`) only serves requests from allowed origins. The allowed origins are:

- `http://localhost:3000` and `http://127.0.0.1:3000` (always allowed), plus
- the exact origins in `SCOPEPILOT_FRONTEND_ORIGINS` (server-only, comma-separated, for example `https://<frontend-host>`).

Each entry must be an exact origin: scheme, host and optional port, with no path, no trailing slash and no `*`. Only `https` is accepted, or `http` on localhost or 127.0.0.1. If the variable is set but empty or malformed, the proxy fails closed with HTTP 503. A request whose `Host` or `Origin` is not allowed gets HTTP 403. The proxy still requires the `x-scopepilot-client: web` header, and the API key is added only on the server.

Status: commit `1056ecb` and the Production environment setting are deployed READY. `SCOPEPILOT_FRONTEND_ORIGINS` is `https://scopepilot-ai-liart.vercel.app`. The active production proxy returned the synthetic run in `awaiting_approval`; a request with an unlisted Origin was rejected. Vercel deployment protection (SSO) is an access guard, not application authentication. The app still has no login, so it must not be presented as a public service.

## Design system

Defined in `app/globals.css`: ink for text and primary actions, accent (teal) for progress and selection, ok/warn/bad only for status; `.card`, `.data`, `Chip` and the A4-like `Document` as shared building blocks; a sidebar with recent runs as the app shell (a collapsible menu on small screens); `lib/format.ts` for amounts and dates; `*-fill` colours for bars and gauges. On the review page the internal figures come first, the customer view second, and a sticky decision panel only enables a button when its requirements (name, ticked warnings, comment) are met. Internal figures are always labelled and never part of the customer view.
