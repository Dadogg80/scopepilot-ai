# Changelog V3 → V4

## P3 transcription stores audio in Blob before transcribing (17 December 2026)

- `POST /transcriptions` stores the uploaded audio in the private `recordings` container when `RECORDINGS_BLOB_ENABLED=true`, before transcription. The response adds `recording` with the blob name, or `null` when storage is off. Storage failures return 503 and no transcript.
- Two tests: storage off returns `recording: null`; storage on uploads the bytes and returns the blob name.

## P5 drafts and contract text in PostgreSQL, deployed (17 December 2026)

- `DOCUMENTS_BACKEND=postgres` stores draft versions and contract text in `runs.documents` (kinds `drafts` and `contracts`). Files remain the default.
- New routes: `POST /runs/{run_id}/drafts/{kind}` appends a version (saving sends nothing), and `GET /runs/{run_id}/drafts/{kind}` reads the latest one. The send route and the contract routes use the same store as the flag selects.
- Send refuses to mark a version sent unless the transport succeeds, and each version has one send. The send path remains off until `OUTBOUND_SEND_ENABLED=true` and the mail provider settings are present.
- Contract rendering is split from storage: `create_contract_text` renders, and the file or database store saves it. Contract text is read from the same store the flag selects.
- Deploy sets `DOCUMENTS_BACKEND=postgres`. Existing file drafts and contract markdown are not migrated; nobody uses the app yet. Five tests run when `SCOPEPILOT_TEST_PG_DSN` is set.
## P3 recording Blob storage on in deploy (17 December 2026)

- Deploy sets `RECORDINGS_BLOB_ENABLED=true`. The API identity has Storage Blob Data Contributor on the storage account, so `POST /transcriptions` stores each audio file in the private `recordings` container before transcribing. Retention is config only (`RECORDINGS_RETENTION_DAYS=30`); a lifecycle deletion rule is not deployed yet.

## P5 flag-gated draft send endpoint, off (17 December 2026)

- Added `POST /runs/{run_id}/drafts/{kind}/{version}/send`. It sends one stored draft version to a recipient and subject supplied in the request, through `outbound.send_draft` and the Resend transport. The version is marked sent only after the provider accepts it, and a repeat send is refused.
- The route returns 404 unless `OUTBOUND_SEND_ENABLED=true`. Deploy passes `OUTBOUND_SEND_ENABLED=false`, so nothing can be sent. Turning it on needs `RESEND_API_KEY` and `OUTBOUND_SENDER` on the API and an explicit yes from the owner.
- Draft versions remain file-based; the send path reads them from the run folder.

## P3 recording Blob settings in deploy, off (17 December 2026)

- Deploy passes `RECORDINGS_BLOB_ACCOUNT_URL` (the existing storage account), `RECORDINGS_RETENTION_DAYS=30`, and `RECORDINGS_BLOB_ENABLED=false`. Recordings are not stored until the API identity has Storage Blob Data Contributor on the account and the flag is set to `true`.
- Contract documents and drafts remain markdown and JSON files. Contract drafts are read from the same approvals folder in both storage modes. The drafts module is not wired into the API yet.

## P2 run state in PostgreSQL, deployed (17 December 2026)

- `RUN_STATE_BACKEND=postgres` stores run state in `runs.documents` (kind `runs`). The API's save, load and listing helpers switch with it. Files remain the default.
- Deploy turns on `APPROVALS_BACKEND`, `RUN_CHECKPOINT_BACKEND` and `RUN_STATE_BACKEND` as PostgreSQL, alongside `V2_SUPPORT_AGENTS`. Existing file-based runs are not migrated, and nobody uses the app yet. Lineage and idempotency locks remain file locks on Azure Files, so multi-replica concurrency is not covered. Drafts and contract documents stay on disk as markdown or JSON files. Three run-state tests run when `SCOPEPILOT_TEST_PG_DSN` is set.

## P2 approval requests and audit log in PostgreSQL behind a flag (17 December 2026)

- Migration `005_approval_audit.sql` adds `runs.audit_log`. `backend/scopepilot/pg_approval_store.py` stores request documents in `runs.documents` and audit records in `runs.audit_log`. The lineage lock is a PostgreSQL advisory lock on a dedicated connection. Approved and draft markdown stays on disk under the approvals folder.
- `approvals.py` routes request reads and writes, the audit log and the lineage lock through the store, so the file behaviour is unchanged by default. `APPROVALS_BACKEND=postgres` selects the database store in the API.
- The approval test suite runs against both stores when `SCOPEPILOT_TEST_PG_DSN` is set (two file-layout failure tests are skipped for PostgreSQL until a save-path failure hook exists).

## P2 run documents in PostgreSQL (17 December 2026)

- Added migration `004_run_documents.sql` and `backend/scopepilot/pg_documents.py`: JSON documents for run state keyed by (kind, key), with a version column. Writes with `expected_version` refuse stale writers; creates refuse existing keys. Names are validated. Four database tests.
- Not yet used by the API; approvals, requests and drafts still use files. Switching them over is the next step.

## P2 run checkpoints in PostgreSQL behind a flag (17 December 2026)

- `run_chain` accepts a `checkpoint_store`. `RunCheckpoints` adapts the PostgreSQL checkpoint store to the same interface as the file store.
- `RUN_CHECKPOINT_BACKEND=postgres` makes the API store agent outputs in `runs.stage_checkpoints`. The default is off, so the run path behaves as before. Run state and approvals are still files.

## P5 outbound transport, off by default (17 December 2026)

- Added `backend/scopepilot/outbound.py`: a Resend transport for explicit draft sends. Sending requires `OUTBOUND_SEND_ENABLED=true`; with the flag off, the transport raises before any network call. Each send uses the draft version id as the idempotency key. No endpoint calls it yet, so nothing is sent. Two tests.
## P4 support agents enabled on the API (17 December 2026)

- The deploy sets `V2_SUPPORT_AGENTS=true`, so `/support/team-overview` and `/support/technical-answer` are live. They reuse the existing agents with no new versions, no tools and no writes.

## P4 team and technical-knowledge agents wired, read-only and off by default (17 December 2026)

