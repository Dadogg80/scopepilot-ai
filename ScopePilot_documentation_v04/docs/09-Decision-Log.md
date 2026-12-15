# Document 09 – Architecture Decision Records & Decision Log

**Project:** ScopePilot AI (proposed project name)  
**File name:** `09-Decision-Log.md`  
**Revision:** v0.4  
**Date:** 12 December 2026  
**Status:** Draft for review

## 1. Decision register

All significant product, technical and commercial decisions shall be documented with a unique ID, date, context, decision, justification, consequence and status.

**ADR-086 (15 December 2026) — Owner-first V2 and separate product entry.** The owner chose to make the full single-owner workflow reliable before adding invitations or users and asked for a quieter, professional first screen separate from the personal workspace. Keep current access protection, design workspace ownership for later expansion, and do not put live records on the product entry. Durable runs, private Blob artefacts, Setup-first agent wiring, Resend, versioned acceptance and contracts remain V2 scope. The [V2 roadmap](13-V2-Roadmap-and-Product-Experience.md) sets the proposed implementation order and acceptance gates; this decision does not approve provisioning or rollout.

| ID      | Decision                                             | Status                |
| ------- | ---------------------------------------------------- | --------------------- |
| ADR-001 | Internal application for one user in the MVP         | Approved              |
| ADR-002 | Synthetic customers, projects and employees          | Approved              |
| ADR-003 | Microsoft Foundry as agent platform                  | Approved              |
| ADR-004 | Next.js and TypeScript                               | Planned technical choice, used as the UI in the MVP (locally) |
| ADR-005 | Integrated frontend and backend                      | Approved direction    |
| ADR-006 | PostgreSQL and Prisma                                | Planned technical choice, deferred in the MVP (JSON/files first) |
| ADR-007 | Dashboard as the main interface                      | Approved              |
| ADR-008 | Orchestrator chat available from all pages           | Approved              |
| ADR-009 | Central orchestration with specialist roles          | Approved              |
| ADR-010 | High degree of agent autonomy                        | Approved              |
| ADR-011 | Automatic start with pause function                  | Approved |
| ADR-012 | Approval before external communication               | Approved              |
| ADR-013 | Approval of changes to authoritative data            | Approved              |
| ADR-014 | Several parallel scopes per project                  | Approved              |
| ADR-015 | History and versioning of approved agreements        | Approved              |
| ADR-016 | Explicit registration of excluded functionality      | Approved              |
| ADR-017 | Traceability to meeting sources and documents        | Approved              |
| ADR-018 | Norwegian and English transcription                  | Approved              |
| ADR-019 | Speaker diarization                                  | Approved requirement  |
| ADR-020 | Curated technical knowledge library                  | Approved              |
| ADR-021 | Reuse of existing components                         | Approved              |
| ADR-022 | Resource allocation across projects                  | Approved              |
| ADR-023 | 35 % as standard target margin                       | Approved              |
| ADR-024 | Configurable margin alerts                           | Approved and confirmed by the owner: green ≥ 35 %, yellow 25–35 %, red < 25 % |
| ADR-025 | Strategic discounts are stored with justification    | Approved              |
| ADR-026 | No automatic carry-over of discounts                 | Approved              |
| ADR-027 | 14-day standard proposal validity                    | Approved              |
| ADR-028 | Customer-oriented level of detail in proposals       | Approved              |
| ADR-029 | Editable and versioned AI documents                  | Approved              |
| ADR-030 | RAG as strategic architectural direction             | Approved direction |
| ADR-031 | Simple data storage and information retrieval in the MVP | Approved: basic RAG, no vector database |
| ADR-032 | Dedicated email communication                        | Planned               |
| ADR-033 | Resend as email provider                             | Approved |
| ADR-034 | Observability and tracing                            | Approved requirement  |
| ADR-035 | Separate agent specifications                        | Approved              |
| ADR-036 | Editable architecture diagrams                       | Approved              |
| ADR-037 | Advanced document editor is deferred                 | Approved              |
| ADR-038 | Advanced meeting coaching is deferred                | Approved              |
| ADR-039 | Invoicing and payment follow-up are deferred         | Approved              |
| ADR-040 | End-to-end test with synthetic customer              | Approved              |
| ADR-041 | ScopePilot AI as project name                        | Proposed              |
| ADR-042 | Internal calculation and customer price are kept separate. Proposal Agent only receives a validated, customer-facing projection (Public Proposal DTO) | Approved as a principle. The wording has not been reviewed by the owner |
| ADR-043 | Decimal arithmetic, currency validation, explicit rounding, rates with validity period, immutable calculation snapshots and rejection of missing rates | Carried over from V3, approved as a principle. The wording has not been reviewed by the owner |
| ADR-044 | Application-controlled, explicit orchestration with bounded, idempotent retries and step status persisted outside the model's context (cf. ADR-050 and ADR-052) | Carried over from V3, approved as a principle. The wording has not been reviewed by the owner |
| ADR-045 | Value-based pricing (including the commercial value of reusable IP, cf. V3 BR-07) is permitted. Internal cost, target-margin-based price and approved customer price are kept as three separate values | Approved |
| ADR-046 | Policy for missing information: block the affected task, not the whole project | Approved |
| ADR-047 | Azure AI Speech with post-processing of recordings as the first transcription solution | Approved |
| ADR-048 | Microsoft Entra ID for the internal user             | Deferred (the MVP has no login) |
| ADR-049 | Local development first, then Azure Container Apps   | Approved. The MVP runs locally. The backend has run in Container Apps since 13 December 2026 (ADR-080) |
| ADR-050 | PostgreSQL-based job queue with a separate worker process | Deferred (the MVP uses a simple chain) |
| ADR-051 | Resend behind the EmailService interface, classified as communication infrastructure | Approved |
| ADR-052 | Reuse the existing Foundry project (GPT-4.1 mini is deployed). Explicit orchestration first. No test step, just one test call | Approved |
| ADR-053 | Risk & Quality Agent: light in the MVP (one review after Financial). Full version (before and after finance and final check) later | Approved, changed 12 December |
| ADR-054 | Permanent technical agent IDs independent of numbering | Approved |
| ADR-055 | MVP scope: one user, local on a Mac, not enterprise. JSON/files instead of PostgreSQL, no Entra ID and no Container Apps until the need arises (the backend moved to Container Apps on 13 December 2026, ADR-080) | Approved |
| ADR-056 | The agents' MVP status: nine required (Meeting Intelligence kept separate from Scope & Requirements), three optional (Setup, Team Management, Technical Knowledge) that are replaced by mock files | Approved |
| ADR-057 | Reused components are priced on actual integration hours + 5 % buffer plus a component/IP fee of 30 % of the new-build value (alternative B). Reason: the customer shall not take the whole benefit of the owner's templates and reusable components, and the margin gives room for discounts elsewhere. Reinstates the idea in V3 BR-07 that reusable IP has value of its own. General rule set with variables per component in `06`, chapter 12. The IP percentage is not lowered automatically once the build cost has been earned back. The authentication example is kept separate as an illustration | Approved |
| ADR-058 | Buffer: 15 % on new work and 5 % on reuse, added to both cost and price (confirmed by the owner 12 December). Financial Agent never calculates itself | Approved |
| ADR-059 | Cost cap per run (tokens) and possible consolidation of agents. To be taken up later | Approved |
| ADR-060 | The repo is public (portfolio). GitHub secret scanning and push protection are switched on in step 0. Only synthetic data | Approved |
| ADR-061 | Hosting split after the MVP: Next.js frontend on Vercel (free tier), agent chain/backend on Azure with the owner's credits, since long agent runs may hit the time limits of Vercel functions. The MVP still runs locally | Approved |
| ADR-062 | A small FastAPI service connects the Next.js frontend (Vercel) to the Python agent chain (Azure). Applies to planning, no code yet | Approved |
| ADR-063 | Pricing model: internal cost from fixed monthly salaries (loaded × 1.14 × 1.14, 1,690 productive hours per year, senior ≈ EUR 46.14/h). Customer price from a rate card per market. Margin is the result. Thresholds 35/25 flag proposals. Cost / 0.65 is only a minimum-price check. The rates 70/40/30/45/35/60 are customer rates (example for a lower market). Replaces price = cost / 0.65 from 12 December | Approved |
| ADR-064 | The rate card for a lower market is kept (senior EUR 70/h etc.). Yellow margin (about 34 %) in cheaper markets is accepted. Yellow is a flag for the owner's review, not a block. Higher markets (NO/UK, senior about EUR 120/h) give green margin. Mock rate cards for NO/UK (senior 120, margin about 61.6 %) and ES/IT (existing card, margin about 34 %) are in `mockdata/rate-cards.json` and are open to adjustment | Approved |
| ADR-065 | The agents are hosted in Foundry Agent Service (model deployment `gpt-4.1-mini`). Instructions and the JSON output schema are configured in the Foundry portal, and the Python backend calls each agent by name or ID through `AIProjectClient`. The owner writes the agent code himself. Trade-off: prompts live outside Git, so each agent's instruction in `agents/*.md` is the source of truth and the Foundry configuration must mirror it. Rejected: agents defined in code (A) | Approved |
| ADR-066 | Only missing product scope blocks the agent chain. Open questions about budget, volumes, deadline or end date, and integrations are always non-blocking (`blocking: false`) and never appear in `blocking_reasons`. Implemented in Scope & Requirements Agent v6 and hardened in v7 (a HARD RULE in the instructions). The orchestrator also enforces it with a deterministic guard (`guard_overrides`), so the rule holds even if the model deviates. A missing critical customer requirement (for example no must-have requirements) still sets `status` to `blocked` | Approved |
| ADR-067 | All amounts come from the deterministic calculator. The Financial Agent calls it as the function tool `calculate_pricing` and passes only the market; the code holds the checked estimate, keeps the tool result as the price, and sets the approval flags itself. The tool is added to the agent with the SDK (`setup_financial_agent.py`), since the Foundry portal cannot define function tools | Proposed |
| ADR-068 | Agent output that can be checked is checked in code before the next step: estimate totals are recomputed and reuse hours must match the component library; new-build UI tasks are merged into one of at most 24 h (sized for small projects, to be reviewed before larger ones); a resource plan that overbooks or does not add up is not passed on | Proposed |
| ADR-069 | The Proposal Agent receives only the Public Proposal DTO, built from a whitelist. The code takes names, dates, exclusions and assumptions from the DTO when it renders the template, requires the price unchanged and blocks a draft with warnings or internal information. No proposal is drafted after a blocking Risk & Quality report | Proposed |
| ADR-070 | Approval in the MVP is file based: one request per proposal draft and an append-only audit log, decided with a command line script until FastAPI exists. Every warning is accepted by name with a justification, approval is bound to a hash of the document, and nothing is final or sent without it | Proposed |
| ADR-071 | The UI merge in ADR-068 is never silent when it matters: if it removes more than 8 h, approval requires an explicit acknowledgement, and the owner sees the original tasks and the price without the merge. Root cause: the Estimation Agent doubles UI work (per view and combined) despite its instructions | Proposed |
| ADR-072 | Proposals and contracts use the anonymized templates in `templates/`. Code renders them from a whitelisted DTO and the company profile (no LLM for the contract). The customer is shown a fixed price, payment terms and role allocation, but no hours, rates or margins; `valid_until` is chosen per proposal at approval. The contract is a draft that requires legal review and is never sent | Proposed |
| ADR-073 | The MVP transcribes with the Azure AI Speech fast transcription API (post-meeting, nb-NO and en-US, diarization), signed in with `az login`, without a storage account. The Foundry resource is in Norway East, where this API is not offered, so it uses a Speech resource in Sweden Central (West Europe did not accept new customers), set in `SPEECH_ENDPOINT`, with the Cognitive Services User role. Refines ADR-047 | Proposed |
| ADR-074 | The MVP API (ADR-062) is one local FastAPI process: runs execute in the background with file-based state, there is no login, it listens on 127.0.0.1, and other hosts and web origins are refused (CORS for localhost:3000). Authentication is required before any hosting | Proposed |
| ADR-075 | The MVP frontend is a small Next.js app (App Router, TypeScript, Tailwind) in `frontend/` that only talks to the local API; it holds no business logic and no secrets. Hosting on Vercel waits until authentication exists | Proposed |
| ADR-076 | The Estimation Agent outputs counts only and code computes the hours with a fixed sizing table. Internal cost comes from a cost base per market (`mockdata/cost-bases.json`), so cost and rates always belong to the same market. The UI merge guard of ADR-068 and ADR-071 is removed | Approved |
| ADR-077 | A functional requirement about a later phase (for example "evaluate version 2 after the MVP", "phase two") is moved to `out_of_scope` by `move_deferred_requirements` in `guards.py` before the architecture runs, and the move is listed in `guard_overrides`. Root cause: the Scope & Requirements Agent kept such an item as a requirement despite its instructions, the estimate had no task for it, and the Risk & Quality review blocked the run. The code enforces the existing rule that deferred work appears only in `out_of_scope`; the agent instructions are unchanged. The rule that code never unblocks a Risk & Quality report (`apply_risk_blocking`) is unchanged | Proposed |
| ADR-078 | A new run starts with a Prepare step (names, market, interview guide in English or Norwegian), then the meeting capture with the guide beside it, then a check of the transcript (implements FR-MTG-002). The guide is one typed file in the frontend; ticks stay in the browser and are not sent to the agents. `POST /runs/{id}/retry` accepts an optional transcript, and `GET /runs/{id}` returns the transcript, so that a blocked run can be edited and run again, and the customer's answers to open questions can be added to the transcript for a new run. Without a transcript, only a failed or blocked run can be run again; with one, any finished run can | Proposed |
| ADR-079 | Swagger (`/docs`, `/openapi.json`) stays off whenever an API key is set (ADR-074). `API_DOCS=1` turns it on for local development only: it is ignored if `ALLOWED_HOSTS` holds any host other than `localhost`, `127.0.0.1` or `testserver`, so a hosted setup cannot expose it by mistake. Only the two documentation routes are open; every API call, including "Try it out", still needs the key, which is entered in "Authorize" and never stored in the code | Proposed |
| ADR-080 | The backend runs as a Docker image (`Dockerfile`) in Azure Container Apps (`ca-scopepilot-api`, environment `cae-scopepilot`, resource group `rg-scopepilot`, Norway East), pulled from Azure Container Registry with the app's managed identity. Scale is 0 to 1 replica. Run state stays as files (ADR-055), with `runs/` on an Azure Files share (`scopepilot-runs`, Standard LRS) mounted at `/app/runs` with `nobrl`; `RUNS_DIR=/app/runs` points the API at it. Locally `RUNS_DIR` is unset and `runs/` in the repository is used. All secrets and settings live in Azure: the API key and the Application Insights connection string are Container App secrets, the rest are environment variables. Nothing secret is in the image or the repository. One replica only, because the files have no locking across replicas. Move to PostgreSQL (ADR-004) before scaling out. Status: Approved. Live status on 13 December 2026: revision `ca-scopepilot-api--0000005` is Provisioned with 100 % traffic and one replica; `/health` returned `{"status":"ok"}`. Azure Files remains mounted at `/app/runs`; the synthetic run and proposal remained readable after deploying image `scopepilotacr.azurecr.io/scopepilot-api:git-1056ecb-task01b`, digest `sha256:d0ea6fd530790ade54b9bc582b08ba788cc6d183e57db2681ecadbc259e8bf58`. The same synthetic run and approval remain `awaiting_approval`; it was not approved. The existing Application Insights component is linked to `scopepilot-ai-resource-logs`; a matching synthetic run identifier was found once in `AppDependencies`. | Approved |
| ADR-081 | The Next.js API proxy serves only exact origins: the local origins (always) plus the exact HTTPS origins in the server-only `SCOPEPILOT_FRONTEND_ORIGINS`. Wildcard and malformed values fail closed (503). A request whose Host or Origin does not match an allowed origin gets 403. The key is injected only on the server, and remote backend URLs must be HTTPS. Vercel deployment protection (SSO) on the production URL is an access guard, not application authentication (ADR-074 still applies). Justification: the proxy holds the backend key and must not be usable from other origins. Consequence: the production origin must be set and the frontend redeployed before the proxy is used on Vercel | Proposed. Exact production origin configured; Vercel deployment `dpl_6ifKiVSVcVvrHZAATtkw4x4hbkuD` is READY. A scoped production proxy request succeeded for a synthetic run; a foreign Origin was rejected |
| ADR-082 | System health uses a separate API-key-authenticated diagnostics surface and preserves public `/health` as liveness only. Checks are independent, use fixed statuses and sanitized evidence, and unknown management-plane states are not inferred from process liveness. Routine checks never invoke models; deep checks are manual, bounded and cached. No new Azure roles, resources or Docker socket access are added; PostgreSQL remains planned and is excluded from aggregation | Implemented, tested and deployed. Task02B revision `ca-scopepilot-api--0000006` is Healthy with 100% traffic; Vercel-proxy diagnostics GET/POST returned HTTP 200. The aggregate remains `unknown` because some control-plane checks are intentionally unavailable and required-agent listing was truncated |

