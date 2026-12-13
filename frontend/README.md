# Frontend

Next.js (App Router, TypeScript, Tailwind) on top of the local API. Pages: new run, run status, and proposal review with approval and contract draft.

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

Open http://localhost:3000. `NEXT_PUBLIC_API_URL` (see `.env.example`) points to another API address. Checks: `npm run typecheck` and `npm test`.

There is no login. Both servers listen on 127.0.0.1 only; do not host this before authentication exists (ADR-061, ADR-074).

## Design system

Defined in `app/globals.css`: ink for text and primary actions, accent (teal) for progress and selection, ok/warn/bad only for status; `.card`, `.data`, `Chip` and the A4-like `Document` as shared building blocks; a sidebar with recent runs as the app shell. Internal figures are always labelled and never part of the customer view.
