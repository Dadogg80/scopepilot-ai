# Backend

- `scopepilot/pricing.py`: deterministic calculator (`docs/06`, chapters 11 and 12).
- `scopepilot/mockdata.py`: reads mock data directly from `ScopePilot_documentation_v04/mockdata/`. The files are not copied.
- `scripts/smoke_test.py`: one test call to the model in Foundry.
- `scripts/try_meeting_agent.py`: sends a fictional transcript to the Meeting Intelligence agent.
- `scopepilot/agents/foundry_client.py`: `call_agent`, the shared way to call a Foundry agent.
- `scopepilot/orchestrator.py`: Meeting Intelligence, Scope & Requirements, Solution Architect, then Estimation (the last two get the component library). Stops if the scope is `blocked`.
- `scopepilot/telemetry.py`: OpenTelemetry tracing to Application Insights. Off unless `APPLICATIONINSIGHTS_CONNECTION_STRING` is set in `.env`; message content is not recorded. In Azure the connection string is a Container App secret. Ingestion was verified in the existing linked workspace: a synthetic run identifier appeared in `AppDependencies` at 2026-12-13 20:20 UTC.
- Azure deployment (13 December 2026): revision `ca-scopepilot-api--0000005` runs image `scopepilotacr.azurecr.io/scopepilot-api:git-1056ecb-task01b`, ACR digest `sha256:d0ea6fd530790ade54b9bc582b08ba788cc6d183e57db2681ecadbc259e8bf58`. `/health` returned `{"status":"ok"}`; Azure Files remains mounted at `/app/runs` with `RUNS_DIR=/app/runs`. The synthetic run and pending proposal remained readable after deployment.
- `scopepilot/guards.py`: enforces ADR-066 in code. Blockers about budget, volumes, deadline or integrations alone never stop the chain. `move_deferred_requirements` moves requirements about a later phase to out of scope (ADR-077).
- Clarification-only revisions reconcile the new scope against the previous snapshot before estimation: omitted requirements and exclusions and unrelated assumptions are retained. Changes and additions must reference the answered question's source ID; only a complete answer can remove a previously linked assumption. Unattributed additions, or an exclusion conflicting with a retained requirement, block the run for review. The previous approved proposal remains historical. Revisions use the selected run and its ancestors, never a newer sibling. For explicit confirmed concurrency or monthly meeting counts, the Scope agent receives the values as structured evidence. A missing or conflicting count in scope blocks downstream estimation and keeps that answer from being marked resolved.
- `scopepilot/estimate_checks.py`: recomputes the estimate's totals and rejects invalid ranges or reuse hours that differ from the library.
- `scopepilot/pricing_tool.py`: the `calculate_pricing` function tool for the Financial agent. The model passes only the market.
- `scopepilot/plan_checks.py`: checks the resource plan against `team.json` (no overbooking or double booking, hours add up). A plan that fails is not passed on.
- `scripts/setup_financial_agent.py`: run once to give the Financial agent the function tool (the portal cannot).
- `apply_single_ui_task` in `guards.py`: merges the estimate's UI tasks into one of at most 24 h.
- The last step is a Risk & Quality review. Its report is internal; a blocking report stops the chain.
- `scopepilot/proposal.py`: builds the Public Proposal DTO from a whitelist, checks the draft for internal information and renders it with `mockdata/proposal-template.md`. The draft is never sent.
- `scopepilot/approvals.py` and `scripts/approve.py`: the owner's approval. A draft waits in `runs/approvals/` until it is approved, rejected or sent back; decisions go to `audit.jsonl`.
- `templates/` and `scopepilot/contract.py`: the proposal and contract templates. `approve.py contract ID` writes a contract draft for an approved proposal; no LLM, never sent.
- `scopepilot/transcription.py` and `scripts/transcribe.py <audio>`: post-meeting transcription (Norwegian and English, speakers, timestamps). `run_chain.py --audio FILE --customer NAME --project NAME` runs the chain on a recording. Record only with consent.
- `scopepilot/api.py`: local FastAPI layer. Start it with `uvicorn scopepilot.api:app --app-dir backend --host 127.0.0.1 --port 8000`; the endpoints are listed at `/docs` when `API_DOCS=1` is set in `.env` (local development only; paste the API key in "Authorize"). It has no login of its own. Locally it listens on 127.0.0.1 only. In Azure every route except `/health` requires `X-API-Key` and fails closed if the key is missing (ADR-079, ADR-080); do not expose the API without authentication (ADR-074).
- `scripts/run_chain.py`: runs the chain on golden case 01 and saves the result in `runs/` (gitignored). `--start-date YYYY-MM-DD` sets the project start for resource planning (default: next Monday).
- `tests/`: run with `.venv/bin/pytest` from the root folder. Tests that call the real agents are skipped; run them with `.venv/bin/pytest -m llm`.
- `Dockerfile` (repository root): the image for Azure Container Apps (ADR-080). `RUNS_DIR` sets where runs, approvals and the audit log are stored (default `runs/`). In Azure it is `/app/runs` on an Azure Files share. Run one replica only: the files have no locking across replicas.
- Secrets (the API key and the Application Insights connection string) are Container App secrets. They are never in the image or the repository. Swagger stays off when the API key is set (ADR-079).
- `GET /health` returned HTTP 200 on the current Azure revision (`ca-scopepilot-api--task01b-files-check`, 13 December 2026).
- A synthetic Meeting Intelligence call returned a structured response from the current Azure container using its configured managed identity.
- A synthetic API run completed the eight agent steps and is awaiting human approval. Its proposal is readable through the API. No approval or contract was created.
- The synthetic run JSON, approval request JSON and proposal draft retained identical SHA-256 checksums across a controlled same-image revision change on the Azure Files mount.

A discount is taken only from the IP fee, and never so much that the reuse price drops below the floor price. A larger discount is rejected.
