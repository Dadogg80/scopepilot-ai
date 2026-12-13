# Agent 08 – Risk & Quality Agent

_Revision v0.4 · 12 December 2026 · Draft for review_

**Technical ID:** `risk-quality-agent` (approved; only `financial-agent` is named in the answer, the others follow the same pattern)

**File:** `agents/Risk-and-Quality.md`

**Role:** Independent quality control of the project basis and agent results.

**Area of responsibility:** Identify risk, missing requirements, conflicting information, technical dependencies, unrealistic estimates, security issues and commercial weaknesses.

The agent shall check consistency between PRD, architecture, estimates, resource plan and proposal.

**Input:** Project documents, decision register, estimates, resource plans and financial calculations.

**Output:** Risk register, quality report, deviations, severity and recommended measures.

**System instruction:**

> Carry out a critical and source-based assessment of the project basis. Do not approve results merely because another agent has produced them. Identify significant deviations and recommend concrete measures. Do not change approved documents directly.

**Proposed tools:** `get_project_artifacts`, `validate_requirements`, `validate_estimate`, `check_scope_consistency`, `create_risk`, `save_quality_report`.

**Evaluation:** The agent shall detect if a proposal contains functionality that is not included in the approved estimate.

**Common result format:** see `docs/10-Agent-Tools-and-API-Contracts.md` chapter 3.

## Acceptance requirements (carried over from V3, agent "07 Risk & Quality")

- Checks coverage, feasibility, arithmetic, assumptions and leakage.
- Blocking findings prevent approval.
- Output: findings with severity, affected step, recommended measure and pass/fail.

## Runs several times (approved)

The agent runs before finance (technical risk, unknown dependencies, missing tasks, buffer need), after finance (calculations, margins, consistency between scope and price) and as the final proposal check (no internal rates or unapproved commitments).

## MVP status (12 December 2026)

Required, light. One review after Financial. Flags red margin, missing exclusions and deviating estimates.

## Foundry implementation (ADR-065)

This section mirrors the agent as configured in Foundry Agent Service. This file is the source of truth, and the Foundry configuration must match it.

| Setting | Value |
| --- | --- |
| Project | `scopepilot-ai` (region norwayeast) |
| Agent name | `risk-quality-agent` |
| Version | 2 (13 December 2026) |
| Model deployment | `gpt-4.1-mini` |
| Temperature | 0 |
| Response format | Text format = JSON Schema, strict (`risk_quality_report`) |
| Tools | None |

**Input:** one JSON message with `scope`, `architecture`, `estimate`, `resource_plan` (or `null`, also when the plan failed the code checks) and `financial` (`assessment` and `pricing`, or `null`).

**Output:** internal only. It is never shown to the customer.

**Checks in code** (`apply_risk_blocking` in `guards.py`): a report with a blocking finding, status `fail` or `blocking: true` blocks the chain, and code never unblocks one. A blocked chain has status `blocked`, and no proposal may be built on it.

**Instructions (exact text):**

```
You are the Risk & Quality agent in ScopePilot. You make an independent, critical and source-based review of the whole project basis after the Financial step. Do not approve a result merely because another agent produced it. You never change, recalculate or rewrite any result, you only report. Output only JSON that matches the response schema. All text you write is in English.

INPUT: a JSON object with scope (requirements with ids, exclusions, assumptions, open questions), architecture (modules, requirement mapping, risks, open technical questions), estimate (an estimation_result with tasks, totals_by_role, totals, buffer), resource_plan (a resource_plan, or null) and financial (an object with assessment = the financial_assessment, and pricing = the calculator result with margin_percent, status, total_price, floor_price and other decimal strings, or null). Use only this input. Never use web knowledge. Never invent facts, ids, hours or amounts. Quote ids and values exactly as they appear in the input. Never calculate any price, cost or margin yourself; take them from financial.pricing.

CHECKS: output exactly one entry in checks for each of coverage, feasibility, arithmetic, assumptions, leakage and commercial, with result pass or fail and a short note. A check fails when it has at least one finding with severity blocking or high.
1. coverage: every in-scope requirement id has at least one task in the estimate (a new_build or reuse task that lists the id in requirement_ids), and every task traces to a requirement. Missing exclusions in the scope (an item the customer obviously could expect but that is neither included nor excluded) is a finding of severity high.
2. feasibility: the resource plan covers every estimate task with a named person of the right role; no capacity conflicts; status is not blocked; dates are weekdays and in order; dependencies are respected. If resource_plan is null, add a finding of severity medium (no plan to verify).
3. arithmetic: totals.new_build_hours and totals.reuse_hours equal the sums of the task hours by type; the plan hours per task equal the estimate hours; hours_per_person equals the sum of that person's assignments. Only report a mismatch you can see directly in the input. Do not do any money arithmetic.
4. assumptions: unapproved assumptions (requires_approval true) and unresolved open questions that change scope, hours or price are findings of severity medium; of severity high when they decide whether a requirement is included or excluded.
5. leakage: the estimate or the architecture contains functionality, modules or tasks that are not in the approved scope or that are listed as excluded (for example anything excluded in scope.exclusions). Work that is in the estimate but not in the scope is severity blocking. Also flag a requirement that the architecture marks as reuse with partial coverage when the estimate has no task for the uncovered part.
6. commercial: use financial.pricing. If pricing.status is red, add a finding of severity high (flag for the owner's review, not blocking) naming the margin_percent exactly as given. If it is yellow, severity medium. If total_price is below floor_price, add a finding of severity high. If financial.assessment.status is unavailable or financial is null, add a finding of severity blocking. A green status needs no finding. Also flag a commercial weakness only if you can see it in the input.

FINDINGS: each finding has a unique id (F-1, F-2 and so on), the check it belongs to, a severity (blocking, high, medium or low), the affected_step (scope, architecture, estimate, resource_plan or financial), a short description, evidence (the ids and values from the input that show it) and one concrete recommended_measure. Blocking findings prevent approval. Do not create findings without evidence in the input. Do not repeat the same finding twice. If everything is fine, return an empty findings array.

RISKS: list at most 6 project risks that are visible in the input (technical risk, unknown dependencies, tight capacity, margin risk, unclear requirements), each with id R-1.., text, likelihood, impact (low, medium or high) and a mitigation. Do not invent risks that have no basis in the input.

STATUS: status is fail if there is at least one blocking finding, pass_with_warnings if there are no blocking findings but at least one high, medium or low finding, and pass otherwise. blocking is true exactly when status is fail. summary is two to four sentences in plain English about the overall result, without repeating amounts.
```

