# Document 05 – Business Process & Workflow Specification

**Project:** ScopePilot AI (proposed project name)  
**File name:** `05-Workflows.md`  
**Revision:** v0.4  
**Date:** 12 December 2026  
**Status:** Draft for review

## 1. Complete customer workflow

For the first V2 release, run the workflow with one owner and keep invitations out of scope. The project workspace must distinguish waiting, blocked, completed and reused stages, and surface the next clarification, the applicable offer version and its saved contract. Keep offer approval, explicit Resend sending and customer acceptance as distinct events. Start with manual version-bound acceptance and keep older approvals and contracts available after a change. See the [V2 roadmap](13-V2-Roadmap-and-Product-Experience.md) for implementation order.

```mermaid
flowchart TD
  subgraph F1[1. Customer intake]
    direction LR
    A[Customer enquiry] --> B[Create customer and project] --> C[Customer meeting and document collection] --> D[Meeting Intelligence Agent]
  end
  F1 --> E[Scope & Requirements Agent]
  E --> F{Critical clarifications?}
  F -- Yes --> G[Clarify with user or customer]
  G --> E
  F -- No --> H[Approved PRD]
  subgraph F2[2. Solution, estimate, risk and price]
    direction LR
    I[Solution Architect Agent] --> J[Estimation Agent] --> K[Resource Planning Agent] --> L[Risk & Quality: risk assessment] --> M[Financial Agent] --> R[Risk & Quality: final check]
  end
  H --> F2
  F2 --> V{Basis validated?}
  V -- No --> X[Orchestrator revises affected step]
  X --> F2
  V -- Yes --> DTO[Validated customer-safe data basis]
  DTO --> N[Proposal Agent]
  N --> TK[Final proposal check]
  TK --> O{Approval from owner?}
  O -- No --> X
  O -- Yes --> P[Approved proposal]
  P --> Q[Possible sending]
```

The workflow shows the recommended main order. The orchestrator shall be able to perform independent tasks in parallel and revise earlier drafts if new information changes the basis.

## 2. Preparation for a customer meeting

The user shall have access to a structured interview guide that covers:

- The customer's business goals and expected value.
- Functional requirements.
- Existing systems.
- Technical requirements and integrations.
- Included and explicitly excluded functionality.
- Timeline, budget and decision-makers.

Advanced AI-assisted guidance during the meeting itself is deferred to phase 2.

**Implemented (13 December 2026, ADR-078).** The dashboard button "Prepare meeting" opens the New run page, which starts with a Prepare step: customer, project, market and start date, then the interview guide as a checklist in English or Norwegian (the user picks the language). The seven themes are goals and value, what it must do, existing systems and data, technical requirements and integrations, scope and later phases, volumes and scale, and timeline, budget and decisions. Four questions are marked "Sizes the estimate" (integrations, volumes, deadline, budget): they are the same items the Scope & Requirements Agent adds as open questions when the transcript does not answer them. "Start the meeting" opens the capture step, which shows the guide beside the recording. The ticks stay in the browser and are not sent to the agents. The questions live in one file, `frontend/lib/discovery.ts`, and can be copied or downloaded as Markdown.

**Task 04 guide and capture details (frontend working tree; not deployed).** The guide contains 21 questions in English and Norwegian and shows completion progress (including progress by theme). On small screens, the user switches between the transcript/recording panel and guide; on wider screens they can appear side by side. Guide ticks are local UI state and are not submitted to agents.

## 3. Meeting handling

With documented consent, meetings shall be recorded and transcribed in Norwegian and English.

The current recording-consent checkbox is only a local capture gate. It does not record which individual consented or create durable consent evidence. Do not treat it as proof of consent; any workflow requiring such evidence needs a separately reviewed process.

The system shall be able to distinguish between speakers through speaker diarization. The speakers' actual identity must be confirmed if it cannot be determined with certainty.

Meeting Intelligence Agent shall analyse the transcription together with meeting notes, email and other relevant documents.

