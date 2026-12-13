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

Open http://localhost:3000 or http://127.0.0.1:3000. The browser calls same-origin `/api` routes. Next.js adds the key on the server and forwards requests to http://127.0.0.1:8000 by default. A server environment variable takes precedence over the root file. To target a trusted remote backend, set `SCOPEPILOT_API_URL` in `frontend/.env.local` to its HTTPS origin and restart Next.js. The key must match that backend. The old NEXT_PUBLIC_API_URL setting is unused.

Run `npm run typecheck` and `npm test` to check the frontend.

There is no login. Both servers listen on 127.0.0.1 only; do not host this before authentication exists (ADR-061, ADR-074).

## Design system

Defined in `app/globals.css`: ink for text and primary actions, accent (teal) for progress and selection, ok/warn/bad only for status; `.card`, `.data`, `Chip` and the A4-like `Document` as shared building blocks; a sidebar with recent runs as the app shell (a collapsible menu on small screens); `lib/format.ts` for amounts and dates; `*-fill` colours for bars and gauges. On the review page the internal figures come first, the customer view second, and a sticky decision panel only enables a button when its requirements (name, ticked warnings, comment) are met. Internal figures are always labelled and never part of the customer view.
