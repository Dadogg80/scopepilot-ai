# Document 10 – Agent Tools & API Contracts

**Project:** ScopePilot AI (proposed project name)  
**File name:** `10-Agent-Tools-and-API-Contracts.md`  
**Revision:** v0.4  
**Date:** 12 December 2026  
**Status:** Draft for review

This is a separate document because tool access is a central part of the agent architecture.

## 1. Common tool standard

All tools shall be documented with name, purpose, area of use, input schema, output schema, permitted agents, access requirements, validation rules, side effects, approval requirements and error handling.

## 2. Tool categories

| Category              | Example                        | Approval    |
| --------------------- | ------------------------------ | ----------- |
| Read                  | Fetch project context          | No          |
| Knowledge             | Search for technical references | No         |
| Analysis              | Calculate estimate and margin  | No          |
| Draft                 | Create PRD draft               | No          |
| Authoritative data    | Change employee cost           | Yes         |
| Commercial action     | Change approved proposal       | Yes         |
| External communication | Send proposal by email        | Yes         |

## 3. Structured output

The following JSON structure is proposed as the common result format for agent tasks. Individual agents shall in addition have their own domain-specific schemas. The fields `runId`, `inputVersion` and `warnings` are carried over from the V3 envelope (run_id, input_version, warnings). The field `sourceReferences` corresponds to V3 `evidence_refs`.

```json
{
  "runId": "run-001",
  "agentId": "scope-requirements-agent",
  "taskId": "task-001",
  "projectId": "project-001",
  "scopeId": "scope-001",
  "inputVersion": "v1",
  "status": "needs_clarification",
  "result": {},
  "sourceReferences": [],
  "assumptions": [],
  "openQuestions": [],
  "risks": [],
  "warnings": [],
  "approvalRequired": false,
  "nextActions": []
}
```

## 4. Error handling

The system shall distinguish between validation errors, missing information, missing approval, access errors, temporary service errors and permanent errors.

Automatic retries shall only be performed when the operation is safe to repeat. All significant side effects shall be protected against double execution.

## 5. Tool contracts carried over from V3

V3 proposed the following tools. They have not been explicitly replaced in V4, but several overlap with the V4 tools per agent. Names and boundaries must be harmonised in the detailed design.

| V3 tool | Purpose | Closest V4 tool |
| --- | --- | --- |
| `list_available_resources(skill, start, end)` | Capacity and matching IDs, without cost data | `get_availability`, `calculate_capacity` |
| `get_estimation_reference(task_type, technology, reuse_mode)` | Ranges and provenance | `get_estimate_benchmarks`, `get_estimate_benchmark` |
| `find_reusable_components(requirements, stack)` | Candidates and licence restrictions | `get_component_templates`, `search_technical_knowledge` |
| `validate_schedule(assignments, dependencies, capacity_snapshot)` | Conflicts and feasibility | No equivalent in V4 (kept) |
| `calculate_internal_cost(assignments, rate_snapshot, overhead_policy)` | Reproducible totals | `calculate_project_cost` |
| `calculate_customer_price(scope, pricing_policy, billing_rates)` | Customer-facing lines | `calculate_margin`, `simulate_discount` |
| `validate_public_quote(public_quote, approved_scope)` | Schema and disclosure check | No equivalent in V4 (kept) |

Tools are read-only or pure calculations in the MVP, with the exception of controlled storage of runs, drafts and approvals. Access is enforced on the server side.

## 6. Public Proposal DTO (carried over from V3, clarified)

Proposal Agent and its tools (`get_approved_scope`, `get_financial_calculation` etc.) shall only return a validated, customer-safe Public Proposal DTO. The DTO is built in the backend by a Public DTO Builder and checked by a disclosure validation (the V3 tool `validate_public_quote`) before the agent gets access. Tools that expose internal cost rates, margins or internal agent history shall not be available to Proposal Agent.

## 7. EmailService (approved)

All email sending goes through an internal `EmailService` interface behind the approval check. Sending uses idempotency keys to prevent double sending. Incoming email is received via webhook and linked to customer, project and scope. Test sendings go only to controlled test addresses.

## 8. System health diagnostics API

The lightweight liveness endpoint remains public and unchanged:

| Method | Path | Authentication | Purpose |
| --- | --- | --- | --- |
| `GET` | `/health` | None | Process liveness only; returns `{"status":"ok"}` |
| `GET` | `/diagnostics` | `X-API-Key` | Return the routine cached diagnostics snapshot |
| `POST` | `/diagnostics/deep` | `X-API-Key` | Manually refresh bounded, read-only dependency checks; request has no user-controlled target |

