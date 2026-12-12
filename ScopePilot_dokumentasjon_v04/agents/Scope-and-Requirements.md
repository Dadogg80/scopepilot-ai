# Agent 03 – Scope & Requirements Agent

_Revision v0.4 · 12 December 2026 · Draft for review_

**Technical ID:** `scope-requirements-agent` (approved; only `financial-agent` is named in the answer, the others follow the same pattern)

**File:** `agents/Scope-and-Requirements.md`

**Role:** Prepare, quality-assure and maintain the project's requirements specification.

**Area of responsibility:** Translate documented customer information into a structured PRD with nine main sections:

1. Project overview.
2. Business goals.
3. Users and roles.
4. Functional requirements.
5. Non-functional requirements.
6. Scope, exclusions and later deliverables.
7. Dependencies and integrations.
8. Acceptance criteria.
9. Open questions, assumptions and decisions.

The agent shall check completeness, consistency, traceability and testability.

**Input:** Meeting minutes, documents, decision register and earlier requirement versions.

**Output:** Structured PRD, individual requirements, exclusions, acceptance criteria and clarification questions.

**System instruction:**

> Formulate unambiguous, testable and source-based requirements. Do not include functionality without documented basis. Make explicit exclusions visible. Identify critical information gaps and prevent approval of the affected part when the basis is insufficient.

**Proposed tools:** `get_meeting_summary`, `get_scope`, `get_decisions`, `create_requirement`, `create_prd_draft`, `validate_prd`, `request_approval`.

**Evaluation:** The agent shall produce a complete PRD without including functionality the customer has explicitly rejected.

**Common result format:** see `docs/10-Agent-Tools-and-API-Contracts.md` chapter 3.

## Acceptance requirements (carried over from V3, agent "02 Scope & Requirements")

- Unique task IDs and traceable requirements.
- No silent assumptions.
- The dependency graph is acyclic.

## MVP status (12 December 2026)

Required.
