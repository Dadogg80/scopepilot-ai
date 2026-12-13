# Document 11 – Security & GenAIOps Specification

**Project:** ScopePilot AI (proposed project name)  
**File name:** `11-Security-and-GenAIOps.md`  
**Revision:** v0.4  
**Date:** 12 December 2026  
**Status:** Draft for review

Security and operations are separated out into a document of their own.

## 1. Scope

This shall cover authentication, server-based authorisation, least privilege, secure storage of secrets, document isolation, consent to meeting recording, data storage, deletion, protection against prompt injection, approval checks and audit logging.

The GenAIOps part shall document agent versions, prompt versions, model configuration, evaluation datasets, tracing, monitoring, cost monitoring and regression testing.

Exact Azure services, access models, retention periods and rollout configuration must be determined in the detailed technical planning.

## 2. Security requirements

The security requirements are defined in `02-System-Architecture.md` chapter 16 and 16.1. Observability and cost monitoring are defined in chapter 17.

## 3. Security boundaries (carried over from V3)

- The backend authenticates users. Use least privilege and separate internal and external DTOs.
- Do not rely on prompt instructions for confidentiality.
- Limit tools per agent.
- Redact traces for sensitive data.
- Treat uploaded documents as untrusted data.
- Require authorisation for export.
- Store run IDs, agent versions, durations, token consumption, validation outcomes and errors, but do not log sensitive payloads by default.

## 4. Recommended choices

- **Authentication:** Microsoft Entra ID for the internal user. User authentication and the application's access to Foundry are separate mechanisms.
- **Secrets:** Azure Key Vault. Monitoring with Application Insights.
- **Customer-safe data contract:** Proposal Agent only receives the Public Proposal DTO built and validated in the backend (see `02-System-Architecture.md` chapter 16.2).
- **Email:** Sending requires approval, uses idempotency keys and goes only to test addresses in MVP testing.
- **Failed attempts:** Retries are bounded and idempotent. A rejected approval never performs the action.

## 5. System health diagnostics

- Keep `/health` public and limited to process liveness. All diagnostic endpoints use the existing API-key middleware; the frontend reaches them only through the exact-origin server-side proxy, which injects the key and never forwards it to browser code.
- Diagnostics return fixed, sanitized descriptions and verification methods. Never serialize environment values, tokens, connection strings, URLs, raw provider errors, customer data or internal exception text.
- Manual deep checks are bounded, rate-limited and read-only. They do not invoke Foundry inference, transcribe audio, query arbitrary caller-supplied endpoints, or accept user prompts.
- Do not add Azure management-plane roles, Docker socket access or resources for monitoring. Report control-plane and ingestion health as `unknown` when the runtime cannot verify it. A dependency's failure must not be inferred from backend liveness or used to label unrelated dependencies as failed.
- Cache results with an explicit stale indicator and deterministic aggregation. PostgreSQL remains `planned` and does not affect overall health.
- Store only non-sensitive UI preferences in the browser. Diagnostic session history is ephemeral; exports must contain only sanitized diagnostic information, never credentials, customer data or raw provider errors. A failed refresh must not make an old healthy result appear current.

## 6. Task 04 browser-local meeting data

Meeting drafts are an explicit exception to the general preference to keep browser storage non-sensitive: the capture flow stores customer/project metadata, transcript text, interview-guide progress and audio in IndexedDB on the user's browser/device. Treat this as sensitive data. It is not a server backup, and the application makes no encryption-at-rest promise. Do not assume browser-profile isolation is equivalent to application authorization.

The application has no automatic draft expiry. Local cleanup is attempted only after explicit discard or after `POST /runs` succeeds and `GET /runs/{id}` confirms the returned run ID and transcript. A failed readback or cleanup does not count as successful transfer/cleanup; available local data is retained for recovery where possible. Browser storage quotas, user/browser eviction, storage failures and device loss can still make data unavailable. Users should avoid using this feature on shared or untrusted browser profiles and should consider local storage privacy before entering meeting material.

Retry idempotency mappings are held separately in IndexedDB database `scopepilot-retry-idempotency`, not `localStorage`. Each record contains only a fingerprint and canonical UUID key; it has no transcript/customer fields. Mappings persist to support retry replay after a lost response or completed run. If IndexedDB is unavailable, the retry request is blocked with a visible error. Browser storage remains subject to eviction and local-profile access; no encryption promise is made for this mapping.

Before-unload, browser-back and in-app navigation warnings are best effort, not a security or durability boundary. A browser or process termination stops active microphone capture; an unfinished recording cannot resume. Already committed PCM16 checkpoints may be recoverable, but segment persistence can fail and must not be represented as guaranteed.

The existing recording-consent checkbox only gates capture. It does not create durable, individual consent evidence and must not be treated as proof that each participant consented. Owner privacy review is outstanding for storing unencrypted meeting metadata, transcripts and audio in browser storage without automatic expiry; this documentation does not substitute for that review.

## 7. Task 04 backend lifecycle safeguards (implemented locally; not deployed)

The run lifecycle uses explicit lineage rather than names, per-lineage concurrency guards, optional idempotency keys bound to normalized payload fingerprints, and OS advisory `fcntl.flock` locks for file-backed updates. Replacement is staged as `preparing`; an earlier pending proposal is superseded and its audit persisted before the replacement is activated. The chain result is persisted before proposal creation, and startup idempotently finds/creates the approval request and finalizes state across interrupted transitions. Startup fails queued/running work only if its lock is not held; approved and `needs_revision` records and audit history are not rewritten.

Backend and frontend validation results are recorded in `08-Test-and-Quality-Plan.md`. Local cross-process lock tests passed. Changes remain local/uncommitted and are not deployed. Shared Azure Files `flock` semantics have not been verified and remain a deployment QA gate; do not rely on or claim a cross-replica lock guarantee. No production changes are authorized by this documentation update.