The Next.js proxy exposes the diagnostic paths through its existing exact-origin and `X-ScopePilot-Client: web` checks, injecting the API key only server-side. Responses use `Cache-Control: no-store`. The API returns HTTP errors for authentication or transport failures; an individual unhealthy dependency is represented in the response rather than by a success-shaped fallback.

```json
{
  "generated_at": "2026-12-13T20:00:00+00:00",
  "overall_status": "unknown",
  "checks": [
    {
      "id": "azure_container_apps",
      "status": "unknown",
      "checked_at": null,
      "latency_ms": null,
      "description": "Control-plane state is not verified by this runtime.",
      "verification_method": "No Azure management-plane query is performed.",
      "stale": false
    },
    {
      "id": "postgresql",
      "status": "planned",
      "checked_at": null,
      "latency_ms": null,
      "description": "PostgreSQL is deferred.",
      "verification_method": "Not applicable until PostgreSQL is introduced.",
      "stale": false
    }
  ]
}
```

`status` is exactly one of `healthy`, `degraded`, `unhealthy`, `unknown` or `planned`. Overall aggregation ignores `planned` and applies the precedence `unhealthy` > `degraded` > `unknown` > `healthy`. `generated_at` is an ISO-8601 timestamp; each check's `checked_at` and `latency_ms` are null when no live verification has occurred. Stale cached data is explicitly flagged. Descriptions and verification methods are sanitized and must not contain credentials, raw exception messages, endpoint URLs or sensitive identifiers.

The response contains independent records for frontend/Vercel request handling, FastAPI, Container Apps, ACR, Docker/image metadata, managed identity, Foundry, required Foundry agents/model deployment, Azure AI Speech, Application Insights, Azure Files and PostgreSQL. `healthy` means only that the documented verification method succeeded; it does not assert an unqueried management-plane state, deployment readiness or telemetry ingestion.

The Settings UI and sidebar use the same authenticated proxy. Automatic refresh uses only `GET /diagnostics`; the deep check is an explicit user action. A concurrent deep check can return HTTP 409, and HTTP 429 supplies `Retry-After` for the minimum wait. The backend limit is process-local, not a distributed guarantee. The Foundry agent/model check can remain unknown when the first metadata page is truncated; it is not an authoritative inventory.

## 9. Task 04 run lineage and idempotency contract (implemented locally; not deployed)

The following describes the coordinated backend implementation. It is local and uncommitted, has not been deployed, and must not be read as a production contract.

| Method | Path | Task 04 behavior |
| --- | --- | --- |
| `POST` | `/runs` | Optional canonical lowercase UUID `Idempotency-Key`. Same key and normalized payload returns the original HTTP 202 metadata, even after completion; changed payload returns HTTP 409. Omitting the key retains prior create behavior. |
| `GET` | `/runs` | Includes lineage, version and status metadata for each run. |
| `GET` | `/runs/{id}` | Includes the stored transcript and `lineage_history`, ordered oldest to newest. The client confirms submitted data by checking the returned ID and `.transcript`; there is no separate `/transcript` route. |
| `POST` | `/runs/{id}/retry` | Returns HTTP 202 with `{run_id, lineage_id, parent_run_id, supersedes_run_id}`. The new run inherits the source run's explicit lineage. Optional idempotency is bound to source run and inherited options: same key and normalized payload returns the original response, including after completion; changed payload or source returns HTTP 409. |
| Proposal response | `/runs/{id}/proposal` | Includes lineage identifiers. |

Names are not used to infer lineage. Only an earlier `awaiting_approval` proposal may be superseded, and the previous pending proposal is retired only after replacement staging succeeds. `approved` and `needs_revision` statuses and their audit records/documents are not rewritten; approved contract access remains valid. Concurrent reruns in one lineage return HTTP 409.

Replacement is staged under a hidden `preparing` state; the prior `awaiting_approval` proposal is then superseded and its audit persisted before the replacement is activated. The chain result is persisted before proposal creation. Startup idempotently finds or creates the approval request and finalizes run state, recovering faults immediately before or after request creation. Read and decision paths also reconcile interrupted transitions. Approved and `needs_revision` proposals and their records remain unchanged. The idempotency key hash and payload fingerprint are stored in run JSON; there is no separate TTL beyond run storage. The frontend deletes a local meeting draft only after create returns successfully and `GET /runs/{id}` confirms the expected ID and transcript (only CRLF, CR and LF newline encodings are considered equivalent; all other text must match exactly). If confirmation fails, the user can repeat readback of the same run without posting another execution.

