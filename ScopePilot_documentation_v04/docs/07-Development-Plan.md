# Document 07 – Development & Implementation Plan

**Project:** ScopePilot AI (proposed project name)  
**File name:** `07-Development-Plan.md`  
**Revision:** v0.4  
**Date:** 12 December 2026  
**Status:** Draft for review

Development shall be carried out incrementally. Each milestone shall result in working, testable functionality.

## Current V2 sequencing (15 December 2026)

The [V2 roadmap and product experience](13-V2-Roadmap-and-Product-Experience.md) is the current priority order. First stabilise the owner's existing end-to-end flow and redesign the entry and protected workspace. Then plan PostgreSQL and resumable runs, private Blob artefacts, Setup-first agent integration, and Resend with version-bound acceptance and contracts. Entra invitations, guests and additional users come after the owner workflow passes; preserve access protection and plan workspace ownership from the first data model. The historical milestones and deployment notes below are retained as context, not instructions to enable multi-user access in the first V2 release.

The [private company NOK pricing basis](14-Private-Company-Pricing.md) explains rate versioning and the activation gate for the owner-approved card. Configured native NOK costs and validation are required before activation; no private rates are stored in the repository.

## Current engineering handoff — Task 06 (14 December 2026)

**Later deployment checkpoint (14 December 2026):** See [Azure backend CI/CD runbook](08-Azure-CICD-Runbook.md) for the subsequent manual stop-before-start rollout, outstanding verification and proposed automation activation gates. The earlier rollout caveat below remains historical context.

**Resume here in the next development session.** Tasks 04 and 05 are included in source commit `9040536ad066f60ea589a50baadcfb37c9737961`, which matched local `HEAD`, `origin/main`, and GitHub `main` during Task 06A. The full backend suite passed (237 passed, 1 deselected). A Linux/AMD64 image was pushed to the existing ACR as `scopepilotacr.azurecr.io/scopepilot-api:git-9040536ad066f60ea589a50baadcfb37c9737961`, digest `sha256:4d939f8f3ff1f5a907b8b1eb1985800df555b5c75195a5e308dd9af0a78c626c`.

Task 06A deployed revision `ca-scopepilot-api--0000007`; it is Healthy with 100% traffic, and direct `/health` returned `{"status":"ok"}`. The deployment retained system-assigned Managed Identity, `RUNS_DIR=/app/runs`, the existing Azure Files `runs` share mounted with `nobrl`, and the 0–1 replica limit. The previous revision `ca-scopepilot-api--0000006` remains available but inactive with zero replicas. Authenticated diagnostics GET and bounded deep POST succeeded through the Vercel production proxy. Azure Files diagnostics passed its synthetic temporary-file probe. Managed Identity and Foundry metadata checks remain `unknown`; no agent inference was run.

The read-only production record manifest matched before and after deployment (`be314caf3669dbd63966c272236a7310b2f6a09acb0da50b33a564aaeb5fd0d9`): four run records (three awaiting approval, one blocked), three awaiting-approval requests, and no startup-recovery candidates, preparing requests, or duplicate pending lineages. No approval or production record was changed.

**Cutover caveat:** Ingress was disabled and the old revision was deactivated before the image update. ACA nevertheless briefly brought up both revisions after that update. Ingress remained disabled; both revisions were then stopped and only revision 0000007 was activated. The final state is one running new-revision replica and a stopped old revision, and the record manifest is unchanged. This verifies the final state and data preservation, but not a guaranteed no-overlap rollout procedure. Determine and verify a reliable stop-before-start ACA procedure before the next deployment; do not claim that the image-update operation itself prevents overlapping writers.

The owner accepted the single-user MVP architecture: retain the 0–1 scale and `nobrl`, use a controlled single-writer deployment with short downtime, and defer distributed locking until multi-client or multi-replica operation is required. The same-client synthetic `flock` contention and process-termination release probe passed; it is not evidence of cross-client locking. BL-07 tracks future distributed-locking support.

| Phase | Status | Remaining work |
| --- | --- | --- |
| 06A – Backend production deployment | **Deployed with rollout-procedure caveat** | Revision 0000007 is live. Before the next rollout, prove that ACA can stop all old writers before starting the replacement; preserve the current 0–1 limit and rollback revision. |
| 06B – Foundry agent instructions and evaluation | **In progress — scope agent checkpoint verified in Playground** | Finish the budget-conflict wording, complete the batch evaluation, and verify the active agent version through a synthetic application run. |
| 06C – Final QA, security and production acceptance | Pending | Complete remaining release gates, full regression suites, security/privacy review, coordinated production verification and owner acceptance. |

### Task 06B checkpoint — Scope & Requirements

