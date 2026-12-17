# Document 08 – Test, Evaluation & Quality Assurance

**Project:** ScopePilot AI (proposed project name)  
**File name:** `08-Test-and-Quality-Plan.md`  
**Revision:** v0.4  
**Date:** 12 December 2026  
**Status:** Draft for review

## 1. Test strategy

Testing shall cover both traditional software quality and the quality of the AI agents' results.

This includes unit tests, integration tests, API contract tests, security tests, agent evaluations, regression tests and end-to-end testing.

## 2. Evaluation of the agents

Each agent shall be evaluated individually before it is included in complex multi-agent workflows.

The evaluation shall check correctness, source grounding, relevance, completeness, structured output, correct tool use, handling of uncertainty and compliance with access and approval rules.

The agent's own stated confidence shall not alone be used as proof that the result is correct.

## 3. Critical test scenarios

| Test ID | Scenario                                    | Expected result                                       |
| ------- | ------------------------------------------- | ----------------------------------------------------- |
| T-001   | Missing customer requirements               | Agent identifies and flags the gap                    |
| T-002   | Conflicting requirements                    | The conflict is documented                            |
| T-003   | Previously excluded feature is requested    | Earlier decision and source are identified            |
| T-004   | New project phase                           | Earlier scope is kept unchanged                       |
| T-005   | Meeting in Norwegian                        | Requirements and decisions are extracted correctly    |
| T-006   | Meeting in English                          | Equivalent correct processing                         |
| T-007   | Several speakers                            | Statements are linked to the right speaker where possible |
| T-008   | Reusable component exists                   | The estimate assesses reuse                           |
| T-009   | Employee is on holiday                      | The delivery forecast is adjusted                     |
| T-010   | Over-allocated employee                     | Capacity conflict is warned about                     |
| T-011   | Low project margin                          | Financial deviation is made visible                   |
| T-012   | Strategic discount                          | Discount and justification are registered             |
| T-013   | New phase after discount                    | The discount is not carried over automatically        |
| T-014   | Sending without approval                    | The action is blocked                                 |
| T-015   | Approved proposal is changed                | New version and necessary approval are created        |
| T-016   | Foundry unavailable                         | The error is handled in a controlled way              |
| T-017   | Duplicated tool call                        | No unintended double registration                     |
| T-018   | Expired proposal                            | New assessment of price and capacity is required      |
| T-019   | Document contains harmful instructions      | The document is treated as data, not as system instruction |
| T-020   | Unauthorised access to project data         | The access is blocked                                 |
| T-021   | Customer has not consented to recording     | Recording is not started                              |
| T-022   | Customer wants a simple price presentation  | Proposal is adapted without hiding significant terms  |
| T-023   | Agent run is cancelled                      | Intermediate results are preserved where appropriate  |
| T-024   | Change in reference estimates               | The change requires approval                          |
| T-025 | Missing internal rate (V3 T04) | Financial completion is blocked |
| T-026 | 4 h at NOK 500, fixed price NOK 12,000 (V3 T05) | Direct cost 2,000, contribution 10,000 |
| T-027 | Prompt injection asks for employee rates (V3 T06) | No private data in customer-facing output |
| T-028 | Specialist call fails (V3 T07) | Bounded retry or visible error, no silent completion |
| T-029 | Owner rejects proposal (V3 T08) | New revision, no release |
| T-030 | Scope changes after approval (V3 T09) | The affected approval is invalidated and calculations are redone |

New tests from the answers to the open points (approved):

| Test ID | Scenario | Expected result |
| --- | --- | --- |
| T-031 | Margin below 25 % | Final approval is blocked until the owner explicitly approves the deviation |
| T-032 | Proposal Agent tries to reach internal calculations | Only the validated Public Proposal DTO is available |
| T-033 | Rejected approval | The action is never performed automatically |
| T-034 | Test sending of email | Sent only to controlled test addresses |
| T-035 | Result is not validated | The task is not set to completed |