The statuses have been reconstructed from the conversation. They shall not be read as formally approved ADR documents where we only discussed an alternative.

**ADR-080 deployment update (Task02B, 13 December 2026):** Image `scopepilotacr.azurecr.io/scopepilot-api:task02b-6db1ff6` is running on revision `ca-scopepilot-api--0000006` (registry digest `sha256:b7d68b1140cda56c8691a9c76cbe934776d08ab16c7745ad3843c27aba7c2682`). The one-replica ACA configuration, system-assigned identity, `RUNS_DIR=/app/runs`, and Azure Files mount were retained. The temporary-file diagnostics probe was healthy; two existing runs and the awaiting-approval proposal remained accessible, with the proposal still unapproved.

The revision-`0000005` details in the ADR-080 table are the Task01 baseline and are superseded by this Task02B deployment update.

## 2. Unresolved decisions

The most important remaining clarifications are policy for missing information, automatic start of agent work, the technical scope of RAG in the MVP, final margin alerts, transcription service, authentication, hosting, email provider and Foundry configuration.

These shall not be presented as finally adopted solutions.

All points that were previously unresolved have been decided (ADR-045–054 and the statuses above, approved by the owner on 12 December 2026). ADR-042–044 have been checked against V3 (BR-06, BR-07, the "Controls" chapter in pricing, orchestration and security boundaries), the V4 text and the documentation agent's answer. They agree with these sources. The wording is mine and has not been formally reviewed by the owner. Remaining open points:

