# Document 07 – Development & Implementation Plan

**Project:** ScopePilot AI (proposed project name)  
**File name:** `07-Development-Plan.md`  
**Revision:** v0.4  
**Date:** 12 December 2026  
**Status:** Draft for review

Development shall be carried out incrementally. Each milestone shall result in working, testable functionality.

## MVP plan (12 December 2026, takes precedence over the milestones)

The MVP is for one user, runs locally and is not enterprise. PostgreSQL, Entra ID and Container Apps are deferred until they are needed, and JSON/files are enough. Foundry is already set up with GPT-4.1 mini, so there is no "test Foundry" step.

**Step 0: repo and foundation**

1. Create a public GitHub repo (portfolio) with secret scanning and push protection switched on.
2. Add `AGENTS.md`, `CLAUDE.md` and `.gitignore` (already exist locally).
3. Set up Python venv, Foundry SDK and `.env` (never in git).
4. One test call against the Foundry model.

**Step 1: calculators and test data.** Deterministic calculators with unit tests (T-036, T-037), mock data (`mockdata/`) and golden case 01.

**Step 2: the agent chain.** Orchestrator, Meeting Intelligence, Scope & Requirements, Solution Architect, Estimation, Resource Planning, Financial, Risk & Quality (light) and Proposal, with a stop for approval. Each agent is hosted in Foundry Agent Service (ADR-065): instructions and JSON schema are set in the Foundry portal from the matching `agents/*.md` file, and the Python backend calls the agent by name or ID via `AIProjectClient`. The owner writes the agent code. See `03-Agent-Architecture.md` chapters 12b and 13.

**Step 3: local UI.** Next.js runs locally as the MVP UI (ADR-004). The connection to Python/Foundry goes through a small FastAPI service (ADR-062). PostgreSQL, Prisma, Entra ID and hosting are deferred.

**Hosting after the MVP:** Next.js frontend on Vercel (free tier), agent chain/backend on Azure with credits (ADR-061).

**Later:** Setup, Team Management and Technical Knowledge as separate agents. Cost cap per run (tokens) and possible consolidation of agents. Local secret scanning (pre-commit, gitleaks).

## Azure and Vercel status (13 December 2026)

Verified: the backend revision in Azure Container Apps is healthy, `/health` returns HTTP 200, `runs/` is mounted on Azure Files, a synthetic WAV transcribes through the current API, and a synthetic Meeting Intelligence call returns a structured response through managed identity. The local frontend proxy reaches Azure (ADR-081, local only). Application Insights exporter configuration and force-flush succeed; ingestion remains unverified.

Not done or not verified: the new image has not been pushed to Azure Container Registry; survival of data across a new revision; the Foundry workflow end to end (no approval granted, no contract generated); Application Insights ingestion; the Vercel production deployment (behind SSO, the updated proxy not deployed).

Remaining gates and acceptance criteria:

1. Complete the ACR authentication confirmation, push the local image and create a new revision. Acceptance: the new revision is healthy, `/health` returns HTTP 200, and synthetic run, approval and document files created before the revision change remain present after it.
2. Use a Vercel CLI version of at least 47.2.2, set the production frontend origin, and redeploy the frontend. Acceptance: a request from the production origin succeeds through the proxy, and a request from any other origin is refused.
3. Run the Foundry workflow up to the approval gate with synthetic data. Create a contract only after explicit human approval. Acceptance: each Foundry call result is recorded in the run.
4. Verify Application Insights ingestion. Acceptance: a traced run appears in the component.

The milestone table above is unchanged; it does not track these Azure steps.

The milestones below are the target plan and remain valid as the order for extensions after the MVP.

## Milestone 0 – Technical foundation

Establish the GitHub repository, documentation structure, development environment, environment variables, database configuration and secure access to the existing Microsoft Foundry project.

The existing Azure account and Foundry project shall be reused where appropriate.

Available model, SDK, authentication, costs and relevant Foundry features shall be verified. The Foundry project with GPT-4.1 mini is already set up (see the MVP plan). Only one test call is required to confirm endpoint, deployment name, SDK version and support for structured output and tool calling. Cost limits and credit are followed up through a cost cap per run.