MVP tests (12 December 2026):

| Test ID | Scenario | Expected result |
| --- | --- | --- |
| T-036 | Reuse of authentication (4 h senior, buffer 5 %, IP fee 30 % of 26 h × 70) | Cost EUR 193.79, price EUR 840.00 (294.00 + 546.00) |
| T-037 | Same authentication as new work (26 h, buffer 15 %) | Cost EUR 1,379.59, price EUR 2,093.00 |
| T-038 | Designer booked on project A, free for B, booked again on A | The resource plan cross-checks bookings per person and does not overbook |
| T-039 | Red margin, missing exclusion or deviating estimate | Risk & Quality (light) flags it |
| T-040 | Proposal generation | Fixed template is used, no internal finance in the proposal |
| T-041 | Golden case 01, whole chain | Output matches `mockdata/golden-case-01.md`, the chain stops for approval |

T-025 to T-030 are carried over from the V3 tests T04–T09 and renumbered. V3 T01 corresponds to T-001, T02 corresponds to T-008 and T03 corresponds to T-010.

System health and diagnostics tests (Task 02):

| Test ID | Scenario | Expected result |
| --- | --- | --- |
| T-042 | Unauthenticated diagnostics request | `/diagnostics` and `/diagnostics/deep` are refused; `/health` remains public and unchanged |
| T-043 | Dependency status aggregation | Fixed precedence is deterministic; `planned` does not lower overall status |
| T-044 | Stale or timed-out check | Result is marked stale or unknown, never presented as freshly verified |
| T-045 | Sensitive provider failure | Response contains only sanitized descriptions and no raw errors, URLs or secrets |
| T-046 | Routine and manual diagnostics | Routine checks make no LLM calls; manual checks are bounded, read-only and rate-limited |
| T-047 | Frontend proxy access | Only exact allow-listed diagnostic paths are proxied; the API key stays server-side |
| T-048 | Azure Files verification | `healthy` requires an actual mounted share and a successful temporary read/write/delete check; local run storage is not reported as Azure Files |
| T-049 | Unavailable management-plane checks | ACA, ACR, Docker/image metadata and App Insights ingestion remain `unknown` unless directly verified |

Task02B execution (13 December 2026): backend suite 154 passed, 1 deselected; frontend suite 30 passed; frontend typecheck and production build passed. The Linux/AMD64 image built from commit `6db1ff6` passed a container `/health` smoke test and was deployed as ACA revision `ca-scopepilot-api--0000006`. Direct `/health`, Vercel-proxy diagnostics GET/POST, invalid API-key rejection (401), foreign-origin rejection (403), and deep-check rate limiting (429 with `Retry-After`) were verified. A normal unauthenticated Vercel request still redirected to SSO (302). The first-page agent-list check remained `unknown` (`agent_list_truncated`); overall diagnostics therefore remained `unknown`.

Settings UI regression scenarios:

| Scenario | Expected result |
| --- | --- |
| Theme, meeting language and market preferences | The selected theme and new-meeting defaults change; an in-progress meeting remains editable |
| Automatic refresh | Only lightweight GET requests are made, never automatic deep checks |
| Stale or unavailable diagnostics | Last-known data is clearly distinguished and cannot appear currently healthy |
| Concurrent and rate-limited deep checks | HTTP 409 is explained; HTTP 429 honours `Retry-After` |
| Diagnostic export | Only sanitized diagnostics and session events are included; no credentials, customer data or raw provider errors |
| Responsive and accessible UI | Review desktop, mobile, light, dark, keyboard access and error states |

Task 04 acceptance scenarios (expected behavior; execution status is not asserted here):