- **Active Foundry baseline.** Version 15 of `scope-requirements-agent` was verified after reloading Foundry. It restores the exact version 9 system prompt after candidate versions 10–14 failed to reliably retain both values in the budget-conflict replay. The model deployment is `gpt-4.1-mini`.
- **Synthetic checks.** Version 8 accepted EUR 22,000 as confirmed despite a previous EUR 18,000 answer. Four version 9 Playground traces covered a complete, partial, missing, and conflicting budget answer. A fresh version 15 replay produced one nonblocking `open_questions` entry with both amounts and returned `ready` with an empty `blocking_reasons` array. The entry still contained the original generic budget question before the reconciliation question. A strict single-question check remains open.
- **Batch evaluation.** The portal setup targeted version 9 with 15 synthetic rows and the planned dataset `scopepilot-06b-synthetic-clarifications-v9`. `Relevance` and `Task adherence` showed as configured, but `Next` stayed disabled at `Criteria`. The existing-traces route reported that the Foundry project's managed identity needs `Monitoring Reader` on Application Insights. The batch was not submitted and no role change was made.
- **Application verification.** The deployed backend source calls Foundry by agent name without pinning a version. Confirm `agent.version` in the Foundry trace for the next authorized synthetic application run. The Playground replay did not exercise the deployed application.

### Remaining release gates

- Harden and document the stop-before-start ACA procedure before the next deployment; the image update briefly started both revisions even though the old one had been deactivated. Do not scale above one replica or allow overlapping writers.
- Distributed Azure Files locking is deferred until multi-client or multi-replica operation is required. The single-client `flock` probe is not a cross-client guarantee.
- Inspect existing duplicate pending approvals read-only, establish trustworthy lineage and prepare a reconciliation dry run. Obtain owner approval before modifying production records. Preserve approved proposals, documents and audit history.
- Review privacy and retention of local meeting drafts/audio, explicit discard and cleanup, browser storage failures, and the distinction between owner recording-consent confirmation and individual participant consent. The proposed seven-day retention policy is pending owner approval; no retention policy is approved or implemented.
- Test recording/navigation safeguards, autosave, recoverable audio and transcription retry on a physical mobile device. Verify persistence separately across a backend restart.
- Complete Foundry metadata pagination and agent/model diagnostics. Review accessibility, contrast, keyboard and screen-reader behavior, and the reported jsdom navigation warning.
- Run full backend/frontend regression suites, TypeScript checks and production build; complete code, security, data-integrity and UX reviews. Verify coordinated frontend/backend/Foundry compatibility using synthetic data only.

**Reported test baseline:** Task 05 and Task 06A backend validation: 237 passed, 1 deselected; Task 05 frontend suite: 158 tests passed, TypeScript and production build passed. Task 06A.1 file-lock/recovery regressions: 4 passed, 27 deselected. Task 06A verified Linux/AMD64 image metadata, ACR digest, live health, Vercel diagnostics proxy, Azure Files temporary-file probe and unchanged production record hashes. Deep Managed Identity/Foundry metadata checks remain unknown. Task 06A did not synchronize Foundry instructions or run inference. See the Task 06B checkpoint for subsequent Foundry changes and Playground tests.

**Continuation rules:** Read AGENTS.md and verify actual Azure, Vercel and Git state before repeating completed work. Do not introduce PostgreSQL, Prisma, IaC or new Azure resources. Do not change runtime models, approve proposals, reconcile production records, synchronize Foundry instructions or run paid inference without the applicable owner authorization. Keep the existing mount and replica limit. Do not deploy again until the no-overlap ACA stop-before-start procedure is verified. This handoff is documentation only and does not authorize additional execution.

### Registered backlog

Priority is a proposed ordering for owner review: P0 is a production-acceptance or data-integrity gate; P1 is required quality/functionality; P2 is follow-up validation or improvement; P3 is deferred future capability.