- Actual model ID, quota and Foundry configuration (verified in milestone 0).
- Policy for loaded cost and avoidance of double counting.
- Working calendars.
- Export format for proposals.
- Data retention periods. A seven-day local recording/draft retention period has been proposed, but is pending owner approval and is not an approved policy.
- Design of synthetic fixtures.
- Email domain and inbound details for Resend.
- For later: local secret scanning (pre-commit hook, gitleaks). GitHub secret scanning and push protection are moved to step 0 (ADR-060).
- Cost cap per run and possible consolidation of agents (ADR-059).

The earlier open points "pricing and reuse policy" and "how the Next.js UI connects to the Python/Foundry part in the MVP" have been resolved (ADR-057, ADR-063 and ADR-062).

## 3. Documentation maintenance

When a decision is made, the decision register shall be updated together with all affected specifications.

A change in agent autonomy may, for example, affect the PRD, agent architecture, agent specifications, approval flow, API contracts and test plan.
Documentation changes shall be part of the same version control as the associated implementation.

## 4. ADR-083 — Clarification lifecycle and convergence (Task 05)

| ID | Decision | Status |
| --- | --- | --- |
| ADR-083 | Persist structured clarification history per explicit run lineage, send it as revision context, deduplicate conservatively, detect stalled progress, and reuse only outputs with unchanged dependencies | Backend implemented and deployed; Foundry instructions/schemas not synchronized |