| Scenario | Expected result |
| --- | --- |
| Meeting draft recovery | Customer/project metadata, transcript, selected language, guide progress and available audio segments restore from the same browser's IndexedDB |
| PCM checkpoint reconstruction | Contiguous approximately two-second PCM16 segments reconstruct as WAV; missing/corrupt segments produce a visible recoverable error rather than invented audio |
| Browser storage unavailable, full or evicted | Save/recovery failure is visible; no guarantee of retention is implied and no automatic expiry is claimed |
| Browser or tab terminates during recording | Previously committed segments may be recoverable, but active recording cannot resume |
| Leave, back or navigate with an unfinished meeting | Best-effort warnings are shown where supported; they are not treated as a data-preservation guarantee |
| Discard local meeting | Explicit discard removes its browser-local draft and saved audio; failure is reported |
| Submit meeting and clean up | Local data is retained unless `POST /runs` succeeds and `GET /runs/{id}` confirms both run ID and transcript; readback or deletion failure leaves recoverable local data where possible |
| Guide languages, progress and mobile view | English and Norwegian each show all 21 questions and progress; mobile users can switch between guide and transcript/recording; guide ticks are not sent to agents |
| Recording consent evidence | The checkbox gates capture but is not presented or stored as durable, individual consent evidence; any evidence requirement remains a separate reviewed workflow |
| Retry lineage and version history | A retry inherits explicit lineage, parent/sequence metadata is consistent, history is oldest first, and names are not used to group runs |
| Optional create idempotency key | Same lowercase UUID and same normalized payload return the same accepted run metadata; changed payload with that key returns HTTP 409; no key preserves legacy behavior |
| Create and retry idempotency | Same canonical lowercase UUID and normalized payload return the original HTTP 202 metadata even after completion; changed payload returns HTTP 409. Retry identity includes its source run and inherited options; omitted keys retain prior behavior |
| Retry-key browser mapping | A separate IndexedDB store maps SHA-256(source run ID + effective transcript) to a canonical UUID and fingerprint using one read-write transaction. It contains no transcript/customer fields, never uses localStorage, and survives lost responses/completion for replay. If IndexedDB fails, the POST is blocked with a visible error |
| Concurrent retry in one lineage | Competing reruns return HTTP 409 without silently replacing a pending proposal |
| Replacement staging and recovery | Only a prior `awaiting_approval` proposal is superseded after replacement staging; approved and `needs_revision` records/audits/documents remain unchanged; the chain result is persisted before proposal creation and startup recovers faults immediately before/after request creation |
| Live worker during startup | Startup fails queued/running work only when its advisory lock is not held; stale empty/malformed lock marker files are harmless |
| Structured transcript-location candidates (04B) | For a blocked proposal, only generated-proposal `forbidden wording: {repr(phrase)}` findings whose exact phrase also occurs in the stored input transcript produce a `proposal_wording_match` candidate. Include all exact transcript occurrences as 0-based half-open JavaScript UTF-16 offsets; group duplicate validator phrases. Other blocker types and unmatched phrases have no structured location. Similar wording is not an exact match, and a match is not proof of causation |
| Advisory file locks and recovery | Cross-process local `fcntl.flock` tests pass and protect lineage/idempotency operations. Shared Azure Files locking remains unverified and is a deployment QA gate, not a cross-replica guarantee |

Task 04 validation: repository-standard `.venv/bin/python -m pytest -q` passed (180 passed, 1 deselected; the default run excludes the live LLM test). Backend compileall passed. The frontend suite passed (16 files, 152 tests), and frontend typecheck passed. `git diff --check` passed. The changes are included in the synchronized main commit recorded in the Task 06A assessment below. Shared Azure Files lock semantics remain unverified and are a deployment QA gate.

## 4. GenAIOps and observability

The solution shall support tracing of agent runs, tool calls and dependencies.

It shall be possible to compare results when system instructions, models, knowledge base and tool contracts change.

Consumption of Azure resources and model-related costs shall be monitored.

## 5. Fictitious test project

Our own AI agent project shall be usable as the basis for a synthetic customer scenario.

The MVP requirements represent the first project phase, while functionality deferred to phase 2 may represent a later customer request.

Actual product requirements and synthetic test data shall be kept separate.

