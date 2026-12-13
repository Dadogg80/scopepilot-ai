# ScopePilot AI

An MVP. It runs locally, and the backend also runs in Azure Container Apps (ADR-080), with `runs/` on an Azure Files share. Plan: `ScopePilot_documentation_v04/docs/07-Development-Plan.md`.

| Folder | Contents |
| --- | --- |
| `backend/` | Python: the calculator now, the agent chain and FastAPI later |
| `frontend/` | Next.js (not set up yet) |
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
