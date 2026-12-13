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