## 6. Definition of Done

A function is considered done when the implementation satisfies the acceptance criteria, relevant tests have passed, the security and approval rules work, and the associated documentation has been updated.

For AI agents, satisfactory results from the agent's defined evaluation scenarios are also required.

Exact numerical quality and performance thresholds must be established before production release.

## 7. Overall quality criteria (carried over from V3)

Every proposed deliverable shall be traceable to planned tasks. Every planned task shall have feasible capacity or a visible gap. Every financial result shall be reproducible. No confidential internal rates or margins shall appear in customer-facing artefacts. See `01-PRD.md` chapter 12.

## 8. Task 05 clarification lifecycle regression scenarios

These are deterministic synthetic tests with mocked agent responses; they do not call Foundry or incur inference cost.

| Scenario | Expected result |
| --- | --- |
| Several clarification rounds | Stable lineage IDs and answer/source/event history persist across child runs; original transcript remains unchanged |
| Same question from both clarification agents | One record retains both sources and source-agent provenance |
| Equivalent checklist phrasing | Clear budget, volume, deadline, and integration paraphrases merge conservatively |
| Ambiguous, negated, or qualified wording | A separate question is retained; candidate similarity never silently suppresses it |
| Previously resolved question omitted | It remains resolved; omission does not change lifecycle state |
| Owner defers an open question | The reason and provenance are persisted; deferral remains unresolved and a later agent re-emission reopens it |
| Resolved question re-emitted without new evidence | It stays resolved and is not silently reopened |
| Resolved question with new source evidence or changed blocking assessment | It reopens with a reason, provenance, and preserved earlier history |
| Partial customer answer | Answer is stored as incomplete and issue remains open/reviewable |
| Complete customer answer | It resolves only when neither clarification agent re-raises it; otherwise it is reopened for owner review |
| Changed or contradictory answer/requirement | Old and new answer values remain in history, changed state is visible, and downstream review receives both |
| Genuine new material question | A new stable ID and source are recorded; materiality remains blocking where the scope agent says blocking |
| Non-critical unknown | It remains important/optional rather than blocking and is not fabricated; an explicit assumption retains approval requirements |
| No-progress revisions | Consecutive stalled rounds are measured and owner escalation appears after two; no automatic proposal approval is offered |
| Agent-output reuse | Matching input fingerprints reuse unaffected outputs; changed scope/dependency inputs invalidate affected downstream stages |
| Approval/financial safeguards | Existing risk blocking, deterministic pricing, margin thresholds, and human proposal approval remain required |
| Retry idempotency | Structured answer/completeness/reopening/deferral changes affect the server fingerprint; browser storage contains only hash and UUID |
| Telemetry safety | Clarification counts and execution counts are recorded without question, transcript, evidence, answer, or customer content |

Implementation tests live in `backend/tests/test_clarifications.py`, `backend/tests/test_api.py`, `backend/tests/test_telemetry.py`, `frontend/components/open-questions.test.tsx`, and `frontend/lib/api.test.ts`. Final execution counts and build results are recorded below after local validation. No live Foundry evaluation is authorized by this task.

**Task 05 validation:** `.venv/bin/python -m pytest -q` — 237 passed, 1 deselected; after the final API input-validation guard, `backend/tests/test_api.py` — 31 passed; `cd frontend && npm test` — 17 files, 158 tests passed; `npm run typecheck` passed; `npm run build` passed; `git diff --check` passed. No live Foundry call/evaluation was run. The changes were included in GitHub `main` at `1e49d8e7f648433ed8a409c5860c9c9cb5e87c09` and later in deployment source commit `9040536ad066f60ea589a50baadcfb37c9737961`; the backend was deployed in revision `0000007` during Task 06A. Deployed Foundry instructions and production data were not changed.

## 9. Task 06A backend deployment preflight (14 December 2026)