- Added `backend/scopepilot/agents/support_agents.py` and `POST /support/team-overview` and `POST /support/technical-answer`. They call the existing `team-resource-agent` and `technical-knowledge-agent` by name, with no new agent versions, no tools and no writes. Replies are returned as the agent's JSON object; nothing is saved.
- Off unless `V2_SUPPORT_AGENTS=true`; while off, both routes return 404. Three tests.

## P3 private Blob storage for recordings, off by default (17 December 2026)

- Added `backend/scopepilot/recording_store.py`: uploads each recording to the private `recordings` container (no public access) with a `retain_until` metadata value. Off unless `RECORDINGS_BLOB_ENABLED=true`. Retention is configuration (`RECORDINGS_RETENTION_DAYS`, default 30, 1–365). Deletion is meant to come from an Azure lifecycle rule on the container; that rule is not deployed yet.
- `POST /transcriptions` stores the recording first when enabled. A storage failure returns 503 and transcription does not start. The local copy is removed in every case. SDK error details are not returned.
- Added `azure-storage-blob==12.24.0`. Four tests.

## P2 PostgreSQL checkpoints and stage worker (17 December 2026)

- Added migration `003_stage_checkpoints.sql` and `backend/scopepilot/pg_checkpoints.py`: committed stage outputs in `runs.stage_checkpoints`, with the same rules as the file store. An identical re-commit is a no-op, different output raises `CheckpointConflict`, and the insert is atomic.
- Added `backend/scopepilot/pg_stage_worker.py`: claims the run lease in PostgreSQL, runs uncommitted stages in order, commits each, renews the lease, and releases it. A worker that dies mid-stage leaves the stage uncommitted, so the next worker reruns only that stage. Eleven database tests run when `SCOPEPILOT_TEST_PG_DSN` is set, and skip otherwise.
- Not yet wired into the API: runs still use the file store until the run state moves to PostgreSQL.

## P2 PostgreSQL run leases (17 December 2026)

- Added migration `002_run_leases.sql` (table `runs.leases`) and `backend/scopepilot/lease_store.py`. A claim is one atomic `INSERT ... ON CONFLICT` that succeeds only when no lease exists or the existing one has expired. Renew and release apply only to the owner. Expiry uses the database clock. Four tests run against a PostgreSQL database when `SCOPEPILOT_TEST_PG_DSN` is set, and skip otherwise (CI has no database).
- Stage outputs are still committed to files by `StageCheckpoints`. Moving checkpoints into PostgreSQL and wiring the worker to `lease_store` are the next steps.

## P2 PostgreSQL connection and migration runner (17 December 2026)

- Added `backend/scopepilot/database.py`: connection settings from `POSTGRES_HOST`, `POSTGRES_USER` and `POSTGRES_DATABASE` (default `scopepilot`), `sslmode=require`, and an Entra access token from `DefaultAzureCredential` for `ossrdbms-aad`. No password is read or stored. `migrate` applies each numbered `*.sql` file once, in order, and records it in `schema_migrations`. Five tests.
- Added a read-only `GET /health/database` that returns the migration names recorded in `schema_migrations` (no connection details). It is public like `/health`; the deploy's health check still uses `/health`, which is unchanged.
- Startup migration is enabled again through the deploy itself. The failed #56 attempt added a separate `az containerapp update` step before the controlled deployment; that created an extra revision before the cutover checks and failed them. The settings now travel with the image in the same revision (`POSTGRES_*` in the deploy step, `--set-env-vars` in `install`). `POSTGRES_MIGRATE_ON_STARTUP=true` makes the API apply pending migrations before it becomes healthy; a failed migration fails the health check and the existing rollback restores the previous image.

## P3 private recordings container (16 December 2026)

- The deploy job now ensures a private Blob container `recordings` in the storage account that backs the `runs` Azure Files volume (no new account). It is idempotent, uses `--public-access off`, and runs after the container-app login. Not yet used by the application; no retention or automatic deletion is enabled.

## P5 persisted drafts with explicit send (17 December 2026)

- Added `backend/scopepilot/drafts.py`: append-only clarification and offer versions. Saving and reopening never send. `send` transmits one stored version once through an injected transport. Known limit: a crash between transport and the sent flag can resend, so the transport must be idempotent. No Resend integration yet. Five tests.

## P2 stage worker with leases and kill-and-resume proof (17 December 2026)

- Added `backend/scopepilot/stage_worker.py`: an exclusive run lease (O_EXCL), stale-lease takeover, and committed stages in order via the checkpoint store. Four tests, including a real subprocess killed mid-stage that a second worker resumes without rerunning committed stages. The lease is file-based; PostgreSQL claims follow when the database lands.

## Pipeline stage checkpoints (17 December 2026)

- `run_chain` accepts an optional `checkpoint_root`. When given, each agent output is committed to a per-run stage checkpoint keyed by stage and input fingerprint; an identical rerun resumes from it without calling the agent. Changed input gets a new checkpoint. Without `checkpoint_root` behaviour is unchanged. The API does not pass it yet, so no runtime path is switched on. Three tests added; backend fast suite 413 passed.

## CI provisioning diagnostics (17 December 2026)

- The deploy job now provisions the private `recordings` container and a Burstable B1ms PostgreSQL Flexible Server (Entra-only auth, public access for Azure services, Norway East). The step is non-blocking (`continue-on-error`), and a masked tail of its log is posted as a commit comment, so failures are readable without the Actions UI. The deploy job gains `contents: write` for that comment. No password is created; the database admin is set separately once the Container App identity is known.

## P2 durable stage checkpoints (QA-03 foundation, 17 December 2026)

- Added `backend/scopepilot/stage_checkpoints.py`: each validated stage output is committed atomically (temporary file, fsync, rename). Re-committing identical output is a no-op; different output for a committed stage is rejected. `next_stage` resumes at the first uncommitted stage. Seven fast tests cover a simulated crash between stages, idempotent recommit, conflicts, partial writes and invalid names. PostgreSQL, the worker and the pipeline wiring are not yet done.

## V2 P0 gate map (16 December 2026)

- The V2 P0 gates for scope preservation, confirmed scope addition, document recovery and currency are mapped to existing fast tests in the V4 test plan (08). No application code or new test changed; all five mapped tests pass.

