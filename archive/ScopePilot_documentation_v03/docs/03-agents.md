# Agent stories and contracts

All outputs are structured, schema-validated and versioned. Common envelope: run_id, agent_id, input_version, status, evidence_refs, assumptions, warnings, output. Agents must report missing data instead of inventing facts. The following contracts are proposed for implementation.

## 01 — Orchestrator
As owner, I want a coordinator that delegates work and manages dependencies so that I receive a coherent proposal.
- Input: brief, constraints, run ID.
- Tools: invoke approved agents, persist state, validate contracts.
- Output: stage results, decision log, review package.
- Acceptance: honors dependencies, bounded retries, pauses for missing critical inputs, never releases unapproved offer.

## 02 — Scope & Requirements
As owner, I want a structured work breakdown so that the delivery is estimable.
- Input: brief, clarifications, approved scope changes.
- Tools: read customer documents.
- Output: milestones, tasks, acceptance criteria, dependencies, exclusions.
- Acceptance: unique task IDs, traceable requirements, no silent assumptions; dependency graph acyclic.

## 03 — Solution Architect
As technical lead, I want technology and reuse options evaluated so that delivery is feasible and efficient.
- Input: scope and constraints.
- Tools: read component catalog and approved technical references.
- Output: architecture decisions, alternatives, component matches, integration and security requirements.
- Acceptance: verifies compatibility, licensing and adaptation effort; flags unverified claims.

## 04 — Estimation
As owner, I want evidence-based task estimates so that effort and uncertainty are visible.
- Input: tasks and architecture decisions.
- Tools: read estimation catalog and historical actuals.
- Output: task ID, skill, low/base/high hours, evidence, confidence and rationale.
- Acceptance: all tasks covered, low <= base <= high, includes testing and integration, no unsupported precision.

## 05 — Resource Planning
As delivery lead, I want a feasible staffing plan so that commitments respect real capacity.
- Input: estimates, dependencies, target dates.
- Tools: read employee skills and availability; deterministic scheduling validator.
- Output: assignments, planned hours and dates, accountable lead, gaps and alternatives.
- Acceptance: no overbooking, skills match, dependencies respected, missing availability blocks commitment. No actual booking in MVP.

## 06 — Financial
As owner, I want internal costs and independent customer pricing so that I can protect profitability.
- Input: approved estimates, assignments, commercial policy.
- Tools: read internal rates, billing rates and pricing policies; deterministic calculator.
- Output: internal cost breakdown, customer price breakdown, contribution and margin, warnings.
- Acceptance: reproducible arithmetic, effective rates and currency recorded, missing rates block finalization, public projection contains no private financial data.

## 07 — Risk & Quality
As owner, I want independent validation so that omissions and unrealistic commitments are detected.
- Input: scope, architecture, estimates, staffing and financial results.
- Tools: read validation policies and stage outputs.
- Output: findings with severity, affected stage, remediation and pass/fail.
- Acceptance: checks coverage, feasibility, arithmetic, assumptions and leakage; blocking findings prevent approval.

## 08 — Proposal
As owner, I want a professional customer offer so that I can review and release it.
- Input: sanitized, validated customer-facing DTO only.
- Tools: approved proposal template and export renderer.
- Output: deliverables, schedule, price, terms, assumptions and exclusions.
- Acceptance: no internal rates, employee costs, margins or private effort data; prices match approved public DTO; no invented commitments or automatic sending.