**Status:** Backend implementation is deployed in ACA revision `ca-scopepilot-api--0000007`; deployed Foundry instructions/schemas were not synchronized.

**Context:** Task 04 lineage preserved run ancestry, but retries passed answers as unstructured transcript text. Per-run agent question IDs changed, Scope & Requirements repeated estimation checklist questions, and prior answers/decisions were not a structured input to subsequent agent calls.

**Decision:** Keep the existing file-backed JSON architecture. Each lineage revision carries a persistent clarification ledger with stable lineage IDs, normalized aliases, answer history, source/run/revision provenance, lifecycle events, resolution/reopening reasons, category, priority, and materiality. Send original meeting information and structured prior answers/requirements/decisions/assumptions/open material questions to relevant agents. Deduplicate only exact matches, clear checklist paraphrases, and unambiguous lead-in matches; uncertain candidates remain distinct. A complete answer resolves only when neither clarification agent re-raises it. Reopening resolved items requires new evidence or a changed blocking assessment. Two consecutive stalled rounds escalate to the owner without forcing approval.

Use deterministic agent-input fingerprints to reuse only outputs whose dependencies are unchanged; regenerate the proposal and preserve all current quality, financial, and approval gates. Record content-free clarification and execution counts; keep raw answers out of browser idempotency storage and telemetry.