Run updates use OS advisory `fcntl.flock` locks on files in `RUNS_DIR` to protect lineage/idempotency operations. Local cross-process behavior was tested; startup fails queued/running work only when its lock is not held, and stale empty/malformed lock marker files are harmless. Shared Azure Files lock semantics have not been verified and remain a deployment QA gate; these locks do not establish a cross-replica guarantee. Current backend validation results are recorded in `08-Test-and-Quality-Plan.md`. Implementation remains local/uncommitted and not deployed.

### 9.1 Transcript-location limitations (04B)

For a blocked proposal, `result.blocking_issues` is emitted only for a generated-proposal `forbidden wording: {repr(phrase)}` finding when that exact phrase also occurs in the stored input transcript. Each item has `code: "proposal_wording_match"`, `source: "Proposal"`, an explicit noncausal warning message, and `occurrences` containing every exact transcript occurrence. Offsets are 0-based half-open JavaScript UTF-16 code-unit offsets and `text` is the exact matched excerpt. Duplicate validator phrases are grouped. Other blocker types and unmatched phrases do not get structured locations.

This overlap is only a candidate match; it is not evidence that the transcript caused or is otherwise causally related to the proposal wording. The frontend may use only validated, exact spans when supplied; otherwise it offers generic full-transcript editing. Legacy blocker text cannot establish a position, so no span is fabricated. This limited behavior does not imply comprehensive or causal end-to-end transcript highlighting.

### 9.2 Browser retry-key mapping

The frontend stores retry idempotency mappings in a dedicated IndexedDB database, `scopepilot-retry-idempotency` version 1, with one `keys` object store. The mapping key is SHA-256(source run ID + effective transcript); records contain only `{fingerprint, key}` with a canonical UUID, not transcript or customer fields. This mapping is not stored in `localStorage`. A single read-write transaction performs get-or-add, so same-origin tabs share the allocated mapping. Mappings are retained for replay after a lost response or completion. IndexedDB failure prevents the retry POST and produces a visible run-page error.

Frontend validation results are recorded in `08-Test-and-Quality-Plan.md`. The implementation is local/uncommitted and not deployed.

### 9.3 Task 05 clarification lifecycle contract (local; not deployed)

`GET /runs/{id}` returns `clarifications`, `clarification_progress`, `execution_metrics`, and executed/reused agent names to the authenticated owner. Each clarification carries its stable lineage ID, wording/category/aliases, priority/materiality/status, latest answer and append-only answer history, source evidence, originating agent/run, creation/resolution timestamps and reasons, reopening reason, introduction revision, and transition/source provenance. `GET /runs` adds clarification round/open/new/repeated/resolved counts, agent execution count where available, and stalled status. Metrics are counts; question, answer and transcript text are not telemetry attributes.

`POST /runs/{id}/retry` accepts a JSON body with optional `transcript`, `answers`, and `reopenings`:

```json
{
  "answers": [
    { "clarification_id": "cl-<stable-id>", "answer": "Customer-supplied text", "complete": false }
  ],
  "reopenings": [
    {
      "clarification_id": "cl-<stable-id>",
      "reason": "Documented reason",
      "evidence": "Optional new source evidence",
      "blocking": true
    }
  ],
  "deferrals": [
    { "clarification_id": "cl-<stable-id>", "reason": "Awaiting a customer decision" }
  ]
}
```

`complete` defaults to `false`; completeness is never inferred. A partial answer remains unresolved. A resolved/deferred record must be explicitly reopened before answering; reopening requires a reason, and resolved records additionally require new evidence or a changed blocking assessment. Deferral requires a reason and remains unresolved. IDs must belong to the source run's ledger. A reopening and answer may be submitted together; deferral is exclusive with an answer/reopening for the same ID. Answers, reopenings, and deferrals are stored separately from the transcript and passed as structured revision context. A retry can carry multiple lifecycle actions in one request. Existing transcript-editing retry remains supported.

The retry idempotency fingerprint covers the source run, effective transcript, normalized answer text/completeness, and reopening reason/evidence/blocking assessment. The browser IndexedDB record stores only the SHA-256 fingerprint and UUID; raw customer data is not persisted there. Run JSON remains the backend source of record, and the customer-facing proposal route does not expose internal clarification history. No Foundry instruction/schema update is deployed; owner authorization is required before production synchronization.