**Task 04 local capture and recovery (frontend working tree; not deployed).** Unfinished draft metadata, transcript and audio are stored in browser IndexedDB. Microphone capture writes approximately two-second PCM16 segments and reconstructs WAV for playback/transcription; uploaded audio is also retained with the draft. The local draft is removed only after explicit discard or after `POST /runs` succeeds and `GET /runs/{id}` confirms the expected run ID and transcript. If posting, readback or deletion fails, the page reports the problem and keeps the available local draft/audio for recovery where possible. There is no automatic expiry. Browser storage can be evicted, quota-limited or unavailable; there is no encryption promise. Abrupt browser termination stops the active capture, which cannot be resumed; already saved segments may still be recoverable. Before-unload, browser-back and in-app navigation warnings are best effort and do not guarantee preservation.

## 4. Requirements clarification

Scope & Requirements Agent shall identify conflicting requirements, missing information, dependencies and unclear expectations.

The user shall be able to answer questions directly, ask the agent to prepare an email to the customer, or postpone the clarification.

Critical gaps shall block approval of the affected part of the requirements specification.

**Task 05 clarification lifecycle (local; not deployed).** The run page presents open, answered, resolved and deferred clarification history, priority/materiality, source evidence, documented assumptions, revision progress, and newly raised or reopened reasons. The owner can submit multiple answers in one retry and explicitly confirm whether each answer is complete; answers remain separate from the original transcript. Open questions can be deferred with a reason; deferral does not resolve or clear the issue. Resolved/deferred clarifications can be reopened only with a documented reason and, for resolved items, new evidence or a changed blocking assessment. Questions are reconciled into stable lineage IDs and omissions do not resolve them. A complete answer is resolved only when neither clarification agent re-raises it; partial or changed answers remain reviewable. Non-critical unknowns may remain visible or be handled through transparent approval-governed assumptions. Existing guards continue to block unsafe or financially invalid proposals.

The backend sends prior transcript, answers, requirements, decisions, assumptions, unresolved material questions, and scope changes as structured revision context. Dependency fingerprints reuse unchanged agent outputs; changed inputs invalidate affected downstream stages. Two consecutive stalled clarification rounds trigger an owner escalation signal, never automatic approval. Clarification metrics are counts only; no answer or transcript text is added to telemetry. The tracked Foundry instruction addenda are not deployed; production configuration changes await owner authorization.

The Task 04 transcript-editing flow remains available. A corrected transcript may be submitted separately from structured answers/reopenings; the system never appends customer answers into the original transcript.

## 5. Change management

When the customer comes with new requests, the system shall examine whether the request:

- Is already included in the approved scope.
- Has previously been explicitly excluded.
- Represents a change to an existing deliverable.
- Should be treated as a new paid project phase.

The agent shall propose a classification with justification and source reference. The final classification is approved by the user when it affects agreed commitments.

No-cost changes shall also be registered.

## 6. Approval flow

The system shall have one common approval mechanism for all agents.

The approval request shall show what is proposed, why it is proposed, what basis has been used, and what consequences the decision has.

Approval, rejection or a request for change shall be registered in the audit log.

## 7. Email communication

The agents shall be able to prepare professional email drafts to customers.

A dedicated email address for incoming and outgoing project communication shall be considered, with Resend as the provisional provider candidate.

Incoming replies shall be linkable to the correct customer, project and scope. Sending requires the user's approval.

Approved: Resend behind an internal `EmailService` interface, with approval-controlled sending. See `02-System-Architecture.md` chapter 15. Test sendings go to controlled test addresses.

## 8. Quality gate and review (carried over from V3)

Risk & Quality Agent is activated several times: for risk assessment before finance, for checking the calculation and scope after finance, and for the final proposal check before approval (approved). Before the proposal is presented for approval, a quality and risk check is carried out. If the result is not valid and feasible, the affected steps are revised or the user is asked for more information, and the flow is repeated from the step that is affected.

The user reviews both the internal view (costs, margin, resource plan) and the customer-facing view of the proposal before approval. If the user rejects the proposal, a new revision is created and nothing is released. Blocking findings from Risk & Quality Agent prevent approval. If scope changes after approval, the affected approval is invalidated and affected calculations are redone.