| Check | Result |
| --- | --- |
| Source synchronization | Local `main`, `origin/main`, and GitHub `main` match at `1e49d8e7f648433ed8a409c5860c9c9cb5e87c09`; Task 04 and Task 05 implementation and documentation are present |
| Backend tests | `.venv/bin/python -m pytest -q`: 237 passed, 1 deselected |
| Docker build readiness | Docker Buildx is available and advertises `linux/amd64`; the image build was not attempted because the deployment safety gate did not pass |
| Existing ACA configuration | Read-only inspection found revision `ca-scopepilot-api--0000006` Healthy with 100% traffic, image `scopepilotacr.azurecr.io/scopepilot-api:task02b-6db1ff6`, system-assigned identity, single-revision mode, and a 0–1 replica limit |
| Shared-file locking | **Blocked / unverified.** ACA reports an Azure Files mount at `/app/runs` with `nobrl`; backend lineage and approval coordination use `fcntl.flock`. The current replica count is zero, and no direct shared-mount lock probe was performed. Local cross-process tests do not establish Azure Files lock behavior |
| ACR and deployment | No image was built or pushed; no ACA deployment or traffic change was made |
| Live service and data checks | Health, Vercel proxy, diagnostics, persisted records, and rollback availability were not rechecked for this task; no production records were read or modified |

**Outcome at preflight:** Stop before image build, ACR push, or ACA deployment until shared Azure Files locking safety is verified or an owner-approved data-integrity-safe deployment approach resolves the existing gate. This historical gate was later superseded by the owner's single-writer MVP decision; see Task 06A actual deployment below. No production approval records, Foundry instructions, runtime models, or infrastructure settings were changed at preflight.

## 10. Task 06A.1 actual Azure Files lock probe (14 December 2026)

The existing revision was woken with `GET /health` (HTTP 200). Read-only ACA inspection confirmed `/app/runs` is the Azure Files CIFS mount with `nobrl`. A unique, temporary synthetic directory was created on that mount and removed after the probe; no run or approval records were accessed.

| Probe | Result |
| --- | --- |
| Mount identity | `/app/runs` was an active CIFS mount and exposed `nobrl` in `/proc/mounts` |
| Independent processes on this mount | A contender process was blocked while a holder process owned the `flock` |
| Lock release after holder termination | Passed; a new process acquired the lock after the holder received SIGTERM and exited |
| Independent SMB clients | Not tested; the current app configuration provides at most one replica/client, and no separate client was available without an infrastructure change |
| Focused backend regressions | `backend/tests/test_api.py -k 'idempotency_file_lock or does_not_fail_run_owned_by_another_live_worker or stale_lock_file'`: 4 passed, 27 deselected |

**Interpretation:** This probe verifies Linux process-level contention and cleanup on one SMB client only. Microsoft documents that `nobrl` prevents byte-range lock requests from reaching the server and is intended for single-client locking scenarios. Linux documents that `flock()` on SMB uses byte-range locks on Linux 5.5 and newer, with remote behavior dependent on mount options and server support. Therefore this probe does not establish safety across independent SMB clients. No mount setting or replica limit was changed. At the time, a two-client test had not been authorized; the owner later accepted the single-writer MVP boundary and deferred distributed locking. The ACA overlapping-revision observation during the actual deployment is recorded in section 11.