## P0 owner-path regression baseline, capacity conflict (16 December 2026)

- Added `backend/tests/test_v2_regression_baseline.py`, a synthetic-fixture test set for the V2 capacity gate: 44 planned hours against 37.5 available hours in one week is reported as overbooked by 6.50 h, including when the plan is blocked. Work within capacity has no capacity problem. No application code changed.
- Baseline before this change: backend fast tests 399 passed, 1 skipped; frontend Vitest 234 passed; `tsc --noEmit` clean.
- Still open in P0: scope preservation after clarification, unsupported quote currency (NOK without configured rates), and document recovery fixtures.

## Proposal disclosure validation (14 December 2026)

- Customer-facing financial product terminology is accepted only when grounded in DTO requirements. Deterministic checks still block internal costs and rates, actual margins, confidential compensation, private effort, internal risk findings, unapproved amounts, dates and employee names; a permitted feature description cannot authorize a confidential value.
- Transcript locations for proposal wording use Unicode-aware word boundaries and remain explicitly labeled as possible text matches, separate from the proposal validator's actual blocking reasons. The original transcript is unchanged.
## Clarification lifecycle convergence (14 December 2026)

- A complete owner-confirmed answer is not reopened by the same question and previously recorded evidence. An identical re-emission remains in source/event history; a complete answer resolves unless new quoted evidence or a changed blocking assessment requires owner review.
- Partial answers remain open. Changed answers and evidence/assessment-driven reopenings retain their prior answers, explicit reasons, run/revision provenance and audit events. Both clarification agents receive structured revision context; their local instruction addenda prioritize confirmed answers without suppressing new material risks.
- Foundry instruction updates are documented as local proposals only. No Foundry schema, active version, model, tools or deployed configuration was changed.

## Meeting readback and project navigation (14 December)

- Compare run ID and complete transcript while allowing only equivalent newline encodings on readback. A failed readback still retains the local draft and audio. Retry confirmation only reads the existing run and does not start another execution.
- Group active sidebar runs by customer and project using the same display-only grouping as the dashboard. Show the latest run and collapse earlier runs; keep history available and open it when an older run is selected. Archive and trash stay outside the active list and are accessible from the dashboard. No approval lineage or stored records are changed.

## Segmented meeting transcription (14 December)

- Recordings and supported audio uploads are decoded in the browser and sent sequentially as independent WAV files of up to 90 seconds (about 2.88 MB each), below the hosted proxy's request limit. The local recording stays available for retry. A failed attempt does not append a partial transcript; retry restarts the recording. Segment timestamps are relative to the original recording; speaker labels are not matched across requests and must be reviewed. Explicitly silent segments are skipped. No backend or storage migration is required.

## Task 06A — Backend production deployment (14 December 2026)

Source commit `9040536ad066f60ea589a50baadcfb37c9737961` matched local `HEAD`, `origin/main`, and GitHub `main`; Tasks 04 and 05 were included. The backend suite passed (237 passed, 1 deselected). Built and pushed Linux/AMD64 image `scopepilotacr.azurecr.io/scopepilot-api:git-9040536ad066f60ea589a50baadcfb37c9737961` to the existing ACR (digest `sha256:4d939f8f3ff1f5a907b8b1eb1985800df555b5c75195a5e308dd9af0a78c626c`) and deployed ACA revision `ca-scopepilot-api--0000007`, Healthy with 100% traffic.

Preserved system-assigned Managed Identity, existing environment-variable names, `RUNS_DIR=/app/runs`, the existing Azure Files mount and `nobrl`, external HTTPS ingress on port 8000, and the 0–1 replica limit. Direct `/health` returned HTTP 200. Vercel production proxy diagnostics GET and bounded deep POST returned HTTP 200; the Vercel CLI used deployment-protection bypass, so this does not establish anonymous/public access behavior. The Azure Files temporary-file diagnostic passed. Managed Identity and Foundry metadata checks remained `unknown`, and no Foundry inference or instruction synchronization was performed.

Read-only run/approval manifests matched before and after deployment (SHA-256 `be314caf3669dbd63966c272236a7310b2f6a09acb0da50b33a564aaeb5fd0d9`). Four runs and three awaiting-approval requests remained unchanged; there were no startup-recovery candidates, preparing requests or duplicate pending lineages. No production records or approvals were changed. Previous revision `ca-scopepilot-api--0000006` remains stopped with zero replicas and available for rollback.

**Cutover caveat:** Ingress was disabled and the old revision deactivated before the image update, but ACA briefly started both old and new revisions after the update. Ingress remained disabled; both revisions were stopped and only the new revision was activated. The final state is one running new-revision replica and the old revision stopped. The unchanged record manifest verifies record preservation, but the no-overlap rollout procedure itself is not proven. Verify a reliable ACA stop-before-start mechanism before the next deployment.

## Task 06A.1 — Azure Files locking investigation (single-client evidence; scale-out deferred)

On 14 December 2026, `/health` returned HTTP 200 and woke the existing ACA revision. An isolated synthetic-file probe on the actual `/app/runs` CIFS mount passed process contention and lock release after holder termination. This was one SMB client only. Microsoft documents `nobrl` as suppressing byte-range lock requests to the server; Linux documents SMB `flock()` as using byte-range locks. The owner accepted retaining the current mount and 0–1 replica limit for the single-user MVP, with distributed locking deferred until multi-client or multi-replica operation is required. No mount setting or replica limit was changed, and no production records were touched. The evidence and decision are recorded in `docs/07-Development-Plan.md`, `docs/08-Test-and-Quality-Plan.md`, and `docs/09-Decision-Log.md`.

## Task 05 — Clarification lifecycle and convergence (included in deployed backend)

- Added lineage-persistent clarification records, structured answer/reopening requests, provenance and lifecycle history in the existing JSON run store.
- Added structured revision context, conservative question reconciliation, progress/stall metrics and dependency-fingerprint reuse of unaffected agent outputs.
- Added owner-facing clarification history, priority/materiality, batched answers, answer-completeness confirmation, reasoned deferral/reopening, assumptions and stalled-round escalation.
- Updated active V4 architecture, agent architecture/instruction specifications, data model, workflow, API contract, test plan and decision log. Foundry portal configuration, runtime models, production data and infrastructure were not changed.
- Verification results, the synchronized main commit and production deployment evidence are recorded in `docs/08-Test-and-Quality-Plan.md`.