Proposal Agent only receives a validated, customer-safe data basis (Public Proposal DTO) built in the backend. In case of deviations the orchestrator goes back to the step that must be corrected, not necessarily the whole workflow. See the diagram in `02-System-Architecture.md` chapter 16.2.

## 9. MVP flow (12 December 2026)

In the MVP the orchestrator runs a simple chain that stops for the owner's approval before anything leaves the system:

```mermaid
flowchart TD
  A[Meeting notes] --> B[Meeting Intelligence]
  B --> C[Scope & Requirements]
  C --> D[Solution Architect]
  D --> E[Estimation]
  E --> F[Resource Planning]
  F --> G[Financial + calculator]
  G --> H[Risk & Quality light]
  H --> I[Proposal]
  I --> J{Owner approves?}
  J -- Yes --> K[Approved proposal]
  J -- No --> C
```

Risk & Quality is light in the MVP: one review after Financial. It flags red margin, missing exclusions and estimates that deviate. The full flow earlier in the document applies later.

## 10. Approval step in the MVP (implemented 13 December 2026)

A run that drafts a proposal ends in `awaiting_approval`. The request is stored as files under `runs/approvals/` (ADR-055, ADR-070) and shows the customer view and the internal view: price, cost, margin, floor price, timeline, Risk & Quality findings, assumptions and code overrides.

| Decision | Result | Requirements |
| --- | --- | --- |
| Approve | `approved`, and `approved.md` is written | Each warning is accepted by name (yellow or red margin, price below floor, Risk & Quality warnings, missing resource plan, more than 8 h of UI work removed by the merge), with a justification. The proposal has not expired and the draft is unchanged |
| Reject | `needs_revision` | A comment |
| Request changes | `needs_revision` | A comment |

Every decision is appended to `audit.jsonl` with who, when, decision, comment, accepted warnings, version and a SHA-256 of the document. A blocked run (blocking Risk & Quality report or blocked draft) creates no request. If the approved document is changed, the approval no longer counts. Nothing is sent by this step.

```bash
python backend/scripts/approve.py list
```

Not yet built: automatic revision after `needs_revision` (run the chain again, which gives a new version) and invalidating an approval when the scope changes in a later run.

## 11. Task 04 run lineage and rerun lifecycle (implemented locally; not deployed)

The intended backend contract keeps explicit lineage across reruns and versions; it must not infer lineage from customer/project names. `POST /runs/{id}/retry` returns HTTP 202 with the new run ID, lineage ID, parent run ID and a null `supersedes_run_id`. Run-list data includes lineage/version/status metadata; run detail includes lineage history, oldest first; proposal responses include lineage identifiers.

Run creation and retry accept an optional canonical lowercase UUID `Idempotency-Key`. Repeating a key with the same normalized payload returns the original HTTP 202 metadata, even after the run completes. For retry, the normalized identity is bound to the source run and inherited options. Reusing a key with changed payload or source run returns HTTP 409; omitting the key retains the previous behavior. The key hash and payload fingerprint are stored in run JSON, with no separate TTL beyond run storage.

Only a prior `awaiting_approval` proposal is eligible to become `superseded`; approved and `needs_revision` states, audit records and documents are retained, and access to an approved contract remains valid. Concurrent reruns in the same lineage return HTTP 409. Replacement is staged as `preparing`; the prior pending proposal is then superseded and its audit persisted before the replacement is activated. The chain result is persisted before proposal creation; startup idempotently finds or creates the approval request and finalizes run state, recovering faults immediately before or after request creation. Startup, read and decision reconciliation close interrupted transitions. OS advisory `fcntl.flock` locks on run files protect lineage and idempotency operations; startup fails queued/running work only when its lock is not held. Stale empty or malformed lock marker files are harmless.

**Status and limit:** Backend and frontend validation results are recorded in `08-Test-and-Quality-Plan.md`. Changes remain local and uncommitted and are not deployed; no production change was made. Local cross-process lock behavior was tested, but `fcntl.flock` behavior on shared Azure Files is unverified and remains a deployment QA gate, not a cross-replica guarantee. The frontend cleanup gate remains successful `POST /runs` followed by `GET /runs/{id}` with a matching ID and `.transcript`; no local data is deleted on POST acceptance alone.
