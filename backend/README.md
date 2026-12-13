# Backend

- `scopepilot/pricing.py`: deterministic calculator (`docs/06`, chapters 11 and 12).
- `scopepilot/mockdata.py`: reads mock data directly from `ScopePilot_documentation_v04/mockdata/`. The files are not copied.
- `scripts/smoke_test.py`: one test call to the model in Foundry.
- `scripts/try_meeting_agent.py`: sends a fictional transcript to the Meeting Intelligence agent.
- `scopepilot/agents/foundry_client.py`: `call_agent`, the shared way to call a Foundry agent.
- `scopepilot/orchestrator.py`: Meeting Intelligence, Scope & Requirements, Solution Architect, then Estimation (the last two get the component library). Stops if the scope is `blocked`.
- `scopepilot/telemetry.py`: OpenTelemetry tracing to Application Insights. Off unless `APPLICATIONINSIGHTS_CONNECTION_STRING` is set in `.env`; message content is not recorded.
- `scopepilot/guards.py`: enforces ADR-066 in code. Blockers about budget, volumes, deadline or integrations alone never stop the chain. `move_deferred_requirements` moves requirements about a later phase to out of scope (ADR-077).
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
- `scopepilot/api.py`: local FastAPI layer. Start it with `uvicorn scopepilot.api:app --app-dir backend --host 127.0.0.1 --port 8000`; the endpoints are listed at `/docs` when `API_DOCS=1` is set in `.env` (local development only; paste the API key in "Authorize"). No login, so never expose it.
- `scripts/run_chain.py`: runs the chain on golden case 01 and saves the result in `runs/` (gitignored). `--start-date YYYY-MM-DD` sets the project start for resource planning (default: next Monday).
- `tests/`: run with `.venv/bin/pytest` from the root folder. Tests that call the real agents are skipped; run them with `.venv/bin/pytest -m llm`.

A discount is taken only from the IP fee, and never so much that the reuse price drops below the floor price. A larger discount is rejected.
