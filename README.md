# ScopePilot AI

An MVP. It runs locally. The backend is also deployed to Azure Container Apps (ADR-080), with `runs/` on an Azure Files share. Commit `1056ecb` and the configured production origin are deployed READY to Vercel; the production proxy has been tested. See "Deployment status" below.

| Folder | Contents |
| --- | --- |
| `backend/` | Python: the calculator now, the agent chain and FastAPI later |
| `frontend/` | Next.js UI (App Router, TypeScript), local; see `frontend/README.md` |
| `ScopePilot_documentation_v04/` | Documentation and synthetic mock data (`mockdata/`) |
| `archive/` | Older versions, not to be changed |

See the [V2 roadmap and product experience](ScopePilot_documentation_v04/docs/13-V2-Roadmap-and-Product-Experience.md) for the current owner-first priorities and redesign direction. The roadmap does not change runtime behaviour.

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

- Backend: Azure Container App `ca-scopepilot-api` in environment `cae-scopepilot`, resource group `rg-scopepilot`, Norway East. Revision `ca-scopepilot-api--0000005` runs `scopepilotacr.azurecr.io/scopepilot-api:git-1056ecb-task01b`, is `Provisioned`, and receives 100 % of traffic. A live `/health` request returned `{"status":"ok"}`.
- Storage: the Azure Files volume `runs` is mounted at `/app/runs`, and `RUNS_DIR=/app/runs`. A controlled same-image revision change previously preserved the synthetic run JSON, approval request JSON and proposal draft with identical SHA-256 checksums. After the new-image deployment, the same run and proposal remained readable through the protected production proxy with approval still pending. Maximum replicas remains 1.
- Speech: a synthetic WAV sent through the local frontend proxy to this API returned HTTP 200 (ADR-073).
- Foundry: a synthetic Meeting Intelligence connectivity call through the current Azure container returned a structured object using its configured managed identity.
- Application Insights: existing component `scopepilot-ai-resource-appinsights` is workspace-bound to `scopepilot-ai-resource-logs`. The 14-day query found recent AppRequests/AppDependencies and a matching synthetic run identifier in AppDependencies at 2026-12-13 20:20 UTC.
- The deployed image was built from commit `1056ecb` as `scopepilot-api:git-1056ecb-task01b` (`linux/amd64`, local image ID `sha256:a03f7a8233d58550a26bb38e12985e4112bc598c038b84b436a012312145a10b`); all 30 tracked Docker-copied files matched commit contents by SHA-256. ACR digest: `sha256:d0ea6fd530790ade54b9bc582b08ba788cc6d183e57db2681ecadbc259e8bf58`.
- The prior ACR image `git-19748e3317ba-runs` is no longer active. The new revision mounts Azure Files at `/app/runs`; `RUNS_DIR=/app/runs`, and the synthetic run, approval request and proposal remain available after deployment.
- A synthetic workflow completed all eight agent steps, produced a proposal, and is awaiting human approval. One earlier synthetic attempt was safely blocked by the proposal disclosure guard; a corrected transcript retry passed. No proposal was approved and no contract was generated.
- Vercel Production has `SCOPEPILOT_FRONTEND_ORIGINS=https://scopepilot-ai-liart.vercel.app`. Deployment `dpl_6ifKiVSVcVvrHZAATtkw4x4hbkuD` is READY and aliased to the production URL. Authenticated `vercel curl` read the synthetic run through the production proxy; a foreign Origin was rejected. Vercel SSO protection remains enabled.

Not verified or not done:

- Persistence across the new-image revision is verified through the run and proposal APIs. A separate restart test was not performed.

### Frontend and Vercel configuration (ADR-081)

- The browser calls only same-origin `/api`. Next.js adds the backend key on the server. Never put the key in a `NEXT_PUBLIC_` variable or in client code.
- `SCOPEPILOT_FRONTEND_ORIGINS` is set in Vercel Production to `https://scopepilot-ai-liart.vercel.app` (server-only). Leave out paths, trailing slashes and wildcards. The local origins are always allowed. Set `SCOPEPILOT_API_URL` to the HTTPS origin of the backend, and make sure the key matches that backend.
- Vercel deployment protection (SSO) is an access guard for the deployment. It is not application authentication. The app still has no login (ADR-074), so do not treat it as a public or multi-user service.
- Unauthenticated requests still redirect to Vercel SSO. The app has no user login (ADR-074); keep SSO protection enabled and do not treat the service as public.