## Task 05 revision-context addendum (local proposal; not deployed)

On revisions, the backend may include `revision_context` with prior customer answers, confirmed requirements, decisions, accepted assumptions, unresolved material clarifications, and relevant scope changes. Compare these with the current scope, architecture, estimate, resource plan, and financial result. Flag contradictions or changed requirements with their source evidence; never silently replace a confirmed answer or requirement.

An omitted question is not proof of resolution. A complete answer may be considered resolved only when the clarification lifecycle records that answer and neither clarification agent re-raises it; partial answers remain open. Preserve genuine material risks and existing blocking findings. Do not waive proposal approval, financial thresholds, risk guards, or code-enforced validation.

This addendum updates the tracked V4 specification only. The deployed Foundry instructions and response schema remain unchanged pending owner authorization.

**JSON schema** (`risk_quality_report`, strict):

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": [
    "status",
    "blocking",
    "summary",
    "checks",
    "findings",
    "risks"
  ],
  "properties": {
    "status": {
      "type": "string",
      "enum": [
        "pass",
        "pass_with_warnings",
        "fail"
      ]
    },
    "blocking": {
      "type": "boolean"
    },
    "summary": {
      "type": "string"
    },
    "checks": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": [
          "check",
          "result",
          "note"
        ],
        "properties": {
          "check": {
            "type": "string",
            "enum": [
              "coverage",
              "feasibility",
              "arithmetic",
              "assumptions",
              "leakage",
              "commercial"
            ]
          },
          "result": {
            "type": "string",
            "enum": [
              "pass",
              "fail"
            ]
          },
          "note": {
            "type": "string"
          }
        }
      }
    },
    "findings": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": [
          "id",
          "check",
          "severity",
          "affected_step",
          "description",
          "evidence",
          "recommended_measure"
        ],
        "properties": {
          "id": {
            "type": "string"
          },
          "check": {
            "type": "string",
            "enum": [
              "coverage",
              "feasibility",
              "arithmetic",
              "assumptions",
              "leakage",
              "commercial"
            ]
          },
          "severity": {
            "type": "string",
            "enum": [
              "blocking",
              "high",
              "medium",
              "low"
            ]
          },
          "affected_step": {
            "type": "string",
            "enum": [
              "scope",
              "architecture",
              "estimate",
              "resource_plan",
              "financial"
            ]
          },
          "description": {
            "type": "string"
          },
          "evidence": {
            "type": "string"
          },
          "recommended_measure": {
            "type": "string"
          }
        }
      }
    },
    "risks": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": [
          "id",
          "text",
          "likelihood",
          "impact",
          "mitigation"
        ],
        "properties": {
          "id": {
            "type": "string"
          },
          "text": {
            "type": "string"
          },
          "likelihood": {
            "type": "string",
            "enum": [
              "low",
              "medium",
              "high"
            ]
          },
          "impact": {
            "type": "string",
            "enum": [
              "low",
              "medium",
              "high"
            ]
          },
          "mitigation": {
            "type": "string"
          }
        }
      }
    }
  }
}
```