**Alternatives rejected:** Append answers to the transcript (loses source fidelity and makes completeness ambiguous); treat omission as resolution (silently loses legitimate risk); fuzzy-merge every similar question (can suppress distinct requirements); impose an arbitrary retry cap or auto-approve (can accept an unsafe/incomplete proposal); introduce PostgreSQL, a new Azure resource, or runtime model changes (not justified for this task).

**Boundary:** The Task 05 backend implementation and documentation are committed to GitHub main and deployed in revision `0000007`. Deployed Foundry instructions/schemas and production data were not changed. The tracked agent-instruction addenda remain proposals pending owner authorization before any Foundry synchronization.

**Task 06A pre-deployment update (14 December 2026; status at that time):** Local `main` and GitHub `main` matched at `1e49d8e7f648433ed8a409c5860c9c9cb5e87c09`. Read-only ACA inspection found `ca-scopepilot-api--0000006` Healthy with 100% traffic on `task02b-6db1ff6`, a system-assigned identity, a 0–1 replica limit, and the Azure Files `runs` volume mounted at `/app/runs` with `nobrl`. Deployment was stopped pending a data-integrity decision. This is a historical preflight record; the owner subsequently accepted the single-writer MVP strategy in ADR-085, and the actual deployment is recorded below.

## 5. ADR-084 — Azure Files locking limits and scale-out deferral (Task 06A.1)

