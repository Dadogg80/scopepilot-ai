# ScopePilot AI

An MVP. It runs locally. The backend is also deployed to Azure Container Apps (ADR-080), with `runs/` on an Azure Files share. The Vercel frontend has not been updated yet (see "Deployment status" below). Plan: `ScopePilot_documentation_v04/docs/07-Development-Plan.md`.

| Folder | Contents |
| --- | --- |
| `backend/` | Python: the calculator now, the agent chain and FastAPI later |
| `frontend/` | Next.js UI (App Router, TypeScript), local; see `frontend/README.md` |
| `ScopePilot_documentation_v04/` | Documentation and synthetic mock data (`mockdata/`) |
| `archive/` | Older versions, not to be changed |

## Confidential documents

Real customer documents, such as contracts and proposals that have been sent, go in `private/` in the repository root. Git ignores `private/` and any folder named `customer-docs/`. This repository is planned to be public, so never force-add them, and never copy names, terms or prices from them into code, docs, mock data or agent instructions. Templates derived from them must be written from scratch with placeholders and synthetic examples.

## Setup

```bash
python3.12 -m venv .venv
```

```bash
.venv/bin/pip install -r requirements.txt
```

```bash
cp -n .env.example .env
```

Fill in `.env`, then sign in:

```bash
az login
```

```bash
.venv/bin/python backend/scripts/smoke_test.py
```

## Tests

```bash
.venv/bin/pytest
```

## Deployment status (13 December 2026)

Verified at inspection:

- Backend: Azure Container App `ca-scopepilot-api` in environment `cae-scopepilot`, resource group `rg-scopepilot`, Norway East. The latest active revision (`ca-scopepilot-api--0000004`) has 100 % of traffic, is `Provisioned` and `Healthy`, and `/health` returns HTTP 200.
- Storage: the Azure Files volume `runs` is mounted at `/app/runs`, and `RUNS_DIR=/app/runs`. The app has a system-assigned identity. Startup logs show no errors.
- Speech: a synthetic WAV sent through the local frontend proxy to this API returned HTTP 200 (ADR-073).
- Foundry: a synthetic Meeting Intelligence connectivity call through the current Azure container returned a structured object using its configured managed identity.
- Application Insights: the exporter configured and flushed a synthetic span successfully. Backend ingestion was not independently queried.
- The running image is unchanged. The proxy change and a local image build were not pushed to Azure Container Registry, so no new revision exists for them.

Not verified or not done:

- Survival of runs, approvals and documents across a new revision or restart.
- The complete Foundry workflow. No approval was granted and no contract was generated.
- Application Insights ingestion (exporter configuration and flush succeeded, but backend ingestion was not queried).
- The Vercel production deployment. Its URL redirects to Vercel SSO, so the frontend is not publicly reachable. The updated proxy is not deployed there.

### Frontend and Vercel configuration (ADR-081)

- The browser calls only same-origin `/api`. Next.js adds the backend key on the server. Never put the key in a `NEXT_PUBLIC_` variable or in client code.
- Set `SCOPEPILOT_FRONTEND_ORIGINS` (server-only) to the exact HTTPS origin of the frontend, for example `https://<frontend-host>`. Leave out paths, trailing slashes and wildcards. The local origins are always allowed. Set `SCOPEPILOT_API_URL` to the HTTPS origin of the backend, and make sure the key matches that backend.
- Vercel deployment protection (SSO) is an access guard for the deployment. It is not application authentication. The app still has no login (ADR-074), so do not treat it as a public or multi-user service.
- After the production origin is set, the frontend must be redeployed. That step needs owner approval and a Vercel CLI version of at least 47.2.2 (installed: 37.6.1).
