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