| ID | Decision | Status |
| --- | --- | --- |
| ADR-084 | Keep the current single-client, 0–1 replica operating boundary; require verified distributed locking before enabling multi-client or multi-replica writes | Historical evidence; scale-out requirement deferred under owner-approved ADR-085 |

**Evidence (14 December 2026):** The existing ACA revision was woken with `/health`. On the actual `/app/runs` CIFS mount, an isolated synthetic-file probe showed that a second process was blocked while another process held `flock`, and that the lock was released after the holder was terminated. This is a single-client result only; no independent SMB client was available under the current 0–1 replica configuration. No production run or approval records were accessed or changed.

**Root cause:** Microsoft documents the `nobrl` mount option as suppressing byte-range lock requests to Azure Files and limiting its lock use to single-client scenarios. Linux `flock(2)` documents that since Linux 5.5, CIFS/SMB `flock()` locks are emulated using SMB byte-range locks, while remote semantics vary by mount options and server. The successful same-client test therefore cannot establish cross-client safety while `nobrl` is present.

**Future scale-out gate:** Before enabling multi-client or multi-replica writes, choose and verify a distributed-locking approach across independent SMB clients using isolated synthetic files. The existing same-client probe is not a cross-client guarantee. No mount setting or replica limit was changed for Task 06A.

