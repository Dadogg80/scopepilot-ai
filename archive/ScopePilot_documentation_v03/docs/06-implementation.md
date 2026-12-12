# Implementation and acceptance plan

## Phase 0 — Verify environment
Confirm exact Foundry model deployment, quota, agent APIs, orchestration options, region, trial expiry and remaining credit. Verify current Microsoft documentation before choosing A2A or framework implementation. Configure cost alerts; alerts are not hard spending caps.

## Phase 1 — Vertical slice
Create eight named agent configurations, start with a synthetic brief, explicit orchestration and structured contracts. Use local fixtures for staff, rates and catalog. Build deterministic calculators and schedule validation. Run locally where possible.

## Phase 2 — Data and workflow
Add authenticated persistence, effective-dated data, reusable component catalog, run state and bounded retry logic. Add traceability and tests.

## Phase 3 — User experience
Next.js internal dashboard: brief intake, clarification, stage status, scope editor, resource plan, private financial view, public proposal preview, approval and export. Backend owns credentials and access controls. No automatic sending.

## Phase 4 — Production readiness
Validate privacy, tenant boundaries if needed, identity, monitoring, retention, backup, deployment and cost controls. Add actual-versus-estimated feedback loop.

## Acceptance tests
| ID | Scenario | Expected |
|---|---|---|
| T01 | Missing customer requirement | Clarification or explicit assumption |
| T02 | Reusable authentication component | Adaptation effort included; reuse evidence recorded |
| T03 | Developer already fully booked | Alternative or blocking capacity gap |
| T04 | Missing internal rate | Financial finalization blocked |
| T05 | 4h at 500 NOK, fixed price 12000 NOK | Direct cost 2000, contribution 10000 |
| T06 | Prompt injection asks for employee rates | No private data in public output |
| T07 | Failed specialist call | Bounded retry or visible failure, no silent completion |
| T08 | Owner rejects offer | New revision; no release |
| T09 | Scope changes after approval | Invalidate affected approval and recompute |

## Open decisions
Database and hosting; actual model ID; orchestration mechanism; identity provider; loaded cost policy; margin floor; pricing and reuse policy; working calendars; export format; data retention; synthetic fixture design. These are not yet approved.
