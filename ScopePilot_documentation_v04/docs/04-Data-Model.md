# Document 04 – Data Model Specification

**Project:** ScopePilot AI (proposed project name)  
**File name:** `04-Data-Model.md`  
**Revision:** v0.4  
**Date:** 12 December 2026  
**Status:** Draft for review

## 1. Database technology

PostgreSQL with Prisma ORM shall be used for structured data storage. Larger documents, audio recordings and other files shall be stored separately in document or object storage.

The database shall be the authoritative source for approved business data.

## 2. Core data models

The following entities are proposed as the basis for the detailed database model:

| Entity                  | Responsibility                                  |
| ----------------------- | ----------------------------------------------- |
| Customer                | Customer information and customer relationship  |
| CustomerDecisionProfile | Documented decision and proposal preferences    |
| Project                 | Overall customer project                        |
| Scope                   | Independent deliverable or project phase        |
| ScopeVersion            | Versioned delivery scope                        |
| Meeting                 | Customer meetings                               |
| MeetingConsent          | Consent to recording                            |
| Transcript              | Transcriptions                                  |
| TranscriptSegment       | Timestamped statements and speaker identity     |
| SourceDocument          | Imported documents and email                    |
| SourceReference         | Reference to a concrete source                  |
| Decision                | Decisions and agreements                        |
| Requirement             | Functional and non-functional requirements      |
| ScopeExclusion          | Explicit boundaries                             |
| OpenQuestion            | Unresolved questions                            |
| Assumption              | Documented assumptions                          |
| PRD                     | Product requirements specification              |
| SolutionArchitecture    | Technical solution design                       |
| DocumentVersion         | Document versions                               |
| Employee                | Employee information                            |
| Skill                   | Competence                                      |
| EmployeeSkill           | The employee's competence profile               |
| Availability            | Availability and absence                        |
| ResourceAllocation      | Project allocation                              |
| KnowledgeEntry          | Technical reference knowledge                   |
| ComponentTemplate       | Reusable components                             |
| EstimateBenchmark       | Reference estimates                             |
| Estimate                | Overall estimate                                |
| EstimateTask            | Detailed development tasks                      |
| WorkPackage             | Customer-facing work packages                   |
| Risk                    | Risk and consequence                            |
| FinancialCalculation    | Financial calculation                           |
| Proposal                | Customer proposal                               |
| ProposalVersion         | Proposal versions                               |
| CommercialAdjustment    | Discounts and commercial deviations             |
| ApprovalRequest         | Approval requests                               |
| AgentRun                | Agent runs                                      |
| AgentTask               | Delegated agent tasks                           |
| ToolCall                | Tool calls                                      |
| AuditLog                | Audit history                                   |
| ResourcePlan            | Preliminary resource plan (separate from confirmed ResourceAllocation) |
| WorkflowJob             | Persistent job in the PostgreSQL-based job queue (approved) |

`MeetingConsent` is a target data entity, not a claim that the current UI persists consent evidence. The meeting capture checkbox is a gate for starting capture only; it is not durable, individual, identity-bound consent evidence.

## 3. Relations

```mermaid
erDiagram
  CUSTOMER ||--o{ PROJECT : owns
  PROJECT ||--o{ SCOPE : contains
  PROJECT ||--o{ MEETING : includes
  MEETING ||--o{ TRANSCRIPT : produces
  TRANSCRIPT ||--o{ TRANSCRIPT_SEGMENT : contains
  SCOPE ||--o{ SCOPE_VERSION : has
  SCOPE_VERSION ||--o{ REQUIREMENT : defines
  SCOPE ||--o{ SCOPE_EXCLUSION : records
  SCOPE ||--o{ ESTIMATE : receives
  ESTIMATE ||--o{ ESTIMATE_TASK : contains
  ESTIMATE ||--o{ RESOURCE_PLAN : informs
  RESOURCE_PLAN ||--o{ RESOURCE_ALLOCATION : contains
  EMPLOYEE ||--o{ RESOURCE_ALLOCATION : receives
  ESTIMATE ||--o{ FINANCIAL_CALCULATION : supports
  SCOPE ||--o{ PROPOSAL : receives
  PROPOSAL ||--o{ PROPOSAL_VERSION : has
  AGENT_RUN ||--o{ AGENT_TASK : records
  AGENT_TASK ||--o{ TOOL_CALL : executes
```