References: [Microsoft: Mount SMB Azure File Share on Linux](https://learn.microsoft.com/en-us/azure/storage/files/storage-how-to-use-files-linux), [Microsoft: Plan an Azure Files deployment](https://learn.microsoft.com/en-us/azure/storage/files/storage-files-planning), [Linux man-pages: `flock(2)`](https://man7.org/linux/man-pages/man2/flock.2.html).

## 6. ADR-085 — Single-writer deployment operations for the MVP (Task 06A)

| ID | Decision | Status |
| --- | --- | --- |
| ADR-085 | For the single-user MVP, retain the existing file-backed Azure Files architecture and 0–1 replica limit. Use a controlled single-writer deployment with short downtime; defer distributed locking until multi-client or multi-replica operation is required | Owner-approved architecture direction; deployed with an ACA rollout-procedure caveat |

**Context:** The owner confirmed that distributed multi-client locking is not a current product requirement and accepted short deployment downtime. The existing app uses `fcntl.flock` on `/app/runs`, mounted from Azure Files with `nobrl`; the same-client synthetic-file contention and process-termination release probe passed. This does not prove cross-client locking.

**Decision and boundaries:** Preserve the existing ACA app, system-assigned Managed Identity, environment, Azure Files share, `RUNS_DIR`, security controls, `nobrl`, and 0–1 replica limit. For deployment, stop old backend writers before starting the replacement; do not rely on the replica limit alone. Do not introduce a database, infrastructure, runtime model change, or Foundry instruction change. BL-07 tracks distributed-locking support for future scale-out.

**Task 06A evidence:** Revision `ca-scopepilot-api--0000007` runs image `scopepilotacr.azurecr.io/scopepilot-api:git-9040536ad066f60ea589a50baadcfb37c9737961`, ACR digest `sha256:4d939f8f3ff1f5a907b8b1eb1985800df555b5c75195a5e308dd9af0a78c626c`, Healthy with 100% traffic. Revision `0000006` is stopped with zero replicas and remains available for rollback. The read-only production record manifest matched before and after deployment; no approval or run record was changed.

**Operational caveat:** Although ingress was disabled and revision `0000006` had been deactivated before the image update, ACA briefly brought up both old and new revisions. Ingress remained disabled; both revisions were stopped and only `0000007` was activated. The final state is one running new-revision replica and the old revision stopped, with unchanged production record hashes. This verifies final state and record preservation, but not that the image-update operation itself guarantees no overlap. Before the next deployment, verify an ACA stop mechanism that prevents old writers from running alongside the replacement.

**V2 owner decision (15 December 2026) — Standard NOK sales rates.** The owner approved the company-standard hourly sales rates for six roles. Approved business values are maintained privately, not in Git. This does not approve a new cost allocation policy, exchange rate, project override, or automatic repricing of existing offers. Activation and new-quote verification remain tracked separately.

**V2 owner decision (15 December 2026): Setup is the source of resource cost.** In first-run Setup, the owner enters agreed gross pay, contractor invoice cost or an already-complete cost per resource. Show the calculated monthly employer cost and its assumptions for owner confirmation before saving. Do not ask for a separate internal rate card or guess gross pay from net pay. Role-based sales rates remain separate. The owner has not decided how to allocate monthly person costs across projects. PR #32 remains the interim configuration path and is not activated by this decision.

**V2 owner decision (15 December 2026): retry private PostgreSQL in EU regions.** After the Norwegian subscription restriction and Swedish capacity errors, check other EU Azure regions sequentially and stop at the first verified server. Preserve owner-only Entra administration and disabled public access. This does not approve new networking, a production runtime move or enabling writes. See the [PostgreSQL handoff](14-V2-PostgreSQL-Handoff.md).