Approved: reuse the existing Foundry project and model deployment. Start with explicit, application-controlled orchestration. Magentic, A2A or a specific workflow mechanism is not a mandatory dependency until the need and compatibility have been demonstrated.

## Milestone 1 – First vertical delivery

Implement Next.js, TypeScript, PostgreSQL, Prisma, authentication, dashboard, project register, orchestrator chat and basic observability.

**Acceptance criterion:** The user can create a fictitious project, communicate with the orchestrator and get answers based on the project's actual registered data.

## Milestone 2 – Setup and knowledge base

Implement Setup Agent, Team Management, competence register, resource availability, manual registration, structured file import and a curated technical knowledge library.

**Acceptance criterion:** The user can establish a complete fictitious employee team and approve technical reference estimates.

## Milestone 3 – Meeting handling and requirements

Implement meeting import, transcription, source references, decision register, requirements model, PRD generation, document editing and approval.

**Acceptance criterion:** The system produces a traceable and editable PRD from a synthetic customer meeting.

## Milestone 4 – Architecture and estimation

Implement Solution Architect Agent, Estimation Agent, technical reuse, task breakdown, work packages and estimate versioning.

**Acceptance criterion:** An approved PRD can be translated into documented solution architecture and a complete task-based estimate.

## Milestone 5 – Resource planning and finance

Implement availability, percentage allocation, delivery forecasts, risk analysis, cost calculation, target margin and discount alternatives.

**Acceptance criterion:** The system can calculate a realistic delivery forecast and an economically justified price proposal based on registered fictitious data.

## Milestone 6 – Customer proposal and change management

Implement Proposal Agent, proposal versioning, approvals, email drafts and possible controlled email sending.

Implement new scopes, change orders and reuse of relevant project history.

**Acceptance criterion:** The system produces an approvable customer proposal and handles a subsequent project phase without overwriting earlier agreements.

## Milestone 7 – End-to-end testing

Carry out a complete fictitious consulting project with customer meetings, new requirements, resource constraints, price negotiations and change requests.

| Milestone | Name | Status |
| --- | --- | --- |
| 0 | Technical foundation | Planned |
| 1 | Vertical delivery | Planned |
| 2 | Setup and knowledge | Planned |
| 3 | Meetings and requirements | Planned |
| 4 | Architecture and estimate | Planned |
| 5 | Resources and finance | Planned |
| 6 | Proposals and changes | Planned |
| 7 | End-to-end testing | Planned |

This is a proposed implementation order, not a time-scheduled progress plan or an estimate of development actually carried out.

## Requirements carried over from the V3 plan

V3 had a phased plan (phases 0–4). Content not covered by the V4 milestones is carried over here and shall be linked to the milestones during planning.

- **To milestone 0 (V3 phase 0):** Confirm the exact model deployment in Foundry, quota, agent APIs, orchestration options, region, trial expiry and remaining credit. Verify current Microsoft documentation before choosing A2A or framework. Set up cost alerts (alerts are not hard spending caps).
- **To milestone 1 (V3 phase 1):** Start with a synthetic brief, explicit orchestration and structured contracts. Use local fixtures for employees, rates and catalogue. Build deterministic calculators and schedule validation. Run locally where possible.
- **To milestones 2–5 (V3 phase 2):** Authenticated persistence, data with validity period, catalogue of reusable components, run status and bounded retry logic. Add traceability and tests.
- **To milestones 1, 3 and 6 (V3 phase 3):** Internal dashboard with brief registration, clarification, step status, scope editor, resource plan, private finance view, customer proposal preview, approval and export. The backend owns credentials and access control.
- **After milestone 7 (V3 phase 4, production readiness):** Validate privacy, any tenant boundaries, identity, monitoring, retention, backup, deployment and cost control. Establish a feedback loop between actual and estimated hours.

## Approved technology choices linked to the milestones

| Milestone | Choice |
| --- | --- |
| 1 | Microsoft Entra ID for the internal user. PostgreSQL-based job queue with a separate worker. Local PostgreSQL via Docker |
| 3 | Azure AI Speech with post-processing of recordings. Basic RAG without a separate vector database |
| 6 | Resend behind the `EmailService` interface, with approval and idempotency keys. Test sendings to controlled addresses |
| After 7 | Azure Container Apps, Azure Database for PostgreSQL, Key Vault and Application Insights at rollout |