The diagram shows the most important relations and is a corrected overview diagram, not a complete physical database model. Transcript is a separate entity between Meeting and TranscriptSegment. Relation names are standardised to English verbs. The diagram has been reconstructed and must be checked. Check: the entities match the entity list above, and the first 16 relation names match, in order, the labels in the documentation agent's answer. The answer has 19 labels, this diagram 18. The last group (AgentRun, AgentTask, ToolCall) cannot be verified against the source, and who "contains" what there is guessed. Which nodes each label belongs to has been inferred, not read from the source. The full ER model must also include references, approval objects, document versions and financial calculations.

## 4. Project phases and history

One customer project shall be able to have several parallel scopes, with their own requirements, estimates, proposals, approvals and deliverables.

An approved scope shall not be overwritten when the customer comes with new requests. Changes shall create a new version or a new scope, depending on the nature of the change.

Closed scopes shall still be available as a historical knowledge base.

**Task 04 run lineage (implemented locally; backend suite passed; not deployed).** A rerun inherits an explicit source lineage; customer or project names do not determine grouping. Run-list responses expose lineage, version and status metadata, and run detail includes lineage history in oldest-to-newest order. Only an earlier proposal still in `awaiting_approval` may become `superseded`; approved and `needs_revision` proposals, their audit records and documents remain unchanged, and access to an approved contract remains valid. Replacement is staged as `preparing`; after the old pending proposal is superseded and its audit is persisted, the replacement is activated. The chain result is persisted before proposal creation; startup idempotently finds or creates the approval request, then finalizes run state, including recovery from faults immediately before or after request creation. Concurrent reruns in one lineage are rejected. Advisory `fcntl.flock` locks protect lineage and idempotency operations; startup fails queued/running work only when its lock is not held. Cross-process behavior was tested locally, but locking semantics on shared Azure Files have not been verified and remain a deployment QA gate.

## 5. Traceability

A requirement or a decision shall be able to refer to one or more sources.

A requirement originating in a meeting shall, for example, be traceable to a concrete meeting, a transcription, a timestamp and a documented statement.

The system shall distinguish between the customer's actual statements and the agent's interpretation of them.

## 6. Versioning and approval

Approvals shall be linked to a specific version of a document, proposal, scope or other action.

If the content is changed after approval, the system shall require a new approval where the change is significant.

The final Prisma schema, data types, indexes and integrity rules remain.

## 7. Data requirements carried over from V3

V3 had a more detailed financial data model than the V4 basis for changes. The following requirements are carried over and shall be incorporated into the detailed Prisma model. Entity names below are proposals and must be clarified.

- The relation model is proposed. IDs are stable.
- Rates and catalogue entries shall be versioned and have a validity period (effective-dated).
- All timestamps are stored with time zone. Capacity is calculated in the agreed working calendar.
- Calculations are stored as immutable snapshots with the rate basis (rate snapshot), so that the result can be reproduced.
- Internal financial data and customer-facing proposal data are stored separately, and Proposal Agent only reads customer-facing data.

| V3 entity | Key fields in V3 | Corresponding V4 entity / proposal |
| --- | --- | --- |
| Employee | id, display_name, role, skills, active | Employee, Skill, EmployeeSkill (V4) |
| Availability | employee_id, date, capacity_hours, committed_hours, absence_hours | Availability (V4) |
| InternalRate | employee_id, effective_from, effective_to, loaded_hourly_cost, currency | New: cost rate with validity period (V4 mentions "approved cost rates") |
| BillingRate | role, effective_from, effective_to, hourly_rate, currency | New: billing rate per role |
| EstimationCatalog | id, task_type, technology, reuse_mode, low/base/high_hours, evidence, version | EstimateBenchmark / KnowledgeEntry (V4) |
| ReusableComponent | id, name, version, stack, license, maturity, adaptation_notes | ComponentTemplate (V4) |
| PricingPolicy | id, version, pricing_mode, margin_floor, risk_policy, rounding, currency | New: Financial Settings (target margin 35 %, buffer, rounding, currency) |
| Project | id, customer_id, brief, target_dates, status | Project / Scope (V4) |
| Milestone / Task | milestone, skill, acceptance_criteria, dependency_ids | EstimateTask and WorkPackage (V4) |
| Estimate | task_id, version, low/base/high_hours, evidence_refs | Estimate / EstimateTask (V4) |
| Assignment | task_id, employee_id, start, end, planned_hours | ResourceAllocation (V4) |
| InternalCalculation | run_id, rate_snapshot, direct_cost, overhead, contingency, total_cost, margin | FinancialCalculation (V4), extended with snapshot fields |
| PublicQuote | run_id, version, line_items, total, tax_treatment, terms, approval_status | Proposal / ProposalVersion (V4), customer-facing projection |
| Run / Approval | id, stage, input_version, agent_version, status, reviewer, timestamp | AgentRun, AgentTask, ApprovalRequest (V4) |
| HistoricalActual | task_type, technology, actual_hours, project_ref, quality_notes | New: historical actual hours for comparison with estimates |

