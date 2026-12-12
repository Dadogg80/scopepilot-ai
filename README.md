# ScopePilot AI

An MVP that runs locally. Plan: `ScopePilot_dokumentasjon_v04/docs/07-Development-Plan.md`.

| Folder | Contents |
| --- | --- |
| `backend/` | Python: the calculator now, the agent chain and FastAPI later |
| `frontend/` | Next.js (not set up yet) |
| `ScopePilot_dokumentasjon_v04/` | Documentation and synthetic mock data (`mockdata/`) |
| `archive/` | Older versions, not to be changed |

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