12 December 2026. V3 (6 documents, English) has been merged with the V4 basis for changes (Norwegian). V4 applies where the two disagree. V1 and V2 have not been used. V3 is archived in `../archive/ScopePilot_documentation_v03/`.

## What is new

- The document set has been expanded from 6 to 11 documents: PRD, system architecture, agent architecture, data model, workflows, finance and estimation, development plan, test and quality plan, decision log, tool contracts and security/GenAIOps.
- The agents have been expanded from 8 to 12 logical roles. New are Meeting Intelligence, Setup, Team & Resource Management and Technical Knowledge. Each agent has its own file in `agents/` with system instruction, tools and evaluation scenario.
- Eight diagram files (`diagrams/*.mmd`) and several diagrams embedded in the documents.
- Language: the whole documentation is in English (changed 12 December 2026 on the owner's instruction). The Norwegian V4 text and the Norwegian parts of the package have been translated. File names, IDs, numbers and technical names are unchanged, except that the document files now have English names (see "Language and file names" at the end).

## Where the V3 content has been carried over

| V3 | V4 |
| --- | --- |
| 01-business (BR-01–BR-10, success criteria) | `01-PRD.md` chapters 11–12. BR-09 has been changed |
| 02-architecture (internal/customer-facing separation, orchestration, security boundaries) | `02` chapters 5 and 6, `03` chapter 2, `11` chapter 3 |
| 03-agents (acceptance requirements and envelope) | Under "Acceptance requirements" in each agent file and in `10` chapter 3 |
| 04-data (entities and tool contracts) | `04` chapter 7 (mapping to V4 entities), `10` chapter 5 |
| 05-pricing (calculation rules, definitions, controls) | `06` chapter 10 |
| 06-implementation (phases, T01–T09, open decisions) | `07` (carried-over requirements), `08` (T-025–T-030), `09` (ADR-042–044 and unresolved points) |

## Conflicts and how they were resolved

1. **External communication (BR-09).** V3: no automatic customer communication in the MVP. V4: email drafts and controlled sending via Resend, always after the user's approval. V4 applies.
2. **Number of agents and numbering.** 8 → 12. All V3 agents have a new number (see the table in `03`).
3. **Technology choices.** V3 had not chosen a database and had a separate backend. V4 uses integrated Next.js with PostgreSQL and Prisma. V4 applies.
4. **Pricing.** V3 (BR-07): customer price need not follow internal effort, and fixed price may be value-based. V4: recommended sales price = cost / (1 − target margin 35 %). Resolved by the formula giving the *recommended* price and the owner being able to approve another price. Should be confirmed.
5. **Phases vs. milestones.** V3 phases 0–4 replaced by V4 milestones 0–7. V3 details that are not covered are collected in `07`.
6. **Acceptance tests.** V4 T-001–T-024 are kept. V3 T04–T09 have been added as T-025–T-030. V3 T01–T03 correspond to T-001, T-008 and T-010.
7. **Order of Risk & Quality / Financial.** V3: finance before risk. V4: risk before finance. V4 applies, but Risk & Quality also checks financial calculations (cf. agent 08 input).

## Update: answers to the 11 open points

The documentation agent's answers have been incorporated. **The owner approved all recommendations on 12 December 2026**, and they now stand as "Approved" in the documents.

| # | Point | Incorporated as | Where |
| --- | --- | --- | --- |
| 1 | PRD, detailed requirements | 79 requirements with ID (14 meetings, 13 knowledge, 16 resources, 19 finance, 17 proposals) with phases and acceptance criteria | `01` ch. 13 |
| 2 | Customer communication | Approval-controlled email allowed, Resend counted as communication infrastructure, test sendings to test addresses | `02` ch. 15, `01` BR-09 |
| 3 | Pricing | Three values: internal cost, target-margin-based price (reference), approved customer price. Value-based price allowed. ADR-045 | `06` ch. 10.2 |
| 4 | Margin alerts | Green ≥ 35 %, yellow 25–35 %, red < 25 % (blocks until the owner approves). Configurable. ADR-024 | `06` ch. 7 |
| 5 | Financial example | 100,000 + 10,000 buffer = 110,000, sales price 169,230.77, contribution 59,230.77 | `06` ch. 6 |
| 6 | Authentication estimates | 40/12/4 hours kept. 8 hours marked as a project example, not a general reference | `06` ch. 1 and 10.6 |
| 7 | Risk and finance | Risk & Quality runs before finance, after finance and at final check. ADR-053 | `03` ch. 11, `05`, diagram |
| 8 | Agent roles | 12 roles with V4 numbering and technical IDs (e.g. `financial-agent`). ADR-054 | `03` ch. 9 and 12, `agents/` |
| 9 | ADR-042–044 | Principles approved in the answer, but the agent has not seen the wording. The wording in `09` is my formulation from V3 and awaits review | `09` |
| 10 | Diagrams | New ER diagram (Transcript as a separate entity), new status diagram, workflow with risk before and after finance, new security boundary (Public Proposal DTO), job queue | `diagrams/`, `02`, `04` |
| 11.1–11.9 | Auto-start, missing info, RAG, transcription, Entra ID, hosting, job queue, Resend, Foundry | See ADR-046–052 and the table in `02` ch. 2 and 20 | `02`, `07`, `09` |

New tests T-031–T-035 have been added in `08`. Example: red margin blocks, Proposal Agent sees only the Public DTO, rejected approval is never performed.

Note on technical agent IDs: only `financial-agent` was mentioned by the agent. The others follow the same pattern and are my proposals.

## Still unclear

- ADR-042–044 have been checked against V3, V4 and the answer and agree. The wording is mine and has not been formally reviewed by the owner.
- The diagrams have been reconstructed and must be checked. The ER diagram has been checked: entities and 16 of 19 relation names match the answer. The relations around AgentRun, AgentTask and ToolCall cannot be verified.
- Actual model ID, quota and Foundry configuration (verified in milestone 0), policy for loaded cost, working calendars, export format for proposals, retention periods, fixtures and email domain.
- Text that was written as conversation comments has been removed or neutralised.

## Update 12 December (MVP scope and decisions)

Agreed with the owner and incorporated in `02`–`09`, the agent files and `mockdata/`.

- **Scope:** One user, MVP, local on a Mac, not enterprise. PostgreSQL, Entra ID and Container Apps deferred. JSON/files are enough. Foundry is set up (GPT-4.1 mini), so no test phase, just one test call. Changes the status of ADR-004, 006, 048, 049, 050, 052. New ADR-055.
- **Step 0:** Public GitHub repo with secret scanning and push protection, `AGENTS.md`, `.gitignore`, Python venv, Foundry SDK and `.env`. See `07`. Nothing has been pushed.
- **Agents:** Nine required, three optional. Meeting Intelligence is kept separate. Risk & Quality is light (one review after Financial), which replaces "before and after" from ADR-053 for the MVP. ADR-056.
- **Calculator (revised, see "Pricing model changed" below):** Buffer 15 % new and 5 % reuse. Reuse is priced on integration hours + 30 % IP fee (ADR-057). Currency in the MVP is EUR. T-036 and T-037 use the example in `06`, chapter 11.
- **Mock data:** Component library, team (EUR/hour, holidays and bookings), proposal template and golden case 01 (cost 2,309.56, price 4,048.50, margin 42.95 %, green).
- **Tests:** T-036–T-041.
- **Later:** Cost cap per run and consolidation of agents (ADR-059), local secret scanning.

**Margin thresholds confirmed by the owner 12 December:** green ≥ 35 %, yellow 25 % to below 35 %, red < 25 % (flags the proposal for the owner's review). Removes "to be reassessed" in `06` and `09`.

**Notes:**
- The reuse pricing narrows V3 BR-07 (value of reusable IP) for reused components. The owner's approval of deviations is still possible.
- Hosting split confirmed by the owner (ADR-061): Next.js frontend on Vercel (free tier), agent chain/backend on Azure with credits, because of time limits on Vercel functions. Applies after the MVP.
- Next.js is the UI in the MVP and runs locally (confirmed by the owner, corrected from the earlier assumption of deferral). The connection between Next.js (Vercel) and the Python agent chain (Azure) goes through a small FastAPI service (ADR-062, approved by the owner). The team rates in the mock data have been confirmed by the owner (senior 70, mid 40, junior 30, designer 45, tester 35, PM 60 EUR/h).
- The team's names, bookings and the golden case are my example data (synthetic). The 2027 dates were chosen to be after today.
- Buffer is calculated on the hourly cost.

## Pricing model changed (12 December, approved by the owner)

- The rates 70/40/30/45/35/60 EUR/h were meant as **customer rates**, not internal costs. They are now an example rate card for a lower market.
- **Internal cost** from fixed monthly salaries (mock: senior 5,000, mid 2,860, junior 2,140, designer 3,210, tester 2,500, PM 4,290 EUR). Loaded = salary × 1.14 × 1.14 (holiday pay 12 %, pension 2 %, employer's tax 14 %). 1,690 productive hours per year. Senior ≈ EUR 46.14/h. See `06`, chapter 11, and `mockdata/team.json`.
- **Customer price** from a rate card per market. Margin is the result. Thresholds 35/25 still apply. Cost / 0.65 is only a minimum-price check. ADR-063.
- **Golden case 01 recalculated:** cost 2,309.56, price 4,048.50 (incl. 546.00 IP fee), contribution 1,738.94, margin 42.95 % (green).
- **Rule set for reuse** (`06`, ch. 12) is general, with variables per component (build hours, integration hours, rate, IP percentage). The proposal to lower the IP percentage after payback was removed on the owner's decision. The example is in a separate subchapter. The owner's example: authentication originally EUR 1,200 internally (26 h), reuse costs us 193.79, a new build for the customer 2,093.00, our price 840.00 (294.00 + 546.00 IP), customer's saving 1,253.00, margin 76.9 %. Replaces the 20 h example. T-036 and T-037, the component library and `04` have been updated.
- **Reuse decided: B** (integration + 30 % IP fee), ADR-057 Approved. The owner does not want the customer to take the whole benefit of templates and components, and the margin gives room for discounts. Reinstates V3 BR-07. Golden case 01 updated: price 4,048.50, contribution 1,738.94, margin 42.95 % (green).
- **Rate cards kept (ADR-064):** the lower-market rates stand, and yellow margin (about 34 %) is accepted as a flag, not a block. NO/UK (senior about EUR 120/h) gives green margin (about 61.6 %).
- **Rate cards filled in (mock data, `mockdata/rate-cards.json`):** NO/UK senior 120, mid 69, junior 51, designer 77, tester 60, PM 103 (margin about 61.6 %). ES/IT is the existing card 70/40/30/45/35/60 (margin about 34 %). Open to adjustment.
- Buffer on both cost and price is confirmed by the owner (ADR-058).
- **Example 2 in `06`:** frontend from scratch (designer 20 h, mid 55 h, tester 10 h, buffer 15 %): cost 2,615.73, price 3,967.50, margin 34.07 % (yellow), minimum price 4,024.20.

## Agent hosting decided (12 December, approved by the owner)

- **ADR-065:** The agents are hosted in Foundry Agent Service (option B), with instructions and JSON schema configured in the Foundry portal and called from the Python backend by name or ID via `AIProjectClient`. Model deployment `gpt-4.1-mini`. The owner writes the agent code himself. Option A (agents defined in code) was rejected.
- **Trade-off:** prompts live outside Git. Each agent's instruction in `agents/*.md` is therefore the source of truth, and the Foundry configuration must mirror it.
- Updated: `02` (new chapter 5.0), `03` (new chapter 12b), `07` (step 2), `09` (ADR-065).

## Foundry agents created (12 December)

- Two agents now exist in Foundry project `scopepilot-ai`: `meeting-intelligence-agent` (version 2) and `scope-requirements-agent` (version 3). Both use `gpt-4.1-mini`, temperature 0, strict JSON schema and no tools.
- Their exact instructions and JSON schemas are mirrored in a new "Foundry configuration" section in `agents/Meeting-Intelligence.md` and `agents/Scope-and-Requirements.md` (ADR-065: the agent files are the source of truth).
- Scope & Requirements v3: deferred or excluded items appear only in `out_of_scope`, never also as a requirement (decided by the owner after a test where reporting appeared in both).
- The JSON schemas in the files are the exact ones saved in Foundry (strict mode).

## Scope & Requirements agent v6 (12 December)

- `scope-requirements-agent` is now version 6 in Foundry, and `agents/Scope-and-Requirements.md` mirrors the instructions exactly. Changes since v3: timing wishes and preferences go in `project_overview`, not in requirements (v5). Every exclusion must appear in `out_of_scope` (v5). A mandatory estimation checklist adds open questions for volumes, deadline, budget and integrations (v5). Those questions are never blocking, and only missing product scope sets `status` to `blocked` (v6).
- **ADR-066:** only missing product scope blocks the chain. Budget, volumes, deadline and integrations never do.
- Golden-case test on v6: `status: ready`, empty `blocking_reasons`.

## Solution Architect agent created (12 December)

- `solution-architect-agent` (version 4) now exists in Foundry: `gpt-4.1-mini`, temperature 0, strict JSON schema `solution_architecture`, no tools. Instructions and schema are mirrored exactly in `agents/Solution-Architect.md` (ADR-065).
- Golden-case test: FR-1 is a partial reuse of `auth-basic`, FR-2 is a new build, and no hours appear in the output (estimation stays with the Estimation Agent).

## Scope & Requirements agent v7 (12 December)

- `scope-requirements-agent` is now version 7 in Foundry, mirrored exactly in `agents/Scope-and-Requirements.md`. A HARD RULE right after the Role line says only missing or contradictory product scope can block. The open-questions point and rule 5 are simplified, and rule 5 adds a final self-check that status is `ready` when only volumes, end date, budget or integrations are open.
- Golden-case test on v7: 3 of 3 runs gave `status: ready`, empty `blocking_reasons`, and all estimation questions non-blocking. Three runs say little about rare deviations, so keep monitoring in the code runs.
- ADR-066 now notes that the orchestrator enforces the rule with a deterministic guard (`guard_overrides`).

## Resource Planning and Financial in the chain (13 December)

- The chain now runs six agents: Meeting Intelligence, Scope & Requirements, Solution Architect, Estimation, Resource Planning and Financial.
- `resource-planning-agent` (version 5) and `financial-agent` (version 3) are mirrored in `agents/Resource-Planning.md` and `agents/Financial.md`. Version 3 of the Financial Agent is version 2 plus the function tool `calculate_pricing`.
- New checks in code: the resource plan against `team.json`, and the Financial Agent's approval flags against the calculator. See ADR-067 and ADR-068 (both proposed).
- Golden case: EUR 4,048.50 at 42.95 % margin (green) for the lower-market rate card. The agents vary between runs, so the live test can still fail on the estimate or the plan.

## Risk & Quality in the chain (13 December)

- `risk-quality-agent` (version 2) is the seventh and last step, after Financial, and is mirrored in `agents/Risk-and-Quality.md`.
- Its report (`pass`, `pass_with_warnings` or `fail`) is internal. A blocking report stops the chain.
- This is the light MVP version: one review after Financial, not the three described for the full agent.

## Solution Architect v5 (13 December)

- `solution-architect-agent` version 5 reuses a component only when a requirement asks for something in its `covers` list, and every reuse module needs a matching reuse mapping. Mirrored in `agents/Solution-Architect.md`.

## Proposal draft in the chain (13 December)

- `proposal-agent` (version 2) is the eighth and last step and is mirrored in `agents/Proposal.md`. It runs only when Risk & Quality does not block.
- The code builds the Public Proposal DTO, checks the draft for internal information and renders it with `mockdata/proposal-template.md` (ADR-069, proposed). Nothing is sent.

## Approval step (13 December)

- A drafted proposal now ends the chain in `awaiting_approval`. The owner approves, rejects or asks for changes with `backend/scripts/approve.py`, and each decision is logged (`05-Workflows.md` chapter 10, ADR-070, proposed).
- Covers T-031 (red margin needs explicit approval), T-033 (a rejection releases nothing) and T-015 as far as a changed document voids the approval.

## UI merge needs review (13 December)

- The approved golden-case run had three UI tasks (60 h) merged into one of 24 h, with only a note. More than 8 h removed now requires the acknowledgement `ui_hours_removed` at approval (ADR-071, proposed).
- Root cause recorded in `agents/Estimation.md`: the model splits UI work per view and adds a combined task for the same requirements. The original tasks of that run were not stored; three replays of its architect output reproduced the pattern.

## Estimation Agent v8 (13 December)

- `estimation-agent` version 8 forbids per-requirement "UI and backend" tasks, which was the cause of the split and doubled UI work. Mirrored in `agents/Estimation.md`. The UI merge and its review requirement are kept as a safety net.

## Proposal and contract templates (13 December)

- New proposal layout from `templates/proposal-template.md` with customer obligations, team allocation, milestones and payment terms; validity can be set with `approve.py approve --valid-until`.
- `approve.py contract ID` writes a contract draft from `templates/contract-template.md` for an approved proposal (ADR-072, proposed).
- Appendix A (hours per task) is not rendered until the owner decides to show effort to customers.

## Transcription (13 December)

- `transcribe.py` and `run_chain.py --audio` turn a recording into a structured transcript with speakers and timestamps that feeds Meeting Intelligence (ADR-073, proposed).

## Proposal timeline and team fixes (13 December)

- Timeline rows are computed from the phase dates, whole-project phases are not listed as milestones, and the team table shows each role's share of the work (sums to 100 %). The golden case starts on 2027-01-04 by default.

## Meeting preparation and clearer blocked runs (13 December)

- The New run page is now three steps: Prepare, Meeting, Check and start. The dashboard and sidebar button is "Prepare meeting". Prepare holds the names, market, start date and an interview guide (FR-MTG-002) in English or Norwegian, with seven themes and four questions marked as sizing the estimate. The guide is shown beside the recording. It can be copied or downloaded; ticks are not sent to the agents (ADR-078).
- A blocked or failed run lists each distinct reason once with a count, explains what the blocker means, and lets the owner edit the transcript and run again. The run page shows open questions as a card, with a draft email and a way to run again with the customer's answers. Review lists the open questions.
- `POST /runs/{id}/retry` takes an optional transcript, and `GET /runs/{id}` returns the transcript (ADR-078).
- A requirement about a later phase is moved to out of scope in code before the architecture runs, after a run was blocked on "evaluate version 2 after the MVP" (ADR-077, proposed).
- Fixed duplicate React keys when the same blocking reason came more than once.
- Optional local Swagger: `API_DOCS=1` shows `/docs`, ignored on any hosted configuration; calls still need the API key (ADR-079, proposed).
- Dashboard: a "Needs your attention" queue (proposals to review, stopped runs, rework) with links to the right page, a pipeline of runs started, proposals drafted and approved with the value per currency, and margin health (green, yellow, red). `GET /runs` also returns `open_questions`. The pipeline value no longer adds amounts in different currencies together.

## FastAPI layer (13 December)

- A local API for runs, proposals, approval and contract drafts (ADR-074, proposed). No login; 127.0.0.1 only.

## Frontend redesign (13 December)

- One design system and app shell; a runs list as home; the run page as a timeline of the agents with timings, tokens and results; review as a document preview with a decision panel; retry. The API gained `GET /runs`, `POST /runs/{id}/retry` and per-step timings and tokens.
- Proposal timeline rows now follow the assignments of each phase's tasks, and lower-case names are capitalised.

## Contract page (13 December)

- The contract has its own page: customer registration number and address, a confirmation, download, print to PDF and a way back to the dashboard. Maintainer comments are no longer shown in the draft.

## Steadier counts and plans (13 December)

- Code counts each entity once, keeps one business-rules and one notification capability (integrations and other kinds stay separate), moves weekend dates to weekdays and recomputes hours per person before the plan is checked. Estimation v14 and Resource Planning v7 are mirrored.

## Hours from counts, cost per market (13 December)

- `estimation-agent` version 12 returns counts; `sizing.py` computes hours (ADR-076). The UI merge guard is gone.
- Internal cost per market from `mockdata/cost-bases.json`: NO-UK prices are no longer compared with low-cost salaries.

## Second design pass (13 December)

- Dashboard with key figures, search, filters and run cards; live pipeline and charts on the run page; price split in review; dark mode; loading and empty states. `GET /runs` also returns the margin.

## New run page (13 December)

- Explains the flow; record, upload or paste; editable transcript before the run (`POST /transcriptions`).

## Next.js frontend (13 December)

- New run, run status, and proposal review with approval and contract draft (ADR-075, proposed).

## Language and file names (12 December, owner's instruction)

All documentation shall be in English. The whole V4 package has been translated, and `ENDRINGSLOGG-V4.md` has been renamed to `CHANGELOG.md`. The document files now have English names:

| Earlier name | Name now |
| --- | --- |
| `02-Systemarkitektur.md` | `02-System-Architecture.md` |
| `03-Agentarkitektur.md` | `03-Agent-Architecture.md` |
| `04-Datamodell.md` | `04-Data-Model.md` |
| `05-Arbeidsflyter.md` | `05-Workflows.md` |
| `06-Okonomi-og-estimering.md` | `06-Finance-and-Estimation.md` |
| `07-Utviklingsplan.md` | `07-Development-Plan.md` |
| `08-Test-og-kvalitetsplan.md` | `08-Test-and-Quality-Plan.md` |
| `09-Beslutningslogg.md` | `09-Decision-Log.md` |
| `10-Agent-Tools-og-API-Contracts.md` | `10-Agent-Tools-and-API-Contracts.md` |
| `11-Security-og-GenAIOps.md` | `11-Security-and-GenAIOps.md` |

Unchanged: `01-PRD.md`, the agent file names, the folder name `ScopePilot_documentation_v04/` (the backend reads `mockdata/` from this path) and the JSON keys and role values in `mockdata/`. The mock data text values (names of components, notes) have been translated. In `09` the two open points that had been resolved earlier (pricing and reuse policy, and the connection between Next.js and Python/Foundry) have been moved to a note instead of the open list. In `agents/Financial.md` the MVP status now describes the current pricing model.

## Backend in Azure Container Apps (13 December 2026)

- The API runs as a Docker image in Azure Container Apps (ADR-080). This changes the status of ADR-049 and ADR-055 (Container Apps was deferred).
- `runs/` is stored on an Azure Files share mounted at `/app/runs`. The mount and `RUNS_DIR` are configured and verified. A controlled same-image revision change preserved synthetic run and approval artifacts; after deploying the image from commit `1056ecb`, the same synthetic run and pending proposal remained readable. A separate restart test was not performed. `RUNS_DIR` sets the path (default: `runs/` in the repository). Secrets and settings are held in Azure only.

## Azure deployment check and frontend proxy origins (13 December 2026)

- **Implemented and deployed:** the exact-origin frontend API proxy is live with commit `1056ecb`. Production redeployment `dpl_6ifKiVSVcVvrHZAATtkw4x4hbkuD` is READY at `https://scopepilot-ai-liart.vercel.app`.
- **Verified:** Azure Container Apps revision `ca-scopepilot-api--0000005` is Provisioned and receives 100 % traffic with one replica; `/health` returned `{"status":"ok"}`. Azure Files is mounted at `/app/runs`, with `RUNS_DIR=/app/runs`. After deployment, the synthetic run and proposal remained readable through the protected Vercel proxy; both run and approval remain `awaiting_approval`, and `approved` is false. Earlier same-image revision checksums matched for the run JSON, approval request JSON and proposal draft. A synthetic WAV returned HTTP 200; a synthetic Meeting Intelligence call returned a structured object using Managed Identity. Application Insights ingestion is verified: the matching synthetic run identifier appeared once in `AppDependencies` in the existing linked workspace at 2026-12-13 20:20 UTC. Backend tests: 118 passed, 1 deselected. Frontend tests: 22 passed; typecheck and production build pass.
- **Built, source-matched and deployed:** image `scopepilotacr.azurecr.io/scopepilot-api:git-1056ecb-task01b`, built from commit `1056ecb` as Linux/amd64, local image ID `sha256:a03f7a8233d58550a26bb38e12985e4112bc598c038b84b436a012312145a10b`, ACR digest `sha256:d0ea6fd530790ade54b9bc582b08ba788cc6d183e57db2681ecadbc259e8bf58`. All 30 tracked files copied by the Dockerfile matched commit contents by SHA-256. The previously deployed `19748e3` image has been replaced.
- **Vercel:** `SCOPEPILOT_FRONTEND_ORIGINS` is saved in Production as the exact origin `https://scopepilot-ai-liart.vercel.app`. CLI `69.1.0` deployed the frontend successfully. An unauthenticated production request redirects to Vercel SSO; the authenticated CLI request was used for the scoped synthetic connectivity check.
- **Remaining limitation:** an independent restart test was not performed. The synthetic proposal remains pending human approval.

## System health and diagnostics (13 December 2026)

- Added a separate authenticated diagnostics API while preserving the public `/health` liveness contract.
- Added independent, cached routine checks and a manually triggered, bounded deep-diagnostics path with fixed status values, timestamps, latency, sanitized descriptions, deterministic aggregation and explicit stale-result reporting.
- Added exact-path frontend proxy access for diagnostics, retaining server-only API-key injection and exact-origin checks.
- Documented check limitations: ACA/ACR/Docker image metadata and App Insights ingestion are not inferred from FastAPI liveness; PostgreSQL remains planned; no model inference, new Azure resources, management-plane roles or Docker socket access.
- Added API contract, security guidance and focused diagnostics test scenarios.
- Verified the active Azure revision `ca-scopepilot-api--0000005` is provisioned and running at 100% traffic; its `/health` endpoint returned HTTP 200. Its deployed image predates the new diagnostics routes, which remain unavailable in production until an approved backend deployment.

## Task 02B — deploy and verify diagnostics (13 December 2026)

- Pushed Linux/AMD64 image `scopepilotacr.azurecr.io/scopepilot-api:task02b-6db1ff6` to the existing ACR (digest `sha256:b7d68b1140cda56c8691a9c76cbe934776d08ab16c7745ad3843c27aba7c2682`) and deployed ACA revision `ca-scopepilot-api--0000006`; it is Healthy with one replica and 100% traffic.
- Preserved system-assigned Managed Identity, `RUNS_DIR=/app/runs`, and the Azure Files mount. The temporary-file probe passed; two existing runs and the awaiting-approval proposal remained accessible and unapproved.
- Direct `/health` and Vercel-proxy diagnostics GET/deep POST returned HTTP 200. Foreign Origin and invalid API key were rejected (403/401); immediate deep retry was rate-limited (429, `Retry-After`). Anonymous Vercel access continued to redirect to SSO (302).
- Latest diagnostic snapshot overall was `unknown`: Foundry project access, Managed Identity, Speech reachability and Azure Files were healthy; required-agent/model check was unknown due first-page truncation; ACA/ACR/Docker metadata and exporter ingestion remained unknown in the app-level checks; PostgreSQL remains planned. A separate read-only App Insights query observed 11 requests in the preceding 30 minutes.

## Task 03 — Settings and system status (13 December 2026)

- Added a Settings experience and sidebar health indicator using the existing authenticated diagnostics proxy. Automatic refresh uses lightweight diagnostics; deep checks remain manual and subject to the backend's process-local limit.
- Added browser-local appearance and meeting preferences, service status and verification details, planned integrations, and sanitized session diagnostics. Unverified inventory and deployment information is not presented as live fact.
- Updated the diagnostics contract, security guidance and UI regression scenarios. This frontend change has not been deployed.

## Task 04 — Meeting drafts and run lineage (13 December 2026)

- The frontend working tree stores unfinished meeting metadata, transcript and audio in browser IndexedDB. Microphone audio is checkpointed in approximately two-second PCM16 segments and reconstructed as WAV. Recovery is same-browser/device only; there is no automatic expiry or encryption promise, browser eviction/quota/storage failure is possible, and active recording cannot resume after termination. Beforeunload/back/in-app warnings are best effort.
- Retry idempotency mappings now use a separate IndexedDB database (`scopepilot-retry-idempotency`), not `localStorage`. Records contain only a fingerprint and canonical UUID key, are retained for replay, and storage failure blocks retry with a visible error.
- The bilingual interview guide has 21 questions with progress and a small-screen switch between the guide and transcript/recording panels. Guide ticks remain local and are not submitted to agents.
- Local draft cleanup is gated on explicit discard or successful `POST /runs` followed by `GET /runs/{id}` confirmation of the run ID and transcript. Cleanup/readback failures preserve local data where possible.
- Documented the implemented backend contract for explicit run lineage, version/history metadata, retries, canonical UUID idempotency for create and retry, staged replacement/reconciliation and advisory file locks. Backend and frontend validation details are recorded in `docs/08-Test-and-Quality-Plan.md`. The Task 04 source and documentation are included in deployment commit `9040536ad066f60ea589a50baadcfb37c9737961` and ACA revision `0000007`; deployed Foundry instructions were not changed.
- The backend emits `blocking_issues` only for blocked-proposal generated-text `forbidden wording: {repr(phrase)}` findings whose exact phrase also appears in the stored transcript. It returns all exact spans (0-based half-open JavaScript UTF-16 offsets), groups duplicate validator phrases, and supplies a noncausal warning. Other blocker types/unmatched phrases have no spans. This is a candidate text match, not causal proof; generic transcript editing remains the fallback.
- Documented crash recovery that persists chain results before proposal creation and reconciles approval requests across startup, including recovery of partial proposal folders created before `request.json`. Local `fcntl.flock` cross-process behavior was tested; shared Azure Files semantics remain unverified and are a deployment QA gate, so no cross-replica guarantee is claimed.
- Clarified that the recording checkbox is only a capture gate, not durable individual consent evidence. Owner privacy review remains outstanding for unencrypted browser-local meeting data with no automatic expiry.
- Updated active documentation files `docs/04-Data-Model.md`, `docs/05-Workflows.md`, `docs/08-Test-and-Quality-Plan.md`, `docs/10-Agent-Tools-and-API-Contracts.md` and `docs/11-Security-and-GenAIOps.md`.