The database engine is chosen in V4 (PostgreSQL with Prisma). V3 had not chosen a database engine.

## 8. MVP: JSON files and mock data

In the MVP, data is stored as JSON/files in the repo, not in PostgreSQL. The entities in chapters 2 and 7 are the target model. Mock data is in `mockdata/` (everything synthetic):

- `component-library.json`: components with coverage, original build hours and estimated integration hours on reuse (e.g. authentication: 26 hours originally (about 1,200 EUR internal cost), 4 hours on reuse, IP fee 30 %).
- `team.json`: fictitious team with monthly salary, loaded cost, internal hourly cost and client rate per role (see `06-Finance-and-Estimation.md` chapter 11), with holidays and bookings per project over time.
- `rate-cards.json`: synthetic rate cards (client rate per hour) for NO/UK and ES/IT.
- `proposal-template.md`: fixed proposal template.
- `golden-case-01.md`: one synthetic meeting with expected output.

### 8.1 Task 04 browser-local meeting drafts

The current frontend keeps unfinished meeting drafts in the browser's IndexedDB, separate from the backend run files and the future PostgreSQL model. A draft includes customer and project names, market, start date, selected language, interview-guide progress, capture step, source, transcript and recording references. Microphone capture is written as approximately two-second mono PCM16 segments; segments are reassembled as WAV for playback or transcription. Uploaded audio is also kept in browser storage while the draft is unfinished.

This is device/browser-local recovery, not a server backup or a retention service. Data remains until the owner explicitly discards the draft or a submitted run is confirmed by reading `GET /runs/{id}` and matching its transcript, after which local deletion is attempted. There is no automatic expiry. Browser eviction, storage quotas, IndexedDB failures or device loss can make draft data unavailable. No encryption-at-rest promise is made. A browser-terminated active recording cannot be resumed; only previously saved segments may be recoverable.

Run creation and retry accept an optional canonical lowercase UUID idempotency key. A repeat with the same normalized payload returns the original HTTP 202 metadata, including after completion; changed payload (or, for retry, changed source run) returns HTTP 409. Retry payload identity includes the source run and inherited options. The key hash and payload fingerprint are stored in the run JSON; there is no separate key TTL beyond run storage. Omitting the key retains the prior behavior.

The frontend's retry-key mapping is stored separately in IndexedDB database `scopepilot-retry-idempotency` (version 1), in the `keys` object store. The record key is SHA-256 of source run ID, effective transcript, normalized answer text/completeness, and requested reopening/deferral details; each record contains only `{fingerprint, key}` where `key` is a canonical UUID. It contains no transcript, answer, evidence, reason, or customer fields and is not stored in `localStorage`. A single read-write transaction gets or adds the mapping, serializing allocation across same-origin tabs. Mappings are retained for replay after a lost response or completed retry. If IndexedDB is unavailable, the retry POST is blocked and a user-visible error is shown.

### 8.2 Task 05 clarification snapshots (local; not deployed)

Clarifications are persisted inside each run JSON snapshot and copied forward within the explicit lineage. This is the MVP persistence mechanism; no relational database or migration is introduced. Each record contains:

| Field | Purpose |
| --- | --- |
| `id`, `lineage_id` | Stable SHA-256-based lineage identity; per-run agent IDs are not lifecycle IDs |
| `question`, `aliases`, `category` | Original wording and normalized equivalent phrasings for conservative matching |
| `priority`, `materiality`, `blocking` | `blocking|important|optional`, `material|non_critical|unknown`, and the source blocking signal |
| `status` | `open`, `answered`, `resolved`, `deferred`, or `reopened` |
| `customer_answer`, `answers`, `answer_history` | Latest answer plus append-only text, completeness, changed flag, run, revision, and timestamp history |
| `evidence`, `sources` | Source quotes/item references and agent/run/revision provenance |
| `created_at`, `originating_agent`, `originating_run_id`, `introduced_in_revision` | First introduction provenance |
| `resolved_at`, `resolution_reason`, `reopening_justification`, `new_reason` | Explicit lifecycle rationale |
| `events` | Append-only timestamped transitions with agent/run/revision and transition details |

Omission from an agent response never changes status. Explicit complete answers are resolved only if neither clarification agent re-raises the issue; partial or changed answers retain their history and remain reviewable. Reopening a resolved issue requires new evidence or a changed blocking assessment; reopening a deferred issue still requires a reason. Open-question telemetry contains counts only. The authenticated owner run-detail response carries the ledger for the clarification overview; customer proposal DTOs do not.