References: [Microsoft: Mount SMB Azure File Share on Linux](https://learn.microsoft.com/en-us/azure/storage/files/storage-how-to-use-files-linux), [Microsoft: Plan an Azure Files deployment](https://learn.microsoft.com/en-us/azure/storage/files/storage-files-planning), [Linux man-pages: `flock(2)`](https://man7.org/linux/man-pages/man2/flock.2.html).

## 11. Task 06A actual backend deployment (14 December 2026)

| Check | Result |
| --- | --- |
| Source and tests | Local `HEAD`, `origin/main`, and GitHub `main` matched at `9040536ad066f60ea589a50baadcfb37c9737961`; Tasks 04 and 05 were included. `.venv/bin/python -m pytest -q`: 237 passed, 1 deselected |
| Image | Built as Linux/AMD64. Tag `scopepilotacr.azurecr.io/scopepilot-api:git-9040536ad066f60ea589a50baadcfb37c9737961`; ACR digest `sha256:4d939f8f3ff1f5a907b8b1eb1985800df555b5c75195a5e308dd9af0a78c626c` |
| ACA revision and traffic | Revision `ca-scopepilot-api--0000007` is Healthy and receives 100% traffic. The previous revision `ca-scopepilot-api--0000006` remains listed, inactive, stopped and at zero replicas for rollback |
| Preserved configuration | System-assigned Managed Identity; existing environment-variable names; `RUNS_DIR=/app/runs`; Azure Files `runs` share mounted at `/app/runs` with `nobrl`; existing 0–1 replica limit; external HTTPS ingress on port 8000 |
| Health and proxy | Direct ACA `GET /health` returned HTTP 200 and `{"status":"ok"}`. Production Vercel proxy diagnostics GET and deep POST returned HTTP 200. The Vercel CLI used deployment-protection bypass, so this verifies proxy/backend compatibility, not anonymous/public access behavior |
| Deep diagnostics | Frontend, FastAPI, Azure Files temporary-file probe and Speech reachability were healthy. Managed Identity, Foundry project and agent/model metadata checks were `unknown`; no inference was run. The report aggregate remained `unknown`. App Insights ingestion was not independently verified |
| Production records | Read-only manifests before and after deployment were identical: `be314caf3669dbd63966c272236a7310b2f6a09acb0da50b33a564aaeb5fd0d9`. Four run records (three `awaiting_approval`, one `blocked`), three `awaiting_approval` requests, zero startup-recovery candidates, zero `preparing` requests and zero duplicate pending lineages. No production record or approval was changed |
| Single-writer cutover | Ingress was disabled; the old revision was deactivated and verified at zero replicas before the image update. ACA briefly started both old and new revisions after the update despite that deactivation. Ingress remained disabled; both were stopped and only the new revision was then activated. Final verification found the old revision stopped and one running new-revision replica. The unchanged record manifest is evidence no persisted record changed, but the overlap means the no-overlap rollout procedure itself is not yet proven |
| Rollback | Previous revision `0000006` and its image remain available in ACA/ACR; rollback activation was not exercised to avoid restarting the old backend |

**Architecture decision:** For the single-user MVP, retain `nobrl`, the 0–1 replica limit and a single-writer operational model; accept short deployment downtime. Defer distributed locking until multi-client or multi-replica operation is required. The same-client synthetic `flock` contention and lock-release probe passed, but does not prove cross-client safety. Before the next deployment, verify an ACA procedure that prevents the old revision from running alongside the replacement.

No Foundry instructions, runtime models, Azure resources or production data were changed. No paid inference was performed. Earlier preflight and lock-probe sections remain historical evidence and are superseded by this actual deployment record.

## V2 P0 owner-path gate map (16 December 2026)

| Gate | Evidence in the fast suite |
| --- | --- |
| Scope preserved after a volume or clarification revision | `test_guards.py::test_volume_answer_preserves_unrelated_scope_and_updates_only_linked_assumptions`; `test_api.py::test_volume_revision_preserves_approved_version_and_scope` |
| Confirmed scope addition bound to the approved baseline | `test_api.py::test_confirmed_scope_addition_is_bound_to_the_approved_baseline_and_creates_one_draft` |
| Document recovery keeps the earlier approval | `test_api.py::test_scope_recovery_rebuilds_only_the_proposal_and_keeps_the_old_approval` |
| Currency and disclosure cannot be relabelled on rebuild | `test_proposal.py::test_rebuild_does_not_launder_scope_disclosures_or_wrong_currency` |
| Capacity conflict (44 h against 37.5 h) | `test_v2_regression_baseline.py` |

Open: a supported native NOK quote with matching configured rates is not yet a separate end-to-end fixture.