| ID | Origin | Priority | Status | Backlog item and acceptance criteria |
| --- | --- | --- | --- | --- |
| BL-01 | Task 01 | P1 | Pending | Verify backend persistence independently across a restart; synthetic run and approval artifacts remain unchanged and readable afterward. |
| BL-02 | Task 02 | P1 | Pending | Complete Foundry agent metadata pagination and model/deployment verification; required inventory is verified without inference. |
| BL-03 | Task 02 | P2 | Pending | Review least-privilege Azure, ACR, Docker and Application Insights diagnostics; required checks work without broad roles or exposing secrets. |
| BL-04 | Task 02 | P2 | Pending | Bound potentially hanging Azure Files diagnostics; a stalled operation times out and reports unknown/degraded without blocking health or cleanup. |
| BL-05 | Task 03 | P1 | Pending | Verify Settings and System Status in production; status, error, stale and export behavior match the documented contract. |
| BL-06 | Tasks 03–04 | P2 | Pending | Review accessibility, contrast, keyboard, screen-reader behavior and jsdom warnings; resolve verified issues and run focused regression checks. |
| BL-07 | Task 04 | P3 | Deferred — future scaling | Before multi-client or multi-replica operation, implement and verify distributed Azure Files locking across independent clients, including crash release and contention. |
| BL-08 | Task 04A | P0 | Pending | Inventory duplicate approvals read-only, produce a lineage-aware reconciliation proposal, and change records only after explicit owner approval with audit history preserved. |
| BL-09 | Task 04A | P1 | Pending | Verify run lineage, approval lifecycle and dashboard metrics in production using synthetic/read-only checks; pending approvals remain unapproved. |
| BL-10 | Task 04B | P2 | Pending | Verify blocked-transcript editing on a physical mobile device; edits, source spans and recovery work at supported viewport sizes. |
| BL-11 | Task 04C | P2 | Pending | Verify the active interview guide on a physical mobile device; guide progress and transcript/recording views remain usable without submitting local ticks. |
| BL-12 | Task 04D | P2 | Pending | Verify recording safeguards, autosave and recovery on physical mobile devices; navigation warnings and recoverable local data behave as documented. |
| BL-13 | Task 04D | P1 | Pending owner approval | Decide IndexedDB privacy, retention and automatic expiry; the proposed seven-day retention policy remains unapproved until the owner records a decision. |
| BL-14 | Task 04D | P1 | Pending | Define durable recording-consent confirmation and evidence requirements; distinguish owner capture confirmation from individual participant consent. |
| BL-15 | Task 05 | P1 | Pending | With owner authorization, synchronize approved Foundry agent instruction/schema changes and run synthetic evaluations; preserve runtime models and approval safeguards. |
| BL-16 | Tasks 05/07 | P0 | In review | Complete owner-confirmed answers converge across repeated questions without losing history or provenance; partial answers and genuinely new material risks remain visible, and unaffected agent outputs are reused. The local Foundry instruction updates are not deployed. |
| BL-17 | Task 06 | P0 | Pending | Complete integrated QA, security review and production acceptance; all release gates pass and the owner explicitly accepts outstanding limitations. |
| BL-18 | Task 07 | P0 | In review | PR #11 cleared all five findings on a stored draft; a fresh app run exposed another dashboard phrase variant. Cover it with synthetic regression and add explicit saved-draft revalidation without calling agents or touching the original run. |
| BL-19 | Production QA | P1 | Verified | PR #10 deployed; a production replay confirmed that repaired estimation reached Plan and all eight stages completed. Proposal validation remains a separate issue under BL-18. |
| BL-20 | Production QA | P1 | Pending | Add durable result checkpoints and resume from the last validated step; verify proposal-only regeneration and unchanged approvals on synthetic data. |
| BL-21 | Owner review | P1 | In review | See [proposal revision and implementation handoff](11-Proposal-Revision.md). Discuss impact, explicitly preview and save bounded editorial revisions, and use the approved proposal for a traceable implementation checklist. A first, additive scope revision is in review: confirmed requirement, re-estimation and a separate draft. General changes and production acceptance remain open. |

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

Verified: Azure Container Apps revision `ca-scopepilot-api--0000005` runs the source-matched image, is Provisioned and receives 100 % traffic with one replica; `/health` returned `{"status":"ok"}`. `runs/` is mounted on Azure Files, `RUNS_DIR=/app/runs`, and the synthetic run and proposal remained readable after deployment. Speech and a synthetic Meeting Intelligence call work through the current API. The full chain remains at `awaiting_approval`; no approval or contract was created. Vercel Production is READY, its exact origin is configured, and the protected production proxy retrieved the run and proposal after deployment. Application Insights ingestion is verified: the matching synthetic run identifier appeared in `AppDependencies` in the existing linked workspace.

Not done or not verified: a separate restart test was not performed. The pending proposal still requires human approval.

Remaining gates and acceptance criteria:

1. If desired, separately test persistence through a restart. Acceptance: the synthetic run and pending approval/proposal artifacts remain present afterward.

The milestone table above is unchanged; it does not track these Azure steps.

The milestones below are the earlier target plan; the [current V2 roadmap](13-V2-Roadmap-and-Product-Experience.md) takes precedence for the order of extensions after the MVP.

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
| Owner-first V2 | Keep current access protection. PostgreSQL for new projects, durable stage results and a separately claimed job queue; confirm local setup and backend data access in the persistence design. |
| Later multi-user release | Entra ID invitation and guest flow after owner-path acceptance and isolation tests. |
| 3 | Azure AI Speech with post-processing of recordings. Basic RAG without a separate vector database |
| 6 | Resend behind the `EmailService` interface, with approval and idempotency keys. Test sendings to controlled addresses |
| After 7 | Azure Container Apps, Azure Database for PostgreSQL, Key Vault and Application Insights at rollout |
